"""Browser test of "County at a glance" (site/js/features/glance.js).

For Howell (29091: no streamgage, three wells), DeKalb (29063: no 30-day rain value, no streamgage, no well), Boone
(29019: one streamgage, a well that is not ranked) and St. Louis County (29189: forty streamgages) it checks every
line of the block against the data files, read here on their own (panels.json, legend.json, counties.geojson,
gages.geojson, wells.geojson, meta.json): the words, the chip colors in the map's own class colors, and "No reading"
where the data has no value (never a blank). It also checks that the block shows in every map view while a county is
picked and not statewide, open on the Drought Monitor and folded to one line on every other view until the reader opens
it, that each line opens its map and keeps the county (and keyboard focus), that a change of the address (a pasted link,
Back) redraws it, that it fits at 1440x900, 1280x650 and 390x844, no NaN, null, undefined or None on screen and
no console errors. Screenshots go to --out.

Usage (from the repository root, with the site served locally):
    python3 -m http.server 8805 --directory site &
    python3 tests/ui_feature_glance.py --base http://127.0.0.1:8805/ --out /tmp/ui-glance

Exit code 0 when every check passes, 1 otherwise.
"""
import argparse
import math
import os
import re
import sys
import time
from html.parser import HTMLParser

from playwright.sync_api import sync_playwright

from ui_smoke import Checks, launch, new_page, js, wait_until, wait_map_idle, current_hash, bad_text, FAILED_ANSWERS

HOWELL, DEKALB, BOONE, ST_LOUIS_COUNTY = '29091', '29063', '29019', '29189'
COUNTIES = [HOWELL, DEKALB, BOONE, ST_LOUIS_COUNTY]
VIEWPORTS = [('desktop', {'width': 1440, 'height': 900}), ('laptop', {'width': 1280, 'height': 650}),
             ('phone', {'width': 390, 'height': 844})]
START_S = 120          # page start and map drawing on a busy test machine
NO_READING = 'No reading'
LINE_VIEWS = ['dm', 'soil', 'p30', 'flow', 'wlvl', 'c610p']

# Each line as drawn: its view, words, chip colors (computed rgb), pressed state and whether it is on screen.
LINES = '''
  const block = document.getElementById("county-glance");
  if (!block) return null;
  const text = (el) => (el ? el.textContent.trim() : "");
  return { fips: block.dataset.fips, title: text(block.querySelector(".glance-title")),
    lines: [...block.querySelectorAll(".glance-line")].map((b) => ({
      view: b.dataset.view, label: text(b.querySelector(".glance-label")), value: text(b.querySelector(".glance-value")),
      detail: text(b.querySelector(".glance-detail")), pressed: b.getAttribute("aria-pressed"),
      empty: b.querySelector(".glance-chip").classList.contains("is-empty"),
      colors: [...b.querySelectorAll(".glance-chip i")].map((i) => getComputedStyle(i).backgroundColor) })) };'''

# Whether the block is inside the window and nothing in it runs past its box.
FIT = '''
  const block = document.getElementById("county-glance");
  const r = block.getBoundingClientRect();
  const wide = [...block.querySelectorAll("*")].filter((e) => e.getBoundingClientRect().right > r.right + 1).length;
  return { left: r.left, right: r.right, top: r.top, bottom: r.bottom, wide,
           scroll: document.documentElement.scrollWidth, width: innerWidth, height: innerHeight };'''


# ---------------------------------------------------------------------------------------------- the data, read here
class Rows(HTMLParser):
    """Reads a panel's HTML: rows of two cells, swatch cells (color and text), and the div/table order."""

    def __init__(self):
        super().__init__()
        self.rows, self.swatches, self.order = [], [], []
        self.row = self.cell = None
        self.swatch = None
        self.div_text = None

    def handle_starttag(self, tag, attrs):
        style = dict(attrs).get('style') or ''
        if tag == 'tr':
            self.row = []
        elif tag == 'td' and self.row is not None:
            self.cell, self.swatch = '', None
        elif tag == 'span' and self.cell is not None and 'background:' in style:
            self.swatch = re.search(r'background:(#[0-9A-Fa-f]{6})', style).group(1)
        elif tag == 'div':
            self.div_text = ''
        if tag == 'table':
            self.order.append(('table', len(self.rows)))

    def handle_endtag(self, tag):
        if tag == 'td' and self.cell is not None:
            text = ' '.join(self.cell.split())
            self.row.append(text)
            if self.swatch:
                self.swatches.append((self.swatch, text))
            self.cell = None
        elif tag == 'tr' and self.row is not None:
            self.rows.append(self.row)
            self.row = None
        elif tag == 'div' and self.div_text is not None:
            self.order.append(('div', ' '.join(self.div_text.split())))
            self.div_text = None

    def handle_data(self, data):
        if self.cell is not None:
            self.cell += data
        if self.div_text is not None:
            self.div_text += data


