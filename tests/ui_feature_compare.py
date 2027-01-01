"""Browser test of the Compare swipe (site/js/features/compare.js) and the NWS drought statement lines under the
takeaway (pipeline/features/f_nws_statements.py), in headless Chromium through Playwright, at 1400 x 875, 1280 x 800
and 390 x 844 (a phone, with touch).

Compare: the button shows in the Drought Monitor view only; it opens a past week's map left of a divider (this week's
on the right) with a date label on each side; the divider moves by mouse, finger and arrow keys (without switching map
views); the picker changes the week and the page link (compare=YYYY-MM-DD); the past map follows every move of the page
map and copies the selected county; on the left the tooltip names the county only; a click there selects the county
without moving the map and opens no pop-up (1A v4: the cards and "All of Missouri" say it); Esc closes Compare and
keeps the county; Compare and the Drought Monitor playback end each other, and neither moves the map, at its start or its
end; a shared link opens Compare at its week; a window that changes size meanwhile still shows the whole state.
Round 4 fixes: the swipe follows a compare= link pasted into the open tab and Back/Forward; compare= is dropped
whenever the swipe is not open; every picker choice reads whole; the playback button is hidden while comparing.
Round 5 (1A v4): the button is a labeled "Compare" text button; going from Compare to every other map view (and every
other topic) turns Compare off and lands on the view picked, never back on the Drought Monitor, and a compare= link
to another view stays on that view. The 12-month look-back is always there on the Drought Monitor: dragging along the
chart (or its slider) shows that week on the map with its date and share in drought, without pressing play, and "Back
to current" returns; the chart has a drag handle only where dragging changes the map (Drought Monitor, streamflow
drought forecast), and none elsewhere (Soil moisture, 30-day rain, ...).
Statements: the statewide line names each office with a current statement, each a link that opens weather.gov in a new tab and stays on one line;
a county gets its office's line; a county of an office with no current statement gets none.

Usage (from the repository root, with the site served locally):
    python3 -m http.server 8826 --directory site &
    python3 tests/ui_feature_compare.py --base http://127.0.0.1:8826/ --out /tmp/compare-shots

Exit code 0 when every check passes, 1 otherwise.
"""
import re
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
    words = page.locator('.compare-button').inner_text().strip()
    c.check(f'{size}: round 5: the button is labeled "Compare" in words, not an unlabeled icon',
            words == 'Compare' and not page.locator('.compare-button svg').count(), words)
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


PICKER_OVERFLOW = r"""const s = document.querySelector('.compare-picker'); const cs = getComputedStyle(s);
  const pen = document.createElement('canvas').getContext('2d');
  pen.font = `${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`;
  const room = s.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight) - 22;   // 22 px: the arrow
  return [...s.options].filter((o) => pen.measureText(o.textContent).width > room).map((o) => o.textContent);"""

FIRST_CHOICES = """return [...document.querySelectorAll('.compare-picker optgroup')].map((g) =>
  [g.label, g.querySelector('option').textContent]);"""


