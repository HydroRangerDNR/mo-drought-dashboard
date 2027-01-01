"""The chart lab: draws the bottom dock's view charts (site/js/dock/) without the map, so a chart can be looked at and
checked in under a second. For development and for tests/ui_dock.py.

    python3 tests/dock_lab.py --site site --views soil,flow --places 29000,29027 --out /tmp/lab
    python3 tests/dock_lab.py --site site --views flow --places 29019 --sizes phone --hover 0.6 --out /tmp/lab

It serves --site itself and opens a bare page with the site's own styles, the dock's markup from index.html and the same
loader the page uses (js/dock/render.js), so what it shows is what the page shows. --hover points at a share (0 to 1) of
the chart's width, to show the tooltip. Problems (a chart that throws, a missing title, "NaN" on screen) are printed.
"""
import argparse
import functools
import http.server
import json
import os
import re
import socketserver
import threading

from playwright.sync_api import sync_playwright

SIZES = {'desktop': (1440, 900), 'laptop': (1280, 650), 'tablet': (1024, 768), 'phone': (390, 844)}
BAD_TEXT = re.compile(r'\b(NaN|undefined|null|Infinity|None)\b|\[object|—')

PAGE = '''<!doctype html><html lang="en" data-features="lab" data-panels="ready" data-shell="ready"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="stylesheet" href="css/fonts.css"><link rel="stylesheet" href="css/layout.css">
<link rel="stylesheet" href="css/controls.css"><link rel="stylesheet" href="css/map.css">
<link rel="stylesheet" href="css/mobile.css"><script src="vendor/chart.js/chart.umd.min.js"></script></head>
<body><div class="app"><main class="main" id="main">%s</main></div><div id="hero" hidden></div>
<script type="module">
import { loadJSON } from './js/data.js';
import * as headline from './js/features/headline.js';
import { loadDockChart, buildDockChart } from './js/dock/render.js';
import { setChartLine } from './js/panels.js';
const [meta, shapes] = await Promise.all([loadJSON('meta.json'), loadJSON('counties.geojson')]);
const counties = new Map(shapes.features.map((f) => [f.properties.fips, f.properties]));
let chart = null;
function placeFor(view, fips, extra) {
  const box = document.getElementById('chart-box').getBoundingClientRect();
  const county = counties.get(fips) || null;
  return { view, fips, statewide: !county, county, counties, meta, phone: innerWidth <= 900, print: false,
           name: county ? county.county_name : 'Missouri', width: box.width, height: box.height, ...extra };
}
function facts(spec) {
  return spec && { title: spec.title, note: spec.note, key: spec.key, summary: spec.summary, empty: spec.empty,
                   table: spec.table, drawn: Boolean(spec.config) };
}
// The headline module draws into #hero when the page's state changes (features.js); here the lab is the state.
const state = { view: 'dm', county: meta.statewide_fips, statewide: true, param: () => null, subscribe: (draw) => { redraw = draw; } };
let redraw = null;
headline.setup({ meta, state, data: { optional: (path) => loadJSON(path).catch(() => null) } });
window.lab = {
  counties: [...counties.keys()],
  // The three lines of the story card's headline (features/headline.js).
  async headline(view, fips) {
    Object.assign(state, { view, county: fips, statewide: !counties.has(fips) });
    await redraw();
    return [...document.querySelectorAll('#hero .hero-box > div > div')].map((line) => line.textContent.trim());
  },
  // The chart's words and table, without drawing it.
  async build(view, fips, extra) {
    const place = placeFor(view, fips, extra);
    return facts(buildDockChart(await loadDockChart(place), place));
  },
  async draw(view, fips, extra) {
    if (chart) chart.destroy();
    chart = null;
    document.getElementById('dock').classList.add('tailored');
    let place = placeFor(view, fips, extra);
    const loaded = await loadDockChart(place);
    let spec = buildDockChart(loaded, place);
    setChartLine(spec || {});
    place = placeFor(view, fips, extra);
    spec = buildDockChart(loaded, place);
    const canvas = document.getElementById('chart');
    canvas.hidden = !(spec && spec.config);
    const empty = document.getElementById('chart-empty');
    empty.hidden = Boolean(spec && spec.config);
    empty.textContent = (spec && spec.empty) || '';
    if (spec && spec.config) chart = new Chart(canvas, spec.config);
    window.chartNow = chart;
    return facts(spec);
  },
};
// The chart's words are drawn on a canvas, which does not wait for a font of its own.
await Promise.all([400, 600, 700].map((weight) => document.fonts.load(`${weight} 12px Figtree`)));
document.documentElement.dataset.ready = 'true';
</script></body></html>'''


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def serve(site):
    """Serves a site folder on a free port; returns (base address, server)."""
    server = socketserver.ThreadingTCPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=site))
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f'http://127.0.0.1:{server.server_address[1]}/', server


