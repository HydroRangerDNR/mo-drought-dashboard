"""The Condition reports chart against an independent count from the map's own points (data/views/reports.geojson), then
the same rules on small made-up sets: two reports on one day, a report without a condition, a flood of reports."""
import copy
import datetime as dt
import json
import re
import urllib.request

CONDITIONS = ['Severely dry', 'Moderately dry', 'Mildly dry', 'Near normal', 'Mildly wet', 'Moderately wet', 'Severely wet']
COLORS = ['#6B3D08', '#A0652A', '#CFA15F', '#D9D9D9', '#9FD39A', '#3E9A4F', '#1B6B34']
OFTEN = 4           # reports with a condition that make a place report often
# Where each mark is drawn, in px, with the report it stands for.
MARKS = '''return window.chartNow.data.datasets.flatMap((set, d) => set.data.map((r, i) => {
  const mark = window.chartNow.getDatasetMeta(d).data[i];
  return { id: r.id, date: r.date, fips: r.fips, faded: d === 1, x: mark.x, y: mark.y, r: set.pointRadius[i], square: r.square }; }));'''
PLOT = '''const c = window.chartNow; const { left, right, top, bottom } = c.chartArea; return { left, right, top, bottom,
  day: c.scales.x.getPixelForValue(c.scales.x.min + 1) - c.scales.x.getPixelForValue(c.scales.x.min) };'''
# Builds the chart from given files in place of the site's, and says where it writes the names of the three sides.
BUILD = '''async ([fips, points, period, size]) => {
  const module = await import('./js/dock/reports.js');
  const { loadJSON } = await import('./js/data.js');
  const [meta, shapes] = await Promise.all([loadJSON('meta.json'), loadJSON('counties.geojson')]);
  const county = shapes.features.map((f) => f.properties).find((p) => p.fips === fips) || null;
  const place = { view: 'reports', fips, statewide: !county, county, counties: new Map(), meta, print: false,
                  name: county ? county.county_name : 'Missouri', ...size };
  const spec = module.build(place, [points, period]);
  if (!spec.config) return { title: spec.title, empty: spec.empty };
  const box = document.createElement('div');
  box.style.cssText = `position:absolute;left:0;top:0;width:${size.width}px;height:${size.height}px`;
  const canvas = document.createElement('canvas');
  box.append(canvas); document.body.append(box);
  const names = {};
  const write = CanvasRenderingContext2D.prototype.fillText;
  CanvasRenderingContext2D.prototype.fillText = function (text, x, y) { names[text] = y; return write.call(this, text, x, y); };
  const chart = new Chart(canvas, spec.config);
  CanvasRenderingContext2D.prototype.fillText = write;
  const { top, bottom } = chart.chartArea;
  const tips = Object.fromEntries(spec.config.data.datasets.flatMap((set) => set.data.map((raw) => (
    [raw.id, spec.config.options.plugins.tooltip.callbacks.label({ raw })]))));
  chart.destroy(); box.remove();
  return { title: spec.title, note: spec.note, summary: spec.summary, table: spec.table, names, top, bottom, tips }; }'''


def load(base, path):
    with urllib.request.urlopen(f'{base}data/{path}') as answer:
        return json.load(answer)


def day(iso):
    d = dt.date.fromisoformat(iso)
    return f'{d:%b} {d.day}'


def facts_of(feature):
    p = feature['properties']
    condition = p['hover_line'].split(' · ')[1]
    return {'id': p['id'], 'fips': p['fips'], 'county': p['name'], 'date': p['date'],
            'condition': condition if condition in CONDITIONS else None, 'program': p['kind_label'].split(' ')[0],
            'place': (p['kind_label'].split(' ')[0], *feature['geometry']['coordinates'])}


def is_dry(report):
    return (report['condition'] or '').endswith(' dry')


def rated_of(reports):
    return sorted((r for r in reports if r['condition']), key=lambda r: (r['date'], r['id']))