def test_bar(c, page, size, out):
    """Round 4 item 6: every picker choice reads whole in the closed picker; the playback button is hidden while
    Compare is open (it sat under the divider) and comes back on close."""
    cut = js(page, PICKER_OVERFLOW)
    c.check(f'{size}: round 4 item 6: every picker choice reads whole in the closed picker', not cut, cut[:5])
    texts = js(page, FIRST_CHOICES)
    # The choices move with each week's data, so check their shape rather than fixed dates.
    shapes = [r'1 year ago, [A-Z][a-z]{2} \d{1,2}, \d{4}', r'\d{4}: [A-Z][a-z]{2} \d{1,2}, \d{1,3}%', r'[A-Z][a-z]+ \d{4}']
    c.check(f'{size}: round 4 item 6: short choices (like "1 year ago, Dec 16, 2025", "2000: May 23, 76%", "December 2026")',
            len(texts) == 3 and all(re.fullmatch(p, t[1]) for p, t in zip(shapes, texts)), texts)
    bar, box = rect(page, '.compare-bar'), map_box(page)
    c.check(f'{size}: round 4 item 6: the picker bar lies inside the map',
            bar['left'] >= box['left'] and bar['right'] <= box['right'], [bar, box])
    c.check(f'{size}: round 4 item 6: the playback button is hidden while Compare is open',
            not page.locator('.playback').is_visible())
    page.locator('.compare-bar').screenshot(path=f'{out}/{size}-0-picker-bar.png')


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
    """The divider, the picker and Close are reached with Tab, in that order. Since round 2 the page's Tab order
    follows the screen (top bar, view buttons, story card, map, data card, dock), so the Compare parts, which sit on
    the map, come before the Compare button in the dock: from the button, Tab wraps past the top bar first. The test
    goes once round the whole page from the button (until the focus is back on it) instead of a fixed 12 presses."""
    page.focus('.compare-button')
    order = []
    for _ in range(80):
        page.keyboard.press('Tab')
        if js(page, 'return document.activeElement.classList.contains("compare-button");'):
            break
        cls = js(page, 'return document.activeElement.className || "";')
        for name in ('compare-divider', 'compare-picker', 'compare-close'):
            if name in cls and name not in order:
                order.append(name)
    c.check(f'{size}: Tab reaches the divider, the picker and Close', len(order) == 3, order)
    c.check(f'{size}: Tab meets them in screen order (divider, picker, Close)',
            order == ['compare-divider', 'compare-picker', 'compare-close'], order)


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
    c.check(f'{size}: on the right the tooltip names the county, this week\'s category and its date',
            tip[0] == right['name'] and len(tip) == 3 and tip[2].startswith('U.S. Drought Monitor, '), tip)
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
    """1A v4: a county has no pop-up. A click on the left selects the county (the story card and the cards switch to
    it, with "< All of Missouri" at the top of the story card), the map stays put, and the past map outlines it too."""
    set_divider(page, 50)
    before = camera(page)
    target = click_county_on_left(page)
    wait_until(page, f'return new URLSearchParams(location.hash.slice(1)).get("county") === "{target["fips"]}";', 10,
               'the clicked county to be selected')
    time.sleep(0.4)
    c.check(f'{size}: a click on the left selects the county under it', selected_fips(page) == target['fips'],
            [selected_fips(page), target['fips']])
    c.check(f'{size}: a click on the left does not move the map', camera(page) == before)
    c.check(f'{size}: 1A v4: a county click opens no pop-up over the swipe', popup_closed(page) and compare_open(page))
    c.check(f'{size}: 1A v4: "All of Missouri" shows at the top of the story card',
            page.locator('#story-card > .back-link').is_visible())
    label_rects = js(page, '''return [...document.querySelectorAll('.compare-label')].filter((e) => !e.hidden)
      .map((e) => { const r = e.getBoundingClientRect(); return { left: r.left, top: r.top, right: r.right,
      bottom: r.bottom }; });''')
    c.check(f'{size}: both date labels still show after the click', len(label_rects or []) == 2, label_rects)
    mirrored = js(page, '''const f = window.droughtCompareMap.getFilter('selection-line');
      return JSON.stringify(f) === JSON.stringify(window.droughtMap.getFilter('selection-line'));''')
    c.check(f'{size}: the selected county is outlined on the past map too', mirrored)
    page.screenshot(path=f'{out}/{size}-3-left-click.png')
    # With no pop-up open, the first Esc ends Compare and keeps the county; the next would go back to statewide.
    page.keyboard.press('Escape')
    time.sleep(0.3)
    c.check(f'{size}: Esc closes Compare and keeps the county',
            not compare_open(page) and selected_fips(page) == target['fips'] and param(page) is None,
            [compare_open(page), selected_fips(page), param(page)])
    c.check(f'{size}: closing Compare takes compare= out of the page link', param(page) is None)
    c.check(f'{size}: round 4 item 6: the playback button is back once Compare is closed',
            page.locator('.playback').is_visible())


