"""Browser test of the "How rare is this" map view (feature F5: pipeline/features/f_rare.py, site/js/features/rare.js).

It checks, at 1400x875, 1280x800 and 390x844: the Drought tab button (mouse and keyboard), the county colors against
views/rare.json and the legend, the county tooltip line, the rail numbers (no overflow), and the Palmer chart since
1895 (its file loads only when the view opens, decade labels, shaded spells at least 2 px wide with labels that do
not overlap, the tooltip "Nov 1953" / "Palmer index: -6.29", and how fast it draws); also the owner's rules (no map
movement on a click, hover names, a pop-up never covers the clicked county), no console errors and no NaN, null,
undefined or None on screen. Screenshots go to --out.

Usage (from the repository root, with the site served locally):
    python3 -m http.server 8825 --directory site &
    python3 tests/ui_feature_rare.py --base http://127.0.0.1:8825/ --out /tmp/ui-rare

Exit code 0 when every check passes, 1 otherwise.
"""
import argparse
import json
import os
import re
import sys
import time

from playwright.sync_api import sync_playwright

from ui_smoke import (Checks, launch, new_page, js, wait_until, wait_map_idle, text_of, current_hash,
                      bad_text, screen_point, county_center, camera, selected_fips, FAILED_ANSWERS, POPUP_OVER)

VIEW = 'rare'
CHART_FILE = 'charts/rare_palmer.json'
BOONE, HOWELL, STATEWIDE = '29019', '29091', '29000'
VIEWPORTS = [('desktop', {'width': 1400, 'height': 875}), ('laptop', {'width': 1280, 'height': 800}),
             ('phone', {'width': 390, 'height': 844})]
CHART_MS = 3000        # from the click reaching the page to a drawn chart, file included (local server, busy machine)
AFTER_FILE_MS = 1500   # from the file's arrival to the drawn chart (reading the file, drawing it, and the map's work)
PARSE_MS = 500         # reading the 1 MB chart file (JSON.parse): 74 to 200 ms measured on Dec 22 with five other
                       # browser tests and pipelines running on the test machine
REDRAW_MS = 300        # one redraw of the drawn chart
START_S = 120          # page start and map drawing on a busy test machine (the smoke test allows 30-40 s)


# ---------------------------------------------------------------------------------------------- page probes
# The drawn chart: kind, number of values (before Chart.js thins the line), first value, axis labels with their pixels.
CHART_STATE = '''
  const canvas = document.getElementById("chart");
  const c = window.Chart.getChart(canvas);
  if (!c || canvas.hidden) return null;
  const ds = c.data.datasets[0];
  const values = ds._data || ds.data;
  return { type: c.config.type, label: ds.label, count: values.length, first: values[0].y,
           ticks: c.scales.x.ticks.map((t) => ({ label: t.label, px: c.scales.x.getPixelForValue(t.value) })) };'''

# Redraws the chart once while recording the shaded spells (fillRect in the marks' gray) and their labels (text drawn
# above the plot), and times that redraw.
MARKS_DRAWN = '''
  const c = window.Chart.getChart(document.getElementById("chart"));
  const ctx = c.ctx; const rects = []; const labels = [];
  const fillRect = ctx.fillRect; const fillText = ctx.fillText;
  ctx.fillRect = function (x, y, w, h) {
    if (String(this.fillStyle).replace(/\\s/g, "") === "rgba(76,88,104,0.13)") rects.push({ x, w });
    return fillRect.apply(this, arguments);
  };
  ctx.fillText = function (text, x, y) {
    // the spell labels: 10 px, set on their bottom line (the axis labels are 11 px)
    if (this.textBaseline === "bottom" && this.font.startsWith("10px")) {
      const w = this.measureText(text).width;
      labels.push({ text, left: x - w / 2, right: x + w / 2 });
    }
    return fillText.apply(this, arguments);
  };
  const t = performance.now();
  c.draw();
  const ms = performance.now() - t;
  ctx.fillRect = fillRect; ctx.fillText = fillText;
  return { rects, labels, ms };'''

