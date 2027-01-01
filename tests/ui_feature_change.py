"""Browser test of "Better or worse", the Drought Monitor change map (site/js/features/change.js).

The expected numbers are worked out here in Python from data/dm_weekly.json (each county's worst category per week,
-1 for none, null for no value; weeks with no value for any county are left out): the steps from the start week to the
latest week, the five classes, the counts and the headline. At 1400 x 875, 1280 x 800 and 390 x 844 it checks: the
button (in the Drought topic only, pressed while on), the default start (4 weeks before the latest map) in the page link,
every county's color against its class, the Drought Monitor shapes hidden under the change map, the headline and the
legend counts, the quick picks (12 weeks, 12 months; their words fit) and the week picker, the "changed most" lists, a
county click (selects, keeps the mode, never moves the map, the county lines then and now), the hover tooltip (desktop
sizes), a shared link with change= and county= (on a phone the whole state shows between the cards), the numbers in the
data card, the dock (the mode's own chart, no look-back buttons, a click on a week makes it the start week), and the ways
out (another view, Esc), the map staying where it was when the mode starts and ends, keyboard focus kept on the quick
pick, week picker or ranked county used. Also no NaN, null, undefined or None on screen, the card within the page width,
and no console errors. Screenshots go to --out.

Usage (from the repository root, with the site served locally):
    python3 -m http.server 8804 --directory site &
    python3 tests/ui_feature_change.py --base http://127.0.0.1:8804/ --out /tmp/ui-change

Exit code 0 when every check passes, 1 otherwise.
"""
import argparse
import datetime as dt
import json
import os
import re
import sys
import time
import urllib.request

from playwright.sync_api import sync_playwright

import ui_smoke as smoke
from ui_smoke import Checks, bad_text, camera, county_center, js, screen_point, selected_fips, text_of

SIZES = [('desktop', {'width': 1400, 'height': 875}), ('laptop', {'width': 1280, 'height': 800}),
         ('phone', {'width': 390, 'height': 844})]
HOWELL, BOONE = '29091', '29019'
MERCER, PEMISCOT = '29129', '29155'   # at the north and the south edge of the state
DM = '#topic=Drought&view=dm'
# label, color, which steps fit (negative is better)
CLASSES = [('Better by 2 or more', '#01665E', lambda s: s <= -2), ('Better by 1', '#80CDC1', lambda s: s == -1),
           ('No change', '#D9D9D9', lambda s: s == 0), ('Worse by 1', '#DFC27D', lambda s: s == 1),
           ('Worse by 2 or more', '#A6611A', lambda s: s >= 2)]
MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']


# ---------------------------------------------------------------------------------------------- expected numbers
def fetch_json(base, path):
    with urllib.request.urlopen(base + path, timeout=60) as answer:
        return json.load(answer)


def day_text(iso):
    year, month, day = (int(x) for x in iso.split('-'))
    return f'{MONTHS[month - 1]} {day}, {year}'


def known_weeks(weekly):
    """The file without the weeks that have no value for any county, as the page uses it."""
    keep = [i for i in range(len(weekly['weeks'])) if any(v[i] is not None for v in weekly['county_worst'].values())]
    return {**weekly, 'weeks': [weekly['weeks'][i] for i in keep],
            'county_worst': {f: [v[i] for i in keep] for f, v in weekly['county_worst'].items()}}


def steps_of(values, start):
    """Categories moved from the start week to the latest one (negative is better), or None when one has no value."""
    return None if values[start] is None or values[-1] is None else values[-1] - values[start]


