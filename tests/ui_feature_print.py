"""Browser test of "Print this view" (site/js/features/print.js): a one-page US Letter report of the place and view.

It prints with Chromium's own PDF printer (page.pdf, which also fires the page's beforeprint event as Ctrl+P does) and
checks every PDF: exactly one page, the key texts (title, place, data date, topic and view, legend, headline, chart
title, NWS statement line when the place has one, the page link, the provisional-data line and the AI-use note) and no
"NaN", "undefined" or "null". Three sample PDFs are kept in --out: Missouri, Drought Monitor; Boone County, Streams;
Howell County, How rare is this. It also covers the header menu by keyboard, every view statewide and for Boone
County, the 1280 x 800 and 390 x 844 screens, Ctrl+P after a view change, offline printing (from the stored data),
a view whose file cannot be loaded, and that printing never moves the map or changes the view.

Usage (from the repository root, with the site served locally):
    python3 -m http.server 8827 --directory site &
    python3 tests/ui_feature_print.py --base http://127.0.0.1:8827/ --out /tmp/print-shots

Exit code 0 when every check passes, 1 otherwise. Needs pypdf (or the pdftotext and pdfinfo programs) to read PDFs.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time

from playwright.sync_api import sync_playwright

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ui_smoke as u  # noqa: E402  (the shared browser helpers: launch, new_page, js, wait_until, open_site, ...)

try:
    import pypdf
except ImportError:  # the pdftotext and pdfinfo programs are used instead
    pypdf = None

LAPTOP = {'width': 1280, 'height': 800}
BOONE, HOWELL = '29019', '29091'
PROVISIONAL = 'Data are provisional. Sources: see the Sources window on the site.'
STRICT_BAD = re.compile(r'\b(NaN|undefined|null)\b')
SAMPLES = [
    ('missouri-drought-monitor', '#topic=Drought&view=dm'),
    ('boone-streams', f'#topic=Streams&view=flow&county={BOONE}'),
    ('howell-how-rare-is-this', f'#topic=Drought&view=rare&county={HOWELL}'),
]


# ---------------------------------------------------------------------------------------------- helpers
def pdf_pages_and_text(path):
    if pypdf:
        reader = pypdf.PdfReader(path)
        return len(reader.pages), '\n'.join(page.extract_text() for page in reader.pages)
    info = subprocess.run(['pdfinfo', path], capture_output=True, text=True, check=True).stdout
    pages = int(re.search(r'^Pages:\s+(\d+)', info, re.M).group(1))
    text = subprocess.run(['pdftotext', path, '-'], capture_output=True, text=True, check=True).stdout
    return pages, text


def squeeze(text):
    """Text without any spaces or line breaks, so a phrase matches however the PDF wraps it."""
    return re.sub(r'\s+', '', text or '')


def contains(pdf_text, phrase):
    return squeeze(phrase) in squeeze(pdf_text)


def wait_features(page):
    u.wait_until(page, 'return document.documentElement.dataset.features !== undefined;', 30, 'the feature modules')


def open_page(page, base, hash_):
    """Opens the site and waits until the page and its feature modules have started. (The printed page needs no map
    tiles, so this does not wait for the map to finish drawing, which can take long on a busy computer.)"""
    page.goto(base + hash_)
    u.wait_until(page, 'return document.documentElement.dataset.ready === "true";', 60, 'the page to start')
    wait_features(page)


def stub_print(page):
    """The browser's print dialog cannot be driven in a test: count the calls instead."""
    u.js(page, 'window.__printed = 0; window.print = () => { window.__printed += 1; }; return 1;')


def print_from_menu(page, keyboard=False):
    """Chooses "Print this view" in the header menu (by mouse or keyboard) and waits for the print call."""
    stub_print(page)
    if keyboard:
        page.focus('#menu-btn')
        page.keyboard.press('Enter')
        for _ in range(10):
            if u.js(page, 'return document.activeElement.textContent.trim();') == 'Print this view':
                break
            page.keyboard.press('ArrowDown')
        page.keyboard.press('Enter')
    else:
        page.click('#menu-btn')
        # force: skip Playwright's wait for two quiet animation frames, which can take very long while the map draws
        # its views in the background on a busy computer (the item is visible: the menu has just opened).
        page.locator('#header-menu [role=menuitem]', has_text='Print this view').click(force=True)
    u.wait_until(page, 'return window.__printed === 1;', 30, 'the print call')


def make_pdf(page, path):
    page.pdf(path=path, prefer_css_page_size=True)
    return pdf_pages_and_text(path)


