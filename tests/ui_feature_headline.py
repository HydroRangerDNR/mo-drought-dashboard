"""Browser test of the view headlines of the story card (site/js/features/headline.js).

For every map view, statewide and for Howell (29091: no streamgage, three wells, Phase 4) and Boone (29019: one
streamgage, wells, Phase 0), it works out the expected short line, headline and subline here on its own, from the
data files the page loads (panels.json, legend.json, places.json, the view files under data/views/, gages.geojson,
wells.geojson, chart.json, counties.geojson), and compares them with the page. The evaporative demand share is
computed here with an equal-area projection and a fine grid of points (the page uses the spherical area formula and
a coarser grid), so the two agree within one point statewide and two points in a county.

It also checks that the Drought Monitor view keeps the pipeline's headline (also after another view), that no other view
ever shows it (a view with no value for a place says so), that the paragraph under the headline is the view's own, as
the pipeline wrote it, without repeating the headline, with the four then-and-now numbers on the Drought Monitor only,
that the Drought Monitor's chart line is the pipeline's, that its paragraph and the headlines of the other views agree
(30-day rain, streamgages, wells), that the River DroughtCast headline follows the forecast week (address and slider), that a
change of the address redraws it, that it fits at 1440x900, 1280x650 and 390x844, no em dash, no NaN, null,
undefined or None, and no console errors. Screenshots go to --out.

Usage (from the repository root, with the site served locally):
    python3 -m http.server 8822 --directory site &
    python3 tests/ui_feature_headline.py --base http://127.0.0.1:8822/ --out /tmp/ui-headline

Exit code 0 when every check passes, 1 otherwise.
"""
import argparse
import html
import json
import os
import re
import sys
import time
import urllib.request
from html.parser import HTMLParser

import numpy as np
from matplotlib.path import Path
from playwright.sync_api import sync_playwright

from ui_smoke import Checks, launch, new_page, js, wait_until, wait_map_idle, bad_text, FAILED_ANSWERS

STATEWIDE, HOWELL, BOONE = '29000', '29091', '29019'
PLACES = [STATEWIDE, HOWELL, BOONE]
VIEWPORTS = [('desktop', {'width': 1440, 'height': 900}), ('laptop', {'width': 1280, 'height': 650}),
             ('phone', {'width': 390, 'height': 844})]
START_S = 120
MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
MONTH_NAMES = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October',
               'November', 'December']
DAY = r'\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) \d{1,2}(?:-\d{1,2})?\b'
KICKER = {
    'soil': 'Soil moisture', 'pdsi': 'Palmer index', 'eddi': 'Evaporative demand', 'rare': 'How rare is this',
    'plan': 'Plan indices', 'reports': 'Condition reports', 'p30': 'Rain, last 30 days', 'r7': 'Rain, last 7 days',
    'd120': 'Rain, last 120 days', 'qpf': 'Rain forecast', 'flow': 'Streamflow', 'dcast': 'Drought forecast',
    'res': 'Reservoirs', 'wlvl': 'Well levels', 'wtr': 'Well trends', 'c610p': 'Precipitation outlook',
    'c814p': 'Precipitation outlook', 'c610t': 'Temperature outlook', 'c814t': 'Temperature outlook',
    'haz': 'Hazards outlook'}

HERO = '''const box = document.querySelector("#hero .hero-box");
  if (!box) return null;
  return { view: box.dataset.headline || "", lines: [...box.querySelectorAll(":scope > div > div")].map((d) => d.textContent.trim()) };'''


# ---------------------------------------------------------------------------------------------- the data, read here
def fetch(base, path):
    with urllib.request.urlopen(base + 'data/' + path) as answer:
        return json.load(answer)


