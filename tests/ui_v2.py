"""Browser checks of the v2 page framework, run by ui_smoke.py (which passes itself in as `u` for its helpers).

The new map view kinds, view charts and rail lines are checked with the made-up data of v2_fixture.py, served in
place of (or on top of) the real files by Playwright's request routing, so these checks run before the pipeline
writes the real files and keep running after.
"""
import http.server
import json
import os
import sys
import threading
import time
import urllib.request

import v2_fixture as fx

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
import stamp_sw  # noqa: E402  (tools/ is not a package)

PROBE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fixtures', 'v2', 'probe.js')

FILL_OPACITY = 0.85 * (210 / 255)
COLUMBIA = [-92.33, 38.95]       # the fixture's Columbia point (Boone County, a 12 pt circle)
BULL_SHOALS = [-92.57, 36.36]    # the fixture's point in Arkansas (no county)


def route_fixture(page):
    """Serves the fixture: meta.json, legend.json and chart.json are the real files with the fixture added; the views
    and rail_lines.json are the fixture's own."""
    def patched(patch):
        def handler(route):
            response = route.fetch()
            route.fulfill(status=200, content_type='application/json', body=json.dumps(patch(response.json())))
        return handler

    def fixed(content):
        return lambda route: route.fulfill(status=200, content_type='application/json', body=json.dumps(content))

    page.route('**/data/meta.json', patched(fx.patch_meta))
    page.route('**/data/legend.json', patched(fx.patch_legend))
    page.route('**/data/chart.json', patched(fx.patch_chart))
    page.route('**/data/rail_lines.json', fixed(fx.rail_lines()))
    page.route(f'**/data/views/{fx.POINTS_KEY}.geojson', fixed(fx.points()))
    page.route(f'**/data/views/{fx.COUNTIES_KEY}.json', fixed(fx.counties()))
    page.route(f'**/data/{fx.LONG_CHART_FILE}', fixed(fx.long_chart()))


def fixture_page(u, browser, errors, viewport=None, **options):
    # Service workers are blocked here: a page's request routing does not see the requests a service worker makes.
    page = u.new_page(browser, viewport or u.DESKTOP, errors, service_workers='block', **options)
    route_fixture(page)
    return page


def route_probe(page):
    """Serves the test feature modules in place of js/features/index.js: "probe" (every hook) and "broken" (throws as
    it loads, which must not stop the page or the probe)."""
    script = lambda body: (lambda route: route.fulfill(status=200, content_type='text/javascript', body=body))
    page.route('**/js/features/index.js', script("export const FEATURE_MODULES = ['broken', 'probe'];\n"))
    page.route('**/js/features/broken.js', script("throw new Error('deliberate: a broken feature module');\n"))
    with open(PROBE, encoding='utf-8') as f:
        page.route('**/js/features/probe.js', script(f.read()))


def probe(u, page):
    return u.js(page, 'return window.__probe ? JSON.parse(JSON.stringify(window.__probe)) : null;')


def wait_features(u, page):
    u.wait_until(page, 'return document.documentElement.dataset.features !== undefined;', 20, 'the feature modules')


def layer_state(u, page, layer):
    return u.js(page, f'''const m = window.droughtMap; const id = {json.dumps(layer)};
      if (!m.getLayer(id)) return null;
      const prop = m.getLayer(id).type === 'symbol' ? 'icon-opacity' : 'fill-opacity';
      return {{ visibility: m.getLayoutProperty(id, 'visibility'), opacity: m.getPaintProperty(id, prop) }};''')


def chart_facts(u, page):
    return u.js(page, '''const canvas = document.getElementById('chart'); const c = Chart.getChart(canvas);
      if (!c) return null;
      return { type: c.config.type, label: canvas.getAttribute('aria-label'),
               ticks: c.scales.x.ticks.map((t) => t.label), plugins: c.config.plugins.map((p) => p.id),
               points: c.data.datasets.reduce((n, d) => n + d.data.length, 0), width: c.chartArea.width };''')


def pick_view(u, page, key):
    page.click(f'#view-pills .pill[data-key="{key}"]')
    u.wait_map_idle(page)
    time.sleep(0.4)


# ---------------------------------------------------------------------------------------------- view kinds
def test_point_view(c, u, browser, base, out, errors):
    page = fixture_page(u, browser, errors)
    u.open_site(page, base, f'#topic=Drought&view={fx.POINTS_KEY}')
    time.sleep(0.5)
    c.check('v2: a points view has its button in the sidebar',
            page.locator(f'#view-pills .pill[data-key="{fx.POINTS_KEY}"]').count() == 1)
    drawn = u.rendered_count(page, [f'view-{fx.POINTS_KEY}'])
    c.check('v2: every fixture point is drawn (15)', drawn == 15, f'{drawn} drawn')
    c.check('v2: the points view legend comes from legend.json', 'Test points (fixture)' in u.text_of(page, '#legend'))
    page.screenshot(path=f'{out}/v2-points-view.png')

    start = u.camera(page)
    p = u.screen_point(page, COLUMBIA)
    page.mouse.move(p['x'] + 2, p['y'] + 1)
    time.sleep(0.4)
    tip = u.js(page, 'const t = document.querySelector(".hover-tip"); return t && !t.hidden ? t.innerText : "";')
    c.check('v2: hover on a point shows its name and hover_line', tip.startswith('Test point Columbia')
            and 'Test report · circle' in tip, repr(tip))
    page.mouse.click(p['x'] + 2, p['y'] + 1)
    time.sleep(0.5)
    popup = u.text_of(page, '.popup')
    c.check('v2: a point pop-up pages with its county ("1 of 2")', '1 of 2' in popup, popup[:80])
    c.check('v2: point pop-up has the name, the bold kind label, the lines and the link',
            'Test point Columbia' in popup and 'Reported Dec 10, 2026' in popup and 'Second line of test text' in popup
            and u.js(page, '''const b = document.querySelector('.popup-body b');
                               const a = document.querySelector('.popup-body a');
                               return !!b && b.textContent === 'Test report' && !!a
                                 && a.href === 'https://www.usgs.gov/' && a.textContent === 'Test link to usgs.gov';'''),
            popup[:200])
    c.check('v2: a click on a point with a county selects that county', u.selected_fips(page) == '29019')
    c.check('v2: the clicked point gets the cyan ring, sized to the symbol',
            u.js(page, '''const f = window.droughtMap.queryRenderedFeatures({ layers: ['site-highlight'] });
                          return f.length === 1 && f[0].properties.ring_radius > 9;'''))
    page.click('.popup [aria-label="Next feature"]')
    time.sleep(0.3)
    c.check('v2: page 2 of a point pop-up is its county', u.text_of(page, '.popup-title') == 'Boone County')
    page.screenshot(path=f'{out}/v2-point-popup.png')
    c.check('v2: clicks on points never move the map', u.camera(page) == start)
    # The rail lines (drought statements) are about drought as a whole: the Drought Monitor view shows them, a view about
    # one dataset does not (Dec 31, 2026).
    lines = 'const r = document.querySelector("#take .rail-lines"); return r ? r.innerText : "";'
    c.check('v2: rail lines are left out on a view about its own dataset', u.js(page, lines) == '')
    page.keyboard.press('Escape')
    pick_view(u, page, 'dm')
    c.check('v2: rail lines show under the takeaway for the selected place', u.js(page, lines) == 'Test rail line for Boone County.')
    pick_view(u, page, fx.POINTS_KEY)

    q = u.screen_point(page, BULL_SHOALS)
    page.mouse.click(q['x'], q['y'])
    time.sleep(0.5)
    popup = u.text_of(page, '.popup')
    c.check('v2: a point without a county shows alone and leaves the selection as it was',
            popup.startswith('Test point Bull Shoals') and 'of 2' not in popup and u.selected_fips(page) == '29019',
            popup[:80])
    page.keyboard.press('Escape')

    facts = chart_facts(u, page)
    c.check('v2: a view with its own chart (chart_view_data) draws it: a monthly line since 1895',
            facts and facts['type'] == 'line' and facts['label'] == 'Monthly chart: Test index, Jan 1895 to Nov 2026',
            json.dumps(facts)[:200])
    # Layout 1A (Dec 30): the chart is the full-width dock, so the labels can be every 5 years (decades on the narrow
    # Dashboards rail); either way they are whole, evenly spaced years.
    c.check('v2: a record since 1895 is labeled by whole years in 5- or 10-year steps on the date axis',
            facts and len(facts['ticks']) >= 4 and all(t.isdigit() and int(t) % 5 == 0 for t in facts['ticks']),
            json.dumps(facts and facts['ticks']))
    # Chart.js thins a line only when it has more points than the chart has room for (about 4 per pixel of width);
    # the full-width dock of layout 1A (Dec 30) has room for all 1,583, the narrow rail did not.
    c.check('v2: the long line is thinned to the chart width (when wider than it) and shaded periods are drawn',
            facts and (facts['points'] < 1583 or 1583 <= 4 * facts['width']) and 'periodMarks' in facts['plugins'],
            json.dumps(facts)[:200])
    timing = u.js(page, '''const canvas = document.getElementById('chart'); const old = Chart.getChart(canvas);
      const t0 = performance.now(); old.update('none'); return performance.now() - t0;''')
    c.check('v2: the 1,583-value chart redraws in under 100 ms', timing < 100, f'{timing:.1f} ms')
    page.context.close()