# Moves the pointer onto the chart at the middle of a month and returns the tooltip's title and line.
TOOLTIP_AT = '''
  const canvas = document.getElementById("chart"); const c = window.Chart.getChart(canvas);
  const day = Date.UTC({year}, {month}, 15) / 86400000;
  const r = canvas.getBoundingClientRect();
  return {{ x: r.left + c.scales.x.getPixelForValue(day), y: r.top + (c.chartArea.top + c.chartArea.bottom) / 2 }};'''
TOOLTIP_TEXT = '''
  const c = window.Chart.getChart(document.getElementById("chart"));
  const t = c.tooltip;
  return t && t.opacity > 0 ? { title: (t.title || []).join(" "), line: ((t.body || [])[0] || { lines: [] }).lines.join(" ") } : null;'''
# The tooltip's own wording for one month of the file (its callbacks), whatever point the thinned line keeps there.
def tooltip_words(page, index, value):
    return js(page, 'const c = window.Chart.getChart(document.getElementById("chart"));'
                    'const cb = c.options.plugins.tooltip.callbacks;'
                    f'return {{ title: cb.title([{{ raw: {{ i: {index} }} }}]),'
                    f' line: cb.label({{ dataset: {{ label: "Palmer index" }}, raw: {{ y: {json.dumps(value)} }} }}) }};')


# Before a click: notes the time, then watches every frame for the chart with the whole record.
WATCH_CHART = '''
  // the map's tiles fill the browser's list of downloads (250 by default): empty it so the chart file is listed
  performance.clearResourceTimings();
  performance.setResourceTimingBufferSize(5000);
  window.__rare = { t0: null, ready: null };
  // the clock starts when the click reaches the page (Playwright's click itself waits for the button to settle)
  document.addEventListener("click", () => { window.__rare.t0 = performance.now(); }, { capture: true, once: true });
  const tick = () => {
    const canvas = document.getElementById("chart"); const c = window.Chart.getChart(canvas);
    const ds = c && !canvas.hidden && c.data.datasets[0]; const values = ds && (ds._data || ds.data);
    if (values && values.length === {count} && values[0].y === {first}) { window.__rare.ready = performance.now(); return; }
    requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);'''
# After it: click to drawn chart, the file's download, and its arrival to the drawn chart (ms).
CHART_TIMES = '''
  const e = performance.getEntriesByType("resource").filter((x) => x.name.endsWith("{file}")).pop();
  const w = window.__rare;
  return w && w.ready && e ? { total: w.ready - w.t0, download: e.responseEnd - e.startTime,
                               after_file: w.ready - e.responseEnd, bytes: e.decodedBodySize } : null;'''

# Reading the chart file: milliseconds of JSON.parse on its text.
PARSE_TIME = '''
  return fetch("data/{file}").then((r) => r.text()).then((text) => {
    const t = performance.now(); JSON.parse(text); return performance.now() - t; });'''

# Where each labeled spell of the file would put its label: {label: [left, right]} in canvas pixels (the middle of the
# spell, kept inside the canvas, as the chart does).
LABEL_SPOTS = '''
  const c = window.Chart.getChart(document.getElementById("chart"));
  const ctx = c.ctx; ctx.save(); ctx.font = "10px " + getComputedStyle(document.body).fontFamily;
  const day = (y, m) => Date.UTC(y, m, 1) / 86400000;
  const out = {};
  for (const mark of {marks}) {
    if (!mark.label) continue;
    const [y1, m1] = mark.from.split("-").map(Number); const [y2, m2] = mark.to.split("-").map(Number);
    const center = (c.scales.x.getPixelForValue(day(y1, m1 - 1)) + c.scales.x.getPixelForValue(day(y2, m2))) / 2;
    const w = ctx.measureText(mark.label).width;
    const kept = Math.min(Math.max(center, w / 2 + 1), c.width - w / 2 - 1);
    out[mark.label] = [kept - w / 2, kept + w / 2];
  }
  ctx.restore();
  return out;'''

# The fill color the map gives each county in the view: {fips: color}.
MAP_COLORS = '''
  const fill = window.droughtMap.getPaintProperty("view-rare", "fill-color");
  const out = {};
  if (Array.isArray(fill)) for (let i = 2; i < fill.length - 1; i += 2) out[fill[i]] = fill[i + 1];
  return out;'''