class Panel(HTMLParser):
    """A panel's HTML read as the reader sees it: two-cell rows (with the text heading above their table) and the
    plain text lines (divs without elements inside)."""

    def __init__(self, html):
        super().__init__()
        self.rows, self.texts = [], []
        self.heading = ''
        self.stack = []        # open tags
        self.cells = None      # the cells of the open row
        self.text = None       # text of the open div, None when it has an element inside
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if self.stack and self.stack[-1] == 'div':
            self.text = None   # the open div has an element inside: not a text line
        self.stack.append(tag)
        if tag == 'tr':
            self.cells = []
        elif tag == 'td' and self.cells is not None:
            self.cells.append('')
        elif tag == 'div' and 'td' not in self.stack[:-1]:
            self.text = ''

    def handle_endtag(self, tag):
        while self.stack:
            top = self.stack.pop()
            if top == tag:
                break
        if tag == 'tr' and self.cells is not None:
            if len(self.cells) == 2:
                self.rows.append({'label': self.cells[0].strip(), 'value': self.cells[1].strip(),
                                  'heading': self.heading})
            self.cells = None
        elif tag == 'div' and self.text is not None:
            self.heading = self.text.strip()
            self.texts.append(self.heading)
            self.text = None

    def handle_data(self, data):
        if self.cells is not None and 'td' in self.stack:
            self.cells[-1] += data
        if self.text is not None:
            self.text += data

    def value(self, pattern):
        for row in self.rows:
            m = re.search(pattern, row['label'])
            if m:
                return row['value'], m
        return None, None


def legend_head(data, view):
    spans = re.findall(r'<span[^>]*>(.*?)</span>', data['legend'][view].split('</div>')[0])
    clean = [re.sub(r'<[^>]+>', '', s).replace('&#x27;', "'").strip().lstrip('·').strip() for s in spans]
    return (clean + ['', ''])[0], (clean + ['', ''])[1]


def view_date(data, view):
    title, sub = legend_head(data, view)
    days = re.findall(DAY, f'{title} {sub}')
    if days:
        return days[-1]
    month = re.search(r'\b(%s) \d{4}\b' % '|'.join(MONTH_NAMES), f'{title} {sub}')
    return month.group(0) if month else ''


def lower1(t):
    return t[:1].lower() + t[1:]


def upper1(t):
    return t[:1].upper() + t[1:]


def n_of(n, one, many):
    return f'{n} {one if n == 1 else many}'


def is_are(*counts):
    return 'is' if 1 in counts else 'are'


# Equal-area share of the evaporative demand map: Lambert cylindrical equal-area (x = longitude, y = sine of latitude)
# keeps areas, so the plain shoelace area there is the true share. A county's share is counted on a 160 x 160 grid.
def polygons(geometry):
    return [geometry['coordinates']] if geometry['type'] == 'Polygon' else geometry['coordinates']


def shoelace(ring):
    x = np.radians(np.array([p[0] for p in ring]))
    y = np.sin(np.radians(np.array([p[1] for p in ring])))
    return abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))) / 2


def area(geometry):
    return sum(shoelace(rings[0]) - sum(shoelace(h) for h in rings[1:]) for rings in polygons(geometry))


def inside(geometry, points):
    hit = np.zeros(len(points), bool)
    for rings in polygons(geometry):
        odd = np.zeros(len(points), bool)
        for ring in rings:
            odd ^= Path(np.array(ring)).contains_points(points)
        hit |= odd
    return hit


def eddi_share(data, fips):
    features = data['eddi']['features']
    if fips == STATEWIDE:
        total = sum(area(f['geometry']) for f in features)
        return 100 * sum(area(f['geometry']) for f in features if f['properties']['cls'] <= 3) / total
    county = data['county'][fips]
    xs = [p[0] for rings in polygons(county['geometry']) for p in rings[0]]
    ys = [p[1] for rings in polygons(county['geometry']) for p in rings[0]]
    gx, gy = np.meshgrid(np.linspace(min(xs), max(xs), 160), np.linspace(min(ys), max(ys), 160))
    points = np.column_stack([gx.ravel(), gy.ravel()])
    points = points[inside(county['geometry'], points)]
    high = covered = 0
    for f in features:
        hit = inside(f['geometry'], points)
        covered += hit.sum()
        high += hit.sum() if f['properties']['cls'] <= 3 else 0
    return 100 * high / covered


def no_value(name):
    """What a view says of a place it has no value for."""
    return f'No value for {name} today', 'Sources, in the menu, has the state of each dataset'


