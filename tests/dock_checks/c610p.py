"""Checks of the outlook charts (site/js/dock/outlook.js) against the other files of the site, for all four outlook views
(c814p.py, c610t.py and c814t.py call check_outlook too):

- every county's words in the chart's table are the row of its own card (panels.json, written by the notebook's code);
- its class is the color the map draws at the county's center (views/<view>.geojson);
- normal rain and temperature are recomputed from the monthly normals (pipeline/cache, when this checkout has it);
- the title, the words and the chart itself for outlooks today's data does not have: drier or colder, equal chances,
  counties that disagree, an outlook that has passed, and no data.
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


# Builds a chart from made-up outlooks: steps of the view and the other view, and which counties are at which step.
MADE_UP = '''async ([view, fips, change]) => {
  const { build } = await import('./js/dock/outlook.js');
  const { loadJSON } = await import('./js/data.js');
  const [meta, shapes, real] = await Promise.all(['meta.json', 'counties.geojson', 'dock/outlook.json'].map((f) => loadJSON(f)));
  const counties = new Map(shapes.features.map((f) => [f.properties.fips, f.properties]));
  const file = structuredClone(real);
  if (change.today) file.today = change.today;
  if (change.none) { file.periods = {}; file.counties = {}; file.most = {}; file.steps[view] = []; }
  Object.entries(change.steps || {}).forEach(([key, steps]) => {
    file.steps[key] = steps;
    file.most[key] = change.most || 0;
    Object.keys(file.counties).forEach((f, i) => { file.counties[f][key] = i % steps.length; });
  });
  const county = counties.get(fips) || null;
  const spec = build({ view, fips, statewide: !county, county, counties, meta, phone: false, print: false,
    name: county ? county.county_name : 'Missouri', width: 1352, height: 150 }, [file]);
  return { title: spec.title, empty: spec.empty, drawn: Boolean(spec.config), summary: spec.summary,
    range: spec.config && [spec.config.options.scales.y.min, spec.config.options.scales.y.max] };
}'''


def step(side, lo, hi, words, cls):
    way = {1: 'above', -1: 'below'}.get(side)
    return {'side': side, 'lo': lo, 'hi': hi, 'words': words, 'cls': cls, 'chance': f'{lo}-{hi}% chance of {way} normal' if way else ''}


def check_outlook(c, lab, base, view):
    data = fetch(base, 'dock/outlook.json')
    panels = fetch(base, 'panels.json')
    shapes = fetch(base, f'views/{view}.geojson')['features']
    counties = [f['properties'] for f in fetch(base, 'counties.geojson')['features']]
    classes = [label for _, label in fetch(base, 'meta.json')['view_classes'][view]]
    facts = lab.build(view)
    table = {row[0]: row[1:] for row in facts['table']['rows']}
    c.check(f'{view}: the table has all 115 counties', len(table) == 115, len(table))
    period = re.search(r'outlook (.+)', facts['table']['columns'][1]).group(1)

    wrong = []
    for county in counties:
        words, chance = table[county['county_name']][:2]
        said = words if chance == 'even odds' else f'{words} ({chance})'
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

    # Outlooks that today's data does not have.
    up, down = ('wetter', 'drier') if view.endswith('p') else ('warmer', 'colder')
    even = {'side': 0, 'lo': None, 'hi': None, 'words': 'Equal chances', 'chance': '', 'cls': 2}
    low, high = step(-1, 33, 40, f'Leans {down}', 1), step(-1, 60, 70, f'Likely {down}', 0)

    def made(change, fips='29000'):
        return lab.page.evaluate(MADE_UP, [view, fips, change])
    got = made({'steps': {view: [high], OTHER[view]: [low]}})
    c.check(f'{view}: {down} outlooks hang below the line', f'is likely {down} for' in got['title'] and 'lower odds' in got['title']
            and got['range'][0] < 33 - (70 - 33) and got['range'][1] < 50, got)
    got = made({'steps': {view: [even], OTHER[view]: [even]}}, '29027')
    c.check(f'{view}: equal chances say so', 'Callaway County could go either way for' in got['title'] and got['drawn'], got)
    got = made({'steps': {view: [low, even, step(1, 40, 50, f'Leans {up}', 3)]}})
    c.check(f'{view}: counties that disagree are counted', 'Missouri is split' in got['title'] and f'39 lean {down}' in got['title'].replace('38 lean', '39 lean'), got)
    got = made({'today': '2099-01-01'})
    c.check(f'{view}: an outlook that has passed is not drawn', not got['drawn'] and 'has passed' in got['empty'], got)
    got = made({'none': True})
    c.check(f'{view}: without data there is a sentence', not got['drawn'] and 'could not be downloaded' in got['empty'], got)


def check(c, lab, base):
    check_outlook(c, lab, base, 'c610p')
