"""Browser test of the view headlines of the story card (site/js/features/headline.js).

For every map view it works out the expected short line, headline and subline here on its own, from the data files the
page loads (panels.json, legend.json, places.json, the view files under data/views/, gages.geojson, wells.geojson,
chart.json, dock/res.json), and compares them with the page: for Missouri and all 115 counties in the chart lab
(tests/dock_lab.py, a page without the map), and on the real page statewide and for Howell (29091: no streamgage, three
wells, Phase 4) and Boone (29019: one streamgage, wells, Phase 0). In the lab it also checks that the headline of the
well levels and the title of the chart under it never say opposite things, and that a headline copes with an outlook
over the end of a month.

It also checks that the Drought Monitor view keeps the pipeline's headline (also after another view), that no other view
ever shows it (a view with no value for a place says so), that the paragraph under the headline is the view's own, as
the pipeline wrote it, without repeating the headline, with the four then-and-now numbers on the Drought Monitor only,
that the Drought Monitor's chart line is the pipeline's, that its paragraph and the headlines of the other views agree
(30-day rain, streamgages, wells), that the River DroughtCast headline follows the forecast week (address and slider), that a
change of the address redraws it, that it fits at 1440x900, 1280x650 and 390x844, no em dash, no NaN, null,
undefined or None, and no console errors. Screenshots go to --out.

Usage (from the repository root, with the site served locally; --part words is the lab alone, a minute without the map):
    python3 -m http.server 8822 --directory site &
    python3 tests/ui_feature_headline.py --base http://127.0.0.1:8822/ --out /tmp/ui-headline [--part words|page]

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

from playwright.sync_api import sync_playwright

from dock_lab import open_lab
from ui_smoke import Checks, launch, new_page, js, wait_until, wait_map_idle, bad_text, FAILED_ANSWERS

STATEWIDE, HOWELL, BOONE = '29000', '29091', '29019'
PLACES = [STATEWIDE, HOWELL, BOONE]
VIEWPORTS = [('desktop', {'width': 1440, 'height': 900}), ('laptop', {'width': 1280, 'height': 650}),
             ('phone', {'width': 390, 'height': 844})]
START_S = 120
MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
MONTH_NAMES = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October',
               'November', 'December']
MONTH = f'(?:{"|".join(MONTHS)})'
DAY = rf'\b{MONTH} \d{{1,2}}(?:-(?:{MONTH} )?\d{{1,2}})?\b'      # "Dec 29", "Jan 5-9" or "Jan 28-Feb 1"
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


# The near end of each soil class in plain words: how many of 100 (or 10) years were wetter, or drier, on this date.
def soil_words(label):
    low, high = (int(re.match(r'\d+', end).group(0)) for end in label.replace(' percentile', '').split('-'))
    if (low, high) == (30, 70):
        return 'near normal'
    side, n = ('drier', 100 - high) if high <= 30 else ('wetter', low)
    return f'{side} than in {n // 10} of 10 years' if n % 10 == 0 else f'{side} than in {n} of 100 years'


def no_value(name):
    """What a view says of a place it has no value for."""
    return f'No value for {name} today', 'Sources, in the menu, has the state of each dataset'


def expected(data, view, fips, week=1):
    """(head, sub) the page should show, or None for the pipeline's own headline (the Drought Monitor view)."""
    sw = fips == STATEWIDE
    name = data['places'][fips]['county_name']
    panel = Panel(data['panels'][fips][view]['nums_html'])
    title, sub = legend_head(data, view)
    if view == 'dm':
        return None
    row = {'soil': r'^Soil moisture', 'pdsi': r'^Palmer index, ', 'p30': r'^Last 30 days, % of normal', 'r7': r'^Last 7 days',
           'd120': r'^Last 120 days vs normal', 'qpf': r'^Next 7 days, forecast issued ', 'rare': r'^Palmer index, ',
           'eddi': r'^Counties with high demand' if sw else r'^Past 2 weeks, county average'}.get(view)
    if row and panel.value(row)[0] in (None, 'Not available'):
        return no_value(name)
    if view == 'soil':
        what = 'Top 3 feet of ground, for the date'
        if sw:
            v, _ = panel.value(r'^Soil moisture driest 10%')
            return f'Soil is in its driest 10% in {n_of(int(v.split()[0]), "county", "counties")}', what
        v, _ = panel.value(r'^Soil moisture, 0-100 cm')
        return f'Soil is {soil_words(v)}', what
    if view == 'pdsi':
        v, m = panel.value(r'^Palmer index, (\w+), state average' if sw else r'^Palmer index, (\w+) \(monthly\)')
        number, words = v.split(', ', 1)
        return f'{upper1(words)} in {m.group(1)}', \
            f'{"State average:" if sw else "Palmer index"} {number}. 0 is normal'
    if view == 'eddi':
        during = re.search(r'\d+ weeks? to \w+ \d+', sub).group(0)
        if sw:
            v, _ = panel.value(r'^Counties with high demand')
            return 'No county has unusually thirsty air' if v.startswith('0 ') else f'Thirsty air in {v} counties', \
                f'High evaporative demand for the season, {during}'
        v, _ = panel.value(r'^Past 2 weeks, county average')
        n = int(re.search(r'\d+', v).group(0))
        head = 'The air is less thirsty than usual' if v.startswith('less') else \
            'The air is unusually thirsty' if n >= 80 else "The air's thirst is near normal"
        return head, f'{upper1(v).replace(" than ", " than in ")}, {during}'
    until = lower1(sub)
    if view == 'p30':
        v, _ = panel.value(r'^Last 30 days, % of normal')
        return f'Rain was {v} of normal', f'{"County average" if sw else "Last 30 days"}, {until}'
    if view == 'r7':
        v, _ = panel.value(r'^Last 7 days')
        amount = 'No measurable rain' if v == '0.00 in' else f'{v} of rain'
        return f'{amount} in the last 7 days', upper1(', '.join(x for x in ['county average' if sw else '', until] if x))
    if view == 'd120':
        v, _ = panel.value(r'^Last 120 days vs normal')
        return f'Rain was {lower1(v)}', f'{"County average" if sw else "Last 120 days"}, {until}'
    if view == 'qpf':
        v, m = panel.value(r'^Next 7 days, forecast issued (.+)$')
        return f'{upper1(v)} of rain expected', \
            f'Next 7 days{", county average" if sw else ""}, forecast issued {m.group(1)}'
    if view in ('flow', 'wlvl', 'wtr'):
        return sites_expected(data, view, fips, name)
    if view == 'dcast':
        weeks = data['chart']['dcast']['weeks']
        y, mo, d = map(int, weeks[week - 1].split('-'))
        day = f'{MONTHS[mo - 1]} {d}'
        here = [f['properties'] for f in data['dcast']['features'] if sw or f['properties']['fips'] == fips]
        if not here:
            return no_value(name) if sw else (f'No forecast streamgage in {name}',
                                    f'The {len(data["dcast"]["features"])} forecast streamgages are on the map')
        when = f'Week {week} of {len(weeks)}. USGS forecast issued {re.search(DAY, sub).group(0)}'
        gages = [g for g in here if g.get(f'cls_w{week}')]
        if not gages:
            return f'No forecast for {day}', when
        dry = sum(g[f'cls_w{week}'] in ('moderate', 'severe', 'extreme') for g in gages)
        if len(here) == 1:
            return f'{river(here[0]["name"])} is {"" if dry else "not "}forecast in drought on {day}', when
        if not dry:
            return f'No streamgage here is forecast in drought on {day}', when
        return f'{dry} of {n_of(len(gages), "streamgage", "streamgages")} {is_are(dry, len(gages))} forecast in drought on {day}', when
    if view == 'res':
        lakes = [dict(f['properties'], how=f['properties']['hover_line'].split(' · ')[-1])
                 for f in data['res']['features']]
        compared = [x for x in lakes if 'normal pool' in x['how']]
        below = sum('below normal pool' in x['how'] for x in compared)
        whole = f'{below} of {len(compared)} lakes are below normal pool' if compared else 'Lake levels are not available today'
        if sw:
            return whole, sub
        by_id = {x['id']: x for x in lakes}
        mine = [by_id[i] for i in data['dock_res']['counties'][fips].get('lakes', [])]      # the one with the most water first
        says = [f'{m["name"]} is {lower1(m["how"])}' if 'normal pool' in m['how'] else f'{m["name"]}: {lower1(m["how"])}' for m in mine]
        if says:
            return says[0], says[1] if len(says) > 1 else f'Statewide, {lower1(whole)}'
        return whole, f'Statewide. No lake on the map is in {name}'
    if view == 'plan':
        plan = data['plan']
        phase_name = lambda cls: re.sub(r'^(Phase \d) (.+)$', r'\1 (\2)', cls[1])
        if sw:
            phases = list(plan['fips'].values())
            top = max(phases)
            return f'Indices point to Phase 1 or higher in {sum(p >= 1 for p in phases)} of {len(phases)} counties', \
                f'Highest: Phase {top} in {n_of(phases.count(top), "county", "counties")}'
        phase = plan['fips'][fips]
        a, b = re.search(r'(\d+) of (\d+) primary indices', plan['hover'][fips]).groups()
        return f'Indices point to {phase_name(plan["classes"][phase])}', \
            f'The middle of {b} indices; the others point elsewhere' if a == '1' and b != '1' else f'{a} of {b} indices with a value agree'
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
        word, chance = re.match(r'^(.*?)(?: \((.*)\))?$', row['value']).groups()      # "Equal chances" has no chance after it
        return f'{word}, {period}', f'{kind}{", most counties" if sw else ""}' + (f'. {upper1(chance)}' if chance else '')
    if view == 'haz':
        period = re.search(DAY, title)      # NOAA's map has no dates while it is being renewed (Jan 1, 2027, 3 AM): "days 3-7"
        tail = f'Risk area{f" for {period.group(0)}" if period else ""}: severe drought (D2) or worse'
        if sw:
            n = next((int(t.split()[0]) for t in panel.texts if re.match(r'^\d+ count', t)), 0)
            return f'{n_of(n, "county", "counties") if n else "No county"} {is_are(n or 1)} in a drought risk area', tail
        if any(t.startswith('Not in a drought risk area') for t in panel.texts):
            return f'{name} is not in a drought risk area', tail
        if any('in part of the county' in t for t in panel.texts):
            return f'Part of {name} is in a drought risk area', tail
        where = 'at the edge of' if any('at the edge of the county' in t for t in panel.texts) else 'in'
        return f'{name} is {where} a drought risk area', tail
    raise ValueError(view)


