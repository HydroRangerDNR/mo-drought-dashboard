"""The drought forecast chart (site/js/dock/dcast.js) against the USGS values themselves.

The classes are worked out here again from the percentiles in views/dcast.geojson (pd_w1 to pd_w13) and dcast/sites.json
(observed, lo, hi), with USGS's own breaks, and compared with every cell of the chart's table, the counts in its
description, its titles and the order of the streamgages. A copy of the data with values taken out checks that a missing
forecast is never counted as "no drought"."""
import json
import re
import urllib.request
from collections import Counter

from dock_lab import open_lab

STATE = '29000'
WEEKS = range(13)
NAMES = {'extreme': 'Extreme', 'severe': 'Severe', 'moderate': 'Moderate', 'none': 'No drought', None: 'No value'}
MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November',
          'December']


def fetch(base, path):
    with urllib.request.urlopen(f'{base}data/{path}') as answer:
        return json.load(answer)


def usgs_class(p):
    if p is None:
        return None
    return 'extreme' if p < 5 else 'severe' if p < 10 else 'moderate' if p < 20 else 'none'


def is_dry(p):
    return p is not None and p < 20


def part_of_month(iso):
    _, month, day = (int(x) for x in iso.split('-'))
    return ('early ' if day <= 10 else 'mid-' if day <= 20 else 'late ') + MONTHS[month - 1]


def check_state(c, lab, percentiles, observed, weeks):
    facts = lab.build('dcast', STATE)
    rows = {r[1]: r for r in facts['table']['rows']}
    wrong = [site for site, pd in percentiles.items()
             if site not in rows or rows[site][3:] != [NAMES[usgs_class(p)] for p in [observed[site]] + pd]]
    c.check('dcast: every streamgage has its category in every week', not wrong and len(rows) == len(percentiles), wrong[:3])
    counts = [sum(is_dry(pd[w]) for pd in percentiles.values()) for w in WEEKS]
    known = [sum(pd[w] is not None for pd in percentiles.values()) for w in WEEKS]
    said = [int(n) for n in re.findall(r'(\d+) on \w', facts['summary'])]
    c.check('dcast: the counts in drought by week are the data\'s', said == counts, (said, counts))
    top = max(counts)
    peak = counts.index(top)
    if ' to peak in ' in facts['title']:
        c.check('dcast: the title names the peak week and its count',
                facts['title'].endswith(f'in {part_of_month(weeks[peak])}, at {top} of {known[peak]} gages'), facts['title'])
    else:
        numbers = [int(n) for n in re.findall(r'\b\d+\b', re.sub(r'[A-Z][a-z]{2} \d+', '', facts['title']))]
        c.check('dcast: the numbers in the title are the data\'s', set(numbers) <= set(counts + known), facts['title'])
    c.check('dcast: a dot points at its streamgage on the map, and back', lab.page.evaluate('''async (site) => {
      await window.lab.draw("dcast", "29000");
      const { build } = await import("./js/dock/dcast.js"); const { loadJSON } = await import("./js/data.js");
      const place = { view: "dcast", fips: "29000", statewide: true, name: "Missouri", width: 1390, height: 135 };
      const spec = build(place, [await loadJSON("dock/dcast.json"), await loadJSON("dcast/sites.json")]);
      const found = spec.elementsOf({ point: site });
      return found.length === 14 && found.every((e) => spec.placeOf(e).point === site);
    }''', next(iter(percentiles))))


