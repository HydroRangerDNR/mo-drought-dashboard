"""Browser test of the Reservoirs feature (site/js/features/reservoirs.js and the "Reservoirs" view the pipeline writes):
every lake's pop-up opens with its charts and their values match data/reservoirs/<id>.json; the diamonds draw with the
navy outline and the legend shows the same diamonds; hover names, no camera moves on clicks, pop-ups clear of the
clicked lake, keyboard access, no console errors and no NaN/null/undefined text, at 1400x875, 1280x800 and 390x844.

Usage (from the repository root, with the site served locally):
    python3 -m http.server 8824 --directory site &
    python3 tests/ui_feature_reservoirs.py --base http://127.0.0.1:8824/ --out /tmp/res-shots

Exit code 0 when every check passes, 1 otherwise. Uses the helpers of tests/ui_smoke.py (browser, proxy, waits).
"""
import argparse
import json
import os
import sys
import time

from playwright.sync_api import sync_playwright

import ui_smoke as u

VIEW = 'res'
HASH = f'#topic=Streams&view={VIEW}'
NAVY = [30, 58, 98]
LAPTOP = {'width': 1280, 'height': 800}
CARD_TITLES = ['Pool elevation, last 30 days', 'Pool elevation, last 12 months', 'Storage, last 12 months']

# Each card's chart as the page drew it: dataset labels and values, the lines across it, the plugins, the notes.
CHART_FACTS = '''return [...document.querySelectorAll(".popup .hydro-card")].map((card) => {
  const canvas = card.querySelector("canvas"); const chart = canvas && window.Chart.getChart(canvas);
  return { title: card.querySelector(".hydro-title").textContent,
           sub: (card.querySelector(".hydro-sub") || {}).textContent || "",
           notes: [...card.querySelectorAll(".hydro-note")].map((n) => n.textContent),
           message: (card.querySelector(".hydro-msg") || {}).textContent || "",
           label: canvas ? canvas.getAttribute("aria-label") : "",
           datasets: chart ? chart.data.datasets.map((d) => ({ label: d.label, y: d.data.map((p) => p.y),
                                                               dash: (d.borderDash || []).length > 0 })) : null,
           lines: chart ? ((chart.options.plugins.floodLines || {}).lines || []).map((l) => l.value) : null,
           plugins: chart ? chart.config.plugins.map((p) => p.id) : null,
           yRange: chart ? [chart.scales.y.min, chart.scales.y.max] : null }; });'''


def shot(page, path):
    """A screenshot for the report. On a busy machine the browser can take long to capture; a screenshot that times
    out is reported, not counted as a failure of the page."""
    try:
        page.screenshot(path=path, timeout=120000)
    except Exception as error:  # the checks themselves do not depend on the picture
        print(f'SOFT WARN  no screenshot {os.path.basename(path)}: {str(error).splitlines()[0][:120]}')


def data(page, path):
    return u.js(page, f'return fetch("data/{path}", {{ cache: "no-cache" }}).then((r) => r.json());')


def lake_point(page, lng_lat):
    """Screen point of a lake; moves the camera (a test step, not a click) when the lake is off the map or under the
    sidebar or map buttons."""
    p = u.screen_point(page, lng_lat)
    hit = u.js(page, f'const e = document.elementFromPoint({p["x"]}, {p["y"]}); return !!e && e === window.droughtMap.getCanvas();')
    if not hit:
        u.js(page, f'window.droughtMap.jumpTo({{ center: {json.dumps(lng_lat)} }});')
        u.wait_map_idle(page)
        p = u.screen_point(page, lng_lat)
    return p


def wait_lakes_drawn(page):
    u.wait_until(page, f'return !!window.droughtMap.getLayer("view-{VIEW}")'
                       f' && window.droughtMap.queryRenderedFeatures({{ layers: ["view-{VIEW}"] }}).length > 0;',
                 20, 'the lakes on the map')
    u.wait_map_idle(page)


