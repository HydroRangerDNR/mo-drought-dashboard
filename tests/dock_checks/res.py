"""The Reservoirs chart against the lakes' own files: the tanks' numbers from data/reservoirs/<id>.json and the map's
points, the county charts' days, the counties' lakes and the nearest lake of a county without one."""
import datetime as dt
import json
import math
import re
import urllib.request

# The nearest lake and its distance in miles, measured on Dec 31, 2026 to the lake outlines of the USGS National Hydrography
# Dataset (hydro.nationalmap.gov, nhd/MapServer, layer 12), not to the few shore points the pipeline keeps.
NEAREST = {'29013': ('Harry S. Truman Lake', 29), '29037': ('Harry S. Truman Lake', 37), '29043': ('Bull Shoals Lake', 20),
           '29215': ('Norfork Lake', 53), '29119': ('Table Rock Lake', 31), '29145': ('Table Rock Lake', 40)}
MONTHS = ('Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec')
LAKE_COUNTIES = {'29209': ['Table Rock Lake'], '29213': ['Bull Shoals Lake', 'Table Rock Lake'],
                 '29137': ['Mark Twain Lake'], '29131': ['Lake of the Ozarks'],
                 '29015': ['Harry S. Truman Lake', 'Lake of the Ozarks'], '29223': ['Wappapello Lake', 'Clearwater Lake']}


def fetch(base, path):
    with urllib.request.urlopen(f'{base}data/{path}') as answer:
        return json.load(answer)


def last(values):
    return next((v for v in reversed(values or []) if v is not None), None)


def percent_full(storage, top, bottom):
    """Share of the storage between the bottom and the top of the conservation pool, 0 to 100."""
    return min(100.0, max(0.0, 100 * (storage - bottom) / (top - bottom)))


def miles(a, b):
    lon1, lat1, lon2, lat2 = (math.radians(v) for v in (*a, *b))
    return 3958.8 * math.acos(min(1, math.sin(lat1) * math.sin(lat2) + math.cos(lat1) * math.cos(lat2) * math.cos(lon2 - lon1)))


# dock/res.json with the same numbers on every day: the compared lakes from 7 ft below normal pool to 2 ft above, lowest first,
# each with 13 months of levels. What the charts say of a silent lake, or of none below normal, is checked with it, because
# the real lakes are silent, full or low on other days.
MADE_UP_FILE = '''async () => {
  const { loadJSON } = await import("./js/data.js");
  const file = structuredClone(await loadJSON("dock/res.json"));
  const days = (at) => Array.from({ length: 396 }, (_, i) => Math.round((at + (i % 3) / 10) * 100) / 100);
  file.lakes.sort((a, b) => b.compared - a.compared || a.name.localeCompare(b.name)).forEach((lake, i) => {
    const feet = lake.compared ? Math.round((i * 0.8 - 7) * 10) / 10 : null;
    const storage = lake.compared ? 900 + 10 * i : null;
    Object.assign(lake, { pool: 600 + (feet || 0), normal: lake.compared ? 600 : null, feet, change_7_days: -0.2, class: 1,
      since: feet < 0 ? "2026-07-14" : null, since_text: feet < 0 ? "Jul 14" : null, full: lake.compared ? 90 : null,
      flood: lake.compared ? 0 : null, storage, lowest_storage: lake.compared ? 0 : null, full_storage: lake.compared ? 1000 : null });
    file.days[lake.id] = { pool: days(600 + (feet || 0)), normal: lake.compared ? Array(396).fill(600) : null,
      feet: lake.compared ? days(feet) : null };
  });
  file.start = "2026-07-01";
  return file; }'''


def check_tanks(c, lab, base, points):
    table = lab.build('res')['table']
    rows = {row[0]: dict(zip(table['columns'], row)) for row in table['rows']}
    wrong = []
    for point in points:
        props = point['properties']
        row = rows[props['name']]
        if row['level, ft above sea level'] is None:       # its gauge has been silent for days, or it could not be downloaded
            if not props['hover_line'].endswith('Not available'):
                wrong.append((props['id'], props['hover_line'], row))
            continue
        lake = fetch(base, f"reservoirs/{props['id']}.json")
        daily = lake['daily']
        pool = last(daily['pool'])
        same = [abs(row['level, ft above sea level'] - pool) <= 0.011,
                row['change in 7 days, ft'] == lake['latest']['change_7_days']]
        if lake['compared'] and last(daily['normal_pool']) is None:
            same += [row['ft above normal pool'] is None, row['percent full'] is None]
        elif lake['compared']:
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
    dams = next((name for name in rows if 'dams' in name), None)
    if dams is None:                                       # no storage of the six dams today
        return
    river = fetch(base, 'reservoirs/mo_river_system.json')
    zones, stored = river['zones'], last(river['daily']['storage'])
    full = percent_full(stored, zones['flood_base'], zones['permanent_top'])
    dams = rows[dams]
    c.check('res: the dams\' row has its storage in all three columns',
            [dams[k] for k in ('storage, acre-feet', 'storage at normal pool', 'storage at lowest operating level')]
            == [round(stored, 1), zones['flood_base'], zones['permanent_top']], dams)
    c.check('res: the dams\' tank is the Corps\' storage for dry years', abs(dams['percent full'] - full) <= 0.5, (dams, full))


