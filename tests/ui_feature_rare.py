"""Browser test of the "How rare is this" map view (feature F5: pipeline/features/f_rare.py, site/js/features/rare.js).

It checks, at 1400x875, 1280x800 and 390x844: the Drought tab button (mouse and keyboard), the county colors against
views/rare.json and the legend, the county tooltip line, the rail numbers (no overflow), and the Palmer chart since
1895 (its file loads only when the view opens, decade labels, shaded spells at least 2 px wide with labels that do
not overlap, the tooltip "Nov 1953" / "Palmer index: -6.29", and how fast it draws); also the owner's rules (no map
movement on a click, hover names, a pop-up never covers the clicked county), no console errors and no NaN, null,
undefined or None on screen. It also checks the context block (#rare-extra, in the right card's #data-extra or a
floating card of its own): every number in it against an independent count in Python from the same chart file
(charts/rare_palmer.json), for Missouri and for counties on the dry, middle and wet side; one bar per year in the map's
class colors; picking a year; the slot it mounts in; that it fits; and that it leaves with the view.
Screenshots go to --out.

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
    # The wide dock of the floating-card layout has room for a label every 5 years; a narrower chart every 10 or 20.
    step = years[1] - years[0] if len(years) > 1 else 0
    c.check('desktop: date axis labeled every 5, 10 or 20 years, on round years',
            len(years) >= 4 and len(years) == len(state['ticks'])
            and len({b - a for a, b in zip(years, years[1:])}) == 1 and step in (5, 10, 20)
            and all(y % step == 0 for y in years), [t['label'] for t in state['ticks']])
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

# ---------------------------------------------------------------------------------------------- the context block
# An independent count, in Python, of what the block in the right card says (site/js/features/rare.js), from the
# same chart file. Ranks: 1 + the years strictly drier (or wetter); the map class from the rank from the driest in
# percent of the years (pipeline/features/f_rare.py rare_class).
MONTH_NAMES = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October',
               'November', 'December']
CLASS_TOPS = [5, 10, 20, 30, 70]
STEP_WORDS = ['Extremely dry', 'Very dry', 'Dry', 'Slightly dry', 'Near normal', 'Slightly wet', 'Wet']


def ordinal(n):
    suffix = 'th' if 11 <= n % 100 <= 13 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')
    return f'{n}{suffix}'


def signed(v):
    return ('+' if v >= 0 else '-') + f'{abs(v):.2f}'


def step_of(v):
    for n, limit in enumerate((-4, -3, -2, -1)):
        if v <= limit:
            return n
    return 4 if v < 1 else 5 if v < 2 else 6


def same_month(chart, fips):
    """(month, [(year, value)]) for the latest month with a value, every year, oldest first."""
    series = chart['places'][fips]['Palmer index']
    last = max(i for i, v in enumerate(series) if v is not None)
    month = chart['weeks'][last][5:7]
    years = [(int(chart['weeks'][i][:4]), v) for i, v in enumerate(series)
             if v is not None and chart['weeks'][i][5:7] == month]
    return int(month), years


def expected_block(chart, fips):
    """What the block should say for a place, counted here."""
    month, years = same_month(chart, fips)
    values = [v for _, v in years]
    n = len(years)

    def rank(v):
        return 1 + sum(1 for x in values if x < v), 1 + sum(1 for x in values if x > v)

    def rank_text(v):
        dry, wet = rank(v)
        k, word = (dry, 'driest') if dry <= wet else (wet, 'wettest')
        return word if k == 1 else f'{ordinal(k)} {word}'

    def class_of(v):
        share = 100 * rank(v)[0] / n
        return next((i for i, top in enumerate(CLASS_TOPS) if share <= top), len(CLASS_TOPS))

    full, short = MONTH_NAMES[month - 1], MONTH_NAMES[month - 1][:3]
    now_year, now = years[-1]
    dry, wet = rank(now)
    share = 100 * dry / n
    first = years[0][0]
    alike, last_before = None, None
    if 30 < share <= 70:
        same = n - (dry - 1) - (wet - 1) - 1
        context = (f'Near the middle of the {n} {full}s since {first}: {dry - 1} were drier'
                   f'{f", {same} the same" if same else ""} and {wet - 1} wetter.')
    else:
        dry_side = dry <= wet
        alike = [y for y, v in years if (v <= now if dry_side else v >= now)]
        last_before = alike[-2] if len(alike) > 1 else None
        if last_before is None:
            context = f'No other {full} since {first} was this {"dry" if dry_side else "wet"}.'
        else:
            context = (f'Counting this one, {len(alike)} of {n} {full}s were this '
                       f'{"dry or drier" if dry_side else "wet or wetter"}: about 1 in {round(n / len(alike))}. '
                       f'The last before this was {last_before}.')
    steps = [sum(1 for v in values if step_of(v) == k) for k in range(7)]
    # Past droughts: labeled marks from 1950 on (with the unlabeled spells after them), worst first, the place's
    # driest year of this month inside each, at most 4, then by year.
    droughts, mm = [], f'{month:02d}'
    for m in chart['marks']:
        if m['label']:
            droughts.append({'priority': m['priority'], 'spells': [m]})
        elif droughts:
            droughts[-1]['spells'].append(m)
    found = []
    for d in sorted((d for d in droughts if int(d['spells'][0]['from'][:4]) >= 1950), key=lambda d: d['priority']):
        inside = [(v, y) for y, v in years[:-1] if any(s['from'] <= f'{y}-{mm}' <= s['to'] for s in d['spells'])]
        if inside:
            v, y = min(inside)
            found.append((y, v))
    past = [f'{short} {y}{signed(v)}, {rank_text(v)}' for y, v in sorted(found[:4])]
    word = STEP_WORDS[step_of(now)].lower()
    return {
        'full': full, 'short': short, 'total': n, 'now_year': now_year, 'now': now, 'first': first,
        'title': f'Every {full} since {first}',
        'context': context, 'alike': alike, 'last_before': last_before,
        'read': f'{short} {now_year}: Palmer index {signed(now)}, {word}, {rank_text(now)} of {n}',
        'steps': steps, 'past': past, 'bar_classes': [class_of(v) for v in values], 'now_class': class_of(now),
        'rank_text': rank_text, 'years': years,
    }


BLOCK_STATE = '''
  const b = document.getElementById("rare-extra");
  if (!b) return null;
  const box = b.getBoundingClientRect();
  const picked = b.querySelector(".rare-col.picked");
  return {
    fips: b.dataset.fips,
    parent: b.parentElement.id,
    title: b.querySelector("h3").textContent.trim(),
    headings: [...document.querySelectorAll("#data-card h3, #data-card h4, #data-card #nums > div > div:first-child")]
      .map((e) => e.textContent.trim()),
    context: b.querySelector(".rare-context").textContent.trim(),
    read: b.querySelector(".rare-read").textContent.trim(),
    bars: [...b.querySelectorAll(".rare-bar")].map((r) => ({ year: Number(r.dataset.year), fill: r.getAttribute("fill"),
                                                            now: r.classList.contains("now") })),
    steps: [...b.querySelectorAll(".rare-step .rare-count")].map((e) => Number(e.textContent)),
    stepOn: [...b.querySelectorAll(".rare-step")].findIndex((e) => e.classList.contains("on")),
    past: [...b.querySelectorAll(".rare-past")].map((e) => e.textContent.trim()),
    small: [...b.querySelectorAll(".rare-small")].map((e) => e.textContent.trim()),
    about: (b.querySelector(".rare-about") || {}).textContent || "",
    picked: picked && !picked.hidden ? picked.style.left : null,
    overflow: [...b.querySelectorAll("*")].filter((e) => e.getBoundingClientRect().right > box.right + 1).length,
    wide: b.scrollWidth - b.clientWidth,
    inView: box.width > 0 && box.height > 0,
  };'''

# The tops of the right card's parts, in page pixels (null when absent): the order the reader sees them in.
ORDER = '''
  const top = (sel) => { const e = document.querySelector(sel); return e && e.offsetHeight ? e.getBoundingClientRect().top : null; };
  return { nums: top("#nums"), rare: top("#rare-extra"), glance: top("#county-glance") };'''

# The right card's slot as the shell will make it, there before the page starts, to check the block mounts in it.
SLOT_SCRIPT = '''
  document.addEventListener("DOMContentLoaded", () => {
    const card = document.createElement("aside"); card.id = "data-card";
    card.style.cssText = "position:fixed;right:16px;top:120px;width:348px;max-height:70vh;overflow:auto;"
      + "background:#fff;padding:16px 18px;z-index:6;box-sizing:border-box";
    const extra = document.createElement("div"); extra.id = "data-extra"; card.append(extra);
    document.body.append(card);
  });'''


def wait_block(page, fips, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        state = js(page, BLOCK_STATE)
        if state and state['fips'] == fips:
            return state
        time.sleep(0.1)
    return js(page, BLOCK_STATE)


def check_block(c, name, state, exp, classes, chart):
    """The block's words and numbers against the Python count."""
    fips = state['fips']
    c.check(f'{name}: titled "{exp["title"]}" ({fips})', state['title'] == exp['title'], (state['title'], exp['title']))
    c.check(f'{name}: no heading in the right card is repeated ({fips})',
            len(state['headings']) == len(set(state['headings'])), state['headings'])
    c.check(f'{name}: context line counted from the file ({fips})', state['context'] == exp['context'],
            (state['context'], exp['context']))
    c.check(f'{name}: the readout reads the latest year ({fips})', state['read'] == exp['read'],
            (state['read'], exp['read']))
    years = [y for y, _ in exp['years']]
    c.check(f'{name}: one bar per {exp["full"]} since {exp["first"]} ({exp["total"]}) ({fips})',
            [b['year'] for b in state['bars']] == years, len(state['bars']))
    c.check(f'{name}: each bar has its map class color ({fips})',
            [b['fill'] for b in state['bars']] == [classes[k][0] for k in exp['bar_classes']])
    c.check(f'{name}: only the latest bar is marked as this year ({fips})',
            [b['year'] for b in state['bars'] if b['now']] == [exp['now_year']])
    c.check(f'{name}: years counted on each step of the Palmer scale ({fips})',
            state['steps'] == exp['steps'] and sum(state['steps']) == exp['total'], (state['steps'], exp['steps']))
    c.check(f'{name}: the step of the year read is highlighted ({fips})', state['stepOn'] == step_of(exp['now']))
    c.check(f'{name}: past droughts with this month, counted from the file ({fips})',
            [p.replace('\n', '') for p in state['past']] == exp['past'], (state['past'], exp['past']))
    c.check(f'{name}: the plain explanation of the Palmer index ({fips})',
            'negative numbers are drier than normal' in state['about'] and '-4 or lower extremely dry' in state['about'])
    if fips != STATEWIDE:
        mo = expected_block(chart, STATEWIDE)
        line = f'Missouri as a whole: {signed(mo["now"])}, {mo["rank_text"](mo["now"])}.'
        c.check(f'{name}: the Missouri line for a county ({fips})', line in state['small'], (line, state['small']))
    c.check(f'{name}: the block fits its width ({fips})', state['wide'] <= 1 and state['overflow'] == 0,
            (state['wide'], state['overflow']))


