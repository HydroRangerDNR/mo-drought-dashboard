"""The evaporative demand ladder: the past 1 and 4 weeks against the plan indices (another download of the same index,
f_scorecard.py), the past 2 weeks against the map's own classes, the Missouri average and range against the counties, and
the words of the title against the numbers, today's and those of other weather (made-up files, for the longest county
name). Downloads that ended on different days are not compared."""
import datetime as dt
import json
import re
import urllib.request
from statistics import NormalDist

STEP = 0.4                                       # of the z-score: the pipeline's "at least one map class"
FLOORS = [98, 95, 90, 80, 20, 0]                 # percentile where each class of the map begins, class 0 first
NAMES = ['Past 12 months', 'Past 9 months', 'Past 6 months', 'Past 12 weeks', 'Past 8 weeks', 'Past 4 weeks', 'Past 2 weeks',
         'Past week']
TITLE_MAX = 95                                   # as in ui_dock.py
SQUARE = 0.05                                    # degrees, the side of a map square
# What the title says: by the turn since the past 4 weeks and the level of the past week on the map's scale.
SAID = {('up', 'high'): 'is getting thirstier', ('up', 'normal'): 'is thirstier lately',
        ('up', 'low'): 'is thirstier but still low', ('steady', 'high'): 'has stayed thirsty',
        ('steady', 'normal'): 'is as thirsty as usual', ('steady', 'low'): 'is less thirsty than usual',
        ('down', 'high'): 'is thirsty but easing', ('down', 'normal'): 'is less thirsty lately',
        ('down', 'low'): 'is getting less thirsty'}

# The chart's words for a made-up eddi.json: [name, data] -> its title, note and labels.
BUILD = '''async ([name, eddi]) => {
  const { build } = await import('./js/dock/eddi.js');
  const meta = await (await fetch('data/meta.json')).json();
  const { title, note, config } = build({ fips: '29027', name, statewide: false, meta, width: 1390, height: 135 }, [eddi]);
  return { title, note, labels: config.data.labels };
}'''


def fetch(base, path):
    with urllib.request.urlopen(f'{base}data/{path}') as answer:
        return json.load(answer)


def title_of(name, turn, week, period='past week'):
    """What the title must say, from the past week's percentile. period: 'week to Dec 10' for a ladder older than the map."""
    level = 'high' if week >= 80 else 'low' if week < 20 else 'normal'
    return f'Air over {name} {SAID[turn, level]}: {period} ' + \
        (f'below {int(100 - week)} of 100 years' if level == 'low' else f'topped {int(week)} of 100 years')


def z_range(percentile):
    """The z-scores a percentile of the chart can stand for: it is cut down to 0.1, which is a wide range near 0 and 100."""
    return tuple(NormalDist().inv_cdf(min(max(p, 0.001), 99.999) / 100) for p in (percentile, percentile + 0.1))


def rings_of(geometry):
    parts = geometry['coordinates'] if geometry['type'] == 'MultiPolygon' else [geometry['coordinates']]
    return [ring for part in parts for ring in part]


def inside(rings, x, y):
    hit = False
    for ring in rings:
        for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
            if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
                hit = not hit
    return hit


def classes_by_county(base, counties):
    """{fips: (lowest, highest class index of the map's squares in the county)}."""
    cells = []
    for f in fetch(base, 'views/eddi.geojson')['features']:
        for ring in rings_of(f['geometry']):
            xs, ys = [p[0] for p in ring], [p[1] for p in ring]
            for i in range(round((max(xs) - min(xs)) / SQUARE)):
                cells.append((min(xs) + (i + 0.5) * SQUARE, (min(ys) + max(ys)) / 2, f['properties']['cls']))
    out = {}
    for f in counties:
        x0, y0, x1, y1 = f['properties']['bbox']
        rings = rings_of(f['geometry'])
        found = [k for x, y, k in cells if x0 <= x <= x1 and y0 <= y <= y1 and inside(rings, x, y)]
        if found:
            out[f['properties']['fips']] = (min(found), max(found))
    return out