def level_words(feet):
    return f"{abs(feet):.1f} ft {'below' if feet < 0 else 'above'} normal pool" if feet else 'at normal pool'


def possible_titles(name, daily, today, newest):
    """The titles a county with one compared lake may have, from the lake's file. Its levels are rounded to 0.01 ft and the
    chart's feet to 0.1 ft from the exact levels, so a day near a rounding edge can stand for either of two values.
    newest: the day of the newest reading of any lake. A day of another year is named with its year, also for a lake whose
    own newest reading is still of Dec 31."""
    gaps = [None if p is None or n is None else p - n for p, n in zip(daily['pool'], daily['normal_pool'])]
    feet = [() if gap is None else {round(gap - 0.011, 1) + 0.0, round(gap + 0.011, 1) + 0.0} for gap in gaps]
    start = dt.date.fromisoformat(daily['start'])
    titles = set()
    for worst in {min(min(f) for f in feet if f), min(max(f) for f in feet if f)}:
        if worst >= 0:
            titles.add(f'{name} was never below normal pool in the last 13 months')
        elif worst >= -2:
            titles.add(f'{name} was never more than {-worst:.1f} ft below normal pool in 13 months')
        elif today <= worst:
            titles.add(f'{name} is {level_words(today)}, the most in 13 months')
        else:
            for day in (start + dt.timedelta(days=i) for i, f in enumerate(feet) if worst in f):
                year = '' if day.year == newest.year else f', {day.year}'
                titles.add(f'{name} is {level_words(today)}, after as much as {-worst:.1f} ft below on {MONTHS[day.month - 1]} {day.day}{year}')
    return titles


def check_counties(c, lab, base, points):
    dock = fetch(base, 'dock/res.json')
    files = {p['properties']['name']: fetch(base, f"reservoirs/{p['properties']['id']}.json") for p in points
             if p['properties']['id'] in dock['days']}       # the lakes with a recent reading
    names_of = {lake['id']: lake['name'] for lake in dock['lakes']}
    wrong, titles = [], 0
    for fips, entry in dock['counties'].items():
        if 'lakes' not in entry:
            continue
        every = [names_of[i] for i in entry['lakes']]
        if fips in LAKE_COUNTIES and every != LAKE_COUNTIES[fips]:
            wrong.append((fips, every))
        names = [names_of[i] for i in entry['lakes'] if i in dock['days']]      # a lake without a recent reading is not drawn
        facts = lab.build('res', fips)
        if not names:
            if 'no recent reading' not in facts['title']:
                wrong.append((fips, facts['title']))
            continue
        drawn = {}
        for name, _day, pool, normal, feet in facts['table']['rows']:
            drawn.setdefault(name, []).append((pool, normal, feet))
        if list(drawn) != names:
            wrong.append((fips, list(drawn)))
            continue
        for name in names:
            daily = files[name]['daily']
            days = [(p, n) for p, n in zip(daily['pool'], daily['normal_pool']) if p is not None]
            far = [row for row in drawn[name] if row[1] is not None and abs(row[2] - (row[0] - row[1])) > 0.061]
            if [row[:2] for row in drawn[name]] != days or far:
                wrong.append((fips, name, far[:3]))
        compared = [name for name in names if files[name]['compared']]
        if any(last(files[name]['daily']['normal_pool']) is None for name in compared):
            continue                                                            # no claim without a normal pool (check_missing)
        if len(compared) == 1:
            titles += 1
            expected = possible_titles(compared[0], files[compared[0]]['daily'], files[compared[0]]['latest']['feet_from_normal'],
                                       dt.date.fromisoformat(dock['date']))
            if facts['title'] not in expected:
                wrong.append((fips, facts['title'], sorted(expected)[:3]))
        elif compared:
            for name in compared:
                daily = files[name]['daily']
                worst = min(p - n for p, n in zip(daily['pool'], daily['normal_pool']) if p is not None and n is not None)
                short = next(lake['short'] for lake in dock['lakes'] if lake['name'] == name)
                said = re.search(rf'{re.escape(short)} (?:([\d.]+) ft|never below|.*were never below)', facts['title'])
                if not said or abs(float(said.group(1) or 0) + min(worst, 0)) > 0.061:
                    wrong.append((fips, facts['title'], name, worst))
    c.check(f'res: a county\'s chart holds every day of its own lakes, and its title says today and the most below normal '
            f'({titles} titles word for word)', not wrong, wrong[:3])

    shapes = {f['properties']['fips']: f['properties'] for f in fetch(base, 'counties.geojson')['features']}
    has_lake = {fips for fips, entry in dock['counties'].items() if 'lakes' in entry}
    wrong = [('the county of a dam has no lake', p['properties']['id']) for p in points
             if p['properties']['fips'] and p['properties']['fips'] not in has_lake]
    dam = {p['properties']['id']: p['geometry']['coordinates'] for p in points}
    for fips in shapes.keys() - has_lake:
        county, entry = shapes[fips], dock['counties'][fips]
        nearest, title = entry['near'][0], lab.build('res', fips)['title']
        # A shore is never farther than its dam, and no other dam is nearer than the nearest shore.
        to_dams = {i: miles((county['cx'], county['cy']), at) for i, at in dam.items()}
        if entry['miles'] > to_dams[nearest] + 1 or min(to_dams.values()) < entry['miles'] - 1:
            wrong.append((fips, nearest, entry['miles'], to_dams))
        if not title.startswith(f"Nearest to {county['county_name']}: {names_of[nearest]}, "):
            wrong.append((fips, title, nearest))
        if fips in NEAREST and (names_of[nearest] != NEAREST[fips][0] or abs(entry['miles'] - NEAREST[fips][1]) > 1):
            wrong.append((fips, nearest, entry['miles'], NEAREST[fips]))
    c.check(f'res: a county without a lake names the one with the nearest shore ({len(shapes) - len(has_lake)} counties)', not wrong, wrong[:3])


