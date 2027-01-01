"""Browser test of the "Condition reports" map view (Drought tab): CMOR and CoCoRaHS condition reports of the last 60
days, built by pipeline/features/f_reports.py. Runs on the real data in site/data at 1400 x 875, 1280 x 800 and
390 x 844 (phone).

It checks what the owner asked for: one point per report (circles CMOR, squares CoCoRaHS, colored dry to wet), the
newest of a station's stacked reports drawn on top and named on hover, a click that pages through every report at the
spot newest first and then the county, the pop-up lines and the CoCoRaHS "Full report" link (a new tab), the rail
(counts, condition bar, most recent reports), the legend with both shapes, keyboard access (Tab order, skip link, focus ring), no camera moves on clicks,
pop-ups docked clear of the clicked point, no NaN, null or undefined on screen, and no console errors.

Usage (from the repository root, with the site served locally):
    python3 -m http.server 8822 --directory site &
    python3 tests/ui_feature_reports.py --base http://127.0.0.1:8822/ --out /tmp/ui-reports

Exit code 0 when every check passes, 1 otherwise.
"""
import argparse
import io
import json
import os
import re
import sys
import time

from PIL import Image
from playwright.sync_api import sync_playwright

import ui_smoke as u

VIEWPORTS = [('desktop', {'width': 1400, 'height': 875}), ('laptop', {'width': 1280, 'height': 800}),
             ('phone', {'width': 390, 'height': 844})]
VIEW_HASH = '#topic=Drought&view=reports'
LAYER = 'view-reports'
CONDITIONS = ['Severely dry', 'Moderately dry', 'Mildly dry', 'Near normal', 'Mildly wet', 'Moderately wet',
              'Severely wet']
COLORS = ['#6B3D08', '#A0652A', '#CFA15F', '#D9D9D9', '#9FD39A', '#3E9A4F', '#1B6B34']
NO_CONDITION = '#FFFFFF'
REPORT_PAGE = 'https://www.cocorahs.org/ViewData/ViewConditionMonitoringReport.aspx?ConditionMonitoringReportID='
ISO_DATE = re.compile(r'^\d{4}-\d{2}-\d{2}$')
SLOW = 120     # seconds to wait for the page, the map or a screenshot: the test machine may be busy with other tests

# Groups of reports on one spot, with their page positions, and how far each is from the nearest other group (in
# pixels), so a test can pick a spot where a click reaches only that group.
SPOTS = '''return fetch("data/views/reports.geojson").then((r) => r.json()).then((fc) => {
  const m = window.droughtMap; const box = m.getCanvas().getBoundingClientRect();
  const groups = new Map();
  fc.features.forEach((f) => {
    const key = f.geometry.coordinates.join(",");
    if (!groups.has(key)) groups.set(key, { lngLat: f.geometry.coordinates, props: [] });
    groups.get(key).props.push(f.properties);
  });
  const list = [...groups.values()].map((g) => {
    const p = m.project(g.lngLat);
    return { ...g, x: p.x + box.left, y: p.y + box.top, inside: p.x > 20 && p.y > 20 && p.x < box.width - 20
             && p.y < box.height - 20 };
  });
  list.forEach((g) => { g.gap = Math.min(...list.filter((o) => o !== g).map((o) => Math.hypot(o.x - g.x, o.y - g.y))); });
  return list; });'''


def open_view(page, base, hash_=VIEW_HASH):
    """ui_smoke.open_site with longer waits."""
    page.set_default_timeout(SLOW * 1000)
    page.goto(base + hash_)
    u.wait_until(page, 'return document.documentElement.dataset.ready === "true";', SLOW, 'the page to start')
    u.wait_map_idle(page, SLOW)


def load_points(page):
    return u.js(page, 'return fetch("data/views/reports.geojson").then((r) => r.json());')['features']