def expected(data, view, fips, week=1):
    """(head, sub) the page should show, the share for eddi (compared within a tolerance), or None for the
    pipeline's own headline (the Drought Monitor view)."""
    sw = fips == STATEWIDE
    name = data['places'][fips]['county_name']
    panel = Panel(data['panels'][fips][view]['nums_html'])
    title, sub = legend_head(data, view)
    if view == 'dm':
        return None
    row = {'soil': r'^Soil moisture', 'pdsi': r'^Palmer index, ', 'p30': r'^Last 30 days, % of normal', 'r7': r'^Last 7 days',
           'd120': r'^Last 120 days vs normal', 'qpf': r'^Next 7 days, forecast issued ', 'rare': r'^Palmer index, '}.get(view)
    if row and panel.value(row)[0] in (None, 'Not available'):
        return no_value(name)
    if view == 'soil':
        if sw:
            v, _ = panel.value(r'^Soil moisture driest 10%')
            return f'Soil is in its driest 10% in {n_of(int(v.split()[0]), "county", "counties")}', \
                'For the time of year, 0-100 cm deep'
        v, _ = panel.value(r'^Soil moisture, 0-100 cm')
        return f'Soil moisture is in the {v}', 'For the time of year, 0-100 cm deep. Lower is drier'
    if view == 'pdsi':
        v, m = panel.value(r'^Palmer index, (\w+), state average' if sw else r'^Palmer index, (\w+) \(monthly\)')
        number, words = v.split(', ', 1)
        return f'Palmer index was {number} in {m.group(1)}', \
            f'{upper1(words)}{", state average" if sw else ""}. The map is newer: {view_date(data, "pdsi")}'
    if view == 'eddi':
        return ('share', eddi_share(data, fips), name, '80th percentile or higher, ' +
                re.search(r'\d+ weeks? to \w+ \d+', sub).group(0))
    until = lower1(sub)
    if view == 'p30':
        v, _ = panel.value(r'^Last 30 days, % of normal')
        return f'Rain was {v} of normal', ', '.join(x for x in ['Last 30 days', 'county average' if sw else '', until] if x)
    if view == 'r7':
        v, _ = panel.value(r'^Last 7 days')
        amount = 'No measurable rain' if v == '0.00 in' else f'{v} of rain'
        return f'{amount} in the last 7 days', upper1(', '.join(x for x in ['county average' if sw else '', until] if x))
    if view == 'd120':
        v, _ = panel.value(r'^Last 120 days vs normal')
        return f'Rain was {lower1(v)}', ', '.join(x for x in ['Last 120 days', 'county average' if sw else '', until] if x)
    if view == 'qpf':
        v, m = panel.value(r'^Next 7 days, forecast issued (.+)$')
        return f'{upper1(v)} of rain expected', \
            f'Next 7 days{", county average" if sw else ""}, forecast issued {m.group(1)}'
    if view in ('flow', 'wlvl', 'wtr'):
        return sites_expected(data, view, fips, name)
    if view == 'dcast':
        weeks = data['chart']['dcast']['weeks']
        y, mo, d = map(int, weeks[week - 1].split('-'))
        issued = re.search(DAY, sub).group(0)
        gages = [f['properties'] for f in data['dcast']['features']
                 if (sw or f['properties']['fips'] == fips) and f['properties'].get(f'cls_w{week}')]
        if not gages:
            return no_value(name) if sw else (f'No forecast streamgage in {name}',
                                    'Forecast streamgages in neighboring counties are on the map')
        dry = sum(g[f'cls_w{week}'] in ('moderate', 'severe', 'extreme') for g in gages)
        return f'{dry} of {n_of(len(gages), "streamgage", "streamgages")} {is_are(dry, len(gages))} forecast in drought', \
            f'Week {week}, {MONTHS[mo - 1]} {d}. USGS forecast issued {issued}'
    if view == 'res':
        lakes = [dict(f['properties'], how=f['properties']['hover_line'].split(' · ')[-1])
                 for f in data['res']['features']]
        compared = [x for x in lakes if 'normal pool' in x['how']]
        below = sum('below normal pool' in x['how'] for x in compared)
        whole = f'{below} of {len(compared)} lakes are below normal pool'
        if sw:
            return whole, sub
        mine = [x for x in lakes if x.get('fips') == fips]
        if mine:
            m = mine[0]
            return (f'{m["name"]} is {m["how"]}' if 'normal pool' in m['how'] else f'{m["name"]}: {lower1(m["how"])}',
                    f'Statewide, {lower1(whole)}')
        return whole, f'Statewide list. No lake on it is in {name}'
    if view == 'plan':
        plan = data['plan']
        phase_name = lambda cls: re.sub(r'^(Phase \d) (.+)$', r'\1 (\2)', cls[1])
        if sw:
            phases = list(plan['fips'].values())
            top = max(phases)
            return f'Indices point to Phase 1 or higher in {sum(p >= 1 for p in phases)} of {len(phases)} counties', \
                f'Highest: {phase_name(plan["classes"][top])} in {n_of(phases.count(top), "county", "counties")}'
        phase = plan['fips'][fips]
        a, b = re.search(r'(\d+) of (\d+) primary indices', plan['hover'][fips]).groups()
        return f'Indices point to {phase_name(plan["classes"][phase])}', \
            f'{a} of {b} primary indices with a value point to Phase {phase}'
    if view == 'rare':
        v, _ = panel.value(r'^Palmer index, \w+ \d{4}')
        number, rank = v.split(', ')
        if sw:
            month = re.search(r'\b(%s)\b' % '|'.join(MONTH_NAMES), title).group(0)
            return f'{upper1(rank)} {month} {re.search(r"since \d{4}", sub).group(0)}', f'By Palmer index: {number}'
        return data['rare']['hover'][fips], f'By Palmer index: {number}'
    if view == 'reports':
        mine = [f['properties'] for f in data['reports']['features'] if sw or f['properties'].get('fips') == fips]
        if not mine:
            return 'No condition reports in the last 60 days', 'Reports from other counties are on the map'
        dry = sum(r['hover_line'].split(' · ')[-1].lower().endswith('dry') for r in mine)
        run_month = int(data['meta']['run_started'][5:7]) - 1
        days = [re.search(DAY, r['kind_label']).group(0) for r in mine]

        def order(day):
            mon, d = day.split()
            m = MONTHS.index(mon)
            return (m - 12 if m > run_month else m) * 40 + int(d)
        says = 'No report describes' if dry == 0 else f'{dry} {"describes" if dry == 1 else "describe"}'
        return f'{n_of(len(mine), "condition report", "condition reports")} in the last 60 days', \
            f'{says} dry conditions. Newest {max(days, key=order)}'
    if view in ('c610p', 'c814p', 'c610t', 'c814t'):
        kind = 'Precipitation' if view.endswith('p') else 'Temperature'
        period = re.search(DAY, title).group(0)
        row = next(r for r in panel.rows if r['heading'].startswith(kind) and r['label'] == period)
        word, chance = re.match(r'^(.*) \((.*)\)$', row['value']).groups()
        return f'{word}, {period}', f'{kind}{", most counties" if sw else ""}. {upper1(chance)}'
    if view == 'haz':
        period = re.search(DAY, title).group(0)
        tail = f'Forecast for {period}. Not a Drought Monitor category'
        if sw:
            n = int(next(re.match(r'^(\d+) count', t).group(1) for t in panel.texts if re.match(r'^\d+ count', t)))
            return f'{n_of(n, "county", "counties")} {is_are(n)} in a drought risk area', tail
        if any(t.startswith('Not in a drought risk area') for t in panel.texts):
            return f'{name} is not in a drought risk area', tail
        return f'{name} is in a drought risk area', tail
    raise ValueError(view)