def check_missing(c, lab):
    """Numbers that are missing: a sentence or "no recent reading", never a wrong number or a claim about the lake."""
    found = lab.page.evaluate('''async () => {
      const { loadJSON } = await import("./js/data.js");
      const { build } = await import("./js/dock/res.js");
      const original = await (%s)();
      const place = { view: "res", fips: "29000", statewide: true, name: "Missouri", county: null, counties: new Map(), width: 1390,
                      height: 135, meta: await loadJSON("meta.json") };
      const county = (fips, name) => ({ ...place, fips, statewide: false, name });
      // The file with one lake changed, sorted as the pipeline sorts it.
      const changed = (id, change) => {
        const file = structuredClone(original);
        const lake = file.lakes.find((l) => l.id === id);
        change(lake, file);
        file.lakes.sort((a, b) => (a.feet === null) - (b.feet === null) || (a.pool === null) - (b.pool === null) || a.feet - b.feet);
        return file;
      };
      const silent = changed("mark_twain", (lake, file) => {
        Object.assign(lake, { pool: null, normal: null, feet: null, change_7_days: null, since: null, full: null, flood: null, storage: null, class: 5 });
        delete file.days.mark_twain;
        file.system = null;
      });
      const noNormal = changed("table_rock", (lake, file) => {
        Object.assign(lake, { normal: null, feet: null, since: null, full: null, flood: null, storage: null, class: 5 });
        file.days.table_rock.normal.fill(null);
        file.days.table_rock.feet.fill(null);
      });
      const none = changed("table_rock", (_, file) => file.lakes.forEach((lake) => Object.assign(lake, { feet: null, full: null, flood: null })));
      const wet = changed("table_rock", (_, file) => file.lakes.forEach((lake) => { lake.feet = lake.feet === null ? null : Math.abs(lake.feet); }));
      const tip = (file, id) => build(place, [file]).config.options.plugins.tooltip.callbacks.label({ dataIndex: file.lakes.findIndex((l) => l.id === id) });
      const words = ({ title, summary, key }) => ({ title, summary, key: key.map((k) => k.text) });
      return {
        tip: tip(silent, "mark_twain"), state: words(build(place, [silent])), home: words(build(county("29137", "Monroe County"), [silent])),
        near: words(build(county("29027", "Callaway County"), [silent])), noNormalTip: tip(noNormal, "table_rock"),
        stone: words(build(county("29209", "Stone County"), [noNormal])), none: build(place, [none]).title, wet: build(place, [wet]).title,
        noFile: build(place, [null]),
      };
    }''' % MADE_UP_FILE)
    text = json.dumps(found)
    c.check('res: a lake without a recent reading says so in its tank, its county and the counties near it',
            found['tip'] == ['No recent reading'] and 'Mark Twain no recent reading' in found['state']['summary']
            and re.match(r'Mark Twain Lake has no recent reading\. Lowest in the state: [\w ]+, [\d.]+ ft below$', found['home']['title'])
            and found['near']['title'] == 'Nearest to Callaway County: Mark Twain Lake, no recent reading', found)
    c.check('res: a lake without a normal pool makes no claim about it',
            found['noNormalTip'][1:3] == ['Normal pool not available', 'Storage not available'] and 'winter' not in str(found['noNormalTip'])
            and re.match(r'Table Rock Lake ranged from [\d.]+ to [\d.]+ ft in the last 13 months$', found['stone']['title'])
            and found['stone']['key'] == ['Lake level'], (found['noNormalTip'], found['stone']))
    c.check('res: no lake to compare, no lake below normal and no file each give a sentence',
            found['none'] == 'No lake level to compare with normal pool today' and found['wet'].startswith('No lake is below normal pool. ')
            and found['noFile'].get('empty') and 'config' not in found['noFile']
            and not re.search(r'NaN|undefined|Infinity', text), (found['none'], found['wet'], found['noFile']))


