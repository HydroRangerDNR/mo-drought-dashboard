"""Checks of the hazards chart (site/js/dock/haz.js) against the map: each county's share of the drought risk area is
measured again from the shapes the map draws (views/haz.geojson) at points spread over the county, its Drought Monitor
category is the one the county layer has, and the counts in the title are counted again. The area itself is compared with
the severe drought of the Drought Monitor it is drawn from. The words for no risk area, for an outlook that has passed and
for no data are checked with made-up files; when today's outlook could not be downloaded or has passed, only its sentence and
those are checked."""
import re

from dock_checks.c610p import fetch, in_shape

NAMES = {None: 'No Drought Monitor data', -1: 'No dryness', 0: 'Abnormally dry (D0)', 1: 'Moderate drought (D1)',
         2: 'Severe drought (D2)', 3: 'Extreme drought (D3)', 4: 'Exceptional drought (D4)'}
MADE_UP = '''async ([fips, change]) => {
  const { build } = await import('./js/dock/haz.js');
  const { loadJSON } = await import('./js/data.js');
  const [meta, shapes] = await Promise.all(['meta.json', 'counties.geojson'].map((f) => loadJSON(f)));
  const counties = new Map(shapes.features.map((f) => [f.properties.fips, f.properties]));
  const file = { today: change.today || '2098-12-30', start: '2099-01-01', end: '2099-01-05', counties: {} };
  if (!change.none) counties.forEach((_, f) => { file.counties[f] = { in: true, share: 100, now: 2, ...change.every }; });
  const county = counties.get(fips) || null;
  const spec = build({ view: 'haz', fips, statewide: !county, county, counties, meta, phone: false, print: false,
    name: county ? county.county_name : 'Missouri', width: 1352, height: 150 }, [file]);
  return { title: spec.title, empty: spec.empty, drawn: Boolean(spec.config), summary: spec.summary };
}'''


def share_of(county, risk):
    """Percent of about 400 points inside the county that are in the risk area as the map draws it, and how far that can be
    from the share of the area itself: the map's cells are 0.05 degrees wide, about 60 to a county."""
    x0, y0, x1, y1 = county['properties']['bbox']
    points = [(x0 + (i + 0.5) * (x1 - x0) / 20, y0 + (j + 0.5) * (y1 - y0) / 20) for i in range(20) for j in range(20)]
    inside = [p for p in points if in_shape(*p, county['geometry'])]
    cells = (x1 - x0) * (y1 - y0) * len(inside) / 400 / 0.05 ** 2
    return 100 * sum(any(in_shape(*p, f['geometry']) for f in risk) for p in inside) / len(inside), 110 / cells ** 0.5


def severe_by_week(base):
    """{week: {fips: percent in D2 to D4}} of the last three Drought Monitors (chart.json)."""
    chart = fetch(base, 'chart.json').get('Drought') or {'weeks': [], 'places': {}}
    worse = [s['name'] for s in chart['series'] if s['name'][:2] in ('D2', 'D3', 'D4')] if chart['weeks'] else []
    return {week: {fips: sum((series.get(name) or [0] * len(chart['weeks']))[i] or 0 for name in worse)
                   for fips, series in chart['places'].items() if fips != '29000'}
            for i, week in list(enumerate(chart['weeks']))[-3:]}


def check(c, lab, base):
    facts = lab.build('haz')
    if facts['empty']:
        c.check('haz: without an outlook to draw there is a sentence', 'See Sources' in facts['empty'], facts['empty'])
    else:
        check_todays(c, base, facts)
    check_made_up(c, lab)


def check_todays(c, base, facts):
    table = {row[0]: row[1:] for row in facts['table']['rows']}
    counties = fetch(base, 'counties.geojson')['features']
    risk = fetch(base, 'views/haz.geojson')['features']
    c.check('haz: the table has all 115 counties', len(table) == 115, len(table))

    off = []
    for county in counties:
        name = county['properties']['county_name']
        _, inside, share = table[name]
        measured, slack = share_of(county, risk)
        if share == 'Not available':         # the map was read from NOAA's picture today: only in or out is said
            share = measured if inside == 'yes' else 0
        if abs(measured - share) > slack or (measured > slack / 2 and inside != 'yes') or (inside != 'yes' and share > 0):
            off.append((name, inside, share, round(measured, 1)))
    c.check("haz: every county's share in the risk area is what the map draws", not off, off[:5])
    wrong = [n for n in counties if table[n['properties']['county_name']][0] != NAMES[n['properties']['dm_k']]]
    c.check('haz: every county is in the group of its Drought Monitor category', not wrong,
            [n['properties']['county_name'] for n in wrong[:5]])

    # The area is drawn where the Drought Monitor (this week's or one before) has severe drought or worse. Where it follows
    # that rule (whole counties in, dry counties out), its edges must too: a map that loses the cells along the edge of the
    # area, as the one read from NOAA's picture did, has too small a share in the counties the edge crosses.
    share = {f['properties']['fips']: table[f['properties']['county_name']][2] for f in counties}
    share = {fips: v for fips, v in share.items() if v != 'Not available'}
    weeks = [week for week in severe_by_week(base).values() if len(week) == 115]
    if weeks and len(share) == 115:
        week = min(weeks, key=lambda w: sum(abs(share[f] - v) for f, v in w.items()))
        follows = all(share[f] > 90 for f, v in week.items() if v > 99.5) and all(share[f] < 10 for f, v in week.items() if v == 0)
        crossed = [share[f] - v for f, v in week.items() if 10 < v < 90]
        c.check('haz: the edge of the area is where severe drought ends on the Drought Monitor',
                not follows or not crossed or sum(crossed) / len(crossed) > -5, (follows, [round(d) for d in crossed]))

    severe = [f['properties']['county_name'] for f in counties if (f['properties']['dm_k'] or 0) >= 2]
    both = sum(table[n][1] == 'yes' for n in severe)
    said = re.search(r'reaches (?:all (\d+)|(\d+) of (\d+)) counties', facts['title'])
    if said and len(severe) > 1:
        numbers = (int(said[1]), int(said[1])) if said[1] else (int(said[2]), int(said[3]))
        c.check('haz: the title counts the counties in severe drought or worse', numbers == (both, len(severe)), (facts['title'], both, len(severe)))


def check_made_up(c, lab):
    def made(change, fips='29000'):
        return lab.page.evaluate(MADE_UP, [fips, change])
    got = made({'every': {'in': False, 'share': 0}})
    c.check('haz: no county in the area says so', got['drawn'] and got['title'].startswith('No Missouri county is in the drought risk area'), got)
    got = made({'every': {'now': None}}, '29091')
    c.check('haz: without a Drought Monitor the county title leaves it out', got['drawn'] and '(' not in got['title'], got)
    got = made({'every': {'share': 0.4, 'now': 1}}, '29091')
    c.check('haz: a county the area only touches is at its edge', 'is at the edge of the risk area' in got['title'], got)
    got = made({'today': '2099-01-06'})
    c.check('haz: an outlook that has passed is not drawn', not got['drawn'] and 'has passed' in got['empty'], got)
    got = made({'none': True})
    c.check('haz: without data there is a sentence', not got['drawn'] and 'could not be downloaded' in got['empty'], got)