def river(gage):
    """'Auxvasse Creek' of 'Auxvasse Creek near Reform'."""
    return re.split(r' (?:at|near|above|below|ab|bl) ', gage, flags=re.I)[0]


def all_of(n, many):
    return f'Both {many}' if n == 2 else f'All {n} {many}'


def sites_expected(data, view, fips, name):
    sw = fips == STATEWIDE
    mine = [f['properties'] for f in data['gages' if view == 'flow' else 'wells']['features']
            if sw or f['properties']['fips'] == fips]
    word, many = ('streamgage', 'streamgages') if view == 'flow' else ('well', 'wells')
    day = view_date(data, view)
    if not mine:
        return (f'No streamgage in {name}', 'Streamgages in neighboring counties are on the map') if view == 'flow' \
            else (f'No monitoring well in {name}', 'Wells in neighboring counties are on the map')
    one = f'The {"city" if name.endswith(" City") else "county"}\'s one well'
    label = mine[0]['site_name'] + ('' if re.search(r'\bwell\b', mine[0]['site_name'], re.I) else ' well')
    if view == 'wtr':
        trends = [s['trend_class'] for s in mine]
        if len(mine) == 1:
            says = {'Rising': 'rising', 'Falling': 'falling', 'Steady': 'holding steady'}.get(trends[0])
            return f'{one} is {says}' if says else f'No trend for {lower1(one)}', f'{label}, last 30 days to {day}'
        up, flat, down = (trends.count(k) for k in ('Rising', 'Steady', 'Falling'))
        unknown = len(mine) - up - flat - down
        if len(mine) in (up, flat, down):
            head = f'{all_of(len(mine), many)} are {"rising" if up else "falling" if down else "holding steady"}'
        elif up:
            head = f'{n_of(up, word, many)} {is_are(up)} rising' + (f', {down} falling' if down else '')
        elif down:
            head = f'{n_of(down, word, many)} {is_are(down)} falling'
        else:
            head = f'{flat} of {n_of(len(mine), word, many)} {is_are(flat)} holding steady' if flat else 'No trend for these wells'
        return head, ', '.join(x for x in [f'Last 30 days to {day}', f'{flat} steady' if flat and (up or down) else '',
                                           f'{unknown} without enough data' if unknown else ''] if x)
    classes = [s.get('flow_class' if view == 'flow' else 'level_class') for s in mine]
    ranked = [k for k in classes if k and k != 'Not ranked']
    below, much, above = (sum(re.search(p, k) is not None for k in ranked) for p in ('elow normal', '^Much below', 'bove normal'))
    short = 'without enough past years to compare'
    if not ranked:
        return f'No normal {"flow" if view == "flow" else "level"} to compare with here', f'{n_of(len(mine), word, many)} {short}'
    if view == 'flow' and sw:
        return f'{round(100 * below / len(ranked))}% of streamgages are below normal', \
            f'{below} of {len(ranked)} with enough past years to compare. {much} much below normal'
    if sw:
        return f'{below} of {len(ranked)} wells {is_are(below)} below normal', \
            f'Wells with enough past years to compare. {much} much below normal'
    if len(mine) == 1:
        kind = lower1(ranked[0])
        if view == 'flow':
            return f'{river(mine[0]["site_name"])} is {"at a normal flow" if kind == "normal" else kind}', f'{mine[0]["site_name"]}, {day}'
        return f'{one} is {"in its normal range" if kind == "normal" else kind}', f'{label}, {day}'
    # A county counts all its sites and names the ones that cannot be compared.
    unranked = len(mine) - len(ranked)
    sub = ', '.join(x for x in [f'{much} of them much below normal' if 0 < much < below else '', f'{unranked} {short}' if unranked else ''] if x) \
        or 'Against past years for the date'
    count = below or len(ranked)
    if below:
        state = 'much below normal' if much == below else 'below normal'
    elif above == len(ranked):
        state = 'above normal'
    else:
        state = ('at normal flow' if view == 'flow' else f'in {"its" if count == 1 else "their"} normal range') + (' or higher' if above else '')
    who = f'{all_of(count, many)} are' if count == len(mine) else f'{count} of {len(mine)} {many} {is_are(count)}'
    return f'{who} {state}', sub


