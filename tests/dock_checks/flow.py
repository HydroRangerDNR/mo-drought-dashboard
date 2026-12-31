"""Streamflow vs normal: the chart's numbers recomputed from the raw files of the map and the pop-ups (gages.geojson,
hydro/<site_no>.json, counties.geojson), and what is drawn looked at in the chart itself."""
import json
import math
import re
import urllib.request

LOW = ('Much below normal', 'Below normal')
HIGH = ('Above normal', 'Much above normal')
CLASS_ENDS = {'Much below normal': (0, 10), 'Below normal': (10, 25), 'Normal': (25, 75), 'Above normal': (75, 90),
              'Much above normal': (90, 100)}
JASPER, ST_LOUIS, CALLAWAY, HOWELL, BARTON = '29097', '29189', '29027', '29091', '29011'


def fetch(base, path):
    with urllib.request.urlopen(f'{base}data/{path}') as answer:
        return json.load(answer)


def miles(a, b):
    (lon1, lat1), (lon2, lat2) = [[math.radians(v) for v in p] for p in (a, b)]
    return 3958.8 * math.acos(min(1, math.sin(lat1) * math.sin(lat2) + math.cos(lat1) * math.cos(lat2) * math.cos(lon1 - lon2)))


def low_days(year):
    """'172 of the last 365 days': the days of a hydro file's year below the 25th percentile for their date."""
    days = [None if None in (v, q, top) else v < q for v, q, top in zip(year['values'], year['p25'], year['p75'])]
    known = [i for i, low in enumerate(days) if low is not None]
    whole = known[-1] - known[0] + 1 == len(known)
    low = sum(days[i] for i in known)
    return f'{low} of the last {len(known)} days' if whole else f'{low} of {len(known)} days with readings'


def reading(gage):
    """The flow in the pop-up's first line: '1,240 cubic feet per second, Dec 31, 7:30 AM'."""
    return float(gage['line1'].split(' cubic')[0].replace(',', ''))


# Every dot: its class color's band, its place on the scale, whether two overlap, and the streamgage it stands for.
DOTS = '''const c = window.chartNow; const m = c.getDatasetMeta(0).data;
  return m.map((d, i) => ({ x: c.scales.x.getValueForPixel(d.x), px: d.x, py: d.y, r: d.options.radius,
    color: d.options.backgroundColor, gage: c.data.datasets[0].data[i].gage,
    inside: d.y - d.options.radius >= c.chartArea.top && d.y + d.options.radius <= c.chartArea.bottom + 1 }));'''


def check_state(c, lab, gages, colors):
    ranked = [g for g in gages if g['flow_class'] != 'Not ranked']
    low = sum(g['flow_class'] in LOW for g in ranked)
    high = sum(g['flow_class'] in HIGH for g in ranked)
    spec = lab.build('flow')
    c.check('flow: the title counts the low and high streamgages of the map',
            spec['title'].endswith(f'rivers run low at {low} streamgages and high at {high}'), (spec['title'], low, high))
    c.check('flow: the description counts every class of the map', all(
        f"{sum(g['flow_class'] == k for g in ranked)} {k.lower()}" in spec['summary'] for k in CLASS_ENDS), spec['summary'])
    rows = {(r[0], r[1]): r for r in spec['table']['rows']}
    wrong = [g['site_name'] for g in ranked if (g['site_name'], g['county']) not in rows
             or rows[(g['site_name'], g['county'])][2:4] != [g['pctl'], g['flow_class']]
             or abs(rows[(g['site_name'], g['county'])][4] - reading(g)) > max(0.5, 0.0051 * reading(g))]
    c.check('flow: the table has the map\'s rank, class and flow of every ranked streamgage',
            len(spec['table']['rows']) == len(ranked) and not wrong, wrong[:4])
    for size, extra in (('desktop', {}), ('phone layout', {'phone': True})):
        lab.draw('flow', '29000', **extra)
        dots = lab.js(DOTS)
        by_site = {d['gage']['site_no']: d for d in dots}
        c.check(f'flow, {size}: one dot per ranked streamgage, inside the plot',
                set(by_site) == {g['site_no'] for g in ranked} and len(dots) == len(ranked) and all(d['inside'] for d in dots))
        off = [g['site_name'] for g in ranked if by_site[g['site_no']]['color'].upper() != colors[g['flow_class']].upper()
               or not CLASS_ENDS[g['flow_class']][0] - 0.01 <= by_site[g['site_no']]['x'] <= CLASS_ENDS[g['flow_class']][1] + 0.01
               or (5 <= g['pctl'] <= 95 and abs(by_site[g['site_no']]['x'] - g['pctl']) > 1.01)]
        c.check(f'flow, {size}: every dot has its map color and stands at its rank, within its class', not off, off[:4])
        close = [(a['gage']['name'], b['gage']['name']) for i, a in enumerate(dots) for b in dots[:i]
                 if math.hypot(a['px'] - b['px'], a['py'] - b['py']) < 2 * a['r'] - 0.2]
        c.check(f'flow, {size}: no dot covers another', not close, close[:3])


# The labels of the flow scale, from the lowest: their words and where they stand (px).
TICKS = '''const s = window.chartNow.scales.y;
  return s.ticks.map((t) => ({ label: t.label, y: s.getPixelForValue(t.value) }));'''