PLAYING = 'return document.querySelector(".playback").classList.contains("playing");'


def test_playback(c, page, base, size):
    """Compare and the playback take over the map one at a time: opening Compare ends a running playback, and the
    playback button is hidden while Compare is open (round 4 item 6), so it cannot start under the swipe."""
    load_fresh(page, base, DM)
    before = camera(page)
    page.locator('.playback button').first.click()
    time.sleep(0.5)
    c.check(f'{size}: the playback runs before Compare opens', js(page, PLAYING))
    c.check(f'{size}: the playback does not move the map', camera(page) == before, [before, camera(page)])
    open_compare(page)
    c.check(f'{size}: Compare ends the playback', not js(page, PLAYING) and compare_open(page))
    c.check(f'{size}: round 4 item 6: no playback button under the swipe', not page.locator('.playback').is_visible())
    page.click('.compare-close')
    c.check(f'{size}: Close ends Compare and gives the focus back to the button',
            not compare_open(page) and js(page, 'return document.activeElement.classList.contains("compare-button");'))
    c.check(f'{size}: round 4 item 6: the playback button is back after Close, not playing',
            page.locator('.playback').is_visible() and not js(page, PLAYING))
    wait_map_idle(page, 60)
    c.check(f'{size}: closing Compare leaves the map where it was', camera(page) == before, [before, camera(page)])


def state_in_open_map(page):
    """True when all of Missouri shows in the part of the map the cards leave open."""
    return js(page, '''return fetch("data/meta.json").then((r) => r.json()).then(({ bbox: [west, south, east, north] }) => {
      const map = window.droughtMap, at = map.getContainer().getBoundingClientRect();
      const open = document.getElementById("map-open").getBoundingClientRect();
      const a = map.project([west, north]), b = map.project([east, south]);
      return at.left + a.x >= open.left && at.left + b.x <= open.right && at.top + a.y >= open.top && at.top + b.y <= open.bottom;
    });''')


def test_window_size(c, page, base, size, viewport):
    """A tablet turned, or a window made smaller, while Compare holds the map: the state is fitted into the new space."""
    load_fresh(page, base, DM)
    open_compare(page)
    page.set_viewport_size({'width': 1024, 'height': 700})
    time.sleep(1)
    wait_map_idle(page, 60)
    c.check(f'{size}: a smaller window shows the whole state while Compare is open', state_in_open_map(page), camera(page))
    page.click('.compare-button')
    time.sleep(1)
    wait_map_idle(page, 60)
    c.check(f'{size}: and after Compare is closed', not compare_open(page) and state_in_open_map(page), camera(page))
    page.set_viewport_size(viewport)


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


def set_hash(page, hash_):
    """Changes the address in the open tab, as pasting a link there does (a new history entry and a hashchange)."""
    js(page, f'location.hash = {json.dumps(hash_)}; return true;')


def shown_week(page):
    """The week the swipe shows (picker value and left label), or None when it is closed."""
    if not compare_open(page):
        return None
    return [page.input_value('.compare-picker'), page.locator('.compare-label').first.inner_text()]


def wait_week(page, date, timeout=20):
    """True once the swipe is open at the week."""
    body = ('const o = document.querySelector(".compare-map"); return !!o && !o.hidden && '
            f'document.querySelector(".compare-picker").value === {json.dumps(date)};')
    try:
        wait_until(page, body, timeout, date)
        return True
    except TimeoutError:
        return False


def wait_true(page, body, timeout=15):
    try:
        wait_until(page, body, timeout, 'condition')
        return True
    except TimeoutError:
        return False


