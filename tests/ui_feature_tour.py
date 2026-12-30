"""Browser test of "Walk me through it", the six-step guided tour (site/js/features/tour.js).

At 1400 x 875 and 1280 x 650 it starts the tour from the start button and checks each step: the page address (topic,
view and county the step should show), the caption (step count, title, Back off on step 1, Done on step 6), the ring
around the part the step talks about (inside the window) and the caption beside it (inside the window, not over the
ring). It also checks Next and Back, the Left and Right Arrow keys, Esc (ends the tour and puts the page back the way
it was, without the page's own Esc returning to statewide), Done, the menu item, and a change made by the reader
(the tour ends and the page stays on the reader's choice). A second pass adds the 1A v4 slots the tour mounts into
(#topbar-actions for the button, #story-actions with a "How does this work?" button) when the page does not have them
yet, and checks that the button sits in the top bar and step 5 rings the "How does this work?" button. On a phone
(390 x 844) it starts the tour from the menu and checks that the caption runs across the bottom, the ring stays above
it and inside the window, and nothing is wider than the screen. Screenshots of every step go to --out.

Usage (from the repository root, with the site served locally):
    python3 -m http.server 8806 --directory site &
    python3 tests/ui_feature_tour.py --base http://127.0.0.1:8806/ --out /tmp/tour-shots

Exit code 0 when every check passes, 1 otherwise.
"""
import argparse
import os
import sys
import time
from urllib.parse import parse_qs

from playwright.sync_api import sync_playwright

import ui_smoke as smoke
from ui_smoke import FAILED_ANSWERS, Checks, js, launch, new_page

HOWELL, BOONE = '29091', '29019'
# The page state and caption title each step should show (county None is statewide).
STEPS = [
    ('Drought', 'dm', None, 'Drought in Missouri now'),
    ('Drought', 'dm', None, 'The past 12 months'),
    ('Drought', 'plan', None, 'Plan indices'),
    ('Drought', 'plan', HOWELL, 'Howell County'),
    ('Drought', 'plan', HOWELL, 'How does this work?'),
    ('Drought', 'rare', HOWELL, 'How rare is this'),
]
START = '#topic=Rain&view=p30'

# Adds the 1A v4 slots when the page does not have them (before the page's own scripts run), so the tour can be
# checked in them before the new layout is merged. A page that has them is left alone.
SLOTS = '''
document.addEventListener("DOMContentLoaded", () => {
  if (!document.getElementById("topbar-actions")) {
    const bar = document.createElement("div");
    bar.id = "topbar-actions";
    bar.style.cssText = "position:fixed;top:80px;left:50%;z-index:950";
    document.body.append(bar);
  }
  if (!document.querySelector("#story-actions button")) {
    const row = document.getElementById("story-actions") || document.createElement("div");
    row.id = "story-actions";
    if (!row.isConnected) {
      row.style.cssText = "position:fixed;top:130px;left:50%;z-index:950";
      document.body.append(row);
    }
    const how = document.createElement("button");
    how.type = "button";
    how.textContent = "How does this work?";
    row.append(how);
  }
});'''

# The tour's boxes in the page: the caption, the ring (null when hidden), the window and the page's widest point.
LAYOUT = '''
  const box = (el) => { if (!el || el.hidden) return null; const r = el.getBoundingClientRect();
                        return { l: r.left, t: r.top, r: r.right, b: r.bottom }; };
  const cap = document.querySelector(".tour-caption");
  return { caption: box(cap), ring: box(document.querySelector(".tour-ring")), w: innerWidth, h: innerHeight,
           scrollW: document.documentElement.scrollWidth,
           count: cap ? cap.querySelector(".tour-count").textContent : "",
           title: cap ? cap.querySelector(".tour-title").textContent : "",
           words: cap ? cap.querySelector(".tour-words").innerText : "",
           back: cap ? cap.querySelector(".tour-back").disabled : null,
           next: cap ? cap.querySelector(".tour-next").textContent : "",
           step: window.droughtTour ? window.droughtTour.step() : -1 };'''