def check_counties(c, lab, base, gages, points, counties):
    wrong_year, wrong_gage, wrong_near, bad_scale = [], [], [], []
    for county in counties:
        fips = county['fips']
        spec = lab.build('flow', fips)
        mine = [g for g in gages if g['fips'] == fips]
        years = {g['site_no']: fetch(base, f"hydro/{g['site_no']}.json")['daily'] for g in mine}
        rated = [g for g in mine if g['pctl'] is not None and any(v is not None for v in years[g['site_no']]['values'])]
        if rated:
            lowest = min(g['pctl'] for g in rated)
            shown = [g for g in rated if spec['title'].startswith(f"{g['site_name']} ran low on ")]
            if not shown or shown[0]['pctl'] != lowest:
                wrong_gage.append((county['county'], spec['title']))
                continue
            for height in ('', '76px'):      # as on a desktop and on a low laptop window
                lab.js(f'document.getElementById("chart-box").style.height = "{height}";')
                lab.draw('flow', fips)
                ticks = lab.js(TICKS)
                if len(ticks) < 2 or any(b['y'] - a['y'] < 12 for a, b in zip(ticks[1:], ticks)):
                    bad_scale.append((county['county'], height, ticks))
            lab.js('document.getElementById("chart-box").style.height = "";')
            year = years[shown[0]['site_no']]
            if not spec['title'].endswith(f'ran low on {low_days(year)}'):
                wrong_year.append((spec['title'], low_days(year)))
            if [r[1:] for r in spec['table']['rows']] != [list(r) for r in zip(
                    year['values'], year['p10'], year['p25'], year['p50'], year['p75'], year['p90'])] \
                    or spec['table']['rows'][0][0] != year['start']:
                wrong_year.append((county['county'], 'the table is not the pop-up\'s year'))
        elif not mine:
            near = sorted(points, key=lambda p: miles((county['cx'], county['cy']), p['at']))[0]
            far = round(miles((county['cx'], county['cy']), near['at']))
            river = re.split(r' (?:at|near|above|below|ab) ', near['site_name'], flags=re.I)[0]
            if spec['title'] != f"No streamgage in {county['county_name']}. Nearest: {river}, {far} miles away":
                wrong_near.append((spec['title'], river, far))
    c.check('flow: every county chart has a readable flow scale', not bad_scale, bad_scale[:4])
    c.check('flow: a county shows a streamgage that is its lowest for the date', not wrong_gage, wrong_gage[:3])
    c.check('flow: its low days and its year are those of the pop-up\'s record', not wrong_year, wrong_year[:3])
    c.check('flow: a county without a streamgage names the nearest one and its distance', not wrong_near, wrong_near[:3])


# The tooltip's text once the pointer is at a place on the canvas (px); waits for it to change, at most 2 s.
POINT = '''const c = window.chartNow; const box = c.canvas.getBoundingClientRect();
  const words = () => { const t = document.querySelector(".dock-tip"); return t && !t.hidden ? t.innerText : ""; };
  const before = words();
  c.canvas.dispatchEvent(new MouseEvent("mousemove", { clientX: box.left + %s, clientY: box.top + %s, bubbles: true }));
  return new Promise((done) => { let turns = 0;
    const look = () => { turns += 1; if (words() !== before || turns > 100) done(words()); else setTimeout(look, 20); };
    look(); });'''


def check_pointing(c, lab, gages):
    lab.draw('flow', '29000')
    dot = lab.js(DOTS)[0]
    tip = lab.js(POINT % (dot['px'], dot['py']))
    c.check('flow: pointing at a dot names its streamgage and its class', dot['gage']['name'] in tip and 'normal' in tip.lower(), tip)
    lab.draw('flow', JASPER)
    strip = lab.js('''const c = window.chartNow; const i = c.data.datasets.findIndex((d) => d.xAxisID === "strip");
      return i < 0 ? [] : c.getDatasetMeta(i).data.map((d, k) => ({ x: d.x, y: d.y, name: c.data.datasets[i].data[k].gage.name }));''')
    here = [g['site_name'] for g in gages if g['fips'] == JASPER and g['pctl'] is not None]
    c.check('flow: the strip at the right has every ranked streamgage of the county',
            sorted(s['name'] for s in strip) == sorted(here), strip)
    if strip:
        tip = lab.js(POINT % (strip[-1]['x'], strip[-1]['y']))
        c.check('flow: pointing in the strip names the streamgage', strip[-1]['name'] in tip, tip)
        tip = lab.js(POINT % (400, 60))
        c.check('flow: pointing at the year names the day', re.match(r'[A-Z][a-z]{2} \d+, \d{4}\n', tip) is not None, tip)
    for fips in (CALLAWAY, ST_LOUIS, HOWELL, BARTON):
        facts = lab.draw('flow', fips)
        c.check(f'flow {fips}: drawn with its table and description', facts['drawn'] and facts['summary'] and facts['table']['rows'])


def check(c, lab, base):
    meta = fetch(base, 'meta.json')
    shapes = fetch(base, 'gages.geojson')['features']
    gages = [f['properties'] for f in shapes]
    points = [{**f['properties'], 'at': f['geometry']['coordinates']} for f in shapes]
    counties = [f['properties'] for f in fetch(base, 'counties.geojson')['features']]
    check_state(c, lab, gages, {k['label']: k['color'] for k in meta['site_classes']})
    check_counties(c, lab, base, gages, points, counties)
    check_pointing(c, lab, gages)