def pick_spots(page):
    """(the most crowded spot well apart from the others, a lone CMOR report well apart from the others)."""
    # A click reaches symbols within about 10 px (js/map-hover.js pointsAt), so 22 px keeps other spots out of it.
    spots = [s for s in u.js(page, SPOTS) if s['inside'] and s['gap'] > 22]
    stack = max(spots, key=lambda s: (len(s['props']), s['gap']))
    lone = [s for s in spots if len(s['props']) == 1 and s['props'][0]['id'].startswith('cmor-')]
    return stack, (max(lone, key=lambda s: s['gap']) if lone else None)


def newest_first(props):
    return sorted(props, key=lambda p: (p['date'], p['id']), reverse=True)


def pixel(page, x, y):
    png = page.screenshot(clip={'x': x - 1, 'y': y - 1, 'width': 3, 'height': 3})
    return '#%02X%02X%02X' % Image.open(io.BytesIO(png)).convert('RGB').getpixel((1, 1))


def tooltip(page):
    return u.js(page, 'const t = document.querySelector(".hover-tip"); return t && !t.hidden ? t.innerText : "";')


def popup_pages(page, count):
    """(title, bold first line, body text, link) of every page of the open pop-up, paging with Next."""
    pages = []
    for i in range(count):
        pages.append(u.js(page, '''const b = document.querySelector(".popup-body");
          const bold = b.querySelector("b"); const a = b.querySelector("a");
          return [document.querySelector(".popup-title").innerText.trim(), bold ? bold.textContent : "",
                  b.innerText, a ? { href: a.href, text: a.textContent, target: a.target, rel: a.rel } : null];'''))
        if i < count - 1:
            page.click('.popup [aria-label="Next feature"]')
            time.sleep(0.15)
    return pages


def observer_words(points):
    """Every description line in the data (the observers' own words may contain "None", as in "None of the rain")."""
    return {line for f in points for line in f['properties']['lines'][2:]}


def screen_bad_words(page, points):
    words = observer_words(points)
    return [t for t in u.bad_text(page) if not any(line.startswith(t) or t in line for line in words)]


# ---------------------------------------------------------------------------------------------- checks
def check_data(c, points):
    c.check('data: every report point has an ISO date', all(ISO_DATE.match(f['properties'].get('date', ''))
                                                            for f in points))
    dates = [f['properties']['date'] for f in points]
    c.check('data: points are newest first (the map draws the first of a stack on top)',
            dates == sorted(dates, reverse=True))
    c.check('data: no point has a missing value', all(v is not None for f in points for v in f['properties'].values()))


def check_view(c, page, name, points, phone):
    c.check(f'{name}: the "Condition reports" button is in the Drought views and selected',
            page.locator('#view-pills .pill[data-key="reports"][aria-checked="true"]').count() == 1
            and u.text_of(page, '#view-current') == 'Condition reports')
    drawn = u.js(page, f'''const m = window.droughtMap;
      return m.queryRenderedFeatures({{ layers: ["{LAYER}"] }}).map((f) => [f.properties.id, f.properties.symbol_image]);''')
    on_map = u.js(page, f'''const m = window.droughtMap; const w = m.getCanvas().clientWidth; const h = m.getCanvas().clientHeight;
      return {json.dumps([[f['properties']['id'], f['geometry']['coordinates']] for f in points])}.filter(([id, c]) => {{
        const p = m.project(c); return p.x >= 0 && p.y >= 0 && p.x <= w && p.y <= h; }}).map(([id]) => id);''')
    missing = set(on_map) - {d[0] for d in drawn}
    c.check(f'{name}: every report on the visible map is drawn ({len(on_map)} of {len(points)})',
            not missing and (phone or len(on_map) == len(points)), sorted(missing)[:5])
    by_id = {f['properties']['id']: f['properties'] for f in points}
    wrong = [d for d in drawn if d[1] != 'pt:{}:{}:{}'.format(
        'circle' if d[0].startswith('cmor-') else 'square', by_id[d[0]]['color'], 10 if d[0].startswith('cmor-') else 9)]
    c.check(f'{name}: CMOR circles and CoCoRaHS squares, in their condition colors', not wrong, wrong[:3])
    c.check(f'{name}: every color is on the dry-to-wet scale', all(p['color'] in COLORS + [NO_CONDITION]
                                                                   for p in by_id.values()))