def sites_expected(data, view, fips, name):
    sw = fips == STATEWIDE
    file = 'gages' if view == 'flow' else 'wells'
    mine = [f['properties'] for f in data[file]['features'] if sw or f['properties']['fips'] == fips]
    word, many = ('streamgage', 'streamgages') if view == 'flow' else ('well', 'wells')
    if not mine:
        return (f'No streamgage in {name}', 'Streamgages in neighboring counties are on the map') if view == 'flow' \
            else (f'No monitoring well in {name}', 'Wells in neighboring counties are on the map')
    if view == 'wtr':
        count = {k: sum(s['trend_class'] == k for s in mine) for k in ('Rising', 'Steady', 'Falling')}
        unknown = len(mine) - sum(count.values())
        rest = [f'{count["Steady"]} steady' if count['Steady'] else '', f'{unknown} without enough data' if unknown else '']
        return f'{n_of(count["Rising"], "well", "wells")} {is_are(count["Rising"])} rising, {count["Falling"]} falling', \
            ', '.join(['30-day trend'] + [r for r in rest if r])
    key = 'flow_class' if view == 'flow' else 'level_class'
    ranked = [s for s in mine if s.get(key) and s[key] != 'Not ranked']
    below = sum('below normal' in s[key].lower() for s in ranked)
    much = sum(s[key] == 'Much below normal' for s in ranked)
    if view == 'flow' and sw:
        return f'{round(100 * below / len(ranked))}% of streamgages are below normal', \
            f'{below} of {len(ranked)} ranked streamgages, {much} much below normal'
    if sw:
        return f'{below} of {len(ranked)} ranked wells are below normal', f'For the date, {much} much below normal'
    # A county counts all its sites (as the paragraph does) and names the unranked ones.
    unranked = len(mine) - len(ranked)
    sub = ', '.join(x for x in ['For the date', f'{much} much below normal' if much else '',
                                f'{unranked} not ranked' if unranked else ''] if x)
    return f'{below} of {n_of(len(mine), word, many)} {is_are(below, len(mine))} below normal', sub


