"""Browser test of the bottom dock's view charts (site/js/dock/) and of what the map says when it is pointed at.

1. Every view's chart is built for Missouri and all 115 counties: it never throws, always has a title or a sentence, no
   "NaN", "null" or "undefined" in its words, a table behind every drawn chart, and titles that fit.
2. Every view's chart is drawn at desktop, laptop and phone size for Missouri and three counties: nothing outside the
   canvas, no console errors. At the two widths no one looks at every day, a tablet's and the printed page's, no word is
   cut off at the chart's edge or written over another.
3. Each view's own checks, tests/dock_checks/<view>.py: check(c, lab, base) compares the chart's numbers with an
   independent calculation from the data files. lab.build(view, fips) returns the chart's words and table.
4. The real page in a browser that cannot draw maps (fast): the dock always ends on the chart of the view and place on
   the page, however fast they change and however slow the files are; a mode's chart; the sentences; the CSV download;
   the printed chart; "About this map" and County at a glance on every view.
5. The real page with its map: each map view's hover box speaks of that view's data and never of the Drought Monitor
   (except in the Drought Monitor view), ends with the name and date of the dataset, stays inside the open map and off
   its buttons, and a click keeps it and never moves the map; the paragraph and numbers of a view are about its own
   dataset; a bar of the chart and its county on the map light each other up; Better or worse has its own chart, words
   and printed page; and on a phone, taps on the map and on the chart, and a picked county that no card covers.

Usage (from the repository root, with the site served locally):
    python3 -m http.server 8765 --directory site &
    python3 tests/ui_dock.py --base http://127.0.0.1:8765/ --out shots [--only soil,flow] [--part charts|dock|page]
"""
import argparse
import importlib.util
import json
import os
import re
import sys
import urllib.request

from playwright.sync_api import sync_playwright

from dock_lab import open_lab, bad_words
from ui_smoke import Checks, launch, new_page, js, wait_until, wait_map_idle

HERE = os.path.dirname(os.path.abspath(__file__))
STATEWIDE = '29000'
SAMPLES = [STATEWIDE, '29027', '29091', '29019']      # Missouri; Callaway; Howell (no streamgage); Boone
TITLE_MAX = 95
NOT_ABOUT_DM = ('d0', 'd1', 'd2', 'd3', 'd4', 'drought monitor', 'abnormally dry', 'moderate drought', 'severe drought')
MAY_NAME_DM = {'dm', 'plan', 'haz', 'change'}          # views whose data is about the Drought Monitor or compared with it


class Lab:
    def __init__(self, page):
        self.page = page

    def build(self, view, fips=STATEWIDE, **extra):
        return self.page.evaluate('([v, f, x]) => window.lab.build(v, f, x)', [view, fips, extra])

    def draw(self, view, fips=STATEWIDE, **extra):
        return self.page.evaluate('([v, f, x]) => window.lab.draw(v, f, x)', [view, fips, extra])

    def js(self, body):
        return self.page.evaluate(f'() => {{ {body} }}')


def fetch(base, path):
    with urllib.request.urlopen(f'{base}data/{path}') as answer:
        return json.load(answer)


def dock_views(lab):
    return lab.page.evaluate("async () => Object.keys((await import('./js/dock/index.js')).DOCK_CHARTS)")


def check_all_places(c, lab, views):
    places = [STATEWIDE] + lab.js('return window.lab.counties;')
    for view in views:
        problems = []
        for fips in places:
            try:
                facts = lab.build(view, fips)
            except Exception as error:      # the module threw: say where
                problems.append((fips, str(error).splitlines()[0]))
                continue
            if not facts:
                problems.append((fips, 'no chart and no sentence'))
                continue
            if not facts.get('title'):
                problems.append((fips, 'no title'))
            elif len(facts['title']) > TITLE_MAX:
                problems.append((fips, f"title of {len(facts['title'])} characters: {facts['title']}"))
            if facts['drawn'] and not (facts.get('table') and facts['table']['rows'] and facts.get('summary')):
                problems.append((fips, 'drawn without a table or a summary'))
            if facts['drawn'] and facts.get('table') and any(len(r) != len(facts['table']['columns']) for r in facts['table']['rows']):
                problems.append((fips, 'a table row does not fit the columns'))
            if not facts['drawn'] and not facts.get('empty'):
                problems.append((fips, 'neither a chart nor a sentence'))
            bad = bad_words(facts)
            if bad:
                problems.append((fips, f'bad words {bad}'))
        c.check(f'{view}: builds for Missouri and {len(places) - 1} counties', not problems, problems[:4])


INSIDE = '''const canvas = document.getElementById("chart"); const c = window.Chart.getChart(canvas);
  if (!c) return null;
  const box = document.getElementById("chart-box").getBoundingClientRect();
  const dock = document.getElementById("dock").getBoundingClientRect();
  const title = document.querySelector("#chart-title > div");
  return { inside: box.bottom <= dock.bottom + 1 && c.height <= box.height + 1 && c.width <= box.width + 1,
           plot: [c.chartArea.width, c.chartArea.height], lines: title ? title.scrollHeight <= title.clientHeight + 2 : true };'''


def check_drawn(c, browser, base, views, out):
    for size in ('desktop', 'laptop', 'phone'):
        page = open_lab(browser, base, size)
        lab = Lab(page)
        for view in views:
            for fips in SAMPLES:
                facts = lab.draw(view, fips)
                page.wait_for_timeout(30)
                if facts and facts['drawn']:
                    drawn = lab.js(INSIDE)
                    c.check(f'{size}: {view} {fips}: the chart fits the dock and its title is whole',
                            bool(drawn) and drawn['inside'] and drawn['lines'] and drawn['plot'][1] >= 40, drawn)
                page.screenshot(path=os.path.join(out, f'dock-{size}-{view}-{fips}.png'))
        c.check(f'{size}: no console errors or warnings', not page.problems, page.problems[:3])
        page.context.close()