def check_legend(c, page, name):
    text = u.text_of(page, '#legend')
    c.check(f'{name}: legend names the view, the seven conditions and both sources',
            text.startswith('Condition reports, last 60 days') and all(k in text for k in CONDITIONS + ['CMOR', 'CoCoRaHS']),
            text[:200])
    shapes = u.js(page, '''const cells = [...document.querySelectorAll("#legend td")];
      const cell = (word) => cells.find((td) => td.textContent.trim().endsWith(word));
      return ["CMOR", "CoCoRaHS"].map((name) => {
        const box = cell(name) && cell(name).querySelector("span"); const r = box && box.getBoundingClientRect();
        const even = !!r && Math.round(r.width) === Math.round(r.height) && r.width > 10;
        return even && (getComputedStyle(box).borderRadius === "50%" ? "circle" : "square"); });''')
    c.check(f'{name}: legend shows a circle for CMOR and a square for CoCoRaHS', shapes == ['circle', 'square'], shapes)


def check_stack_on_top_and_hover(c, page, name, stack):
    newest = newest_first(stack['props'])[0]
    top = u.js(page, f'''const m = window.droughtMap; const p = m.project({json.dumps(stack['lngLat'])});
      const f = m.queryRenderedFeatures([p.x, p.y], {{ layers: ["{LAYER}"] }})[0]; return f && f.properties.id;''')
    color = pixel(page, stack['x'], stack['y'])
    c.check(f'{name}: of {len(stack["props"])} stacked reports, the newest is drawn on top',
            top == newest['id'] and color == newest['color'], [top, newest['id'], color, newest['color']])
    page.mouse.move(stack['x'] + 1, stack['y'] + 1)
    time.sleep(0.4)
    tip = tooltip(page)
    c.check(f'{name}: hover on the stack names the county and the newest report', tip.split('\n') == [
        newest['name'], newest['hover_line']], repr(tip))


def check_lone_hover(c, page, name, lone):
    p = lone['props'][0]
    page.mouse.move(lone['x'] + 1, lone['y'])
    time.sleep(0.4)
    tip = tooltip(page)
    c.check(f'{name}: hover on a CMOR report shows its county and "CMOR report, <date> · <condition>"',
            tip.split('\n') == [p['name'], p['hover_line']]
            and re.match(r'^CMOR report, [A-Z][a-z]{2} \d{1,2} · ', p['hover_line']) is not None, repr(tip))
    page.mouse.move(5, 5)