NO_COMPARE = 'return !new URLSearchParams(location.hash.slice(1)).has("compare");'
D4_DRAWN = 'return window.droughtCompareMap.querySourceFeatures("compare-dm").some((f) => f.properties.cls === 4);'


def test_follow_address(c, page, base, size, index):
    """Round 4 item 3: a compare= link pasted into the open tab, and Back and Forward, change the swipe's week; a bad
    value falls back to "1 year ago" as on load; an address without compare= closes the swipe."""
    first = index['groups'][0]['weeks'][0]['date']
    dm = DM[1:]
    load_fresh(page, base, DM)
    open_compare(page)
    set_hash(page, f'{dm}&compare=2012-08-21')
    ok = wait_week(page, '2012-08-21')
    c.check(f'{size}: round 4 item 3: a compare=2012-08-21 link pasted into the tab shows Aug 21, 2012',
            ok and shown_week(page) == ['2012-08-21', 'Aug 21, 2012'], shown_week(page))
    c.check(f'{size}: round 4 item 3: the past map then draws the 2012 shapes (exceptional drought included)',
            wait_true(page, D4_DRAWN, 20))
    set_hash(page, f'{dm}&compare=2025-10-14')
    wait_week(page, '2025-10-14')
    js(page, 'history.back(); return true;')
    c.check(f'{size}: round 4 item 3: Back shows the week of the earlier address (Aug 21, 2012)',
            wait_week(page, '2012-08-21') and param(page) == '2012-08-21', [shown_week(page), param(page)])
    js(page, 'history.forward(); return true;')
    c.check(f'{size}: round 4 item 3: Forward shows Oct 14, 2025 again',
            wait_week(page, '2025-10-14') and param(page) == '2025-10-14', [shown_week(page), param(page)])
    set_hash(page, f'{dm}&compare=garbage')
    c.check(f'{size}: round 4 item 3: a bad compare= value falls back to "1 year ago" and the address says so',
            wait_week(page, first) and wait_true(page, f'return new URLSearchParams(location.hash.slice(1))'
                                                       f'.get("compare") === {json.dumps(first)};'),
            [shown_week(page), param(page)])
    set_hash(page, dm)
    closed = wait_true(page, 'return document.querySelector(".compare-map").hidden;', 10)
    c.check(f'{size}: round 4 item 3: an address without compare= closes the swipe', closed and param(page) is None,
            [shown_week(page), param(page)])
    set_hash(page, f'{dm}&compare=2012-08-21')
    c.check(f'{size}: round 4 item 3: an address with compare= opens the swipe at its week',
            wait_week(page, '2012-08-21'), shown_week(page))


def test_other_view_link(c, page, base, size):
    """Round 4 item 4: compare= stays in the address only while the swipe is open."""
    load_fresh(page, base, '#topic=Rain&view=p30&compare=2025-10-14')
    dropped = wait_true(page, NO_COMPARE)
    c.check(f'{size}: round 4 item 4: a compare= link to another view opens no swipe and drops compare=',
            dropped and not compare_open(page), js(page, 'return location.hash;'))
    time.sleep(1)
    c.check(f'{size}: round 5: the compare= link to 30-day rain stays on Rain, 30 days (does not force Drought)',
            page_view(page) == ['Rain', 'p30'], page_view(page))
    set_hash(page, 'topic=Rain&view=r7&compare=2012-08-21')
    dropped = wait_true(page, NO_COMPARE)
    c.check(f'{size}: round 4 item 4: compare= pasted with another view is dropped too',
            dropped and not compare_open(page), js(page, 'return location.hash;'))
    set_hash(page, f'{DM[1:]}&compare=2012-08-21')
    c.check(f'{size}: round 4 item 4: the same link in the Drought Monitor view opens the swipe',
            wait_week(page, '2012-08-21'), shown_week(page))


def page_view(page):
    """[topic, view] from the page address."""
    return js(page, 'const p = new URLSearchParams(location.hash.slice(1)); return [p.get("topic"), p.get("view")];')


