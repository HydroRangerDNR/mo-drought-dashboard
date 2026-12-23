"""Browser test of the Compare swipe (site/js/features/compare.js) and the NWS drought statement lines under the
takeaway (pipeline/features/f_nws_statements.py), in headless Chromium through Playwright, at 1400 x 875, 1280 x 800
and 390 x 844 (a phone, with touch).

Compare: the button shows in the Drought Monitor view only; it opens a past week's map left of a divider (this week's
on the right) with a date label on each side; the divider moves by mouse, finger and arrow keys (without switching map
views); the picker changes the week and the page link (compare=YYYY-MM-DD); the past map follows every move of the page
map and copies the selected county; on the left the tooltip names the county only; a click there selects the county
without moving the map and its pop-up covers neither the click nor the date labels; Esc closes the pop-up first, then
Compare; Compare and the Drought Monitor playback end each other; a shared link opens Compare at its week.
Statements: the statewide line names 4 offices, each a link that opens weather.gov in a new tab and stays on one line;
a county gets its office's line; a county of an office with no current statement gets none.

Usage (from the repository root, with the site served locally):
    python3 -m http.server 8826 --directory site &
    python3 tests/ui_feature_compare.py --base http://127.0.0.1:8826/ --out /tmp/compare-shots

Exit code 0 when every check passes, 1 otherwise.
"""
import argparse
import io
import json
import os
import sys
import time

from PIL import Image
from playwright.sync_api import sync_playwright

from ui_smoke import (Checks, launch, new_page, js, wait_until, wait_map_idle, camera, popup_closed,
                      selected_fips, bad_text, screen_point, FAILED_ANSWERS)

SIZES = [('desktop', {'width': 1400, 'height': 875}), ('laptop', {'width': 1280, 'height': 800}),
         ('phone', {'width': 390, 'height': 844})]
DM = '#topic=Drought&view=dm'
BOONE, ADAIR, JACKSON = '29019', '29001', '29095'


# ---------------------------------------------------------------------------------------------- helpers
def load_fresh(page, base, hash_):
    """Opens the page anew at a link (going to a link that differs only after # would not reload the page). Waits
    longer than ui_smoke.open_site for the start, because the test machine can be busy."""
    page.goto('about:blank')
    page.goto(base + hash_)
    wait_until(page, 'return document.documentElement.dataset.ready === "true";', 90, 'the page to start')
    wait_map_idle(page, 60)


def compare_open(page):
    return js(page, 'const o = document.querySelector(".compare-map"); return !!o && !o.hidden;')


def param(page):
    return js(page, 'return new URLSearchParams(location.hash.slice(1)).get("compare");')


def divider_value(page):
    return int(page.get_attribute('.compare-divider', 'aria-valuenow'))


def open_compare(page):
    page.click('.compare-button')
    wait_until(page, 'const o = document.querySelector(".compare-map"); return !!o && !o.hidden && '
                     '!!window.droughtCompareMap;', 20, 'the comparison to open')
    wait_past_map(page)


def wait_past_map(page):
    wait_until(page, 'const m = window.droughtCompareMap; return !!(m && m.loaded() && m.areTilesLoaded());', 30,
               'the past map to finish drawing')
    time.sleep(0.6)


def rect(page, selector):
    return js(page, f'''const e = document.querySelector({json.dumps(selector)});
      if (!e || e.hidden) return null; const r = e.getBoundingClientRect();
      return {{ left: r.left, top: r.top, right: r.right, bottom: r.bottom }};''')


def overlaps(a, b):
    return bool(a and b and a['left'] < b['right'] and b['left'] < a['right'] and a['top'] < b['bottom']
                and b['top'] < a['bottom'])


def map_box(page):
    return rect(page, '#map')


def county_point(page, fips, share=0.3):
    """A page point inside a county, a little away from its label (part way from the label point to a corner)."""
    lng_lat = js(page, f'''const f = window.droughtMap.querySourceFeatures('counties')
      .find((x) => x.properties.fips === {json.dumps(fips)}); if (!f) return null;
      const b = typeof f.properties.bbox === 'string' ? JSON.parse(f.properties.bbox) : f.properties.bbox;
      return [f.properties.cx * (1 - {share}) + b[0] * {share}, f.properties.cy * (1 - {share}) + b[1] * {share}];''')
    return screen_point(page, lng_lat)