def open_lake(page, feature):
    """Clicks a lake and waits for its pop-up page and every chart card."""
    wait_lakes_drawn(page)
    p = lake_point(page, feature['geometry']['coordinates'])
    before = u.camera(page)
    page.mouse.click(p['x'], p['y'])
    page.mouse.move(5, 5)
    u.wait_until(page, f'const t = document.querySelector(".popup-title"); return !!t && t.textContent === {json.dumps(feature["properties"]["name"])};',
                 15, f'the pop-up of {feature["properties"]["name"]}')
    u.wait_until(page, 'return document.querySelectorAll(".popup .hydro-card").length >= 2;', 15, 'the cards')
    u.draw_all_cards(page)
    return p, before


def expected_cards(record):
    shares = record['daily'].get('conservation_percent') or []
    return CARD_TITLES if any(v is not None for v in shares) else CARD_TITLES[:2]


def last(values):
    finite = [v for v in values if v is not None]
    return finite[-1] if finite else None


def check_charts(c, lake_id, record, facts):
    """The charts against the lake's file."""
    by_title = {f['title']: f for f in facts}
    c.check(f'{lake_id}: the pop-up has its cards ({", ".join(expected_cards(record))})',
            [f['title'] for f in facts] == expected_cards(record), [f['title'] for f in facts])
    daily = record['daily']
    month, year = by_title.get(CARD_TITLES[0]), by_title.get(CARD_TITLES[1])
    for card, days in ((month, 30), (year, len(daily['pool']))):
        if not card or not card['datasets']:
            c.check(f'{lake_id}: {days}-day pool chart is drawn', False, json.dumps(card)[:200])
            continue
        pool = daily['pool'][-days:]
        sets = {d['label']: d for d in card['datasets']}
        c.check(f'{lake_id}: {days}-day chart: pool values equal the file ({days} days, newest {last(pool)} ft)',
                sets['Pool elevation']['y'] == pool, json.dumps(sets['Pool elevation']['y'][-3:]))
        if record['compared']:
            normal = daily['normal_pool'][-days:]
            c.check(f'{lake_id}: {days}-day chart: dashed normal pool follows the file day by day',
                    'Normal pool' in sets and sets['Normal pool']['y'] == normal and sets['Normal pool']['dash'],
                    json.dumps(sets.get('Normal pool', {}).get('y', [])[-3:]))
        else:
            c.check(f'{lake_id}: {days}-day chart: no normal pool line (not compared)', 'Normal pool' not in sets)
        c.check(f'{lake_id}: {days}-day chart: the newest point is labeled', 'latestPoint' in card['plugins'])
        c.check(f'{lake_id}: {days}-day chart: screen-reader label names the newest pool',
                f'{last(pool):.2f} ft' in card['label'], card['label'])
    flood = record['flood_pool']
    if flood is None:
        c.check(f'{lake_id}: no flood pool line (none in the file)', not month['lines'] and not year['lines'])
    else:
        c.check(f'{lake_id}: 12-month chart draws the top of the flood control pool at {flood} ft', year['lines'] == [flood],
                year['lines'])
        off = any('above this chart' in n for n in month['notes'])
        c.check(f'{lake_id}: 30-day chart draws the flood pool top or names it in a note (one of the two)',
                (month['lines'] == [flood]) != off, [month['lines'], month['notes']])
    if not record['compared']:
        c.check(f'{lake_id}: the 12-month chart carries the note "{record["note"][:40]}..."', record['note'] in year['notes'],
                year['notes'])
    if CARD_TITLES[2] in by_title:
        card = by_title[CARD_TITLES[2]]
        sets = {d['label']: d for d in card['datasets']}
        c.check(f'{lake_id}: storage chart: percent of conservation pool equals the file, axis 0-100%',
                sets['Conservation pool full']['y'] == daily['conservation_percent'] and card['yRange'] == [0, 100],
                [sets['Conservation pool full']['y'][-3:], card['yRange']])
        used = any(v and v > 0 for v in daily['flood_percent'])
        c.check(f'{lake_id}: storage chart shows the flood pool in use only when the lake used it this year',
                ('Flood control pool in use' in sets) == used
                and (not used or sets['Flood control pool in use']['y'] == daily['flood_percent']))