def parse(html):
    reader = Rows()
    reader.feed(html or '')
    return reader


def rgb(hex_color):
    h = hex_color.lstrip('#')
    return f'rgb({int(h[0:2], 16)}, {int(h[2:4], 16)}, {int(h[4:6], 16)})'


def legend_classes(legend, view):
    return [(color, ' '.join(text.split())) for color, text in parse(legend[view]).swatches]


def class_top(label):
    if re.match(r'(over|wetter|more)', label, re.I):
        return math.inf
    numbers = re.findall(r'\d+(?:\.\d+)?', re.sub(r'\(.*\)', '', label))
    return float(numbers[-1])


def class_for(legend, view, x):
    return next(color for color, label in legend_classes(legend, view) if x <= class_top(label))


def miles(a, b):
    rad = math.pi / 180
    h = (math.sin((b[1] - a[1]) * rad / 2) ** 2
         + math.cos(a[1] * rad) * math.cos(b[1] * rad) * math.sin((b[0] - a[0]) * rad / 2) ** 2)
    return 2 * 3958.8 * math.asin(math.sqrt(h))


def sites_expected(data, fips, sites, key, noun, label, view):
    mine = [f for f in sites if f['properties']['fips'] == fips]
    colors = {c['label']: c['color'] for c in data['meta']['site_classes']}
    if mine:
        ranked = [f for f in mine if f['properties'][key] and f['properties'][key] != 'Not ranked']
        low = sum(1 for f in ranked if 'below normal' in f['properties'][key].lower())
        value = f'{low} of {len(mine)} below normal' if ranked else 'Not ranked'      # over all its sites, as the headline
        detail = f"{len(mine)} {noun}{'' if len(mine) == 1 else 's'} in the county"
        if len(ranked) < len(mine):
            detail += f', {len(mine) - len(ranked)} not ranked'
        order = [c['label'] for c in data['meta']['site_classes']]
        chip = [rgb(colors[name]) for name in order if any(f['properties'][key] == name for f in mine)]
        return {'view': view, 'label': label, 'value': value, 'detail': detail, 'colors': chip}
    county = data['counties'][fips]
    near = min(sites, key=lambda f: miles([county['cx'], county['cy']], f['geometry']['coordinates']))
    p = near['properties']
    d = round(miles([county['cx'], county['cy']], near['geometry']['coordinates']))
    return {'view': view, 'label': label, 'value': f'No {noun} in the county',
            'detail': f"Nearest: {p['site_name']} ({p['county']}), {d} mi, {p[key].lower()}",
            'colors': [rgb(colors[p[key]])]}