# The words drawn in the chart (on its canvas), each with its box in px: those cut off at an edge, and those that overlap.
WORDS = '''const c = window.Chart.getChart(document.getElementById("chart")); if (!c) return { cut: [], over: [] };
  const said = []; const { ctx } = c; const write = ctx.fillText;
  ctx.fillText = function (text, x, y, ...rest) {
    const m = this.measureText(text); const t = this.getTransform(); const px = c.currentDevicePixelRatio;
    if (String(text).trim() && !t.b) {
      said.push({ text, left: (t.a * (x - m.actualBoundingBoxLeft) + t.e) / px, right: (t.a * (x + m.actualBoundingBoxRight) + t.e) / px,
        top: (t.d * (y - m.actualBoundingBoxAscent) + t.f) / px, bottom: (t.d * (y + m.actualBoundingBoxDescent) + t.f) / px });
    }
    return write.call(this, text, x, y, ...rest);
  };
  c.draw(); delete ctx.fillText;
  const shared = (a, b, from, to) => Math.min(a[to], b[to]) - Math.max(a[from], b[from]);
  return { cut: said.filter((w) => w.left < -1.5 || w.right > c.width + 1.5).map((w) => w.text),
    over: said.flatMap((a, i) => said.slice(i + 1).filter((b) => shared(a, b, "left", "right") > 2 && shared(a, b, "top", "bottom") > 3)
      .map((b) => `${a.text} | ${b.text}`)) };'''
PAPER = '#chart-box { flex: none !important; width: 739px !important; height: 180px !important; }'   # print.js CHART_WIDTH, CHART_HEIGHT


def check_words(c, browser, base, views):
    for size, extra in (('tablet', {}), ('printed page', {'print': True, 'phone': False})):
        page = open_lab(browser, base, 'tablet' if size == 'tablet' else 'desktop')
        if extra:
            page.add_style_tag(content=PAPER)
        lab = Lab(page)
        for view in views:
            bad = []
            for fips in SAMPLES:
                lab.draw(view, fips, **extra)
                page.wait_for_timeout(30)
                words = lab.js(WORDS)
                if words['cut'] or words['over']:
                    bad.append((fips, words))
            c.check(f'{size}: {view}: no word of the chart is cut off or written over another', not bad, bad[:2])
        page.context.close()