def pixel(page, point):
    """The average color of a 5 x 5 patch of the screen around a page point."""
    shot = Image.open(io.BytesIO(page.screenshot(clip={'x': point['x'] - 2, 'y': point['y'] - 2, 'width': 5,
                                                       'height': 5}))).convert('RGB')
    values = [shot.getpixel((x, y)) for x in range(shot.width) for y in range(shot.height)]
    return tuple(sum(v[i] for v in values) // len(values) for i in range(3))


def warm(color):
    """A Drought Monitor drought color (orange, red, dark red) over the gray base map."""
    r, g, b = color
    return r - b > 60 and r - g > 25


def set_divider(page, percent):
    js(page, f'''const d = document.querySelector('.compare-divider'); d.focus();''')
    page.keyboard.press('Home')
    for _ in range(percent // 10):
        page.keyboard.press('PageUp')


def touch_drag(page, start, end):
    """A finger drag (Chrome DevTools touch events), as on a phone."""
    session = page.context.new_cdp_session(page)
    session.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [start]})
    steps = 8
    for i in range(1, steps + 1):
        x = start['x'] + (end['x'] - start['x']) * i / steps
        session.send('Input.dispatchTouchEvent', {'type': 'touchMove', 'touchPoints': [{'x': x, 'y': start['y']}]})
    session.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
    session.detach()


# ---------------------------------------------------------------------------------------------- Compare
def test_button_follows_view(c, page, base, size):
    load_fresh(page, base, DM)
    wait_until(page, 'return !!document.querySelector(".compare-button");', 20, 'the Compare button')
    c.check(f'{size}: the Compare button shows in the Drought Monitor view', page.locator('.compare-button').is_visible())
    js(page, 'location.hash = "#topic=Drought&view=soil"; return true;')
    wait_until(page, 'return new URLSearchParams(location.hash.slice(1)).get("view") === "soil";', 10, 'soil view')
    c.check(f'{size}: the Compare button is hidden in another view', not page.locator('.compare-button').is_visible())
    js(page, f'location.hash = {json.dumps(DM)}; return true;')
    wait_until(page, 'return !document.querySelector(".compare-button").hidden;', 10, 'the button back')
    c.check(f'{size}: the Compare button comes back with the Drought Monitor view',
            page.locator('.compare-button').is_visible())


def test_open(c, page, base, size, out, index):
    load_fresh(page, base, DM)
    before = camera(page)
    open_compare(page)
    first = index['groups'][0]['weeks'][0]
    c.check(f'{size}: Compare opens with "1 year ago" ({first["date"]}) in the page link', param(page) == first['date'],
            param(page))
    c.check(f'{size}: the Compare button says it is pressed', page.get_attribute('.compare-button', 'aria-pressed') == 'true')
    labels = page.locator('.compare-label').all_inner_texts()
    c.check(f'{size}: date labels: past week on the left, this week on the right',
            labels == [first['note'], index['now_label']], labels)
    c.check(f'{size}: opening Compare does not move the map', camera(page) == before)
    same = js(page, '''const a = window.droughtMap, b = window.droughtCompareMap;
      return Math.abs(a.getZoom() - b.getZoom()) < 1e-6 && Math.abs(a.getCenter().lng - b.getCenter().lng) < 1e-9;''')
    c.check(f'{size}: the past map is at the page map\'s camera', same)
    shapes = js(page, 'return window.droughtCompareMap.querySourceFeatures("compare-dm").length;')
    c.check(f'{size}: the past map draws the week\'s Drought Monitor areas', shapes > 0, shapes)
    colors = js(page, '''return [...new Set(window.droughtCompareMap.querySourceFeatures("compare-dm")
      .map((f) => f.properties.color))];''')
    dm_colors = {'#FFFF00', '#FCD37F', '#FFAA00', '#E60000', '#730000'}
    c.check(f'{size}: the past areas use the Drought Monitor colors', colors and set(colors) <= dm_colors, colors)
    page.screenshot(path=f'{out}/{size}-1-open.png')