def check_stack_popup(c, page, name, stack, phone, out):
    expected = newest_first(stack['props'])
    start = u.camera(page)
    if phone:
        page.touchscreen.tap(stack['x'], stack['y'])
    else:
        page.mouse.click(stack['x'], stack['y'])
    u.wait_until(page, 'return !!document.querySelector(".popup-title");', SLOW, 'the pop-up')
    time.sleep(0.4)
    page.screenshot(path=f'{out}/reports-{name}-popup.png')
    count = u.text_of(page, '.popup-count')
    pages = popup_pages(page, len(expected) + 1)
    c.check(f'{name}: the pop-up pages through the {len(expected)} stacked reports at the spot and the county ("1 of '
            f'{len(expected) + 1}")', count == f'1 of {len(expected) + 1}' and len(expected) > 1, count)
    c.check(f'{name}: stacked reports page newest first, then the county',
            [p[1] for p in pages[:-1]] == [e['kind_label'] for e in expected]
            and pages[-1][0] == expected[0]['name'] and pages[-1][1] not in [e['kind_label'] for e in expected],
            [p[1] for p in pages])
    first = pages[0][2]
    lines = expected[0]['lines']
    c.check(f'{name}: pop-up shows the source and date, condition, impacts and the description',
            all(line in first for line in lines) and first.index(lines[0]) < first.index(lines[1]), first[:300])
    description = lines[-1] if len(lines) > 2 else ''
    c.check(f'{name}: the description starts with a capital letter', not description[:1].islower(), description[:60])
    c.check(f'{name}: the click selects the county of the report', u.selected_fips(page) == expected[0]['fips'])
    if phone:
        # On a phone the pop-up is a bottom sheet over the lower part of the map (js/map-select.js); if
        # the tapped point would be under it, the map moves up just enough to show it (the one allowed camera move, never
        # a zoom).
        now = u.js(page, f'''const m = window.droughtMap; const p = m.project({json.dumps(stack['lngLat'])});
          const r = m.getCanvas().getBoundingClientRect(); return {{ x: r.left + p.x, y: r.top + p.y }};''')
        sheet = u.js(page, 'return document.querySelector(".ui-top-left").classList.contains("sheet");')
        covered = u.js(page, u.POPUP_OVER.format(*[json.dumps(now)] * 4))
        c.check(f'{name}: the pop-up is a bottom sheet that does not cover the tapped point', sheet and not covered,
                [stack['x'], stack['y'], now])
        c.check(f'{name}: the map moves only up to clear the sheet, never sideways or by a zoom',
                u.camera(page)[2] == start[2] and abs(now['x'] - stack['x']) < 1 and now['y'] <= stack['y'] + 1)
    else:
        c.check(f'{name}: the map does not move on the click', u.camera(page) == start)
        covered = u.js(page, u.POPUP_OVER.format(*[json.dumps({'x': stack['x'], 'y': stack['y']})] * 4))
        c.check(f'{name}: the pop-up does not cover the clicked point', not covered)
    return pages


def check_link(c, page, name, pages, stack):
    expected = newest_first(stack['props'])
    links = [p[3] for p in pages[:-1]]
    ok = all((link and link['text'] == 'Full report' and link['href'] == REPORT_PAGE + e['id'].split('-', 1)[1]
              and link['target'] == '_blank' and 'noopener' in link['rel']) if e['id'].startswith('cocorahs-')
             else link is None for link, e in zip(links, expected))
    c.check(f'{name}: "Full report" links to the CoCoRaHS page of each report, in a new tab (none for CMOR)', ok,
            links[:2])


def check_new_tab(c, page, name):
    """A click on "Full report" opens the CoCoRaHS page in a new tab (answered here, so the test needs no network)."""
    page.context.route('https://www.cocorahs.org/**', lambda route: route.fulfill(
        status=200, content_type='text/html', body='<title>CoCoRaHS report</title>Report'))
    while u.text_of(page, '.popup-count').split(' of ')[0] != '1':
        page.click('.popup [aria-label="Previous feature"]')
        time.sleep(0.1)
    href = page.get_attribute('.popup-body a', 'href')
    with page.context.expect_page(timeout=SLOW * 1000) as info:
        page.click('.popup-body a')
    tab = info.value
    tab.wait_for_load_state()
    c.check(f'{name}: "Full report" opens the report page in a new tab', tab.url == href, [tab.url, href])
    tab.close()
    page.context.unroute('https://www.cocorahs.org/**')


def bar_colors(page):
    return u.js(page, '''return [...document.querySelectorAll("#nums td")]
      .filter((td) => (td.getAttribute("style") || "").includes("height:12px"))
      .map((td) => (td.getAttribute("style").match(/background:(#[0-9A-Fa-f]{6})/) || [])[1]);''')


