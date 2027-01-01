"""Smoke test of the Missouri Drought Dashboard website in a real browser (headless Chromium through Playwright).

It opens the site, clicks through every topic and map view, the county and site pop-ups, search, the keyboard
shortcuts, the Drought Monitor playback, "Use my location", the Sources window and its CSV download, a shared link
and the phone layout, and saves a screenshot of each step. The "regression checks" at the end keep each finding of the
independent checker's review (Dec 22) fixed: label order and set, type widths, the opening extent, missing data files,
search spelling, keyboard focus, the hover tooltip and the phone pop-up. The "round 3" checks cover the owner's
requests of Dec 22: no map movement on clicks, site names on hover, the hydrographs in the site pop-ups (USGS and
National Weather Service answers come from tests/fixtures, moved to the current time; one soft check calls USGS for
real) and the Content Security Policy for those hosts.

Usage (from the repository root, with the site served locally):
    python3 -m http.server 8765 --directory site &
    python3 tests/ui_smoke.py --base http://127.0.0.1:8765/ --out /tmp/ui-shots

Exit code 0 when every check passes, 1 otherwise. When the environment variable HTTPS_PROXY is set (as in the build
sandbox), map tiles are fetched through that proxy.
"""
import argparse
import csv
import datetime
import json
import urllib.request
import os
import re
import sys
import time
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

import ui_v2

DESKTOP = {'width': 1400, 'height': 875}
SITE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'site')
PHONE = {'width': 390, 'height': 844}
BOONE = '29019'
BAD_WORDS = re.compile(r'\b(NaN|undefined|null|None)\b')


class Checks:
    """Collects pass/fail results and prints them as they happen."""

    def __init__(self):
        self.passed = 0
        self.failed = []

    def check(self, name, ok, detail=''):
        if ok:
            self.passed += 1
            print(f'PASS  {name}')
        else:
            self.failed.append(name)
            print(f'FAIL  {name}  {detail}')
        return ok


