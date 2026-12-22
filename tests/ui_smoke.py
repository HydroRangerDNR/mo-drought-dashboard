"""Smoke test of the Missouri Drought Dashboard website in a real browser (headless Chromium through Playwright).

It opens the site, clicks through every topic and map view, the county and site pop-ups, search, the keyboard
shortcuts, the Drought Monitor playback, "Use my location", the Sources window and its CSV download, a shared link
and the phone layout, and saves a screenshot of each step. The "regression checks" at the end keep each finding of the
independent checker's review (Dec 22) fixed: label order and set, type widths, the opening extent, missing data files,
search spelling, keyboard focus, the hover tooltip and the phone pop-up.

Usage (from the repository root, with the site served locally):
    python3 -m http.server 8765 --directory site &
    python3 tests/ui_smoke.py --base http://127.0.0.1:8765/ --out /tmp/ui-shots

Exit code 0 when every check passes, 1 otherwise. When the environment variable HTTPS_PROXY is set (as in the build
sandbox), map tiles are fetched through that proxy.
"""
import argparse
import json
import os
import re
import sys
import time
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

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


def new_page(browser, viewport, errors, **context_options):
    context = browser.new_context(ignore_https_errors=True, viewport=viewport, accept_downloads=True,
                                  **context_options)
    page = context.new_page()
    page.on('console', lambda m: errors.append(f'console {m.type}: {m.text}') if m.type == 'error' else None)
    page.on('pageerror', lambda e: errors.append(f'page error: {e}'))
    return page


def js(page, body):
    """Runs a function in the page. (Playwright's string predicates use eval, which the site's
    Content-Security-Policy blocks, so waits poll with this instead.)"""
    return page.evaluate(f'() => {{ {body} }}')


def wait_until(page, body, timeout=30, what='condition'):
    end = time.time() + timeout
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
            c.check(f'{topic} / {key}: map draws shapes or points', count > 0, f'{count} rendered')
            c.check(f'{topic} / {key}: legend shown', bool(legend) and legend != meta['no_data']['legend'])
            others = [k for k in ['gages', 'wells-level', 'wells-trend'] if k not in layers]
            c.check(f'{topic} / {key}: other site layers hidden', rendered_count(page, others) == 0)
            bad = bad_text(page)
            c.check(f'{topic} / {key}: no NaN, null, undefined or None on screen', not bad, bad)
    c.check('hash follows topic and view', 'topic=Outlook' in current_hash(page))


def test_county_click(c, page, base, out):
    open_site(page, base, '#topic=Drought&view=dm')
    click_lng_lat(page, county_center(page, BOONE))
    wait_map_idle(page)
    c.check('county click selects the county', selected_fips(page) == BOONE)
    c.check('county pop-up shows its name', text_of(page, '.popup-title') == 'Boone County')
    c.check('county pop-up shows the Drought Monitor date', 'U.S. Drought Monitor' in text_of(page, '.popup-body'))
    c.check('rail switches to the county', 'Boone County' in text_of(page, '#hero'))
    bad = bad_text(page)
    c.check('county panels: no NaN, null, undefined or None on screen', not bad, bad)
    c.check('Clear selection button shows', page.locator('.sel-tools').is_visible())
    c.check('the map flew to the county', js(page, 'return window.droughtMap.getZoom() > 6.4;'))
    c.check('mask fades the area outside the county',
            js(page, 'return window.droughtMap.getPaintProperty("mask", "fill-opacity") > 0;'))
    page.screenshot(path=f'{out}/03-boone-drought.png')
    click_lng_lat(page, county_center(page, BOONE))
    wait_map_idle(page)
    c.check('clicking the selected county again returns to statewide', selected_fips(page) == '29000')
    click_lng_lat(page, county_center(page, BOONE))
    wait_map_idle(page)
    page.click('.sel-tools [aria-label="Clear selection"]')
    wait_map_idle(page)
    c.check('Clear selection returns to statewide', selected_fips(page) == '29000')
    click_lng_lat(page, county_center(page, BOONE))
    wait_map_idle(page)
    # Zoomed in on Boone County no land outside Missouri is in view; zoom out first, then click a spot of the map
    # outside every county.
    page.click('[aria-label="Zoom out"]')
    page.click('[aria-label="Zoom out"]')
    wait_map_idle(page)
    spot = outside_point(page)
    c.check('a spot outside Missouri is in view', spot is not None)
    if spot:
        page.mouse.click(spot['x'], spot['y'])
        page.mouse.move(5, 5)
    wait_map_idle(page)
    c.check('a click outside Missouri returns to statewide', selected_fips(page) == '29000')
    c.check('pop-up closes on return to statewide', not page.locator('.popup').is_visible())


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
    c.check('Esc closes the pop-up first', not page.locator('.popup').is_visible() and selected_fips(page) == BOONE)
    page.keyboard.press('Escape')
    wait_map_idle(page)
    c.check('second Esc returns to statewide', selected_fips(page) == '29000')