def expected_lines(data, fips):
    """The six lines for a county, worked out from the data files the same way a reader would read the card."""
    panel = data['panels'][fips]
    county = data['counties'][fips]
    legend = data['legend']
    lines = []

    dm = parse(panel['dm']['nums_html'])
    shares = [(color, re.match(r'(.*?) (\d+(?:\.\d+)?)%$', text)) for color, text in dm.swatches]
    shares = [(color, m.group(1), float(m.group(2))) for color, m in shares if m]
    in_drought = sum(s for _, name, s in shares if re.match(r'D[1-4] ', name))
    dry = sum(s for _, name, s in shares if name.startswith('D0 '))
    detail = (f'{round(in_drought)}% of the county in drought' if in_drought
              else f'{round(dry)}% abnormally dry' if dry else '')
    lines.append({'view': 'dm', 'label': 'Drought', 'value': county['dm_cat'], 'detail': detail,
                  'colors': [rgb(c) for c, _, _ in shares]})

    soil = next((r[1] for r in dm.rows if len(r) == 2 and r[0].startswith('Soil moisture')), None)
    if soil and soil != 'Not available':
        top = float(re.findall(r'\d+', soil)[-1])
        lines.append({'view': 'soil', 'label': 'Soil moisture', 'value': soil, 'detail': '',
                      'colors': [rgb(class_for(legend, 'soil', top))]})
    else:
        lines.append({'view': 'soil', 'label': 'Soil moisture', 'value': NO_READING, 'detail': '', 'colors': []})

    rain = next((r[1] for r in parse(panel['p30']['nums_html']).rows if len(r) == 2 and r[0].startswith('Last 30 days')),
                None)
    m = re.match(r'(\d+(?:\.\d+)?)%', rain or '')
    if m:
        lines.append({'view': 'p30', 'label': '30-day rain', 'value': f'{rain} of normal', 'detail': '',
                      'colors': [rgb(class_for(legend, 'p30', float(m.group(1))))]})
    else:
        lines.append({'view': 'p30', 'label': '30-day rain', 'value': NO_READING, 'detail': '', 'colors': []})

    lines.append(sites_expected(data, fips, data['gages'], 'flow_class', 'streamgage', 'Streams', 'flow'))
    lines.append(sites_expected(data, fips, data['wells'], 'level_class', 'well', 'Wells', 'wlvl'))

    # The outlook card: the first row of the table after the "Precipitation, ..." heading.
    out = parse(panel['c610p']['nums_html'])
    after = [i for i, (kind, v) in enumerate(out.order) if kind == 'div' and str(v).startswith('Precipitation,')]
    table = next((v for kind, v in out.order[after[0] + 1:] if kind == 'table'), None) if after else None
    days, value = out.rows[table] if table is not None else ('', '')
    words = re.match(r'(.*?)\s*\((.*)\)$', value)           # None for "Equal chances", which has no odds to add
    cls = ' '.join(value.lower().split()[:2]).split('(')[0].strip()
    color = next(c for c, label in legend_classes(legend, 'c610p') if cls in label.lower())
    lines.append({'view': 'c610p', 'label': f'Rain outlook, {days}', 'value': words.group(1) if words else value,
                  'detail': words.group(2) if words else '',
                  'colors': [rgb(color)]})
    return lines


# ---------------------------------------------------------------------------------------------- page helpers
def open_slowly(page, base, hash_=''):
    """Loads the page anew at a link. (Going to a link that differs only after the # would not reload it, and the page
    would rightly keep what an earlier step chose with "Show all" or "Show less".)"""
    page.goto('about:blank')
    page.goto(base + hash_)
    wait_until(page, 'return document.documentElement.dataset.ready === "true";', START_S, 'the page to start')
    wait_map_idle(page, START_S)


def wait_block(page, fips, timeout=15):
    """The block for this county once drawn, or None."""
    end = time.time() + timeout
    while time.time() < end:
        drawn = js(page, LINES)
        if drawn and drawn['fips'] == fips:
            return drawn
        time.sleep(0.05)
    return js(page, LINES)


def drawn_words(drawn):
    return [{k: line[k] for k in ('view', 'label', 'value', 'detail', 'colors')} for line in drawn['lines']]


# ---------------------------------------------------------------------------------------------- the checks
def test_values(c, page, base, out, data):
    """Every line of the four counties against the data files."""
    for fips in COUNTIES:
        open_slowly(page, base, f'#topic=Drought&view=dm&county={fips}')
        drawn = wait_block(page, fips)
        name = data['counties'][fips]['county_name']
        if not c.check(f'{name}: the block is drawn', drawn and drawn['fips'] == fips, drawn):
            continue
        c.check(f'{name}: titled "{name} at a glance"', drawn['title'] == f'{name} at a glance', drawn['title'])
        want = expected_lines(data, fips)
        got = drawn_words(drawn)
        c.check(f'{name}: six lines, one per topic, in order', [g['view'] for g in got] == LINE_VIEWS,
                [g['view'] for g in got])
        for g, w in zip(got, want):
            c.check(f'{name}: {w["label"]} line matches the data ("{w["value"]}")', g == w, (g, w))
        c.check(f'{name}: no line is blank', all(g['value'] for g in got), got)
        c.check(f'{name}: a line without a value says "No reading" and has an empty chip',
                all((line['value'] == NO_READING) == (line['empty'] and not line['colors'])
                    for line in drawn['lines']), drawn['lines'])
        c.check(f'{name}: the Drought Monitor line is pressed in its view',
                [line['pressed'] for line in drawn['lines']] == ['true'] + ['false'] * 5)
        page.screenshot(path=f'{out}/glance-values-{fips}.png')
    # The case the data has today: DeKalb has no 30-day value, no streamgage and no well.
    open_slowly(page, base, f'#topic=Rain&view=p30&county={DEKALB}')
    drawn = wait_block(page, DEKALB)
    rain = next((line for line in drawn['lines'] if line['view'] == 'p30'), {}) if drawn else {}
    # The Dec 29 data had no 30-day value for DeKalb; later days may have one, so the check follows the day's data.
    want = next(line for line in expected_lines(data, DEKALB) if line['view'] == 'p30')['value']
    c.check(f'DeKalb County: 30-day rain says what panels.json gives ("{want}"; "No reading" when not available)',
            rain.get('value') == want, rain)


