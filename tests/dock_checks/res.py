"""The Reservoirs chart against the lakes' own files: the tanks' numbers from data/reservoirs/<id>.json and the map's
points, the county charts' days, the counties' lakes and the nearest lake of a county without one."""
import json
import math
import re
import urllib.request

LAKE_COUNTIES = {'29209': ['Table Rock Lake'], '29213': ['Bull Shoals Lake', 'Table Rock Lake'],
                 '29137': ['Mark Twain Lake'], '29131': ['Lake of the Ozarks'],
                 '29015': ['Harry S. Truman Lake', 'Lake of the Ozarks'], '29223': ['Wappapello Lake', 'Clearwater Lake']}


def fetch(base, path):
    with urllib.request.urlopen(f'{base}data/{path}') as answer:
        return json.load(answer)


def last(values):
    return next((v for v in reversed(values or []) if v is not None), None)


def percent_full(storage, top, bottom):
    """Share of the storage between the bottom and the top of the conservation pool, at most 100."""
    return min(100.0, 100 * (storage - bottom) / (top - bottom))


def miles(a, b):
    lon1, lat1, lon2, lat2 = (math.radians(v) for v in (*a, *b))
    return 3958.8 * math.acos(min(1, math.sin(lat1) * math.sin(lat2) + math.cos(lat1) * math.cos(lat2) * math.cos(lon2 - lon1)))


def check_tanks(c, lab, base, points):
    table = lab.build('res')['table']
    rows = {row[0]: dict(zip(table['columns'], row)) for row in table['rows']}
    wrong = []
    for point in points:
        props = point['properties']
        lake = fetch(base, f"reservoirs/{props['id']}.json")
        daily, row = lake['daily'], rows[props['name']]
        pool = last(daily['pool'])
        same = [abs(row['level, ft above sea level'] - pool) <= 0.011,
                row['change in 7 days, ft'] == lake['latest']['change_7_days']]
        if lake['compared']:
            feet = row['ft above normal pool']
            level = f"{abs(feet):.1f} ft {'below' if feet < 0 else 'above'} normal pool" if feet else 'At normal pool'
            full = percent_full(last(daily['storage']), last(daily['conservation_top']), lake['conservation_bottom'])
            same += [abs(feet - (pool - last(daily['normal_pool']))) <= 0.06, level in props['hover_line'],
                     abs(row['percent full'] - full) <= 0.2]
        else:
            same += [row['ft above normal pool'] is None, row['percent full'] is None, 'normal' not in props['hover_line']]
        if not all(same):
            wrong.append((props['id'], same, row))
    c.check('res: every tank has the level, distance from normal, change and percent full of its lake\'s file and the map',
            len(rows) == len(points) + 1 and not wrong, wrong)
    feet = [row[3] for row in table['rows'] if row[3] is not None]
    c.check('res: the lakes stand from the furthest below normal pool to the furthest above', feet == sorted(feet), feet)
    river = fetch(base, 'reservoirs/mo_river_system.json')
    zones, stored = river['zones'], last(river['daily']['storage'])
    full = percent_full(stored, zones['flood_base'], zones['permanent_top'])
    dams = rows[next(name for name in rows if 'dams' in name)]
    c.check('res: the dams\' row has its storage in all three columns',
            [dams[k] for k in ('storage, acre-feet', 'storage at normal pool', 'storage at lowest working level')]
            == [round(stored, 1), zones['flood_base'], zones['permanent_top']], dams)
    c.check('res: the dams\' tank is the Corps\' storage for dry years', abs(dams['percent full'] - full) <= 0.5, (dams, full))