def view_buttons(page):
    return js(page, 'return fetch("data/meta.json").then((r) => r.json()).then((m) => m.view_buttons);')


def reopen_compare(page):
    """Back to the Drought Monitor in the open tab, with the swipe open."""
    if page_view(page) != ['Drought', 'dm']:
        set_hash(page, DM[1:])
    wait_true(page, 'const b = document.querySelector(".compare-button"); return !!b && !b.hidden;', 10)
    if not compare_open(page):
        open_compare(page)


def landed(page, topic, view):
    """True once the page shows the view with Compare off, and still does a moment later (no jump back)."""
    body = (f'const p = new URLSearchParams(location.hash.slice(1)); return p.get("topic") === {json.dumps(topic)} '
            f'&& p.get("view") === {json.dumps(view)} && !p.has("compare") && '
            '(!document.querySelector(".compare-map") || document.querySelector(".compare-map").hidden);')
    if not wait_true(page, body, 15):
        return False
    time.sleep(0.8)
    return js(page, body) and not page.locator('.compare-button').is_visible()


def test_every_view(c, page, base, size, every):
    """Round 5: from Compare, picking any other map view (a view button) or topic (a topic button) turns Compare off
    and stays on the pick. every: all 20 other views (at the first size); otherwise, to keep the run short, one view of
    the Drought topic and each other topic's button."""
    load_fresh(page, base, DM)
    buttons = view_buttons(page)
    if not every:
        firsts = {}
        for b in buttons:
            firsts.setdefault(b['topic'], b)
        buttons = [b for b in buttons if b['key'] == 'soil'] + [b for t, b in firsts.items() if t != 'Drought']
    failed = []
    for b in buttons:
        if b['key'] == 'dm':
            continue
        reopen_compare(page)
        if b['topic'] == 'Drought':
            page.click(f'#view-pills .pill[data-key="{b["key"]}"]')
        else:
            page.click(f'#topic-pills .pill[data-key="{b["topic"]}"]')
            first = [x for x in buttons if x['topic'] == b['topic']][0]['key']
            if not landed(page, b['topic'], first):
                failed.append(f'topic {b["topic"]} -> {page_view(page)}')
                continue
            if b['key'] != first:
                page.click(f'#view-pills .pill[data-key="{b["key"]}"]')
        if not landed(page, b['topic'], b['key']):
            failed.append(f'{b["key"]} -> {page_view(page)}')
    tested = len([b for b in buttons if b['key'] != 'dm'])
    what = f'each of the {tested} other map views' if every else f'{tested} other views and topics'
    c.check(f'{size}: round 5: from Compare, picking {what} turns Compare off and stays on the pick',
            not failed and tested >= (20 if every else 5), failed)
    reopen_compare(page)
    set_hash(page, 'topic=Rain&view=r7')
    c.check(f'{size}: round 5: a link to another view typed while comparing stays on that view',
            landed(page, 'Rain', 'r7'), page_view(page))


# ---------------------------------------------------------------------------------------------- the look-back
LOOKBACK = """const l = document.querySelector(".playback-label"), r = document.querySelector(".playback-range");
  const m = window.droughtMap;
  return { label: l ? l.textContent : null, value: r ? Number(r.value) : null, max: r ? Number(r.max) : null,
           past: m.getLayoutProperty("playback", "visibility") === "visible",
           handle: document.getElementById("chart").classList.contains("scrubbable") };"""