def test_counties_view(c, u, browser, base, out, errors):
    page = fixture_page(u, browser, errors)
    asked = []
    page.on('request', lambda request: asked.append(request.url))
    u.open_site(page, base, '#topic=Drought&view=dm')
    # The fixture views load in idle moments after the first map is drawn.
    ready = False
    end = time.time() + 45
    while time.time() < end and not ready:
        ready = u.js(page, f'''const m = window.droughtMap;
          return !!m.getLayer('view-{fx.POINTS_KEY}') && !!m.getLayer('view-{fx.COUNTIES_KEY}');''')
        time.sleep(0.3)
    c.check('v2: points and counties views are preloaded after the first map is drawn', ready)
    chart = chart_facts(u, page)
    c.check('v2: rail lines for statewide (two lines)',
            u.js(page, 'return document.querySelectorAll("#take .rail-lines > div").length;') == 2)
    pick_view(u, page, fx.COUNTIES_KEY)
    shown = layer_state(u, page, f'view-{fx.COUNTIES_KEY}')
    old = layer_state(u, page, 'view-dm')
    c.check('v2: a counties view fades in to the polygon views\' opacity and the old view fades out',
            shown and shown['visibility'] == 'visible' and abs(shown['opacity'] - FILL_OPACITY) < 1e-6
            and old and old['visibility'] == 'none' and old['opacity'] == 0, f'{shown} {old}')
    fills = u.js(page, f'''const m = window.droughtMap;
      const at = (fips) => {{
        const f = m.querySourceFeatures('counties').find((x) => x.properties.fips === fips);
        const p = m.project([f.properties.cx, f.properties.cy]);
        const hit = m.queryRenderedFeatures(p, {{ layers: ['view-{fx.COUNTIES_KEY}'] }});
        return hit.length ? hit[0].layer.paint['fill-color'] : null;
      }};
      const color = (c) => c ? [c.r, c.g, c.b].map((v) => Math.round(v * 255)).join(',') : null;
      return {{ boone: color(at('29019')), nullCounty: at('29007') }};''')
    expected = fx.CLASSES[fx.counties()['fips']['29019']][0]
    rgb = ','.join(str(int(expected[i:i + 2], 16)) for i in (1, 3, 5))
    c.check('v2: each county is filled with its class color, and a county with no class is not filled',
            fills['boone'] == rgb and fills['nullCounty'] is None, f'{fills} expected Boone {rgb}')
    c.check('v2: the counties view legend comes from legend.json',
            'Test counties (fixture)' in u.text_of(page, '#legend'))
    facts = chart_facts(u, page)
    c.check('v2: the counties view chart: yearly stacked bars',
            facts and facts['type'] == 'bar' and facts['label'].startswith('Yearly chart: Test moderate, Test high'),
            json.dumps(facts)[:200])
    page.screenshot(path=f'{out}/v2-counties-view.png')
    start = u.camera(page)
    boone = u.county_center(page, '29019')
    u.click_lng_lat(page, boone)
    time.sleep(0.4)
    c.check('v2: a county click on a counties view selects it without moving the map',
            u.selected_fips(page) == '29019' and u.camera(page) == start)
    page.keyboard.press('Escape')
    pick_view(u, page, 'dm')
    back = chart_facts(u, page)
    c.check('v2: back on a view without its own chart, the topic chart returns',
            back and chart and back['label'] == chart['label'] and back['type'] == 'bar', json.dumps(back)[:160])
    file_asked = any(url.endswith(fx.LONG_CHART_FILE) for url in asked)
    # The CSV follows the chart on screen.
    pick_view(u, page, fx.POINTS_KEY)
    u.wait_until(page, 'const c = Chart.getChart(document.getElementById("chart"));'
                       ' return !!c && c.config.type === "line";', 10, 'the chart from its own file')
    c.check('v2: a chart in a file of its own (meta.chart_files) is loaded only when its view is shown',
            not file_asked and any(url.endswith(fx.LONG_CHART_FILE) for url in asked))
    u.open_sources(page)
    with page.expect_download() as info:
        page.click('#csv-link')
    path = f'{out}/{info.value.suggested_filename}'
    info.value.save_as(path)
    with open(path, encoding='utf-8') as f:
        lines = f.read().strip().splitlines()
    c.check('v2: the CSV of a monthly view chart has a "month" column and one row per month',
            lines[0] == 'month,Test index' and len(lines) == 1584 and 'test-points' in path, f'{lines[0]} {len(lines)}')
    page.keyboard.press('Escape')
    page.context.close()


# ---------------------------------------------------------------------------------------------- pop-up cards
def test_lazy_cards(c, u, browser, base, out, errors):
    """A card draws its chart only once it is scrolled into view."""
    page = u.new_page(browser, u.DESKTOP, errors, service_workers='block')
    u.route_live(page)
    u.open_site(page, base, '#topic=Streams&view=flow')
    u.open_site_popup(page, 'gages', u.HERMANN)
    # The observer reports what is in view on the next frames: give the first card a moment to draw.
    u.wait_until(page, "return !!document.querySelector('.popup .hydro-card canvas');", 5, 'the first chart')
    state = u.js(page, '''const cards = [...document.querySelectorAll('.popup .hydro-card')];
      return cards.map((card) => [card.querySelector('.hydro-title').textContent, !!card.querySelector('canvas'),
                                  !!card.querySelector('.hydro-plot.is-pending')]);''')
    c.check('v2: pop-up cards in view draw at once, cards below the fold wait (lazy)',
            state and state[0][1] and state[-1][0] == 'NWS river forecast (stage)' and not state[-1][1] and state[-1][2],
            json.dumps(state))
    u.scroll_to_card(page, 'NWS river forecast')
    drawn = False
    end = time.time() + 5
    while time.time() < end and not drawn:
        drawn = u.js(page, '''const card = [...document.querySelectorAll('.popup .hydro-card')].pop();
          return !!card.querySelector('canvas') && !!Chart.getChart(card.querySelector('canvas'));''')
        time.sleep(0.1)
    c.check('v2: a waiting card draws its chart once scrolled into view', drawn)
    page.keyboard.press('Escape')
    page.context.close()