def pick_cases(data):
    """Missouri, Howell (dry), Boone (middle), and the first county of the wettest class (wet side) when there is one."""
    wet = sorted(f for f, k in data['view']['fips'].items() if k == len(CLASS_TOPS))
    return [STATEWIDE, HOWELL, BOONE] + wet[:1]


def test_context_numbers(c, data):
    """Python only: the class counted here for the latest month agrees with the map's class in views/rare.json for
    every county, so the ranks behind the block are the map's ranks."""
    chart, view = data['chart'], data['view']
    mismatched = [f for f, k in view['fips'].items()
                  if k is not None and f in chart['places'] and expected_block(chart, f)['now_class'] != k]
    c.check('numbers: the class counted here for the latest month is the map class of every county',
            not mismatched and len(view['fips']) >= 100, mismatched[:10])
    for fips in pick_cases(data):
        exp = expected_block(chart, fips)
        print(f'      {fips}: {exp["read"]} | {exp["context"]} | steps {exp["steps"]} | past {exp["past"]}')


def test_context_block(c, browser, base, out, errors, name, viewport, data):
    """The block for each case place: words and numbers, a picked year, the fit, and that it leaves with the view."""
    phone = viewport['width'] < 600
    extra = {'has_touch': True, 'is_mobile': True} if phone else {}
    page = new_page(browser, viewport, errors, **extra)
    page.set_default_timeout(120000)
    classes = data['view']['classes']
    for fips in pick_cases(data):
        county = '' if fips == STATEWIDE else f'&county={fips}'
        open_slowly(page, base, f'#topic=Drought&view={VIEW}{county}')
        state = wait_block(page, fips)
        if not c.check(f'{name}: the block is drawn for {fips}', state and state['fips'] == fips, state):
            continue
        # On a phone the right card waits behind the Numbers button.
        if phone and js(page, '''const b = document.getElementById("numbers-btn");
                                  const card = document.getElementById("data-card");
                                  return !!b && b.offsetParent !== null && !(card && card.classList.contains("is-open"));'''):
            page.click('#numbers-btn')
            time.sleep(0.5)
            state = js(page, BLOCK_STATE)
        c.check(f'{name}: the block is in the right card (or its own floating card before the page has one) ({fips})',
                state['parent'] in ('data-extra', 'rare-float') and state['inView'], state['parent'])
        if state['parent'] == 'data-extra':
            order = js(page, ORDER)
            c.check(f'{name}: right card order: the page\'s numbers, this block, then County at a glance ({fips})',
                    order['nums'] is not None and order['nums'] < order['rare']
                    and (order['glance'] is None or order['rare'] < order['glance'])
                    and (fips == STATEWIDE) == (order['glance'] is None), order)
        exp = expected_block(data['chart'], fips)
        check_block(c, name, state, exp, classes, data['chart'])
        page.locator('#rare-extra').screenshot(path=f'{out}/rare-block-{name}-{fips}.png')
        # The "last before this" year: a click rings it on the bars and the readout reads it.
        if exp['last_before']:
            page.locator(f'#rare-extra .rare-context .rare-yearlink[data-year="{exp["last_before"]}"]').click()
            after = js(page, BLOCK_STATE)
            value = dict(exp['years'])[exp['last_before']]
            want = (f'{exp["short"]} {exp["last_before"]}: Palmer index {signed(value)}, '
                    f'{STEP_WORDS[step_of(value)].lower()}, {exp["rank_text"](value)} of {exp["total"]}')
            c.check(f'{name}: the year in the context line rings that bar and is read out ({fips})',
                    after['read'] == want and after['picked'] is not None, (after['read'], want))
            page.locator('#rare-extra .rare-plot').focus()
            page.keyboard.press('End')
            after = js(page, BLOCK_STATE)
            c.check(f'{name}: End on the bars goes back to the latest year ({fips})',
                    after['read'] == exp['read'] and after['picked'] is None, after['read'])
        bad = bad_text(page)
        c.check(f'{name}: no NaN, null, undefined or None on screen with the block ({fips})', not bad, bad)
        if fips == STATEWIDE:
            page.screenshot(path=f'{out}/rare-block-{name}-page.png')
    # Leaving the view takes the block away.
    page.evaluate('() => { location.hash = "#topic=Drought&view=dm"; }')
    time.sleep(1.0)
    c.check(f'{name}: another view has no block', js(page, BLOCK_STATE) is None
            and js(page, 'return !document.getElementById("rare-float");'))
    page.context.close()