def hash_state(page):
    params = parse_qs(js(page, 'return location.hash;').lstrip('#'))
    return tuple(params.get(k, [None])[0] for k in ('topic', 'view', 'county'))


def layout(page):
    return js(page, LAYOUT)


def inside(box, w, h, slack=0.5):
    return box and box['l'] >= -slack and box['t'] >= -slack and box['r'] <= w + slack and box['b'] <= h + slack


def overlap(a, b):
    if not a or not b:
        return 0
    w = min(a['r'], b['r']) - max(a['l'], b['l'])
    h = min(a['b'], b['b']) - max(a['t'], b['t'])
    return w * h if w > 0 and h > 0 else 0


def area(box):
    return (box['r'] - box['l']) * (box['b'] - box['t']) if box else 0


def tour_page(browser, viewport, errors, **options):
    """A page that asks for less motion, so the ring and the caption jump to their places instead of gliding. A test
    machine drawing the map in software can stall the page's frames for seconds, and a glide stalled halfway would
    be measured as the place."""
    return new_page(browser, viewport, errors, reduced_motion='reduce', **options)


def open_page(page, base, hash_):
    page.goto('about:blank')
    page.goto(base + hash_)
    smoke.wait_until(page, 'return document.documentElement.dataset.ready === "true";', 60, 'the page to start')
    smoke.wait_until(page, 'return !!window.droughtTour;', 30, 'the tour module to load')
    smoke.wait_map_idle(page, 90)


def wait_step(page, n):
    smoke.wait_until(page, f'return window.droughtTour.step() === {n};', 10, f'step {n}')
    smoke.wait_until(page, 'const m = window.droughtMap; return !m || !m.isMoving();', 30, 'the map to settle')
    wait_still(page)


def wait_still(page, timeout=15):
    """Waits until the ring and the caption have stopped gliding (0.25 s in the page, longer on a busy test machine
    drawing the map in software): the same boxes on reads 0.3 s apart."""
    boxes = '''return JSON.stringify([".tour-ring", ".tour-caption"].map((q) => {
                 const r = document.querySelector(q).getBoundingClientRect(); return [r.left, r.top, r.width, r.height];
               }));'''
    end = time.time() + timeout
    last = None
    while time.time() < end:
        now = js(page, boxes)
        if now == last:
            return
        last = now
        page.wait_for_timeout(300)


def shot(page, path):
    page.screenshot(path=path, timeout=120000, animations='disabled')


def check_step(c, page, size, n, out, phone=False):
    """The page and the caption at step n (1 to 6)."""
    wait_step(page, n)
    topic, view, county, title = STEPS[n - 1]
    c.check(f'{size} step {n}: the address shows {view}{" " + county if county else ""}',
            hash_state(page) == (topic, view, county), hash_state(page))
    lay = layout(page)
    c.check(f'{size} step {n}: caption says "Step {n} of 6" and "{title}"',
            lay['count'] == f'Step {n} of 6' and lay['title'] == title, [lay['count'], lay['title']])
    bad = smoke.BAD_WORDS.search(lay['words'])
    c.check(f'{size} step {n}: caption text is there, with no NaN, null or undefined',
            len(lay['words']) > 40 and not bad, lay['words'][:200])
    c.check(f'{size} step {n}: Back is off only on step 1, the last button says Done only on step 6',
            lay['back'] == (n == 1) and lay['next'] == ('Done' if n == 6 else 'Next'), [lay['back'], lay['next']])
    c.check(f'{size} step {n}: caption inside the window', inside(lay['caption'], lay['w'], lay['h']), lay['caption'])
    c.check(f'{size} step {n}: a part of the page is ringed', lay['ring'] is not None)
    c.check(f'{size} step {n}: ring inside the window', lay['ring'] is None or inside(lay['ring'], lay['w'], lay['h']),
            lay['ring'])
    if phone:
        cap = lay['caption']
        c.check(f'{size} step {n}: caption across the bottom of the screen',
                cap and cap['l'] <= 12 and cap['r'] >= lay['w'] - 12 and cap['b'] >= lay['h'] - 30, cap)
        c.check(f'{size} step {n}: ring above the caption',
                lay['ring'] is None or lay['ring']['b'] <= cap['t'] + 0.5, [lay['ring'], cap])
        c.check(f'{size} step {n}: nothing wider than the screen', lay['scrollW'] <= lay['w'], lay['scrollW'])
    else:
        covered = overlap(lay['caption'], lay['ring'])
        c.check(f'{size} step {n}: caption covers at most a quarter of the ringed part',
                covered <= 0.25 * max(area(lay['ring']), 1), [covered, area(lay['ring'])])
    shot(page, os.path.join(out, f'{size}-step{n}.png'))
    return lay