def check_words_fit(c, lab):
    """Every word the chart draws ends inside its canvas, on a phone and a desktop."""
    outside = lab.page.evaluate('''async () => {
      const { loadJSON } = await import("./js/data.js");
      const { build } = await import("./js/dock/res.js");
      const file = await loadJSON("dock/res.json");
      const meta = await loadJSON("meta.json");
      const found = [];
      for (const [width, height, phone] of [[336, 104, true], [1192, 88, false], [1352, 135, false]]) {
        for (const fips of ["29000", ...Object.keys(file.counties)]) {
          const spec = build({ view: "res", fips, statewide: fips === "29000", name: "A County", county: null, counties: new Map(), meta, width, height, phone }, [file]);
          const canvas = Object.assign(document.createElement("canvas"), { width, height });
          const ctx = canvas.getContext("2d");
          const draw = ctx.fillText.bind(ctx);
          ctx.fillText = (text, x, y, ...rest) => {
            const wide = Math.min(ctx.measureText(text).width, rest[0] || Infinity);
            const left = x - { left: 0, start: 0, center: wide / 2, right: wide, end: wide }[ctx.textAlign];
            const at = ctx.getTransform();
            if (at.e + left < -1 || at.e + left + wide > width + 1) found.push([width, fips, text, left, left + wide]);
            draw(text, x, y, ...rest);
          };
          spec.config.options.responsive = false;
          spec.config.options.devicePixelRatio = 1;
          new Chart(canvas, spec.config).destroy();
        }
      }
      return found;
    }''')
    c.check('res: every word on the chart is inside it, in all places at three sizes', not outside, outside[:4])


def check_map_link(c, lab):
    """A tank stands for its lake on the map, the dams for nothing; a county on the map lights up its lakes' tanks."""
    found = lab.page.evaluate('''async () => {
      const { loadJSON } = await import("./js/data.js");
      const { build } = await import("./js/dock/res.js");
      const file = await (%s)();
      const place = { view: "res", fips: "29000", statewide: true, name: "Missouri", county: null, counties: new Map(), width: 1390,
                      height: 135, meta: await loadJSON("meta.json") };
      const all = build(place, [file]);
      const taney = build({ ...place, fips: "29213", statewide: false, name: "Taney County" }, [file]);
      return { points: all.config.data.datasets[0].data.map((_, index) => (all.placeOf({ index }) || {}).point || null),
               lakes: file.lakes.map((lake) => lake.id), lit: all.elementsOf({ fips: "29213" }).map(({ index }) => file.lakes[index].id),
               own: [0, 2].map((datasetIndex) => taney.placeOf({ datasetIndex }).point) };
    }''' % MADE_UP_FILE)
    c.check('res: tanks and lines stand for their lakes on the map, and Taney County lights up its two lakes',
            found['points'] == found['lakes'] + [None] and sorted(found['lit']) == ['bull_shoals', 'table_rock']
            and found['own'] == ['bull_shoals', 'table_rock'], found)


def check(c, lab, base):
    if not fetch(base, 'dock/res.json')['lakes']:          # the Corps has been silent for days
        c.check('res: without a recent reading of any lake the chart says so', bool(lab.build('res')['empty']))
        return
    points = fetch(base, 'views/res.geojson')['features']
    check_tanks(c, lab, base, points)
    check_counties(c, lab, base, points)
    check_missing(c, lab)
    check_words_fit(c, lab)
    check_map_link(c, lab)