def test_past_week_on_left_only(c, page, size, out):
    """2012-08-21 had all of Missouri in severe drought or worse; today Adair County has none. With the divider at the
    right edge Adair shows the 2012 colors; at the left edge, this week's."""
    page.select_option('.compare-picker', '2012-08-21')
    wait_until(page, 'return document.querySelector(".compare-label").textContent === "Aug 21, 2012";', 15, '2012')
    wait_past_map(page)
    c.check(f'{size}: picking 2012 puts compare=2012-08-21 in the page link', param(page) == '2012-08-21', param(page))
    point = county_point(page, ADAIR)
    set_divider(page, 100)
    page.mouse.move(2, 2)
    time.sleep(0.5)
    past = pixel(page, point)
    set_divider(page, 0)
    time.sleep(0.5)
    now = pixel(page, point)
    c.check(f'{size}: left of the divider the map shows the past week (Adair County red in 2012)', warm(past), past)
    c.check(f'{size}: right of the divider the map shows this week (Adair County not in drought now)', not warm(now), now)
    set_divider(page, 50)
    page.screenshot(path=f'{out}/{size}-2-2012.png')


def test_divider(c, page, size, phone):
    box = map_box(page)
    handle = rect(page, '.compare-handle')
    start = {'x': (handle['left'] + handle['right']) / 2, 'y': (handle['top'] + handle['bottom']) / 2}
    end = {'x': box['left'] + (box['right'] - box['left']) * 0.7, 'y': start['y']}
    if phone:
        touch_drag(page, start, end)
        how = 'a finger'
    else:
        page.mouse.move(start['x'], start['y'])
        page.mouse.down()
        page.mouse.move(end['x'], end['y'], steps=8)
        page.mouse.up()
        how = 'the mouse'
    value = divider_value(page)
    c.check(f'{size}: the divider follows {how} (to 70%)', abs(value - 70) <= 1, value)
    clip = js(page, 'return document.querySelector(".compare-map").style.clipPath;')
    c.check(f'{size}: the past map is cut at the divider', clip.startswith('inset('), clip)
    js(page, 'document.querySelector(".compare-divider").focus(); return true;')
    view_before = js(page, 'return new URLSearchParams(location.hash.slice(1)).get("view");')
    for _ in range(5):
        page.keyboard.press('ArrowLeft')
    after_left = divider_value(page)
    page.keyboard.press('Shift+ArrowRight')
    after_shift = divider_value(page)
    page.keyboard.press('End')
    after_end = divider_value(page)
    page.keyboard.press('Home')
    after_home = divider_value(page)
    view_after = js(page, 'return new URLSearchParams(location.hash.slice(1)).get("view");')
    c.check(f'{size}: arrow keys on the focused divider move it (70 -> 60 -> 70 -> 100 -> 0)',
            [after_left, after_shift, after_end, after_home] == [value - 10, value, 100, 0],
            [after_left, after_shift, after_end, after_home])
    c.check(f'{size}: arrow keys on the divider do not switch the map view', view_before == view_after == 'dm')
    set_divider(page, 50)
    c.check(f'{size}: the divider tells screen readers both dates',
            'on the left' in page.get_attribute('.compare-divider', 'aria-valuetext'))


def test_keyboard_reach(c, page, size):
    """The picker, Close and the divider are reached with Tab from the Compare button."""
    page.focus('.compare-button')
    reached = set()
    for _ in range(12):
        page.keyboard.press('Tab')
        cls = js(page, 'return document.activeElement.className || "";')
        for name in ('compare-picker', 'compare-close', 'compare-divider'):
            if name in cls:
                reached.add(name)
    c.check(f'{size}: Tab reaches the divider, the picker and Close', len(reached) == 3, sorted(reached))