def start_from_button(page):
    page.locator('.tour-start').first.click()


def start_from_menu(page):
    page.click('#menu-btn')
    page.locator('#header-menu [role="menuitem"]', has_text='Walk me through it').click()


def test_walk(c, browser, base, out, errors, size, viewport):
    """Every step with Next, Back and the arrow keys, then Done puts the page back."""
    page = tour_page(browser, viewport, errors)
    open_page(page, base, START)
    c.check(f'{size}: the "Walk me through it" button is on the page',
            page.locator('.tour-start').first.is_visible()
            and page.locator('.tour-start').first.inner_text().strip() == 'Walk me through it')
    start_from_button(page)
    check_step(c, page, size, 1, out)
    c.check(f'{size}: the focus is on Next', js(page, 'return document.activeElement.classList.contains("tour-next");'))
    page.click('.tour-next')
    check_step(c, page, size, 2, out)
    page.keyboard.press('ArrowRight')
    check_step(c, page, size, 3, out)
    page.keyboard.press('ArrowLeft')
    wait_step(page, 2)
    c.check(f'{size}: Left Arrow goes back a step (and the page view did not move)',
            hash_state(page) == ('Drought', 'dm', None), hash_state(page))
    page.click('.tour-back')
    wait_step(page, 1)
    for n in range(2, 7):
        page.keyboard.press('ArrowRight')
        lay = check_step(c, page, size, n, out)
        if size == 'desktop' and n == 4:
            c.check('desktop step 4: the caption names Howell County\'s phase from the data',
                    'Phase' in lay['words'], lay['words'])
    page.keyboard.press('ArrowRight')     # past the last step: nothing happens
    wait_step(page, 6)
    page.click('.tour-next')              # Done
    smoke.wait_until(page, 'return window.droughtTour.step() === 0;', 10, 'the tour to close')
    lay = layout(page)
    c.check(f'{size}: Done closes the caption and the ring', lay['caption'] is None and lay['ring'] is None, lay)
    c.check(f'{size}: Done puts the page back where it was', hash_state(page) == ('Rain', 'p30', None),
            hash_state(page))
    page.context.close()