LEGEND_ITEMS = '''
  return [...document.querySelectorAll("#legend td")].map((td) => {
    const box = td.querySelector("span");
    return [getComputedStyle(box).backgroundColor, td.textContent.trim()];
  });'''

RAIL_FIT = '''
  return ["nums", "chart-title", "chart-note"].map((id) => {
    const e = document.getElementById(id); const box = e.getBoundingClientRect();
    const cells = [...e.querySelectorAll("td")].filter((td) => td.getBoundingClientRect().right > box.right + 1);
    return { id, wide: e.scrollWidth - e.clientWidth, tall: e.scrollHeight - e.clientHeight, cut: cells.length };
  });'''


def rgb(hex_color):
    h = hex_color.lstrip('#')
    return f'rgb({int(h[0:2], 16)}, {int(h[2:4], 16)}, {int(h[4:6], 16)})'


def chart_ready(page, count, first=None):
    """True once the chart shows the whole record (and, when given, this first value)."""
    state = js(page, CHART_STATE)
    return bool(state and state['count'] == count and (first is None or state['first'] == first))


def wait_chart(page, count, first=None, timeout=15):
    end = time.time() + timeout
    while time.time() < end:
        if chart_ready(page, count, first):
            return True
        time.sleep(0.02)
    return False


def open_slowly(page, base, hash_=''):
    """open_site with room for a busy test machine (other pipelines and browsers running beside this test)."""
    page.goto(base + hash_)
    wait_until(page, 'return document.documentElement.dataset.ready === "true";', START_S, 'the page to start')
    wait_map_idle(page, START_S)