def load_data(base):
    names = {'meta': 'meta.json', 'places': 'places.json', 'panels': 'panels.json', 'legend': 'legend.json',
             'gages': 'gages.geojson', 'wells': 'wells.geojson', 'chart': 'chart.json',
             'counties': 'counties.geojson', 'eddi': 'views/eddi.geojson', 'dcast': 'views/dcast.geojson',
             'res': 'views/res.geojson', 'plan': 'views/plan.json', 'rare': 'views/rare.json',
             'reports': 'views/reports.geojson'}
    data = {key: fetch(base, path) for key, path in names.items()}
    data['county'] = {f['properties']['fips']: f for f in data['counties']['features']}
    return data


# ---------------------------------------------------------------------------------------------- the page
def open_slowly(page, base, hash_=''):
    page.goto(base + hash_)
    wait_until(page, 'return document.documentElement.dataset.ready === "true";', START_S, 'the page to start')
    wait_until(page, 'return (document.documentElement.dataset.features || "").split(" ").includes("headline");',
               START_S, 'the headline module')
    wait_map_idle(page, START_S)


def go(page, hash_):
    page.evaluate(f'() => {{ location.hash = {json.dumps(hash_)}; }}')


def hash_for(meta, view, fips, extra=''):
    topic = next(b['topic'] for b in meta['view_buttons'] if b['key'] == view)
    return f'#topic={topic}&view={view}' + ('' if fips == STATEWIDE else f'&county={fips}') + extra


def kicker_of(data, view, fips):
    date = view_date(data, view)
    return f'{data["places"][fips]["county_name"]} · {KICKER[view]}' + (f', {date}' if date else '')


def pipeline_lines(data, fips):
    html = data['places'][fips]['hero_html']
    return [re.sub(r'<[^>]+>', '', d).strip() for d in re.findall(r'<div style="font-size[^"]*">(.*?)</div>', html)]


def read_hero(page, want_view, want_lines=None, timeout=60):
    """The headline once the page shows the wanted view's box (and, when given, the wanted lines).
    It returns as soon as they match; the long limit only gives a slow, busy machine time to redraw."""
    end = time.time() + timeout
    hero = None
    while time.time() < end:
        hero = js(page, HERO)
        if hero and hero['view'] == want_view and (want_lines is None or hero['lines'] == want_lines):
            return hero
        time.sleep(0.15)
    return hero