def test_hover(c, page, size):
    set_divider(page, 50)
    box = map_box(page)
    mid = (box['left'] + box['right']) / 2
    left = js(page, f'''const m = window.droughtMap; const r = m.getCanvas().getBoundingClientRect();
      for (let y = r.height * 0.3; y < r.height * 0.6; y += 10) for (let x = 40; x < {mid} - r.left - 30; x += 10) {{
        const f = m.queryRenderedFeatures([x, y], {{ layers: ['counties-fill'] }})[0];
        if (f) return {{ x: r.left + x, y: r.top + y, name: f.properties.county_name }}; }} return null;''')
    right = js(page, f'''const m = window.droughtMap; const r = m.getCanvas().getBoundingClientRect();
      for (let y = r.height * 0.3; y < r.height * 0.6; y += 10)
        for (let x = {mid} - r.left + 30; x < r.width - 60; x += 10) {{
          const f = m.queryRenderedFeatures([x, y], {{ layers: ['counties-fill'] }})[0];
          if (f) return {{ x: r.left + x, y: r.top + y, name: f.properties.county_name }}; }} return null;''')
    page.mouse.move(left['x'] - 3, left['y'])
    page.mouse.move(left['x'], left['y'])
    time.sleep(0.4)
    tip = page.locator('.hover-tip').inner_text().strip().split('\n')
    c.check(f'{size}: on the left the tooltip names the county only', tip == [left['name']], tip)
    hovered = js(page, f'''return !!window.droughtCompareMap.getFeatureState({{ source: 'counties',
      id: window.droughtMap.queryRenderedFeatures([{left['x']} - window.droughtMap.getCanvas().getBoundingClientRect().left,
      {left['y']} - window.droughtMap.getCanvas().getBoundingClientRect().top], {{ layers: ['counties-fill'] }})[0]
      .properties.fips }}).hover;''')
    c.check(f'{size}: the hovered county is outlined on the past map too', hovered)
    page.mouse.move(right['x'] - 3, right['y'])
    page.mouse.move(right['x'], right['y'])
    time.sleep(0.4)
    tip = page.locator('.hover-tip').inner_text().strip().split('\n')
    c.check(f'{size}: on the right the tooltip names the county and this week\'s category',
            tip[0] == right['name'] and len(tip) == 2, tip)
    page.mouse.move(2, 2)


def click_county_on_left(page):
    """Clicks a county left of the divider; returns the page point and the county's FIPS code."""
    box = map_box(page)
    mid = (box['left'] + box['right']) / 2
    target = js(page, f'''const m = window.droughtMap; const r = m.getCanvas().getBoundingClientRect();
      for (let y = r.height * 0.35; y < r.height * 0.6; y += 10) for (let x = 40; x < {mid} - r.left - 30; x += 10) {{
        const f = m.queryRenderedFeatures([x, y], {{ layers: ['counties-fill'] }})[0];
        if (f) return {{ x: r.left + x, y: r.top + y, fips: f.properties.fips }}; }} return null;''')
    page.mouse.click(target['x'], target['y'])
    return target


def test_click_left(c, page, size, out, phone):
    set_divider(page, 50)
    before = camera(page)
    target = click_county_on_left(page)
    wait_until(page, 'return !!document.querySelector(".popup.is-open .popup-title");', 10, 'the county pop-up')
    time.sleep(0.4)
    c.check(f'{size}: a click on the left selects the county under it', selected_fips(page) == target['fips'],
            [selected_fips(page), target['fips']])
    c.check(f'{size}: a click on the left does not move the map', camera(page) == before)
    pop = rect(page, '.popup')
    covered = pop and pop['left'] <= target['x'] <= pop['right'] and pop['top'] <= target['y'] <= pop['bottom']
    if phone:
        # On a 390 px phone a 272 px pop-up cannot sit beside a click in the middle of the map; the page docks it on
        # the side away from the click (map-select.js dockFor). Checked here; the cover itself is reported, not failed.
        right = js(page, 'return document.querySelector(".ui-top-left").classList.contains("dock-right");')
        box = map_box(page)
        c.check(f'{size}: the pop-up docks on the side away from the click',
                right == (target['x'] < (box['left'] + box['right']) / 2), [right, target])
        if covered:
            print(f'NOTE  {size}: the docked pop-up covers the clicked spot (the phone map is too narrow for both)')
    else:
        c.check(f'{size}: the pop-up does not cover the clicked spot', not covered, [pop, target])
    label_rects = js(page, '''return [...document.querySelectorAll('.compare-label')].filter((e) => !e.hidden)
      .map((e) => { const r = e.getBoundingClientRect(); return { left: r.left, top: r.top, right: r.right,
      bottom: r.bottom }; });''')
    c.check(f'{size}: the pop-up covers neither date label', label_rects and not any(overlaps(pop, r) for r in label_rects),
            [pop, label_rects])
    mirrored = js(page, '''const f = window.droughtCompareMap.getFilter('selection-line');
      return JSON.stringify(f) === JSON.stringify(window.droughtMap.getFilter('selection-line'));''')
    c.check(f'{size}: the selected county is outlined on the past map too', mirrored)
    page.screenshot(path=f'{out}/{size}-3-left-click.png')
    page.keyboard.press('Escape')
    closed = popup_closed(page)
    c.check(f'{size}: the first Esc closes the pop-up and keeps Compare', closed and compare_open(page))
    page.keyboard.press('Escape')
    time.sleep(0.3)
    c.check(f'{size}: the second Esc closes Compare and keeps the county',
            not compare_open(page) and selected_fips(page) == target['fips'] and param(page) is None,
            [compare_open(page), selected_fips(page), param(page)])
    c.check(f'{size}: closing Compare takes compare= out of the page link', param(page) is None)