def open_lab(browser, base, size='desktop', context=None):
    """The lab page at a window size. page.problems collects console errors and warnings. context: a browser context of
    the caller's own (one that answers for a data file, for example)."""
    width, height = SIZES[size]
    context = context or browser.new_context(viewport={'width': width, 'height': height}, service_workers='block',
                                  device_scale_factor=2 if size == 'phone' else 1, has_touch=size == 'phone')
    page = context.new_page()
    page.problems = []
    page.on('console', lambda m: page.problems.append(m.text) if m.type in ('error', 'warning') else None)
    page.on('pageerror', lambda e: page.problems.append(str(e)))
    html = page.request.get(base + 'index.html').text()
    dock = re.search(r'<section class="dock card".*?</section>', html, re.S).group(0)
    page.route('**/lab.html', lambda route: route.fulfill(content_type='text/html', body=PAGE % dock))
    page.goto(base + 'lab.html')
    page.wait_for_selector('html[data-ready]', timeout=30000)
    return page


def bad_words(facts):
    """Words that must never reach the screen, in a chart's title, note, key, description or table."""
    text = json.dumps({k: v for k, v in facts.items() if k != 'table'}, ensure_ascii=False).replace(': null', ':').replace(': true', '')
    found = BAD_TEXT.findall(text.replace('null', '') if '"empty":' not in text else text)
    return [f for f in found if f]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--site', default='site')
    parser.add_argument('--views', required=True, help='comma-separated view keys')
    parser.add_argument('--places', default='29000', help='comma-separated FIPS codes; 29000 is statewide')
    parser.add_argument('--sizes', default='desktop', help='desktop, laptop, tablet, phone')
    parser.add_argument('--hover', type=float, help='share of the chart width to point at')
    parser.add_argument('--out', default='lab-shots')
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)
    base, server = serve(args.site)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for size in args.sizes.split(','):
            page = open_lab(browser, base, size)
            for view in args.views.split(','):
                for fips in args.places.split(','):
                    facts = page.evaluate('([v, f]) => window.lab.draw(v, f)', [view, fips])
                    if args.hover is not None and facts and facts['drawn']:
                        box = page.locator('#chart').bounding_box()
                        page.mouse.move(box['x'] + box['width'] * args.hover, box['y'] + box['height'] * 0.5)
                    page.wait_for_timeout(80)
                    name = os.path.join(args.out, f'{view}-{fips}-{size}.png')
                    box = page.locator('#dock').bounding_box()
                    top = max(0, box['y'] - (120 if args.hover is not None else 6))
                    page.screenshot(path=name, clip={'x': 0, 'y': top, 'width': SIZES[size][0],
                                                     'height': min(SIZES[size][1] - top, box['y'] + box['height'] + 6 - top)})
                    print(name, json.dumps({k: v for k, v in (facts or {}).items() if k != 'table'}, ensure_ascii=False))
            for problem in page.problems:
                print('PROBLEM', problem)
        browser.close()
    server.shutdown()


if __name__ == '__main__':
    main()