def test_every_view(c, page, data, table):
    meta = data['meta']
    for fips in PLACES:
        for button in meta['view_buttons']:
            view = button['key']
            want = expected(data, view, fips)
            go(page, hash_for(meta, view, fips))
            where = f'{view} at {fips}'
            if want is None:
                lines = pipeline_lines(data, fips)
                hero = read_hero(page, 'pipeline', lines)
                c.check(f'{where}: keeps the pipeline headline', hero and hero['lines'] == lines, hero)
            elif want[0] == 'share':
                _, share, name, sub = want
                hero = read_hero(page, view)
                head = hero['lines'][1] if hero else ''
                m = re.match(r'^(\d+)% of (.+) has high evaporative demand$', head)
                limit = 1 if fips == STATEWIDE else 2
                c.check(f'{where}: share within {limit} point(s) of the equal-area value {share:.1f}%',
                        bool(m) and m.group(2) == name and abs(int(m.group(1)) - share) <= limit + 0.5, head)
                c.check(f'{where}: short line and subline', hero and hero['lines'][0] == kicker_of(data, view, fips)
                        and hero['lines'][2] == sub, hero)
            else:
                lines = [kicker_of(data, view, fips), want[0], want[1]]
                hero = read_hero(page, view, lines)
                c.check(f'{where}: "{want[0]}"', hero and hero['lines'] == lines,
                        f'page {hero and hero["lines"]} expected {lines}')
            table.append((fips, view, hero['lines'] if hero else None))
            text = ' '.join(hero['lines']) if hero else ''
            c.check(f'{where}: no em dash and no NaN/null/undefined/None in the headline',
                    '\u2014' not in text and not re.search(r'\b(NaN|undefined|null|None)\b', text), text)


def words_of(html_text):
    """The words of a piece of HTML, one space between them."""
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', html_text))).strip()


def test_paragraph(c, page, data):
    """The paragraph under the headline is the view's own, as the pipeline wrote it, and does not repeat the headline.
    The Drought Monitor's, which names rain, streams and wells too, agrees with the other views' headlines."""
    meta = data['meta']
    # Compared without spaces: the pipeline's HTML puts table cells side by side with no space between.
    squeeze = lambda t: re.sub(r'\s+', '', t)
    shown_now = 'return { text: document.getElementById("take").textContent, table: !!document.querySelector("#take table") };'
    for fips in PLACES:
        take = words_of(data['places'][fips]['take_html'])
        heads, subs = {}, {}
        for button in meta['view_buttons']:
            view = button['key']
            go(page, hash_for(meta, view, fips))
            if view == 'dm':
                read_hero(page, 'pipeline', pipeline_lines(data, fips))
                # v4 shortens the look-back labels in the story card ("12 weeks ago" reads "12 wks ago", full words in a
                # tooltip, site/js/panels.js shortenWeeks); every other word is the pipeline's.
                want = re.sub(r'\b(\d+) weeks ago\b', r'\1 wks ago', take)
                shown = js(page, shown_now)
                c.check(f'{fips} dm: the paragraph is the pipeline\'s, unchanged, with its then-and-now numbers',
                        squeeze(shown['text']).startswith(squeeze(want)) and shown['table'], shown)
                tips = js(page, 'return [...document.querySelectorAll("#take span[title]")].map((s) => s.title);')
                c.check(f'{fips} dm: shortened look-back labels keep the pipeline\'s words as a tooltip',
                        all(re.fullmatch(r'\d+ weeks ago', t) for t in tips) and len(tips) == len(re.findall(r'wks ago', want)),
                        tips)
                continue
            hero = read_hero(page, view)
            heads[view] = hero['lines'][1] if hero else ''
            subs[view] = hero['lines'][2] if hero else ''
            own = data['panels'][fips][view].get('take_html')
            if not own:
                print(f'note  {view} has no paragraph of its own yet: not tested')
                continue
            shown = js(page, shown_now)
            c.check(f'{fips} {view}: the paragraph is the view\'s own, unchanged, without the Drought Monitor\'s numbers',
                    squeeze(shown['text']).startswith(squeeze(words_of(own))) and not shown['table'], shown)
            c.check(f'{fips} {view}: the paragraph does not repeat the headline', heads[view].lower() not in words_of(own).lower(),
                    [heads[view], words_of(own)])
        # The line above the chart is the pipeline's chart_title_html word for word (mock-up v4 shows it whole), with
        # the same words as its tooltip in case a narrow dock cuts it off.
        go(page, hash_for(meta, 'dm', fips))
        want = words_of(data['panels'][fips]['dm']['chart_title_html'])
        read_line = ('const t = document.getElementById("chart-title"); '
                     'return { text: t.textContent.replace(/\\s+/g, " ").trim(), tip: t.title };')
        end = time.time() + 30
        line = js(page, read_line)
        while line['text'] != want and time.time() < end:   # the page may still show the last view's line
            time.sleep(0.2)
            line = js(page, read_line)
        c.check(f'{fips} dm: the chart line is the pipeline\'s, unchanged, and whole in its tooltip',
                line['text'] == want and line['tip'] == want, [line, want])
        rain = re.search(r'last 30 days was (\d+)% of normal', take)
        if rain:
            c.check(f'{fips}: 30-day rain in the headline matches the paragraph ({rain.group(1)}%)',
                    f'{rain.group(1)}% of normal' in heads['p30'], heads['p30'])
        if re.search(r'no streamgage', take, re.I):
            c.check(f'{fips}: "no streamgage" in both', heads['flow'].startswith('No streamgage'), heads['flow'])
        wells = re.search(r'(\d+) of (\d+) wells are (much )?below normal', take)
        if wells and fips != STATEWIDE:
            part, whole, much = wells.groups()
            ok = re.match(rf'^\d+ of {whole} wells? (is|are) below normal$', heads['wlvl']) and (
                f'{part} much below normal' in subs['wlvl'] if much else heads['wlvl'].startswith(f'{part} of'))
            c.check(f'{fips}: wells below normal agree with the paragraph ({wells.group(0)})', bool(ok),
                    f'{heads["wlvl"]} / {subs["wlvl"]}')