def test_every_view(c, page, base, data):
    """The block stays for the picked county in every map view; statewide has none."""
    open_slowly(page, base, f'#topic=Drought&view=dm&county={HOWELL}')
    missing = []
    for button in data['meta']['view_buttons']:
        switch_view(page, button['topic'], button['key'], HOWELL)
        drawn = wait_block(page, HOWELL, timeout=10)
        visible = js(page, '''const b = document.getElementById("county-glance");
          return !!b && b.getBoundingClientRect().height > 0;''')
        if not (drawn and drawn['fips'] == HOWELL and visible):
            missing.append(button['key'])
        elif button['key'] in LINE_VIEWS:
            pressed = [line['view'] for line in drawn['lines'] if line['pressed'] == 'true']
            if pressed != [button['key']]:
                missing.append(f'{button["key"]} (pressed {pressed})')
    c.check('the block shows in every map view for the picked county, and the line of the view on screen is pressed',
            not missing, missing)
    js(page, 'location.hash = "topic=Drought&view=dm";')
    time.sleep(0.5)
    c.check('statewide: no block', not js(page, '''const b = document.getElementById("county-glance");
      return !!b && b.isConnected && b.getBoundingClientRect().height > 0;'''))


def test_clicks(c, page, base, out):
    """Each line opens its map and keeps the county; the address follows."""
    open_slowly(page, base, f'#topic=Drought&view=dm&county={HOWELL}')
    wait_block(page, HOWELL)
    # The first line opens another map, where the block folds (the card is about that map) and the focus, whose line is
    # now hidden, is on the button that opens it. Opened there, it stays open for the maps that follow.
    page.click('#county-glance .glance-line[data-view="soil"]')
    fold = wait_fold(page, 'false')
    c.check('clicking the soil line opens that map, and the block folds there', 'view=soil' in current_hash(page)
            and fold and not fold['linesShown'], (current_hash(page), fold))
    c.check('the focus is on the button that opens the block again',
            js(page, 'return document.activeElement.className;') == 'glance-toggle')
    page.click('#county-glance .glance-toggle')
    for view in LINE_VIEWS[1:] + ['dm']:
        page.click(f'#county-glance .glance-line[data-view="{view}"]')
        drawn = wait_block(page, HOWELL)
        h = current_hash(page)
        pressed = [line['view'] for line in drawn['lines'] if line['pressed'] == 'true'] if drawn else []
        c.check(f'clicking the {view} line opens that map for Howell County',
                f'view={view}' in h and f'county={HOWELL}' in h and pressed == [view], (h, pressed))
        if view == 'wlvl':
            wait_map_idle(page, START_S)
            page.screenshot(path=f'{out}/glance-click-wells.png')
    page.focus('#county-glance .glance-line[data-view="p30"]')
    page.keyboard.press('Enter')
    c.check('the lines work from the keyboard (Enter)', 'view=p30' in current_hash(page), current_hash(page))
    # The block is drawn anew for the new view; keyboard focus must stay on that line, not fall to <body>.
    wait_block(page, HOWELL)
    time.sleep(0.5)   # the second draw, a frame later
    focused = js(page, 'const a = document.activeElement; return a.matches("#county-glance .glance-line") ? a.dataset.view : a.tagName;')
    c.check('after Enter on a line, keyboard focus stays on that line', focused == 'p30', focused)
    # Back returns to the view before, still with the county, and the block follows.
    page.go_back()
    drawn = wait_block(page, HOWELL)
    pressed = [line['view'] for line in drawn['lines'] if line['pressed'] == 'true'] if drawn else []
    c.check('Back returns to the map before and the block follows', 'view=dm' in current_hash(page)
            and pressed == ['dm'], (current_hash(page), pressed))