def check_all_lakes(c, page, out, features):
    """Every lake's pop-up: title, text lines, charts, no camera move, not covering the lake."""
    covered, moved = [], []
    for feature in features:
        props = feature['properties']
        record = data(page, f'reservoirs/{props["id"]}.json')
        point, before = open_lake(page, feature)
        if u.camera(page) != before:
            moved.append(props['id'])
        if u.js(page, u.POPUP_OVER.format(*[json.dumps(point)] * 4)):
            covered.append(props['id'])
        body = u.text_of(page, '.popup-body')
        c.check(f'{props["id"]}: pop-up text is the file\'s lines and kind label',
                all(line in body for line in props['lines']) and props['kind_label'] in body, body[:200])
        check_charts(c, props['id'], record, u.js(page, CHART_FACTS))
        if props['id'] in ('table_rock', 'lake_of_the_ozarks', 'wappapello'):
            shot(page, f'{out}/res-popup-{props["id"]}.png')
        page.keyboard.press('Escape')
        u.popup_closed(page)
    c.check('a click on a lake never moves the map (13 lakes)', not moved, moved)
    c.check('no pop-up covers the lake that was clicked (13 lakes)', not covered, covered)


def check_symbols_and_legend(c, page, features):
    colors = sorted({f['properties']['color'] for f in features})
    images = u.js(page, f'''return {json.dumps(colors)}.map((color) => {{
      const image = window.droughtMap.getImage(`pt:diamond:${{color}}:12`);
      if (!image) return {{ color, missing: true }};
      const d = image.data; const w = d.width; const h = d.height;
      const px = (x, y) => Array.from(d.data.slice((y * w + x) * 4, (y * w + x) * 4 + 4));
      const top = [...Array(Math.floor(h / 2)).keys()].map((y) => px(Math.floor(w / 2), y)).find((p) => p[3] > 200);
      return {{ color, corner: px(1, 1), center: px(Math.floor(w / 2), Math.floor(h / 2)), top }}; }});''')
    hexrgb = lambda h: [int(h[i:i + 2], 16) for i in (1, 3, 5)]  # noqa: E731
    navy = lambda p: bool(p) and all(abs(a - b) <= 40 for a, b in zip(p[:3], NAVY))  # noqa: E731
    good = [i for i in images if not i.get('missing') and i['corner'][3] == 0 and i['center'][:3] == hexrgb(i['color'])
            and navy(i['top'])]
    c.check(f'every lake class draws as a 12 pt diamond with the navy outline ({len(colors)} colors on the map)',
            len(good) == len(colors), json.dumps(images)[:400])
    legend = u.js(page, '''return [...document.querySelectorAll("#legend svg path")].map((p) =>
      ({ fill: p.getAttribute("fill"), stroke: p.getAttribute("stroke") }));''')
    meta = data(page, 'meta.json')
    labels = u.text_of(page, '#legend')
    c.check('the legend draws each class as the same diamond: fill of the class, navy outline (6 classes)',
            len(legend) == 6 and all(x['stroke'].upper() == '#1E3A62' for x in legend)
            and {x['fill'] for x in legend} >= set(colors), json.dumps(legend))
    c.check('the legend names the six classes, "Not compared (seasonal drawdown)" among them',
            all(w in labels for w in ('More than 5 ft below normal', '2-5 ft below normal', 'Within 2 ft of normal',
                                      'Not compared (seasonal drawdown)', 'Not available')), labels)
    # (view_info may carry more, such as "rail": "tall" for the long numbers panel.)
    info = meta['view_info'][VIEW]
    c.check('the Reservoirs view is drawn by the reservoirs module (meta.view_info)',
            {k: info.get(k) for k in ('kind', 'file', 'module')}
            == {'kind': 'points', 'file': f'views/{VIEW}.geojson', 'module': 'reservoirs'}, info)


def check_hover(c, page, features):
    wrong = []
    for feature in features:
        p = lake_point(page, feature['geometry']['coordinates'])
        page.mouse.move(p['x'] + 20, p['y'] + 20)
        page.mouse.move(p['x'] + 1, p['y'])
        time.sleep(0.25)
        tip = u.js(page, 'const t = document.querySelector(".hover-tip"); return t && !t.hidden ? t.innerText : "";')
        lines = tip.split('\n')
        props = feature['properties']
        if not (lines and lines[0] == props['name'] and props['hover_line'] in tip):
            wrong.append((props['id'], tip))
    c.check('hovering each lake shows its name and its line ("Reservoir · 6.0 ft below normal pool")', not wrong, wrong)
    page.mouse.move(5, 5)