# ---------------------------------------------------------------------------------------------- feature modules
def test_feature_modules(c, u, browser, base, out, errors):
    page = fixture_page(u, browser, errors)
    route_probe(page)
    u.route_live(page)
    u.open_site(page, base, '#topic=Streams&view=flow')
    wait_features(u, page)
    seen = probe(u, page)
    c.check('v2 modules: a module that throws while loading is skipped; the others start',
            u.js(page, 'return document.documentElement.dataset.features;') == 'probe' and seen and seen['setup'] == 1)
    c.check('v2 modules: setup(ctx) gets the map, state, data, popup, charts and addMapControl',
            seen['hasMap'] and all(k in seen['ctxKeys'] for k in
                                   ('map', 'meta', 'state', 'data', 'popup', 'charts', 'addMapControl', 'active', 'name'))
            and seen['startState'] == {'topic': 'Streams', 'view': 'flow', 'county': '29000'}, json.dumps(seen)[:300])
    control = page.locator('.ui-top-right button[aria-label="Probe control"]')
    c.check('v2 modules: mapControls(ctx) adds a button to the map\'s top-right tool group', control.count() == 1)
    control.click()
    c.check('v2 modules: the control button calls its onClick', probe(u, page)['clicked'] == 1)

    # popupCards on a streamgage: the probe's cards go under the hydrographs.
    u.open_site_popup(page, 'gages', u.HINKSON)
    u.wait_until(page, "return [...document.querySelectorAll('.popup .hydro-title')]"
                       ".some((t) => t.textContent === 'Probe chart');", 10, 'the probe cards')
    titles = [card['title'] for card in u.cards(page)]
    c.check('v2 modules: popupCards(feature) cards follow the hydrographs in a streamgage pop-up',
            titles[-3:] == ['Probe chart', 'Probe message', 'Probe failure'] and titles[0] == 'Streamflow, last 7 days',
            titles)
    found = {card['title']: card for card in u.cards(page)}
    seen = probe(u, page)
    c.check('v2 modules: a card chart is a Chart.js chart from ctx.charts.timeSeriesChart, made only when in view',
            found['Probe chart']['datasets'] == ['Probe'] and seen['chartCalls'] == 1, json.dumps(found['Probe chart']))
    c.check('v2 modules: a message card shows its sentence, a failing card says it could not be drawn',
            'Probe sentence.' in found['Probe message']['text']
            and 'This chart could not be drawn right now. Try again later.' in found['Probe failure']['text'])
    c.check('v2 modules: popupCards gets { kind, view, properties, lngLat }', seen['cards'][0] == ['gage', 'flow', True],
            json.dumps(seen['cards']))
    page.keyboard.press('Escape')
    u.popup_closed(page)

    # A point of the module's own view: wide pop-up with the cards; onView calls with ctx.active.
    page.click('#topic-pills .pill[data-key="Drought"]')
    u.wait_map_idle(page)
    pick_view(u, page, fx.POINTS_KEY)
    p = u.screen_point(page, COLUMBIA)
    page.mouse.click(p['x'] + 2, p['y'] + 1)
    u.wait_until(page, "return [...document.querySelectorAll('.popup .hydro-title')]"
                       ".some((t) => t.textContent === 'Probe chart');", 10, 'the probe cards on a point')
    width = u.js(page, 'return document.querySelector(".popup").getBoundingClientRect().width;')
    c.check('v2 modules: a point of the module\'s view gets the cards in a wide pop-up', width >= 300, width)
    page.screenshot(path=f'{out}/v2-module-point-popup.png')
    page.keyboard.press('Escape')
    pick_view(u, page, 'dm')
    seen = probe(u, page)
    c.check('v2 modules: onView(viewKey, ctx) runs when the module\'s view is shown (active) and hidden (not active)',
            seen['views'] == [[fx.POINTS_KEY, True], [fx.POINTS_KEY, False]], json.dumps(seen['views']))
    c.check('v2 modules: ctx.state.subscribe hears every change, with the county as "county"',
            seen['lastState']['view'] == 'dm' and seen['lastChanged']['view'] is True and 'county' in seen['lastState'],
            json.dumps(seen.get('lastState')))
    page.context.close()


# ---------------------------------------------------------------------------------------------- header menu
MENU_ITEMS = 'return [...document.querySelectorAll("#header-menu [role=menuitem]")].map((i) => i.textContent);'
FOCUSED = 'const el = document.activeElement; return el ? (el.textContent.trim() || el.id) : "";'


def menu_open(u, page):
    return u.js(page, 'return !document.getElementById("header-menu").hidden;')


def test_header_menu(c, u, browser, base, out, errors):
    page = fixture_page(u, browser, errors, permissions=['clipboard-read', 'clipboard-write'])
    route_probe(page)
    u.open_site(page, base, f'#topic=Drought&view=dm&county={u.BOONE}')
    wait_features(u, page)
    page.click('#menu-btn')
    items = u.js(page, MENU_ITEMS)
    c.check('v2 menu: the menu button opens the menu (aria-expanded) with Sources, Copy link and module items',
            menu_open(u, page) and page.get_attribute('#menu-btn', 'aria-expanded') == 'true'
            and items == ['Sources and data status', 'Copy link to this view', 'Probe item'], items)
    c.check('v2 menu: "Install app" is not listed while the browser offers no install', 'Install app' not in items)
    page.screenshot(path=f'{out}/v2-menu.png')
    c.check('v2 menu: the focus goes to the first item', u.js(page, FOCUSED) == 'Sources and data status')
    keys = []
    for key in ('ArrowDown', 'ArrowDown', 'ArrowDown', 'ArrowUp', 'End', 'Home'):
        page.keyboard.press(key)
        keys.append(u.js(page, FOCUSED))
    c.check('v2 menu: Up and Down Arrow move and wrap, Home and End jump',
            keys == ['Copy link to this view', 'Probe item', 'Sources and data status', 'Probe item', 'Probe item',
                     'Sources and data status'], keys)
    page.keyboard.press('Escape')
    c.check('v2 menu: Esc closes only the menu, gives the focus back to the button and keeps the county',
            not menu_open(u, page) and u.js(page, FOCUSED) == 'menu-btn' and u.selected_fips(page) == u.BOONE)
    page.keyboard.press('Enter')
    c.check('v2 menu: Enter on the button opens the menu on its first item',
            menu_open(u, page) and u.js(page, FOCUSED) == 'Sources and data status')
    page.keyboard.press('ArrowDown')
    page.keyboard.press('Enter')
    toast = page.locator('#menu-toast')
    toast.wait_for(state='visible', timeout=3000)
    copied = u.js(page, 'return navigator.clipboard.readText();')
    c.check('v2 menu: "Copy link to this view" copies the address of the view and says "Link copied"',
            toast.inner_text() == 'Link copied' and copied == u.js(page, 'return location.href;')
            and f'county={u.BOONE}' in copied and 'view=dm' in copied, copied)
    page.screenshot(path=f'{out}/v2-menu-link-copied.png')
    c.check('v2 menu: the menu closes after an item is chosen', not menu_open(u, page))
    page.click('#menu-btn')
    page.locator('#header-menu [role=menuitem]', has_text='Probe item').click()
    page.wait_for_selector('.popup.is-open')
    popup = u.text_of(page, '.popup')
    c.check('v2 menu: a module\'s menu item runs (it opens a pop-up page through ctx.popup.open)',
            'Probe page' in popup and 'Probe content' in popup and 'Probe card text.' in popup, popup[:120])
    page.keyboard.press('Escape')
    u.popup_closed(page)
    page.click('#menu-btn')
    page.mouse.click(700, 500)
    c.check('v2 menu: a click elsewhere closes the menu', not menu_open(u, page))
    page.click('#menu-btn')
    page.keyboard.press('Tab')
    c.check('v2 menu: Tab closes the menu', not menu_open(u, page))
    # The browser's install offer (Chrome fires beforeinstallprompt once the site can be installed), imitated here.
    u.js(page, '''const offer = new Event('beforeinstallprompt', { cancelable: true });
      offer.prompt = () => { window.__installPrompted = true; return Promise.resolve(); };
      window.dispatchEvent(offer); return true;''')
    page.click('#menu-btn')
    listed = 'Install app' in u.js(page, MENU_ITEMS)
    page.locator('#header-menu [role=menuitem]', has_text='Install app').click()
    page.click('#menu-btn')
    gone = 'Install app' not in u.js(page, MENU_ITEMS)
    page.keyboard.press('Escape')
    c.check('v2 menu: "Install app" shows when the browser offers it, opens the browser\'s install prompt, then goes',
            listed and u.js(page, 'return window.__installPrompted === true;') and gone)
    page.context.close()


# ---------------------------------------------------------------------------------------------- installable app
class SiteProxy:
    """A small local server in front of the site under test, so the test can play a new deployment: once `changed`
    is set, sw.js comes back one comment longer, as a new version of the site would. (A page's request routing cannot
    reach the browser's own update check of the service worker.) Its address is http://127.0.0.1:<port>/, which
    browsers treat as secure, so the service worker runs there."""

    def __init__(self, base):
        self.base = base
        self.changed = False
        proxy = self
        # The site under test may be on this computer; never send those requests through the sandbox proxy.
        local = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        opener = local if '127.0.0.1' in base or 'localhost' in base else urllib.request.build_opener()

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_HEAD(self):  # noqa: N802 (the page checks the connection with HEAD requests)
                self.do_GET(head=True)

            def do_GET(self, head=False):  # noqa: N802 (the name http.server calls)
                path = self.path.split('?')[0].lstrip('/')
                try:
                    with opener.open(urllib.request.Request(proxy.base + path, method='HEAD' if head else 'GET'),
                                     timeout=30) as answer:
                        status, body = answer.status, answer.read()
                        kind = answer.headers.get('Content-Type', 'application/octet-stream')
                except urllib.error.HTTPError as error:
                    status, body, kind = error.code, b'', 'text/plain'
                if path == 'sw.js' and proxy.changed:
                    body += b'\n// a new version of the site (test)\n'
                self.send_response(status)
                self.send_header('Content-Type', kind)
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Cache-Control', 'no-cache')
                self.end_headers()
                if not head:
                    self.wfile.write(body)

            def log_message(self, *args):
                pass

        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.url = f'http://127.0.0.1:{self.server.server_address[1]}/'
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()