def test_slot(c, browser, base, out, errors, data):
    """With the shell's right card (#data-card, #data-extra) on the page, the block goes into #data-extra and follows
    a county picked by the page address."""
    page = new_page(browser, VIEWPORTS[0][1], errors)
    page.set_default_timeout(120000)
    page.add_init_script(SLOT_SCRIPT)
    open_slowly(page, base, f'#topic=Drought&view={VIEW}')
    state = wait_block(page, STATEWIDE)
    c.check('slot: the block is drawn in #data-extra, with no floating card',
            state and state['parent'] == 'data-extra' and js(page, 'return !document.getElementById("rare-float");'),
            state and state['parent'])
    if state:
        check_block(c, 'slot', state, expected_block(data['chart'], STATEWIDE), data['view']['classes'], data['chart'])
    page.evaluate(f'() => {{ location.hash = "#topic=Drought&view={VIEW}&county={HOWELL}"; }}')
    state = wait_block(page, HOWELL, timeout=20)
    c.check('slot: picking a county by the page address switches the block to it',
            state and state['fips'] == HOWELL and state['parent'] == 'data-extra',
            state and (state['fips'], state['parent']))
    c.check('slot: one block only', js(page, 'return document.querySelectorAll(".rare-extra").length;') == 1)
    page.screenshot(path=f'{out}/rare-block-slot-howell.png')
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
        steps += [lambda: test_context_numbers(c, data),
                  lambda: test_slot(c, browser, base, args.out, errors, data)]
        steps += [lambda n=n, v=v: test_context_block(c, browser, base, args.out, errors, n, v, data)
                  for n, v in VIEWPORTS]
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
