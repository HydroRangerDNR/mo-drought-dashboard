"""The soil moisture skyline against the map itself: every county's shares and rank are worked out again from the map's
shapes (views/soil.geojson, 0.05-degree squares) and the county shapes, and compared with the chart's table, its titles
and the cards. The titles of weeks unlike today's (no county dry, every county dry) are read from made-up files."""
import json
import re
import urllib.request

STEP = 0.05          # degrees, the side of a map square
TOLERANCE = 4        # percent of a county: the page's county shapes are simplified, so a square on the border may move
TITLE_MAX = 95       # as in ui_dock.py

# The chart's words for a made-up soil.json: [place's fips, name and data] -> its title and note.
BUILD = '''async ([fips, name, soil]) => {
  const { build } = await import('./js/dock/soil.js');
  const [meta, shapes] = await Promise.all(['meta.json', 'counties.geojson'].map(async (file) =>
    (await fetch(`data/${file}`)).json()));
  const counties = new Map(shapes.features.map((f) => [f.properties.fips, f.properties]));
  const { title, note } = build({ fips, name, statewide: fips === '29000', counties, meta, width: 1390, height: 135 }, [soil]);
  return { title, note };
}'''


def fetch(base, path):
    with urllib.request.urlopen(f'{base}data/{path}') as answer:
        return json.load(answer)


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


def squares(view):
    """The middle and class of every map square: [(lon, lat, class)]."""
    out = []
    for f in view['features']:
        for ring in rings_of(f['geometry']):
            xs, ys = [p[0] for p in ring], [p[1] for p in ring]
            for i in range(round((max(xs) - min(xs)) / STEP)):
                out.append((min(xs) + (i + 0.5) * STEP, (min(ys) + max(ys)) / 2, f['properties']['cls']))
    return out


def shares_by_county(base):
    cells = squares(fetch(base, 'views/soil.geojson'))
    out = {}
    for f in fetch(base, 'counties.geojson')['features']:
        x0, y0, x1, y1 = f['properties']['bbox']
        rings = rings_of(f['geometry'])
        found = [k for x, y, k in cells if x0 <= x <= x1 and y0 <= y <= y1 and inside(rings, x, y)]
        out[f['properties']['fips']] = [100 * found.count(k) / len(found) for k in range(6)] if found else None
    return out


def ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def county_title(name, share, rank, tied, count):
    """What a county's title must say, from its numbers."""
    alike = f", as in {tied} other {'county' if tied == 1 else 'counties'}" if tied else ''
    if share == 100:
        return f'All the soil in {name} is in its driest 10%{alike}'
    if share == 0:
        return f'No soil in {name} is in its driest 10%{alike}'
    place = 'the' if rank == 1 else ordinal(rank)
    return f"{share:.0f}% of {name}'s soil is in its driest 10%, {'tied for ' if tied else ''}{place} most of {count} counties"