def wait_ready(u, page):
    u.wait_until(page, 'return document.documentElement.dataset.ready === "true";', 40, 'the page to start')


def test_installable_app(c, u, browser, base, out, errors):
    proxy = SiteProxy(base)
    site = proxy.url
    page = u.new_page(browser, u.DESKTOP, errors, service_workers='allow')
    try:
        u.open_site(page, site)
        u.wait_until(page, 'return !!navigator.serviceWorker.controller;', 30, 'the service worker')
        cdp = page.context.new_cdp_session(page)
        manifest = cdp.send('Page.getAppManifest')
        installable = cdp.send('Page.getInstallabilityErrors')
        data = json.loads(manifest.get('data') or '{}')
        c.check('v2 app: the browser reads the manifest without errors and finds no reason it cannot be installed',
                manifest.get('errors') == [] and installable.get('installabilityErrors') == [],
                json.dumps([manifest.get('errors'), installable])[:300])
        sizes = {(i.get('sizes'), i.get('purpose')) for i in data.get('icons', [])}
        c.check('v2 app: manifest: name, short name, start_url and scope "./", standalone, navy theme, 192/512/maskable',
                data.get('name') == 'Missouri Drought Dashboard' and data.get('short_name') == 'MO Drought'
                and data.get('start_url') == './' and data.get('scope') == './' and data.get('display') == 'standalone'
                and data.get('theme_color') == '#1E3A62'
                and {('192x192', 'any'), ('512x512', 'any'), ('512x512', 'maskable')} <= sizes, json.dumps(data)[:300])
        icons = u.js(page, '''return Promise.all(['icons/icon-192.png', 'icons/icon-512.png', 'icons/maskable-512.png',
            'icons/apple-touch-icon.png'].map(async (src) => { const img = new Image(); img.src = src; await img.decode();
            return img.naturalWidth; }));''')
        c.check('v2 app: the icons load at their sizes (192, 512, 512 maskable, 180 apple-touch-icon)',
                icons == [192, 512, 512, 180], icons)
        served = u.js(page, 'return fetch("sw.js").then((r) => r.text());')
        if os.path.isdir(u.SITE):
            c.check('v2 app: sw.js lists the current app shell and its version (python3 tools/stamp_sw.py)',
                    stamp_sw.block(os.path.normpath(u.SITE)) in served)
        version = served.split("const VERSION = '")[1].split("'")[0]
        stored = u.js(page, '''return caches.keys().then(async (names) => {
            const data = names.includes('data') ? (await (await caches.open('data')).keys()).map((r) => r.url) : [];
            return { names, data: data.map((url) => url.split('/data/')[1]) }; });''')
        c.check('v2 app: the app shell is stored under its version, and the start data and map views are stored',
                f'shell-{version}' in stored['names'] and all(f in stored['data'] for f in
                                                           ('meta.json', 'counties.geojson', 'outline.geojson',
                                                            'gages.geojson', 'views/dm.geojson')),
                json.dumps(stored)[:300])
        # Round 4 item 5: the feature modules' data is stored after one visit too (Compare weeks stay on demand).
        lakes = u.js(page, '''return fetch("data/views/res.geojson").then((r) => r.json())
          .then((d) => d.features.map((f) => `reservoirs/${f.properties.id}.json`));''')
        meta_files = u.js(page, 'return fetch("data/meta.json").then((r) => r.json()).then((m) => m.chart_files || {});')
        charts = list(meta_files.values())
        wanted = ['dcast/sites.json', 'compare/index.json', 'reservoirs/mo_river_system.json'] + charts + lakes
        missing = [f for f in wanted if f not in stored['data']]
        c.check(f'v2 app: round 4: the Drought forecast, Compare list, charts and {len(lakes)} lake records are stored '
                'after one visit', not missing and len(lakes) >= 13 and charts, missing)
        # Dec 31, 2026: and the data of every view's own chart (meta.dock_files) and the map's hover words.
        dock = u.js(page, 'return fetch("data/meta.json").then((r) => r.json()).then((m) => m.dock_files || []);')
        missing = [f for f in ['hover.json'] + dock if f not in stored['data']]
        c.check(f'v2 app: the {len(dock)} files of the views\' charts and the hover words are stored after one visit',
                dock and not missing, missing[:5])
        # A streamgage record opened while online is kept for offline use.
        u.js(page, f'return fetch("data/hydro/{u.HINKSON}.json").then((r) => r.ok);')

        # A new version of the site: the open page offers to reload.
        proxy.changed = True
        u.js(page, 'window.__oldPage = true; navigator.serviceWorker.getRegistration().then((r) => r.update()); return 1;')
        u.wait_until(page, 'return !document.getElementById("update-prompt").hidden;', 30, 'the update prompt')
        c.check('v2 app: after a new deployment the page shows "Updated. Reload"',
                u.text_of(page, '#update-prompt').replace('\n', ' ') == 'Updated. Reload')
        page.screenshot(path=f'{out}/v2-update-prompt.png')
        page.click('#update-reload')
        end = time.time() + 30
        reloaded = False
        while time.time() < end and not reloaded:
            try:
                reloaded = u.js(page, 'return !window.__oldPage && document.documentElement.dataset.ready === "true";')
            except Exception:  # the page is reloading right now
                pass
            time.sleep(0.2)
        state = u.js(page, '''return navigator.serviceWorker.getRegistration().then((r) => ({
          active: r.active && r.active.state, waiting: r.waiting && r.waiting.state, old: !!window.__oldPage,
          ready: document.documentElement.dataset.ready,
          prompt: !document.getElementById("update-prompt").hidden }));''')
        c.check('v2 app: "Reload" switches to the new version and reloads the page',
                reloaded and u.js(page, 'return document.getElementById("update-prompt").hidden;'), state)
        u.wait_map_idle(page)

        # One lake record that is not on this device (as if it were new since the visit): offline it needs a connection.
        u.js(page, '''return caches.open("data").then((c) => c.delete(new URL("data/reservoirs/truman.json",
          location.href).href));''')
        # Offline: the page opens from storage, with the notice, the map and its colors (no background tiles).
        page.context.set_offline(True)
        page.reload()
        wait_ready(u, page)
        u.wait_until(page, 'return window.droughtMap && window.droughtMap.loaded();', 30, 'the map')
        time.sleep(1.5)
        meta = u.js(page, 'return fetch("data/meta.json").then((r) => r.json());')
        when = meta['subtitle'].replace('Data refreshed', '').strip()
        notice = u.js(page, 'const b = document.getElementById("offline-banner"); return b.hidden ? "" : b.textContent;')
        c.check('v2 app: offline, the page opens with "You\'re offline. Showing data from <date>."',
                notice == f"You're offline. Showing data from {when}.", notice)
        drawn = {name: u.rendered_count(page, [name]) for name in ('counties-fill', 'outline', 'view-dm')}
        c.check('v2 app: offline, the map draws the counties, the state outline and the view colors',
                drawn['counties-fill'] > 100 and drawn['outline'] > 0 and (drawn['view-dm'] > 0 or u.nothing_to_draw(page, 'dm')), drawn)
        c.check('v2 app: offline, the panels have their text', 'Missouri' in u.text_of(page, '#hero'))
        page.screenshot(path=f'{out}/v2-offline.png')
        page.click('#topic-pills .pill[data-key="Streams"]')
        u.wait_until(page, 'return window.droughtMap.querySourceFeatures("gages").length > 0;', 20, 'streamgages')
        u.wait_map_idle(page)
        u.open_site_popup(page, 'gages', u.HINKSON)
        found = u.cards(page)
        live = [card for card in found if card['title'].endswith('last 7 days')]
        daily = next((card for card in found if card['title'].startswith('Daily streamflow')), None)
        c.check('v2 app: offline, the streamgages draw and the live cards say "Needs a connection."',
                live and all('Needs a connection.' in card['text'] for card in live), [x['text'][:80] for x in live])
        c.check('v2 app: offline, a record opened before draws from storage',
                daily is not None and daily['datasets'] and daily['datasets'][0] == 'Daily flow', daily)
        page.screenshot(path=f'{out}/v2-offline-gage-popup.png')
        page.keyboard.press('Escape')
        u.popup_closed(page)
        # Round 4 item 5: offline after one visit: the Drought forecast slider, the Compare button, the How rare chart.
        u.js(page, 'location.hash = "#topic=Streams&view=dcast"; return 1;')
        u.wait_until(page, 'const w = document.querySelector(".dcast-week"); return !!w && !w.hidden;', 15,
                     'the week slider')
        c.check('v2 app: round 4: offline, the Drought forecast view has its week slider', True)
        u.js(page, 'location.hash = "#topic=Drought&view=dm"; return 1;')
        # The Compare button is a labeled "Compare" button (in the chart dock's row since the 1A layout).
        u.wait_until(page, 'const b = document.querySelector(".compare-button");'
                           ' return !!b && b.textContent.trim() === "Compare";', 15, 'the Compare button')
        c.check('v2 app: round 4: offline, the Compare button is there', True)
        u.js(page, 'location.hash = "#topic=Drought&view=rare"; return 1;')
        u.wait_until(page, 'return document.documentElement.dataset.view === "rare"'
                           ' && !!Chart.getChart(document.getElementById("chart"));', 15, 'the How rare chart')
        c.check('v2 app: round 4: offline, the How rare is this chart draws', True)
        u.js(page, 'location.hash = "#topic=Streams&view=res"; return 1;')
        u.wait_until(page, 'return window.droughtMap.queryRenderedFeatures({ layers: ["view-res"] }).length > 0;', 20,
                     'the lakes')
        truman = u.js(page, '''return fetch("data/views/res.geojson").then((r) => r.json())
          .then((d) => d.features.find((f) => f.properties.id === "truman").geometry.coordinates);''')
        p = u.screen_point(page, truman)
        page.mouse.click(p['x'], p['y'])
        u.wait_until(page, 'return [...document.querySelectorAll(".popup .hydro-card")].some((c) => '
                           'c.innerText.includes("Needs a connection."));', 15, 'the lake card')
        c.check('v2 app: round 4: offline, a lake record not stored says "Needs a connection." (not "No daily record")',
                'No daily record' not in u.text_of(page, '.popup'))
        page.keyboard.press('Escape')
        page.context.set_offline(False)
        # (The page checks the network again every 10 seconds while it is failing.)
        u.wait_until(page, 'return document.getElementById("offline-banner").hidden;', 25, 'the notice to go')
        c.check('v2 app: back online, the notice goes away', True)
    finally:
        page.context.close()
        proxy.close()