def test_address(c, page, base, data):
    """A new county in the address (a pasted link) redraws the block for it."""
    open_slowly(page, base, f'#topic=Streams&view=flow&county={HOWELL}')
    wait_block(page, HOWELL)
    js(page, f'location.hash = "topic=Streams&view=flow&county={BOONE}";')
    drawn = wait_block(page, BOONE)
    c.check('a change of county in the address redraws the block for that county',
            drawn and drawn['fips'] == BOONE and drawn_words(drawn) == expected_lines(data, BOONE),
            drawn and drawn['title'])


def test_slot(c, page, base):
    """Once the page has the right card's slot (#data-extra), the block moves into it and its own box goes."""
    open_slowly(page, base, f'#topic=Drought&view=dm&county={HOWELL}')
    wait_block(page, HOWELL)
    js(page, '''const card = document.createElement("div"); card.id = "data-card";
      const extra = document.createElement("div"); extra.id = "data-extra"; card.append(extra);
      document.body.append(card);''')
    js(page, f'location.hash = "topic=Drought&view=soil&county={BOONE}";')
    wait_block(page, BOONE)
    where = js(page, '''const b = document.getElementById("county-glance");
      return { parent: b && b.parentElement.id, fallback: !!document.getElementById("glance-fallback") };''')
    c.check('with the #data-extra slot the block goes into it and the fixed box is removed',
            where == {'parent': 'data-extra', 'fallback': False}, where)


def test_fit(c, browser, base, out, errors, name, viewport):
    """The block is on screen and nothing in it runs past its box; no stray words on screen."""
    phone = viewport['width'] < 600
    extra = {'has_touch': True, 'is_mobile': True} if phone else {}
    page = new_page(browser, viewport, errors, **extra)
    page.set_default_timeout(120000)
    for fips in (HOWELL, ST_LOUIS_COUNTY):
        open_slowly(page, base, f'#topic=Drought&view=dm&county={fips}')
        wait_block(page, fips)
        if phone:   # there the right card waits behind the Numbers button; a hidden block would pass every check below
            page.click('#numbers-btn')
            time.sleep(0.5)
        # The right card scrolls when its contents are taller than its space (a short window): scroll the block in.
        js(page, 'document.getElementById("county-glance").scrollIntoView({ block: "nearest" });')
        time.sleep(0.2)
        fit = js(page, FIT)
        c.check(f'{name}: the block is inside the window ({fips})',
                fit['left'] >= 0 and fit['right'] <= fit['width'] + 1 and fit['top'] >= 0
                and fit['top'] < fit['bottom'] <= fit['height'] + 1, fit)
        c.check(f'{name}: nothing in the block runs past its box ({fips})', fit['wide'] == 0, fit)
        c.check(f'{name}: no sideways scrolling of the page ({fips})', fit['scroll'] <= fit['width'] + 1, fit)
        bad = bad_text(page)
        c.check(f'{name}: no NaN, null, undefined or None on screen ({fips})', not bad, bad)
        page.screenshot(path=f'{out}/glance-{name}-{fips}.png')
    page.context.close()


FOLD = '''
  const b = document.getElementById("county-glance");
  if (!b) return null;
  const t = b.querySelector(".glance-toggle"); const lines = b.querySelector(".glance-lines");
  const summary = b.querySelector(".glance-summary");
  const extra = document.getElementById("data-extra");
  const tops = [...extra.children].filter((e) => e.offsetHeight).map((e) => [e.className, e.getBoundingClientRect().top]);
  return { expanded: t && t.getAttribute("aria-expanded"), linesShown: lines.offsetHeight > 0,
           summaryShown: !!summary && summary.offsetHeight > 0,
           summaryChips: summary ? summary.querySelectorAll(".glance-chip").length : 0,
           last: tops.sort((a, b) => a[1] - b[1]).map((x) => x[0]).pop() };'''