def check_rail(c, page, name, stack, points):
    fips = stack['props'][0]['fips']
    if name == 'desktop':
        fits = u.js(page, 'const n = document.querySelector(".rail-nums"); return n.scrollHeight <= n.clientHeight + 1;')
        c.check(f'{name}: the county numbers fit their panel without scrolling', fits)
    county = [f['properties'] for f in points if f['properties']['fips'] == fips]
    text = u.text_of(page, '#nums')
    c.check(f'{name}: the rail counts the county\'s reports in the last 60 days',
            text.startswith(f'{len(county)} condition report{"" if len(county) == 1 else "s"} in the last 60 days'),
            text[:120])
    present = [color for color in COLORS + [NO_CONDITION] if any(p['color'] == color for p in county)]
    c.check(f'{name}: the rail bar has one part per condition reported, dry to wet', bar_colors(page) == present,
            [bar_colors(page), present])
    recent = u.js(page, '''const g = [...document.querySelectorAll("#nums div")].find((d) => d.textContent === "Most recent");
      const t = g && g.nextElementSibling; return t ? [...t.querySelectorAll("tr")].map((r) => r.innerText.split("\\t")) : [];''')
    newest = newest_first(county)
    c.check(f'{name}: the rail lists the three most recent reports, newest first, sentences capitalized',
            len(recent) == min(3, len(county)) and recent[0][0].strip() == newest[0]['kind_label'].split(', ')[1]
            and all(not (row[1].split('. ', 1) + [''])[1][:1].islower() for row in recent), recent)


def check_statewide_rail(c, page, name, points):
    text = u.text_of(page, '#nums')
    props = [f['properties'] for f in points]
    # In a wet spell no dry report may name an impact, and then that heading is left out.
    dry_about = any(p['color'] in COLORS[:3] and not p['lines'][1].endswith('none listed') for p in props)
    rated = [(p['shape'], *f['geometry']['coordinates']) for p, f in zip(props, points) if p['color'] != NO_CONDITION]
    often = any(rated.count(place) >= 4 for place in rated)
    headings = [('What the dry reports are about', dry_about), ('Places with 4 or more reports, first and newest', often)]
    c.check(f'{name}: statewide rail shows the counts by condition, what the reports are about and what the places that '
            'report often said first and say now', re.match(r'^\d+ condition reports? in the last 60 days', text) is not None
            and all((heading in text) == there for heading, there in headings) and len(bar_colors(page)) >= 1, text[:200])
    fits = u.js(page, 'const n = document.querySelector(".rail-nums"); return n.scrollHeight <= n.clientHeight + 1;')
    if name == 'desktop':
        c.check(f'{name}: the statewide numbers fit their panel without scrolling', fits)


def check_keyboard(c, page, base, name):
    """Keyboard only: key 1 picks Drought, the arrow keys step to Condition reports, search selects a county, and
    Escape gives the focus back."""
    open_view(page, base, '#topic=Rain&view=p30')
    page.locator('body').click(position={'x': 150, 'y': 500})
    page.keyboard.press('1')
    for _ in range(12):
        if 'view=reports' in u.current_hash(page):
            break
        page.keyboard.press('ArrowRight')
        time.sleep(0.1)
    c.check(f'{name}: keyboard: key 1 and the arrow keys reach "Condition reports"', 'view=reports' in u.current_hash(page))
    page.keyboard.press('/')
    page.keyboard.type('clinton')
    page.keyboard.press('Enter')
    u.wait_map_idle(page, SLOW)
    c.check(f'{name}: keyboard: a searched county shows its condition reports in the rail',
            u.selected_fips(page) == '29049'
            and re.match(r'^\d+ condition reports? in the last 60 days', u.text_of(page, '#nums')) is not None)
    # Layout 1A (v4): a county has no pop-up; its card is the story card, and the focus lands on its
    # "All of Missouri" link.
    c.check(f'{name}: keyboard: the focus is in the county story card',
            u.js(page, 'return document.activeElement.classList.contains("back-link")'
                       ' && !!document.activeElement.closest("#story-card");'))
    page.keyboard.press('Escape')
    u.wait_map_idle(page, SLOW)
    c.check(f'{name}: keyboard: Escape leaves the county (back to statewide, no pop-up) and gives the focus back to search',
            u.selected_fips(page) == '29000' and u.popup_closed(page)
            and u.js(page, 'return document.activeElement.getAttribute("aria-label");') == 'Search')