def check_rail(c, page, base):
    u.open_site(page, base, HASH)
    statewide = u.text_of(page, '#nums')
    c.check('statewide rail: the table of every lake and the storage of the Missouri River dams',
            'Reservoir levels' in statewide and 'Table Rock' in statewide and 'Lake of the Ozarks' in statewide
            and 'Missouri River reservoirs upstream' in statewide and 'million acre-feet' in statewide, statewide[:300])
    u.open_site(page, base, f'{HASH}&county=29213')
    taney = u.text_of(page, '#nums')
    c.check('county rail (Taney): its two lakes, without the Missouri River dams',
            'Reservoir levels' in taney and 'Bull Shoals Lake' in taney and 'Table Rock Lake' in taney and 'Stockton' not in taney
            and 'Missouri River reservoirs upstream' not in taney, taney[:200])
    u.open_site(page, base, f'{HASH}&county=29027')
    callaway = u.text_of(page, '#nums')
    c.check('county rail (Callaway, no lake): the nearest lake and the Missouri River dams',
            'Nearest lake on the list: Mark Twain Lake' in callaway and 'Missouri River reservoirs upstream' in callaway, callaway[:200])


def check_keyboard(c, page, base, features):
    """The view button works from the keyboard; the pop-up's buttons are reachable with Tab and Esc closes it."""
    u.open_site(page, base, '#topic=Streams&view=flow')
    page.locator('#view-pills .pill[aria-checked="true"]').focus()
    for _ in range(4):   # the map view buttons are a radio group: the arrow keys move to the next one and pick it
        if u.js(page, f'return location.hash.includes("view={VIEW}");'):
            break
        page.keyboard.press('ArrowRight')
        time.sleep(0.3)
    c.check('keyboard: the arrow keys on the map view buttons reach "Reservoirs" and show it',
            u.js(page, f'return location.hash.includes("view={VIEW}") && document.activeElement.dataset.key === "{VIEW}";'))
    wait_lakes_drawn(page)
    feature = next(f for f in features if f['properties']['id'] == 'stockton')
    open_lake(page, feature)
    names = []
    for _ in range(12):   # from the map into the pop-up: page arrows, Collapse, Close, Zoom to, Pan to, the link
        page.keyboard.press('Tab')
        names.append(u.js(page, 'const a = document.activeElement; return a && a.closest(".popup") ? (a.getAttribute("aria-label") || a.textContent).trim() : "";'))
    c.check('keyboard: Tab reaches the pop-up buttons and its link', 'Close' in names and any('Corps' in n for n in names), names)
    page.keyboard.press('Escape')
    c.check('keyboard: Esc closes the lake pop-up', u.popup_closed(page))