# ---------------------------------------------------------------------------------------------- framework additions
def test_stacked_points(c, u, browser, base, out, errors):
    """Points stacked on one spot all page in the pop-up, newest first, then the county."""
    page = fixture_page(u, browser, errors)
    u.open_site(page, base, f'#topic=Drought&view={fx.POINTS_KEY}')
    start = u.camera(page)
    p = u.screen_point(page, fx.HARTSBURG)
    page.mouse.click(p['x'], p['y'])
    time.sleep(0.5)
    count = u.text_of(page, '.popup-count')
    titles = []
    for _ in range(4):
        titles.append(u.text_of(page, '.popup-title'))
        page.click('.popup [aria-label="Next feature"]')
        time.sleep(0.15)
    c.check('v2: stacked points: a click pages through every point at the spot, newest first, then the county',
            count == '1 of 4' and titles == ['Test station Hartsburg, week 3', 'Test station Hartsburg, week 2',
                                             'Test station Hartsburg, week 1', 'Boone County'], [count, titles])
    c.check('v2: stacked points: the map does not move', u.camera(page) == start)
    page.screenshot(path=f'{out}/v2-stacked-points.png')
    page.keyboard.press('Escape')
    page.context.close()


def test_module_context(c, u, browser, base, out, errors):
    """The parts of ctx that the feature agents asked for."""
    page = fixture_page(u, browser, errors)
    route_probe(page)
    u.open_site(page, base, f'#topic=Drought&view={fx.POINTS_KEY}')
    wait_features(u, page)
    c.check('v2 ctx: loadJSON(path) and currentView()',
            u.js(page, '''const ctx = window.__probeCtx;
              return ctx.loadJSON('meta.json').then((m) => !!m.view_buttons && ctx.currentView() === 'fx_points');'''))
    u.js(page, "window.__probeCtx.setPointColors('fx_points', { 'fx-1': '#00AA00' }); return 1;")
    time.sleep(0.5)
    recolored = u.js(page, '''const f = window.droughtMap.queryRenderedFeatures({ layers: ['view-fx_points'] })
      .find((x) => x.properties.id === 'fx-1'); return f ? [f.properties.color, f.properties.symbol_image] : null;''')
    c.check('v2 ctx: setPointColors recolors a point in place',
            recolored == ['#00AA00', 'pt:circle:#00AA00:12'], recolored)
    u.js(page, '''window.__probeCtx.setHoverText(({ kind, properties }) =>
      (kind === 'county' ? { title: `Only ${properties.county_name}`, line: '' } : null)); return 1;''')
    boone = u.screen_point(page, u.county_center(page, u.BOONE))
    page.mouse.move(boone['x'] - 25, boone['y'] + 25)
    time.sleep(0.3)
    tip = u.js(page, 'const t = document.querySelector(".hover-tip"); return t.hidden ? "" : t.innerText.trim();')
    u.js(page, 'window.__probeCtx.setHoverText(null); return 1;')
    page.mouse.move(boone['x'] - 26, boone['y'] + 26)
    time.sleep(0.3)
    back = u.js(page, 'const t = document.querySelector(".hover-tip"); return t.hidden ? "" : t.innerText.trim();')
    name = back.split('\n')[0]
    c.check('v2 ctx: setHoverText owns the tooltip text, and null gives it back',
            name.endswith('County') and tip == f'Only {name}' and back != tip, [tip, back])
    second = u.js(page, '''const box = document.createElement('div');
      box.style.cssText = 'position:fixed;left:0;top:0;width:300px;height:200px;';
      document.body.append(box);
      return window.__probeCtx.createMap(box).then((m) => {
        const same = JSON.stringify(m.getStyle().layers.map((l) => l.id))
          === JSON.stringify(window.__probeCtx.buildMapStyle().layers.map((l) => l.id));
        const images = m.hasImage('label:29019');
        m.remove(); box.remove();
        return same && images;
      });''')
    c.check('v2 ctx: buildMapStyle() and createMap() make a second map with the page map\'s layers and labels', second)
    # Taking over the map: the playback and a module end each other.
    pick_view(u, page, 'dm')
    page.click('.playback button[aria-label^="Play"]')
    time.sleep(0.3)
    held = u.js(page, 'return window.__probeCtx.exclusive.holder();')
    u.js(page, 'window.__probeCtx.exclusive.claim(() => { window.__probeStopped = (window.__probeStopped || 0) + 1; });'
               ' return 1;')
    stopped = u.js(page, 'return !document.querySelector(".playback").classList.contains("playing");')
    now = u.js(page, 'return window.__probeCtx.exclusive.holder();')
    page.click('.playback button[aria-label^="Play"]')
    time.sleep(0.3)
    c.check('v2 ctx: exclusive map mode: a module\'s claim stops the playback, and playing again stops the module',
            held == 'playback' and stopped and now == 'probe'
            and u.js(page, 'return window.__probeStopped === 1'
                           ' && window.__probeCtx.exclusive.holder() === "playback";'),
            [held, stopped, now])
    page.keyboard.press('Escape')
    page.context.close()


def test_diamond(c, u, browser, base, out, errors):
    """Point shape "diamond" draws as a diamond with the navy outline (as reservoir points will): read from the symbol
    image the map draws (the fixture's Springfield point, a 12 pt diamond in #FCD37F)."""
    page = fixture_page(u, browser, errors)
    u.open_site(page, base, f'#topic=Drought&view={fx.POINTS_KEY}')
    found = u.js(page, '''const image = window.droughtMap.getImage('pt:diamond:#FCD37F:12');
      if (!image) return null;
      const d = image.data; const w = d.width; const h = d.height;
      const px = (x, y) => Array.from(d.data.slice((y * w + x) * 4, (y * w + x) * 4 + 4));
      const top = [...Array(Math.floor(h / 2)).keys()].map((y) => px(Math.floor(w / 2), y)).find((p) => p[3] > 200);
      return { w, h, corner: px(1, 1), center: px(Math.floor(w / 2), Math.floor(h / 2)), top };''')
    navy = lambda p: p and p[2] > p[0] + 20 and p[0] < 90  # noqa: E731
    c.check('v2: a "diamond" point is a diamond: empty corners, filled center, navy outline at the tip',
            found and found['corner'][3] == 0 and found['center'][:3] == [252, 211, 127] and found['center'][3] == 255
            and navy(found['top']), json.dumps(found))
    page.context.close()