# ---------------------------------------------------------------------------------------------- browser helpers
def launch(playwright):
    """Headless Chromium with software WebGL; through the sandbox proxy when one is set."""
    options = {'args': ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader']}
    if os.environ.get('HTTPS_PROXY'):
        u = urlparse(os.environ['HTTPS_PROXY'])
        options['proxy'] = {'server': f'{u.scheme}://{u.hostname}:{u.port}', 'username': u.username,
                            'password': u.password, 'bypass': '127.0.0.1,localhost'}
    return playwright.chromium.launch(**options)


FAILED_ANSWERS = []   # every answer with HTTP status 400 or more, for the console-error report


def new_page(browser, viewport, errors, **context_options):
    # The site's service worker (the offline app) is blocked unless a test asks for it: request routing (the fixtures)
    # does not see requests that a service worker answers. tests/ui_v2.py checks the service worker on its own.
    context_options.setdefault('service_workers', 'block')
    context = browser.new_context(ignore_https_errors=True, viewport=viewport, accept_downloads=True,
                                  **context_options)
    page = context.new_page()
    # A busy test machine can need longer than Playwright's 30 s for a screenshot; UI_TIMEOUT_MS raises the limit.
    if os.environ.get('UI_TIMEOUT_MS'):
        page.set_default_timeout(int(os.environ['UI_TIMEOUT_MS']))
    page.on('console', lambda m: errors.append(f'console {m.type}: {m.text}') if m.type == 'error' else None)
    page.on('pageerror', lambda e: errors.append(f'page error: {e}'))
    # The browser's own "Failed to load resource" line has no address, so keep the address of every failed answer
    # (the tests' own deliberate errors included) to print beside a console error.
    page.on('response', lambda r: FAILED_ANSWERS.append(f'HTTP {r.status} for {r.url}') if r.status >= 400 else None)
    return page


def js(page, body):
    """Runs a function in the page. (Playwright's string predicates use eval, which the site's
    Content-Security-Policy blocks, so waits poll with this instead.)"""
    return page.evaluate(f'() => {{ {body} }}')


def wait_until(page, body, timeout=30, what='condition'):
    # UI_SLOW (a factor, default 1) stretches every wait on a busy test machine.
    end = time.time() + timeout * float(os.environ.get('UI_SLOW', '1'))
    while time.time() < end:
        if js(page, body):
            return True
        time.sleep(0.2)
    raise TimeoutError(f'timed out waiting for {what}')


def wait_map_idle(page, timeout=30):
    """Waits until the map has its style, its tiles and no camera movement."""
    wait_until(page, 'const m = window.droughtMap; return !!(m && m.loaded() && m.areTilesLoaded() && !m.isMoving());',
               timeout, 'the map to finish drawing')
    time.sleep(0.4)


def open_site(page, base, hash_=''):
    page.goto(base + hash_)
    wait_until(page, 'return document.documentElement.dataset.ready === "true";', 40, 'the page to start')
    wait_map_idle(page)


def open_sources(page):
    """Opens the Sources window from the header menu (the menu button opened it directly before the v2 menu)."""
    page.click('#menu-btn')
    item = page.locator('#header-menu [role="menuitem"]', has_text='Sources and data status')
    if page.locator('#header-menu').count():
        item.click()
    page.wait_for_selector('#sources[open]')


def current_hash(page):
    return js(page, 'return location.hash;')


def text_of(page, selector):
    return page.locator(selector).inner_text().strip()


def bad_text(page):
    """Visible text nodes that contain NaN, undefined, null or None. Two uses of the word "None" are the dashboard's
    own wording and are allowed: the legend class "None" (no rain in the last 7 days) and the value "None" of the
    "Flash drought signal" row (no signal)."""
    return js(page, r'''
      const found = [];
      const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      const bad = /\b(NaN|undefined|null|None)\b/;
      for (let node = walker.nextNode(); node; node = walker.nextNode()) {
        const text = node.textContent.trim();
        const el = node.parentElement;
        if (!text || !bad.test(text) || !el || !el.offsetParent) continue;
        if (text === 'None' && el.closest('#legend')) continue;
        const row = el.closest('tr');
        if (text === 'None' && row && row.textContent.trim().startsWith('Flash drought signal')) continue;
        found.push(text.slice(0, 80));
      }
      return found;''')


def rendered_count(page, layer_ids):
    return js(page, f'''
      const m = window.droughtMap;
      const layers = {json.dumps(layer_ids)}.filter((id) => m.getLayer(id));
      return layers.length ? m.queryRenderedFeatures({{ layers }}).length : 0;''')


def screen_point(page, lng_lat):
    """Page coordinates of a longitude/latitude on the map."""
    return js(page, f'''
      const m = window.droughtMap; const p = m.project({json.dumps(lng_lat)});
      const r = m.getCanvas().getBoundingClientRect(); return {{ x: p.x + r.left, y: p.y + r.top }};''')


def site_point(page, source, name_start):
    """Screen point of the first site in a source whose name starts with name_start."""
    coords = js(page, f'''
      const f = window.droughtMap.querySourceFeatures({json.dumps(source)})
        .find((x) => String(x.properties.site_name).startsWith({json.dumps(name_start)}));
      return f ? f.geometry.coordinates : null;''')
    return screen_point(page, coords) if coords else None


def county_center(page, fips):
    return js(page, f'''
      const f = window.droughtMap.querySourceFeatures('counties').find((x) => x.properties.fips === {json.dumps(fips)});
      return f ? [f.properties.cx, f.properties.cy] : null;''')


def click_lng_lat(page, lng_lat):
    p = screen_point(page, lng_lat)
    page.mouse.click(p['x'], p['y'])
    page.mouse.move(5, 5)


def outside_point(page):
    """A page point on the bare map (no county, no button or pop-up on top of it), or None."""
    return js(page, '''
      const m = window.droughtMap; const r = m.getCanvas().getBoundingClientRect();
      for (let y = 40; y < r.height - 60; y += 25) {
        for (let x = 40; x < r.width - 60; x += 25) {
          const onMap = document.elementFromPoint(r.left + x, r.top + y) === m.getCanvas();
          if (onMap && !m.queryRenderedFeatures([x, y], { layers: ['counties-fill'] }).length) {
            return { x: r.left + x, y: r.top + y };
          }
        }
      }
      return null;''')


def camera(page):
    """The map's center and zoom, rounded so float noise does not count as a move."""
    return js(page, '''const m = window.droughtMap; const c = m.getCenter();
                       return [Math.round(c.lng * 1e6), Math.round(c.lat * 1e6), Math.round(m.getZoom() * 1e4)];''')


def popup_closed(page, timeout=2):
    """True once the pop-up has faded out and is hidden."""
    end = time.time() + timeout
    while time.time() < end:
        if js(page, 'const p = document.querySelector(".popup"); return !p || p.hidden;'):
            return True
        time.sleep(0.05)
    return False


def selected_fips(page):
    return js(page, 'return new URLSearchParams(location.hash.slice(1)).get("county") || "29000";')


# ---------------------------------------------------------------------------------------------- test steps
def test_start(c, page, out):
    paint = js(page, 'const e = performance.getEntriesByName("first-contentful-paint")[0]; return e ? e.startTime : null;')
    c.check('first paint under 2 s (local server)', paint is not None and paint < 2000, paint)
    c.check('opens on topic Drought, view Drought Monitor, statewide',
            text_of(page, '#topic-current') == 'Drought' and text_of(page, '#view-current') == 'Drought Monitor'
            and selected_fips(page) == '29000')
    c.check('header shows the "Data refreshed" line', text_of(page, '#subtitle').startswith('Data refreshed'))
    c.check('rail headline, takeaway, numbers, chart line and note are filled',
            all(text_of(page, s) for s in ['#hero', '#take', '#nums', '#chart-title', '#chart-note']))
    c.check('chart is drawn', js(page, 'return !document.getElementById("chart").hidden;'))
    c.check('ARIA: topic and view buttons are radio groups',
            page.locator('#topic-pills[role=radiogroup] [role=radio]').count() == 5
            and page.locator('#view-pills[role=radiogroup] [role=radio][aria-checked=true]').count() == 1)
    c.check('ARIA: every icon button has a label',
            js(page, 'return [...document.querySelectorAll("button")].every((b) => b.textContent.trim() || b.getAttribute("aria-label"));'))
    page.screenshot(path=f'{out}/01-drought-statewide.png')


def nothing_to_draw(page, view):
    """Whether the day's file of a map that can be empty has no shape: no dry area near Missouri (the Drought Monitor in a wet
    spell), no condition report in 60 days, no drought risk area (most weeks without severe drought)."""
    return view in ('dm', 'reports', 'haz') and js(page, f'return fetch("data/views/{view}.geojson").then((r) => r.json()).then((d) => d.features.length === 0);')


def test_every_view(c, page, out, meta):
    """Each topic and each of its map views: shapes or points on the map, a legend, no bad text."""
    site_layers = {'flow': ['gages'], 'wlvl': ['wells-level'], 'wtr': ['wells-trend']}
    for i, topic in enumerate(meta['topics']):
        page.click(f'#topic-pills .pill[data-key="{topic}"]')
        views = [b['key'] for b in meta['view_buttons'] if b['topic'] == topic]
        c.check(f'{topic}: sidebar lists only its views',
                [p.get_attribute('data-key') for p in page.locator('#view-pills .pill').all()] == views)
        c.check(f'{topic}: opens on its first view', 'view=' + views[0] in current_hash(page))
        wait_map_idle(page)
        time.sleep(0.5)
        page.mouse.move(5, 5)
        page.screenshot(path=f'{out}/02-{i + 1}-{topic.lower()}-statewide.png')
        for key in views:
            page.click(f'#view-pills .pill[data-key="{key}"]')
            wait_map_idle(page)
            time.sleep(0.4)
            layers = site_layers.get(key, [f'view-{key}'])
            count = rendered_count(page, layers)
            legend = text_of(page, '#legend')
            c.check(f'{topic} / {key}: map draws shapes or points', count > 0 or nothing_to_draw(page, key), f'{count} rendered')
            c.check(f'{topic} / {key}: legend shown', bool(legend) and legend != meta['no_data']['legend'])
            others = [k for k in ['gages', 'wells-level', 'wells-trend'] if k not in layers]
            c.check(f'{topic} / {key}: other site layers hidden', rendered_count(page, others) == 0)
            bad = bad_text(page)
            c.check(f'{topic} / {key}: no NaN, null, undefined or None on screen', not bad, bad)
    c.check('hash follows topic and view', 'topic=Outlook' in current_hash(page))


def test_county_click(c, page, base, out):
    """County click, a second click and a click outside Missouri select and clear, and never move the map."""
    open_site(page, base, '#topic=Drought&view=dm')
    # Critic review of Dec 30: the Drought Monitor's shapes are cut at the state line (a cover in the base map's gray
    # outside Missouri, under the rivers, roads and labels), and only on the views whose shapes run past it.
    cover = 'return window.droughtMap.getLayoutProperty("outside-missouri", "visibility");'
    order = js(page, 'return window.droughtMap.getStyle().layers.map((l) => l.id);')
    c.check('Drought Monitor view: the cover outside Missouri is on, over the shapes and under the overlays',
            js(page, cover) == 'visible' and order.index('view-dm') < order.index('outside-missouri')
            < order.index('rivers') < order.index('counties-line'), order)
    c.check('Drought Monitor view: only its own shapes are drawn (the county playback layer is off)',
            js(page, 'return window.droughtMap.getLayoutProperty("playback", "visibility");') == 'none')
    page.click('#view-pills .pill[data-key="soil"]')
    wait_until(page, 'return window.droughtMap.getLayoutProperty("outside-missouri", "visibility") === "none";', 5,
               'the cover to go off')
    c.check('another view: the cover outside Missouri is off', js(page, cover) == 'none')
    open_site(page, base, '#topic=Drought&view=dm')
    start = camera(page)
    click_lng_lat(page, county_center(page, BOONE))
    wait_map_idle(page)
    c.check('county click selects the county', selected_fips(page) == BOONE)
    # Critic review of Dec 30: no county pop-up (it covered the story card and repeated the cards); the cards switch.
    c.check('a county click opens no pop-up', popup_closed(page))
    c.check('story card switches to the county, with the Drought Monitor date',
            'Boone County' in text_of(page, '#hero') and 'U.S. Drought Monitor' in text_of(page, '#hero'))
    c.check('data card switches to the county', 'Boone County' in text_of(page, '#nums'))
    c.check('"All of Missouri" link shows at the top of the story card',
            page.locator('#story-card > .back-link').is_visible()
            and js(page, 'return document.getElementById("story-card").firstElementChild.classList.contains("back-link");'))
    c.check('the selected county keeps its colors: no selection fill, a 3 px navy outline over a white halo',
            js(page, '''const m = window.droughtMap;
              return m.getLayer("selection-fill").type === "line"
                && m.getPaintProperty("selection-fill", "line-color") === "#FFFFFF"
                && m.getPaintProperty("selection-line", "line-color") === "#1E3A62"
                && m.getPaintProperty("selection-line", "line-width") === 3
                && m.getFilter("selection-line")[2] === "29019";'''))
    bad = bad_text(page)
    c.check('county panels: no NaN, null, undefined or None on screen', not bad, bad)
    c.check('Clear selection button shows', page.locator('.sel-tools').is_visible())
    c.check('round 3 item 1: a county click leaves the map where it was', camera(page) == start, (start, camera(page)))
    time.sleep(0.4)
    c.check('round 3 item 1: a light veil (20% white) fades the area outside the county',
            abs(js(page, 'return window.droughtMap.getPaintProperty("mask", "fill-opacity");') - 0.2) < 1e-9)
    page.screenshot(path=f'{out}/03-boone-drought.png')
    click_lng_lat(page, county_center(page, BOONE))
    wait_map_idle(page)
    c.check('clicking the selected county again returns to statewide', selected_fips(page) == '29000')
    c.check('round 3 item 1: the second click leaves the map where it was', camera(page) == start)
    click_lng_lat(page, county_center(page, BOONE))
    wait_map_idle(page)
    page.click('.sel-tools [aria-label="Clear selection"]')
    wait_map_idle(page)
    c.check('Clear selection returns to statewide', selected_fips(page) == '29000')
    click_lng_lat(page, county_center(page, BOONE))
    wait_map_idle(page)
    page.click('#story-card > .back-link')
    wait_map_idle(page)
    c.check('"All of Missouri" returns to statewide and hides itself',
            selected_fips(page) == '29000' and not page.locator('#story-card > .back-link').is_visible())
    c.check('"All of Missouri" leaves the map where it was', camera(page) == start)
    click_lng_lat(page, county_center(page, BOONE))
    wait_map_idle(page)
    spot = outside_point(page)
    c.check('a spot outside Missouri is in view', spot is not None)
    if spot:
        page.mouse.click(spot['x'], spot['y'])
        page.mouse.move(5, 5)
    wait_map_idle(page)
    c.check('a click outside Missouri returns to statewide', selected_fips(page) == '29000')
    c.check('round 3 item 1: the outside click leaves the map where it was', camera(page) == start)
    c.check('pop-up closes on return to statewide', popup_closed(page))


def test_hover(c, page):
    p = screen_point(page, county_center(page, BOONE))
    page.mouse.move(p['x'], p['y'])
    time.sleep(0.3)
    tip = page.locator('.hover-tip')
    c.check('hover tooltip names the county', tip.is_visible() and 'Boone County' in tip.inner_text())
    c.check('pointer cursor over a county', js(page, 'return window.droughtMap.getCanvas().style.cursor === "pointer";'))
    page.mouse.move(5, 5)


def test_site_popup(c, page, base, out):
    open_site(page, base, '#topic=Streams&view=flow')
    wait_until(page, 'return window.droughtMap.querySourceFeatures("gages").length > 0;', 20, 'streamgages')
    p = site_point(page, 'gages', 'Hinkson Creek at Columbia')
    c.check('Hinkson Creek gage is on the map', p is not None)
    if p is None:
        return
    page.mouse.click(p['x'], p['y'])
    page.mouse.move(1200, 860)
    wait_map_idle(page)
    c.check('site click selects its county', selected_fips(page) == BOONE)
    c.check('site pop-up first, "1 of 2"', text_of(page, '.popup-count') == '1 of 2'
            and text_of(page, '.popup-title').startswith('Hinkson Creek'))
    body = text_of(page, '.popup-body')
    c.check('site pop-up wording', body.startswith('Streamgage in Boone County')
            and 'U.S. Geological Survey page for this site' in body)
    link = page.locator('.popup-body a')
    c.check('USGS link opens in a new tab', link.get_attribute('target') == '_blank'
            and link.get_attribute('href').startswith('https://'))
    page.screenshot(path=f'{out}/04-boone-streams-gage-popup.png')
    page.click('.popup-nav [aria-label="Next feature"]')
    c.check('page 2 is the county', text_of(page, '.popup-count') == '2 of 2'
            and text_of(page, '.popup-title') == 'Boone County')
    page.click('.popup-head [aria-label="Collapse"]')
    c.check('pop-up collapses', not page.locator('.popup-body').is_visible())
    page.keyboard.press('Escape')
    c.check('Esc closes the pop-up first', popup_closed(page) and selected_fips(page) == BOONE)
    page.keyboard.press('Escape')
    wait_map_idle(page)
    c.check('second Esc returns to statewide', selected_fips(page) == '29000')


def test_search(c, page):
    page.locator('body').click(position={'x': 150, 'y': 500})  # focus the page, not the map
    page.keyboard.press('/')
    c.check('"/" opens county search', page.locator('.search-input').is_visible()
            and js(page, 'return document.activeElement.classList.contains("search-input");'))
    page.keyboard.type('boo')
    c.check('search matches the start of a word in the name', 'Boone County' in text_of(page, '.search-list'))
    page.keyboard.press('Enter')
    wait_map_idle(page)
    c.check('Enter selects the county and the story card shows it (no county pop-up)', selected_fips(page) == BOONE
            and 'Boone County' in text_of(page, '#hero') and popup_closed(page))
    page.click('.search [aria-label="Search"]')
    page.keyboard.type('jack')
    page.click('.search-list li:has-text("Jackson County")')
    wait_map_idle(page)
    c.check('a click on a suggestion selects that county', 'Jackson County' in text_of(page, '#hero'))


def test_keyboard_and_history(c, page, base):
    open_site(page, base, '')
    page.locator('body').click(position={'x': 150, 'y': 500})
    page.keyboard.press('2')
    c.check('key 2 picks Rain', text_of(page, '#topic-current') == 'Rain')
    page.keyboard.press('ArrowRight')
    c.check('Right arrow steps to the next map view', 'view=r7' in current_hash(page))
    page.keyboard.press('ArrowLeft')
    c.check('Left arrow steps back', 'view=p30' in current_hash(page))
    page.keyboard.press('4')
    c.check('key 4 picks Groundwater', text_of(page, '#topic-current') == 'Groundwater')
    page.go_back()
    time.sleep(0.5)
    c.check('browser Back restores the previous state', text_of(page, '#topic-current') == 'Rain'
            and 'view=p30' in current_hash(page))
    page.go_forward()
    time.sleep(0.5)
    c.check('browser Forward steps ahead again', text_of(page, '#topic-current') == 'Groundwater')
    # Keyboard focus ring on a pill.
    page.focus('#topic-pills .pill[aria-checked=true]')
    page.keyboard.press('ArrowRight')
    c.check('arrow keys move within the Topic radio group', text_of(page, '#topic-current') == 'Outlook')
    outline = js(page, 'return getComputedStyle(document.activeElement).outlineStyle;')
    c.check('focused pill shows a focus ring', outline not in ('', 'none'), outline)


def test_deep_link(c, page, base, out):
    open_site(page, base, f'#topic=Rain&view=p30&county={BOONE}')
    c.check('shared link restores topic, view and county',
            text_of(page, '#topic-current') == 'Rain' and text_of(page, '#view-current') == '30 days, % of normal'
            and 'Boone County' in text_of(page, '#hero'))
    page.reload()
    wait_until(page, 'return document.documentElement.dataset.ready === "true";', 40, 'reload')
    wait_map_idle(page)
    c.check('reload keeps the state', 'Boone County' in text_of(page, '#hero')
            and js(page, f'return window.droughtMap.getFilter("selection-line")[2] === "{BOONE}";'))
    page.screenshot(path=f'{out}/05-deep-link-rain-boone.png')
    open_site(page, base, '#topic=Nothing&view=zzz&county=99999')
    c.check('a bad link falls back to the opening state', text_of(page, '#topic-current') == 'Drought'
            and selected_fips(page) == '29000')


def test_playback(c, page, base, out):
    open_site(page, base, '#topic=Drought&view=dm')
    play = page.locator('.playback button').first
    c.check('play control shows in the Drought Monitor view', play.is_visible())
    play.click()
    time.sleep(1.6)
    label = text_of(page, '.playback-label')
    c.check('playback shows the week and the share in drought', 'of Missouri in drought' in label, label)
    c.check('playback colors counties', js(page, '''
      const m = window.droughtMap;
      return m.getLayoutProperty("playback", "visibility") === "visible"
        && m.getPaintProperty("view-dm", "fill-opacity") === 0;'''))
    page.screenshot(path=f'{out}/06-playback.png')
    page.locator('.playback-range').fill('10')
    c.check('dragging the slider shows that week', js(page, 'return document.querySelector(".playback-range").value === "10";'))
    page.click('.playback .playback-stop:has-text("Back to current")')
    time.sleep(0.6)
    c.check('stopping returns to the current map', js(page, '''
      const m = window.droughtMap;
      return m.getLayoutProperty("playback", "visibility") === "none"
        && m.getPaintProperty("view-dm", "fill-opacity") > 0;'''))
    page.click('#view-pills .pill[data-key="soil"]')
    c.check('play control hidden in other views', not page.locator('.playback').is_visible())


DOCK_CHART = '''const c = window.Chart.getChart(document.getElementById("chart"));
  const t = document.querySelector("#chart-title > div");
  if (!c) { return null; }
  return { stack: c.data.datasets.map((d) => d.label), y: c.scales.y.ticks.map((k) => k.label),
           yMin: c.scales.y.min, yMax: c.scales.y.max, x: c.scales.x.ticks.map((k) => k.label),
           title: t ? t.textContent : "", cut: t ? t.scrollWidth > t.clientWidth + 1 : true,
           drawn: !document.getElementById("chart").hidden };'''


def test_dock_chart(c, page, base, out):
    """Round 3 critic items a to d on the dock chart (presentation only; chart.json's rows and sums are unchanged):
    the Drought Monitor categories stack D4 at the bottom up to D0, on a fixed 0% to 100% axis with 0%, 50% and 100%
    labels; the date axis labels every month ("Jan 2026", "Feb", ...); the chart's title is the pipeline's own
    (chart_title_html, as in mock-up v4), wraps instead of being cut off and is whole in its tooltip. Then the other
    views have charts of their own."""
    open_site(page, base, '#topic=Drought&view=dm')
    d = js(page, DOCK_CHART)
    c.check('dock chart: Drought Monitor stack from D4 at the bottom up to D0',
            d and [s[:2] for s in d['stack']] == ['D4', 'D3', 'D2', 'D1', 'D0'], d and d['stack'])
    c.check('dock chart: share axis 0 to 100 labeled 0%, 50%, 100%',
            d and d['yMin'] == 0 and d['yMax'] == 100 and d['y'] == ['0%', '50%', '100%'], d and d['y'])
    months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
    names = [str(x).split(' ')[0] for x in (d['x'] if d else [])]
    c.check('dock chart: a label for every month, the first with its year',
            d and len(d['x']) >= 11 and all(n in months for n in names)
            and all(months.index(b) == (months.index(a) + 1) % 12 for a, b in zip(names, names[1:]))
            and re.fullmatch(r'[A-Z][a-z]{2} \d{4}', str(d['x'][0])), d and d['x'])
    c.check('dock chart: the pipeline\'s title "Share of Missouri in each Drought Monitor category, weekly, last 12 months", '
            'not cut off', d and d['title'] == 'Share of Missouri in each Drought Monitor category, weekly, last 12 months'
            and not d['cut'], d and [d['title'], d['cut']])
    page.locator('#dock').screenshot(path=f'{out}/dock-chart-dm.png')
    open_site(page, base, '#topic=Drought&view=dm&county=29091')
    d = js(page, DOCK_CHART)
    c.check('dock chart: a county\'s title names it ("Share of Howell County in each ...")',
            d and d['title'].startswith('Share of Howell County in each Drought Monitor category') and not d['cut'],
            d and d['title'])
    # Every other view's chart is its own (js/dock/, Dec 31, 2026): never the Drought Monitor's shares or a topic's
    # weekly bars. tests/ui_dock.py checks each one in full; here, that the page shows it with its whole title.
    for hash_, label in (('#topic=Rain&view=p30', 'rain'), ('#topic=Streams&view=flow', 'streams'),
                         ('#topic=Groundwater&view=wlvl', 'wells'), ('#topic=Drought&view=rare', 'Palmer'),
                         ('#topic=Streams&view=dcast', 'forecast'), ('#topic=Outlook&view=c610p', 'outlook')):
        open_site(page, base, hash_)
        wait_until(page, 'return !!window.Chart.getChart(document.getElementById("chart"));', 20, f'the {label} chart')
        if not js(page, 'return document.getElementById("dock").classList.contains("tailored");'):
            print(f'note  the {label} view has no chart of its own yet: not tested')
            continue
        d = js(page, DOCK_CHART)
        c.check(f'dock chart: the {label} view has a chart of its own, with its whole title',
                d['drawn'] and d['title'] and not d['cut'] and 'Drought Monitor category' not in d['title'], d)


def test_sources_and_csv(c, page, base, out):
    open_site(page, base, f'#topic=Streams&view=flow&county={BOONE}')
    open_sources(page)
    dialog = page.locator('#sources')
    c.check('menu opens the Sources window', dialog.is_visible() and text_of(page, '#sources-title') == 'Sources and data status')
    c.check('Sources window lists the sources', page.locator('#sources-body table tr').count() > 5)
    c.check('AI-use note in the footer', 'built with the help of AI' in text_of(page, '#sources .sources-foot'))
    page.screenshot(path=f'{out}/07-sources.png')
    with page.expect_download() as info:
        page.click('#csv-link')
    path = os.path.join(out, info.value.suggested_filename)
    info.value.save_as(path)
    with open(path, encoding='utf-8', newline='') as f:
        lines = list(csv.reader(f))
    # The download is the chart on screen, whatever its form (weeks, days, streamgages): its table's header and rows.
    table = page.evaluate("async () => (await import('./js/chart-panel.js')).currentChartTable()")
    c.check('CSV download has the header and every row of the chart on screen',
            lines[0] == table['columns'] and len(lines) == len(table['rows']) + 1 and len(lines) > 2
            and not BAD_WORDS.search('\n'.join(' '.join(line) for line in lines)), [lines[0], len(lines), len(table['rows'])])
    page.keyboard.press('Escape')
    c.check('Esc closes the Sources window', not dialog.is_visible())
    c.check('Esc on the window keeps the county', selected_fips(page) == BOONE)


def test_locate(c, browser, base, errors):
    page = new_page(browser, DESKTOP, errors, geolocation={'latitude': 38.95, 'longitude': -92.33},
                    permissions=['geolocation'])
    open_site(page, base)
    button = page.locator('[aria-label="Use my location"]')
    c.check('"Use my location" button shows', button.is_visible())
    button.click()
    wait_until(page, f'return location.hash.includes("county={BOONE}");', 10, 'the located county')
    c.check('"Use my location" selects the county you are in', selected_fips(page) == BOONE)
    page.context.close()


def test_no_data_chart(c, page, base):
    """A county with no streamgage gets a useful chart or a sentence that names it, never empty axes."""
    county = js(page, '''
      return Promise.all([fetch("data/gages.geojson").then((r) => r.json()), fetch("data/places.json").then((r) => r.json())])
        .then(([gages, places]) => Object.entries(places).filter(([f]) => f !== "29000"
          && !gages.features.some((g) => g.properties.fips === f)).map(([f, p]) => [f, p.county_name])[0] || null);''')
    if not county:
        print('note  every county has a streamgage; the case of a county without one was not tested')
        return
    fips, name = county
    open_site(page, base, f'#topic=Streams&view=flow&county={fips}')
    page.evaluate("async () => (await import('./js/chart-panel.js')).chartSettled()")
    dock = js(page, '''const c = window.Chart.getChart(document.getElementById("chart"));
      const empty = document.getElementById("chart-empty");
      return { title: document.getElementById("chart-title").textContent, sentence: empty.hidden ? "" : empty.textContent,
               points: c ? c.data.datasets.reduce((n, d) => n + d.data.length, 0) : 0 };''')
    c.check(f'{name} has no streamgage: the dock says so by name, with a chart that has data or a sentence',
            (dock['points'] > 0 or dock['sentence']) and name in dock['title'], dock)


def test_all_panel_text(c, page):
    """Every place's headline and takeaway, every place-and-view panel and every hover line, read from the data files the
    page shows, with the same NaN / null / undefined / None rule as the screen check (without clicking all 115 counties)."""
    found = js(page, r'''
      const bad = /\b(NaN|undefined|null|None)\b/;
      const parser = new DOMParser();
      const problems = [];
      const scan = (where, html) => {
        if (typeof html !== 'string') { problems.push(`${where}: missing`); return; }
        const doc = parser.parseFromString(html, 'text/html');
        const walker = doc.createTreeWalker(doc.body, NodeFilter.SHOW_TEXT);
        for (let node = walker.nextNode(); node; node = walker.nextNode()) {
          const text = node.textContent.trim();
          if (!bad.test(text)) continue;
          const row = node.parentElement && node.parentElement.closest('tr');
          if (text === 'None' && row && row.textContent.trim().startsWith('Flash drought signal')) continue;
          problems.push(`${where}: ${text.slice(0, 60)}`);
        }
      };
      return Promise.all(['places', 'panels', 'hover'].map((f) => fetch(`data/${f}.json`).then((r) => r.json())))
        .then(([places, panels, hover]) => {
          Object.entries(places).forEach(([fips, p]) => { scan(`${fips} hero`, p.hero_html); scan(`${fips} take`, p.take_html); });
          Object.entries(panels).forEach(([fips, views]) => Object.entries(views).forEach(([view, p]) => {
            scan(`${fips} ${view} numbers`, p.nums_html);
            scan(`${fips} ${view} chart line`, p.chart_title_html);
            if (view !== 'dm' && p.take_html) scan(`${fips} ${view} paragraph`, p.take_html);
          }));
          // Hover lines are plain sentences, which may say "None of the county": there only a bare "None" is a fault.
          Object.entries(hover).forEach(([view, words]) => {
            const lines = [[view, words.what], ...Object.entries(words.fips).flatMap(([fips, list]) => list.map((l) => [fips, l]))];
            lines.filter(([, line]) => /\b(NaN|undefined|null)\b|(^|: )None$/.test(line))
              .forEach(([where, line]) => problems.push(`${where} ${view} hover: ${line}`));
          });
          return problems;
        });''')
    c.check('all places and views: no NaN, null, undefined or None in the panel text', not found, found[:5])


def test_phone(c, browser, base, out, errors):
    page = new_page(browser, PHONE, errors, has_touch=True, is_mobile=True)
    open_site(page, base)
    c.check('phone: no sideways scrolling of the page', js(page, 'return document.documentElement.scrollWidth <= 391;'),
            js(page, 'return document.documentElement.scrollWidth;'))
    c.check('phone: topic pills scroll sideways', js(page, '''
      const p = document.getElementById("topic-pills"); return getComputedStyle(p).overflowX === "auto";'''))
    c.check('phone: map is tall enough to use', js(page, 'return document.getElementById("map").clientHeight >= 300;'))
    page.screenshot(path=f'{out}/08-phone-top.png')
    page.screenshot(path=f'{out}/09-phone-full.png', full_page=True)
    # Audit of Dec 31: Zoom in and Zoom out stay on a phone, the one-finger way to zoom besides pinching (WCAG 2.5.1).
    c.check('phone: Zoom in and Zoom out buttons are shown', all(page.locator(f'.map-card [aria-label="{name}"]').is_visible()
                                                               for name in ('Zoom in', 'Zoom out')))
    c.check('phone: the legend shows its pipeline note', js(page, '''
      const note = document.querySelector("#legend > div:first-child > span + span");
      return !note || (note.getClientRects().length > 0 && note.innerText.trim() === note.textContent.trim());'''))
    labels = js(page, '''return [...document.querySelectorAll("#legend .legend-label")]
                           .map((l) => [l.textContent, l.title]);''')
    c.check('phone: each legend label keeps the pipeline\'s whole words (read out, and as its tooltip)',
            labels and all(text == title for text, title in labels) and any(t.endswith(' drought') for t, _ in labels),
            labels)
    test_numbers_dialog(c, page)
    test_numbers_slider_esc(c, page)
    page.click('#topic-pills .pill[data-key="Outlook"]')
    c.check('phone: picking a topic works', text_of(page, '#topic-current') == 'Outlook')
    bad = bad_text(page)
    c.check('phone: no NaN, null, undefined or None on screen', not bad, bad)
    page.context.close()


def test_numbers_dialog(c, page):
    """Audit of Dec 31: the phone's Numbers sheet is a modal dialog (focus moves in and stays in, the page behind is
    inert, Esc closes it and the focus goes back to the Numbers button) and shows the story's takeaway. "Behind" is
    checked outside <main> too (the top bar's topic pills and the skip link), since the sheet now sits inside <main>.
    (Its name may read "Numbers, scrolls" when its text overflows: rail-scroll.js names the scrolling card so.)"""
    page.click('#numbers-btn')
    sheet = js(page, '''const card = document.getElementById("data-card");
      return { role: card.getAttribute("role"), modal: card.getAttribute("aria-modal"),
               name: card.getAttribute("aria-label") || "", focus: card.contains(document.activeElement),
               behind: document.getElementById("dock").inert && document.getElementById("topic-pills").closest("[inert]") !== null
                       && document.getElementById("skip-link").closest("[inert]") !== null };''')
    c.check('phone: the Numbers sheet is a labeled modal dialog that takes the focus and makes the page behind inert',
            sheet['role'] == 'dialog' and sheet['modal'] == 'true' and sheet['name'] and sheet['focus'] and sheet['behind'],
            sheet)
    c.check('phone: the Numbers sheet shows the takeaway, with the pipeline text', js(page, '''
      const take = document.querySelector("#data-card #take");
      return !!take && take.getClientRects().length > 0 && take.innerText.trim().length > 20;'''))
    for _ in range(30):
        page.keyboard.press('Tab')
    c.check('phone: Tab stays inside the Numbers sheet', js(page, 'return document.getElementById("data-card").contains(document.activeElement);'))
    page.keyboard.press('Escape')
    closed = js(page, '''return [document.getElementById("data-card").classList.contains("is-open"), document.activeElement.id,
                                 document.getElementById("dock").inert];''')
    c.check('phone: Esc closes the Numbers sheet and gives the focus back to the Numbers button',
            closed == [False, 'numbers-btn', False], closed)


def test_numbers_slider_esc(c, page):
    """Esc on the rare-plot slider inside the Numbers sheet first only drops the picked year (rare.js); the sheet stays
    open. A second Esc, with no year picked, closes the sheet."""
    js(page, 'location.hash = "#topic=Drought&view=rare";')
    wait_until(page, 'return !!document.querySelector("#data-card .rare-plot");', 20, 'the rare plot')
    page.click('#numbers-btn')
    page.locator('#data-card .rare-plot').focus()
    page.keyboard.press('ArrowLeft')
    page.keyboard.press('Escape')
    state = '''return [document.getElementById("data-card").classList.contains("is-open"),
                       document.activeElement.classList.contains("rare-plot") ? "rare-plot" : document.activeElement.id];'''
    first = js(page, state)
    c.check('phone: Esc on the picked year of the rare plot keeps the Numbers sheet open', first == [True, 'rare-plot'], first)
    page.keyboard.press('Escape')
    second = js(page, state)
    c.check('phone: a second Esc on the rare plot closes the Numbers sheet and gives the focus back to the Numbers button',
            second == [False, 'numbers-btn'], second)


# Phone held sideways, a desktop window zoomed to 200% and the WCAG reflow size (1280 wide at 400%).
SHORT_SCREENS = [{'width': 844, 'height': 390}, {'width': 320, 'height': 256}]


def test_phone_short(c, browser, base, out, errors):
    """Audit of Dec 31 (WCAG 1.4.10 Reflow): on a short screen the page scrolls, so the map keeps a usable height and
    the map view buttons and topic tabs below it can be reached."""
    for size in SHORT_SCREENS:
        page = new_page(browser, size, errors, has_touch=True, is_mobile=True)
        open_site(page, base)
        name = f'{size["width"]}x{size["height"]}'
        c.check(f'phone {name}: the map keeps a usable height', js(page, 'return document.getElementById("map-open").clientHeight >= 200;'))
        js(page, 'document.getElementById("topic-pills").scrollIntoView({ block: "end" });')
        seen = js(page, '''const r = document.getElementById("topic-pills").getBoundingClientRect();
                           return r.top >= 0 && r.bottom <= innerHeight + 1;''')
        c.check(f'phone {name}: scrolling reaches the topic tabs', seen)
        page.screenshot(path=f'{out}/09b-phone-{name}-bottom.png')
        page.click('#topic-pills .pill[data-key="Outlook"]')
        c.check(f'phone {name}: a topic tab can be picked', text_of(page, '#topic-current') == 'Outlook')
        page.click('#numbers-btn')
        fits = js(page, '''const r = document.getElementById("data-card").getBoundingClientRect();
                           return r.top >= 0 && r.bottom <= innerHeight + 1;''')
        c.check(f'phone {name}: the Numbers sheet fits in the window', fits)
        page.context.close()


# ---------------------------------------------------------------------------------------------- regression checks
# One check (or a few) per finding of the independent checker's review of Dec 22, so each fix stays fixed.

# County labels the Esri dashboard leaves out at the opening extent (Dec 9 screenshots): every other label must show.
# Layout 1A (Dec 30) fits Missouri into the open area between the cards, a little smaller than the Esri map, where the
# Warren label also gives way to its neighbors.
ESRI_HIDDEN_LABELS = {'Cape Girardeau', 'Clinton', 'DeKalb', 'Gasconade', 'Montgomery', 'Pemiscot', 'Randolph',
                      'Scotland', 'St. Louis', 'Ste. Genevieve', 'Washington', 'Warren'}
BROWSER_404 = 'Failed to load resource'  # the browser's own console line for a missing file; the page cannot stop it

PLACED_LABELS = '''return window.droughtMap.queryRenderedFeatures({ layers: ["county-labels"] })
                     .map((f) => f.properties.fips);'''
COUNTY_NAMES = '''return fetch("data/counties.geojson").then((r) => r.json())
                    .then((d) => d.features.map((f) => [f.properties.fips, f.properties.county]));'''
# The darkest fully drawn pixel of the label image of "Worth" (sum of red, green and blue).
LABEL_DARKEST = '''return import("./js/map-symbols.js").then((m) => {
    const img = m.labelImage("Worth"); let best = [255, 255, 255];
    for (let i = 0; i < img.data.length; i += 4) {
      const p = [img.data[i], img.data[i + 1], img.data[i + 2]];
      if (img.data[i + 3] > 250 && p[0] + p[1] + p[2] < best[0] + best[1] + best[2]) best = p;
    }
    return best; });'''


def test_labels(c, page, base):
    open_site(page, base, '#topic=Drought&view=dm')
    order = js(page, 'return window.droughtMap.getStyle().layers.map((l) => l.id);')
    c.check('fix 1: county labels draw on top of streamgage and well symbols',
            all(order.index('county-labels') > order.index(k) for k in ('gages', 'wells-level', 'wells-trend')))
    placed = set(js(page, PLACED_LABELS))
    missing = sorted(name for fips, name in js(page, COUNTY_NAMES)
                     if fips not in placed and name not in ESRI_HIDDEN_LABELS)
    c.check('fix 3: every county label of the Esri screenshots shows at the opening extent', not missing, missing)
    darkest = js(page, LABEL_DARKEST)
    c.check('fix 17: county labels are the lighter navy of the Esri map (darkest about rgb(60, 70, 85))',
            all(abs(a - b) <= 12 for a, b in zip(darkest, (60, 70, 85))), darkest)


HERO_TYPE = '''const d = document.querySelector("#hero .hero-box > div > div:nth-child(2)");
                const s = getComputedStyle(d); return [parseFloat(s.fontSize), parseInt(s.fontWeight, 10), s.fontFamily];'''
LEGEND_LINES = '''const cells = [...document.querySelectorAll("#legend td")];
  return [cells.length, new Set(cells.map((e) => Math.round(e.getBoundingClientRect().top))).size];'''
ROWS_OF = 'return new Set([...document.querySelectorAll("{}")].map((e) => Math.round(e.getBoundingClientRect().top))).size;'


def test_type_widths(c, page, base):
    """Fixes 4, 5 and 16: real font weights; widths as measured on the Dec 9 screenshots."""
    open_site(page, base, '#topic=Drought&view=dm')
    # Layout 1A (Dec 30): the mockup's big headline (28 px, extra bold, Figtree at this window size) replaces the
    # Dashboards headline whose width the Dec 9 screenshots set.
    hero = js(page, HERO_TYPE)
    c.check('fix 4: the headline has the mockup\'s size and weight (28 px, 750 or bolder, Figtree)',
            hero[0] == 28 and hero[1] >= 750 and hero[2].startswith('Figtree'), hero)
    with open(os.path.join(SITE, 'css', 'fonts.css'), encoding='utf-8') as f:
        css = f.read()
    # 400 and 500 use their own files; 600 (Avenir's Demi Bold) and 700 both use Nunito's bold file at 96% width.
    expected_file = {400: 400, 500: 500, 600: 700, 700: 700}
    c.check('fix 16: each weight uses the Nunito Sans file that matches Avenir Next',
            all(f'font-weight: {w};\n  font-display: swap;\n  src: url("../fonts/nunito-sans-latin-{f}-normal.woff2")'
                in css for w, f in expected_file.items()))
    for view in ('wlvl', 'wtr'):
        open_site(page, base, f'#topic=Groundwater&view={view}')
        rows = js(page, ROWS_OF.format('#view-pills .pill'))
        c.check(f'fix 5: Groundwater map view buttons fit on one row ({view} selected)', rows == 1, rows)
    # Layout 1A (Dec 30): the legend is a list in the story card, one class per line, so no class is ever cut off.
    for view in ('c610p', 'c814p'):
        open_site(page, base, f'#topic=Outlook&view={view}')
        cells, lines = js(page, LEGEND_LINES)
        c.check(f'fix 16: {view} legend lists one class per line in the story card', cells > 1 and lines == cells,
                [cells, lines])


# Missouri's outline box (west, south, east, north) on screen, and the open area the cards leave (#map-open).
MISSOURI_BOX = [-95.774, 35.995, -89.099, 40.613]
OPEN_FIT = '''const m = window.droughtMap; const r = m.getCanvas().getBoundingClientRect();
  const nw = m.project([%f, %f]); const se = m.project([%f, %f]);
  const o = document.getElementById("map-open").getBoundingClientRect();
  return { mo: [nw.x + r.left, nw.y + r.top, se.x + r.left, se.y + r.top], open: [o.left, o.top, o.right, o.bottom] };''' % (
    MISSOURI_BOX[0], MISSOURI_BOX[3], MISSOURI_BOX[2], MISSOURI_BOX[1])
OPENING_SIZES = [{'width': 1400, 'height': 875}, {'width': 1280, 'height': 650}, {'width': 1440, 'height': 900},
                 {'width': 1920, 'height': 1080}]


def test_opening_extent(c, page, base):
    """Fix 6, for layout 1A (Dec 30): the opening map shows all of Missouri in the open area between the story card,
    the data card, the map view row and the chart dock (so no card covers the state), and fills most of that area; the
    scale bar reads in kilometers. (The Dashboards layout had Missouri where the Esri dashboard did, Dec 9 screenshots.)"""
    for size in OPENING_SIZES:
        page.set_viewport_size(size)
        open_site(page, base, '#topic=Drought&view=dm')
        # The same address again only changes the hash; reload so the map opens at this window size.
        page.reload()
        wait_until(page, 'return document.documentElement.dataset.ready === "true";', 40, 'reload')
        wait_map_idle(page)
        fit = js(page, OPEN_FIT)
        (w, n, e, s_), (left, top, right, bottom) = fit['mo'], fit['open']
        inside = w >= left - 1 and n >= top - 1 and e <= right + 1 and s_ <= bottom + 1
        fills = max((e - w) / (right - left), (s_ - n) / (bottom - top))
        label = f'{size["width"]}x{size["height"]}'
        c.check(f'fix 6: {label}: all of Missouri is in the open area between the cards', inside, fit)
        c.check(f'fix 6: {label}: Missouri fills most of the open area (85% of its width or height)', fills >= 0.85,
                round(fills, 3))
    page.set_viewport_size(DESKTOP)
    open_site(page, base, '#topic=Drought&view=dm')
    bar = js(page, 'const b = document.querySelector(".scale-bar"); return [b.textContent, b.getBoundingClientRect().width];')
    c.check('fix 6: scale bar in kilometers, 50 to 150 px long', bar[0].endswith(' km') and 50 <= bar[1] <= 150, bar)


def test_missing_files(c, browser, base):
    """Fixes 2 and 7: one missing data file never blanks the page; without the county shapes the map says so and the
    keyboard still works."""
    # The dock is one part: its title, or a sentence in place of the chart (a view's own chart may have no note).
    panels = ['hero', 'take', 'nums', 'legend']
    no_data = {'places.json': ('#hero', 'No Drought Monitor statistics for this week yet. See Sources.'),
               'panels.json': ('#nums', 'No numbers for this place and view yet. See Sources.'),
               'legend.json': ('#legend', 'No legend for this view.')}
    with urllib.request.urlopen(base + 'data/meta.json') as answer:
        streams_buttons = sum(1 for b in json.load(answer)['view_buttons'] if b['topic'] == 'Streams')
    for name in ('meta.json', 'places.json', 'panels.json', 'legend.json', 'counties.geojson'):
        errors = []
        page = new_page(browser, DESKTOP, errors)
        page.route(f'**/data/{name}', lambda route: route.fulfill(status=404, body='not found'))
        page.goto(base + '#topic=Streams&view=flow')
        wait_until(page, 'return document.documentElement.dataset.ready === "true";', 40, 'the page to start')
        page.evaluate("async () => (await import('./js/chart-panel.js')).chartSettled()")
        blank = [p for p in panels if not text_of(page, f'#{p}')]
        if not text_of(page, '#chart-title') and not text_of(page, '#chart-empty'):
            blank.append('dock')
        pills = page.locator('#view-pills .pill').count()
        # Without meta.json the page falls back to its built-in design K buttons (one Streams button); otherwise it
        # shows every Streams button the data lists (features add more, e.g. Drought forecast and Reservoirs).
        expected = 1 if name == 'meta.json' else streams_buttons
        c.check(f'fix 2: missing {name}: no blank panel, buttons shown', not blank and pills == expected,
                (blank, pills, expected))
        if name in no_data:
            selector, sentence = no_data[name]
            c.check(f'fix 2: missing {name}: {selector} shows its no-data sentence', text_of(page, selector) == sentence)
        if name == 'counties.geojson':
            c.check('fix 7: missing counties.geojson: the map area says the map could not be loaded',
                    page.locator('.map-error').is_visible())
        page.locator('body').click(position={'x': 150, 'y': 500})
        page.keyboard.press('2')
        c.check(f'fix 7: missing {name}: keyboard shortcut 2 still picks Rain', 'topic=Rain' in current_hash(page))
        other = [e for e in errors if BROWSER_404 not in e]
        c.check(f'fix 2/7: missing {name}: no errors besides the browser\'s own 404 line', not other, other[:3])
        page.context.close()


def test_search_spelling(c, page, base):
    """Fix 8: periods, spaces and "Saint"/"Sainte" do not matter."""
    open_site(page, base, '#topic=Drought&view=dm')
    wanted = {'st louis': 'St. Louis County', 'saint louis': 'St. Louis County', 'saint': 'St. Charles County',
              'de kalb': 'DeKalb County', 'ste genevieve': 'Ste. Genevieve County',
              'sainte genevieve': 'Ste. Genevieve County'}
    page.click('.search [aria-label="Search"]')
    for typed, county in wanted.items():
        page.fill('.search-input', typed)
        found = text_of(page, '.search-list')
        c.check(f'fix 8: search "{typed}" finds {county}', county in found, found[:80])
    page.keyboard.press('Escape')


IN_SOURCES = 'return document.getElementById("sources").contains(document.activeElement);'
FOCUS_RING = '''const s = getComputedStyle(document.activeElement);
                return [document.activeElement.id, s.outlineStyle, s.outlineColor, parseFloat(s.outlineOffset)];'''

# WCAG 1.4.11: a focus ring needs 3:1 against what it is drawn on. Returns the ratio of the focused element's outline
# color to the top bar's background.
RING_CONTRAST = '''const lum = (c) => { const [r, g, b] = c.match(/[\\d.]+/g).slice(0, 3).map((v) => {
                    v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; });
                  return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
                const a = lum(getComputedStyle(document.activeElement).outlineColor);
                const b = lum(getComputedStyle(document.getElementById("topbar")).backgroundColor);
                return Math.round((Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05) * 100) / 100;'''


def test_focus(c, page, base):
    """Fixes 9, 10 and 18: the keyboard focus never drops to the page itself, and its ring shows."""
    open_site(page, base, '#topic=Drought&view=dm')
    page.locator('body').click(position={'x': 150, 'y': 500})
    page.keyboard.press('/')
    page.keyboard.type('boone')
    page.keyboard.press('Enter')
    wait_map_idle(page)
    # Critic review of Dec 30: a county has no pop-up, so the focus lands on the story card's "All of Missouri" link.
    c.check('fix 9: after a search pick the focus is on the story card\'s "All of Missouri" link',
            js(page, 'return document.activeElement.classList.contains("back-link");'))
    page.keyboard.press('Enter')
    wait_map_idle(page)
    c.check('fix 9: "All of Missouri" from the keyboard returns to statewide; the focus goes to the headline',
            selected_fips(page) == '29000' and js(page, 'return document.activeElement.id === "hero";'))
    open_sources(page)
    body = page.locator('#sources-body')
    c.check('fix 10: the Sources table can be reached and scrolled with the keyboard',
            body.get_attribute('tabindex') == '0' and bool(body.get_attribute('aria-label')))
    inside = []
    for _ in range(7):
        page.keyboard.press('Tab')
        inside.append(js(page, IN_SOURCES))
    page.keyboard.press('Shift+Tab')
    inside.append(js(page, IN_SOURCES))
    c.check('fix 10: Tab and Shift+Tab stay inside the Sources window', all(inside), inside)
    page.keyboard.press('Escape')
    # the browser hands the focus back to the menu button as the window closes; wait for that before moving it
    page.wait_for_function('() => !document.getElementById("sources").open && document.activeElement.id === "menu-btn"')
    # The window's "close" event (sources.js gives the focus back to its opener) comes a task after "open" turns false;
    # on a slow runner it moved the focus after the pill below had it (CI, Dec 31). Let it run, then start from the
    # picked topic pill and make sure the focus really is there before the keys.
    js(page, 'return new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(() => done(true))));')
    page.focus('#topic-pills .pill[aria-checked=true]')
    page.wait_for_function('() => document.activeElement.matches("#topic-pills .pill[aria-checked=true]")')
    page.keyboard.press('Shift+Tab')
    page.keyboard.press('Tab')
    page.keyboard.press('Tab')
    ring = js(page, FOCUS_RING) + [js(page, RING_CONTRAST)]
    # Layout 1A (Dec 30): the top bar is white, so the ring is the blue focus color, drawn inside the button. Round 2
    # (contrast fixes) holds rings to 3:1 against what they sit on (WCAG 1.4.11), so that is checked, not just "not
    # white".
    c.check('fix 18: the menu button focus ring shows on the white top bar (3:1) and is drawn inside the button',
            ring[0] == 'menu-btn' and ring[1] == 'solid' and ring[4] >= 3 and ring[3] < 0, ring)


def test_stale_tooltip(c, page, base):
    """Fix 11: the county tooltip never stays behind while the map moves. (Dec 31, 2026: a click keeps it, so a click on
    data says what is there; it used to go away with the click.)"""
    open_site(page, base, '#topic=Rain&view=p30')
    p = screen_point(page, county_center(page, BOONE))
    page.mouse.move(p['x'], p['y'])
    time.sleep(0.3)
    page.mouse.click(p['x'], p['y'])
    wait_map_idle(page)
    tip = page.locator('.hover-tip')
    c.check('fix 11: a click on a county keeps its tooltip', tip.is_visible() and 'Boone County' in tip.inner_text())
    js(page, 'window.droughtMap.zoomTo(window.droughtMap.getZoom() + 0.5, { duration: 0 }); return 1;')
    wait_map_idle(page)
    c.check('fix 11: the tooltip goes away when the map moves', not tip.is_visible())


PLAYBACK_FITS = '''const l = document.querySelector(".playback-label"); const r = l.getBoundingClientRect();
  const m = document.getElementById("map").getBoundingClientRect();
  return l.scrollWidth <= l.clientWidth + 1 && r.right <= m.right && /drought/.test(l.textContent);'''


def test_phone_popup(c, browser, base, out, errors):
    """Fix 14 on a phone: the playback text is not cut off. (Fix 12, fitting the county beside the pop-up, gave way to
    round 3 item 1: clicks never move the map.)"""
    page = new_page(browser, PHONE, errors, has_touch=True, is_mobile=True)
    open_site(page, base, '#topic=Drought&view=dm')
    page.locator('.playback button').first.click()
    time.sleep(1.5)
    c.check('fix 14: phone: the playback week and share are shown in full', js(page, PLAYBACK_FITS))
    # Critic review of Dec 30: a county tap on a phone updates the cards; no pop-up, and the map stays put.
    open_site(page, base, '#topic=Drought&view=dm')
    start = camera(page)
    p = screen_point(page, county_center(page, BOONE))
    page.touchscreen.tap(p['x'], p['y'])
    wait_map_idle(page)
    c.check('phone: a county tap selects it and the story card follows, with no pop-up',
            selected_fips(page) == BOONE and 'Boone County' in text_of(page, '#hero') and popup_closed(page))
    c.check('phone: a county tap leaves the map where it was', camera(page) == start, (start, camera(page)))
    c.check('phone: "All of Missouri" shows on the story card', page.locator('#story-card > .back-link').is_visible())
    page.context.close()


def test_small_fixes(c, page, base):
    """Fixes 15 and 19, and the address on first load."""
    page.goto(base)
    wait_until(page, 'return document.documentElement.dataset.ready === "true";', 40, 'the page to start')
    c.check('first load writes the opening state into the address', current_hash(page) == '#topic=Drought&view=dm',
            current_hash(page))
    icon = page.locator('#topic-reset path').get_attribute('d')
    c.check('fix 15: reset icon is the Esri glyph (circular arrow over a base line)', icon.endswith('h10.5'), icon)
    code = ''
    for folder, _, names in os.walk(os.path.join(SITE, 'js')):
        for name in names:
            if name.endswith('.js'):
                with open(os.path.join(folder, name), encoding='utf-8') as f:
                    code += f.read()
    # (ctx.currentView() of the feature modules is a different, used name: only the old export would be unused.)
    unused = [w for w in ('export function currentView', 'isPopupOpen', 'isSearchOpen', 'fromAddress', 'options.force')
              if w in code]
    c.check('fix 19: unused exports and options removed', not unused, unused)
    with_maps = []
    for name in ('maplibre-gl/maplibre-gl.mjs', 'maplibre-gl/maplibre-gl-worker.mjs', 'chart.js/chart.umd.min.js'):
        with open(os.path.join(SITE, 'vendor', name), encoding='utf-8') as f:
            if 'sourceMappingURL' in f.read():
                with_maps.append(name)
    c.check('fix 19: no sourceMappingURL lines in the vendored files', not with_maps, with_maps)



# ---------------------------------------------------------------------------------------------- round 3 (Dec 22)
# The owner's requests: no camera moves on clicks, names when hovering a site, hydrographs in the site pop-up, a
# smoother map. Live USGS and National Weather Service answers are served from tests/fixtures (recorded Dec 22, 2026,
# with their times moved to "now") so the checks do not depend on those services; one soft check calls USGS for real.
FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fixtures')
CORS = {'access-control-allow-origin': '*', 'content-type': 'application/json'}
ISO_TIME = re.compile(r'(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(\+00:00|Z)')
HINKSON, HERMANN, CARDWELL_WELL = '06910230', '06934500', '360252090173201'


def moved_to_now(text, latest):
    """The fixture's text with every time moved so that `latest` (an ISO time in it) becomes the current quarter hour."""
    def parse(stamp):
        return datetime.datetime.fromisoformat(stamp).replace(tzinfo=datetime.timezone.utc)
    now = datetime.datetime.now(datetime.timezone.utc).replace(second=0, microsecond=0)
    now -= datetime.timedelta(minutes=now.minute % 15)
    shift = now - parse(latest[:19])
    return ISO_TIME.sub(lambda m: (parse(m.group(1)) + shift).strftime('%Y-%m-%dT%H:%M:%S') + m.group(2), text)


def fixture_text(name):
    with open(os.path.join(FIXTURES, name), encoding='utf-8') as f:
        return f.read()


def route_live(page, usgs_status=200, nws_status=200):
    """Answers the page's USGS and NWS requests from the fixtures (or with the given error status)."""
    def usgs(route):
        site = re.search(r'monitoring_location_id=USGS-(\d+)', route.request.url).group(1)
        name = f'usgs-{site}.json'
        if usgs_status != 200 or not os.path.exists(os.path.join(FIXTURES, name)):
            body = '{"type":"FeatureCollection","features":[]}' if usgs_status == 200 else '{}'
            route.fulfill(status=usgs_status, headers=CORS, body=body)
            return
        text = fixture_text(name)
        latest = max(f['properties']['time'] for f in json.loads(text)['features'])
        route.fulfill(status=200, headers=CORS, body=moved_to_now(text, latest))

    def nwps(route):
        if nws_status != 200:
            route.fulfill(status=nws_status, headers=CORS, body='{}')
            return
        lid = re.search(r'/gauges/([^/]+)/stageflow', route.request.url).group(1)
        name = f'nwps-{lid}.json'
        if not os.path.exists(os.path.join(FIXTURES, name)):
            route.fulfill(status=404, headers=CORS, body='{"code":5,"message":"could not find gauge ID"}')
            return
        text = fixture_text(name)
        latest = max(d['validTime'] for d in json.loads(text)['observed']['data'])
        route.fulfill(status=200, headers=CORS, body=moved_to_now(text, latest))

    page.route('https://api.waterdata.usgs.gov/**', usgs)
    page.route('https://api.water.noaa.gov/**', nwps)


class SiteSilent(Exception):
    """A streamgage or well the tests click is not in today's data: its gauge can be silent for days. Its steps are left out."""


def site_coords(page, source, site_no):
    """Where a streamgage ("gages") or well ("wells") stands, from the file the map draws."""
    coords = js(page, f'''return fetch("data/{source}.geojson").then((r) => r.json()).then((d) => {{
                             const f = d.features.find((x) => x.properties.site_no === "{site_no}"); return f ? f.geometry.coordinates : null; }});''')
    if coords is None:
        raise SiteSilent(f'{source}: {site_no} has no reading today')
    return coords


def open_site_popup(page, source, site_no):
    """Clicks a streamgage or well and waits until every chart card has finished loading."""
    wait_until(page, f'return window.droughtMap.querySourceFeatures("{source}").length > 0;', 20, source)
    p = screen_point(page, site_coords(page, source, site_no))
    page.mouse.click(p['x'], p['y'])
    page.mouse.move(5, 870)
    wait_until(page, 'return document.querySelectorAll(".popup .hydro-card").length > 0'
                     ' && !document.querySelector(".popup .hydro-plot.is-loading");', 40, 'the hydrographs')


CARDS = '''return [...document.querySelectorAll("{} .hydro-card")].map((card) => {{
  const canvas = card.querySelector("canvas"); const chart = canvas && window.Chart.getChart(canvas);
  return {{ title: card.querySelector(".hydro-title").textContent,
           text: card.innerText,
           datasets: chart ? chart.data.datasets.map((d) => d.label) : null,
           points: chart ? chart.data.datasets.map((d) => d.data.filter((p) => Number.isFinite(p.y)).length) : null,
           yType: chart ? chart.options.scales.y.type || "linear" : null,
           yReverse: chart ? Boolean(chart.options.scales.y.reverse) : null }}; }});'''


def draw_all_cards(page, where='.popup'):
    """A card draws its chart once it is scrolled into view (site/js/cards.js): scroll each card into view in turn
    until its chart is drawn, then put every scroll position back as it was."""
    js(page, f'''window.__scrolls = [];
      const first = document.querySelector("{where} .hydro-card");
      for (let el = first && first.parentElement; el; el = el.parentElement) window.__scrolls.push([el, el.scrollTop]);''')
    count = js(page, f'return document.querySelectorAll("{where} .hydro-card").length;')
    for i in range(count):
        js(page, f'document.querySelectorAll("{where} .hydro-card")[{i}].scrollIntoView({{ block: "nearest" }});')
        wait_until(page, f'''const card = document.querySelectorAll("{where} .hydro-card")[{i}];
                             return !card || !card.querySelector(".hydro-plot.is-pending");''', 10, 'a card to draw')
    js(page, 'window.__scrolls.forEach(([el, top]) => { el.scrollTop = top; });')


def cards(page, where='.popup'):
    draw_all_cards(page, where)
    return js(page, CARDS.format(where))


def scroll_to_card(page, title_start):
    js(page, f'''const card = [...document.querySelectorAll(".popup .hydro-card")]
                  .find((c) => c.querySelector(".hydro-title").textContent.startsWith("{title_start}"));
                if (card) card.scrollIntoView({{ block: "start" }});''')


def test_site_hover(c, page, base, out):
    """Round 3 item 2: hovering a streamgage or well names it, in all three site views."""
    for topic, view, source, start in (('Streams', 'flow', 'gages', 'Streamgage · '),
                                       ('Groundwater', 'wlvl', 'wells', 'Monitoring well · '),
                                       ('Groundwater', 'wtr', 'wells', 'Monitoring well · ')):
        open_site(page, base, f'#topic={topic}&view={view}')
        wait_until(page, f'return window.droughtMap.querySourceFeatures("{source}").length > 0;', 20, source)
        site = HINKSON if source == 'gages' else CARDWELL_WELL
        p = screen_point(page, site_coords(page, source, site))
        page.mouse.move(p['x'] - 40, p['y'] - 40)
        page.mouse.move(p['x'], p['y'])
        samples = []           # the grow animation must never go below 0 and must end at 1
        for _ in range(40):
            samples.append(js(page, f'return window.droughtMap.getFeatureState({{ source: "{source}", id: "{site}" }}).grow || 0;'))
            if samples[-1] == 1:
                break
            time.sleep(0.05)
        tip = text_of(page, '.hover-tip').split('\n')
        grow = samples[-1] if min(samples) >= 0 else min(samples)
        c.check(f'round 3 item 2: hovering a site in view {view} shows its name and class', len(tip) == 2
                and tip[1].startswith(start) and 'Not' not in tip[0], tip)
        c.check(f'round 3 item 2: the hovered site grows (view {view})', grow == 1, grow)
        c.check(f'round 3 item 2: pointer cursor over a site (view {view})',
                js(page, 'return window.droughtMap.getCanvas().style.cursor;') == 'pointer')
        if view == 'flow':
            c.check('round 3 item 2: gage line reads "Streamgage · <class> for the date"',
                    tip == ['Hinkson Creek at Columbia', 'Streamgage · Below normal for the date']
                    or tip[1].endswith('for the date') or tip[1].endswith('Not ranked'), tip)
            page.screenshot(path=f'{out}/14-hover-gage.png', clip={'x': p['x'] - 150, 'y': p['y'] - 80,
                                                                   'width': 420, 'height': 150})
        page.mouse.move(5, 870)


def test_gage_hydrographs(c, page, base, out):
    """Round 3 item 3: the Hinkson Creek pop-up shows every hydrograph, stacked, and the map does not move."""
    open_site(page, base, '#topic=Streams&view=flow')
    start = camera(page)
    open_site_popup(page, 'gages', HINKSON)
    c.check('round 3 item 1: a site click leaves the map where it was', camera(page) == start)
    found = cards(page)
    titles = [card['title'] for card in found]
    c.check('round 3 item 3: Hinkson Creek pop-up has the 7-day flow and gage-height charts',
            titles[:2] == ['Streamflow, last 7 days', 'Gage height, last 7 days']
            and all(card['points'] and card['points'][0] > 300 for card in found[:2]), titles)
    daily = next((card for card in found if card['title'].startswith('Daily streamflow')), None)
    c.check('round 3 item 3: the 12-month chart has its normal band, median and a log axis',
            daily is not None and 'Normal range (25th-75th percentile)' in (daily['datasets'] or [])
            and 'Median for the date' in daily['datasets'] and daily['yType'] == 'logarithmic', daily)
    nws = next((card for card in found if card['title'] == 'NWS river forecast (stage)'), None)
    c.check('round 3 item 3: Hinkson Creek (nws_lid TGRM7) has its NWS stage chart', nws is not None
            and nws['datasets'] and nws['datasets'][0] == 'Observed', nws)
    text = text_of(page, '.popup')
    c.check('round 3 item 3: no NaN, null or undefined in the pop-up', not BAD_WORDS.search(text))
    width = js(page, 'return document.querySelector(".popup").getBoundingClientRect().width;')
    c.check('round 3 item 3: the site pop-up is about 400 px wide on a desktop (narrower, 300 px or more, when it must'
            ' stay clear of the clicked gage)', 300 <= width <= 410, width)
    page.screenshot(path=f'{out}/11-boone-hinkson-popup.png')
    scroll_to_card(page, 'Daily streamflow')
    time.sleep(0.3)
    page.screenshot(path=f'{out}/11b-boone-hinkson-popup-scrolled.png')
    page.click('.popup .hydro-expand')
    wait_until(page, 'return document.getElementById("hydro-window").open'
                     ' && !document.querySelector("#hydro-window .hydro-plot.is-loading");', 30, 'the Expand window')
    big = cards(page, '#hydro-window')
    c.check('round 3 item 3: Expand shows the same charts larger', [b['title'] for b in big] == titles
            and js(page, 'return document.querySelector("#hydro-window .hydro-plot").clientHeight;') >= 240)
    page.screenshot(path=f'{out}/11c-hinkson-expand-window.png')
    page.keyboard.press('Escape')
    c.check('round 3 item 3: Esc closes the Expand window', not js(page, 'return document.getElementById("hydro-window").open;'))
    page.keyboard.press('Escape')
    popup_closed(page)


def test_hermann_forecast(c, page, base, out):
    """Round 3 item 3d: a gage with a current NWS forecast (Missouri River at Hermann) draws observed and forecast stages
    and lists its flood stages."""
    open_site(page, base, '#topic=Streams&view=flow')
    open_site_popup(page, 'gages', HERMANN)
    nws = next((card for card in cards(page) if card['title'] == 'NWS river forecast (stage)'), None)
    c.check('round 3 item 3: Hermann NWS chart shows observed and forecast stages',
            nws is not None and nws['datasets'] == ['Observed', 'Forecast'] and min(nws['points']) > 5, nws)
    c.check('round 3 item 3: Hermann NWS card lists the flood stages and the issue time', nws is not None
            and 'Action 19 ft' in nws['text'] and 'Major flood 33 ft' in nws['text'] and 'Forecast issued' in nws['text'])
    scroll_to_card(page, 'NWS river forecast')
    time.sleep(0.3)
    page.screenshot(path=f'{out}/12-hermann-popup-nws.png')
    page.keyboard.press('Escape')
    popup_closed(page)


def test_well_hydrographs(c, page, base, out):
    """Round 3 item 3: a well pop-up has its 12-month (upside-down axis, normal band) and 10-year charts."""
    open_site(page, base, '#topic=Groundwater&view=wlvl')
    open_site_popup(page, 'wells', CARDWELL_WELL)
    found = cards(page)
    titles = [card['title'] for card in found]
    c.check('round 3 item 3: well pop-up has both charts', len(titles) == 2
            and titles[0] == 'Water level, last 12 months, compared with normal for each date'
            and all(card['datasets'] for card in found), titles)
    c.check('round 4 item 5: the long-term chart is titled from its data ("Water level since Nov 2015, weekly")',
            titles[1] == 'Water level since Nov 2015, weekly', titles[1])
    c.check('round 3 item 3: well charts have the axis upside down (up = more water) and a normal band',
            all(card['yReverse'] for card in found) and 'Normal range (25th-75th percentile)' in found[0]['datasets'])
    page.screenshot(path=f'{out}/13-well-popup.png')
    page.keyboard.press('Escape')
    popup_closed(page)


def test_hydro_failures(c, browser, base, errors):
    """Round 3 item 3: a USGS 429 answer and a missing hydro file each show their sentence, never an empty box."""
    page = new_page(browser, DESKTOP, errors)
    route_live(page, usgs_status=429)
    page.route(f'**/data/hydro/{HINKSON}.json', lambda route: route.fulfill(status=404, body='not found'))
    open_site(page, base, '#topic=Streams&view=flow')
    open_site_popup(page, 'gages', HINKSON)
    found = cards(page)
    limited = 'USGS is limiting requests from this network right now. Try again in a few minutes.'
    c.check('round 3 item 3: a USGS 429 answer shows the rate-limit sentence in the 7-day cards',
            all(limited in card['text'] for card in found[:2]), [card['text'][:120] for card in found[:2]])
    daily = next(card for card in found if card['title'].startswith('Daily streamflow'))
    c.check('round 3 item 3: a missing hydro file shows "No daily record is available for this site yet."',
            'No daily record is available for this site yet.' in daily['text'], daily['text'])
    page.context.close()
    page = new_page(browser, DESKTOP, errors)
    route_live(page, nws_status=429)
    open_site(page, base, '#topic=Streams&view=flow')
    open_site_popup(page, 'gages', HERMANN)
    nws = next(card for card in cards(page) if card['title'] == 'NWS river forecast (stage)')
    c.check('round 4 item 2: an NWS 429 answer names the National Weather Service',
            'The National Weather Service is limiting requests right now. Try again in a few minutes.' in nws['text']
            and 'USGS' not in nws['text'], nws['text'][:150])
    page.context.close()
    # Only the browser's own lines for the deliberate 404 and 429 answers may be in the console.
    errors[:] = [e for e in errors if BROWSER_404 not in e]


def test_real_usgs(c, browser, base):
    """Soft check (reported, not counted): the real USGS and NWS services answer the page, and the Content Security
    Policy lets the page reach them."""
    messages = []
    page = new_page(browser, DESKTOP, [])
    page.on('console', lambda m: messages.append(m.text))
    open_site(page, base, '#topic=Streams&view=flow')
    try:
        open_site_popup(page, 'gages', HINKSON)
        found = cards(page)
        live = bool(found and found[0]['points'] and found[0]['points'][0] > 0)
        print(('SOFT PASS' if live else 'SOFT FAIL') + '  real USGS call draws the 7-day flow chart  '
              + ('' if live else found[0]['text'][:150] if found else 'no cards'))
    except TimeoutError as error:
        print(f'SOFT FAIL  real USGS call  {error}')
    csp = [m for m in messages if 'Content Security Policy' in m]
    c.check('round 3: the Content Security Policy allows the USGS and NWS hosts (no violations)', not csp, csp[:2])
    page.context.close()


def test_no_camera_moves(c, page, base):
    """Round 3 item 1: a shared link with a county opens at the statewide extent; search pans only when needed."""
    open_site(page, base, '#topic=Rain&view=p30')
    home = camera(page)
    page.goto(base + f'#topic=Rain&view=p30&county={BOONE}')
    page.reload()
    wait_until(page, 'return document.documentElement.dataset.ready === "true";', 40, 'reload')
    wait_map_idle(page)
    c.check('round 3 item 1: a link with a county opens at the statewide extent', camera(page) == home,
            (camera(page), home))
    open_site(page, base, '#topic=Rain&view=p30')
    page.locator('body').click(position={'x': 150, 'y': 500})
    page.keyboard.press('/')
    page.keyboard.type('boone')
    page.keyboard.press('Enter')
    wait_map_idle(page)
    c.check('round 3 item 1: search for a county already in view does not move the map', camera(page) == home)
    page.keyboard.press('Escape')
    js(page, 'window.droughtMap.jumpTo({ center: [-90.3, 36.6], zoom: 7.5 });')
    wait_map_idle(page)
    zoom_before = camera(page)[2]
    page.locator('body').click(position={'x': 150, 'y': 500})
    page.keyboard.press('/')
    page.keyboard.type('atchison')
    page.keyboard.press('Enter')
    wait_map_idle(page)
    in_view = js(page, '''const m = window.droughtMap; const r = m.getContainer().getBoundingClientRect();
      return fetch("data/counties.geojson").then((x) => x.json()).then((d) => {
        const b = d.features.find((f) => f.properties.county === "Atchison").properties.bbox;
        const a = m.project([b[0], b[3]]); const z = m.project([b[2], b[1]]);
        return a.x >= 0 && a.y >= 0 && z.x <= r.width && z.y <= r.height; });''')
    c.check('round 3 item 1: search for a county out of view pans it into view without zooming',
            in_view and camera(page)[2] == zoom_before, (in_view, camera(page)[2], zoom_before))


def test_phone_gage_popup(c, browser, base, out, errors):
    """Round 3 item 3 on a phone: the gage pop-up is a bottom sheet over the lower part of the map (no side of a phone's
    map is clear of the tapped gage), the gage stays in view above it, its charts scroll inside it, and Expand opens
    them full width."""
    page = new_page(browser, PHONE, errors, has_touch=True, is_mobile=True)
    route_live(page)
    open_site(page, base, '#topic=Streams&view=flow')
    wait_until(page, 'return window.droughtMap.querySourceFeatures("gages").length > 0;', 20, 'streamgages')
    p = site_point(page, 'gages', 'Hinkson Creek at Columbia')
    page.touchscreen.tap(p['x'], p['y'])
    # The charts are below the site's text in the short sheet: each is drawn when scrolled into view.
    wait_until(page, 'return document.querySelectorAll(".popup .hydro-card").length > 0'
                     ' && !document.querySelector(".popup .hydro-plot.is-loading");', 40, 'the hydrographs')
    draw_all_cards(page)
    c.check('round 3 item 3: phone: the gage\'s charts draw in the sheet as they are scrolled into view',
            js(page, 'return document.querySelectorAll(".popup canvas").length > 0;'))
    sheet = js(page, '''const m = window.droughtMap.getCanvas().getBoundingClientRect();
                        const s = document.querySelector(".ui-top-left").getBoundingClientRect();
                        const b = document.querySelector(".popup-body");
                        return document.querySelector(".ui-top-left").classList.contains("sheet")
                          && Math.abs(s.bottom - m.bottom) < 2 && s.left - m.left < 2 && m.right - s.right < 2
                          && s.height <= m.height * 0.45 + 1 && b.scrollHeight > b.clientHeight
                          && getComputedStyle(b).overflowY === "auto";''')
    c.check('round 3 item 3: phone: the gage pop-up is a bottom sheet (at most 45% of the map) that scrolls inside',
            sheet)
    now = site_point(page, 'gages', 'Hinkson Creek at Columbia')
    c.check('round 3 item 3: phone: the sheet does not cover the tapped gage',
            not js(page, POPUP_OVER.format(*[json.dumps(now)] * 4)), now)
    page.screenshot(path=f'{out}/15-phone-gage-popup.png')
    page.click('.popup .hydro-expand')
    wait_until(page, 'return document.getElementById("hydro-window").open;', 10, 'the Expand window')
    width = js(page, 'return document.getElementById("hydro-window").getBoundingClientRect().width;')
    c.check('round 3 item 3: phone: Expand opens the charts nearly full width', width >= 340, width)
    page.screenshot(path=f'{out}/15b-phone-expand-window.png')
    page.context.close()



# ---------------------------------------------------------------------------------------------- round 4 (Dec 22)
# Fixes after the independent checker's round 3 review.
ST_LOUIS_GAGES = ['Deer Creek at Ladue', 'MacKenzie Creek near Shrewsbury', 'River Des Peres Tributary at Pagedale',
                  'Deer Creek at Maplewood', 'Engelholm Creek near Wellston', 'Black Creek near Brentwood',
                  'Two Mile Creek at Ladue', 'Sugar Creek at Kirkwood', 'River Des Peres at Shrewsbury',
                  'Yarnell Creek at Fenton', 'Deer Creek at Litzinger Road at Ladue']
GAGE_POINT = '''const f = window.droughtMap.querySourceFeatures("gages").find((x) => x.properties.site_name === {});
  const p = window.droughtMap.project(f.geometry.coordinates); const r = window.droughtMap.getCanvas().getBoundingClientRect();
  return {{ x: p.x + r.left, y: p.y + r.top }};'''


def test_cluster_pick(c, page, base, out):
    """Round 4 item 1: in the St. Louis cluster at zoom 9, the pointer on a gage's own symbol names and opens that
    gage, not a neighbor."""
    open_site(page, base, '#topic=Streams&view=flow')
    wait_until(page, 'return window.droughtMap.querySourceFeatures("gages").length > 0;', 20, 'streamgages')
    js(page, 'window.droughtMap.jumpTo({ center: [-90.45, 38.62], zoom: 9 });')
    wait_map_idle(page)
    wrong = []
    for name in ST_LOUIS_GAGES:
        p = js(page, GAGE_POINT.format(json.dumps(name)))
        page.mouse.move(p['x'] + 20, p['y'] + 20)
        page.mouse.move(p['x'], p['y'])
        time.sleep(0.15)
        shown = text_of(page, '.hover-tip').split('\n')[0]
        if shown != name:
            wrong.append((name, shown))
        if name == 'Deer Creek at Ladue':
            page.screenshot(path=f'{out}/17-stl-cluster-hover-deer-creek-ladue.png',
                            clip={'x': p['x'] - 170, 'y': p['y'] - 110, 'width': 420, 'height': 200})
    c.check('round 4 item 1: every gage of the St. Louis cluster is named when the pointer is on its symbol', not wrong,
            wrong)
    p = js(page, GAGE_POINT.format(json.dumps('Two Mile Creek at Ladue')))
    page.mouse.click(p['x'], p['y'])
    wait_until(page, 'return !!document.querySelector(".popup-title");', 10, 'the pop-up')
    c.check('round 4 item 1: a click on a gage in the cluster opens that gage', text_of(page, '.popup-title')
            == 'Two Mile Creek at Ladue', text_of(page, '.popup-title'))
    page.keyboard.press('Escape')
    popup_closed(page)
    # Back to the opening view for the next checks (the map keeps its zoom across topic and view changes).
    page.reload()
    wait_until(page, 'return document.documentElement.dataset.ready === "true";', 40, 'reload')
    wait_map_idle(page)


POPUP_OVER = '''const pop = document.querySelector(".popup").getBoundingClientRect();
  return {}.x >= pop.left && {}.x <= pop.right && {}.y >= pop.top && {}.y <= pop.bottom;'''


def test_popup_docking(c, page, base, out):
    """Round 4 item 6: the pop-up docks where it does not cover the clicked gage, and a ring marks the gage."""
    open_site(page, base, '#topic=Streams&view=flow')
    open_site_popup(page, 'gages', HINKSON)
    p = js(page, GAGE_POINT.format(json.dumps('Hinkson Creek at Columbia')))
    covered = js(page, POPUP_OVER.format(*[json.dumps(p)] * 4))
    c.check('round 4 item 6: the Hinkson Creek pop-up does not cover the clicked gage', not covered, p)
    ring = js(page, 'return window.droughtMap.querySourceFeatures("site-highlight").length;')
    c.check('round 4 item 6: a ring marks the clicked gage while its pop-up is open', ring > 0, ring)
    # Critic review of Dec 30: the pop-up lies over the data card (as wide as it) and ends above the chart dock.
    place = js(page, '''const pop = document.querySelector(".popup").getBoundingClientRect();
      const card = document.getElementById("data-card").getBoundingClientRect();
      const dock = document.getElementById("dock").getBoundingClientRect();
      return { left: Math.abs(pop.left - card.left) < 2, right: Math.abs(pop.right - card.right) < 2,
               aboveDock: pop.bottom <= dock.top };''')
    c.check('the site pop-up lies over the data card and ends above the chart dock', all(place.values()), place)
    page.screenshot(path=f'{out}/18-hinkson-popup-docked-away.png')
    page.click('.popup-nav [aria-label="Next feature"]')
    c.check('round 4 item 6: the ring stays on the county page of the pop-up',
            js(page, 'return window.droughtMap.querySourceFeatures("site-highlight").length;') > 0)
    page.keyboard.press('Escape')
    popup_closed(page)
    try:
        wait_until(page, 'return window.droughtMap.querySourceFeatures("site-highlight").length === 0;', 5, 'no ring')
        gone = True
    except TimeoutError:
        gone = False
    c.check('round 4 item 6: closing the pop-up removes the ring', gone)
    # A gage in the left half: the pop-up docks on the right.
    open_site(page, base, '#topic=Streams&view=flow')
    wait_until(page, 'return window.droughtMap.querySourceFeatures("gages").length > 0;', 20, 'streamgages')
    west = js(page, '''const m = window.droughtMap; const r = m.getCanvas().getBoundingClientRect();
      // Layout 1A (Dec 30): the left of the open area between the cards (the map runs on under the story card).
      const o = document.getElementById("map-open").getBoundingClientRect();
      const left = o.left - r.left; const top = o.top - r.top; const bottom = o.bottom - r.top;
      const f = m.querySourceFeatures("gages").filter((x) => { const p = m.project(x.geometry.coordinates);
        return p.x > left + 10 && p.x < left + 150 && p.y > top + 10 && p.y < bottom - 10; })[0];
      const p = m.project(f.geometry.coordinates); return { x: p.x + r.left, y: p.y + r.top };''')
    page.mouse.click(west['x'], west['y'])
    wait_until(page, 'return !!document.querySelector(".popup-title");', 10, 'the pop-up')
    c.check('round 4 item 6: a gage at the left of the map gets its pop-up docked on the right',
            js(page, 'return document.querySelector(".ui-top-left").classList.contains("dock-right");')
            and not js(page, POPUP_OVER.format(*[json.dumps(west)] * 4)))
    page.keyboard.press('Escape')
    popup_closed(page)


def test_site_search(c, page, base, out):
    """Round 4 items 8 and 9: search finds streamgages and wells too, grouped, and matches the start of words."""
    open_site(page, base, '#topic=Drought&view=dm')
    page.locator('body').click(position={'x': 150, 'y': 500})
    page.keyboard.press('/')
    c.check('round 4 item 8: search placeholder names counties, streamgages, wells and lakes',
            page.get_attribute('.search-input', 'placeholder') == 'Find a county, stream, well or lake')
    page.keyboard.type('hermann')
    wait_until(page, 'return document.querySelector(".search-list").innerText.includes("Missouri River at Hermann");',
               10, 'site results')
    listed = text_of(page, '.search-list').split('\n')
    c.check('round 4 item 8: "hermann" lists the streamgage under "Streamgages" (wells under "Wells")',
            listed[:2] == ['Streamgages', 'Missouri River at Hermann'] and (
                'Wells' not in listed or listed.index('Wells') > 1), listed)
    page.screenshot(path=f'{out}/19-search-hermann.png', clip={'x': 640, 'y': 110, 'width': 420, 'height': 220})
    page.keyboard.press('Escape')
    page.locator('body').click(position={'x': 150, 'y': 500})
    page.keyboard.press('/')
    page.keyboard.type('hinkson')
    wait_until(page, 'return document.querySelector(".search-list").innerText.includes("Hinkson Creek at Columbia");',
               10, 'site results')
    page.keyboard.press('Enter')
    wait_until(page, 'return !!document.querySelector(".popup .hydro-card")'
                     ' && !document.querySelector(".popup .hydro-plot.is-loading");', 40, 'the hydrographs')
    c.check('round 4 item 8: choosing a streamgage switches to Streams, opens its pop-up and selects its county',
            'topic=Streams&view=flow' in current_hash(page) and selected_fips(page) == BOONE
            and text_of(page, '.popup-title') == 'Hinkson Creek at Columbia', current_hash(page))
    c.check('round 4 item 8: the keyboard focus is in the site pop-up', js(page, 'return !!document.activeElement.closest(".popup");'))
    page.keyboard.press('Escape')
    popup_closed(page)
    page.locator('body').click(position={'x': 150, 'y': 500})
    page.keyboard.press('/')
    page.keyboard.type('cardwell alluvial')
    wait_until(page, 'return document.querySelector(".search-list").innerText.includes("Cardwell Alluvial Aquifer");',
               10, 'well results')
    page.keyboard.press('Enter')
    wait_until(page, 'return !!document.querySelector(".popup-title");', 10, 'the pop-up')
    c.check('round 4 item 8: choosing a well switches to the well-level view and opens its pop-up',
            'topic=Groundwater&view=wlvl' in current_hash(page)
            and text_of(page, '.popup-title') == 'Cardwell Alluvial Aquifer', current_hash(page))
    page.keyboard.press('Escape')
    popup_closed(page)
    for typed, lake, county in (('table rock', 'Table Rock Lake', '29213'), ('bull shoals', 'Bull Shoals Lake', '29213')):
        page.locator('body').click(position={'x': 150, 'y': 500})
        page.keyboard.press('/')
        page.keyboard.type(typed)
        wait_until(page, f'return document.querySelector(".search-list").innerText.includes("{lake}");', 10, 'lake results')
        page.keyboard.press('Enter')
        wait_until(page, 'return !!document.querySelector(".popup-title");', 10, 'the pop-up')
        c.check(f'choosing {lake} without a mouse switches to Reservoirs, opens its pop-up and moves the focus there',
                'topic=Streams&view=res' in current_hash(page) and text_of(page, '.popup-title') == lake
                and selected_fips(page) == county                    # Bull Shoals is in Arkansas: the county stays
                and js(page, 'return !!document.activeElement.closest(".popup");'), current_hash(page))
        page.keyboard.press('Escape')
        popup_closed(page)
    page.locator('body').click(position={'x': 150, 'y': 500})
    page.keyboard.press('/')
    page.keyboard.type('saint')
    listed = text_of(page, '.search-list').split('\n')
    counties = listed[1:listed.index('Streamgages')] if 'Streamgages' in listed else listed[1:]
    c.check('round 4 item 9: "saint" finds only the six St. and Ste. counties', sorted(counties) == [
        'St. Charles County', 'St. Clair County', 'St. Francois County', 'St. Louis City', 'St. Louis County',
        'Ste. Genevieve County'], counties)
    page.keyboard.press('Escape')


COLD_SHIFTS = '''window.__shifts = []; new PerformanceObserver((list) => list.getEntries().forEach((e) => {
  if (!e.hadRecentInput) window.__shifts.push(e.value); })).observe({ type: "layout-shift", buffered: true });'''


def test_smoothness_fixes(c, browser, base, out, errors):
    """Round 4 items 3, 4, 7 and 11: 200 ms cross-fade, flood lines drawn, no layout shift on a cold load, and no ruled
    strip above the first chart of the Expand window."""
    page = new_page(browser, DESKTOP, errors)
    page.add_init_script(COLD_SHIFTS)
    route_live(page)
    open_site(page, base, '#topic=Drought&view=dm')
    cls = js(page, 'return window.__shifts.reduce((a, b) => a + b, 0);')
    c.check('round 4 item 7: no layout shift while the page loads (CLS about 0)', cls < 0.005, cls)
    fade = js(page, 'return window.droughtMap.getPaintProperty("view-dm", "fill-opacity-transition");')
    c.check('round 4 item 3: the map views cross-fade over 200 ms', fade and fade.get('duration') == 200, fade)
    open_site(page, base, '#topic=Streams&view=flow')
    open_site_popup(page, 'gages', HERMANN)
    draw_all_cards(page)
    floods = js(page, '''const card = [...document.querySelectorAll(".popup .hydro-card")]
        .find((c) => c.querySelector(".hydro-title").textContent === "NWS river forecast (stage)");
      const chart = window.Chart.getChart(card.querySelector("canvas"));
      const y = chart.scales.y;
      return chart.options.plugins.floodLines.lines.filter((l) => l.value >= y.min && l.value <= y.max).map((l) => l.key);''')
    c.check('round 4 item 4: the Hermann stage chart draws the flood lines (at least the action stage)',
            'action' in floods, floods)
    scroll_to_card(page, 'NWS river forecast')
    time.sleep(0.3)
    page.screenshot(path=f'{out}/20-hermann-popup-flood-lines.png')
    page.click('.popup .hydro-expand')
    wait_until(page, 'return document.getElementById("hydro-window").open;', 10, 'the Expand window')
    strip = js(page, 'return getComputedStyle(document.querySelector("#hydro-window .hydro")).borderTopWidth;')
    c.check('round 4 item 11: no ruled strip above the first chart of the Expand window', strip == '0px', strip)
    page.context.close()


# ---------------------------------------------------------------------------------------------- main
def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--base', default='http://127.0.0.1:8765/', help='address of the served site')
    parser.add_argument('--out', default='ui-shots', help='folder for the screenshots')
    args = parser.parse_args()
    base = args.base if args.base.endswith('/') else args.base + '/'
    os.makedirs(args.out, exist_ok=True)
    c = Checks()
    errors = []
    with sync_playwright() as playwright:
        browser = launch(playwright)
        page = new_page(browser, DESKTOP, errors)
        route_live(page)
        open_site(page, base)
        meta = js(page, 'return fetch("data/meta.json").then((r) => r.json());')
        steps = [
            lambda: test_start(c, page, args.out),
            lambda: test_every_view(c, page, args.out, meta),
            lambda: test_county_click(c, page, base, args.out),
            lambda: test_hover(c, page),
            lambda: test_site_popup(c, page, base, args.out),
            lambda: test_search(c, page),
            lambda: test_keyboard_and_history(c, page, base),
            lambda: test_deep_link(c, page, base, args.out),
            lambda: test_playback(c, page, base, args.out),
            lambda: test_dock_chart(c, page, base, args.out),
            lambda: test_sources_and_csv(c, page, base, args.out),
            lambda: test_no_data_chart(c, page, base),
            lambda: test_all_panel_text(c, page),
            lambda: test_locate(c, browser, base, errors),
            lambda: test_phone(c, browser, base, args.out, errors),
            lambda: test_phone_short(c, browser, base, args.out, errors),
            lambda: test_labels(c, page, base),
            lambda: test_type_widths(c, page, base),
            lambda: test_opening_extent(c, page, base),
            lambda: test_missing_files(c, browser, base),
            lambda: test_search_spelling(c, page, base),
            lambda: test_focus(c, page, base),
            lambda: test_stale_tooltip(c, page, base),
            lambda: test_phone_popup(c, browser, base, args.out, errors),
            lambda: test_small_fixes(c, page, base),
            lambda: test_site_hover(c, page, base, args.out),
            lambda: test_gage_hydrographs(c, page, base, args.out),
            lambda: test_hermann_forecast(c, page, base, args.out),
            lambda: test_well_hydrographs(c, page, base, args.out),
            lambda: test_hydro_failures(c, browser, base, errors),
            lambda: test_no_camera_moves(c, page, base),
            lambda: test_phone_gage_popup(c, browser, base, args.out, errors),
            lambda: test_real_usgs(c, browser, base),
            lambda: test_cluster_pick(c, page, base, args.out),
            lambda: test_popup_docking(c, page, base, args.out),
            lambda: test_site_search(c, page, base, args.out),
            lambda: test_smoothness_fixes(c, browser, base, args.out, errors),
            # v2 page framework (tests/ui_v2.py, with the made-up data of tests/v2_fixture.py)
            *ui_v2.steps(sys.modules[__name__], c, browser, base, args.out, errors),
        ]
        for step in steps:
            try:
                step()
            except SiteSilent as silent:
                print(f'SKIP  {silent}')
            except Exception as error:  # a step that crashes counts as a failure; the others still run
                c.check(f'step ran without crashing ({getattr(error, "__class__").__name__})', False, str(error)[:300])
        browser.close()
    # The browser logs "Failed to load resource" for any failed answer. Answers from the live federal services (USGS,
    # NWS) can fail during a run (an outage upstream, seen with NWS on 2026-12-22); the page shows a sentence for that,
    # checked above, so those are reported as a warning. Any failure from the site's own files, other than the ones
    # the tests remove on purpose, and every other console error or page error still fails the test.
    # rail_lines.json is optional (the page asks for it and does without it), so its absence is not a failure either.
    deliberate = ('/data/meta.json', '/data/places.json', '/data/panels.json', '/data/legend.json',
                  '/data/counties.geojson', '/data/hydro/06910230.json', '/data/rail_lines.json')
    own_failures = [a for a in FAILED_ANSWERS if '://127.0.0.1' in a and not a.endswith(deliberate)]
    other_errors = [e for e in errors if 'Failed to load resource' not in e]
    c.check('no console errors or page errors', not other_errors and not own_failures,
            '\n'.join((other_errors + own_failures)[:10] + ['Failed answers during the test (deliberate ones included):']
                      + FAILED_ANSWERS[-20:]))
    if errors and not other_errors and not own_failures:
        print('SOFT WARN  a live federal service answered with an error during the test: '
              + '; '.join(a for a in FAILED_ANSWERS if '://127.0.0.1' not in a))
    print(f'\n{c.passed} passed, {len(c.failed)} failed')
    for name in c.failed:
        print(f'  failed: {name}')
    sys.exit(1 if c.failed else 0)


if __name__ == '__main__':
    main()