PAST_EXTRAS = """const box = document.getElementById("legend"), badge = box.querySelector(".lookback-badge");
  const m = window.droughtMap, i = Number(document.querySelector(".playback-range").value);
  const c = window.Chart.getChart(document.getElementById("chart"));
  const names = ["D0", "D1", "D2", "D3", "D4"];
  const pct = (v) => (v > 0 && v < 0.5 ? " <1%" : ` ${Math.round(v)}%`);
  const value = (n) => { const d = c.data.datasets.find((x) => x.label.startsWith(n)); const y = d && d.data[i].y; return Number.isFinite(y) ? y : 0; };
  const has = !!m.getLayer("lookback-now");
  return { badge: badge ? badge.textContent : null, shares: [...box.querySelectorAll(".lookback-share")].map((e) => e.textContent),
           expected: names.map((n) => pct(value(n))),
           week: window.__dmWeeks ? window.__dmWeeks[i] : null,
           dateText: (document.querySelector(".playback-label b") || {}).textContent,
           nowLine: has ? m.getLayoutProperty("lookback-now", "visibility") : null,
           dash: has && Array.isArray(m.getPaintProperty("lookback-now", "line-dasharray")) };"""
HERO = '''const box = document.querySelector("#hero .hero-box") || { dataset: {}, querySelectorAll: () => [] };
  return { view: box.dataset.headline || "", lines: [...box.querySelectorAll(":scope > div > div")].map((d) => d.textContent.trim()) };'''
PLAY_RUNNING = 'return document.querySelector(".playback button").getAttribute("aria-label") === "Pause";'


def drag_chart(page, start, end, phone):
    """Drags along the chart from one share of its width to another (a finger on a phone)."""
    page.locator('#chart').scroll_into_view_if_needed()
    box = rect(page, '#chart')
    y = box['top'] + (box['bottom'] - box['top']) * 0.6
    a = {'x': box['left'] + (box['right'] - box['left']) * start, 'y': y}
    b = {'x': box['left'] + (box['right'] - box['left']) * end, 'y': y}
    if phone:
        touch_drag(page, a, b)
    else:
        page.mouse.move(a['x'], a['y'])
        page.mouse.down()
        page.mouse.move(b['x'], b['y'], steps=8)
        page.mouse.up()
    time.sleep(0.6)