# Where the focus is: which part of the page holds it ("topbar", "views-row", "story-card", "map-wrap", ...).
FOCUS_PART = '''const a = document.activeElement;
  if (a.id === "skip-link") return "skip-link";
  const part = a.closest("#topbar, #views-row, #story-card, #map-wrap, #data-card, #dock");
  return part ? part.id : (a.id || a.tagName);'''

# The focused control's ring colors (outline and any box-shadow ring) and its own fill, as [r, g, b] lists.
FOCUS_COLORS = '''const s = getComputedStyle(document.activeElement);
  const rgb = (text) => (text.match(/rgba?\\([^)]*\\)/g) || []).map((c) => c.match(/[\\d.]+/g).slice(0, 3).map(Number));
  return { label: document.activeElement.textContent.trim(), checked: document.activeElement.getAttribute("aria-checked"),
           rings: [...rgb(s.outlineColor), ...rgb(s.boxShadow)], fill: rgb(s.backgroundColor)[0] };'''


def contrast(a, b):
    """WCAG contrast ratio of two [r, g, b] colors."""
    def luminance(color):
        c = [v / 255 for v in color]
        c = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in c]
        return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
    high, low = sorted([luminance(a), luminance(b)], reverse=True)
    return (high + 0.05) / (low + 0.05)


def check_tab_order_and_focus(c, page, base, name):
    """Keyboard order follows the screen: the skip link, then the top bar, the map view buttons and the story card
    before the map's own buttons. The focus ring on the picked (navy) map view button shows against both the navy and
    the white card (3:1 or more). The skip link reaches the summary without changing the address."""
    page.goto('about:blank')  # a fresh load each time: going to the same address again would not reload the page
    open_view(page, base)
    parts = []
    ring = None
    for _ in range(40):
        page.keyboard.press('Tab')
        part = u.js(page, FOCUS_PART)
        if part == 'views-row' and ring is None:
            ring = u.js(page, FOCUS_COLORS)  # the first stop in the row is the picked button (roving focus)
        if not parts or parts[-1] != part:
            parts.append(part)
        if part == 'map-wrap':
            break
    # The story card has no control to stop at when it shows no link, so it may be missing from the list.
    in_order = [p for p in ['skip-link', 'topbar', 'views-row', 'story-card', 'map-wrap'] if p in parts]
    c.check(f'{name}: keyboard: Tab goes skip link, top bar, map view buttons, story card, then the map',
            parts == in_order and len(in_order) >= 4, parts)
    if ring is None:  # the ring is checked on its own, also when the Tab order is wrong
        page.focus('#menu-btn')
        page.keyboard.press('Tab')
        ring = u.js(page, FOCUS_COLORS)
    white = [255, 255, 255]
    navy = ring and ring['checked'] == 'true' and contrast(ring['fill'], white) > 3
    c.check(f'{name}: keyboard: the focus ring on the picked map view button shows on the navy and on the white card',
            navy and any(contrast(r, ring['fill']) >= 3 for r in ring['rings'])
            and any(contrast(r, white) >= 3 for r in ring['rings']), ring)
    page.goto('about:blank')
    open_view(page, base)
    page.keyboard.press('Tab')
    page.keyboard.press('Enter')
    c.check(f'{name}: keyboard: "Skip to the summary" moves the focus to the story card and keeps the map view',
            u.js(page, FOCUS_PART) == 'story-card' and 'view=reports' in u.current_hash(page), u.current_hash(page))

def show_numbers(page, phone, shown):
    """Layout 1A (Dec 30): on a phone the data card (the rail) waits behind the "Numbers" button; open or close it."""
    if phone and u.js(page, 'return document.getElementById("data-card").classList.contains("is-open");') != shown:
        page.tap('#data-close' if not shown else '#numbers-btn')
        time.sleep(0.4)