# ---------------------------------------------------------------------------------------------- phone bottom sheet
# A gage in the lower part of the phone's map (under where the sheet will be), and one in the upper part, as
# { name, lngLat, x, y } in page pixels. Layout 1A (Dec 30): the map runs under the phone's top and bottom cards, so
# both are taken from the open area between them (#map-open), where a tap reaches the map.
GAGE_AT = '''const m = window.droughtMap; const r = m.getCanvas().getBoundingClientRect();
  const o = document.getElementById('map-open').getBoundingClientRect();
  const sheetTop = r.height * 0.55; // the sheet covers at most the bottom 45% of the map
  const all = m.queryRenderedFeatures({ layers: ['gages'] }).map((f) => {
    const p = m.project(f.geometry.coordinates);
    return { name: f.properties.site_name, lngLat: f.geometry.coordinates, x: r.left + p.x, y: r.top + p.y, my: p.y };
  }).filter((g) => g.x > r.left + 70 && g.x < r.right - 70);
  // (clear of the "Numbers" button at the bottom left of the open area)
  const low = all.filter((g) => g.my > sheetTop + 10 && g.y < o.bottom - 12 && g.x > r.left + 130)
    .sort((a, b) => b.my - a.my)[0];
  const high = all.filter((g) => g.y > o.top + 50 && g.my < sheetTop - 60).sort((a, b) => a.my - b.my)[0];
  return { low, high, mapTop: r.top, mapHeight: r.height };'''
SHEET_FACTS = '''const m = window.droughtMap.getCanvas().getBoundingClientRect();
  const box = document.querySelector('.ui-top-left'); const s = box.getBoundingClientRect();
  return { sheet: box.classList.contains('sheet'), top: s.top, height: s.height, mapBottom: m.bottom,
           mapHeight: m.height, zoom: window.droughtMap.getZoom(), moving: window.droughtMap.isMoving() };'''


def screen_of(u, page, lng_lat):
    return u.js(page, f'''const m = window.droughtMap; const p = m.project({json.dumps(lng_lat)});
      const r = m.getCanvas().getBoundingClientRect(); return {{ x: r.left + p.x, y: r.top + p.y }};''')


def test_phone_sheet(c, u, browser, base, out, errors):
    """On a phone (390 x 844) the pop-up is a bottom sheet; a tapped site under it is moved up into view with a short,
    gentle pan (never a zoom), a site above it does not move the map, and paging, Collapse, Expand and Esc work as in
    the docked pop-up. A desktop map keeps the docked pop-up."""
    page = u.new_page(browser, u.PHONE, errors, has_touch=True, is_mobile=True)
    u.route_live(page)
    u.open_site(page, base, '#topic=Streams&view=flow')
    u.wait_until(page, 'return window.droughtMap.querySourceFeatures("gages").length > 0;', 20, 'streamgages')
    gages = u.js(page, GAGE_AT)
    low, high = gages['low'], gages['high']
    # A gage above the sheet: no camera move.
    start = u.camera(page)
    page.touchscreen.tap(high['x'], high['y'])
    u.wait_until(page, 'return !!document.querySelector(".popup.is-open .popup-title");', 15, 'the pop-up')
    time.sleep(0.6)
    facts = u.js(page, SHEET_FACTS)
    c.check('phone sheet: the pop-up is a bottom sheet across the bottom of the map, at most 45% of its height',
            facts['sheet'] and abs(facts['top'] + facts['height'] - facts['mapBottom']) < 2
            and facts['height'] <= facts['mapHeight'] * 0.45 + 1, facts)
    c.check('phone sheet: a tapped gage above the sheet does not move the map, and is not covered',
            u.camera(page) == start and not u.js(page, u.POPUP_OVER.format(*[json.dumps(high)] * 4)), high)
    count = u.text_of(page, '.popup-count')
    page.click('.popup [aria-label="Next feature"]')
    title = u.text_of(page, '.popup-title')
    c.check('phone sheet: paging works ("1 of 2", then the county)', count == '1 of 2' and title.endswith('County'),
            [count, title])
    page.click('.popup [aria-label="Previous feature"]')
    opened = u.js(page, SHEET_FACTS)
    page.click('.popup-head [aria-label="Collapse"]')
    collapsed = u.js(page, SHEET_FACTS)
    page.click('.popup-head [aria-label="Expand"]')
    # Collapsed: the selection tools, the paging row and the title row are left (about 135 px).
    c.check('phone sheet: Collapse shrinks the sheet to its title, still at the bottom of the map',
            collapsed['sheet'] and collapsed['height'] < 150 and collapsed['height'] < opened['height'] - 50
            and abs(collapsed['top'] + collapsed['height'] - collapsed['mapBottom']) < 2, collapsed)
    page.click('.popup .hydro-expand')
    u.wait_until(page, 'return document.getElementById("hydro-window").open;', 10, 'the Expand window')
    page.keyboard.press('Escape')
    c.check('phone sheet: Expand opens the charts window from the sheet',
            not u.js(page, 'return document.getElementById("hydro-window").open;'))
    page.keyboard.press('Escape')
    closed = u.popup_closed(page)
    time.sleep(0.3)
    c.check('phone sheet: Esc closes the sheet, and the selection tools go back to the top corner',
            closed and not u.js(page, 'return document.querySelector(".ui-top-left").classList.contains("sheet");'))
    # A gage under the sheet: the map moves up just enough, gently, without zooming.
    zoom = u.js(page, 'return window.droughtMap.getZoom();')
    center = u.js(page, 'return window.droughtMap.getCenter().lng;')
    u.js(page, '''const m = window.droughtMap; window.__panMs = null;
      m.once('movestart', () => { const t0 = performance.now();
        m.once('moveend', () => { window.__panMs = performance.now() - t0; }); }); return 1;''')
    page.touchscreen.tap(low['x'], low['y'])
    u.wait_until(page, 'return !!document.querySelector(".popup.is-open .popup-title");', 15, 'the pop-up')
    u.wait_until(page, 'return window.__panMs !== null;', 10, 'the pan to end')
    pan_ms = u.js(page, 'return window.__panMs;')
    facts = u.js(page, SHEET_FACTS)
    now = screen_of(u, page, low['lngLat'])
    gap = facts['mapBottom'] - facts['mapHeight'] * 0.45 - now['y']
    c.check('phone sheet: a tapped gage under the sheet is moved up above it (24 px clear of the sheet\'s full height)',
            not u.js(page, u.POPUP_OVER.format(*[json.dumps(now)] * 4)) and 20 <= gap <= 30, [low, now, gap])
    c.check('phone sheet: that move is a short, gentle vertical pan (about 0.3 s), never a zoom',
            100 < pan_ms < 2000 and abs(facts['zoom'] - zoom) < 1e-9
            and abs(u.js(page, 'return window.droughtMap.getCenter().lng;') - center) < 1e-9
            and abs(now['x'] - low['x']) < 1 and 0 < low['y'] - now['y'] < facts['mapHeight'] * 0.45,
            [low, now, pan_ms])
    page.screenshot(path=f'{out}/v2-phone-sheet-moved-up.png')
    page.keyboard.press('Escape')
    page.context.close()

    # With reduced motion the same move happens at once.
    page = u.new_page(browser, u.PHONE, errors, has_touch=True, is_mobile=True, reduced_motion='reduce')
    u.route_live(page)
    u.open_site(page, base, '#topic=Streams&view=flow')
    u.wait_until(page, 'return window.droughtMap.querySourceFeatures("gages").length > 0;', 20, 'streamgages')
    low = u.js(page, GAGE_AT)['low']
    page.touchscreen.tap(low['x'], low['y'])
    u.wait_until(page, 'return !!document.querySelector(".popup.is-open .popup-title");', 15, 'the pop-up')
    now = screen_of(u, page, low['lngLat'])
    c.check('phone sheet: with reduced motion the gage is moved above the sheet at once',
            not u.js(page, 'return window.droughtMap.isMoving();') and now['y'] < low['y'] - 1
            and not u.js(page, u.POPUP_OVER.format(*[json.dumps(now)] * 4)), [low, now])
    page.keyboard.press('Escape')
    # A search pick in the south: one pan brings it above where the sheet opens.
    u.popup_closed(page)
    page.click('.search [aria-label="Search"]')
    page.keyboard.type(low['name'][:18])
    u.wait_until(page, f'return document.querySelector(".search-list").innerText.includes({json.dumps(low["name"])});',
                 10, 'the search result')
    page.click(f'.search-list li:has-text({json.dumps(low["name"])})')
    u.wait_until(page, 'return !!document.querySelector(".popup.is-open .popup-title");', 15, 'the pop-up')
    now = screen_of(u, page, low['lngLat'])
    c.check('phone sheet: a site picked by search shows above the sheet',
            not u.js(page, u.POPUP_OVER.format(*[json.dumps(now)] * 4)), now)
    page.context.close()

    # A desktop map keeps the docked pop-up.
    page = u.new_page(browser, u.DESKTOP, errors)
    u.route_live(page)
    u.open_site(page, base, '#topic=Streams&view=flow')
    u.open_site_popup(page, 'gages', u.HINKSON)
    c.check('phone sheet: a desktop map keeps the pop-up docked in a top corner (no sheet)',
            not u.js(page, 'return document.querySelector(".ui-top-left").classList.contains("sheet");'))
    page.context.close()