def test_lookback(c, page, base, size, out, phone):
    """Round 5: the 12-month look-back is always there on the Drought Monitor, and the chart is its handle."""
    load_fresh(page, base, DM)
    rest = js(page, LOOKBACK)
    c.check(f'{size}: round 5: the look-back slider and week show without pressing play',
            page.locator('.playback-range').is_visible() and page.locator('.playback-label').is_visible()
            and 'of Missouri in drought' in (rest['label'] or '') and rest['value'] == rest['max'], rest)
    c.check(f'{size}: round 5: the Drought Monitor chart has a drag handle at this week', rest['handle'])
    c.check(f'{size}: round 5: "Back to current" is hidden while the map is current',
            not page.locator('.playback-stop').is_visible())
    drag_chart(page, 0.15, 0.45, phone)
    moved = js(page, LOOKBACK)
    c.check(f'{size}: round 5: dragging along the chart shows that week on the map (no play needed)',
            moved['past'] and 0 < moved['value'] < moved['max'] and not js(page, PLAY_RUNNING), moved)
    c.check(f'{size}: round 5: the dragged week shows its date and share of Missouri in drought',
            moved['label'] != rest['label'] and bool(re.search(
                r'[A-Z][a-z]{2} \d{1,2}, \d{4}: \d+% of Missouri in drought', moved['label'] or '')), moved['label'])
    c.check(f'{size}: round 5: "Back to current" shows while a past week is on the map',
            page.locator('.playback-stop').is_visible() and page.locator('.playback-stop').inner_text() == 'Back to current')
    page.screenshot(path=f'{out}/{size}-7-lookback-dragged.png')
    page.click('.playback-stop')
    time.sleep(0.5)
    back = js(page, LOOKBACK)
    c.check(f'{size}: round 5: "Back to current" returns to this week\'s map',
            not back['past'] and back['value'] == back['max'] and back['label'] == rest['label'], back)
    page.locator('.playback-range').fill('5')
    time.sleep(0.4)
    c.check(f'{size}: round 5: the slider also shows a past week without play', js(page, LOOKBACK)['past'])
    page.click('.playback-stop')
    # Round 3 critic items e and f: the story card's legend follows the week, this week's D2+ areas stay dashed on
    # the map, the page hears a 'dd:week' event, and a county's words are the county's own.
    page.evaluate("() => { window.__ddWeeks = []; window.addEventListener('dd:week', (e) => window.__ddWeeks.push(e.detail.week)); }")
    page.evaluate("async () => { window.__dmWeeks = (await (await fetch('data/dm_weekly.json')).json()).weeks; }")
    page.locator('.playback-range').fill('20')
    time.sleep(0.6)
    past = js(page, PAST_EXTRAS)
    c.check(f'{size}: round 3 f: a past week puts a "Showing <date>" badge and each category\'s share in the legend',
            past['badge'] == f'Showing {past["dateText"]}' and len(past['shares']) == 5
            and all(re.fullmatch(r' (<1|\d{1,3})%', t) for t in past['shares']), past)
    c.check(f'{size}: round 3 f: the legend shares are the chart\'s values for that week',
            past['shares'] == past['expected'], [past['shares'], past['expected']])
    c.check(f'{size}: round 3 f: this week\'s D2-or-worse areas stay on the map as a dashed line',
            past['nowLine'] == 'visible' and past['dash'])
    # r2 lookback: the story card's headline follows the week shown (v4 mockup: "23% of Missouri was in drought").
    hero = js(page, HERO)
    c.check(f'{size}: r2: the headline gives the past week\'s share of Missouri in drought and its date',
            hero['view'] == 'dm-past' and re.fullmatch(r'\d+% of Missouri was in drought', hero['lines'][1])
            and hero['lines'][2].startswith(f'Week of {past["dateText"]}.'), hero)
    page.click('.playback-stop')
    time.sleep(0.5)
    back = js(page, PAST_EXTRAS)
    c.check(f'{size}: r2: "Back to current" brings back the pipeline\'s headline for this week',
            js(page, HERO)['view'] == 'pipeline', js(page, HERO))
    events = js(page, 'return window.__ddWeeks;')
    c.check(f'{size}: round 3 f: "Back to current" takes the badge, the shares and the dashed line away',
            back['badge'] is None and not back['shares'] and back['nowLine'] in (None, 'none'), back)
    c.check(f'{size}: round 3 f: a dd:week event names the week shown, then null on "Back to current"',
            len(events) >= 2 and events[-2] == past['week'] and events[-1] is None, events)
    load_fresh(page, base, DM + '&county=29091')
    words = js(page, LOOKBACK)['label'] or ''
    c.check(f'{size}: round 3 e: with Howell County picked the week\'s words are the county\'s ("Howell 100% in drought (D3)")',
            bool(re.fullmatch(r'[A-Z][a-z]{2} \d{1,2}, \d{4}: Howell (<1|\d{1,3})% in drought( \(D\d\))?', words))
            and 'Missouri' not in words, words)
    page.locator('.playback-range').fill('20')
    time.sleep(0.6)
    county = js(page, PAST_EXTRAS)
    hero = js(page, HERO)
    c.check(f'{size}: r2: with Howell County picked, a past week\'s headline is Howell\'s category that week',
            hero['view'] == 'dm-past' and hero['lines'][0].startswith('Howell County')
            and re.fullmatch(r'D\d [A-Z][a-z]+ (dry|drought)|No drought', hero['lines'][1]), hero)
    c.check(f'{size}: round 3 e: a past week\'s words and legend shares are Howell County\'s, from its chart',
            'Howell' in (js(page, LOOKBACK)['label'] or '') and county['shares'] == county['expected'],
            [js(page, LOOKBACK)['label'], county['shares'], county['expected']])
    page.screenshot(path=f'{out}/{size}-10-howell-past-week.png')
    page.click('.playback-stop')
    open_compare(page)
    drag_chart(page, 0.2, 0.3, phone)
    now = js(page, LOOKBACK)
    c.check(f'{size}: round 5: dragging the chart while comparing turns Compare off and shows that week',
            not compare_open(page) and now['past'] and param(page) is None, now)
    page.click('.playback-stop')
    for topic, view in (('Drought', 'soil'), ('Rain', 'p30'), ('Groundwater', 'wlvl')):
        set_hash(page, f'topic={topic}&view={view}')
        wait_true(page, f'return new URLSearchParams(location.hash.slice(1)).get("view") === "{view}";', 10)
        time.sleep(0.8)
        c.check(f'{size}: round 5: no drag handle on {topic} / {view} (hovering only reads the chart)',
                not js(page, LOOKBACK)['handle'] and not page.locator('.playback').is_visible())
    page.screenshot(path=f'{out}/{size}-8-no-handle-gw.png')
    set_hash(page, 'topic=Streams&view=dcast')
    ok = wait_true(page, 'return document.getElementById("chart").classList.contains("scrubbable");', 20)
    c.check(f'{size}: round 5: the streamflow drought forecast chart has a drag handle', ok)
    if ok:
        before = js(page, 'return document.querySelector(".dcast-week-range").value;')
        drag_chart(page, 0.1, 0.62, phone)
        after = js(page, 'return [document.querySelector(".dcast-week-range").value, '
                         'new URLSearchParams(location.hash.slice(1)).get("week")];')
        c.check(f'{size}: round 5: dragging the forecast chart changes the forecast week on the map and in the link',
                after[0] != before and after[0] == after[1] and int(after[0]) > 1, [before, after])
        page.screenshot(path=f'{out}/{size}-9-dcast-dragged.png')


