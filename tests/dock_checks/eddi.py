"""The evaporative demand ladder: the past 1 and 4 weeks against the plan indices (another download of the same index,
f_scorecard.py), the past 2 weeks against the map's own classes, the Missouri average and range against the counties, and
the direction in the title against the numbers. Downloads that ended on different days are not compared."""
import datetime as dt
import json
import re
import urllib.request
from statistics import NormalDist

STEP = 0.4                                       # of the z-score: the pipeline's "at least one map class"
FLOORS = [98, 95, 90, 80, 20, 0]                 # percentile where each class of the map begins, class 0 first
NAMES = ['Past 12 months', 'Past 9 months', 'Past 6 months', 'Past 12 weeks', 'Past 8 weeks', 'Past 4 weeks', 'Past 2 weeks',
         'Past week']


def fetch(base, path):
    with urllib.request.urlopen(f'{base}data/{path}') as answer:
        return json.load(answer)


def class_at(view, x, y):
    for f in view['features']:
        for part in f['geometry']['coordinates']:
            xs, ys = [p[0] for p in part[0]], [p[1] for p in part[0]]
            if min(xs) <= x < max(xs) and min(ys) < y <= max(ys):
                return f['properties']['cls']
    return None


def check(c, lab, base):
    counties = {f['properties']['fips']: f['properties'] for f in fetch(base, 'counties.geojson')['features']}
    panels, view = fetch(base, 'panels.json'), fetch(base, 'views/eddi.geojson')
    end = dt.date.fromisoformat(fetch(base, 'dock/eddi.json')['date'])
    day = f'{end:%b} {end.day}'                  # as the cards and the legend write it: "Dec 26"
    charts = {fips: lab.build('eddi', fips) for fips in counties}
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

    far, same_day = [], f'2 weeks to {day}<' in fetch(base, 'legend.json')['eddi']
    for fips, values in pct.items():
        k = class_at(view, counties[fips]['cx'], counties[fips]['cy'])
        own = next(i for i, floor in enumerate(FLOORS) if values[6] >= floor)
        if same_day and k is not None and abs(k - own) > 1:   # the map's class at the county's middle; the chart has its average
            far.append((fips, k, own))
    c.check('eddi: the past 2 weeks agree with the map', not far, far[:3])

    state = lab.build('eddi')
    z = {fips: [NormalDist().inv_cdf(v / 100) for v in values] for fips, values in pct.items()}
    for i, row in enumerate(state['table']['rows']):
        average = 100 * NormalDist().cdf(sum(v[i] for v in z.values()) / len(z))
        column = [v[i] for v in pct.values()]
        c.check(f'eddi: {row[0]}: the Missouri average and the range are those of the counties',
                abs(row[1] - average) <= 0.3 and row[1] == row[2] and row[3:] == [min(column), max(column)], (row, average))

    turned = []
    for fips, chart in {**drawn, '29000': state}.items():
        values = [r[1] for r in chart['table']['rows']]
        change = NormalDist().inv_cdf(values[7] / 100) - NormalDist().inv_cdf(values[5] / 100)
        said = 'up' if re.search(r'getting thirstier|thirstier lately', chart['title']) else \
            'down' if re.search(r'easing|less thirsty', chart['title']) else 'steady'
        expect = 'up' if change > STEP else 'down' if change < -STEP else 'steady'
        if said != expect and abs(abs(change) - STEP) > 0.03:      # percentiles are cut to 0.1, so an exact tie may differ
            turned.append((fips, chart['title'], round(change, 2)))
        past_week = f'topped {int(values[7])} of 100' if values[7] >= 20 else f'lower than {int(100 - values[7])} of 100'
        if past_week not in chart['title']:
            turned.append((fips, chart['title'], values[7]))
    c.check('eddi: every title says the direction and the past week of its own numbers', not turned, turned[:3])