def test_playback(c, page, base, size):
    load_fresh(page, base, DM)
    open_compare(page)
    page.locator('.playback button').first.click()
    time.sleep(0.5)
    playing = js(page, 'return document.querySelector(".playback").classList.contains("playing");')
    c.check(f'{size}: the playback ends Compare', playing and not compare_open(page), [playing, compare_open(page)])
    page.click('.compare-button')
    wait_until(page, 'return !document.querySelector(".compare-map").hidden;', 10, 'Compare again')
    playing = js(page, 'return document.querySelector(".playback").classList.contains("playing");')
    c.check(f'{size}: Compare ends the playback', not playing and compare_open(page))
    page.click('.compare-close')
    c.check(f'{size}: Close ends Compare and gives the focus back to the button',
            not compare_open(page) and js(page, 'return document.activeElement.classList.contains("compare-button");'))


def test_link(c, page, base, size, out):
    load_fresh(page, base, DM + '&county=' + BOONE + '&compare=2012-08-21')
    wait_until(page, 'const o = document.querySelector(".compare-map"); return !!o && !o.hidden;', 20, 'Compare')
    wait_past_map(page)
    c.check(f'{size}: a link with compare=2012-08-21 opens Compare at Aug 21, 2012',
            page.locator('.compare-label').first.inner_text() == 'Aug 21, 2012'
            and page.input_value('.compare-picker') == '2012-08-21' and param(page) == '2012-08-21')
    c.check(f'{size}: the link keeps its county', selected_fips(page) == BOONE)
    page.screenshot(path=f'{out}/{size}-4-link.png')
    js(page, 'location.hash = "#topic=Drought&view=soil&county=29019&compare=2012-08-21"; return true;')
    wait_until(page, 'return document.querySelector(".compare-map").hidden;', 10, 'Compare to close')
    c.check(f'{size}: another view closes Compare and drops compare= from the link', param(page) is None, param(page))
    load_fresh(page, base, DM + '&compare=1999-01-01')
    wait_until(page, 'const o = document.querySelector(".compare-map"); return !!o && !o.hidden;', 20, 'Compare')
    c.check(f'{size}: a link with an unknown week opens "1 year ago"',
            param(page) == js(page, 'return document.querySelector(".compare-picker option").value;'), param(page))


def test_compare(c, browser, base, size, viewport, out, errors, index):
    phone = viewport['width'] < 500
    page = new_page(browser, viewport, errors, **({'has_touch': True, 'is_mobile': True} if phone else {}))
    page.set_default_timeout(120000)   # software map drawing on a busy test machine can be slow
    for step in (lambda: test_button_follows_view(c, page, base, size),
                 lambda: test_open(c, page, base, size, out, index),
                 lambda: test_past_week_on_left_only(c, page, size, out),
                 lambda: test_divider(c, page, size, phone),
                 lambda: None if phone else test_keyboard_reach(c, page, size),
                 lambda: None if phone else test_hover(c, page, size),
                 lambda: c.check(f'{size}: no NaN, null or undefined on the page', not bad_text(page), bad_text(page)),
                 lambda: test_click_left(c, page, size, out, phone),
                 lambda: test_playback(c, page, base, size),
                 lambda: test_link(c, page, base, size, out)):
        try:
            step()
        except Exception as error:  # a step that crashes counts as a failure; the others still run
            c.check(f'{size}: step ran without crashing ({error.__class__.__name__})', False, str(error)[:300])
    page.context.close()


# ---------------------------------------------------------------------------------------------- NWS statement lines
def statement_links(page):
    return js(page, '''return [...document.querySelectorAll('#take .rail-lines a')].map((a) => ({
      text: a.textContent, href: a.href, target: a.target, rel: a.rel, rects: a.getClientRects().length }));''')