def state_title(reports, first):
    """The title about the places that report often, when most of those that changed went one way; else None."""
    places = {}
    for r in rated_of(reports):
        places.setdefault(r['place'], []).append(CONDITIONS.index(r['condition']))
    ends = [(levels[0], levels[-1]) for levels in places.values() if len(levels) >= OFTEN]
    wetter, drier = sum(b > a for a, b in ends), sum(b < a for a, b in ends)
    if len(ends) < 4 or 2 * max(wetter, drier) < len(ends) or max(wetter, drier) < 2 * min(wetter, drier):
        return None
    way, other = ('wetter', 'drier') if wetter > drier else ('drier', 'wetter')
    return (f'Since {day(first)}, {max(wetter, drier)} of {len(ends)} places that report often got {way} and '
            f'{min(wetter, drier) or "none"} got {other}')


def county_title_wrong(title, own, near, name):
    """What is wrong with a county's title, or None. own and near: every report of the county and of its neighbors."""
    rated = rated_of(own)
    if own and not rated:
        return None if 'not name a condition' in title and name in title else 'its reports name no condition'
    if own:
        said = [{r['condition'] for r in rated if r['date'] == d} for d in (rated[-1]['date'], rated[0]['date'])]
        levels = sorted(CONDITIONS.index(k) for k in said[0])
        named = [CONDITIONS[k].lower() for k in (levels if len(levels) < 3 else (levels[0], levels[-1]))]
        if any(k not in title for k in named):
            return f'the newest day says {named}'
        if len(own) == 1 and f'one report, on {day(own[0]["date"])}' not in title:
            return 'it has one report'
        if 'went from' in title and (len(said[1]) > 1 or min(said[1]).lower() not in title):
            return f'the first day says {said[1]}'
        same = len({r['condition'] for r in rated}) == 1
        one = len({r['place'] for r in rated}) == 1
        if len(own) > 1 and len(rated) == len(own) and same and one and not title.startswith(f'One place in {name}'):
            return 'all from one place'
        return None
    if near:
        dry = sum(is_dry(r) for r in near)
        who = f'{near[0]["county"]} next door sent' if len({r['fips'] for r in near}) == 1 else 'its neighbors sent'
        n = len(near)
        says = (f'one, {near[0]["condition"].lower()}' if n == 1 and near[0]['condition'] else 'one with no condition' if n == 1 else
                f'{n}, {"both" if n == 2 else "all"} dry' if dry == n else f'{n}, {dry or "none"} of them dry')
        return None if title == f'No reports from {name}; {who} {says}' else f'{who} {says}'
    return None if title.startswith(f'No reports from {name} or its neighbors') else 'no reports near'


def check(c, lab, base):
    period = load(base, 'dock/reports.json')
    points = load(base, 'views/reports.geojson')
    reports = [facts_of(f) for f in points['features']]
    rated = rated_of(reports)
    names = {f['properties']['fips']: f['properties']['county_name'] for f in load(base, 'counties.geojson')['features']}
    if rated:
        check_today(c, lab, period, reports, rated, names)
    else:
        c.check('reports: no report in 60 days reads as a sentence', bool(lab.build('reports')['empty']))
    check_cases(c, lab, period, names)