def expected(weekly, start):
    """For a start week index: {fips: steps}, the class counts and the headline the page should show."""
    steps = {f: steps_of(v, start) for f, v in weekly['county_worst'].items()}
    unknown = [f for f in steps if steps[f] is None]
    steps = {f: s for f, s in steps.items() if s is not None}
    counts = {label: sum(1 for s in steps.values() if fits(s)) for label, _, fits in CLASSES}
    if unknown:
        counts['Not available'] = len(unknown)
    improved = sum(1 for s in steps.values() if s < 0)
    worse = sum(1 for s in steps.values() if s > 0)
    back = (dt.date.fromisoformat(weekly['weeks'][-1]) - dt.date.fromisoformat(weekly['weeks'][start])).days // 7
    period = ('In the last 12 months' if start == 0 else 'In the last week' if back == 1
              else f'In the last {back} weeks' if back <= 12 else f'Since {day_text(weekly["weeks"][start])}')
    if not improved and not worse:
        headline = f'{period}, no county changed category'
    else:
        better = f'{improved} {"county" if improved == 1 else "counties"} improved' if improved else 'no county improved'
        headline = f'{period}, {better} and {worse if worse else "none"} got worse'
    return {'steps': steps, 'counts': counts, 'headline': headline, 'improved': improved, 'worse': worse}


def color_of(steps):
    return next(color for _, color, fits in CLASSES if fits(steps))


# ---------------------------------------------------------------------------------------------- page helpers
def shot(page, path, full_page=False):
    """A screenshot with two minutes allowed (software WebGL on a busy test machine) and animations stopped."""
    page.screenshot(path=path, timeout=120000, animations='disabled', full_page=full_page)


def open_fresh(page, hash_):
    # Two minutes, as in press(): leaving a page whose map is still drawing can take a busy machine past 30 s.
    page.goto('about:blank', timeout=120000)
    page.goto(smoke_base + hash_, timeout=120000)
    smoke.wait_until(page, 'return document.documentElement.dataset.ready === "true";', 60, 'the page to start')
    smoke.wait_until(page, 'return !!document.querySelector(".change-toggle");', 30, 'the Better or worse button')
    smoke.wait_map_idle(page, 90)


def press(locator):
    """A click with two minutes allowed: Playwright waits for two drawn frames first, which a busy machine drawing the
    map in software can take well past the usual 30 s to give."""
    locator.click(timeout=120000)


def param(page, name):
    return js(page, f'return new URLSearchParams(location.hash.slice(1)).get({json.dumps(name)});')


def mode_on(page):
    return js(page, 'return document.documentElement.classList.contains("change-on");')


def drawn_colors(page):
    """fips -> color of the change layer's match expression, and whether the layer and the Drought Monitor shapes show."""
    return js(page, '''const m = window.droughtMap;
      if (!m.getLayer("change-fill")) return null;
      const e = m.getPaintProperty("change-fill", "fill-color");
      const colors = {}; for (let i = 2; i < e.length - 1; i += 2) colors[e[i]] = String(e[i + 1]).toUpperCase();
      return { colors, shown: m.getLayoutProperty("change-fill", "visibility") !== "none",
               dm: m.getLayer("view-dm") ? m.getLayoutProperty("view-dm", "visibility") : "missing" };''')


def legend_counts(page):
    return js(page, '''const out = {};
      document.querySelectorAll(".change-card .change-legend-row").forEach((r) => {
        out[r.querySelector(".change-legend-label").textContent] = Number(r.querySelector(".change-count").textContent);
      });
      return out;''')


def card_fits(page):
    return js(page, '''const c = document.querySelector(".change-card"); const r = c.getBoundingClientRect();
                       return [Math.round(r.left), Math.round(r.right), window.innerWidth, c.scrollWidth <= c.clientWidth + 1];''')


def check_state(c, page, size, where, weekly, start):
    want = expected(weekly, start)
    date = weekly['weeks'][start]
    c.check(f'{size} {where}: the page link names the start week ({date})', param(page, 'change') == date,
            param(page, 'change'))
    drawn = drawn_colors(page)
    wrong = [f for f, s in want['steps'].items() if not drawn or drawn['colors'].get(f) != color_of(s)]
    c.check(f'{size} {where}: every county is drawn in its class color ({len(want["steps"])} counties)',
            drawn and drawn['shown'] and not wrong, wrong[:5] or drawn and drawn['shown'])
    c.check(f'{size} {where}: the Drought Monitor shapes are hidden under the change map',
            drawn and drawn['dm'] in ('none', 'missing'), drawn and drawn['dm'])
    headline = text_of(page, '.change-headline')
    c.check(f'{size} {where}: headline "{want["headline"]}"', headline == want['headline'], headline)
    counts = legend_counts(page)
    c.check(f'{size} {where}: legend counts {want["counts"]}', counts == want['counts'], counts)
    c.check(f'{size} {where}: the week picker shows the start week', page.locator('.change-picker').input_value() == date)
    bad = bad_text(page)
    c.check(f'{size} {where}: no NaN, null, undefined or None on screen', not bad, bad)
    return want