def screen_texts(page):
    """What the printed page must carry, read from the dashboard on screen."""
    return u.js(page, '''const text = (id) => (document.getElementById(id) || {}).innerText || '';
      const first = (id) => text(id).split('\\n').map((l) => l.trim()).filter(Boolean)[0] || '';
      const rail = document.querySelector('#take .rail-lines');
      const button = document.querySelector('#view-pills .pill[aria-checked=true]');
      const topic = document.querySelector('#topic-pills .pill[aria-checked=true]');
      return { legend: first('legend'), hero: text('hero').split('\\n').map((l) => l.trim()).filter(Boolean)[1] || '',
               chartTitle: text('chart-title').trim(), rail: rail ? rail.innerText.trim() : '',
               view: `${topic.textContent.trim()}: ${button.textContent.trim()}`,
               ai: document.querySelector('#sources .sources-ai').textContent.trim(),
               subtitle: document.getElementById('subtitle').textContent.trim(), link: location.href,
               nones: (text('legend') + text('nums')).split('None').length - 1 };''')


def place_of(fips):
    return {None: 'Missouri', BOONE: 'Boone County', HOWELL: 'Howell County'}[fips]


def check_pdf(c, name, pages, text, expect, place):
    c.check(f'{name}: exactly one page', pages == 1, pages)
    wanted = ['Missouri Drought Dashboard', place, expect['subtitle'], expect['view'], expect['legend'], expect['hero'],
              expect['chartTitle'], expect['link'], PROVISIONAL, expect['ai']]
    if expect['rail']:
        wanted.append(expect['rail'])
    missing = [w for w in wanted if w and not contains(text, w)]
    c.check(f'{name}: title, place, data date, view, legend, headline, chart title, NWS line, link and footer notes',
            not missing, missing)
    nones = text.count('None')
    c.check(f'{name}: no NaN, undefined or null (and "None" only where the dashboard itself says it)',
            not STRICT_BAD.search(text) and nones <= expect['nones'], STRICT_BAD.findall(text)[:3])


# ---------------------------------------------------------------------------------------------- tests
def test_samples(c, browser, base, out, errors):
    """The three sample reports, at 1400 x 875; the first is printed with the keyboard only."""
    page = u.new_page(browser, u.DESKTOP, errors)
    for i, (name, hash_) in enumerate(SAMPLES):
        open_page(page, base, hash_)
        start_camera, start_hash = u.camera(page), u.current_hash(page)
        print_from_menu(page, keyboard=(i == 0))
        if i == 0:
            c.check('keyboard: Enter on the menu button, arrow keys to "Print this view", Enter prints', True)
        facts = u.js(page, '''const r = document.getElementById('print-report');
          const img = r.querySelector('.pr-chart-img');
          return { built: r.dataset.built, paths: r.querySelectorAll('.pr-map-svg path').length,
                   symbols: r.querySelectorAll('.pr-map-svg circle, .pr-map-svg rect, .pr-map-svg polygon').length,
                   chart: img ? img.naturalWidth : 0, missing: !!r.querySelector('.pr-map-missing') };''')
        c.check(f'{name}: the map is drawn as shapes (sharp at any size) with the view colors',
                facts['paths'] > 100 and not facts['missing'], facts)
        c.check(f'{name}: the chart is drawn again at print resolution (3 image pixels per CSS pixel)',
                facts['chart'] == 739 * 3, facts['chart'])
        c.check(f'{name}: printing does not move the map or change the view',
                u.camera(page) == start_camera and u.current_hash(page) == start_hash)
        expect = screen_texts(page)
        path = os.path.join(out, f'print-{name}.pdf')
        pages, text = make_pdf(page, path)
        place = place_of(None if 'county=' not in hash_ else hash_.split('county=')[1])
        check_pdf(c, name, pages, text, expect, place)
        if shutil.which('pdftoppm'):
            subprocess.run(['pdftoppm', '-png', '-r', '90', '-singlefile', path, os.path.join(out, f'print-{name}')],
                           check=False)
    page.context.close()


