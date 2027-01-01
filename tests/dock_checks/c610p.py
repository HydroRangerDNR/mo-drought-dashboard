"""Checks of the outlook charts (site/js/dock/outlook.js) against the other files of the site, for all four outlook views
(c814p.py, c610t.py and c814t.py call check_outlook too):

- every county's words in the chart's table are the row of its own card (panels.json, written by the notebook's code);
- its class is the color the map draws at the county's center (views/<view>.geojson);
- normal rain and temperature are recomputed from the monthly normals (pipeline/cache, when this checkout has it);
- no words of the drawing are cut off at its edges, for the counties with the longest names;
- the title, the words and the chart itself for outlooks today's data does not have: drier or colder, equal chances,
  counties that disagree, an outlook that has passed, one without dates, and no data.

When the outlook could not be downloaded, or has passed, only its sentence and the made-up outlooks are checked.
"""
import json
import os
import re
import urllib.request
from datetime import date, timedelta
from html.parser import HTMLParser

CACHE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'pipeline', 'cache')
OTHER = {'c610p': 'c814p', 'c814p': 'c610p', 'c610t': 'c814t', 'c814t': 'c610t'}
KIND = {'p': 'Precipitation', 't': 'Temperature'}


def fetch(base, path):
    with urllib.request.urlopen(f'{base}data/{path}') as answer:
        return json.load(answer)


class Cells(HTMLParser):
    """The text of every table cell of a card, row by row."""

    def __init__(self, html):
        super().__init__()
        self.rows, self.open = [], False
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == 'tr':
            self.rows.append([])
        if tag == 'td':
            self.open = True
            self.rows[-1].append('')

    def handle_endtag(self, tag):
        if tag == 'td':
            self.open = False

    def handle_data(self, data):
        if self.open:
            self.rows[-1][-1] += data


def in_ring(x, y, ring):
    inside = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def in_shape(x, y, geometry):
    polygons = geometry['coordinates'] if geometry['type'] == 'MultiPolygon' else [geometry['coordinates']]
    return any(in_ring(x, y, p[0]) and not any(in_ring(x, y, hole) for hole in p[1:]) for p in polygons)


def cached(name):
    path = os.path.join(CACHE, f'source_{name}.json')
    if not os.path.exists(path):
        return None
    with open(path, encoding='utf-8') as f:
        return json.load(f)['normals']


def days_of(period):
    first, last = date.fromisoformat(period['start']), date.fromisoformat(period['end'])
    return [first + timedelta(days=i) for i in range((last - first).days + 1)]


def days_in_month(d):
    return ((d.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)).day