def check_lists(c, page, size, want, weekly):
    """The "Improved most" list: the counties with the most steps better, by name among ties, and the list of counties in
    drought in the same category as then, with its count (wide pages only)."""
    names = {f['properties']['fips']: f['properties']['county_name'] for f in counties['features']}
    better = sorted((s, names[f]) for f, s in want['steps'].items() if s < 0)[:5]
    shown = js(page, '''return [...document.querySelectorAll(".change-lists .change-rank")].slice(0, 5)
                         .map((b) => b.firstChild.textContent);''')
    c.check(f'{size}: "Improved most" lists {[n for _, n in better]}', shown == [n for _, n in better], shown)
    same = sum(1 for f, s in want['steps'].items() if s == 0 and weekly['county_worst'][f][-1] >= 1)
    title = f'In drought, same category as then: {same} {"county" if same == 1 else "counties"}'
    titles = page.locator('.change-lists .change-list-title').all_text_contents()
    c.check(f'{size}: "{title}"', title in titles if same else not any('same category' in t for t in titles), titles)


QUICK_FIT = '''return [...document.querySelectorAll(".change-quick-btn")].map((b) => (
  { text: b.textContent, one_line: b.scrollHeight <= b.clientHeight + 1, whole: b.scrollWidth <= b.clientWidth + 1 }));'''


def check_quick_picks(c, page, size):
    fits = js(page, QUICK_FIT)
    c.check(f'{size}: the words of the quick picks fit their buttons', all(b['one_line'] and b['whole'] for b in fits), fits)


def check_numbers(c, page, size, weekly, start):
    """The mode's own numbers take the place of the Drought Monitor's, and the dock's look-back buttons are away."""
    now, then = ([v[i] for v in weekly['county_worst'].values() if v[i] is not None] for i in (-1, start))
    text = ' '.join(page.locator('.change-numbers').text_content().split())
    want = [f'{sum(k >= least for k in then)} then, {sum(k >= least for k in now)} now' for least in (1, 3)]
    c.check(f'{size}: the numbers count the counties in drought then and now', all(w in text for w in want), [text, want])
    shown = js(page, 'return ["take", "nums", "dock-modes"].filter((id) => getComputedStyle(document.getElementById(id)).display !== "none");')
    c.check(f'{size}: the Drought Monitor paragraph and numbers and the look-back buttons are away while the mode is on',
            not shown, shown)


WEEK_AT = '''const c = window.Chart.getChart(document.getElementById("chart")); const b = c.canvas.getBoundingClientRect();
  const bar = c.getDatasetMeta(0).data[%d]; return [b.left + bar.x, b.top + (c.chartArea.top + c.chartArea.bottom) / 2];'''


def check_dock(c, page, size, weekly):
    """The dock shows the weekly changes; with a mouse, a click on a week makes it the start week."""
    title = text_of(page, '#chart-title')
    c.check(f'{size}: the chart in the dock is about the counties that changed', re.search('improved|worse|eased|changed|direction', title)
            is not None and 'Share of' not in title, title)
    if size == 'phone':
        return
    index = len(weekly['weeks']) - 12                 # the week between the maps 12 and 11 weeks back
    page.mouse.click(*js(page, WEEK_AT % index))
    time.sleep(0.5)
    c.check(f'{size}: a click on a week in the chart starts the map there', param(page, 'change') == weekly['weeks'][index],
            param(page, 'change'))
    page.mouse.move(2, 2)
    smoke.wait_map_idle(page, 90)