def check_counties(c, lab, percentiles, observed, sites, fips_of):
    gages = Counter(fips_of.values())
    wrong = []
    for fips in lab.page.evaluate('window.lab.counties'):
        facts = lab.build('dcast', fips)
        if not gages[fips]:
            if 'has no forecast gage' not in facts['title'] or len(facts['table']['rows']) != len(percentiles):
                wrong.append((fips, facts['title']))
            continue
        own = [s for s, f in fips_of.items() if f == fips]
        weeks_dry = {s: sum(map(is_dry, percentiles[s])) for s in own}
        site = next((s for s in own if facts['summary'].startswith(sites[s]['name'])), None)
        rows = facts['table']['rows']
        if site is None or weeks_dry[site] != max(weeks_dry.values()):
            wrong.append((fips, 'not its driest streamgage', facts['title']))
        elif len(own) > 1 and f'Driest of {len(own)} ' not in facts['title']:
            wrong.append((fips, 'does not say it is one of several', facts['title']))
        elif rows[0][2] != NAMES[usgs_class(observed[site])] or [r[2:] for r in rows[1:]] != [
                [NAMES[usgs_class(v)] for v in triple]
                for triple in zip(percentiles[site], sites[site]['lo'], sites[site]['hi'])]:
            wrong.append((fips, 'categories or ranges differ from the data'))
        elif not weeks_dry[site] and not re.search(r'No drought is forecast|out of drought', facts['title']):
            wrong.append((fips, facts['title']))
        elif weeks_dry[site] == 13 and 'in drought all 13 weeks' not in facts['title']:
            wrong.append((fips, facts['title']))
        elif re.search(r'in drought in (\d+) of', facts['title']) and f'in drought in {weeks_dry[site]} of the next 13 weeks' not in facts['title']:
            wrong.append((fips, facts['title']))
    c.check('dcast: each county shows its driest forecast streamgage and its ranges, or says it has none', not wrong, wrong[:4])


def check_missing(c, lab, base, percentiles):
    """The chart with one streamgage's week 1 and another's ranges taken out, then with no forecast at all."""
    dry = [s for s, pd in percentiles.items() if is_dry(pd[0])]
    data = fetch(base, 'dcast/sites.json')
    layout = fetch(base, 'dock/dcast.json')
    fips = next(f for f, p in layout['places'].items() if p['site'] in dry)
    site = layout['places'][fips]['site']
    data['sites'][site]['cls'][0] = data['sites'][site]['pd'][0] = None
    data['sites'][site]['lo'] = data['sites'][site]['hi'] = [None] * 13
    page = open_lab(lab.page.context.browser, base)
    page.route('**/data/dcast/sites.json', lambda route: route.fulfill(json=data))
    build = 'async (f) => ({ ...await window.lab.draw("dcast", f) })'
    state, county = page.evaluate(build, STATE), page.evaluate(build, fips)
    row = next(r for r in state['table']['rows'] if r[1] == site)
    c.check('dcast: a missing forecast reads "No value" and is not counted',
            row[4] == 'No value' and f'forecast {len(dry) - 1} on ' in state['summary'], (row[4], state['summary'][:200]))
    c.check('dcast: a county chart without a value or ranges still draws and says "No value"',
            county['drawn'] and county['table']['rows'][1][2:] == ['No value'] * 3 and county['table']['rows'][2][3] == 'No value',
            county['table']['rows'][:3])
    c.check('dcast: no errors with values missing', not page.problems, page.problems[:3])
    page.context.close()
    page = open_lab(lab.page.context.browser, base)
    page.route('**/data/dcast/sites.json', lambda route: route.fulfill(json={'weeks': [], 'sites': {}}))
    page.route('**/data/dock/dcast.json', lambda route: route.fulfill(json={'regions': [], 'places': {}}))
    facts = page.evaluate(build, STATE)
    c.check('dcast: with no forecast at all it says so', not facts['drawn'] and 'not available' in facts['empty'], facts)
    page.context.close()


def check(c, lab, base):
    points = fetch(base, 'views/dcast.geojson')['features']
    forecast = fetch(base, 'dcast/sites.json')
    if not points:
        c.check('dcast: no forecast in the data, and the chart says so', bool(lab.build('dcast', STATE)['empty']))
        return
    percentiles = {f['properties']['id']: [f['properties'][f'pd_w{w + 1}'] for w in WEEKS] for f in points}
    fips_of = {f['properties']['id']: f['properties']['fips'] for f in points}
    observed = {s: v['observed'] for s, v in forecast['sites'].items()}
    check_state(c, lab, percentiles, observed, [w['date'] for w in forecast['weeks']])
    check_counties(c, lab, percentiles, observed, forecast['sites'], fips_of)
    check_missing(c, lab, base, percentiles)