def check_other_weather(c, lab, names):
    """Every title the chart can have, for the longest county name, and an old download beside a newer map."""
    longest = max(names, key=len)

    def file(turn, week, map_date='2026-07-04'):
        place = {'pct': [50.0] * 7 + [week], 'turn': turn}
        return {'date': '2026-07-04', 'map_date': map_date, 'windows': [n.replace('Past ', '') for n in NAMES],
                'places': {'29000': place, '29027': place}}

    wrong = []
    for turn in ('up', 'steady', 'down'):
        for week in (98.4, 80.0, 79.9, 50.0, 20.0, 19.9, 1.5):
            title = lab.page.evaluate(BUILD, [longest, file(turn, week)])['title']
            late = lab.page.evaluate(BUILD, [longest, file(turn, week, '2026-07-20')])['title']
            if title != title_of(longest, turn, week) or late != title_of(longest, turn, week, 'week to Jul 4') \
                    or max(len(title), len(late)) > TITLE_MAX:
                wrong.append((len(title), title, late))
    c.check('eddi: every title there can be says its level and direction, and fits', not wrong, wrong[:3])
    same, old = (lab.page.evaluate(BUILD, [longest, file('up', 90, day)]) for day in ('2026-07-04', '2026-07-20'))
    c.check('eddi: the note has the date, and only a ladder as new as the map marks the map in it',
            'Jul 4' in same['note'] and any('(map)' in label for label in same['labels'])
            and not any('(map)' in label for label in old['labels']), (same, old))


def check(c, lab, base):
    shapes = fetch(base, 'counties.geojson')['features']
    names = {f['properties']['fips']: f['properties']['county_name'] for f in shapes}
    check_other_weather(c, lab, names.values())
    ladder = fetch(base, 'dock/eddi.json')
    charts = {fips: lab.build('eddi', fips) for fips in names}
    if not ladder['date']:                       # NOAA's files could not be read and no older ones are saved
        c.check('eddi: a sentence for every county while there is no data',
                all('not available' in (chart['empty'] or '') for chart in charts.values()), next(iter(charts.values())))
        return
    panels = fetch(base, 'panels.json')
    end = dt.date.fromisoformat(ladder['date'])
    day = f'{end:%b} {end.day}'                  # as the cards and the legend write it: "Dec 26"
    drawn = {fips: chart for fips, chart in charts.items() if chart['drawn']}
    c.check('eddi: a ladder for 100 counties or more', len(drawn) >= 100, len(drawn))
    c.check('eddi: eight lengths of time, the longest first',
            all([r[0] for r in d['table']['rows']] == NAMES for d in drawn.values()))
    pct = {fips: [r[1] for r in d['table']['rows']] for fips, d in drawn.items()}

    wrong = []
    for fips, values in pct.items():
        text = re.sub(r'<[^>]+>', '|', panels[fips]['plan']['nums_html'])
        for weeks, value in (('1 week ', values[7]), ('4 weeks ', values[5])):
            found = re.search(r'Evaporative demand \(EDDI\)\|+' + weeks + f'to {day}' + r'\|+(\d+)\w\w percentile', text)
            if found and int(found.group(1)) != int(value):
                wrong.append((fips, weeks, found.group(1), value))
    c.check('eddi: the past 1 and 4 weeks are those of the plan indices', not wrong, wrong[:3])

    # A county's average lies between the lowest and the highest class the map shows in it. One class is allowed on either
    # side: the average is of nine sample points, and the page's county shapes are simplified.
    if ladder['date'] == ladder['map_date']:
        on_map = classes_by_county(base, shapes)
        own = {fips: next(i for i, floor in enumerate(FLOORS) if values[6] >= floor) for fips, values in pct.items()}
        far = [(names[f], own[f], on_map[f]) for f in own if f in on_map and not on_map[f][0] - 1 <= own[f] <= on_map[f][1] + 1]
        c.check('eddi: the past 2 weeks agree with the map', len(on_map) >= 100 and not far, (len(on_map), far[:3]))

    state = lab.build('eddi')
    for i, row in enumerate(state['table']['rows']):
        ends = list(zip(*(z_range(values[i]) for values in pct.values())))     # the counties' lower ends, and their upper ends
        average = [100 * NormalDist().cdf(sum(z) / len(z)) for z in ends]
        column = [v[i] for v in pct.values()]
        c.check(f'eddi: {row[0]}: the Missouri average and the range are those of the counties',
                average[0] - 0.3 <= row[1] <= average[1] + 0.3 and row[1] == row[2] and row[3:] == [min(column), max(column)], (row, average))

    wrong, period = [], 'past week' if ladder['date'] == ladder['map_date'] else f'week to {day}'
    for fips, chart in {**drawn, '29000': state}.items():
        values = [r[1] for r in chart['table']['rows']]
        (week, week_most), (before, before_most) = z_range(values[7]), z_range(values[5])
        least, most = week - before_most - 0.01, week_most - before + 0.01      # the change, as far as the percentiles tell
        turns = [turn for turn, can_be in (('up', most >= STEP), ('down', least <= -STEP), ('steady', least < STEP and most > -STEP)) if can_be]
        if chart['title'] not in [title_of(names.get(fips, 'Missouri'), turn, values[7], period) for turn in turns]:
            wrong.append((chart['title'], round(least, 2), round(most, 2), values[7]))
    c.check('eddi: every title says the direction and the level of its own numbers', not wrong, wrong[:3])
