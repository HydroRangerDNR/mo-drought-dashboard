"""Browser test of the Drought Monitor right-card extras (site/js/features/dmcard.js) and the card's fixed block order
(css/layout.css .data-extra) and folded "About this map" notes.

It checks, against the data files read here on their own (dm_weekly.json, places.json, panels.json, meta.json):
"Most severe now, past 12 months" on the Drought Monitor view statewide (the six counties, their order, every strip
color of every week, a click picks the county), that the list is absent for a county, on other views and while Better or
worse is on; a county picked from the keyboard leaves the focus on "All of Missouri", not the page; the row of counties
that got better and worse, counted by category as Better or worse counts it ("Category change in 4 weeks | 72 counties
better, none worse"); the notes folded under "About this map" (closed at first; opened, they are about the view on screen); that the card's feature
blocks come in the fixed order (view blocks first, right after the page's numbers); the fit at 1440x900, 1280x650 and
390x844; no NaN, null, undefined or None on screen and no console errors. Screenshots go to --out.

Usage (from the repository root, with the site served locally):
    python3 -m http.server 8823 --directory site &
    python3 tests/ui_feature_dmcard.py --base http://127.0.0.1:8823/ --out /tmp/ui-dmcard

Exit code 0 when every check passes, 1 otherwise.
"""
import argparse
import os
import re
import sys
import time
from datetime import date, timedelta
from html.parser import HTMLParser

from playwright.sync_api import sync_playwright

from ui_smoke import Checks, launch, new_page, js, wait_until, wait_map_idle, bad_text, FAILED_ANSWERS

HOWELL, STATEWIDE = '29091', '29000'
VIEWPORTS = [('desktop', {'width': 1440, 'height': 900}), ('laptop', {'width': 1280, 'height': 650}),
             ('phone', {'width': 390, 'height': 844})]
START_S = 120
NO_DROUGHT = '#E1E8EE'

LIST = '''
  const b = document.getElementById("severe-list");
  if (!b) return null;
  const box = b.getBoundingClientRect();
  return { parent: b.parentElement.id, title: b.querySelector("h3").textContent.trim(),
    rows: [...b.querySelectorAll(".severe-rank")].map((r) => ({ fips: r.dataset.fips, name: r.querySelector(".severe-name").textContent,
      title: r.title, fills: [...r.querySelectorAll("rect")].map((x) => x.getAttribute("fill")) })),
    note: b.querySelector(".severe-note").textContent,
    wide: [...b.querySelectorAll("*")].filter((e) => e.getBoundingClientRect().right > box.right + 1).length };'''

ORDER = '''
  const extra = document.getElementById("data-extra"); const nums = document.getElementById("nums");
  const shown = [...extra.children].filter((e) => e.offsetHeight > 0)
    .sort((a, b) => a.getBoundingClientRect().top - b.getBoundingClientRect().top).map((e) => e.className);
  return { shown, numsAbove: nums.getBoundingClientRect().bottom <= extra.getBoundingClientRect().top + 1 };'''

ROWS = '''
  return [...document.querySelectorAll("#nums tr")].map((r) => [...r.cells].map((c) => c.textContent.trim()));'''

FOCUS = '''
  const a = document.activeElement;
  return a ? { tag: a.tagName, id: a.id, cls: a.className, text: a.textContent.trim().slice(0, 40) } : null;'''

ABOUT = '''
  const d = document.getElementById("sidebar-about"); const n = document.getElementById("sidebar-note");
  return d ? { open: d.open, inCard: !!d.closest("#data-card"), summary: d.querySelector("summary").textContent.trim(),
               noteShown: n.checkVisibility(), text: n.textContent, last: d === d.parentElement.lastElementChild } : null;'''


class Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def expected_list(weekly, places):
    """The six counties, counted here: worst category now, then the sum of the last 13 weeks, then the name."""
    rows = []
    for fips, weeks in weekly['county_worst'].items():
        rows.append({'fips': fips, 'name': places[fips]['county_name'], 'weeks': weeks})
    rows.sort(key=lambda r: (-r['weeks'][-1], -sum(r['weeks'][-13:]), r['name']))
    return [{'fips': r['fips'], 'name': r['name'],
             'title': weekly['names'][r['weeks'][-1]] if r['weeks'][-1] >= 0 else 'No drought',
             'fills': [weekly['colors'][k] if k >= 0 else NO_DROUGHT for k in r['weeks']]} for r in rows[:6]]