# ---------------------------------------------------------------------------------------------- the checks
def test_desktop(c, page, base, out, data):
    """1400x875: button, lazy chart file, chart, marks, tooltip, speed, map colors, legend, hover, clicks."""
    chart, view = data['chart'], data['view']
    requests = []
    page.on('request', lambda r: requests.append(r.url) if r.url.endswith(CHART_FILE) else None)
    open_slowly(page, base, '#topic=Drought&view=dm')
    labels = [p.inner_text().strip() for p in page.locator('#view-pills .pill').all()]
    c.check('desktop: "How rare is this" is the Drought button after Evaporative demand',
            labels[labels.index('Evaporative demand') + 1] == 'How rare is this', labels)
    time.sleep(0.5)
    c.check('desktop: the chart file is not loaded before the view opens', not requests, requests)

    # Open the view and time it until the whole record is drawn.
    first = chart['places'][STATEWIDE]['Palmer index'][0]
    js(page, WATCH_CHART.replace('{count}', str(len(chart['weeks']))).replace('{first}', json.dumps(first)))
    page.click(f'#view-pills .pill[data-key="{VIEW}"]')
    drawn = wait_chart(page, len(chart['weeks']), first, timeout=30)
    try:
        wait_until(page, 'return !!(window.__rare && window.__rare.ready);', 30, 'the timing watcher')
    except TimeoutError:
        pass
    times = js(page, CHART_TIMES.replace('{file}', CHART_FILE)) or {}
    loads = len(requests)
    times['parse'] = js(page, PARSE_TIME.replace('{file}', CHART_FILE))   # fetches the file once more, to time JSON.parse
    c.check('desktop: opening the view draws the Palmer chart since 1895', drawn)
    c.check(f'desktop: chart drawn within {CHART_MS} ms of the click, file included',
            times.get('total', CHART_MS) < CHART_MS, times)
    c.check(f'desktop: chart drawn within {AFTER_FILE_MS} ms of the file\'s arrival',
            times.get('after_file', AFTER_FILE_MS) < AFTER_FILE_MS, times)
    c.check(f'desktop: the chart file is read in under {PARSE_MS} ms', (times.get('parse') or PARSE_MS) < PARSE_MS, times)
    c.check('desktop: the chart file is loaded once, when the view opens', loads == 1, requests)
    wait_map_idle(page, START_S)
    state = js(page, CHART_STATE)
    c.check('desktop: a line chart of the Palmer index', state['type'] == 'line' and state['label'] == 'Palmer index',
            state['type'])
    years = [int(t['label']) for t in state['ticks'] if re.fullmatch(r'\d{4}', str(t['label']))]
    gaps = [b['px'] - a['px'] for a, b in zip(state['ticks'], state['ticks'][1:])]
    c.check('desktop: date axis labeled by decades (every 10 or 20 years)',
            len(years) >= 4 and len(years) == len(state['ticks'])
            and len({b - a for a, b in zip(years, years[1:])}) == 1 and (years[1] - years[0]) in (10, 20)
            and all(y % 10 == 0 for y in years), [t['label'] for t in state['ticks']])
    c.check('desktop: axis labels at least 40 px apart', gaps and min(gaps) >= 40, gaps)

    # Shaded spells and their labels, as drawn.
    drawn_marks = js(page, MARKS_DRAWN)
    c.check('desktop: every shaded spell of the file is drawn', len(drawn_marks['rects']) == len(chart['marks']),
            f"{len(drawn_marks['rects'])} drawn, {len(chart['marks'])} in the file")
    c.check('desktop: every shaded spell is at least 2 px wide',
            drawn_marks['rects'] and min(r['w'] for r in drawn_marks['rects']) >= 1.99,
            [round(r['w'], 2) for r in drawn_marks['rects']])
    shown = sorted(drawn_marks['labels'], key=lambda l: l['left'])
    file_labels = {m['label'] for m in chart['marks'] if m['label']}
    c.check('desktop: spell labels come from the file and at least 3 fit',
            len(shown) >= 3 and all(l['text'] in file_labels for l in shown), [l['text'] for l in shown])
    c.check('desktop: spell labels do not overlap',
            all(b['left'] >= a['right'] for a, b in zip(shown, shown[1:])),
            [(l['text'], round(l['left']), round(l['right'])) for l in shown])
    ranked = sorted((m for m in chart['marks'] if m.get('priority')), key=lambda m: m['priority'])
    spots = js(page, LABEL_SPOTS.replace('{marks}', json.dumps(chart['marks'])))
    names = {l['text'] for l in shown}
    left_out_fairly = all(
        any(spots[b['label']][0] - 4 < spots[m['label']][1] and spots[m['label']][0] < spots[b['label']][1] + 4
            for b in ranked[:i] if b['label'] in names)
        for i, m in enumerate(ranked) if m['label'] not in names)
    c.check('desktop: the worst drought keeps its label, and a label is left out only where it would run into the '
            'label of a worse drought', ranked and ranked[0]['label'] in names and left_out_fairly,
            ([m['label'] for m in ranked], sorted(names)))
    c.check(f'desktop: one redraw of the chart takes under {REDRAW_MS} ms', drawn_marks['ms'] < REDRAW_MS,
            f"{drawn_marks['ms']:.0f} ms")
    print(f'      measured: {json.dumps(times)}; redraw {drawn_marks["ms"]:.1f} ms; '
          f'labels shown {[l["text"] for l in shown]}')

    # Tooltip: its words for November 1953 (statewide), and a real hover in 1953.
    index = chart['weeks'].index('1953-11-01')
    value = chart['places'][STATEWIDE]['Palmer index'][index]
    words = tooltip_words(page, index, value)
    c.check('desktop: tooltip reads "Nov 1953" and "Palmer index: -6.29" (two decimals, as in the rail)',
            words == {'title': 'Nov 1953', 'line': f'Palmer index: {value:.2f}'} and abs(value + 6.29) < 1e-9, words)
    point = js(page, TOOLTIP_AT.format(year=1953, month=10))
    page.mouse.move(point['x'], point['y'])
    time.sleep(0.3)
    tip = js(page, TOOLTIP_TEXT)
    ok = False
    if tip:
        m = re.fullmatch(r'([A-Z][a-z]{2}) (\d{4})', tip['title'])
        months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
        if m:
            key = f"{m.group(2)}-{months.index(m.group(1)) + 1:02d}-01"
            v = chart['places'][STATEWIDE]['Palmer index'][chart['weeks'].index(key)]
            ok = abs(int(m.group(2)) - 1953) <= 1 and tip['line'] == f'Palmer index: {v:.2f}'
    c.check('desktop: hovering the chart in 1953 shows that month and its value with two decimals', ok, tip)
    page.screenshot(path=f'{out}/rare-01-desktop-statewide-tooltip.png')
    page.mouse.move(5, 5)

    # The county colors on the map and the legend are the file's classes.
    colors = js(page, MAP_COLORS)
    expected = {f: view['classes'][i][0] for f, i in view['fips'].items() if i is not None}
    c.check('desktop: every ranked county has its class color on the map', colors == expected,
            f'{len(colors)} on the map, {len(expected)} in the file')
    c.check('desktop: the map view is shown', js(page, '''const m = window.droughtMap;
      return m.getLayoutProperty("view-rare", "visibility") === "visible"
        && m.getPaintProperty("view-rare", "fill-opacity") > 0
        && m.queryRenderedFeatures({ layers: ["view-rare"] }).length > 50;'''))
    legend = js(page, LEGEND_ITEMS)
    c.check('desktop: the legend lists the same colors and labels, in order',
            legend == [[rgb(col), label] for col, label in view['classes']], legend)
    c.check('desktop: the legend names the month and "since 1895"',
            re.search(r'How rare is this: Palmer index, \w+ \d{4}', text_of(page, '#legend')) is not None
            and 'since 1895' in text_of(page, '#legend'), text_of(page, '#legend'))

    # Hover: the county's name and its rank line from views/rare.json.
    p = screen_point(page, county_center(page, BOONE))
    page.mouse.move(p['x'], p['y'])
    time.sleep(0.3)
    tip = page.locator('.hover-tip')
    tip_text = tip.inner_text() if tip.is_visible() else ''
    c.check('desktop: hovering a county names it and gives its rank line',
            'Boone County' in tip_text and view['hover'][BOONE] in tip_text, tip_text)
    page.screenshot(path=f'{out}/rare-02-desktop-hover-boone.png')
    page.mouse.move(5, 5)

    # Click a county: the map stays put, the pop-up does not cover the spot, the rail and chart switch to it.
    before = camera(page)
    p = screen_point(page, county_center(page, HOWELL))
    loads = len(requests)
    start = time.time()
    page.mouse.click(p['x'], p['y'])
    switched = wait_chart(page, len(chart['weeks']), chart['places'][HOWELL]['Palmer index'][0], timeout=30)
    switch_ms = (time.time() - start) * 1000
    wait_map_idle(page, START_S)
    c.check('desktop: a county click leaves the map where it was', camera(page) == before, (before, camera(page)))
    c.check('desktop: the click selects the county', selected_fips(page) == HOWELL)
    covered = js(page, POPUP_OVER.format(*[json.dumps(p)] * 4)) if page.locator('.popup').is_visible() else False
    c.check('desktop: the pop-up does not cover the clicked county', not covered, p)
    c.check('desktop: the chart switches to the county (no new download)', switched and len(requests) == loads,
            f'{switch_ms:.0f} ms, {len(requests) - loads} new downloads')
    c.check(f'desktop: county chart drawn within {CHART_MS} ms of the click', switch_ms < CHART_MS, f'{switch_ms:.0f} ms')
    nums = text_of(page, '#nums')
    c.check('desktop: the rail shows the county\'s numbers',
            'How rare is this in Howell County' in nums and 'Palmer index, ' in nums
            and 'In drought since 2000' in nums, nums)
    c.check('desktop: the chart line names the county', text_of(page, '#chart-title').startswith('Howell County'))
    page.mouse.move(5, 5)
    page.screenshot(path=f'{out}/rare-03-desktop-howell.png')

    # Another view: the tooltip is the usual one again.
    page.click('#view-pills .pill[data-key="dm"]')
    wait_map_idle(page, START_S)
    p = screen_point(page, county_center(page, BOONE))
    page.mouse.move(p['x'], p['y'])
    time.sleep(0.3)
    tip_text = page.locator('.hover-tip').inner_text() if page.locator('.hover-tip').is_visible() else ''
    c.check('desktop: in other views the county tooltip is the usual one',
            'Boone County' in tip_text and view['hover'][BOONE] not in tip_text, tip_text)
    page.mouse.move(5, 5)
    bad = bad_text(page)
    c.check('desktop: no NaN, null, undefined or None on screen', not bad, bad)


