"""The How rare is this chart (site/js/dock/rare.js) against NOAA's monthly values since 1895 (charts/rare_palmer.json):
the whole record is drawn, and the title's count of dry (or wet) spells that went as far as now is counted here again,
as are the dark spells and the droughts' names. Nothing is read from data/dock/rare.json."""
import json
import re
import urllib.request

STATEWIDE = '29000'
FEW = 4          # up to this many earlier spells the title gives their number instead of "once every N years"


def fetch(base, path):
    with urllib.request.urlopen(f'{base}data/{path}') as answer:
        return json.load(answer)


def spells_as_far(values):
    """(side, [(first index, last index)]) of the runs on one side of 0 that reached -1 or +1 and went as far as the
    latest value; for a place near normal, the dry runs that reached -3."""
    now = values[-1]
    side = 'near' if abs(now) < 1 else 'dry' if now < 0 else 'wet'
    sign = 1 if side == 'wet' else -1
    limit = 3 if side == 'near' else abs(now)
    runs, run = [], []
    for i, v in enumerate(values + [0]):
        if v * sign > 0:
            run.append(i)
        elif run:
            if max(abs(values[k]) for k in run) >= limit:
                runs.append((run[0], run[-1]))
            run = []
    return side, runs


def named_droughts(values, months):
    """{years: lowest value} of the droughts: 3 or more months in a row at -3 or lower, joined when less than a year apart."""
    runs, run = [], []
    for i, v in enumerate(values + [0]):
        if v <= -3:
            run.append(i)
        elif run:
            if len(run) >= 3:
                if runs and run[0] - runs[-1][1] < 12:
                    runs[-1][1] = run[-1]
                else:
                    runs.append([run[0], run[-1]])
            run = []
    out = {}
    for a, b in runs:
        first, last = months[a][:4], months[b][:4]
        out[first if first == last else f'{first}-{last}'] = min(values[a:b + 1])
    return out


# The spells drawn dark, as the chart has them: stretches of the first dataset below (or above) 0.
DARK = '''async ([fips]) => { await window.lab.draw('rare', fips);
  const c = window.chartNow; const out = []; let run = null;
  c.data.datasets[0].data.forEach((p) => {
    if (p.y) { if (run) run[1] = p.x; else out.push(run = [p.x, p.x]); } else run = null; });
  return out; }'''


def check(c, lab, base):
    record = fetch(base, 'charts/rare_palmer.json')
    months = [w[:7] for w in record['weeks']]
    names = {f['properties']['fips']: f['properties']['county_name'] for f in fetch(base, 'counties.geojson')['features']}
    names[STATEWIDE] = 'Missouri'
    wrong_rows, wrong_titles = [], []
    for fips, place in record['places'].items():
        values = place['Palmer index']
        facts = lab.build('rare', fips)
        if facts['table']['rows'] != [[m, v] for m, v in zip(months, values)]:
            wrong_rows.append(fips)
        side, spells = spells_as_far(values)
        title, before = facts['title'], len(spells) - 1
        if side == 'near':
            droughts = named_droughts(values, months)
            good = title == f'{names[fips]} is near normal now' + (
                f'; its deepest drought since 1895 was {min(droughts, key=droughts.get)}' if droughts else '')
        elif before > FEW:
            every = round(len(values) / 12 / len(spells))
            often = f'once every {every} years' if every > 1 else 'once a year'
            good = title == f'{names[fips]} gets this {side} about {often}'
        elif before > 1:
            times = 'twice' if before == 2 else f'{before} times'
            good = title == f'{names[fips]} was this {side} only {times} before since 1895'
        elif before == 1:
            good = title.startswith(f'{names[fips]} was this {side} only once before since 1895, in ')
        else:
            good = title == f'No earlier {side} spell since 1895 got this {side} in {names[fips]}'
        if not good:
            wrong_titles.append((fips, side, len(spells), title))
    c.check(f'rare: the whole record since 1895 is drawn, for {len(record["places"])} places',
            not wrong_rows and months[0] == '1895-01', wrong_rows[:6])
    c.check('rare: the title counts the spells that went as far as now', not wrong_titles, wrong_titles[:4])

    for fips in (STATEWIDE, '29091', '29019', '29063'):
        values = record['places'][fips]['Palmer index']
        side, spells = spells_as_far(values)
        dark = [tuple(run) for run in lab.page.evaluate(DARK, [fips])]
        c.check(f'rare: the dark spells are those that went as far ({names[fips]}: {side}, {len(spells)})', dark == spells,
                [s for s in spells if s not in dark][:3])
        said = re.search(r'Deepest droughts: (.*)\.$', lab.build('rare', fips)['summary'])
        droughts = named_droughts(values, months)
        deepest = sorted(droughts, key=droughts.get)
        c.check(f'rare: the droughts named are the deepest of the record ({names[fips]})',
                said and all(d in deepest[:6] for d in said.group(1).split(', ')), (said and said.group(1), deepest[:6]))
    marks = {m['label'] for m in record['marks'] if m['label']}
    c.check('rare: the statewide droughts are the chart file\'s own marks',
            marks == set(named_droughts(record['places'][STATEWIDE]['Palmer index'], months)), sorted(marks))
    # The page may build the chart before it knows its height: the names' row must not depend on it.
    lab.draw('rare', STATEWIDE, height=40)
    room = lab.js('const y = window.chartNow.scales.y; const v = window.chartNow.data.datasets[1].data.map((p) => p.y);'
                  'return y.bottom - y.getPixelForValue(Math.min(...v));')
    c.check('rare: the row of drought names takes 16 px of the plot, whatever height was passed', abs(room - 16) < 1, room)
    empty = lab.page.evaluate("async () => (await import('./js/dock/rare.js')).build({ fips: '29027', name: 'Callaway County' }, [null, null])")
    c.check('rare: without its files the chart says so in a sentence', bool(empty.get('empty')) and not empty.get('config'), empty)