def test_esc_and_takeover(c, browser, base, errors):
    page = tour_page(browser, {'width': 1400, 'height': 875}, errors)
    open_page(page, base, f'#topic=Rain&view=p30&county={BOONE}')
    start_from_menu(page)
    wait_step(page, 1)
    c.check('the menu item starts the tour', js(page, 'return window.droughtTour.step();') == 1)
    page.keyboard.press('ArrowRight')
    page.keyboard.press('ArrowRight')
    wait_step(page, 3)
    page.keyboard.press('Escape')
    smoke.wait_until(page, 'return window.droughtTour.step() === 0;', 10, 'the tour to close')
    c.check('Esc ends the tour', layout(page)['caption'] is None)
    c.check('Esc puts the page back, county and all (the page\'s own Esc did not return to statewide)',
            hash_state(page) == ('Rain', 'p30', BOONE), hash_state(page))
    page.keyboard.press('ArrowRight')
    page.wait_for_timeout(300)
    c.check('with the tour closed the arrow keys step the map views again', hash_state(page)[1] == 'r7',
            hash_state(page))

    start_from_button(page)
    wait_step(page, 1)
    page.keyboard.press('ArrowRight')
    page.keyboard.press('ArrowRight')
    wait_step(page, 3)
    js(page, 'location.hash = "#topic=Streams&view=flow"; return true;')
    smoke.wait_until(page, 'return window.droughtTour.step() === 0;', 10, 'the tour to give way')
    page.wait_for_timeout(300)
    c.check('a change made by the reader ends the tour and stays on the reader\'s choice',
            hash_state(page) == ('Streams', 'flow', None) and layout(page)['caption'] is None, hash_state(page))
    page.context.close()


def test_slots(c, browser, base, out, errors):
    """With the 1A v4 slots: the button sits in the top bar's slot and step 5 rings "How does this work?"."""
    page = tour_page(browser, {'width': 1400, 'height': 875}, errors)
    page.add_init_script(SLOTS)
    open_page(page, base, START)
    c.check('slots: the button is in #topbar-actions',
            js(page, 'return !!document.querySelector("#topbar-actions .tour-start");'))
    c.check('slots: no floating button besides', js(page, 'return !document.querySelector(".tour-holder");'))
    page.click('#topbar-actions .tour-start')
    wait_step(page, 1)
    for _ in range(4):
        page.keyboard.press('ArrowRight')
    lay = check_step(c, page, 'slots', 5, out)
    how = js(page, '''const r = document.querySelector("#story-actions button").getBoundingClientRect();
                      return { l: r.left, t: r.top, r: r.right, b: r.bottom };''')
    ring = lay['ring']
    c.check('slots step 5: the ring is around the "How does this work?" button',
            ring and ring['l'] <= how['l'] and ring['r'] >= how['r'] and ring['t'] <= how['t']
            and ring['b'] >= how['b'] and area(ring) < 4 * area(how) + 2000, [ring, how])
    c.check('slots step 5: the caption points at the button', 'This button opens' in lay['words'], lay['words'])
    page.keyboard.press('Escape')
    smoke.wait_until(page, 'return window.droughtTour.step() === 0;', 10, 'the tour to close')
    page.context.close()


def test_phone(c, browser, base, out, errors):
    page = tour_page(browser, {'width': 390, 'height': 844}, errors, is_mobile=True, has_touch=True)
    open_page(page, base, START)
    start_from_menu(page)
    for n in range(1, 7):
        if n > 1:
            page.tap('.tour-next')
        check_step(c, page, 'phone', n, out, phone=True)
    page.tap('.tour-next')
    smoke.wait_until(page, 'return window.droughtTour.step() === 0;', 10, 'the tour to close')
    c.check('phone: Done puts the page back', hash_state(page) == ('Rain', 'p30', None), hash_state(page))
    page.context.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--base', default='http://127.0.0.1:8806/', help='address of the served site')
    parser.add_argument('--out', default='ui-shots-tour', help='folder for the screenshots')
    args = parser.parse_args()
    base = args.base if args.base.endswith('/') else args.base + '/'
    os.makedirs(args.out, exist_ok=True)
    c = Checks()
    errors = []
    with sync_playwright() as playwright:
        browser = launch(playwright)
        steps = [lambda: test_walk(c, browser, base, args.out, errors, 'desktop', {'width': 1400, 'height': 875}),
                 lambda: test_walk(c, browser, base, args.out, errors, 'short', {'width': 1280, 'height': 650}),
                 lambda: test_esc_and_takeover(c, browser, base, errors),
                 lambda: test_slots(c, browser, base, args.out, errors),
                 lambda: test_phone(c, browser, base, args.out, errors)]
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