def check_own(c, lab, base, views):
    for view in views:
        path = os.path.join(HERE, 'dock_checks', f'{view}.py')
        if not os.path.exists(path):
            continue
        spec = importlib.util.spec_from_file_location(f'dock_check_{view}', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        try:
            module.check(c, lab, base)
        except Exception as error:
            c.check(f"{view}: its own checks run", False, repr(error)[:300])


# ---------------------------------------------------------------- the real page, without its map
NO_MAP = ['--disable-gpu', '--disable-software-rasterizer', '--disable-3d-apis']   # no WebGL: main.js goes on without a map
CALLAWAY, BOONE = '29027', '29019'

# A chart in place of a view's own: it needs a file of its own, writes down what it is asked to build, and has a point per
# Drought Monitor week, as Better or worse has (window.builds: the place of every build).
STAND_IN = """
import { chartConfig } from './tools.js';
export const files = ['dock/stand-in.json'];
export function build(place, [data]) {
  (window.builds = window.builds || []).push({ view: place.view, fips: place.fips, print: place.print, phone: place.phone,
    width: Math.round(place.width), height: Math.round(place.height) });
  if (window.breakBuild === 'nothing') return null;
  if (window.breakBuild) throw new Error('deliberate: a chart that cannot be built');
  if (!data) return { title: `${place.view} ${place.fips}`, empty: 'No stand-in data.' };
  return { title: `${place.view} ${place.fips}`, summary: 'Stand-in.', key: [{ color: '#6B3D08', text: 'Stand-in' }],
    table: { columns: ['n', 'value'], rows: data.map((v, i) => [i, v]) },
    config: chartConfig({ datasets: [{ data: data.map((v, i) => ({ x: i, y: v })), backgroundColor: '#6B3D08' }],
      x: { type: 'linear', min: -1, max: data.length }, y: { min: 0, max: 60 } }) };
}
"""

DOCK_NOW = '''const box = document.getElementById("chart-box"); const empty = document.getElementById("chart-empty");
  const c = window.Chart.getChart(document.getElementById("chart"));
  return { title: document.getElementById("chart-title").textContent.trim(), sentence: empty.hidden ? "" : empty.textContent,
           chart: !!c, height: c ? c.height : 0, room: box.clientHeight, view: document.documentElement.dataset.view,
           tailored: document.getElementById("dock").classList.contains("tailored"),
           modes: document.getElementById("dock-modes").getClientRects().length > 0,
           scrub: document.getElementById("chart").classList.contains("scrubbable") };'''


def open_without_map(browser, base, hash_, errors, viewport=None, stand_in=(), slow='', init='', missing=''):
    """The page in a browser without WebGL. stand_in: views whose chart module is replaced by STAND_IN. slow: a pattern of
    data files that take long to arrive, the first asked for longest (so later ones overtake it). missing: a data file
    that is not there (404)."""
    context = browser.new_context(viewport=viewport or {'width': 1440, 'height': 900}, service_workers='block',
                                  accept_downloads=True)
    page = context.new_page()
    page.on('pageerror', lambda e: errors.append(str(e)))
    for view in stand_in:
        page.route(f'**/js/dock/{view}.js', lambda r: r.fulfill(content_type='text/javascript', body=STAND_IN))
    page.route('**/data/dock/stand-in.json', lambda r: r.fulfill(content_type='application/json', body=json.dumps(list(range(52)))))
    if missing:
        page.route(f'**/data/{missing}', lambda r: r.fulfill(status=404, body='not found'))
    if slow:
        init += f"""
          const get = window.fetch.bind(window); let asked = 0;
          window.fetch = (url, options) => {{
            if (!new RegExp({json.dumps(slow)}).test(String(url))) return get(url, options);
            const wait = Math.max(60, 900 - 120 * asked); asked += 1;
            return new Promise((done) => setTimeout(done, wait)).then(() => get(url, options));
          }};"""
    if init:
        page.add_init_script(init)
    page.goto(base + hash_)
    page.wait_for_selector('html[data-features]', timeout=60000)
    settle(page)
    return page


def settle(page):
    """Waits until the dock shows the chart (or sentence) of the view and place on the page."""
    page.evaluate("async () => (await import('./js/chart-panel.js')).chartSettled()")


def show(page, **state):
    page.evaluate("async (patch) => (await import('./js/state.js')).setState(patch)", state)


def expected_title(lab, page, view, fips):
    """The chart's title as its module gives it, or the pipeline's line for a view drawn by chart-panel.js."""
    facts = lab.build(view, fips) if view in dock_views(lab) else None
    if facts:
        return facts['title']
    return js(page, f'''return fetch("data/panels.json").then((r) => r.json()).then((p) => {{
      const d = document.createElement("div"); d.innerHTML = p["{fips}"]["{view}"].chart_title_html; return d.textContent.trim(); }});''')


def check_dock(c, browser, lab_browser, base, meta, only, out):
    lab_page = open_lab(lab_browser, base)
    lab = Lab(lab_page)
    errors = []
    buttons = [b for b in meta['view_buttons'] if not only or b['key'] in only]
    page = open_without_map(browser, base, '#topic=Drought&view=dm', errors)
    wrong, seen = [], {}
    for fips in (STATEWIDE, CALLAWAY):
        for b in buttons:
            show(page, topic=b['topic'], view=b['key'], fips=fips)
            settle(page)
            now = js(page, DOCK_NOW)
            seen[(b['key'], fips)] = expected_title(lab, page, b['key'], fips)
            if now['title'] != seen[(b['key'], fips)] or now['view'] != b['key'] or abs(now['height'] - now['room']) > 1 and now['chart']:
                wrong.append((b['key'], fips, now, seen[(b['key'], fips)]))
    c.check(f'dock: every view shows its own chart, as tall as its room ({len(seen)} views and places)', not wrong, wrong[:3])

    check_about_and_glance(c, page, buttons)
    check_cards(c, page, base, buttons)
    page.context.close()
    check_view_row(c, browser, base, buttons, errors)
    check_low_window(c, browser, base, buttons, errors)

    # Fast changes of view, with files that arrive late and out of order.
    page = open_without_map(browser, base, '#topic=Drought&view=dm', errors, slow='data/(dock|charts|views)')
    for last in [b for b in buttons if b['key'] in ('p30', 'flow', 'dm', 'soil')] or buttons[-1:]:
        for b in buttons + [last]:
            show(page, topic=b['topic'], view=b['key'], fips=CALLAWAY)
            page.wait_for_timeout(15)
        settle(page)
        at_once = js(page, DOCK_NOW)
        page.wait_for_timeout(1100)          # every late file is in by now
        later = js(page, DOCK_NOW)
        want = seen[(last['key'], CALLAWAY)]
        c.check(f"dock: after running through every view, it stays on {last['key']}'s chart",
                at_once['title'] == want and later['title'] == want, [at_once, later, want])
    page.context.close()

    # A chart whose file is slow: the old chart goes, and the dock says it is loading.
    page = open_without_map(browser, base, '#topic=Drought&view=dm', errors, stand_in=['soil', 'change'], slow='stand-in')
    show(page, topic='Drought', view='soil')
    page.wait_for_timeout(450)
    now = js(page, DOCK_NOW)
    c.check('dock: while a chart loads, the last view\'s chart and title are gone and it says so',
            not now['chart'] and now['title'] == '' and now['sentence'] == 'Loading the chart.', now)
    settle(page)
    now = js(page, DOCK_NOW)
    built = js(page, 'return window.builds[window.builds.length - 1];')
    c.check('dock: the chart is built for the room it gets (place.width and place.height)',
            now['chart'] and now['title'] == 'soil 29000' and abs(built['height'] - now['room']) <= 1, [now, built])
    # The printed page draws it again at its own size, never for a phone.
    printed = page.evaluate("""async () => { const m = await import('./js/chart-panel.js');
      return !!m.chartConfigNow(739, 180) && window.builds[window.builds.length - 1]; }""")
    c.check('dock: the printed chart is built for the printed page', printed == {
        'view': 'soil', 'fips': STATEWIDE, 'print': True, 'phone': False, 'width': 739, 'height': 180}, printed)
    # The window gets lower: the chart is laid out again for its new height.
    page.set_viewport_size({'width': 1440, 'height': 650})
    page.wait_for_timeout(400)
    settle(page)
    now, built = js(page, DOCK_NOW), js(page, 'return window.builds[window.builds.length - 1];')
    c.check('dock: a lower window lays the chart out again', abs(built['height'] - now['room']) <= 1, [now, built])
    # Better or worse is a mode of the Drought Monitor view (features/change.js needs the map; its hook does not).
    mode = "async (m) => { const p = await import('./js/chart-panel.js'); p.setDockMode(m); await p.chartSettled(); }"
    show(page, topic='Drought', view='dm', fips=STATEWIDE)
    page.evaluate(mode, 'change')
    now = js(page, DOCK_NOW)
    c.check('dock: Better or worse shows its own chart, without the look-back and its handle',
            now['title'] == 'change 29000' and not now['scrub'] and not now['modes'], now)
    show(page, fips=BOONE)
    settle(page)
    c.check('dock: and keeps it for another county', js(page, DOCK_NOW)['title'] == f'change {BOONE}')
    page.evaluate(mode, None)
    now = js(page, DOCK_NOW)
    c.check('dock: when it ends, the Drought Monitor chart is back', now['chart'] and not now['tailored']
            and 'Boone County' in now['title'], now)
    # A chart that cannot be built says so; it never shows another dataset's chart.
    js(page, 'window.breakBuild = true; return 1;')
    show(page, topic='Drought', view='soil')
    settle(page)
    now = js(page, DOCK_NOW)
    c.check('dock: a chart that fails says so, and no other chart takes its place',
            not now['chart'] and 'could not be drawn' in now['sentence'] and now['title'] == '', now)
    js(page, 'window.breakBuild = "nothing"; return 1;')
    show(page, fips=BOONE)
    settle(page)
    now = js(page, DOCK_NOW)
    c.check('dock: so does one that gives nothing', not now['chart'] and 'could not be drawn' in now['sentence'] and now['title'] == '', now)
    page.context.close()

    # Without the county shapes (and so without a map) a county's chart still has the county's name, never "Missouri".
    page = open_without_map(browser, base, f'#topic=Rain&view=p30&county={CALLAWAY}', errors, missing='counties.geojson')
    misnamed = []
    for b in buttons:
        show(page, topic=b['topic'], view=b['key'], fips=CALLAWAY)
        settle(page)
        title = js(page, DOCK_NOW)['title']
        if title != seen[(b['key'], CALLAWAY)]:
            misnamed.append((b['key'], title))
    js(page, 'window.dispatchEvent(new Event("beforeprint")); return 1;')
    place = js(page, 'return document.querySelector("#print-report .pr-place").textContent;')
    c.check('dock: without counties.geojson every chart and the printed page still name the county', not misnamed
            and place == 'Callaway County', [misnamed[:4], place])
    page.context.close()

    # The CSV download is the chart on screen; a sentence has none (and none is printed).
    page = open_without_map(browser, base, f'#topic=Rain&view=p30&county={CALLAWAY}', errors)
    page.click('#menu-btn')
    page.locator('#header-menu [role="menuitem"]', has_text='Sources and data status').click()
    with page.expect_download() as info:
        page.click('#csv-link')
    path = os.path.join(out, info.value.suggested_filename)
    info.value.save_as(path)
    with open(path, encoding='utf-8') as f:
        rows = f.read().strip().splitlines()
    table = lab.build('p30', CALLAWAY)['table']
    c.check('dock: the CSV holds the numbers of the chart on screen', len(rows) == len(table['rows']) + 1
            and rows[1].startswith(str(table['rows'][0][0])), rows[:3])
    page.context.close()
    page = open_without_map(browser, base, '#topic=Drought&view=soil', errors, stand_in=['soil'],
                            init='const g = window.fetch; window.fetch = (u, o) => /stand-in/.test(u) ? Promise.resolve(new Response("", { status: 404 })) : g(u, o);')
    now = js(page, DOCK_NOW)
    left = page.evaluate("""async () => { const m = await import('./js/chart-panel.js');
      return [m.currentChartTable(), m.chartConfigNow(739, 180)]; }""")
    c.check('dock: a view with a sentence for a chart downloads and prints no other chart',
            now['sentence'] == 'No stand-in data.' and left == [None, None], [now, left])
    page.context.close()
    lab_page.context.close()
    c.check('dock: no page errors', not errors, errors[:4])


# How many lines of the story card's paragraph show above the card's bottom fade, and how many it has.
LINES = '''const card = document.getElementById("story-card").getBoundingClientRect();
  const words = document.createRange(); words.selectNodeContents(document.querySelector("#take > div"));
  const ends = [...new Set([...words.getClientRects()].map((r) => Math.round(r.bottom)))];
  const more = document.getElementById("story-card").classList.contains("has-more");
  return { shown: ends.filter((y) => y <= card.bottom - (more ? 14 : 0)).length, lines: ends.length,
           legend: document.getElementById("legend").getBoundingClientRect().bottom <= card.bottom };'''


def check_low_window(c, browser, base, buttons, errors):
    """In a low laptop window every legend is whole and the paragraph under it starts to show: two lines, or all of it."""
    page = open_without_map(browser, base, '#topic=Drought&view=dm', errors, viewport={'width': 1280, 'height': 650})
    hidden = []
    for fips in (STATEWIDE, CALLAWAY):
        for b in buttons:
            show(page, topic=b['topic'], view=b['key'], fips=fips)
            settle(page)
            page.wait_for_timeout(60)
            now = js(page, LINES)
            if not now['legend'] or now['shown'] < min(2, now['lines']):
                hidden.append((b['key'], fips, now))
    c.check('1280 x 650: every view shows its whole legend and the start of its paragraph', not hidden, hidden[:5])
    page.context.close()


def check_cards(c, page, base, buttons):
    """Every data card starts with its title, and the legend gives the share also of a county that is all one class."""
    untitled = []
    for fips in (STATEWIDE, CALLAWAY):
        for b in buttons:
            show(page, topic=b['topic'], view=b['key'], fips=fips)
            first = js(page, 'const e = document.querySelector("#nums > div > :first-child"); return e && [e.tagName, e.textContent.trim()];')
            if not first or first[0] != 'DIV' or not first[1]:
                untitled.append((b['key'], fips, first))
    c.check('every data card starts with its title', not untitled, untitled[:4])
    panels = fetch(base, 'panels.json')
    lost, seen = [], 0
    for b in buttons:
        # The card's list of class shares is one line, "0.5-1 in 100%".
        whole = next((f for f, views in panels.items() if f != STATEWIDE
                      and re.search(r'</span>[^<]+ 100%</td>', views.get(b['key'], {}).get('nums_html') or '')), None)
        if whole:
            seen += 1
            show(page, topic=b['topic'], view=b['key'], fips=whole)
            shares = js(page, 'return [...document.querySelectorAll("#legend .legend-share")].map((e) => e.textContent);')
            if shares.count('100%') != 1 or set(shares) - {'100%', '0%'}:
                lost.append((b['key'], whole, shares))
    c.check(f'a county that is all one class has its 100% in the legend ({seen} views have one today)', not lost, lost[:4])


def check_view_row(c, browser, base, buttons, errors):
    """On a phone the row of views shows the pressed button, also when a link opens a view far along it."""
    page = open_without_map(browser, base, '#topic=Drought&view=reports', errors, viewport={'width': 390, 'height': 844})
    away = []
    for b in [b for b in buttons if b['key'] in ('reports', 'haz', 'qpf', 'dm')]:
        show(page, topic=b['topic'], view=b['key'])
        page.wait_for_timeout(100)
        at = js(page, '''const r = document.querySelector('#views-row [aria-checked="true"]').getBoundingClientRect(); return [r.left, r.right, innerWidth];''')
        if at[0] < 0 or at[1] > at[2]:
            away.append((b['key'], at))
    c.check('phone: the button of the view on screen is in sight', not away, away)
    page.context.close()


GLANCE = '''const b = document.getElementById("county-glance"); if (!b) return null;
  return { text: b.innerText, open: b.querySelector(".glance-toggle").getAttribute("aria-expanded") === "true",
           lines: b.querySelector(".glance-lines").getClientRects().length > 0 };'''


def check_about_and_glance(c, page, buttons):
    """"About this map" is about the map on screen; County at a glance is folded except on the Drought Monitor."""
    about, folded = {}, []
    for b in buttons:
        show(page, topic=b['topic'], view=b['key'], fips=CALLAWAY)
        page.wait_for_timeout(40)
        about[b['key']] = js(page, 'return document.getElementById("sidebar-note").textContent;')
        glance = js(page, GLANCE)
        if not glance or glance['open'] != (b['key'] == 'dm') or b['key'] != 'dm' and names_dm(glance['text']):
            folded.append((b['key'], glance))
    note = 'For awareness only. Data are provisional.'
    thin = [k for k, text in about.items() if note not in text or len(text) < 150 or 'search button' in text]
    c.check('every view: "About this map" says what that map shows', not thin, thin)
    c.check('County at a glance is open on the Drought Monitor and one line, with none of its words, on every other view',
            not folded, folded[:3])
    if {'dm', 'p30', 'r7'} <= {b['key'] for b in buttons}:
        show(page, topic='Rain', view='p30')
        page.click('#county-glance .glance-toggle')
        opened = js(page, GLANCE)
        show(page, topic='Rain', view='r7')
        kept = js(page, GLANCE)
        page.click('#county-glance .glance-toggle')
        show(page, topic='Drought', view='dm')
        closed = js(page, GLANCE)
        c.check('the reader\'s choice to open or fold it holds on the next views',
                opened['lines'] and kept['lines'] and not closed['lines'], [opened, kept, closed])


# ---------------------------------------------------------------- on the real page
COUNTY_AT = '''const m = window.droughtMap; const f = (await (await fetch("data/counties.geojson")).json()).features
    .find((x) => x.properties.fips === "%s").properties;
  const p = m.project([f.cx, f.cy]); const r = m.getContainer().getBoundingClientRect();
  return { x: r.left + p.x, y: r.top + p.y };'''
TIP = '''const t = document.querySelector(".hover-tip"); return t && !t.hidden ? t.innerText : "";'''
CARDS = '''return { take: document.getElementById("take").innerText, nums: document.getElementById("nums").innerText,
  title: document.getElementById("chart-title").innerText };'''


def names_dm(text):
    low = text.lower()
    return [w for w in NOT_ABOUT_DM if w in low.split() or (' ' in w and w in low)]


# The hover box, the point it is about, the open map between the cards and what floats on it, all in window pixels.
BOXES = '''const box = (el) => { const r = el.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; };
  const shown = (s) => [...document.querySelectorAll(s)].filter((el) => el.getClientRects().length).map(box);
  const tip = document.querySelector(".hover-tip");
  return { tip: tip && !tip.hidden ? box(tip) : null, text: tip && !tip.hidden ? tip.innerText : "",
           open: shown("#map-open")[0], buttons: shown(".map-card, .numbers-btn, .attribution"), cards: shown("#story-card, #data-card, #dock, #views-row"),
           window: [0, 0, innerWidth, innerHeight] };'''
# The county lit up (its hover state), and what the chart's pointer marks strongly: an outlined county or a ringed site.
LIT = '''const m = window.droughtMap; return [...new Set(m.querySourceFeatures("counties").map((f) => f.properties.fips))]
  .filter((id) => m.getFeatureState({ source: "counties", id }).hover);'''
MARKED = '''const p = window.droughtMap.getSource("pointed").serialize().data; return p.properties && p.properties.fips ? [p.properties.fips] : [];'''
RING = '''const p = window.droughtMap.getSource("pointed").serialize().data; return p.properties && p.properties.ring ? p.geometry.coordinates : null;'''
DOCK_TIP = '''const t = document.querySelector(".dock-tip"); return t && !t.hidden ? t.innerText : "";'''
EDGES = {'29005': 'Atchison', '29045': 'Clark', '29163': 'Pike', '29155': 'Pemiscot', '29119': 'McDonald', CALLAWAY: 'Callaway'}


def overlap(a, b):
    return min(a[2], b[2]) - max(a[0], b[0]) > 1 and min(a[3], b[3]) - max(a[1], b[1]) > 1


def inside(a, b):
    return a[0] >= b[0] - 1 and a[1] >= b[1] - 1 and a[2] <= b[2] + 1 and a[3] <= b[3] + 1


def county_at(page, fips):
    return page.evaluate(f'async () => {{ {COUNTY_AT % fips} }}')


def point_at(page, at):
    page.mouse.move(at['x'] - 3, at['y'])
    page.mouse.move(at['x'], at['y'], steps=3)
    page.wait_for_timeout(200)


def open_view(page, base, topic, view, extra=''):
    page.goto('about:blank')
    page.goto(f'{base}#topic={topic}&view={view}{extra}')
    page.wait_for_selector('html[data-features]', timeout=90000)
    settle(page)
    wait_map_idle(page, 60)


def check_page(c, browser, base, meta, only, out):
    errors = []
    page = new_page(browser, {'width': 1440, 'height': 900}, errors)
    hover = fetch(base, 'hover.json')
    for button in meta['view_buttons']:
        view = button['key']
        if only and view not in only:
            continue
        open_view(page, base, button['topic'], view)
        at = county_at(page, CALLAWAY)
        point_at(page, at)
        tip = js(page, TIP)
        c.check(f'{view}: pointing at Callaway County shows a hover box', bool(tip), tip)
        if view not in MAY_NAME_DM:
            c.check(f'{view}: the hover box is about this view, not the Drought Monitor', tip and not names_dm(tip), tip)
        if view in hover and 'Callaway' in tip:      # a well in the middle of the county answers for itself
            c.check(f'{view}: the hover box ends with the dataset and its date', tip.splitlines()[-1:] == [hover[view]['what']],
                    [tip, hover[view]['what']])
        page.screenshot(path=os.path.join(out, f'page-{view}.png'))
        if 'Callaway' in tip:
            page.mouse.click(at['x'], at['y'])
            page.wait_for_timeout(350)
            after = js(page, TIP)
            c.check(f'{view}: a click on the county keeps what the map says there', 'Callaway' in after and after == tip, after)
        cards = js(page, CARDS)
        if view not in MAY_NAME_DM:
            # An observer's own words may name a drought category; they are quoted in the newest report.
            nums = cards['nums'].split('Most recent')[0] if view == 'reports' else cards['nums']
            c.check(f'{view}: the paragraph and the numbers are about this dataset, not the Drought Monitor',
                    not names_dm(cards['take'] + ' ' + nums), (names_dm(cards['take']), names_dm(nums)))
    for name, step in (('p30', check_hover_place), ('p30', check_click_keeps_the_map), ('dm', check_look_back_hover),
                       ('soil', check_chart_link), ('flow', check_chart_link_to_site), ('change', check_change_mode),
                       ('soil', check_phone_taps), ('plan', check_low_phone)):
        if only and name not in only:
            continue
        try:
            step(c, browser, page, base, out, errors)
        except Exception as error:      # a step that stops counts as a failure; the others still run
            c.check(f'{step.__name__} ran to its end', False, repr(error)[:300])
    c.check('the page: no console errors', not errors, errors[:4])
    page.context.close()


def check_hover_place(c, browser, page, base, out, errors):
    """The hover box stays inside the open map, off its buttons and clear of the pointer, also at the state's edges and
    once a click has added buttons."""
    open_view(page, base, 'Rain', 'p30')
    bad = []
    for fips, name in EDGES.items():
        at = county_at(page, fips)
        point_at(page, at)
        for step in ('pointing', 'after a click'):
            b = js(page, BOXES)
            under = b['tip'] and b['tip'][0] <= at['x'] <= b['tip'][2] and b['tip'][1] <= at['y'] <= b['tip'][3]
            if not b['tip'] or name not in b['text'] or not inside(b['tip'], b['open']) or under \
                    or any(overlap(b['tip'], box) for box in b['buttons']):
                bad.append((name, step, b))
            if step == 'pointing':
                page.mouse.click(at['x'], at['y'])
                page.wait_for_timeout(300)
    c.check('hover box: inside the open map, off its buttons and clear of the pointer, at every edge of the state', not bad, bad[:2])
    page.keyboard.press('Escape')
    page.wait_for_timeout(100)
    c.check('hover box: Esc takes it away', js(page, TIP) == '')


COUNTY_BOX = '''const m = window.droughtMap; const [w, s, e, n] = %s;
  const a = m.project([w, n]); const b = m.project([e, s]); const r = m.getContainer().getBoundingClientRect();
  return [r.left + a.x, r.top + a.y, r.left + b.x, r.top + b.y];'''
# Counties at the corners of the state, next to the phone's top card, the tool buttons, the "Numbers" button and the credits.
AT_RISK = {'29189': 'St. Louis County', '29510': 'St. Louis City', '29147': 'Nodaway', '29227': 'Worth', '29119': 'McDonald',
           '29155': 'Pemiscot'}


def covered(page, bbox):
    """The cards and buttons that lie over a county's box, once the map has settled."""
    page.wait_for_timeout(900)
    wait_until(page, 'return !window.droughtMap.isMoving();', 10, 'the map to stop')
    size, b = js(page, COUNTY_BOX % json.dumps(bbox)), js(page, BOXES)
    return size, [box for box in b['cards'] + b['buttons'] if overlap(size, box)]


def check_click_keeps_the_map(c, browser, page, base, out, errors):
    """On a desktop a click on a county never moves the map (the owner's rule), also where the county reaches under a
    card or the tool buttons."""
    open_view(page, base, 'Rain', 'p30')
    camera = 'const m = window.droughtMap; const c = m.getCenter(); return [c.lng, c.lat, m.getZoom()];'
    home, bad = js(page, camera), []
    for fips, name in {**AT_RISK, CALLAWAY: 'Callaway'}.items():
        at = county_at(page, fips)
        page.mouse.click(at['x'], at['y'])
        page.wait_for_timeout(600)     # longer than the wait and the pan a phone has here (map-select.js)
        moved = max(abs(a - b) for a, b in zip(js(page, camera), home))
        if moved > 1e-6 or f'county={fips}' not in js(page, 'return location.hash;'):
            bad.append((name, moved))
    c.check('a click on a county never moves the map', not bad, bad[:3])


def check_look_back_hover(c, browser, page, base, out, errors):
    """While the look-back shows a past week, the hover box gives that week's category."""
    open_view(page, base, 'Drought', 'dm')
    page.locator('.playback-range').evaluate('(el) => { el.value = "5"; el.dispatchEvent(new Event("input", { bubbles: true })); }')
    page.wait_for_timeout(300)
    point_at(page, county_at(page, CALLAWAY))
    weekly = fetch(base, 'dm_weekly.json')
    category = weekly['county_worst'][CALLAWAY][5]
    year, month, day = weekly['weeks'][5].split('-')
    want = [weekly['names'][category] if category >= 0 else 'No drought',
            f"{'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()[int(month) - 1]} {int(day)}, {year}"]
    tip = js(page, TIP)
    c.check(f'look-back: the hover box gives the category of the week on the map ({want[0]}, {want[1]})',
            all(w in tip for w in want), tip)


def soon(page, expression, seconds=10):
    """Waits until a condition on the page holds (a slow machine draws the map for seconds at a time). False if it never does."""
    for _ in range(seconds * 5):
        if js(page, f'return !!({expression});'):
            return True
        page.wait_for_timeout(200)
    return False


TIP_SHOWN = '(document.querySelector(".dock-tip") || { hidden: true }).hidden === false'


def merged(page, view, what):
    """True when the view has its own chart; otherwise a note says what was not tested."""
    if js(page, DOCK_NOW)['tailored']:
        return True
    print(f'note  {view} has no chart of its own yet: {what} not tested')
    return False


def check_chart_link(c, browser, page, base, out, errors):
    """Pointing at a county's column lights the county on the map and the other way round; a click picks it."""
    open_view(page, base, 'Drought', 'soil')
    if not merged(page, 'soil', 'the link between chart and map'):
        return
    names = {f['properties']['fips']: f['properties']['county_name'] for f in fetch(base, 'counties.geojson')['features']}
    box = page.locator('#chart').bounding_box()
    for share in (0.3, 0.7):
        x, y = box['x'] + share * box['width'], box['y'] + box['height'] * 0.5
        page.mouse.move(x - 2, y)
        page.mouse.move(x, y, steps=2)
        soon(page, TIP_SHOWN)
        page.wait_for_timeout(200)
        lit, tip = js(page, LIT), js(page, DOCK_TIP)
        c.check(f'chart to map: pointing at a column lights its county ({tip.splitlines()[0] if tip else "no tooltip"})',
                len(lit) == 1 and names[lit[0]].replace(' County', '') in tip, [lit, tip])
        marked = js(page, MARKED)
        c.check('chart to map: with the strong outline of a picked county', marked == lit, [marked, lit])
    page.mouse.move(720, 40)
    page.wait_for_timeout(200)
    marked = js(page, MARKED)
    c.check('chart to map: leaving the chart puts the county out and the tooltip away',
            not js(page, LIT) and not js(page, DOCK_TIP) and not marked, marked)
    point_at(page, county_at(page, CALLAWAY))
    place = js(page, 'return window.Chart.getChart(document.getElementById("chart")).$mapPlace;')
    c.check('map to chart: pointing at a county marks its column', place == {'fips': CALLAWAY}, place)
    page.mouse.move(x - 2, y)
    page.mouse.move(x, y, steps=2)
    page.wait_for_timeout(200)
    lit = js(page, LIT)
    page.mouse.click(x, y)
    c.check('chart to map: a click on a column picks its county', bool(lit) and soon(page, f'location.hash.includes("county={lit[0]}")'), lit)


def check_chart_link_to_site(c, browser, page, base, out, errors):
    """Pointing at a streamgage's dot rings it on the map, as a picked one is ringed."""
    open_view(page, base, 'Streams', 'flow')
    if not merged(page, 'flow', 'the ring around a streamgage'):
        return
    spots = {f['properties']['site_name']: f['geometry']['coordinates'] for f in fetch(base, 'gages.geojson')['features']}
    dot = js(page, '''const c = window.Chart.getChart(document.getElementById("chart")); const r = c.canvas.getBoundingClientRect();
      const set = c.data.datasets.findIndex((d, i) => c.getDatasetMeta(i).data.length > 20); const marks = c.getDatasetMeta(set).data;
      const p = marks[Math.floor(marks.length / 3)]; return [r.left + p.x, r.top + p.y];''')
    page.mouse.move(dot[0] - 2, dot[1])
    page.mouse.move(*dot, steps=2)
    soon(page, TIP_SHOWN)
    page.wait_for_timeout(300)
    tip, ring = js(page, DOCK_TIP), js(page, RING)
    page.screenshot(path=os.path.join(out, 'chart-points-at-gage.png'))
    want = next((at for name, at in spots.items() if name in tip), None)
    c.check(f'chart to map: pointing at a dot rings its streamgage ({tip.splitlines()[0] if tip else "no tooltip"})',
            bool(ring and want) and max(abs(a - b) for a, b in zip(ring, want)) < 0.01, [tip, ring, want])
    page.mouse.move(720, 40)
    page.wait_for_timeout(200)
    c.check('chart to map: leaving the chart takes the ring away', not js(page, RING))


PRINTED = '''const p = document.getElementById("print-report"); const t = (s) => [...p.querySelectorAll(s)].map((e) => e.textContent.trim()).join(" | ");
  return { view: t(".pr-view"), legend: t(".pr-legend"), hero: t(".pr-hero"), note: t(".pr-chart-note"), nums: t(".pr-nums"), chart: t(".pr-chart-title"),
           fills: [...new Set([...p.querySelectorAll(".pr-map-svg path")].map((e) => e.getAttribute("fill")).filter((f) => /^#/.test(f || "")))] };'''


def check_change_mode(c, browser, page, base, out, errors):
    """Better or worse puts its own chart in the dock, and takes it away again however it ends."""
    week = fetch(base, 'dm_weekly.json')['weeks'][-5]
    open_view(page, base, 'Drought', 'dm', f'&change={week}')
    view = "async () => (await import('./js/chart-panel.js')).currentChartView()"
    c.check('Better or worse: the dock follows the mode', page.evaluate(view) == 'change')
    about = 'return document.getElementById("sidebar-note").textContent;'
    c.check('Better or worse: "About this map" is about its map', 'A step is one category' in js(page, about), js(page, about)[:160])
    page.wait_for_timeout(600)          # the print module reads its files
    for _ in range(2):                  # twice: the second page must not pick up the first one's words
        js(page, 'window.dispatchEvent(new Event("beforeprint")); return 1;')
    paper = js(page, PRINTED)
    c.check('Better or worse: the printed page is all about the change: map colors, legend, words, numbers and chart',
            'Better or worse' in paper['view'] and paper['legend'].startswith('Better or worse') and 'D4' not in paper['legend']
            and paper['hero'].count('last 4 weeks') == 1 and not {'#FFFF00', '#FCD37F', '#FFAA00', '#E60000', '#730000'} & set(paper['fills'])
            and {'#80CDC1', '#01665E', '#D9D9D9', '#DFC27D', '#A6611A'} & set(paper['fills'])
            and paper['chart'] == js(page, DOCK_NOW)['title'] and 'lick' not in paper['note'], paper)
    if merged(page, 'Better or worse', 'its chart'):
        now = js(page, DOCK_NOW)
        c.check('Better or worse: its own chart, without the look-back, Compare and their handle',
                now['chart'] and not now['modes'] and not now['scrub'], now)
    page.click('#view-pills .pill[data-key="dm"]')
    settle(page)
    now = js(page, DOCK_NOW)
    c.check('Better or worse: ending it brings the Drought Monitor chart and its handle back',
            page.evaluate(view) == 'dm' and not now['tailored'] and now['modes'] and now['scrub']
            and 'A step is one category' not in js(page, about), now)
    page.click('#views-row .change-toggle')
    page.click('#topic-pills .pill[data-key="Rain"]')
    settle(page)
    page.wait_for_timeout(300)
    now = js(page, DOCK_NOW)
    c.check('Better or worse: another topic ends it and shows that view\'s chart',
            page.evaluate(view) == 'p30' and now['tailored'] and 'Drought Monitor' not in now['title'], now)


def check_phone_taps(c, browser, _, base, out, errors):
    """On a phone: a tap shows what the map says beside the county, never over it or a card, and the county itself is clear
    of them too; the next tap elsewhere takes the box away; the first tap on a chart's bar points, the second picks."""
    page = new_page(browser, {'width': 390, 'height': 844}, errors, has_touch=True, is_mobile=True, device_scale_factor=2)
    open_view(page, base, 'Rain', 'p30')
    boxes = {f['properties']['fips']: f['properties']['bbox'] for f in fetch(base, 'counties.geojson')['features']}
    bad = []
    hidden = []
    tools = js(page, 'return document.querySelector(".map-card").getBoundingClientRect().height;')
    for fips in (CALLAWAY, '29091', '29163', *AT_RISK):
        at = county_at(page, fips)
        page.touchscreen.tap(at['x'], at['y'])
        size, over = covered(page, boxes[fips])
        b = js(page, BOXES)
        page.screenshot(path=os.path.join(out, f'phone-tap-{fips}.png'))
        if over:
            hidden.append((fips, size, over))
        if not b['tip'] or not inside(b['tip'], b['window']) or overlap(b['tip'], size) \
                or any(overlap(b['tip'], box) for box in b['cards'] + b['buttons']):
            bad.append((fips, b, size))
    c.check('phone: a tap shows the hover box beside the county, clear of it, of the cards and of the buttons', not bad, bad[:2])
    c.check('phone: the tapped county is clear of the cards and the buttons', not hidden, hidden[:3])
    c.check('phone: the tool buttons take no more room once a county is picked',
            js(page, 'return document.querySelector(".map-card").getBoundingClientRect().height;') == tools, tools)
    at = county_at(page, fips)
    page.touchscreen.tap(at['x'], at['y'])
    page.wait_for_timeout(500)
    c.check('phone: a second tap returns to statewide and takes the box away',
            js(page, TIP) == '' and 'county=' not in js(page, 'return location.hash;'), js(page, TIP))
    page.touchscreen.tap(at['x'], at['y'])
    page.wait_for_timeout(500)
    shown = js(page, TIP)
    title = page.locator('#chart-title').bounding_box()
    page.touchscreen.tap(title['x'] + 60, title['y'] + 8)
    page.wait_for_timeout(300)
    c.check('phone: a tap elsewhere takes the box away', shown and js(page, TIP) == '', [shown, js(page, TIP)])
    open_view(page, base, 'Drought', 'soil')
    if merged(page, 'soil', 'taps on the chart'):
        box = page.locator('#chart').bounding_box()
        x, y = box['x'] + 0.45 * box['width'], box['y'] + box['height'] * 0.5
        page.touchscreen.tap(x, y)
        soon(page, TIP_SHOWN)
        page.wait_for_timeout(500)
        first = [js(page, DOCK_TIP), js(page, LIT), js(page, 'return location.hash;')]
        page.screenshot(path=os.path.join(out, 'phone-tap-chart.png'))
        c.check('phone: the first tap on a column shows its tooltip and lights its county, and picks nothing',
                'Tap again' in first[0] and len(first[1]) == 1 and 'county=' not in first[2], first)
        page.touchscreen.tap(x + 3, y)
        soon(page, 'location.hash.includes("county=")')
        c.check('phone: the second tap picks that county', bool(first[1]) and f'county={first[1][0]}' in js(page, 'return location.hash;'),
                js(page, 'return location.hash;'))
    page.context.close()


def check_low_phone(c, browser, _, base, out, errors):
    """A phone with its browser's bars on screen: the map's buttons lie over no card, and the map keeps some room."""
    page = new_page(browser, {'width': 375, 'height': 667}, errors, has_touch=True, is_mobile=True)
    for topic, view, extra in (('Drought', 'plan', f'&county={CALLAWAY}'), ('Streams', 'flow', '')):   # the tallest cards
        open_view(page, base, topic, view, extra)
        for width, height, least in ((375, 667, 100), (390, 664, 100), (360, 640, 60)):
            page.set_viewport_size({'width': width, 'height': height})
            page.wait_for_timeout(600)
            b = js(page, BOXES)
            over = [(x, card) for x in b['buttons'] for card in b['cards'] if min(x[2], card[2]) - max(x[0], card[0]) > 4
                    and min(x[3], card[3]) - max(x[1], card[1]) > 4]
            c.check(f'phone {width} x {height}, {view}: no button of the map lies over a card, and the map keeps {least} px',
                    not over and b['open'][3] - b['open'][1] >= least, [over, b['open']])
        page.screenshot(path=os.path.join(out, f'phone-low-{view}.png'))
    page.context.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--base', required=True)
    parser.add_argument('--out', default='shots')
    parser.add_argument('--only', help='comma-separated view keys')
    parser.add_argument('--part', choices=['charts', 'dock', 'page'],
                        help='only the charts, only the dock on the page (both fast, no map) or only the page with its map')
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)
    only = args.only.split(',') if args.only else None
    meta = fetch(args.base, 'meta.json')
    c = Checks()
    with sync_playwright() as p:
        browser = launch(p)
        if args.part in (None, 'charts'):
            page = open_lab(browser, args.base)
            lab = Lab(page)
            views = [v for v in dock_views(lab) if not only or v in only]
            check_all_places(c, lab, views)
            check_own(c, lab, args.base, views)
            page.context.close()
            check_drawn(c, browser, args.base, views, args.out)
            check_words(c, browser, args.base, views)
        if args.part in (None, 'dock'):
            no_map = p.chromium.launch(args=NO_MAP)
            check_dock(c, no_map, browser, args.base, meta, only, args.out)
            no_map.close()
        if args.part in (None, 'page'):
            check_page(c, browser, args.base, meta, only, args.out)
        browser.close()
    print(f'\n{c.passed} passed, {len(c.failed)} failed')
    for name in c.failed:
        print(f'  failed: {name}')
    return 1 if c.failed else 0


if __name__ == '__main__':
    sys.exit(main())