def run_viewport(c, browser, base, out, errors, name, viewport):
    phone = name == 'phone'
    options = {'has_touch': True, 'is_mobile': True} if phone else {}
    page = u.new_page(browser, viewport, errors, **options)
    open_view(page, base)
    points = load_points(page)
    if not points:          # in a wet spell 60 days can pass without a report
        show_numbers(page, phone, True)
        c.check(f'{name}: without any report the card says so', 'No condition reports from Missouri in the last 60 days.' in u.text_of(page, '#nums'))
        page.context.close()
        return
    u.wait_until(page, f'return !!window.droughtMap.getLayer("{LAYER}") && '
                       f'window.droughtMap.queryRenderedFeatures({{ layers: ["{LAYER}"] }}).length > 0;', SLOW, 'points')
    time.sleep(0.5)
    if name == 'desktop':
        check_data(c, points)
    check_view(c, page, name, points, phone)
    check_legend(c, page, name)
    show_numbers(page, phone, True)
    check_statewide_rail(c, page, name, points)
    show_numbers(page, phone, False)
    page.screenshot(path=f'{out}/reports-{name}-view.png', full_page=phone)
    stack, lone = pick_spots(page)
    if phone:
        # At the phone's opening zoom the stations sit close together; a reader zooms in (as test_cluster_pick in
        # ui_smoke.py does) before tapping a stack.
        crowded = max(u.js(page, SPOTS), key=lambda s: len(s['props']))
        u.js(page, f'window.droughtMap.jumpTo({{ center: {json.dumps(crowded["lngLat"])}, zoom: 8 }}); return 1;')
        u.wait_map_idle(page, SLOW)
        stack, lone = pick_spots(page)
        top = u.js(page, f'''const m = window.droughtMap; const p = m.project({json.dumps(stack['lngLat'])});
          const f = m.queryRenderedFeatures([p.x, p.y], {{ layers: ["{LAYER}"] }})[0]; return f && f.properties.id;''')
        c.check(f'{name}: the newest of the stacked reports is drawn on top', top == newest_first(stack['props'])[0]['id'])
    else:
        check_stack_on_top_and_hover(c, page, name, stack)
        if lone:
            check_lone_hover(c, page, name, lone)
    pages = check_stack_popup(c, page, name, stack, phone, out)
    check_link(c, page, name, pages, stack)
    bad = screen_bad_words(page, points)
    c.check(f'{name}: no NaN, null, undefined or None on screen (pop-up open)', not bad, bad)
    if name == 'desktop':
        check_new_tab(c, page, name)
    page.keyboard.press('Escape')
    u.popup_closed(page)
    show_numbers(page, phone, True)
    check_rail(c, page, name, stack, points)
    if phone:
        page.locator('#nums').scroll_into_view_if_needed()
        c.check(f'{name}: no sideways scrolling of the page', u.js(page, 'return document.documentElement.scrollWidth <= 391;'))
    page.screenshot(path=f'{out}/reports-{name}-rail.png', full_page=phone)
    bad = screen_bad_words(page, points)
    c.check(f'{name}: no NaN, null, undefined or None on screen (county selected)', not bad, bad)
    if name == 'laptop':
        check_keyboard(c, page, base, name)
    if name in ('laptop', 'phone'):
        check_tab_order_and_focus(c, page, base, name)
    page.context.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--base', default='http://127.0.0.1:8822/', help='address of the served site')
    parser.add_argument('--out', default='ui-shots-reports', help='folder for the screenshots')
    args = parser.parse_args()
    base = args.base if args.base.endswith('/') else args.base + '/'
    os.makedirs(args.out, exist_ok=True)
    c = u.Checks()
    errors = []
    with sync_playwright() as playwright:
        browser = u.launch(playwright)
        for name, viewport in VIEWPORTS:
            try:
                run_viewport(c, browser, base, args.out, errors, name, viewport)
            except Exception as error:  # a viewport that crashes counts as a failure; the others still run
                c.check(f'{name}: ran without crashing ({type(error).__name__})', False, str(error)[:300])
        browser.close()
    c.check('no console errors or page errors', not errors, '\n'.join(errors[:10]))
    print(f'\n{c.passed} passed, {len(c.failed)} failed')
    for name in c.failed:
        print(f'  failed: {name}')
    sys.exit(1 if c.failed else 0)


if __name__ == '__main__':
    main()