def test_back_to_dm(c, page, data):
    meta = data['meta']
    go(page, hash_for(meta, 'p30', HOWELL))
    read_hero(page, 'p30')
    go(page, hash_for(meta, 'dm', HOWELL))
    lines = pipeline_lines(data, HOWELL)
    hero = read_hero(page, 'pipeline', lines)
    c.check('Drought Monitor after another view (same county): the pipeline headline is back',
            hero and hero['lines'] == lines, hero)


def test_dcast_week(c, page, data):
    meta = data['meta']
    go(page, hash_for(meta, 'flow', STATEWIDE))
    read_hero(page, 'flow')
    go(page, hash_for(meta, 'dcast', STATEWIDE, '&week=8'))
    head, sub = expected(data, 'dcast', STATEWIDE, week=8)
    lines = [kicker_of(data, 'dcast', STATEWIDE), head, sub]
    hero = read_hero(page, 'dcast', lines)
    c.check(f'DroughtCast: a link with week=8 shows week 8 ("{head}")', hero and hero['lines'] == lines, hero)
    slider = page.locator('.dcast-week-range')
    if c.check('DroughtCast: the week slider is on the page', slider.count() == 1):
        slider.evaluate('(el) => { el.value = "4"; el.dispatchEvent(new Event("input", { bubbles: true })); }')
        head, sub = expected(data, 'dcast', STATEWIDE, week=4)
        lines = [kicker_of(data, 'dcast', STATEWIDE), head, sub]
        hero = read_hero(page, 'dcast', lines)
        c.check(f'DroughtCast: moving the slider to week 4 redraws ("{head}")', hero and hero['lines'] == lines, hero)


def test_fit(c, browser, base, out, errors, name, viewport, data):
    page = new_page(browser, viewport, errors)
    page.set_default_timeout(120000)
    try:
        meta = data['meta']
        open_slowly(page, base, hash_for(meta, 'flow', STATEWIDE))
        for view, fips in (('flow', STATEWIDE), ('plan', HOWELL), ('p30', STATEWIDE), ('eddi', HOWELL)):
            go(page, hash_for(meta, view, fips))
            read_hero(page, view)
            time.sleep(0.3)
            fit = js(page, '''const card = document.getElementById("story-card").getBoundingClientRect();
              const parts = [...document.querySelectorAll("#hero .hero-box *")].map((e) => e.getBoundingClientRect());
              const box = document.querySelector("#hero .hero-box");
              return { wide: parts.filter((r) => r.right > card.right + 1 || r.left < card.left - 1).length,
                       cut: box.scrollHeight > box.clientHeight + 1,
                       scroll: document.documentElement.scrollWidth, width: innerWidth };''')
            c.check(f'{name}: the {view} headline at {fips} fits in the story card, not cut', fit['wide'] == 0
                    and not fit['cut'] and fit['scroll'] <= fit['width'], fit)
            c.check(f'{name}: no NaN, null, undefined or None on screen ({view})', not bad_text(page))
            wait_map_idle(page, START_S)
            page.screenshot(path=os.path.join(out, f'{name}_{view}_{fips}.png'))
    finally:
        page.context.close()