# How the headline sits in the story card: how many px its box and letters reach past the card's padding on each side (0
# or less: inside), and whether anything of it is cut. The range gives the rectangles of the box and of each line of
# text that is drawn. It leaves out the pieces that layout.css and mobile.css hide beside the "All of Missouri" link in
# a low window and on a phone (.kicker-dot, .kicker-what): asked one by one, those answer 0, 0, 0, 0, as if they were
# left of the card.
FIT = '''const card = document.getElementById("story-card");
  const edge = card.getBoundingClientRect(), style = getComputedStyle(card);
  const box = document.querySelector("#hero .hero-box"), place = box.querySelector(":scope > div > div");
  const range = document.createRange();
  range.selectNode(box);
  const drawn = [...range.getClientRects()];
  return { past_right: Math.max(...drawn.map((r) => r.right)) - (edge.right - parseFloat(style.paddingRight)),
           past_left: edge.left + parseFloat(style.paddingLeft) - Math.min(...drawn.map((r) => r.left)),
           cut: box.scrollHeight > box.clientHeight + 1 || place.scrollWidth > place.clientWidth,
           scroll: document.documentElement.scrollWidth, width: innerWidth };'''


def load_data(base):
    names = {'meta': 'meta.json', 'places': 'places.json', 'panels': 'panels.json', 'legend': 'legend.json',
             'gages': 'gages.geojson', 'wells': 'wells.geojson', 'chart': 'chart.json',
             'dcast': 'views/dcast.geojson', 'res': 'views/res.geojson', 'dock_res': 'dock/res.json', 'plan': 'views/plan.json', 'rare': 'views/rare.json',
             'reports': 'views/reports.geojson'}
    return {key: fetch(base, path) for key, path in names.items()}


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
    date = '' if view == 'pdsi' else view_date(data, view)      # its headline is a month's, the map is newer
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
            else:
                lines = [kicker_of(data, view, fips), want[0], want[1]]
                hero = read_hero(page, view, lines)
                c.check(f'{where}: "{want[0]}"', hero and hero['lines'] == lines,
                        f'page {hero and hero["lines"]} expected {lines}')
            table.append((fips, view, hero['lines'] if hero else None))
            text = ' '.join(hero['lines']) if hero else ''
            c.check(f'{where}: no em dash and no NaN/null/undefined/None in the headline',
                    '\u2014' not in text and not re.search(r'\b(NaN|undefined|null|None)\b', text), text)