def normal_of(view, fips, days, months):
    """What the chart's table must say is normal: inches, or [high, low] of the month most of the days are in."""
    if view.endswith('p'):
        return [round(sum(months[fips][d.month - 1] / days_in_month(d) for d in days), 2)]
    month = days[len(days) // 2].month
    return [round(months[fips][what][month - 1]) for what in ('high', 'low')]


# Builds a chart from made-up outlooks: steps of the view and the other view, and which counties are at which step. The
# periods start 5 and 7 days after the made-up day, so nothing here depends on today's data.
MADE_UP = '''async ([view, fips, change]) => {
  const { build } = await import('./js/dock/outlook.js');
  const { loadJSON } = await import('./js/data.js');
  const [meta, shapes] = await Promise.all(['meta.json', 'counties.geojson'].map((f) => loadJSON(f)));
  const counties = new Map(shapes.features.map((f) => [f.properties.fips, f.properties]));
  const day = (n) => new Date(Date.UTC(2098, 11, 27 + n)).toISOString().slice(0, 10);
  const periods = Object.fromEntries(['c610p', 'c610t', 'c814p', 'c814t'].map((key) => [key,
    key.includes('610') ? { start: day(5), end: day(9) } : { start: day(7), end: day(13) }]));
  const file = { today: change.today || day(0), periods: change.periods || periods, steps: {}, most: {}, normal: {}, counties: {} };
  counties.forEach((_, f) => { file.counties[f] = {}; });
  Object.entries(change.steps || {}).forEach(([key, steps]) => {
    file.steps[key] = steps;
    file.most[key] = change.most || 0;
    [...counties.keys()].forEach((f, i) => { file.counties[f][key] = i % steps.length; });
  });
  if (change.none) Object.assign(file, { periods: {}, counties: {}, steps: { [view]: [] } });
  const county = counties.get(fips) || null;
  const spec = build({ view, fips, statewide: !county, county, counties, meta, phone: false, print: false,
    name: county ? county.county_name : 'Missouri', width: 1352, height: 150 }, [file]);
  const dots = spec.config ? spec.config.data.datasets[1].data : [];
  const rows = {};       // the words of a step -> the lowest and highest of its dots, in percent on the scale
  dots.forEach((dot) => {
    const row = rows[dot.step.words] = rows[dot.step.words] || [Infinity, -Infinity];
    rows[dot.step.words] = [Math.min(row[0], dot.y), Math.max(row[1], dot.y)];
  });
  return { title: spec.title, empty: spec.empty, drawn: Boolean(spec.config), summary: spec.summary, rows,
    range: spec.config && [spec.config.options.scales.y.min, spec.config.options.scales.y.max] };
}'''

# Draws a chart and returns the words written past its edges.
CUT_OFF = '''async ([view, fips]) => {
  const real = CanvasRenderingContext2D.prototype.fillText;
  const cut = [];
  CanvasRenderingContext2D.prototype.fillText = function (text, x, y) {
    const wide = this.measureText(text).width;
    const left = { center: x - wide / 2, right: x - wide, end: x - wide }[this.textAlign] ?? x;
    const { a, e } = this.getTransform();
    if (a * left + e < -1 || a * (left + wide) + e > this.canvas.width + 1) cut.push(text);
    return real.call(this, text, x, y);
  };
  try {
    await window.lab.draw(view, fips);
  } finally {
    CanvasRenderingContext2D.prototype.fillText = real;
  }
  return cut;
}'''
LONG_NAMES = ('29031', '29186', '29510', '29139', '29133')     # Cape Girardeau, Ste. Genevieve, St. Louis City, Montgomery, Mississippi
TITLE_MAX = 95          # tests/ui_dock.py's limit


def step(side, lo, hi, words, cls):
    way = {1: 'above', -1: 'below'}[side]
    return {'side': side, 'lo': lo, 'hi': hi, 'words': words, 'cls': cls, 'chance': f'{lo}-{hi}% chance of {way} normal', 'where': ''}


def check_outlook(c, lab, base, view):
    facts = lab.build(view)
    if facts['empty']:
        c.check(f'{view}: without an outlook to draw there is a sentence', 'See Sources' in facts['empty'], facts['empty'])
    else:
        check_todays(c, lab, base, view, facts)
    check_made_up(c, lab, view)


def check_todays(c, lab, base, view, facts):
    data = fetch(base, 'dock/outlook.json')
    panels = fetch(base, 'panels.json')
    shapes = fetch(base, f'views/{view}.geojson')['features']
    counties = [f['properties'] for f in fetch(base, 'counties.geojson')['features']]
    classes = [label for _, label in fetch(base, 'meta.json')['view_classes'][view]]
    table = {row[0]: row[1:] for row in facts['table']['rows']}
    c.check(f'{view}: the table has all 115 counties', len(table) == 115, len(table))
    period = re.search(r'outlook (.+)', facts['table']['columns'][1]).group(1)

    wrong = []
    for county in counties:
        words, chance = table[county['county_name']][:2]
        said = words if chance == 'equal chances' else f'{words} ({chance})'
        rows = Cells(panels[county['fips']][view]['nums_html']).rows
        card = next((r[1] for r in rows if len(r) == 2 and r[0] == period), None)
        if said != card:
            wrong.append((county['county_name'], said, card))
    c.check(f"{view}: every county's outlook is the one its card says", not wrong, wrong[:3])

    # The map is a picture read onto a grid, so a county whose center is beside an edge may differ: allow a few.
    differ = []
    for county in counties:
        index = data['counties'][county['fips']][view]
        here = next((f['properties']['label'] for f in shapes if in_shape(county['cx'], county['cy'], f['geometry'])), None)
        if here != classes[data['steps'][view][index]['cls']]:
            differ.append((county['county_name'], here))
    c.check(f'{view}: the counties have the colors the map draws at their centers', len(differ) <= 6, differ)

    months = cached('normals' if view.endswith('p') else 'temp_normals')
    if months:
        days = days_of(data['periods'][view])
        off = [(p['county_name'], table[p['county_name']][-len(want):], want) for p in counties
               for want in [normal_of(view, p['fips'], days, months)]
               if p['fips'] in months and any(abs(a - b) > 0.0101 for a, b in zip(table[p['county_name']][-len(want):], want))]
        c.check(f"{view}: what is normal comes from the months' 1991-2020 normals", not off, off[:3])

    # What the chart says is normal is what the card and the paragraph say.
    differ = []
    for fips in ('29000', '29027', '29091', '29019', '29213', '29005', '29155'):
        card, take = (re.sub(r'<[^>]+>', ' ', panels[fips][view][k]) for k in ('nums_html', 'take_html'))
        said = re.findall(r'about ((?:under )?[\d.]+) in|high (-?\d+)°F, low (-?\d+)°F', lab.build(view, fips)['summary'])
        if said:
            values = [v for v in said[0] if v]
            if not all(re.search(rf'(?<![\d.]){re.escape(v)}(?![\d.])', card) and v in take for v in values):
                differ.append((fips, values))
    c.check(f'{view}: normal is the same in the chart, the card and the paragraph', not differ, differ)

    cut = []
    for size in ((1440, 900), (1280, 650)):
        lab.page.set_viewport_size({'width': size[0], 'height': size[1]})
        cut += [(size[0], fips, words) for fips in LONG_NAMES for words in lab.page.evaluate(CUT_OFF, [view, fips])]
    lab.page.set_viewport_size({'width': 1440, 'height': 900})
    c.check(f'{view}: no words are cut off for the longest county names', not cut, cut[:3])


def check_made_up(c, lab, view):
    """Outlooks that today's data does not have."""
    up, down = ('wetter', 'drier') if view.endswith('p') else ('warmer', 'colder')
    even = {'side': 0, 'lo': None, 'hi': None, 'words': 'Equal chances', 'chance': '', 'cls': 2, 'where': ''}
    normal = {**even, 'lo': 36, 'hi': 36, 'words': 'Near normal', 'chance': '36% chance of near normal'}
    low, high, wet = step(-1, 33, 40, f'Leans {down}', 1), step(-1, 60, 70, f'Likely {down}', 0), step(1, 40, 50, f'Leans {up}', 3)
    long = []

    def made(change, fips='29000'):
        got = lab.page.evaluate(MADE_UP, [view, fips, change])
        if len(got['title']) > TITLE_MAX:
            long.append(got['title'])
        return got
    got = made({'steps': {view: [high], OTHER[view]: [low]}})
    c.check(f'{view}: {down} outlooks hang below the line', f'is likely {down} for' in got['title'] and 'lower odds' in got['title']
            and got['range'][0] < 33 - (70 - 33) and got['range'][1] < 50, got)
    got = made({'steps': {view: [even], OTHER[view]: [even]}}, '29027')
    c.check(f'{view}: equal chances say so', 'Callaway County could go either way for' in got['title'] and got['drawn'], got)

    got = made({'steps': {view: [low, normal, wet], OTHER[view]: [normal]}})
    c.check(f'{view}: counties that disagree are counted', re.search(rf'is split for .+: 38 counties {up}, 39 {down}, 38 near normal$', got['title']), got)
    made({'steps': {view: [low, even, wet], OTHER[view]: [normal]}})
    got = made({'steps': {view: [low, even, wet, normal, high], OTHER[view]: [normal]}})
    c.check(f'{view}: equal chances are not counted as near normal', '46 with no lean' in got['title'], got)
    rows = got['rows']
    in_order = [rows[w] for w in (high['words'], low['words'], 'Equal chances', 'Near normal', wet['words'])]
    c.check(f'{view}: every row of dots has its own place, the wettest or warmest on top',
            all(below[1] < above[0] for below, above in zip(in_order, in_order[1:])), rows)
    got = made({'steps': {view: [wet], OTHER[view]: [low, even, wet]}})
    c.check(f'{view}: the other days can be split', re.search(r' leans \w+ for .+ but is split for Jan \d-\d$', got['title']), got)
    got = made({'steps': {view: [normal, wet], OTHER[view]: [normal]}})
    c.check(f'{view}: near-normal counties stand on the line of equal chances', abs(sum(got['rows']['Near normal']) / 2 - 33) < 0.01
            and got['rows'][wet['words']][0] > 33, got)
    made({'steps': {view: [normal], OTHER[view]: [high]}}, '29186')       # the longest name and dates across two months
    c.check(f'{view}: the titles fit', not long, long)

    got = made({'steps': {view: [low]}, 'today': '2099-02-01'})
    c.check(f'{view}: an outlook that has passed is not drawn', not got['drawn'] and 'has passed' in got['empty'], got)
    got = made({'steps': {view: [low]}, 'periods': {view: {'start': None, 'end': None}}})
    c.check(f'{view}: an outlook without dates is not drawn', not got['drawn'] and 'See Sources' in got['empty'], got)
    got = made({'none': True})
    c.check(f'{view}: without data there is a sentence', not got['drawn'] and 'could not be downloaded' in got['empty'], got)


def check(c, lab, base):
    check_outlook(c, lab, base, 'c610p')