def check_hover(c, page, size, weekly, start):
    values = weekly['county_worst'][HOWELL]
    then, now, steps = values[start], values[-1], steps_of(values, start)
    code = lambda k: 'not available' if k is None else f'D{k}' if k >= 0 else 'none'
    words = 'Change not available' if steps is None else 'No change' if not steps else \
        f'{abs(steps)} {"category" if abs(steps) == 1 else "categories"} {"better" if steps < 0 else "worse"}'
    line = f'{words}: {code(then)} then, {code(now)} now'
    point = screen_point(page, county_center(page, HOWELL))
    page.mouse.move(point['x'], point['y'])
    time.sleep(0.4)
    tip = page.locator('.hover-tip')
    tip_text = tip.inner_text() if tip.is_visible() else ''
    c.check(f'{size}: hover names Howell County and its change ("{line}")',
            tip_text.startswith('Howell County') and line in tip_text, tip_text)
    page.mouse.move(2, 2)


def in_open_map(page, *places):
    """True once each county shows whole in the part of the map between a phone's cards (at most 30 s; the page fits
    the map when the cards have their heights)."""
    end = time.time() + 30
    while not all(shows_whole(page, fips) for fips in places):
        if time.time() > end:
            return False
        time.sleep(0.2)
    return True


def shows_whole(page, fips):
    return page.evaluate('''async (fips) => {
      const counties = (await (await fetch("data/counties.geojson")).json()).features;
      const [west, south, east, north] = counties.find((f) => f.properties.fips === fips).properties.bbox;
      const map = window.droughtMap, at = map.getContainer().getBoundingClientRect();
      const open = document.getElementById("map-open").getBoundingClientRect();
      const a = map.project([west, north]), b = map.project([east, south]);
      return at.left + a.x >= open.left && at.left + b.x <= open.right && at.top + a.y >= open.top && at.top + b.y <= open.bottom;
    }''', fips)


def check_county(c, page, size, weekly, start, out):
    start_cam = camera(page)
    point = screen_point(page, county_center(page, BOONE))
    page.mouse.click(point['x'], point['y'])
    page.mouse.move(2, 2)
    smoke.wait_map_idle(page, 90)
    c.check(f'{size}: a county click selects the county', selected_fips(page) == BOONE)
    c.check(f'{size}: a county click keeps Better or worse on', mode_on(page) and param(page, 'change') is not None)
    c.check(f'{size}: a county click leaves the map where it was', camera(page) == start_cam, (start_cam, camera(page)))
    page.keyboard.press('Escape')                     # closes the county pop-up first; the mode stays on
    smoke.popup_closed(page)
    last = len(weekly['weeks']) - 1
    values = weekly['county_worst'][BOONE]
    then, now = values[start], values[-1]
    words = lambda k: 'Not available' if k is None else f'D{k} {weekly["words"][k]}' if k >= 0 else 'No drought'
    text = text_of(page, '.change-county') if page.locator('.change-county').count() else ''
    c.check(f'{size}: the card gives Boone County then and now',
            text.startswith('Boone County') and f'{day_text(weekly["weeks"][start])}: {words(then)}' in text
            and f'{day_text(weekly["weeks"][last])}: {words(now)}' in text, text)
    shot(page, f'{out}/change-{size}-boone.png')