def check_counties(c, lab, base, points):
    files = {p['properties']['name']: fetch(base, f"reservoirs/{p['properties']['id']}.json") for p in points}
    wrong = []
    for fips, names in LAKE_COUNTIES.items():
        facts = lab.build('res', fips)
        drawn = {}
        for name, _day, pool, normal in facts['table']['rows']:
            drawn.setdefault(name, []).append((pool, normal))
        if list(drawn) != names:
            wrong.append((fips, list(drawn)))
            continue
        for name in names:
            daily = files[name]['daily']
            days = [(p, n) for p, n in zip(daily['pool'], daily['normal_pool']) if p is not None]
            below = sum(n is not None and round(100 * p) - round(100 * n) < -5 for p, n in days)
            words = 'none' if below == 0 else 'all' if below == len(days) else str(below)
            said = not files[name]['compared'] or f' {words} ' in f"{facts['title']} " or 'at or above normal pool' in facts['title'] and not below
            if drawn[name] != days or not said:
                wrong.append((fips, name, below, len(days), facts['title']))
    c.check(f'res: a county\'s chart holds every day of its own lakes, and its title counts the days below normal '
            f'({len(LAKE_COUNTIES)} counties)', not wrong, wrong[:3])

    shapes = [f['properties'] for f in fetch(base, 'counties.geojson')['features']]
    counties = fetch(base, 'dock/res.json')['counties']
    has_lake = {fips for fips, entry in counties.items() if 'lakes' in entry}
    wrong = [('the county of a dam has no lake', p['properties']['id']) for p in points
             if p['properties']['fips'] and p['properties']['fips'] not in has_lake]
    for county in shapes:
        if county['fips'] in has_lake:
            continue
        nearest = min(points, key=lambda p: miles((county['cx'], county['cy']), p['geometry']['coordinates']))
        title = lab.build('res', county['fips'])['title']
        if not re.match(rf"Nearest to {re.escape(county['county_name'])}: {re.escape(nearest['properties']['name'])}, ", title):
            wrong.append((county['fips'], title, nearest['properties']['name']))
    c.check(f'res: a county without a lake names the nearest one ({len(shapes) - len(has_lake)} counties)', not wrong, wrong[:3])


def check_missing(c, lab):
    """A lake without a recent reading, one without storage and a missing file: words, never a wrong number."""
    found = lab.page.evaluate('''async () => {
      const file = structuredClone(await (await import("./js/data.js")).loadJSON("dock/res.json"));
      const { build } = await import("./js/dock/res.js");
      const counties = new Map();
      const place = { view: "res", fips: "29000", statewide: true, name: "Missouri", county: null, counties, width: 1390, height: 135,
                      meta: await (await import("./js/data.js")).loadJSON("meta.json") };
      const lake = file.lakes.pop();
      Object.assign(lake, { pool: null, normal: null, feet: null, change_7_days: null, since: null, full: null, flood: null, storage: null });
      file.lakes.push(lake);
      delete file.days[lake.id];
      file.system = null;
      const spec = build(place, [file]);
      const tip = spec.config.options.plugins.tooltip.callbacks.label({ dataIndex: file.lakes.length - 1 });
      const home = Object.keys(file.counties).find((f) => (file.counties[f].lakes || []).join() === lake.id);
      return { title: spec.title, summary: spec.summary, tip, home: build({ ...place, fips: home, statewide: false, name: "Its County" }, [file]).title,
               none: build(place, [null]) };
    }''')
    c.check('res: a lake without a reading says so, and a missing file gives a sentence',
            found['tip'] == ['No recent reading'] and 'NaN' not in json.dumps(found) and found['none'].get('empty')
            and 'config' not in found['none'], found)


def check_map_link(c, lab):
    """A tank stands for its lake on the map, the dams for nothing; a county on the map lights up its lakes' tanks."""
    found = lab.page.evaluate('''async () => {
      const { loadJSON } = await import("./js/data.js");
      const { build } = await import("./js/dock/res.js");
      const file = await loadJSON("dock/res.json");
      const place = { view: "res", fips: "29000", statewide: true, name: "Missouri", county: null, counties: new Map(), width: 1390,
                      height: 135, meta: await loadJSON("meta.json") };
      const all = build(place, [file]);
      const taney = build({ ...place, fips: "29213", statewide: false, name: "Taney County" }, [file]);
      return { points: all.config.data.datasets[0].data.map((_, index) => (all.placeOf({ index }) || {}).point || null),
               lakes: file.lakes.map((lake) => lake.id), lit: all.elementsOf({ fips: "29213" }).map(({ index }) => file.lakes[index].id),
               own: [0, 2].map((datasetIndex) => taney.placeOf({ datasetIndex }).point) };
    }''')
    c.check('res: tanks and lines stand for their lakes on the map, and Taney County lights up its two lakes',
            found['points'] == found['lakes'] + [None] and sorted(found['lit']) == ['bull_shoals', 'table_rock']
            and found['own'] == ['bull_shoals', 'table_rock'], found)


def check(c, lab, base):
    points = fetch(base, 'views/res.geojson')['features']
    check_tanks(c, lab, base, points)
    check_counties(c, lab, base, points)
    check_missing(c, lab)
    check_map_link(c, lab)