def check_other_weeks(c, lab, base):
    """The titles of weeks unlike today's, for the longest county name."""
    names = {f['properties']['fips']: f['properties']['county_name'] for f in fetch(base, 'counties.geojson')['features']}
    longest = max(names, key=lambda f: len(names[f]))
    order = [longest] + [f for f in names if f != longest]

    def week(shares):
        """soil.json for counties with these shares (percent in the driest 10%, the largest first)."""
        return {'date': '2026-07-04', 'counties': [
            {'fips': f, 'rank': 1 + sum(1 for s in shares if s > share), 'tied': shares.count(share) - 1, 'percent': round(share),
             'driest10': share, 'shares': [0, share, 100 - share, 0, 0, 0]} for f, share in zip(order, shares)]}

    n = len(names)
    cases = [
        ('no county dry', [0] * n, 'No county has soil in its driest 10% for the time of year',
         f'No soil in {names[longest]} is in its driest 10%, as in {n - 1} other counties'),
        ('every county wholly dry', [100] * n, 'All the soil in Missouri is in its driest 10% for the time of year',
         f'All the soil in {names[longest]} is in its driest 10%, as in {n - 1} other counties'),
        ('some dry soil in every county', [100] * 27 + [40] * (n - 27),
         'Every county has soil in its driest 10%. In 27, all of it is',
         f'All the soil in {names[longest]} is in its driest 10%, as in 26 other counties'),
        ('some in every county, none wholly', [60] * n, 'Every county has soil in its driest 10% for the time of year', None),
        ('one county dry', [3] + [0] * (n - 1), f'1 county has soil in its driest 10%. In {n - 1}, none is',
         f"3% of {names[longest]}'s soil is in its driest 10%, the most of {n} counties"),
        ('one wholly dry', [100] + [20] * 4 + [0] * (n - 5),
         f'In 1 county all the soil is in its driest 10%. In {n - 5}, none is',
         f'All the soil in {names[longest]} is in its driest 10%'),
    ]
    wrong = []
    for name, shares, state_title, own_title in cases:
        state = lab.page.evaluate(BUILD, ['29000', 'Missouri', week(shares)])['title']
        own = lab.page.evaluate(BUILD, [longest, names[longest], week(shares)])['title']
        if state != state_title or own_title not in (None, own) or max(len(state), len(own)) > TITLE_MAX:
            wrong.append((name, state, own))
    c.check('soil: the titles of other weeks say what their numbers say, and fit', not wrong, wrong[:3])

    gap = lab.page.evaluate(BUILD, [order[-1], names[order[-1]], week([90, 40] * 57)])     # one county short
    c.check('soil: a county the map has no values in is named, and the others are counted',
            gap['title'].startswith(f'No soil moisture values in {names[order[-1]]} today')
            and f'{n - 1} counties with values' in gap['note'], gap)


def check(c, lab, base):
    check_other_weeks(c, lab, base)
    state = lab.build('soil')
    if not fetch(base, 'dock/soil.json')['counties']:       # NASA's map could not be read and no older one is saved
        c.check('soil: a sentence while there is no soil map', 'not available today' in (state['empty'] or ''), state)
        return
    rows = state['table']['rows']            # rank, county, fips, driest 10%, then the six classes
    want = shares_by_county(base)
    c.check('soil: one column for each county the map has values in',
            sorted(r[2] for r in rows) == sorted(f for f in want if want[f]),
            len(rows))
    c.check('soil: every column adds up to 100%', all(abs(sum(r[4:]) - 100) <= 0.3 for r in rows))
    off = [(r[1], r[4:], want[r[2]]) for r in rows
           if any(abs(a - b) > TOLERANCE for a, b in zip(r[4:], want[r[2]]))]
    c.check("soil: the columns are the map's own shares of each county", not off, off[:2])
    dry = [r[3] for r in rows]
    c.check('soil: the driest 10% is the two driest classes', all(abs(r[3] - r[4] - r[5]) <= 0.101 for r in rows))
    c.check('soil: sorted from the largest share in the driest 10% to the smallest', dry == sorted(dry, reverse=True), dry[:5])
    ranks = [1 + sum(1 for d in dry if d > own) for own in dry]
    c.check('soil: the ranks count the counties with a larger share', ranks == [r[0] for r in rows])
    whole, none = dry.count(100), dry.count(0)
    numbers = [int(n) for n in re.findall(r'\b\d+\b(?!%)', state['title'])]
    want_numbers = [] if len(rows) in (whole, none) else [n for n in (whole or (len(rows) - none if none else 0), none) if n]
    c.check('soil: the statewide title counts the counties in the chart', numbers == want_numbers, (state['title'], want_numbers))
    panels = fetch(base, 'panels.json')
    names = {f['properties']['fips']: f['properties']['county_name'] for f in fetch(base, 'counties.geojson')['features']}
    wrong = []
    for rank, _, fips, share, *_ in rows:
        title, tied = lab.build('soil', fips)['title'], dry.count(share) - 1
        place = 'Last' if share == 0 else ordinal(rank)
        card = f'>{place}, tied with {tied}<' if tied else f'>{place} of {len(rows)}<'
        ranked = tied == len(rows) - 1 or card in panels[fips]['soil']['nums_html']     # no rank when all are the same
        if title != county_title(names[fips], share, rank, tied, len(rows)) or not ranked:
            wrong.append((title, rank, share, tied))
    c.check('soil: the title of each county has its share and rank, and its card the same', not wrong, wrong[:3])
