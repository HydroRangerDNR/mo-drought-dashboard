"""The soil moisture skyline against the map itself: every county's shares and rank are worked out again from the map's
shapes (views/soil.geojson, 0.05-degree squares) and the county shapes, and compared with the chart's table."""
import json
import re
import urllib.request

STEP = 0.05          # degrees, the side of a map square
TOLERANCE = 4        # percent of a county: the page's county shapes are simplified, so a square on the border may move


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


def check(c, lab, base):
    state = lab.build('soil')
    rows = state['table']['rows']            # rank, county, fips, then the six classes
    want = shares_by_county(base)
    c.check('soil: one column for each county the map has values in',
            sorted(r[2] for r in rows) == sorted(f for f in want if want[f]),
            len(rows))
    c.check('soil: every column adds up to 100%', all(abs(sum(r[3:]) - 100) <= 0.3 for r in rows))
    off = [(r[1], r[3:], want[r[2]]) for r in rows
           if any(abs(a - b) > TOLERANCE for a, b in zip(r[3:], want[r[2]]))]
    c.check("soil: the columns are the map's own shares of each county", not off, off[:2])
    dry = [round(r[3] + r[4], 1) for r in rows]
    c.check('soil: sorted from the driest county to the wettest', dry == sorted(dry, reverse=True), dry[:5])
    keys = [tuple(round(sum(r[3:3 + n]), 1) for n in (2, 1, 3, 4, 5)) for r in rows]
    ranks = [1 + sum(1 for k in keys if k > key) for key in keys]
    c.check('soil: the ranks count the drier counties', ranks == [r[0] for r in rows])
    whole, none = sum(1 for d in dry if d == 100), sum(1 for d in dry if d == 0)
    numbers = [int(n) for n in re.findall(r'\b\d+\b(?!%)', state['title'])]
    want_numbers = [] if none == len(rows) else [whole or len(rows) - none, none]
    c.check('soil: the statewide title counts the counties in the chart', numbers == want_numbers, (state['title'], want_numbers))
    panels = fetch(base, 'panels.json')
    wrong = []
    for rank, name, fips, *shares in rows:
        title = lab.build('soil', fips)['title']
        place = re.search(r'the ((?:(\d+)\w\w )?(driest|wettest)) soil', title)
        n = int(place.group(2) or 1)
        expect = rank if place.group(3) == 'driest' else 1 + sum(1 for r in ranks if r > rank)
        card = re.search(f'>(tied for )?{place.group(1)} of {len(rows)}<', panels[fips]['soil']['nums_html'].lower())
        tied = ranks.count(rank) > 1
        if n != expect or ('ties for' in title) != tied or not card or bool(card.group(1)) != tied:
            wrong.append((name, title, rank))
    c.check('soil: the title of each county has its rank, and its card the same', not wrong, wrong[:3])