def test_search(c, page):
    page.locator('body').click(position={'x': 150, 'y': 500})  # focus the page, not the map
    page.keyboard.press('/')
    c.check('"/" opens county search', page.locator('.search-input').is_visible()
            and js(page, 'return document.activeElement.classList.contains("search-input");'))
    page.keyboard.type('oon')
    c.check('search matches any part of the name', 'Boone County' in text_of(page, '.search-list'))
    page.keyboard.press('Enter')
    wait_map_idle(page)
    c.check('Enter selects and zooms to the county', selected_fips(page) == BOONE
            and text_of(page, '.popup-title') == 'Boone County')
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
    page.click('.playback [aria-label="Stop and show the current map"]')
    time.sleep(0.6)
    c.check('stopping returns to the current map', js(page, '''
      const m = window.droughtMap;
      return m.getLayoutProperty("playback", "visibility") === "none"
        && m.getPaintProperty("view-dm", "fill-opacity") > 0;'''))
    page.click('#view-pills .pill[data-key="soil"]')
    c.check('play control hidden in other views', not page.locator('.playback').is_visible())


def test_sources_and_csv(c, page, base, out):
    open_site(page, base, f'#topic=Streams&view=flow&county={BOONE}')
    page.click('#menu-btn')
    dialog = page.locator('#sources')
    c.check('menu opens the Sources window', dialog.is_visible() and text_of(page, '#sources-title') == 'Sources and data status')
    c.check('Sources window lists the sources', page.locator('#sources-body table tr').count() > 5)
    c.check('AI-use note in the footer', 'built with the help of AI' in text_of(page, '.sources-foot'))
    page.screenshot(path=f'{out}/07-sources.png')
    with page.expect_download() as info:
        page.click('#csv-link')
    path = os.path.join(out, info.value.suggested_filename)
    info.value.save_as(path)
    with open(path, encoding='utf-8') as f:
        lines = f.read().strip().splitlines()
    c.check('CSV download has a header and one row per week',
            lines[0].startswith('week,') and len(lines) > 20 and not BAD_WORDS.search('\n'.join(lines)),
            f'{len(lines)} lines')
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
    """A county with no streamgage chart shows the no-history sentence instead of empty axes."""
    county = js(page, '''
      return Promise.all([fetch("data/chart.json").then((r) => r.json()), fetch("data/places.json").then((r) => r.json())])
        .then(([chart, places]) => Object.keys(places).find((f) => f !== "29000" && !chart.Streams.places[f]) || null);''')
    if not county:
        print('note  every county has a streamgage chart; the empty-chart case was not tested')
        return
    open_site(page, base, f'#topic=Streams&view=flow&county={county}')
    c.check(f'county {county} without a streamgage chart shows the no-history sentence',
            js(page, 'return document.getElementById("chart").hidden;')
            and text_of(page, '#chart-empty') == 'No history to chart for this place and topic.')