def test_keyboard(c, page, base):
    """Arrow keys step to the view; Space on the focused button picks it."""
    open_slowly(page, base, '#topic=Drought&view=eddi')
    page.locator('body').click(position={'x': 150, 'y': 500})
    page.keyboard.press('ArrowRight')
    c.check('keyboard: Right arrow steps from Evaporative demand to How rare is this', f'view={VIEW}' in current_hash(page),
            current_hash(page))
    page.keyboard.press('ArrowLeft')
    c.check('keyboard: Left arrow steps back', 'view=eddi' in current_hash(page), current_hash(page))
    page.focus(f'#view-pills .pill[data-key="{VIEW}"]')
    page.keyboard.press('Space')
    c.check('keyboard: Space on the focused button opens the view', f'view={VIEW}' in current_hash(page)
            and text_of(page, '#view-current') == 'How rare is this', current_hash(page))


def test_rail_fit(c, browser, base, out, errors, name, viewport, data):
    """The rail numbers, chart line and note fit their boxes for statewide, Boone and Howell."""
    phone = viewport['width'] < 600
    extra = {'has_touch': True, 'is_mobile': True} if phone else {}
    page = new_page(browser, viewport, errors, **extra)
    page.set_default_timeout(120000)
    count = len(data['chart']['weeks'])
    for fips in (STATEWIDE, BOONE, HOWELL):
        county = '' if fips == STATEWIDE else f'&county={fips}'
        open_slowly(page, base, f'#topic=Drought&view={VIEW}{county}')
        c.check(f'{name}: chart drawn for {fips}',
                wait_chart(page, count, data['chart']['places'][fips]['Palmer index'][0], timeout=30))
        fit = js(page, RAIL_FIT)
        c.check(f'{name}: rail numbers, chart line and note fit ({fips})',
                all(f['wide'] <= 1 and f['tall'] <= 1 and f['cut'] == 0 for f in fit), fit)
        if phone:
            c.check(f'{name}: no sideways scrolling of the page ({fips})',
                    js(page, f'return document.documentElement.scrollWidth <= {viewport["width"] + 1};'))
        bad = bad_text(page)
        c.check(f'{name}: no NaN, null, undefined or None on screen ({fips})', not bad, bad)
        page.screenshot(path=f'{out}/rare-{name}-{fips}.png', full_page=phone)
    page.context.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--base', default='http://127.0.0.1:8825/', help='address of the served site')
    parser.add_argument('--out', default='ui-shots-rare', help='folder for the screenshots')
    args = parser.parse_args()
    base = args.base if args.base.endswith('/') else args.base + '/'
    os.makedirs(args.out, exist_ok=True)
    c = Checks()
    errors = []
    with sync_playwright() as playwright:
        browser = launch(playwright)
        page = new_page(browser, VIEWPORTS[0][1], errors)
        open_slowly(page, base)
        meta = js(page, 'return fetch("data/meta.json").then((r) => r.json());')
        info = meta.get('view_info', {}).get(VIEW)
        if not c.check('the data has the How rare is this view and its chart file',
                       info and meta.get('chart_files', {}).get(meta['chart_view_data'].get(VIEW)) == CHART_FILE):
            sys.exit(1)
        data = {'view': js(page, f'return fetch("data/{info["file"]}").then((r) => r.json());'),
                'chart': js(page, f'return fetch("data/{CHART_FILE}").then((r) => r.json());')}
        page.context.close()
        page = new_page(browser, VIEWPORTS[0][1], errors)
        page.set_default_timeout(120000)    # screenshots of the WebGL map are slow on a busy machine
        steps = [lambda: test_desktop(c, page, base, args.out, data),
                 lambda: test_keyboard(c, page, base)]
        steps += [lambda n=n, v=v: test_rail_fit(c, browser, base, args.out, errors, n, v, data) for n, v in VIEWPORTS]
        for step in steps:
            try:
                step()
            except Exception as error:  # a step that crashes counts as a failure; the others still run
                c.check(f'step ran without crashing ({error.__class__.__name__})', False, str(error)[:300])
        browser.close()
    own_failures = [a for a in FAILED_ANSWERS if '://127.0.0.1' in a]
    c.check('no console errors or page errors', not errors and not own_failures, (errors + own_failures)[:10])
    print(f'\n{c.passed} passed, {len(c.failed)} failed')
    for name in c.failed:
        print(f'  failed: {name}')
    sys.exit(1 if c.failed else 0)


if __name__ == '__main__':
    main()