def check_view_size(c, browser, base, out, errors, viewport, name, features):
    page = u.new_page(browser, viewport, errors, **({'has_touch': True, 'is_mobile': True} if viewport == u.PHONE else {}))
    u.open_site(page, base, HASH)
    drawn = u.rendered_count(page, [f'view-{VIEW}'])
    c.check(f'{name}: the Reservoirs view draws its lakes on the opening map ({drawn} of 13 in view)', drawn >= 10, drawn)
    # The statewide rail (lake table and Missouri River block) scrolls down but never runs past the rail's width
    # (Dec 23: "Carryover multiple use zone ..." on one line pushed the panel 92 px wider at 1280 px).
    widths = u.js(page, "const n = document.querySelector('#nums'); return [n.scrollWidth, n.clientWidth];")
    c.check(f'{name}: the rail numbers fit the rail width (no sideways overflow)', widths[0] <= widths[1] + 1, widths)
    feature = next(f for f in features if f['properties']['id'] == 'table_rock')
    p = lake_point(page, feature['geometry']['coordinates'])
    before = u.camera(page)
    if viewport == u.PHONE:
        page.touchscreen.tap(p['x'], p['y'])
    else:
        page.mouse.click(p['x'], p['y'])
    u.wait_until(page, 'const t = document.querySelector(".popup-title"); return !!t && t.textContent === "Table Rock Lake";',
                 15, 'the Table Rock pop-up')
    u.wait_until(page, 'return document.querySelectorAll(".popup .hydro-card").length === 3;', 15, 'the cards')
    u.draw_all_cards(page)
    facts = u.js(page, CHART_FACTS)
    c.check(f'{name}: Table Rock pop-up draws its three charts', all(f['datasets'] for f in facts), [f['title'] for f in facts])
    if viewport != u.PHONE:
        c.check(f'{name}: the click did not move the map', u.camera(page) == before)
    width = u.js(page, 'return document.querySelector(".popup").getBoundingClientRect().width;')
    c.check(f'{name}: the pop-up fits the screen', width <= viewport['width'], width)
    bad = u.bad_text(page)
    c.check(f'{name}: no NaN, null, None or undefined on screen', not bad, bad[:5])
    shot(page, f'{out}/res-{name}.png')
    if viewport != u.PHONE:
        covered = u.js(page, u.POPUP_OVER.format(*[json.dumps(p)] * 4))
        c.check(f'{name}: the pop-up does not cover Table Rock', not covered, p)
    else:
        # On a phone the pop-up is a bottom sheet over the lower part of the map (js/map-select.js); if
        # the tapped point would be under it, the map moves up just enough to show it (the one allowed camera move, never
        # a zoom).
        now = u.screen_point(page, feature['geometry']['coordinates'])
        sheet = u.js(page, 'return document.querySelector(".ui-top-left").classList.contains("sheet");')
        covered = u.js(page, u.POPUP_OVER.format(*[json.dumps(now)] * 4))
        c.check(f'{name}: the pop-up is a bottom sheet that does not cover Table Rock', sheet and not covered, [p, now])
        c.check(f'{name}: the map moves only up to clear the sheet, never sideways or by a zoom',
                u.camera(page)[2] == before[2] and abs(now['x'] - p['x']) < 1 and now['y'] <= p['y'] + 1, [p, now])
    page.context.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--base', default='http://127.0.0.1:8824/', help='address of the served site')
    parser.add_argument('--out', default='ui-shots', help='folder for the screenshots')
    args = parser.parse_args()
    base = args.base if args.base.endswith('/') else args.base + '/'
    os.makedirs(args.out, exist_ok=True)
    c = u.Checks()
    errors = []
    with sync_playwright() as playwright:
        browser = u.launch(playwright)
        page = u.new_page(browser, u.DESKTOP, errors)
        u.open_site(page, base, HASH)
        features = data(page, f'views/{VIEW}.geojson')['features']
        c.check('the view file has the 13 lakes', len(features) == 13, len(features))
        shot(page, f'{args.out}/res-desktop-view.png')
        steps = [
            lambda: check_symbols_and_legend(c, page, features),
            lambda: check_hover(c, page, features),
            lambda: check_all_lakes(c, page, args.out, features),
            lambda: check_rail(c, page, base),
            lambda: check_keyboard(c, page, base, features),
            lambda: c.check('desktop: no NaN, null, None or undefined on screen', not u.bad_text(page)),
            lambda: check_view_size(c, browser, base, args.out, errors, LAPTOP, '1280x800', features),
            lambda: check_view_size(c, browser, base, args.out, errors, u.PHONE, '390x844', features),
        ]
        for step in steps:
            try:
                step()
            except Exception as error:  # a step that crashes counts as a failure; the others still run
                c.check(f'step ran without crashing ({type(error).__name__})', False, str(error)[:300])
        browser.close()
    own = [a for a in u.FAILED_ANSWERS if '://127.0.0.1' in a and not a.endswith('/data/rail_lines.json')]
    c.check('no console errors, page errors or failed answers from the site', not errors and not own, (errors + own)[:10])
    print(f'\n{c.passed} passed, {len(c.failed)} failed')
    for name in c.failed:
        print(f'  failed: {name}')
    sys.exit(1 if c.failed else 0)


if __name__ == '__main__':
    main()