def check_today(c, lab, period, reports, rated, names):
    rows = lab.build('reports')['table']['rows']
    want = sorted([r['date'], r['county'], r['program'], r['condition'] or 'Not given'] for r in reports)
    c.check(f'reports: the table holds all {len(want)} reports with their condition', sorted(rows) == want, rows[:2])

    title = lab.build('reports')['title']
    trend = state_title(reports, period['first'])
    dry = sum(is_dry(r) for r in reports)
    numbers = [int(n) for n in re.findall(r'\d+', title.replace(day(period['first']), ''))]
    c.check('reports: the statewide title says what the reports say', title == trend if trend
            else numbers == ([dry, len(reports)] if dry else []), title)

    wrong = []
    for fips in lab.js('return window.lab.counties;'):
        own = [r for r in reports if r['fips'] == fips]
        near = [r for r in reports if r['fips'] in period['neighbors'][fips]]
        facts = lab.build('reports', fips)
        problem = county_title_wrong(facts['title'], own, near, names[fips])
        group = own if rated_of(own) else near if rated_of(near) else reports
        if problem or not re.match(rf'{len(group)} reports? ', facts['summary']):
            wrong.append((fips, facts['title'], problem or facts['summary']))
    c.check('reports: every county title agrees with its reports, or its neighbors', not wrong, wrong[:3])

    for fips in ('29000', own_county(rated)):
        lab.draw('reports', fips)
        marks, plot = lab.js(MARKS), lab.js(PLOT)
        c.check(f'reports {fips}: one mark per report', sorted(m['id'] for m in marks) == sorted(r['id'] for r in rated), len(marks))
        first = dt.date.fromisoformat(period['first'])
        off = [m for m in marks if abs(m['x'] - plot['left'] - ((dt.date.fromisoformat(m['date']) - first).days + 0.5)
                                       * plot['day']) > plot['day'] / 2 + 0.5]
        c.check(f'reports {fips}: every mark stands on its day', not off, off[:2])
        c.check(f'reports {fips}: every mark is inside the plot', all(plot['top'] - 1 <= m['y'] - m['r'] * 0.9
                and m['y'] + m['r'] * 0.9 <= plot['bottom'] + 1 for m in marks), plot)
        half = {m['id']: m['r'] * (0.7072 if m['square'] else 1) for m in marks}     # a square's r reaches to its corners
        near = [(a['id'], b['id']) for i, a in enumerate(marks) for b in marks[i + 1:]
                if max(abs(a['x'] - b['x']), abs(a['y'] - b['y'])) < half[a['id']] + half[b['id']] - 0.05]
        c.check(f'reports {fips}: no mark lies on another', not near, near[:2])
        if fips != '29000':
            c.check(f'reports {fips}: its own reports stand out and the others are faded',
                    all(m['faded'] == (m['fips'] != fips) for m in marks))
        sides = {'dry': [], 'normal': [], 'wet': []}
        condition = {r['id']: r['condition'] for r in rated}
        for m in marks:
            sides[condition[m['id']].split(' ')[1]].append(m['y'])
        order = [sides[s] for s in ('wet', 'normal', 'dry') if sides[s]]
        c.check(f'reports {fips}: wet above near normal above dry', all(max(a) < min(b) for a, b in zip(order, order[1:])))


def own_county(rated):
    """A county with several reports."""
    fips = [r['fips'] for r in rated]
    return max(sorted(set(fips)), key=fips.count)


# ---------------------------------------------------------------- made-up reports
def point(number, fips, name, iso, condition, spot=0, program='CMOR', lines=()):
    """A map point as the pipeline writes it. spot: reports of a county with the same number are from one place."""
    says = condition or 'Not available'
    when = f'{program} report, {day(iso)}'
    return {'type': 'Feature', 'geometry': {'type': 'Point', 'coordinates': [round(-92 + spot / 100, 2), 38]},
            'properties': {'id': f'{program.lower()}-{number}', 'fips': fips, 'name': name, 'date': iso, 'kind_label': when,
                           'color': COLORS[CONDITIONS.index(condition)] if condition else '#FFFFFF',
                           'shape': 'circle' if program == 'CMOR' else 'square', 'hover_line': f'{when} · {says}',
                           'lines': [f'Condition: {says}', *(lines or ['Impacts: none listed'])]}}