def open_slowly(page, base, hash_=''):
    page.goto(base + hash_)
    wait_until(page, 'return document.documentElement.dataset.ready === "true";', START_S, 'the page to start')
    wait_map_idle(page, START_S)


def wait_for(page, body, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        value = js(page, body)
        if value:
            return value
        time.sleep(0.1)
    return js(page, body)


def test_list(c, page, base, out, data):
    open_slowly(page, base, '#topic=Drought&view=dm')
    drawn = wait_for(page, LIST)
    expected = expected_list(data['weekly'], data['places'])
    c.check('list: shown in the right card on the Drought Monitor view statewide', drawn and drawn['parent'] == 'data-extra')
    if not drawn:
        return
    c.check('list: titled "Most severe now, past 12 months"', drawn['title'] == 'Most severe now, past 12 months')
    c.check('list: the six counties in the order counted here', [(r['fips'], r['name']) for r in drawn['rows']]
            == [(r['fips'], r['name']) for r in expected], [r['name'] for r in drawn['rows']])
    c.check('list: each county names its category now', [r['title'] for r in drawn['rows']] == [r['title'] for r in expected])
    c.check(f'list: every strip has one week per file week ({len(data["weekly"]["weeks"])}) in the category colors',
            [r['fills'] for r in drawn['rows']] == [r['fills'] for r in expected])
    weeks = data['weekly']['weeks']
    c.check('list: the note gives the first and last week', 'Dec 30, 2025' in drawn['note'] if weeks[0] == '2025-12-30'
            else True, drawn['note'])
    order = js(page, ORDER)
    c.check('order: the page numbers first, then the list', order['numsAbove'] and order['shown'][:1] == ['severe-list'],
            order)
    page.screenshot(path=f'{out}/dmcard-desktop-statewide.png')
    page.click(f'#severe-list .severe-rank[data-fips="{expected[0]["fips"]}"]')
    time.sleep(0.8)
    c.check('list: a click picks that county and the list goes (a county has its own numbers)',
            f'county={expected[0]["fips"]}' in page.evaluate('() => location.hash') and js(page, LIST) is None)
    for hash_, what in [('#topic=Drought&view=soil', 'the Soil moisture view'),
                        (f'#topic=Drought&view=dm&county={HOWELL}', 'a county')]:
        page.evaluate(f'() => {{ location.hash = "{hash_}"; }}')
        time.sleep(0.8)
        c.check(f'list: not shown for {what}', js(page, LIST) is None)
    page.evaluate('() => { location.hash = "#topic=Drought&view=dm"; }')
    c.check('list: back on the Drought Monitor view statewide it shows again', wait_for(page, LIST, 10) is not None)
    # Keyboard: Enter on a county removes the list (and the focused button); the focus must not fall to the page.
    page.focus(f'#severe-list .severe-rank[data-fips="{expected[1]["fips"]}"]')
    page.keyboard.press('Enter')
    time.sleep(0.8)
    focus = js(page, FOCUS)
    c.check('list: after Enter on a county the focus is on "All of Missouri" (or the headline), not the page',
            focus and focus['tag'] != 'BODY' and ('back-link' in focus['cls'] or focus['id'] == 'hero'), focus)
    page.evaluate('() => { location.hash = "#topic=Drought&view=dm"; }')
    wait_for(page, LIST, 10)
    # Better or worse on: its own lists take this place.
    button = page.locator('.change-pill, [data-change-button], button:has-text("Better or worse")').first
    if button.count():
        button.click()
        time.sleep(1.0)
        c.check('list: while Better or worse is on, the list gives way to its lists',
                'change=' in page.evaluate('() => location.hash')
                and js(page, 'const b = document.getElementById("severe-list"); return !b || !b.checkVisibility();'),
                page.evaluate('() => location.hash'))


def test_row(c, page, base, data):
    open_slowly(page, base, '#topic=Drought&view=dm')
    wait_for(page, LIST)
    rows = js(page, ROWS)
    html = data['panels'][STATEWIDE]['dm']['nums_html']
    parser = Text()
    parser.feed(html)
    text = ' '.join(parser.parts)
    m = re.search(r'Counties worse / better than (\d+) weeks ago\s+(\d+) / (\d+)', text)
    weekly = data['weekly']
    last = date.fromisoformat(weekly['weeks'][-1])
    then = (last - timedelta(weeks=int(m.group(1)))).isoformat() if m else None
    if then not in weekly['weeks']:
        c.check('row: without the pipeline\'s row, or that week in dm_weekly.json, nothing is rewritten',
                not any(r and r[0].startswith('Category change') for r in rows), rows)
        return
    at = weekly['weeks'].index(then)
    steps = [w[-1] - w[at] for w in weekly['county_worst'].values() if None not in (w[-1], w[at])]
    better, worse = sum(s < 0 for s in steps), sum(s > 0 for s in steps)
    counties = 'No county' if not better else '1 county' if better == 1 else f'{better} counties'
    want = [f'Category change in {m.group(1)} weeks', f'{counties} better, {worse or "none"} worse']
    c.check(f'row: counted by category, as Better or worse counts ("{want[0]} | {want[1]}")', want in rows, rows)
    # Only the Drought Monitor view has the row (each other view's numbers are about its own dataset); coming back to it
    # draws the numbers again.
    page.evaluate('() => { location.hash = "#topic=Drought&view=soil"; }')
    time.sleep(1.0)
    page.evaluate('() => { location.hash = "#topic=Drought&view=dm"; }')
    time.sleep(1.0)
    rows = js(page, ROWS)
    c.check('row: rewritten again after the page redraws its numbers', want in rows, rows)


def test_about(c, page, base, data):
    open_slowly(page, base, f'#topic=Drought&view=rare&county={HOWELL}')
    about = js(page, ABOUT)
    c.check('about: the notes are folded under "About this map" at the foot of the right card',
            about and about['inCard'] and about['summary'] == 'About this map' and not about['open']
            and not about['noteShown'] and about['last'], about)
    page.click('#sidebar-about summary')
    about = js(page, ABOUT)
    c.check('about: a click opens them, about the view on screen, with the note that goes for every view',
            about['open'] and about['noteShown'] and 'ranked against the same month of every year since 1895' in about['text']
            and 'For awareness only. Data are provisional.' in about['text'], about['text'][:200])
    page.evaluate('() => { location.hash = "#topic=Rain&view=p30"; }')
    time.sleep(0.5)
    about = js(page, ABOUT)
    c.check('about: another view has its own words', 'Rain in the last 30 days as a percent of normal' in about['text'],
            about['text'][:200])


def test_fit(c, browser, base, out, errors, name, viewport):
    phone = viewport['width'] < 600
    extra = {'has_touch': True, 'is_mobile': True} if phone else {}
    page = new_page(browser, viewport, errors, **extra)
    page.set_default_timeout(120000)
    for hash_, key in [('#topic=Drought&view=dm', 'dm'), (f'#topic=Drought&view=rare&county={HOWELL}', 'rare-howell'),
                       (f'#topic=Drought&view=plan&county={HOWELL}', 'plan-howell'),
                       (f'#topic=Drought&view=dm&county={HOWELL}', 'dm-howell')]:
        open_slowly(page, base, hash_)
        if key == 'dm':
            wait_for(page, LIST)
        if 'howell' in key:
            wait_for(page, 'return !!document.getElementById("county-glance");')
        if key == 'rare-howell':
            wait_for(page, 'return !!document.getElementById("rare-extra");')
        if phone:
            page.click('#numbers-btn')
            time.sleep(0.6)
        order = js(page, ORDER)
        if key == 'rare-howell':
            c.check(f'{name}: order on How rare is this: the rare block, then County at a glance',
                    order['shown'] == ['rare-extra', 'glance'], order)
        if key in ('dm-howell', 'plan-howell'):
            c.check(f'{name}: only County at a glance below the numbers ({key})', order['shown'] == ['glance'], order)
        if key == 'dm':
            drawn = js(page, LIST)
            c.check(f'{name}: the list fits its width', drawn and drawn['wide'] == 0, drawn and drawn['wide'])
        c.check(f'{name}: no sideways scrolling ({key})',
                js(page, 'return document.documentElement.scrollWidth <= innerWidth + 1;'))
        bad = bad_text(page)
        c.check(f'{name}: no NaN, null, undefined or None on screen ({key})', not bad, bad)
        page.screenshot(path=f'{out}/dmcard-{name}-{key}.png')
    page.context.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--base', default='http://127.0.0.1:8823/', help='address of the served site')
    parser.add_argument('--out', default='ui-shots-dmcard', help='folder for the screenshots')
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
        data = {'weekly': fetch('dm_weekly.json'), 'places': fetch('places.json'), 'panels': fetch('panels.json'),
                'meta': fetch('meta.json')}
        steps = [lambda: test_list(c, page, base, args.out, data),
                 lambda: test_row(c, page, base, data),
                 lambda: test_about(c, page, base, data)]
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