def check_lab(c, lab_page, data, views, where):
    """Every view's three lines for Missouri and all 115 counties, in the chart lab. Returns {(view, fips): lines}."""
    lines_of = {}
    for view in views:
        wrong = []
        for fips in data['places']:
            want = expected(data, view, fips)
            lines = lab_page.evaluate('([v, f]) => window.lab.headline(v, f)', [view, fips])
            lines_of[(view, fips)] = lines
            whole = pipeline_lines(data, fips) if want is None else [kicker_of(data, view, fips), want[0], want[1]]
            if lines != whole or re.search(r'\u2014|\b(NaN|undefined|null|None)\b', ' '.join(lines)):
                wrong.append((fips, lines, whole))
        c.check(f'{where}{view}: the headline of Missouri and {len(data["places"]) - 1} counties', not wrong,
                f'{len(wrong)} differ, such as {wrong[:2]}')
    return lines_of


def test_in_the_lab(c, browser, base, data):
    """All places without the map; the well levels' headline against the title of its chart; an outlook over a month's end."""
    page = open_lab(browser, base)
    lines_of = check_lab(c, page, data, [b['key'] for b in data['meta']['view_buttons']], '')
    opposite = []
    for fips in data['places']:
        head = lines_of[('wlvl', fips)][1]
        title = page.evaluate('(f) => window.lab.build("wlvl", f)', fips)['title']
        # "below normal" in the title is the map's class. A distance below the usual level alone is not.
        if fips != STATEWIDE and 'below normal' in title and 'below normal' not in head:
            opposite.append((fips, head, title))
    c.check('well levels: no chart title says below normal where the headline does not', not opposite, opposite[:3])
    page.context.close()

    # The same data on a day when every outlook period runs over the end of a month ("Jan 28-Feb 1").
    swap = {}
    for view in ('c610p', 'c814p', 'haz'):
        period = re.search(DAY, legend_head(data, view)[0])
        if period:      # the hazards map can be without dates for a while
            swap[period.group(0)] = f'Jan {27 + len(swap)}-Feb {1 + len(swap)}'
    def moved(text):
        return re.sub('|'.join(map(re.escape, swap)), lambda m: swap[m.group(0)], text)
    late = {**data, **{k: json.loads(moved(json.dumps(data[k], ensure_ascii=False))) for k in ('legend', 'panels')}}
    context = browser.new_context()
    for key in ('legend', 'panels'):
        context.route(f'**/data/{key}.json', lambda route, _, key=key: route.fulfill(content_type='application/json', body=json.dumps(late[key])))
    page = open_lab(browser, base, context=context)
    lines_of = check_lab(c, page, late, ['c610p', 'c814p', 'c610t', 'c814t', 'haz'], 'over the end of a month: ')
    lost = [(k, v) for k, v in lines_of.items() if 'No value' in v[1] and 'No value' not in expected(data, *k)[0]]
    c.check('over the end of a month: every place with an outlook keeps its headline', not lost, lost[:3])
    context.close()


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
        wells = re.search(r'(\d+) of (\d+) wells? (?:is|are) (much )?below normal', take)
        if wells and fips != STATEWIDE:
            # "All 3 wells are much below normal", "1 of 2 wells is below normal", "2 of them much below normal".
            part, whole, much = wells.groups()
            head, sub = heads['wlvl'], subs['wlvl']
            counted = re.match(r'(\d+) of', head)
            count = counted.group(1) if counted else '1' if 'one well' in head else whole
            ok = count == part if much is None or 'much below normal' in head else f'{part} of them much below normal' in sub
            c.check(f'{fips}: wells below normal agree with the paragraph ({wells.group(0)})', 'below normal' in head and ok,
                    f'{head} / {sub}')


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
            fit = js(page, FIT)
            c.check(f'{name}: the {view} headline at {fips} fits in the story card, not cut', fit['past_right'] < 0.5
                    and fit['past_left'] < 0.5 and not fit['cut'] and fit['scroll'] <= fit['width'], fit)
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
    parser.add_argument('--part', choices=['words', 'page'], help='only the lab without the map, or only the real page')
    args = parser.parse_args()
    base = args.base if args.base.endswith('/') else args.base + '/'
    os.makedirs(args.out, exist_ok=True)
    c = Checks()
    errors = []
    table = []
    data = load_data(base)
    with sync_playwright() as playwright:
        browser = launch(playwright)
        steps = [] if args.part == 'page' else [lambda: test_in_the_lab(c, browser, base, data)]
        if args.part != 'words':
            page = new_page(browser, VIEWPORTS[0][1], errors)
            page.set_default_timeout(120000)
            open_slowly(page, base, '#topic=Drought&view=dm')
            steps += [lambda: test_every_view(c, page, data, table),
                      lambda: test_paragraph(c, page, data),
                      lambda: test_back_to_dm(c, page, data),
                      lambda: test_dcast_week(c, page, data),
                      lambda: test_missing_files(c, browser, base, data)]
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