def test_compare(c, browser, base, size, viewport, out, errors, index):
    phone = viewport['width'] < 500
    page = new_page(browser, viewport, errors, **({'has_touch': True, 'is_mobile': True} if phone else {}))
    page.set_default_timeout(120000)   # software map drawing on a busy test machine can be slow
    for step in (lambda: test_button_follows_view(c, page, base, size),
                 lambda: test_open(c, page, base, size, out, index),
                 lambda: test_bar(c, page, size, out),
                 lambda: test_past_week_on_left_only(c, page, size, out),
                 lambda: test_divider(c, page, size, phone),
                 lambda: None if phone else test_keyboard_reach(c, page, size),
                 lambda: None if phone else test_hover(c, page, size),
                 lambda: c.check(f'{size}: no NaN, null or undefined on the page', not bad_text(page), bad_text(page)),
                 lambda: test_click_left(c, page, size, out, phone),
                 lambda: test_playback(c, page, base, size),
                 lambda: test_window_size(c, page, base, size, viewport) if size == SIZES[0][0] else None,
                 lambda: test_link(c, page, base, size, out),
                 lambda: test_follow_address(c, page, base, size, index),
                 lambda: test_other_view_link(c, page, base, size),
                 lambda: test_every_view(c, page, base, size, size == SIZES[0][0]),
                 lambda: test_lookback(c, page, base, size, out, phone)):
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
    # How many offices have a current statement changes day to day; check the links are real offices, in order.
    offices = {'Des Moines', 'Kansas City/Pleasant Hill', 'Kansas City', 'Pleasant Hill', 'Memphis', 'Omaha', 'Paducah',
               'Quad Cities', 'Davenport', 'Springfield', 'St. Louis', 'Topeka', 'Tulsa', 'Little Rock', 'Lincoln'}
    c.check(f'{size}: the statewide line links each NWS office with a current statement, in order',
            names == sorted(set(names)) and all(n in offices for n in names), names)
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
            # The 1A phone layout leaves the takeaway (and its NWS statement line) out of the small story card,
            # so the statement links are checked at the desktop sizes only.
            if viewport['width'] < 700:
                continue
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