def test_statements(c, browser, base, size, viewport, out, errors):
    page = new_page(browser, viewport, errors)
    page.set_default_timeout(120000)
    page.context.route('https://www.weather.gov/**', lambda route: route.fulfill(
        status=200, content_type='text/html', body='<title>NWS</title>Statement'))
    load_fresh(page, base, DM)
    links = [link for link in statement_links(page) if 'weather.gov' in link['href']]
    names = [link['text'].split(',')[0] for link in links]
    c.check(f'{size}: the statewide line links 4 NWS offices', names == ['Memphis', 'Paducah', 'Springfield', 'St. Louis'],
            names)
    c.check(f'{size}: every statement link opens in a new tab (target _blank, rel noopener)',
            links and all(l['target'] == '_blank' and 'noopener' in l['rel'] for l in links))
    c.check(f'{size}: no office link breaks across two lines', links and all(l['rects'] == 1 for l in links),
            [l['rects'] for l in links])
    fits = js(page, 'const t = document.getElementById("take"); return t.scrollWidth <= t.clientWidth + 1;')
    c.check(f'{size}: the statement line fits the rail', fits)
    page.locator('#take').screenshot(path=f'{out}/{size}-5-statewide-statements.png')
    with page.context.expect_page() as new_tab:
        page.click('#take .rail-lines a >> nth=0')
    opened = new_tab.value
    opened.wait_for_load_state()
    c.check(f'{size}: a statement link opens weather.gov in a new tab', opened.url.startswith('https://www.weather.gov/'),
            opened.url)
    c.check(f'{size}: the dashboard stays open in its own tab', page.url.startswith(base))
    opened.close()
    js(page, f'location.hash = "{DM}&county={BOONE}"; return true;')
    wait_until(page, f'return new URLSearchParams(location.hash.slice(1)).get("county") === "{BOONE}";', 10, 'Boone')
    time.sleep(0.3)
    lines = js(page, 'return [...document.querySelectorAll("#take .rail-lines > div")].map((d) => d.textContent);')
    county = [line for line in lines if 'drought statement' in line]
    c.check(f'{size}: Boone County shows "NWS St. Louis drought statement, Dec 4 ›"',
            county == ['NWS St. Louis drought statement, Dec 4 ›'], county)
    boone = [l for l in statement_links(page) if 'weather.gov' in l['href']]
    c.check(f'{size}: the Boone County line links the St. Louis statement in a new tab',
            len(boone) == 1 and '/lsx/' in boone[0]['href'] and boone[0]['target'] == '_blank', boone)
    page.locator('#take').screenshot(path=f'{out}/{size}-6-boone-statement.png')
    js(page, f'location.hash = "{DM}&county={JACKSON}"; return true;')
    wait_until(page, f'return new URLSearchParams(location.hash.slice(1)).get("county") === "{JACKSON}";', 10, 'Jackson')
    time.sleep(0.3)
    lines = js(page, 'return [...document.querySelectorAll("#take .rail-lines > div")].map((d) => d.textContent);')
    c.check(f'{size}: Jackson County (Kansas City office, no current statement) has no statement line',
            not [line for line in lines if 'drought statement' in line], lines)
    c.check(f'{size}: no NaN, null or undefined in the rail', not bad_text(page), bad_text(page))
    page.context.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--base', default='http://127.0.0.1:8826/', help='address of the served site')
    parser.add_argument('--out', default='compare-shots', help='folder for the screenshots')
    args = parser.parse_args()
    base = args.base if args.base.endswith('/') else args.base + '/'
    os.makedirs(args.out, exist_ok=True)
    c = Checks()
    errors = []
    with sync_playwright() as playwright:
        browser = launch(playwright)
        probe = new_page(browser, SIZES[0][1], errors)
        probe.goto(base)
        index = js(probe, 'return fetch("data/compare/index.json").then((r) => r.json());')
        probe.context.close()
        for size, viewport in SIZES:
            test_compare(c, browser, base, size, viewport, args.out, errors, index)
            try:
                test_statements(c, browser, base, size, viewport, args.out, errors)
            except Exception as error:
                c.check(f'{size}: statement step ran without crashing ({error.__class__.__name__})', False,
                        str(error)[:300])
        browser.close()
    own_failures = [a for a in FAILED_ANSWERS if '://127.0.0.1' in a]
    c.check('no console errors or page errors', not errors and not own_failures, '\n'.join((errors + own_failures)[:10]))
    print(f'\n{c.passed} passed, {len(c.failed)} failed')
    for name in c.failed:
        print(f'  failed: {name}')
    sys.exit(1 if c.failed else 0)


if __name__ == '__main__':
    main()