# ---------------------------------------------------------------------------------------------- checker round 4
RAIL_FACTS = '''const panel = (id) => { const e = document.getElementById(id);
    return { scrolls: e.classList.contains('is-scrollable'), more: e.classList.contains('has-more'),
             tab: e.getAttribute('tabindex'), name: e.getAttribute('aria-label'), height: e.clientHeight,
             shown: !!e.offsetParent }; };
  const hero = document.querySelector('#hero .hero-box');
  return { tall: document.querySelector('.rail').classList.contains('rail-tall'), nums: panel('nums'),
           card: panel('data-card'), take: panel('take'), title: panel('chart-title'), note: panel('chart-note'),
           chart: !!document.getElementById('chart-box').offsetParent,
           heroCut: hero.scrollHeight > hero.clientHeight + 1 };'''


def rail(u, page):
    time.sleep(0.3)  # the panels are checked on the next frame after they change
    return u.js(page, RAIL_FACTS)


def test_rail(c, u, browser, base, out, errors):
    """Round 4 item 1: an overflowing rail panel shows it scrolls, can be scrolled with the keyboard and fades at the
    bottom while more is below; a panel that fits is unchanged. (A "tall" view, such as Plan indices, used to hide the
    chart to give its numbers the room; since Dec 31, 2026 every view has a chart of its own, that one too.)"""
    page = u.new_page(browser, u.DESKTOP, errors)
    u.open_site(page, base, '#topic=Drought&view=plan')
    drawn = 'const c = Chart.getChart(document.getElementById("chart")); return !!c && c.width > 100;'
    u.wait_until(page, drawn, 10, 'the Plan indices chart')
    facts = rail(u, page)
    c.check('round 4: a "tall" view (Plan indices) marks its data card and keeps its chart and title',
            facts['tall'] and facts['chart'] and facts['title']['shown'], facts)
    pick_view(u, page, 'dm')
    facts = rail(u, page)
    c.check('round 4: leaving the tall view unmarks the card, with that view\'s chart drawn',
            not facts['tall'] and facts['chart'] and facts['title']['shown'] and u.js(page, drawn), facts)
    # Long and short text in the numbers panel (as a view with many rows, and one with few).
    u.js(page, '''document.getElementById('nums').innerHTML = Array.from({ length: 40 }, (_, i) =>
      `<div>Row ${i + 1}</div>`).join(''); return 1;''')
    facts = rail(u, page)
    end = time.time() + 3  # the marks are updated on the next frame, which a busy machine may delay
    while time.time() < end and not facts['card']['scrolls']:
        facts = rail(u, page)
    # Layout 1A (Dec 30): the numbers sit in the floating data card, which scrolls as a whole; the card gets the
    # scroll marks and keeps its own name when its text fits.
    c.check('round 4: an overflowing card gets the keyboard focus and a name ("Numbers, scrolls"), a thin scrollbar '
            'and the fade at the bottom', facts['card']['scrolls'] and facts['card']['tab'] == '0'
            and facts['card']['name'] == 'Numbers, scrolls' and facts['card']['more']
            and u.js(page, 'return getComputedStyle(document.getElementById("data-card")).scrollbarWidth;') == 'thin',
            facts['card'])
    page.focus('#data-card')
    page.keyboard.press('End')
    scrolled = 0
    end = time.time() + 3  # the browser may scroll smoothly; give it a moment on a busy machine
    while time.time() < end and not scrolled:
        time.sleep(0.2)
        scrolled = u.js(page, 'const e = document.getElementById("data-card"); return e.scrollTop;')
    time.sleep(0.3)
    c.check('round 4: the keyboard scrolls the card, and the fade goes when the end is reached',
            scrolled > 0 and not rail(u, page)['card']['more'], scrolled)
    u.js(page, 'document.getElementById("nums").innerHTML = "<div>One short row</div>"; return 1;')
    facts = rail(u, page)
    end = time.time() + 3  # the marks are updated on the next frame, which a busy machine may delay
    while time.time() < end and facts['card']['scrolls']:
        facts = rail(u, page)
    c.check('round 4: a card whose text fits is left as it is (no focus stop, its own name, no fade)',
            not facts['card']['scrolls'] and facts['card']['tab'] is None
            and facts['card']['name'] == 'Details for the selected place' and not facts['card']['more'],
            facts['card'])
    page.context.close()
    # The headline is never cut, also on a laptop screen, in every view.
    page = u.new_page(browser, {'width': 1280, 'height': 800}, errors)
    u.open_site(page, base, '#topic=Drought&view=dm')
    buttons = u.js(page, 'return fetch("data/meta.json").then((r) => r.json()).then((m) => m.view_buttons);')
    cut, unflagged = [], []
    for button in buttons:
        u.js(page, f'location.hash = "#topic={button["topic"]}&view={button["key"]}"; return 1;')
        time.sleep(0.5)
        facts = rail(u, page)
        if facts['heroCut']:
            cut.append(button['key'])
        unmarked = u.js(page, '''return ['story-card', 'data-card', 'chart-title', 'chart-note'].filter((id) => {
          const e = document.getElementById(id);
          return e.scrollHeight > e.clientHeight + 1 && !e.classList.contains('is-scrollable'); });''')
        unflagged += [f'{button["key"]} {name}' for name in unmarked]
    c.check('round 4: 1280x800: the headline is never cut, and every rail panel that overflows is marked scrollable',
            not cut and not unflagged, [cut, unflagged])
    page.context.close()


COVER_JS = '''const m = window.droughtMap; const box = document.querySelector('.popup').getBoundingClientRect();
  const r = m.getCanvas().getBoundingClientRect(); const p = m.project({});
  const x = r.left + p.x; const y = r.top + p.y;
  return {{ covered: x >= box.left && x <= box.right && y >= box.top && y <= box.bottom, width: box.width,
           wide: document.querySelector('.popup').classList.contains('popup-wide'),
           sheet: document.querySelector('.ui-top-left').classList.contains('sheet') }};'''