def test_every_view(c, browser, base, out, errors):
    """Every map view of every topic, statewide and for Boone County, prints on one page with its texts."""
    page = u.new_page(browser, u.DESKTOP, errors)
    open_page(page, base, '#topic=Drought&view=dm')
    buttons = u.js(page, 'return fetch("data/meta.json").then((r) => r.json()).then((m) => m.view_buttons);')
    failures = []
    for button in buttons:
        for fips in (None, BOONE):
            hash_ = f'#topic={button["topic"]}&view={button["key"]}' + (f'&county={fips}' if fips else '')
            u.js(page, f'location.hash = {hash_!r}; return 1;')
            # The page may add its own settings to the address (the DroughtCast week, the Compare date), so the
            # topic, view and county are compared one by one.
            u.wait_until(page, f'''const p = new URLSearchParams(location.hash.slice(1));
              return p.get("topic") === {json.dumps(button["topic"])} && p.get("view") === {json.dumps(button["key"])}
                && p.get("county") === {json.dumps(fips)};''', 10, 'the view')
            print_from_menu(page)
            expect = screen_texts(page)
            path = os.path.join(out, 'every-view.pdf')
            pages, text = make_pdf(page, path)
            missing = u.js(page, 'return !!document.querySelector("#print-report .pr-map-missing");')
            # The view's own chart (js/dock/) with its title and color key, or the sentence shown in its place.
            chart = u.js(page, '''const count = (s) => document.querySelectorAll(s).length;
              const empty = document.querySelector("#print-report .pr-chart-empty");
              return { drawn: count("#print-report .pr-chart-img") === 1 || !!(empty && empty.textContent.trim()),
                       keys: count("#print-report .key-item") === count("#chart-key .key-item") };''')
            label = f'{button["key"]} {place_of(fips)}'
            wanted = [place_of(fips), expect['view'], expect['legend'], expect['chartTitle'], PROVISIONAL]
            if pages != 1 or missing or not chart['drawn'] or not chart['keys'] or STRICT_BAD.search(text) or not all(contains(text, w) for w in wanted if w):
                failures.append(label)
    c.check(f'every view ({len(buttons)} views, statewide and Boone County): one page, map colors, key texts, '
            'the chart with its title and color key, no NaN/undefined/null', not failures, failures)
    page.context.close()


def test_ctrl_p(c, browser, base, out, errors):
    """Ctrl+P after a view change: the browser's beforeprint builds the page for the view on screen at once."""
    page = u.new_page(browser, u.DESKTOP, errors)
    open_page(page, base, '#topic=Drought&view=dm')
    print_from_menu(page)
    page.click('#view-pills .pill[data-key="soil"]')
    # The view's file is in once the map has its layer; the printed page reads the same loaded file.
    u.wait_until(page, 'return !!window.droughtMap.getLayer("view-soil");', 30, 'the soil moisture view')
    expect = screen_texts(page)
    pages, text = make_pdf(page, os.path.join(out, 'ctrl-p-soil.pdf'))
    c.check('Ctrl+P (beforeprint): the printed page follows a view change made after the last print',
            pages == 1 and contains(text, 'Drought: Soil moisture') and contains(text, expect['legend']),
            expect['legend'])
    page.context.close()


def test_past_week(c, browser, base, out, errors):
    """r2 lookback: with a past week on the screen (the look-back), the printed page is this week's, as its map is:
    this week's headline and legend shares, and none of the look-back's marks ("Showing <date>", the dashed line note)."""
    page = u.new_page(browser, u.DESKTOP, errors)
    open_page(page, base, '#topic=Drought&view=dm')
    u.wait_until(page, 'return !!document.querySelector(".playback-range") && !!window.droughtMap.getSource("counties");',
                 60, 'the look-back')
    now = screen_texts(page)
    shares = 'return [...document.querySelectorAll("#legend .legend-share")].map((e) => e.textContent.trim());'
    now_shares = u.js(page, shares)
    page.locator('.playback-range').fill('20')
    u.wait_until(page, 'return document.querySelector("#hero .hero-box").dataset.headline === "dm-past";', 30,
                 "the past week's headline")
    print_from_menu(page)
    pages, text = make_pdf(page, os.path.join(out, 'past-week-on-screen.pdf'))
    printed = u.js(page, '''const r = document.getElementById('print-report');
      return { marks: r.querySelectorAll('.lookback-badge, .lookback-note, .lookback-share').length,
               shares: [...r.querySelectorAll('.pr-legend .legend-share')].map((e) => e.textContent.trim()) };''')
    c.check('a past week on screen: the printed page has this week\'s headline and legend shares, no look-back marks',
            pages == 1 and contains(text, now['hero']) and not contains(text, 'was in drought')
            and not contains(text, 'Showing') and not contains(text, 'Dashed line')
            and printed['marks'] == 0 and printed['shares'] == now_shares, [now['hero'], printed, now_shares])
    page.context.close()


