"""The Condition reports chart against an independent count from the map's own points (data/views/reports.geojson)."""
import datetime as dt
import json
import re
import urllib.request

CONDITIONS = ['Severely dry', 'Moderately dry', 'Mildly dry', 'Near normal', 'Mildly wet', 'Moderately wet', 'Severely wet']
# Where each mark is drawn, in px, with the report it stands for.
MARKS = '''return window.chartNow.data.datasets.flatMap((set, d) => set.data.map((r, i) => {
  const mark = window.chartNow.getDatasetMeta(d).data[i];
  return { id: r.id, date: r.date, fips: r.fips, faded: d === 1, x: mark.x, y: mark.y, r: set.pointRadius[i], square: r.square }; }));'''
PLOT = '''const c = window.chartNow; const { left, right, top, bottom } = c.chartArea; return { left, right, top, bottom,
  day: c.scales.x.getPixelForValue(c.scales.x.min + 1) - c.scales.x.getPixelForValue(c.scales.x.min) };'''


def load(base, path):
    with urllib.request.urlopen(f'{base}data/{path}') as answer:
        return json.load(answer)


def day(iso):
    d = dt.date.fromisoformat(iso)
    return f'{d:%b} {d.day}'


def is_dry(report):
    return report['condition'].endswith(' dry')


def state_title(reports, first, last):
    middle = (dt.date.fromisoformat(last) - dt.timedelta(days=29)).isoformat()
    halves = [[r for r in reports if (r['date'] >= middle) == lately] for lately in (False, True)]
    before, lately = (sum(r['condition'] == 'Severely dry' for r in h) for h in halves)
    if all(halves):
        shift = lately / len(halves[1]) - before / len(halves[0])
        if abs(shift) >= 0.1 and (lately - before) * shift > 0:
            word = 'More' if shift > 0 else 'Fewer'
            return f'{word} severely dry reports lately: {lately} in the last 30 days, {before} in the 30 before'
    return None     # one of the plainer titles, checked by its numbers


def check(c, lab, base):
    period = load(base, 'dock/reports.json')
    reports = []
    for f in load(base, 'views/reports.geojson')['features']:
        p = f['properties']
        reports.append({'id': p['id'], 'fips': p['fips'], 'county': p['name'], 'date': p['date'],
                        'condition': p['hover_line'].split(' · ')[1], 'program': p['kind_label'].split(' ')[0]})
    rated = [r for r in reports if r['condition'] in CONDITIONS]
    if not rated:
        c.check('reports: no report in 60 days reads as a sentence', bool(lab.build('reports')['empty']))
        return
    rows = lab.build('reports')['table']['rows']
    want = sorted([r['date'], r['county'], r['program'], r['condition']] for r in rated)
    c.check(f'reports: the table holds all {len(want)} reports with their condition', sorted(rows) == want, rows[:2])

    title = lab.build('reports')['title']
    trend = state_title(reports, period['first'], period['last'])
    dry = sum(is_dry(r) for r in reports)
    numbers = [int(n) for n in re.findall(r'\d+', title.replace(day(period['first']), ''))]
    c.check('reports: the statewide title says what the reports say', title == trend if trend
            else numbers == ([dry, len(reports)] if dry else []), title)

    wrong = []
    for fips in lab.js('return window.lab.counties;'):
        own = sorted((r for r in rated if r['fips'] == fips), key=lambda r: r['date'])
        near = [r for r in rated if r['fips'] in period['neighbors'][fips]]
        facts = lab.build('reports', fips)
        text = facts['title']
        if own:
            ok = own[-1]['condition'].lower() in text and (len(own) != 1 or f"on {day(own[0]['date'])}" in text)
            ok = ok and facts['summary'].startswith(f"{len(own)} report")
        elif near:
            n = sum(is_dry(r) for r in near)
            ok = f'its neighbors sent {len(near)}, ' in text and (
                f'{n} of them dry' in text if 0 < n < len(near) else 'none of them' in text if not n else 'dr' in text)
        else:
            ok = text.startswith('No reports from') and 'or its neighbors' in text
        if not ok:
            wrong.append((fips, text))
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
        half = min(m['r'] for m in marks)
        near = [(a['id'], b['id']) for i, a in enumerate(marks) for b in marks[i + 1:]
                if abs(a['x'] - b['x']) < 2 * half and abs(a['y'] - b['y']) < 2 * half]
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