def test_all_panel_text(c, page):
    """Every place's headline and takeaway and every place-and-view panel, read from the data files the page shows,
    with the same NaN / null / undefined / None rule as the screen check (without clicking all 115 counties)."""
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
      return Promise.all(['places', 'panels'].map((f) => fetch(`data/${f}.json`).then((r) => r.json())))
        .then(([places, panels]) => {
          Object.entries(places).forEach(([fips, p]) => { scan(`${fips} hero`, p.hero_html); scan(`${fips} take`, p.take_html); });
          Object.entries(panels).forEach(([fips, views]) => Object.entries(views).forEach(([view, p]) => {
            scan(`${fips} ${view} numbers`, p.nums_html);
            scan(`${fips} ${view} chart line`, p.chart_title_html);
          }));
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
    page.click('#topic-pills .pill[data-key="Outlook"]')
    c.check('phone: picking a topic works', text_of(page, '#topic-current') == 'Outlook')
    bad = bad_text(page)
    c.check('phone: no NaN, null, undefined or None on screen', not bad, bad)
    page.context.close()


# ---------------------------------------------------------------------------------------------- regression checks
# One check (or a few) per finding of the independent checker's review of Dec 22, so each fix stays fixed.

# County labels the Esri dashboard leaves out at the opening extent (Dec 9 screenshots): every other label must show.
ESRI_HIDDEN_LABELS = {'Cape Girardeau', 'Clinton', 'DeKalb', 'Gasconade', 'Montgomery', 'Pemiscot', 'Randolph',
                      'Scotland', 'St. Louis', 'Ste. Genevieve', 'Washington'}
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


HERO_WIDTH = '''const d = document.querySelector("#hero .hero-box > div > div:nth-child(2)");
                const r = document.createRange(); r.selectNodeContents(d); return r.getBoundingClientRect().width;'''
ROWS_OF = 'return new Set([...document.querySelectorAll("{}")].map((e) => Math.round(e.getBoundingClientRect().top))).size;'


def test_type_widths(c, page, base):
    """Fixes 4, 5 and 16: real font weights; widths as measured on the Dec 9 screenshots."""
    open_site(page, base, '#topic=Drought&view=dm')
    hero = js(page, HERO_WIDTH)
    c.check('fix 4: headline width close to the reference (242 px for "55% of Missouri in drought")',
            hero is not None and 225 <= hero <= 250, hero)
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
    for view in ('c610p', 'c814p'):
        open_site(page, base, f'#topic=Outlook&view={view}')
        rows = js(page, ROWS_OF.format('#legend td'))
        c.check(f'fix 16: {view} legend fits on one row, as in the Outlook screenshot', rows == 1, rows)


EDGES = '''const m = window.droughtMap; const r = m.getCanvas().getBoundingClientRect();
           const y = (lng, lat) => m.project([lng, lat]).y + r.top;
           const west = m.unproject([487.5 - r.left, 560 - r.top]);
           return { north: y(-93.115, 40.584), south: y(-93.115, 36.499), westLng: west.lng };'''


def test_opening_extent(c, page, base):
    """Fix 6: the opening map shows Missouri where the Esri dashboard did (1400 x 875, Dec 9 screenshots: along x 620
    (93.115 W) the outline's north edge at y 196 and south edge at y 657.5, the west edge at x 487.5 on row y 560; scale
    bar 98 px for 100 km)."""
    open_site(page, base, '#topic=Drought&view=dm')
    edges = js(page, EDGES)
    c.check('fix 6: Missouri north edge at y 196', abs(edges['north'] - 196) <= 2.5, edges)
    c.check('fix 6: Missouri south edge (36.5 N) at y 657.5', abs(edges['south'] - 657.5) <= 2.5, edges)
    c.check('fix 6: Missouri west edge (94.62 W) at x 487.5', abs(edges['westLng'] + 94.618) <= 0.03, edges)
    bar = js(page, 'const b = document.querySelector(".scale-bar"); return [b.textContent, b.getBoundingClientRect().width];')
    c.check('fix 6: scale bar "100 km", 98 px', bar[0] == '100 km' and abs(bar[1] - 98) <= 2, bar)


def test_missing_files(c, browser, base):
    """Fixes 2 and 7: one missing data file never blanks the page; without the county shapes the map says so and the
    keyboard still works."""
    panels = ['hero', 'take', 'nums', 'chart-title', 'chart-note', 'legend']
    no_data = {'places.json': ('#hero', 'No Drought Monitor statistics for this week yet. See Sources.'),
               'panels.json': ('#nums', 'No numbers for this place and view yet. See Sources.'),
               'legend.json': ('#legend', 'No legend for this view.')}
    for name in ('meta.json', 'places.json', 'panels.json', 'legend.json', 'counties.geojson'):
        errors = []
        page = new_page(browser, DESKTOP, errors)
        page.route(f'**/data/{name}', lambda route: route.fulfill(status=404, body='not found'))
        page.goto(base + '#topic=Streams&view=flow')
        wait_until(page, 'return document.documentElement.dataset.ready === "true";', 40, 'the page to start')
        blank = [p for p in panels if not text_of(page, f'#{p}')]
        pills = page.locator('#view-pills .pill').count()
        c.check(f'fix 2: missing {name}: no blank panel, buttons shown', not blank and pills == 1, (blank, pills))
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


def test_focus(c, page, base):
    """Fixes 9, 10 and 18: the keyboard focus never drops to the page itself, and its ring shows."""
    open_site(page, base, '#topic=Drought&view=dm')
    page.locator('body').click(position={'x': 150, 'y': 500})
    page.keyboard.press('/')
    page.keyboard.type('boone')
    page.keyboard.press('Enter')
    wait_map_idle(page)
    c.check('fix 9: after a search pick the focus is in the pop-up',
            js(page, 'return !!document.activeElement.closest(".popup");'))
    page.keyboard.press('Escape')
    c.check('fix 9: closing the pop-up gives the focus back to the search button',
            js(page, 'return document.activeElement.getAttribute("aria-label");') == 'Search')
    page.click('#menu-btn')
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
    page.focus('#topic-pills .pill[aria-checked=true]')
    page.keyboard.press('Shift+Tab')
    page.keyboard.press('Tab')
    page.keyboard.press('Tab')
    ring = js(page, FOCUS_RING)
    c.check('fix 18: the menu button focus ring is white and inside the navy button',
            ring[0] == 'menu-btn' and ring[1] == 'solid' and ring[2] == 'rgb(255, 255, 255)' and ring[3] < 0, ring)


def test_stale_tooltip(c, page, base):
    """Fix 11: the county tooltip goes away when a click starts a flight, even if the pointer does not move."""
    open_site(page, base, '#topic=Streams&view=flow')
    p = screen_point(page, county_center(page, BOONE))
    page.mouse.move(p['x'], p['y'])
    time.sleep(0.3)
    page.mouse.click(p['x'], p['y'])
    wait_map_idle(page)
    c.check('fix 11: tooltip hidden after a click and the flight that follows', not page.locator('.hover-tip').is_visible())


POPUP_OVER_BOONE = '''const m = window.droughtMap; const c = m.getCanvas().getBoundingClientRect();
  return fetch("data/counties.geojson").then((r) => r.json()).then((d) => {
    const b = d.features.find((f) => f.properties.fips === "29019").properties.bbox;
    const a = m.project([b[0], b[3]]); const z = m.project([b[2], b[1]]);
    const pop = document.querySelector(".popup").getBoundingClientRect();
    const w = Math.min(z.x + c.left, pop.right) - Math.max(a.x + c.left, pop.left);
    const h = Math.min(z.y + c.top, pop.bottom) - Math.max(a.y + c.top, pop.top);
    return w > 0 && h > 0 ? Math.round(w * h) : 0; });'''
PLAYBACK_FITS = '''const l = document.querySelector(".playback-label"); const r = l.getBoundingClientRect();
  const m = document.getElementById("map").getBoundingClientRect();
  return l.scrollWidth <= l.clientWidth + 1 && r.right <= m.right && /drought/.test(l.textContent);'''


def test_phone_popup(c, browser, base, out, errors):
    """Fixes 12 and 14 on a phone: the pop-up does not cover the selected county; the playback text is not cut off."""
    page = new_page(browser, PHONE, errors, has_touch=True, is_mobile=True)
    open_site(page, base, '#topic=Streams&view=flow')
    wait_until(page, 'return window.droughtMap.querySourceFeatures("gages").length > 0;', 20, 'streamgages')
    p = site_point(page, 'gages', 'Hinkson Creek at Columbia')
    page.touchscreen.tap(p['x'], p['y'])
    wait_map_idle(page)
    c.check('phone: tapping the Hinkson Creek gage selects Boone County', selected_fips(page) == BOONE)
    overlap = js(page, POPUP_OVER_BOONE)
    c.check('fix 12: phone: the pop-up does not cover the selected county', overlap == 0, overlap)
    page.screenshot(path=f'{out}/10-phone-boone-gage-popup.png')
    open_site(page, base, '#topic=Drought&view=dm')
    page.locator('.playback button').first.click()
    time.sleep(1.5)
    c.check('fix 14: phone: the playback week and share are shown in full', js(page, PLAYBACK_FITS))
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
    for name in os.listdir(os.path.join(SITE, 'js')):
        with open(os.path.join(SITE, 'js', name), encoding='utf-8') as f:
            code += f.read()
    unused = [w for w in ('currentView', 'isPopupOpen', 'isSearchOpen', 'fromAddress', 'options.force') if w in code]
    c.check('fix 19: unused exports and options removed', not unused, unused)
    with_maps = []
    for name in ('maplibre-gl/maplibre-gl.mjs', 'maplibre-gl/maplibre-gl-worker.mjs', 'chart.js/chart.umd.min.js'):
        with open(os.path.join(SITE, 'vendor', name), encoding='utf-8') as f:
            if 'sourceMappingURL' in f.read():
                with_maps.append(name)
    c.check('fix 19: no sourceMappingURL lines in the vendored files', not with_maps, with_maps)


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
            lambda: test_sources_and_csv(c, page, base, args.out),
            lambda: test_no_data_chart(c, page, base),
            lambda: test_all_panel_text(c, page),
            lambda: test_locate(c, browser, base, errors),
            lambda: test_phone(c, browser, base, args.out, errors),
            lambda: test_labels(c, page, base),
            lambda: test_type_widths(c, page, base),
            lambda: test_opening_extent(c, page, base),
            lambda: test_missing_files(c, browser, base),
            lambda: test_search_spelling(c, page, base),
            lambda: test_focus(c, page, base),
            lambda: test_stale_tooltip(c, page, base),
            lambda: test_phone_popup(c, browser, base, args.out, errors),
            lambda: test_small_fixes(c, page, base),
        ]
        for step in steps:
            try:
                step()
            except Exception as error:  # a step that crashes counts as a failure; the others still run
                c.check(f'step ran without crashing ({getattr(error, "__class__").__name__})', False, str(error)[:300])
        browser.close()
    c.check('no console errors or page errors', not errors, '\n'.join(errors[:10]))
    print(f'\n{c.passed} passed, {len(c.failed)} failed')
    for name in c.failed:
        print(f'  failed: {name}')
    sys.exit(1 if c.failed else 0)


if __name__ == '__main__':
    main()