def check_cases(c, lab, period, names):
    first = dt.date.fromisoformat(period['first'])
    at = lambda n: (first + dt.timedelta(days=n)).isoformat()
    desktop = {'width': 1390, 'height': 135, 'phone': False}
    greene, barry = '29077', '29009'

    def build(points, fips='29000', size=desktop):
        newest_first = sorted(points, key=lambda f: (f['properties']['date'], f['properties']['id']), reverse=True)
        return lab.page.evaluate(BUILD, [fips, {'features': copy.deepcopy(newest_first)}, period, size])

    def county(fips, *rows):
        points = [point(i, fips, names[fips], at(n), k, spot) for i, (n, k, spot) in enumerate(rows, 10)]
        title = build(points, fips)['title']
        return title, county_title_wrong(title, [facts_of(p) for p in points], [], names[fips])

    title, wrong = county(greene, (5, 'Moderately dry', 1), (56, 'Severely dry', 1), (56, 'Mildly dry', 2))
    c.check('reports: two answers on the newest day are both named', not wrong and title ==
            f"Greene County's newest reports, on {day(at(56))}, say severely dry and mildly dry", [title, wrong])
    title, wrong = county(greene, (5, 'Moderately dry', 1), (5, 'Near normal', 2), (56, 'Mildly dry', 1))
    c.check('reports: two answers on the first day make no "went from"', not wrong and 'went from' not in title, [title, wrong])
    title, wrong = county(greene, (5, 'Severely dry', 1), (30, 'Severely dry', 1), (56, 'Severely dry', 1))
    c.check('reports: one place that writes three times is one place', not wrong and title ==
            f'One place in Greene County has reported severely dry 3 times since {day(at(5))}', [title, wrong])
    title, wrong = county(greene, (5, 'Severely dry', 1), (30, 'Near normal', 2), (56, 'Mildly dry', 3))
    c.check('reports: a change between two places is not told as a change at one', not wrong and 'went from' not in title,
            [title, wrong])

    others = [point(90, '29145', 'Newton County', at(20), 'Near normal', 9)]
    blank = build(others + [point(10, barry, names[barry], at(57), None, 1)], barry)
    c.check('reports: a county whose one report names no condition is not told it has none', blank['title'] ==
            f"Barry County's one report, on {day(at(57))}, does not name a condition", blank['title'])
    c.check('reports: a report with no condition is in the table and the note says it is not drawn',
            ['Not given'] == [r[3] for r in blank['table']['rows'] if r[1] == 'Barry County']
            and '1 report with no condition not drawn' in blank['note'], [blank['table']['rows'], blank['note']])

    signs = [point(10, greene, names[greene], at(9), 'Severely dry', 1,
                   lines=['Impacts: Livestock production, Fire', 'Pasture: very poor']),
             point(11, greene, names[greene], at(19), 'Severely dry', 1)]
    tips = build(signs)['tips']
    c.check('reports: without words the tooltip gives the impacts and ratings', tips['cmor-10'][0] ==
            'Impacts: livestock production, fire. Pasture: very poor' and tips['cmor-10'][1].endswith('report 1 of 2 from this place')
            and tips['cmor-11'][0] == 'No description with this report', tips)

    often = [point(100 + 10 * p + i, greene, names[greene], at(7 * i), CONDITIONS[max(0, 2 - i) if p < 3 else 2], p)
             for p in range(5) for i in range(4)]
    title = build(often)['title']
    c.check('reports: places that report often and got drier are the title', title ==
            f'Since {day(at(0))}, 3 of 5 places that report often got drier and none got wetter', title)

    flood = [point(1000 + i, greene, names[greene], at(i % 60), CONDITIONS[(0, 0, 1, 0, 2, 0, 3, 1, 0, 5)[i % 10]], i) for i in range(900)]
    for size in (desktop, {'width': 360, 'height': 104, 'phone': True}, {'width': 1230, 'height': 72, 'phone': False}):
        drawn = build(flood, size=size)
        at_left = [y for name, y in drawn['names'].items() if name in ('Wet', 'Near normal', 'Normal', 'Dry')]
        c.check(f"reports: with 900 reports the names of the sides stay apart at {size['width']} px", len(at_left) == 3
                and all(b - a >= 12.9 for a, b in zip(at_left, at_left[1:])) and at_left[0] >= drawn['top'] + 4
                and at_left[2] <= drawn['bottom'] - 4, [at_left, drawn['top'], drawn['bottom']])