def check_ways_out(c, page, size, weekly):
    # Another view
    open_fresh(page, f'{DM}&change={weekly["weeks"][-5]}')
    press(page.get_by_role('radio', name='Soil moisture'))
    smoke.wait_map_idle(page, 90)
    drawn = drawn_colors(page)
    c.check(f'{size}: another view ends Better or worse (link, card, map)',
            not mode_on(page) and param(page, 'change') is None and drawn and not drawn['shown']
            and not page.locator('.change-card').is_visible())
    c.check(f'{size}: the other view stays on screen', param(page, 'view') == 'soil', param(page, 'view'))
    # Back to the Drought Monitor: its own map again
    press(page.get_by_role('radio', name='Drought Monitor'))
    smoke.wait_map_idle(page, 90)
    drawn = drawn_colors(page)
    c.check(f'{size}: the Drought Monitor map shows again afterwards', drawn and drawn['dm'] == 'visible', drawn and drawn['dm'])
    c.check(f'{size}: the look-back buttons are back with the Drought Monitor', page.locator('.playback button').first.is_visible())
    # Esc
    before = camera(page)
    press(page.locator('.change-toggle'))
    time.sleep(0.3)
    c.check(f'{size}: the button turns the mode on and says so', mode_on(page)
            and page.locator('.change-toggle').get_attribute('aria-pressed') == 'true')
    press(page.locator('.change-headline'))          # focus off the map and any pop-up
    page.keyboard.press('Escape')
    time.sleep(0.3)
    c.check(f'{size}: Esc ends Better or worse', not mode_on(page) and param(page, 'change') is None
            and page.locator('.change-toggle').get_attribute('aria-pressed') == 'false')
    smoke.wait_map_idle(page, 90)
    c.check(f'{size}: ending it leaves the map where it was', camera(page) == before, (before, camera(page)))
    # Another topic has no button
    press(page.get_by_role('radio', name='Rain'))
    smoke.wait_map_idle(page, 90)
    c.check(f'{size}: the button shows in the Drought topic only', not page.locator('.change-toggle').is_visible())


FOCUSED = '''const a = document.activeElement;
  return a === document.body ? "body" : a.className + (a.dataset.fips ? " " + a.dataset.fips : "");'''


def check_focus(c, page, size):
    """The card is redrawn after each choice; keyboard focus must stay on the control used, not fall to <body>."""
    page.focus('.change-quick-btn >> nth=1')
    page.keyboard.press('Enter')
    time.sleep(0.5)
    focused = js(page, FOCUSED)
    c.check(f'{size}: after Enter on a quick pick, focus stays on it', focused == 'change-quick-btn', focused)
    smoke.wait_map_idle(page, 90)
    page.focus('.change-picker')
    before = page.locator('.change-picker').input_value()
    page.keyboard.press('ArrowDown')                  # a closed select picks the next week and fires "change"
    time.sleep(0.5)
    focused = js(page, FOCUSED)
    c.check(f'{size}: after a week is picked from the keyboard, focus stays on the picker',
            focused == 'change-picker' and page.locator('.change-picker').input_value() != before, focused)
    smoke.wait_map_idle(page, 90)


def check_rank_focus(c, page, size, weekly):
    """Run last: picking a county keeps a busy machine drawing for a while, so nothing loads a page after it."""
    open_fresh(page, f'{DM}&change={weekly["weeks"][-5]}')
    rank = page.locator('.change-lists .change-rank').first
    if not rank.count():          # in a wet spell no county may have changed in 4 weeks
        return
    fips = rank.get_attribute('data-fips')
    page.focus('.change-lists .change-rank >> nth=0')
    page.keyboard.press('Enter')
    smoke.wait_until(page, f'return new URLSearchParams(location.hash.slice(1)).get("county") === "{fips}";', 30,
                     'the ranked county to be picked')
    time.sleep(0.5)
    focused = js(page, FOCUSED)
    c.check(f'{size}: after Enter on a ranked county, focus stays on that county\'s button',
            focused == f'change-rank {fips}', focused)