def test_no_cover_laptop(c, u, browser, base, out, errors):
    """Round 4 item 2: at 1280 x 800 and 1400 x 875 a pop-up never covers the clicked thing: lakes, Drought forecast
    gages, condition reports, streamgages and wells, clicked across the width of the map."""
    cases = [('Streams', 'res', 'view-res'), ('Streams', 'dcast', 'view-dcast'), ('Drought', 'reports', 'view-reports'),
             ('Streams', 'flow', 'gages'), ('Groundwater', 'wlvl', 'wells-level')]
    for size, viewport in (('1280x800', {'width': 1280, 'height': 800}), ('1400x875', u.DESKTOP)):
        page = u.new_page(browser, viewport, errors)
        u.route_live(page)
        covered, narrowest, squeezed = [], 1000, []
        for topic, view, layer in cases:
            u.open_site(page, base, f'#topic={topic}&view={view}')
            if u.nothing_to_draw(page, view):
                continue
            # The view layers come from the feature modules, which start after the page is ready (and after the
            # first map), so wait until this one has drawn its symbols before picking one.
            u.wait_until(page, f'''const m = window.droughtMap; return !!m.getLayer("{layer}")
              && m.queryRenderedFeatures({{ layers: ["{layer}"] }}).length > 0;''', 20, f'the {view} symbols')
            lng_lat = u.js(page, f'''const f = window.droughtMap.queryRenderedFeatures({{ layers: ["{layer}"] }})[0];
              return f.geometry.coordinates;''')
            # Layout 1A (Dec 30): the map runs under the floating cards, so the clicks go across the open area between
            # them (a click on a card is a click on the card).
            first, last = u.js(page, '''const o = document.getElementById("map-open").getBoundingClientRect();
              return [Math.round(o.left) + 20, Math.round(o.right) - 20];''')
            width = u.js(page, 'return window.droughtMap.getContainer().clientWidth;')
            for x in range(first, last, 80):
                u.js(page, f'''const m = window.droughtMap; m.jumpTo({{ center: {json.dumps(lng_lat)}, zoom: 8 }});
                  m.panBy([{width / 2 - x}, 0], {{ duration: 0 }}); return 1;''')
                # The symbol must be drawn at its new place before the click, or the click would find the county.
                u.wait_until(page, f'''const m = window.droughtMap; const p = m.project({json.dumps(lng_lat)});
                  return m.queryRenderedFeatures([p.x, p.y], {{ layers: ["{layer}"] }}).length > 0;''', 10, 'the symbol')
                p = u.screen_point(page, lng_lat)
                page.mouse.click(p['x'], p['y'])
                u.wait_until(page, 'return !!document.querySelector(".popup.is-open .popup-title");', 10, 'the pop-up')
                u.wait_until(page, 'return !window.droughtMap.isMoving();', 5, 'the map to settle')
                facts = u.js(page, COVER_JS.format(json.dumps(lng_lat)))
                narrowest = min(narrowest, facts['width'])
                if facts['wide'] and facts['width'] < 300:
                    squeezed.append(round(facts['width']))
                if facts['covered']:
                    covered.append(f'{view} x={x}')
                    page.screenshot(path=f'{out}/round4-cover-{size}-{view}-{x}.png')
                page.keyboard.press('Escape')
                u.popup_closed(page)
        c.check(f'round 4: {size}: no pop-up covers the clicked lake, forecast gage, report, streamgage or well, '
                f'clicked across the map (narrowest pop-up {narrowest:.0f} px)', not covered and narrowest >= 259,
                covered)
        if size == '1280x800':
            # The pop-up docks over the card on the far side, so a site pop-up has its room; when it must be narrower,
            # it is never under 260 px.
            c.check('round 4: 1280x800: a site pop-up is never squeezed under 260 px beside the point',
                    not squeezed or min(squeezed) >= 259, squeezed)
        page.context.close()


def test_sheet_fallback(c, u, browser, base, out, errors):
    """Round 4 item 2, last resort: a map 600 px or wider where a click falls with less than 260 px on either side (a
    620 px window) shows the bottom sheet, and a point under it moves up into view (never a zoom)."""
    page = u.new_page(browser, {'width': 620, 'height': 900}, errors)
    u.route_live(page)
    u.open_site(page, base, '#topic=Streams&view=flow')
    u.wait_until(page, 'return window.droughtMap.querySourceFeatures("gages").length > 0;', 20, 'streamgages')
    lng_lat = u.js(page, '''return window.droughtMap.queryRenderedFeatures({ layers: ["gages"] })[0]
      .geometry.coordinates;''')
    size = u.js(page, 'const m = window.droughtMap.getContainer(); return [m.clientWidth, m.clientHeight];')
    # Layout 1A (Dec 30): the point in the middle of the open area between the phone cards, where the room on either
    # side is smallest.
    x, y = u.js(page, '''const o = document.getElementById("map-open").getBoundingClientRect();
      return [(o.left + o.right) / 2, o.top + o.height * 0.7];''')
    u.js(page, f'''const m = window.droughtMap; m.jumpTo({{ center: {json.dumps(lng_lat)}, zoom: 8 }});
      m.panBy([{size[0] / 2 - x}, {size[1] / 2 - y}], {{ duration: 0 }}); return 1;''')
    u.wait_until(page, f'''const m = window.droughtMap; const p = m.project({json.dumps(lng_lat)});
      return m.queryRenderedFeatures([p.x, p.y], {{ layers: ["gages"] }}).length > 0;''', 10, 'the gage')
    zoom = u.js(page, 'return window.droughtMap.getZoom();')
    p = u.screen_point(page, lng_lat)
    page.mouse.click(p['x'], p['y'])
    u.wait_until(page, 'return !!document.querySelector(".popup.is-open .popup-title");', 10, 'the pop-up')
    u.wait_until(page, 'return !window.droughtMap.isMoving();', 5, 'the map to settle')
    time.sleep(0.3)
    facts = u.js(page, COVER_JS.format(json.dumps(lng_lat)))
    # With the pop-up docked over the cards' margin (layout 1A), a 620 px map always has room on one side; the check
    # keeps the point of the fallback: the clicked point is never covered and the map never zooms.
    c.check('round 4: 620 px window, point in the middle: the pop-up (docked or the bottom sheet) does not cover the '
            'point, and the map does not zoom',
            not facts['covered'] and u.js(page, 'return window.droughtMap.getZoom();') == zoom,
            [size, x, facts])
    page.screenshot(path=f'{out}/round4-sheet-fallback-620.png')
    page.context.close()


def test_preload_and_fonts(c, u, browser, base, out, errors):
    """Round 4 items 7 and 8: after the first map, the other views and the views' own data are loaded in idle moments
    (the Drought forecast data among them); the unused weight-600 font file is neither preloaded nor fetched."""
    page = u.new_page(browser, u.DESKTOP, errors)
    asked = []   # (the browser's own list of resources stops at 250, which the map tiles alone can fill)
    page.on('request', lambda request: asked.append(request.url))
    u.open_site(page, base, '#topic=Drought&view=dm')
    views = u.js(page, '''return fetch("data/meta.json").then((r) => r.json()).then((m) => m.view_buttons
      .map((b) => b.key).filter((k) => !["flow", "wlvl", "wtr"].includes(k)));''')
    ready = False
    end = time.time() + 60
    while time.time() < end and not ready:
        ready = u.js(page, f'return {json.dumps(views)}.every((k) => !!window.droughtMap.getLayer("view-" + k));')
        time.sleep(0.5)
    fetched = [url.split('/data/')[1] for url in asked if '/data/' in url]
    c.check('round 4: every view\'s file is loaded and its layer added in idle moments after the first map',
            ready, views)
    c.check('round 4: the Drought forecast data and the Compare list are loaded in idle moments',
            all(f in fetched for f in ('dcast/sites.json', 'compare/index.json')), sorted(fetched)[:12])
    # Dec 31, 2026: every view's own chart (js/dock/) with its files too, so a chart shows at once.
    end = time.time() + 180   # drawing each view once out of sight takes long without a graphics card
    modules = u.js(page, "return import('./js/dock/index.js').then((m) => [...new Set(Object.values(m.DOCK_CHARTS))]);")
    waiting = modules
    while time.time() < end and waiting:
        waiting = [m for m in modules if not any(url.endswith(f'/js/dock/{m}.js') for url in asked)]
        u.js(page, 'return 1;')   # lets Playwright hand over the requests made meanwhile
        time.sleep(0.5)
    c.check('every view\'s chart is loaded in idle moments', not waiting, waiting)
    fonts = u.js(page, '''return { preload: [...document.querySelectorAll('link[rel=preload]')].map((l) => l.href),
      fetched: performance.getEntriesByType("resource").map((e) => e.name).filter((n) => n.includes("/fonts/")) };''')
    c.check('round 4: the weight-600 font file is neither preloaded nor fetched (weight 600 uses the 700 file)',
            not any('600-normal' in f for f in fonts['preload'] + fonts['fetched']), fonts)
    page.context.close()


def steps(u, c, browser, base, out, errors):
    return [
        lambda: test_point_view(c, u, browser, base, out, errors),
        lambda: test_counties_view(c, u, browser, base, out, errors),
        lambda: test_lazy_cards(c, u, browser, base, out, errors),
        lambda: test_feature_modules(c, u, browser, base, out, errors),
        lambda: test_header_menu(c, u, browser, base, out, errors),
        lambda: test_stacked_points(c, u, browser, base, out, errors),
        lambda: test_module_context(c, u, browser, base, out, errors),
        lambda: test_diamond(c, u, browser, base, out, errors),
        lambda: test_installable_app(c, u, browser, base, out, errors),
        lambda: test_phone_sheet(c, u, browser, base, out, errors),
        lambda: test_rail(c, u, browser, base, out, errors),
        lambda: test_no_cover_laptop(c, u, browser, base, out, errors),
        lambda: test_sheet_fallback(c, u, browser, base, out, errors),
        lambda: test_preload_and_fonts(c, u, browser, base, out, errors),
    ]