def test_missing_files(c, browser, base, data):
    """A missing file never blanks the headline: without panels.json a view that reads the right card says it has no
    value, and never shows the Drought Monitor's headline (a view computed from its own file still gets its own);
    without places.json the page's "no data" sentence stays."""
    meta = data['meta']
    errors = []
    page = new_page(browser, VIEWPORTS[0][1], errors)
    page.set_default_timeout(120000)  # same limit as the other pages: a busy machine loads the page slowly
    page.route('**/data/panels.json', lambda route: route.fulfill(status=404, body='not found'))
    try:
        open_slowly(page, base, hash_for(meta, 'p30', HOWELL))
        lines = [kicker_of(data, 'p30', HOWELL), *no_value(data['places'][HOWELL]['county_name'])]
        hero = read_hero(page, 'p30', lines)
        c.check('no panels.json: the 30-day rain view says it has no value', hero and hero['lines'] == lines, hero)
        go(page, hash_for(meta, 'flow', STATEWIDE))
        head, sub = expected(data, 'flow', STATEWIDE)
        want = [kicker_of(data, 'flow', STATEWIDE), head, sub]
        hero = read_hero(page, 'flow', want)
        c.check('no panels.json: the streamflow view still has its own headline', hero and hero['lines'] == want, hero)
    finally:
        page.context.close()
    page = new_page(browser, VIEWPORTS[0][1], errors)
    page.set_default_timeout(120000)
    page.route('**/data/places.json', lambda route: route.fulfill(status=404, body='not found'))
    try:
        open_slowly(page, base, hash_for(meta, 'flow', STATEWIDE))
        time.sleep(1)
        sentence = meta['no_data']['hero']
        shown = js(page, 'return document.getElementById("hero").textContent.trim();')
        c.check('no places.json: the headline keeps the "no data" sentence', shown == sentence, shown)
    finally:
        page.context.close()
    # The 404 answers above are the test's own; anything else (a page error) counts.
    other = [e for e in errors if 'Failed to load resource' not in e]
    c.check('missing files: no page errors besides the missing files', not other, other[:5])


def print_table(table):
    print('\nHeadlines on the page:')
    for fips, view, lines in table:
        print(f'  {fips}  {view:8s} {" | ".join(lines) if lines else "(none)"}')


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--base', default='http://127.0.0.1:8822/', help='address of the served site')
    parser.add_argument('--out', default='ui-shots-headline', help='folder for the screenshots')
    args = parser.parse_args()
    base = args.base if args.base.endswith('/') else args.base + '/'
    os.makedirs(args.out, exist_ok=True)
    c = Checks()
    errors = []
    table = []
    data = load_data(base)
    with sync_playwright() as playwright:
        browser = launch(playwright)
        page = new_page(browser, VIEWPORTS[0][1], errors)
        page.set_default_timeout(120000)
        open_slowly(page, base, '#topic=Drought&view=dm')
        steps = [lambda: test_every_view(c, page, data, table),
                 lambda: test_paragraph(c, page, data),
                 lambda: test_back_to_dm(c, page, data),
                 lambda: test_dcast_week(c, page, data)]
        steps += [lambda: test_missing_files(c, browser, base, data)]
        steps += [lambda n=n, v=v: test_fit(c, browser, base, args.out, errors, n, v, data) for n, v in VIEWPORTS]
        for step in steps:
            try:
                step()
            except Exception as error:  # a step that crashes counts as a failure; the others still run
                c.check(f'step ran without crashing ({error.__class__.__name__})', False, str(error)[:300])
        browser.close()
    print_table(table)
    # The 404 answers of test_missing_files are the test's own; any other failed answer counts.
    own_failures = [a for a in FAILED_ANSWERS if '://127.0.0.1' in a and not re.search(r'/data/(panels|places)\.json$', a)]
    c.check('no console errors or page errors', not errors and not own_failures, (errors + own_failures)[:10])
    print(f'\n{c.passed} passed, {len(c.failed)} failed')
    for name in c.failed:
        print(f'  failed: {name}')
    sys.exit(1 if c.failed else 0)


if __name__ == '__main__':
    main()