def wait_fold(page, expanded, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        fold = js(page, FOLD)
        if fold and fold['expanded'] == expanded:
            return fold
        time.sleep(0.1)
    return js(page, FOLD)


def switch_view(page, topic, view, fips):
    """Goes to another view without leaving the page, and waits until that view and its block are on screen: the block
    may look the same in both views, so its look alone does not tell that the new one is drawn."""
    js(page, f'location.hash = "topic={topic}&view={view}&county={fips}";')
    wait_until(page, f'''const b = document.getElementById("county-glance");
      return document.documentElement.dataset.view === "{view}" && !!b && b.dataset.fips === "{fips}";''',
               60, f'the {view} view')


DM_WORDS = re.compile(r'\bD[0-4]\b|abnormally dry|drought', re.I)


def test_fold(c, page, base, out):
    """Open on the Drought Monitor view; one line (its title and button, no Drought Monitor words) on every other view,
    and in Better or worse; the last block of the card; and the reader's choice holds from view to view."""
    open_slowly(page, base, f'#topic=Drought&view=dm&county={HOWELL}')
    wait_block(page, HOWELL)
    fold = wait_fold(page, 'true')
    c.check('fold: on the Drought Monitor view the block is open', fold and fold['linesShown'] and not fold['summaryShown'], fold)
    page.click('.change-toggle')
    fold = wait_fold(page, 'false')
    c.check('fold: in Better or worse it folds', fold and not fold['linesShown'] and not fold['summaryShown'], fold)
    for topic, view in (('Drought', 'rare'), ('Rain', 'p30'), ('Streams', 'flow'), ('Outlook', 'c610p')):
        switch_view(page, topic, view, HOWELL)
        fold = wait_fold(page, 'false')
        text = page.locator('#county-glance').inner_text()
        c.check(f'fold: on {view} it is one line without Drought Monitor words', fold and not fold['linesShown']
                and not fold['summaryShown'] and not DM_WORDS.search(text), (fold, text))
    switch_view(page, 'Drought', 'rare', HOWELL)
    wait_until(page, 'return !!document.getElementById("rare-extra");', 20, 'the rare block')
    fold = js(page, FOLD)
    c.check('fold: County at a glance is the last block of the right card', fold and fold['last'] == 'glance', fold)
    page.click('#county-glance .glance-toggle')
    fold = js(page, FOLD)
    c.check('fold: "Show all" opens the six lines', fold['expanded'] == 'true' and fold['linesShown'], fold)
    page.screenshot(path=f'{out}/glance-fold-open.png')
    switch_view(page, 'Rain', 'p30', BOONE)
    fold = js(page, FOLD)
    c.check('fold: opened by the reader, it stays open on the next view and county', fold['expanded'] == 'true', fold)
    page.click('#county-glance .glance-toggle')
    switch_view(page, 'Drought', 'dm', BOONE)
    fold = wait_fold(page, 'false')
    c.check('fold: folded by the reader, it stays folded on the Drought Monitor, with its six chips and words',
            fold and fold['expanded'] == 'false' and fold['summaryShown'] and fold['summaryChips'] == 6, fold)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--base', default='http://127.0.0.1:8805/', help='address of the served site')
    parser.add_argument('--out', default='ui-shots-glance', help='folder for the screenshots')
    args = parser.parse_args()
    base = args.base if args.base.endswith('/') else args.base + '/'
    os.makedirs(args.out, exist_ok=True)
    c = Checks()
    errors = []
    with sync_playwright() as playwright:
        browser = launch(playwright)
        page = new_page(browser, VIEWPORTS[0][1], errors)
        page.set_default_timeout(120000)
        open_slowly(page, base)
        fetch = lambda path: js(page, f'return fetch("data/{path}").then((r) => r.json());')
        counties = fetch('counties.geojson')
        data = {'meta': fetch('meta.json'), 'panels': fetch('panels.json'), 'legend': fetch('legend.json'),
                'counties': {f['properties']['fips']: f['properties'] for f in counties['features']},
                'gages': fetch('gages.geojson')['features'], 'wells': fetch('wells.geojson')['features']}
        if not c.check('the data has the four test counties', all(f in data['panels'] for f in COUNTIES)):
            sys.exit(1)
        steps = [lambda: test_values(c, page, base, args.out, data),
                 lambda: test_every_view(c, page, base, data),
                 lambda: test_clicks(c, page, base, args.out),
                 lambda: test_address(c, page, base, data),
                 lambda: test_slot(c, page, base),
                 lambda: test_fold(c, page, base, args.out)]
        steps += [lambda n=n, v=v: test_fit(c, browser, base, args.out, errors, n, v) for n, v in VIEWPORTS]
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