def test_screens(c, browser, base, out, errors):
    """The same one-page report from a laptop screen and from a phone (the menu is reached the same way)."""
    for size, label in ((LAPTOP, '1280x800'), (u.PHONE, '390x844')):
        page = u.new_page(browser, size, errors, **({'has_touch': True, 'is_mobile': True} if size == u.PHONE else {}))
        open_page(page, base, f'#topic=Streams&view=flow&county={BOONE}')
        print_from_menu(page)
        expect = screen_texts(page)
        pages, text = make_pdf(page, os.path.join(out, f'print-boone-streams-{label}.pdf'))
        check_pdf(c, f'{label} Boone Streams', pages, text, expect, 'Boone County')
        page.context.close()


def test_missing_view_file(c, browser, base, out, errors):
    """A view whose file cannot be loaded still prints one page: counties and outline, with a plain sentence."""
    page = u.new_page(browser, u.DESKTOP, errors)
    page.route('**/data/views/soil.geojson', lambda route: route.abort())
    open_page(page, base, '#topic=Drought&view=soil')
    print_from_menu(page)
    pages, text = make_pdf(page, os.path.join(out, 'missing-view-file.pdf'))
    c.check('a view file that cannot be loaded: one page, counties drawn, "The map colors for this view could not '
            'be loaded."', pages == 1 and contains(text, 'The map colors for this view could not be loaded.')
            and u.js(page, 'return document.querySelectorAll("#print-report .pr-map-svg path").length > 100;'))
    page.context.close()


def test_offline(c, browser, base, out, errors):
    """Offline (the installed app): after one visit online, the page prints from the stored data."""
    page = u.new_page(browser, u.DESKTOP, errors, service_workers='allow')
    open_page(page, base, '#topic=Drought&view=dm')
    u.wait_until(page, 'return !!navigator.serviceWorker.controller;', 30, 'the service worker')
    u.wait_until(page, '''return caches.open('data').then((c) => c.match('data/views/dm.geojson')).then((r) => !!r);''',
                 30, 'the stored view')
    page.context.set_offline(True)
    page.reload()
    u.wait_until(page, 'return document.documentElement.dataset.ready === "true";', 60, 'the page offline')
    wait_features(page)
    print_from_menu(page)
    expect = screen_texts(page)
    pages, text = make_pdf(page, os.path.join(out, 'offline-missouri-drought-monitor.pdf'))
    missing = u.js(page, 'return !!document.querySelector("#print-report .pr-map-missing");')
    c.check('offline: one page with the stored map colors, texts and chart; the offline notice is not printed',
            pages == 1 and not missing and contains(text, expect['legend']) and contains(text, expect['chartTitle'])
            and not contains(text, "You're offline"), [pages, missing])
    page.context.set_offline(False)
    page.context.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--base', default='http://127.0.0.1:8827/', help='address of the served site')
    parser.add_argument('--out', default='print-shots', help='folder for the PDFs and pictures')
    args = parser.parse_args()
    base = args.base if args.base.endswith('/') else args.base + '/'
    os.makedirs(args.out, exist_ok=True)
    c = u.Checks()
    errors = []
    with sync_playwright() as playwright:
        browser = u.launch(playwright)
        steps = [
            lambda: test_samples(c, browser, base, args.out, errors),
            lambda: test_every_view(c, browser, base, args.out, errors),
            lambda: test_ctrl_p(c, browser, base, args.out, errors),
            lambda: test_past_week(c, browser, base, args.out, errors),
            lambda: test_screens(c, browser, base, args.out, errors),
            lambda: test_missing_view_file(c, browser, base, args.out, errors),
            lambda: test_offline(c, browser, base, args.out, errors),
        ]
        for step in steps:
            try:
                step()
            except Exception as error:  # a step that crashes counts as a failure; the others still run
                c.check(f'step ran without crashing ({error.__class__.__name__})', False, str(error)[:300])
        browser.close()
    # The browser's own "Failed to load resource" lines come from the deliberately blocked view file and from the
    # offline step (map tiles); every other console error or page error fails the test.
    other = [e for e in errors if 'Failed to load resource' not in e]
    c.check('no console errors or page errors', not other, '\n'.join(other[:10]))
    print(f'\n{c.passed} passed, {len(c.failed)} failed')
    for name in c.failed:
        print(f'  failed: {name}')
    sys.exit(1 if c.failed else 0)


if __name__ == '__main__':
    main()