def run_size(c, page, size, out, weekly):
    last = len(weekly['weeks']) - 1
    open_fresh(page, DM)
    button = page.locator('.change-toggle')
    c.check(f'{size}: the Better or worse button shows in the Drought topic, not pressed',
            button.is_visible() and button.get_attribute('aria-pressed') == 'false')
    start_cam = camera(page)
    press(button)
    smoke.wait_map_idle(page, 90)
    c.check(f'{size}: the button turns Better or worse on', mode_on(page) and button.get_attribute('aria-pressed') == 'true')
    c.check(f'{size}: turning it on leaves the map where it was', camera(page) == start_cam)
    want = check_state(c, page, size, 'default (4 weeks)', weekly, last - 4)
    fits = card_fits(page)
    c.check(f'{size}: the card fits the page width', fits[0] >= 0 and fits[1] <= fits[2] and fits[3], fits)
    check_quick_picks(c, page, size)
    if size != 'phone':
        check_lists(c, page, size, want, weekly)
    check_numbers(c, page, size, weekly, last - 4)
    shot(page, f'{out}/change-{size}-4weeks.png')
    if size != 'phone':
        check_hover(c, page, size, weekly, last - 4)

    press(page.locator('.change-quick-btn', has_text='12 weeks'))
    smoke.wait_map_idle(page, 90)
    check_state(c, page, size, '12 weeks', weekly, last - 12)
    press(page.locator('.change-quick-btn', has_text='12 months'))
    smoke.wait_map_idle(page, 90)
    check_state(c, page, size, '12 months', weekly, 0)
    shot(page, f'{out}/change-{size}-12months.png')
    page.locator('.change-picker').select_option(weekly['weeks'][last - 20], timeout=120000)
    smoke.wait_map_idle(page, 90)
    check_state(c, page, size, 'picked week (20 weeks back)', weekly, last - 20)
    check_focus(c, page, size)
    check_dock(c, page, size, weekly)

    open_fresh(page, f'{DM}&change={weekly["weeks"][last - 12]}&county={HOWELL}')
    c.check(f'{size}: a shared link opens Better or worse on Howell County', mode_on(page)
            and selected_fips(page) == HOWELL and text_of(page, '.change-county').startswith('Howell County'))
    check_state(c, page, size, 'shared link', weekly, last - 12)
    shot(page, f'{out}/change-{size}-howell-link.png')
    if size == 'phone':
        open_fresh(page, f'{DM}&change={weekly["weeks"][last - 4]}&county={MERCER}')
        c.check(f'{size}: a shared link shows its county clear of the cards', in_open_map(page, MERCER), camera(page))
        shot(page, f'{out}/change-{size}-mercer-link.png')
    open_fresh(page, f'{DM}&change={weekly["weeks"][last - 4]}')
    if size == 'phone':
        c.check(f'{size}: a shared link shows the whole state between the cards',
                in_open_map(page, MERCER, PEMISCOT), camera(page))
    check_county(c, page, size, weekly, last - 4, out)
    check_ways_out(c, page, size, weekly)
    if size != 'phone':
        check_rank_focus(c, page, size, weekly)


smoke_base = ''
counties = None


def main():
    global smoke_base, counties
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--base', required=True, help='address of the served site, e.g. http://127.0.0.1:8804/')
    parser.add_argument('--out', required=True, help='folder for the screenshots')
    args = parser.parse_args()
    smoke_base = args.base if args.base.endswith('/') else args.base + '/'
    os.makedirs(args.out, exist_ok=True)
    weekly = known_weeks(fetch_json(smoke_base, 'data/dm_weekly.json'))
    counties = fetch_json(smoke_base, 'data/counties.geojson')
    last = len(weekly['weeks']) - 1
    for back in (4, 12, last):
        want = expected(weekly, last - back)
        print(f'expected since {weekly["weeks"][last - back]}: {want["headline"]}; {want["counts"]}')
    started = time.time()
    c = Checks()
    errors = []
    with sync_playwright() as playwright:
        browser = smoke.launch(playwright)
        for size, viewport in SIZES:
            page = smoke.new_page(browser, viewport, errors)
            try:
                run_size(c, page, size, args.out, weekly)
            except Exception as error:  # a crash counts as a failure; the other sizes still run
                c.check(f'{size}: ran without crashing ({error.__class__.__name__})', False, str(error)[:300])
            page.context.close()
        browser.close()
    own_failures = [a for a in smoke.FAILED_ANSWERS if '://127.0.0.1' in a]
    other_errors = [e for e in errors if 'Failed to load resource' not in e]
    c.check('no console errors or page errors', not other_errors and not own_failures,
            '\n'.join((other_errors + own_failures)[:10]))
    print(f'\n{c.passed} passed, {len(c.failed)} failed in {(time.time() - started) / 60:.1f} minutes')
    for name in c.failed:
        print(f'  failed: {name}')
    sys.exit(1 if c.failed else 0)


if __name__ == '__main__':
    main()
