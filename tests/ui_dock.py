"""Browser test of the bottom dock's view charts (site/js/dock/) and of what the map says when it is pointed at.

1. Every view's chart is built for Missouri and all 115 counties: it never throws, always has a title or a sentence, no
   "NaN", "null" or "undefined" in its words, a table behind every drawn chart, and titles that fit.
2. Every view's chart is drawn at desktop, laptop and phone size for Missouri and three counties: nothing outside the
   canvas, no console errors.
3. Each view's own checks, tests/dock_checks/<view>.py: check(c, lab, base) compares the chart's numbers with an
   independent calculation from the data files. lab.build(view, fips) returns the chart's words and table.
4. On the real page: each map view's hover box speaks of that view's data and never of the Drought Monitor (except in
   the Drought Monitor view), a click keeps it, and the paragraph and numbers of a view are about its own dataset.

Usage (from the repository root, with the site served locally):
    python3 -m http.server 8765 --directory site &
    python3 tests/ui_dock.py --base http://127.0.0.1:8765/ --out shots [--only soil,flow] [--part charts|page]
"""
import argparse
import importlib.util
import json
import os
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


def check_page(c, browser, base, meta, only, out):
    errors = []
    page = new_page(browser, {'width': 1440, 'height': 900}, errors)
    for button in meta['view_buttons']:
        view = button['key']
        if only and view not in only:
            continue
        page.goto('about:blank')
        page.goto(f"{base}#topic={button['topic']}&view={view}")
        page.wait_for_selector('html[data-features]', timeout=90000)
        wait_map_idle(page)
        at = page.evaluate(f'async () => {{ {COUNTY_AT % "29027"} }}')
        page.mouse.move(at['x'] - 3, at['y'])
        page.mouse.move(at['x'], at['y'], steps=3)
        page.wait_for_timeout(250)
        tip = js(page, TIP)
        c.check(f'{view}: pointing at Callaway County shows a hover box', bool(tip), tip)
        if view not in MAY_NAME_DM:
            c.check(f'{view}: the hover box is about this view, not the Drought Monitor', tip and not names_dm(tip), tip)
        if 'Callaway' in tip:
            page.mouse.click(at['x'], at['y'])
            page.wait_for_timeout(350)
            after = js(page, TIP)
            c.check(f'{view}: a click on the county keeps what the map says there', 'Callaway' in after and after == tip, after)
        cards = js(page, CARDS)
        if view not in MAY_NAME_DM:
            c.check(f'{view}: the paragraph and the numbers are about this dataset, not the Drought Monitor',
                    not names_dm(cards['take'] + ' ' + cards['nums']), (names_dm(cards['take']), names_dm(cards['nums'])))
        page.screenshot(path=os.path.join(out, f'page-{view}.png'))
    c.check('the page: no console errors', not errors, errors[:4])
    page.context.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--base', required=True)
    parser.add_argument('--out', default='shots')
    parser.add_argument('--only', help='comma-separated view keys')
    parser.add_argument('--part', choices=['charts', 'page'], help='only the charts (fast, no map) or only the page')
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)
    only = args.only.split(',') if args.only else None
    meta = fetch(args.base, 'meta.json')
    c = Checks()
    with sync_playwright() as p:
        browser = launch(p)
        if args.part != 'page':
            page = open_lab(browser, args.base)
            lab = Lab(page)
            views = [v for v in dock_views(lab) if not only or v in only]
            check_all_places(c, lab, views)
            check_own(c, lab, args.base, views)
            page.context.close()
            check_drawn(c, browser, args.base, views, args.out)
        if args.part != 'charts':
            check_page(c, browser, args.base, meta, only, args.out)
        browser.close()
    print(f'\n{c.passed} passed, {len(c.failed)} failed')
    for name in c.failed:
        print(f'  failed: {name}')
    return 1 if c.failed else 0


if __name__ == '__main__':
    sys.exit(main())
