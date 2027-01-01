"""Browser test of the "Plan indices" map view: the drought plan trigger scorecard (pipeline/features/f_scorecard.py)
and its page module (site/js/features/plan.js).

At 1400 x 875, 1280 x 800 and 390 x 844 it checks: the button and the county colors (each county's color is its phase
in data/views/plan.json), the legend (title on a line of its own, on a phone run on with the note; title and note never
cut off, the five phases), the rail scorecard (summary line first, no row wider than the rail, no NaN, null, undefined
or None; on a phone behind the Numbers button; for a county every counted index's "Phase n" cell on its phase color, no
color on the ones not counted, "Not available" rows across both value cells; statewide the counties by name), a county
click (selects, never moves the map, the pop-up does not cover the clicked spot), the hover tooltip (the indicated
phase and how many indices agree while the view is shown, the Drought Monitor category again after leaving it), the
keyboard (arrow keys and the focused button reach the view) and a shared link to a county (never zoomed in to it, the
whole state in view); and the "How does this work?" window: its button only on this view, the dashboard's judgment
first (what the plan says, why the middle, and a table of the counties in each phase had the highest, the middle or the
lowest index decided, as in data/dock/plan.json), then three steps with the county's own numbers (Howell County
statewide), for all 115 counties the window's phase equals the county's phase in data/views/plan.json (its color on the
map), each outlined trigger range holds the county's value, Tab stays in the window, Esc closes it and keeps the
county, and on a phone it fits the screen. Screenshots go to --out.

Usage (from the repository root, with the site served locally):
    python3 -m http.server 8821 --directory site &
    python3 tests/ui_feature_plan.py --base http://127.0.0.1:8821/ --out /tmp/plan-shots

Exit code 0 when every check passes, 1 otherwise.
"""
import argparse
import json
import os
import re
import sys
import time

from playwright.sync_api import sync_playwright

import ui_smoke as smoke
from ui_smoke import Checks, bad_text, camera, county_center, js, screen_point, selected_fips, text_of

SIZES = [('desktop', {'width': 1400, 'height': 875}), ('laptop', {'width': 1280, 'height': 800}),
         ('phone', {'width': 390, 'height': 844})]
BOONE, HOWELL = '29019', '29091'
PHASE_COLORS = ['#FFFFFF', '#FBE4D5', '#F4B083', '#C55A11', '#FF0000']
PHASE_NAMES = ['Advisory', 'Incipient', 'Alert', 'Conservation', 'Emergency']
LEGEND_NAMES = ['Advisory (no drought)', *PHASE_NAMES[1:]]      # the plan's Phase 0 is the lack of drought
PLAN = '#topic=Drought&view=plan'

# The rail scorecard, measured in the page: rows wider than their table, cells whose text is cut, phase cells and
# their colors, and the "Not available" cells with where they end.
RAIL_LAYOUT = '''
  const nums = document.getElementById("nums");
  const out = { numsScroll: nums.scrollWidth - nums.clientWidth, wide: [], cut: [], phases: [], plain: 0, spans: [] };
  for (const table of nums.querySelectorAll("table")) {
    if (table.scrollWidth > table.clientWidth + 1) out.wide.push(table.innerText.slice(0, 60));
    const right = table.getBoundingClientRect().right;
    for (const td of table.querySelectorAll("td")) {
      if (td.scrollWidth > td.clientWidth + 1) out.cut.push(td.innerText.slice(0, 60));
      const m = td.innerText.match(/^Phase (\\d)\\s/);
      if (m && td.colSpan === 1 && td.style.background) {
        out.phases.push([Number(m[1]), getComputedStyle(td).backgroundColor]);
      } else if (m && td.innerText.includes("not counted")) {
        out.plain += 1;
      }
      if (td.innerText.startsWith("Not available")) {
        out.spans.push([td.colSpan, Math.round(right - td.getBoundingClientRect().right), td.innerText.slice(0, 60)]);
      }
    }
  }
  return out;'''


def rgb(hex_color):
    return f'rgb({int(hex_color[1:3], 16)}, {int(hex_color[3:5], 16)}, {int(hex_color[5:7], 16)})'


def shot(page, path, full_page=False):
    """A screenshot of the page. Drawing the map with software WebGL is slow on a busy test machine, so allow two
    minutes, with animations stopped."""
    page.screenshot(path=path, timeout=120000, animations='disabled', full_page=full_page)


def shot_rail(page, path):
    """A screenshot of the rail's numbers panel, cut from the page. (An element screenshot waits for the element to
    hold still over two drawn frames, which never came within 30 s on a busy machine drawing the map in software.)"""
    js(page, 'document.getElementById("nums").scrollIntoView({ block: "nearest" }); return true;')
    box = page.locator('#nums').bounding_box()
    page.screenshot(path=path, timeout=120000, animations='disabled', clip=box)


# Loading the page, or leaving one whose map is drawn with software WebGL, can take over 30 s on a busy test machine.
NAVIGATE_MS = 120000


def open_at(page, hash_):
    """The page at a link (only the hash changes when the page is already open), with the map drawn."""
    page.goto(smoke_base + hash_, timeout=NAVIGATE_MS)
    smoke.wait_until(page, 'return document.documentElement.dataset.ready === "true";', 60, 'the page to start')
    smoke.wait_map_idle(page, 90)


def open_fresh(page, hash_):
    """Loads the page anew at a link (a change of the hash alone does not reload it)."""
    page.goto('about:blank', timeout=NAVIGATE_MS)
    page.goto(smoke_base + hash_, timeout=NAVIGATE_MS)
    smoke.wait_until(page, 'return document.documentElement.dataset.ready === "true";', 60, 'the page to start')
    smoke.wait_map_idle(page, 90)


def plan_file(page):
    return js(page, 'return fetch("data/views/plan.json").then((r) => r.json());')


def rail_blocks(page):
    """The text of the rail panel's first blocks: the heading, then what comes right after it."""
    return js(page, '''const kids = [...document.querySelectorAll("#nums > div > *")];
                       return kids.slice(0, 3).map((k) => k.innerText.trim());''')


def show_numbers(page, size):
    """Layout 1A: on a phone the data card (the rail) waits behind the "Numbers" button; a reader taps it to see the
    numbers. Wider screens always show the card."""
    if size == 'phone' and not js(page, 'return document.getElementById("data-card").classList.contains("is-open");'):
        page.locator('#numbers-btn').click()
        smoke.wait_until(page, 'return document.getElementById("nums").offsetParent !== null;', 10, 'the Numbers sheet')


def check_rail(c, page, where, heading, size):
    show_numbers(page, size)
    blocks = rail_blocks(page)
    c.check(f'{size} {where}: rail starts with "{heading}"', blocks and blocks[0] == heading, blocks[:1])
    summary = blocks[1] if len(blocks) > 1 else ''
    first_ok = summary.startswith('In ') and ', the primary indices point to Phase ' in summary \
        if where == 'statewide' else re.match(r'((Middle|Lower middle) of \d indices: |The one index with a value points to )Phase \d', summary)
    c.check(f'{size} {where}: the summary line comes first', first_ok, summary)
    layout = js(page, RAIL_LAYOUT)
    c.check(f'{size} {where}: no horizontal scrolling in the rail', layout['numsScroll'] <= 0 and not layout['wide'],
            layout)
    c.check(f'{size} {where}: no cell text cut off', not layout['cut'], layout['cut'][:3])
    if where == 'statewide':
        # In a wet spell every county can be in one phase; the summary then says so and there is nothing to list.
        c.check(f'{size} {where}: counties are listed by name', summary.startswith('In every county, ')
                or re.search(r'Phase \d \([A-Z][a-z]+\): \d+ count(y|ies)\n[A-Z]', text_of(page, '#nums')), text_of(page, '#nums')[:300])
    else:
        wrong = [(n, color) for n, color in layout['phases'] if color != rgb(PHASE_COLORS[n])]
        c.check(f'{size} {where}: every counted phase is on its phase color, the others on none',
                0 < len(layout['phases']) <= 5 and not wrong and layout['plain'] == 4, (wrong, len(layout['phases']), layout['plain']))
        spans = [s for s in layout['spans'] if s[0] != 2 or abs(s[1]) > 1]
        c.check(f'{size} {where}: "Not available" rows, if any, span both value cells to the edge', not spans, spans)
    bad = bad_text(page)
    c.check(f'{size} {where}: no NaN, null, undefined or None on screen', not bad, bad)
    text = text_of(page, '#nums')
    c.check(f'{size} {where}: indices "point to" a phase; no place "is in Phase"', 'is in Phase' not in text)


def check_map_and_legend(c, page, size, plan):
    c.check(f'{size}: the Plan indices button is the selected view',
            page.locator('#view-pills [role=radio][aria-checked=true]').inner_text().strip() == 'Plan indices')
    paint = js(page, '''const m = window.droughtMap;
      return m.getLayer("view-plan") ? [m.getLayoutProperty("view-plan", "visibility"),
                                        m.getPaintProperty("view-plan", "fill-opacity"),
                                        m.getPaintProperty("view-plan", "fill-color")] : null;''')
    c.check(f'{size}: the county layer of the view is shown', paint and paint[0] == 'visible' and paint[1] > 0, paint)
    expected = {f: PHASE_COLORS[p] for f, p in plan['fips'].items() if p is not None}
    match = paint[2] if paint else []
    drawn = dict(zip(match[2:-1:2], match[3:-1:2])) if isinstance(match, list) else {}
    c.check(f'{size}: every county is drawn in the color of its phase ({len(expected)} counties)',
            {f: str(v).upper() for f, v in drawn.items()} == expected,
            [f for f in expected if str(drawn.get(f, '')).upper() != expected[f]][:5])
    # Layout 1A (v4 mockup): the legend sits in the narrow story card, so the title has a line of its own and the
    # note goes under it. A phone shows the note too (round 2 audit: the pipeline's words are not hidden), run on
    # after the title as one wrapping line, so there title and note are the first line, joined by " · ".
    lines = text_of(page, '#legend').split('\n')
    head = [lines[0].strip(), lines[1].strip()] if size != 'phone' and len(lines) > 1 \
        else [part.strip() for part in lines[0].split('·', 1)]
    c.check(f'{size}: legend names the plan and the five phases',
            len(head) == 2 and head[0] == 'Drought plan phases'
            and head[1].lstrip('· ') == "Dashboard's reading, not a declaration"
            and all(f'Phase {i} {n}' in lines for i, n in enumerate(LEGEND_NAMES)), lines[:8])
    # The legend's title row: [its text width, its width, the title's height, how far the note reaches past it].
    row = js(page, '''const d = document.querySelector("#legend > div");
      if (!d) return null;
      const [title, note] = d.querySelectorAll("span");
      const right = d.getBoundingClientRect().right;
      return [d.scrollWidth, d.clientWidth, title.getBoundingClientRect().height,
              note && note.offsetParent ? Math.round(note.getBoundingClientRect().right - right) : 0];''')
    c.check(f'{size}: legend title on one line, title and note never cut off',
            row and row[0] <= row[1] and row[2] < 24 and row[3] <= 0, row)


def check_county_click(c, page, size, out):
    open_fresh(page, PLAN)                             # fresh, so an earlier step's page scroll cannot hide the map
    start = camera(page)
    point = screen_point(page, county_center(page, BOONE))
    page.mouse.click(point['x'], point['y'])
    page.mouse.move(2, 2)
    smoke.wait_map_idle(page, 90)
    c.check(f'{size}: a county click selects the county', selected_fips(page) == BOONE)
    c.check(f'{size}: a county click leaves the map where it was', camera(page) == start, (start, camera(page)))
    covered = js(page, smoke.POPUP_OVER.format(*[json.dumps(point)] * 4)) \
        if page.locator('.popup').is_visible() else False
    c.check(f'{size}: the pop-up does not cover the clicked county', not covered, point)
    if page.locator('.popup').is_visible():            # Esc closes a pop-up and keeps the county; with no pop-up
        page.keyboard.press('Escape')                  # open (v4: a county click opens none) Esc goes statewide
        smoke.popup_closed(page)
    smoke.wait_until(page, 'return document.getElementById("nums").innerText.includes("Boone County");', 10,
                     'the Boone County scorecard')
    check_rail(c, page, 'Boone County', 'Drought plan indices, Boone County', size)
    shot_rail(page, f'{out}/plan-{size}-boone-rail.png')
    shot(page, f'{out}/plan-{size}-boone.png', full_page=size == 'phone')


def check_hover(c, page, size, plan):
    """Desktop sizes only: a phone has no pointer to hover with."""
    said = js(page, 'return fetch("data/hover.json").then((r) => r.json());')['plan']
    open_fresh(page, PLAN)
    point = screen_point(page, county_center(page, HOWELL))
    page.mouse.move(point['x'] - 4, point['y'])        # the first move of a visit loads the view's classes
    time.sleep(0.3)
    page.mouse.move(point['x'], point['y'])
    time.sleep(0.3)
    tip = page.locator('.hover-tip')
    tip_text = tip.inner_text() if tip.is_visible() else ''
    c.check(f'{size}: hover names the county and the phase its indices point to',
            tip_text.startswith('Howell County') and f'Phase {plan["fips"][HOWELL]}' in tip_text
            and all(line in tip_text for line in [*said['fips'][HOWELL], said['what']]), tip_text)
    page.mouse.move(2, 2)
    page.get_by_role('radio', name='Drought Monitor').click()
    smoke.wait_map_idle(page, 90)
    # The opening view is fitted to the open area each view leaves (v4), so Howell can sit elsewhere now.
    point = screen_point(page, county_center(page, HOWELL))
    page.mouse.move(point['x'], point['y'])
    time.sleep(0.3)
    tip_text = tip.inner_text() if tip.is_visible() else ''
    c.check(f'{size}: after leaving the view, hover shows the Drought Monitor category again',
            tip_text.startswith('Howell County') and 'indices' not in tip_text and 'drought' in tip_text.lower(),
            tip_text)
    page.mouse.move(2, 2)


def check_keyboard(c, page, size):
    open_at(page, '#topic=Drought&view=dm')
    show_numbers(page, size)
    page.locator('#nums').click()                      # focus off the map canvas, where arrows pan the map
    for _ in range(10):
        if js(page, 'return new URLSearchParams(location.hash.slice(1)).get("view");') == 'plan':
            break
        page.keyboard.press('ArrowRight')
        time.sleep(0.15)
    smoke.wait_map_idle(page, 90)
    c.check(f'{size}: the arrow keys reach the Plan indices view',
            text_of(page, '#view-current') == 'Plan indices' and 'Drought plan indices' in text_of(page, '#nums'))
    open_at(page, '#topic=Drought&view=dm')
    button = page.get_by_role('radio', name='Plan indices')
    button.focus()
    page.keyboard.press('Enter')
    smoke.wait_map_idle(page, 90)
    c.check(f'{size}: the focused Plan indices button opens the view with Enter',
            js(page, 'return new URLSearchParams(location.hash.slice(1)).get("view");') == 'plan')


# True when Missouri (meta.bbox) lies wholly on the map.
WHOLE_STATE_SHOWN = '''
  return fetch("data/meta.json").then((r) => r.json()).then((meta) => {
    const [w, s, e, n] = meta.bbox;
    const map = window.droughtMap;
    const a = map.project([w, n]);
    const b = map.project([e, s]);
    const box = map.getContainer();
    return a.x >= 0 && a.y >= 0 && b.x <= box.clientWidth && b.y <= box.clientHeight;
  });'''


def check_deep_link(c, page, size, out):
    # The opening view of the same map view: each view fits the state into the open area its cards leave (v4).
    open_fresh(page, PLAN)
    home = camera(page)
    open_fresh(page, f'{PLAN}&county={HOWELL}')
    c.check(f'{size}: a shared link opens the view on Howell County', selected_fips(page) == HOWELL
            and 'Drought plan indices, Howell County' in text_of(page, '#nums'))
    # On a phone the county's story card is taller or lower than the state's, by their words, so the state is fitted a
    # little smaller or larger; it still never zooms in to the county and shows the whole state.
    same = camera(page) == home
    fitted = size == 'phone' and js(page, WHOLE_STATE_SHOWN)
    c.check(f'{size}: the shared link opens at the statewide extent', same or fitted, (camera(page), home))
    show_numbers(page, size)
    shot_rail(page, f'{out}/plan-{size}-howell-rail.png')


# The "How does this work?" window, read in the page: for every county in the window's county list, the phase its
# answer gives and, per index row, the index, its value and the outlined trigger range.
EXPLAIN_ALL = '''
  const pick = document.getElementById("plan-explain-county");
  const out = {};
  for (const option of pick.options) {
    pick.value = option.value;
    pick.dispatchEvent(new Event("change"));
    const answer = document.querySelector(".plan-explain .answer");
    const rows = [...document.querySelectorAll(".plan-explain section:not(.judgment) tbody tr")].map((tr) => {
      const match = tr.querySelector("td.match");
      const value = tr.querySelector("td.value");
      return [tr.querySelector("th").firstChild.textContent, value.firstChild.textContent,
              match ? match.querySelector(".range").textContent : null];
    });
    out[option.value] = { phase: answer ? answer.dataset.phase : "missing", rows };
  }
  return out;'''

FOCUS_INSIDE = 'return Boolean(document.activeElement && document.activeElement.closest(".plan-explain"));'

# Visible text in the window with NaN, null, undefined or None.
EXPLAIN_BAD_TEXT = r'''
  const found = [];
  for (const n of document.querySelectorAll(".plan-explain *")) {
    if (n.children.length || !n.offsetParent) continue;
    const t = n.textContent.trim();
    if (/\b(NaN|undefined|null|None)\b/.test(t)) {
      found.push(t);
    }
  }
  return found;'''


def number_in(text):
    """'-1.51' -> -1.51; '17th percentile' -> 17."""
    return float(re.match(r'[-+]?\d+(\.\d+)?', text).group(0))


def range_holds(index, value, rng):
    """True when the outlined Table E1 range holds the index's value: the window's printed ranges agree with the phase
    the pipeline gave the index."""
    if index.startswith('U.S. Drought Monitor'):
        return value in rng.split(' or ')
    v = number_in(value)
    words = rng.split()
    if rng.startswith('Above'):
        return v > float(words[1])
    if rng.startswith('Below'):
        return v < float(words[1])
    if rng.endswith('or lower'):
        return v <= float(words[0])
    low, high = sorted([float(words[0]), float(words[2])])
    return low <= v <= high


def current_view(page):
    return js(page, 'return new URLSearchParams(location.hash.slice(1)).get("view");')


def open_explain(page):
    page.get_by_role('button', name='How does this work?').click()
    smoke.wait_until(page, 'const d = document.querySelector(".plan-explain"); return Boolean(d && d.open);', 10,
                     'the How does this work window')


def close_explain(page):
    page.keyboard.press('Escape')
    smoke.wait_until(page, 'return !document.querySelector(".plan-explain").open;', 5, 'the window to close')


def check_explain_open(c, page, size, plan, out):
    """Statewide: the button, the window's name and focus, the three steps with Howell's numbers, the wording."""
    open_fresh(page, PLAN)
    how = page.get_by_role('button', name='How does this work?')
    c.check(f'{size}: "How does this work?" is shown on Plan indices', how.count() == 1 and how.is_visible())
    where = js(page, '''const b = document.querySelector(".plan-how");
      return b.closest("#story-actions") ? "story-actions" : b.closest(".plan-how-wrap") ? "fallback" : "elsewhere";''')
    c.check(f'{size}: the button is in #story-actions (or the stand-in corner while the page has no slot)',
            where in ('story-actions', 'fallback'), where)
    open_explain(page)
    title = js(page, '''const d = document.querySelector(".plan-explain");
      const t = document.getElementById(d.getAttribute("aria-labelledby")); return t ? t.textContent : null;''')
    c.check(f'{size}: the window is named by its heading (aria-labelledby)',
            title == "How the map picks a county's color", title)
    c.check(f'{size}: focus moves into the window', js(page, FOCUS_INSIDE))
    text = text_of(page, '.plan-explain')
    steps = [line for line in text.split('\n') if line[:3] in ('1. ', '2. ', '3. ')]
    c.check(f'{size}: three steps', len(steps) == 3, steps)
    c.check(f'{size}: statewide, the window shows Howell County as the example',
            js(page, 'return document.getElementById("plan-explain-county").value;') == HOWELL
            and 'Howell County is shown as an example' in text)
    howell = js(page, 'return document.querySelector(".plan-explain .answer").innerText;')
    c.check(f'{size}: Howell lines up its phases and points to its map phase, Phase {plan["fips"][HOWELL]}',
            'Middle of ' in howell and f'Points to Phase {plan["fips"][HOWELL]}' in howell, howell)
    for words in ("The phase on this map is this dashboard's judgment, not a State declaration", 'It gives no formula',
                  'represents the lack of drought conditions', 'may declare a phase on any one index',
                  'takes the middle phase', 'used in concert with each other', 'does not mandate a declaration',
                  'What it can miss', 'Table E1', "this dashboard's choice", 'any single index',
                  'State officials declare drought phases', 'An index with no value is skipped'):
        c.check(f'{size}: the window says "{words}"', words in text)
    c.check(f'{size}: the judgment comes before the steps', 0 < text.index('judgment') < text.index('1. Match'))
    check_rules(c, page, size, plan)
    check_nothing_cut(c, page, size)
    c.check(f'{size}: the window never says a county "is in Phase"', 'is in Phase' not in text)
    shot(page, f'{out}/plan-{size}-explain-howell.png')
    page.locator('.plan-explain summary').click()
    more = text_of(page, '.plan-explain details')
    c.check(f'{size}: the plan\'s rules and the dashboard\'s choices are listed apart',
            'From the 2023 state drought plan' in more and 'Chosen for this dashboard' in more
            and 'The middle phase' in more and 'is skipped' in more and 'not counted' in more, more[:200])
    bad = js(page, EXPLAIN_BAD_TEXT)
    c.check(f'{size}: no NaN, null, undefined or None in the window', not bad, bad)


def check_nothing_cut(c, page, size):
    """Every index's value, its matching trigger and every mark in the line of phases is inside the window: a phone
    shows each index's own phase only, so the one that disagrees most is never off the screen."""
    out = js(page, '''const body = document.querySelector(".plan-explain-body");
      const right = body.getBoundingClientRect().right;
      const parts = [...body.querySelectorAll(".lookup td.value, .lookup td.match, .line li, .bracket")];
      return { parts: parts.length, cut: parts.filter((n) => !n.offsetParent || n.getBoundingClientRect().right > right)
        .map((n) => n.textContent), sideways: body.scrollWidth - body.clientWidth };''')
    c.check(f'{size}: every value, matching trigger and mark is inside the window', out['parts'] and not out['cut']
            and out['sideways'] <= 0, out)


def check_rules(c, page, size, plan):
    """The table of what the choice changes: the counts of the data file, the middle row those of the map, and nothing
    to scroll sideways for."""
    rows = js(page, '''return [...document.querySelectorAll(".plan-explain .rules tbody tr")]
      .map((tr) => [...tr.querySelectorAll("td")].map((td) => td.textContent.trim()));''')
    rules = js(page, 'return fetch("data/dock/plan.json").then((r) => r.json());')['statewide']['rules']
    counts = [[int(n) for n in row[:5]] for row in rows]
    c.check(f'{size}: the window counts the counties in each phase under the three rules',
            counts == [rules['highest'], rules['middle'], rules['lowest']], counts)
    colors = list(plan['fips'].values())
    c.check(f'{size}: its middle row is the map\'s', len(counts) == 3 and counts[1] == [colors.count(p) for p in range(5)]
            and rows[1][5] == f'Phase {plan["fips"][HOWELL]}', rows)
    fit = js(page, '''const t = document.querySelector(".plan-explain .rules").getBoundingClientRect();
      const b = document.querySelector(".plan-explain .judgment").getBoundingClientRect(); return [t.right, b.right];''')
    c.check(f'{size}: that table fits the window', fit[0] <= fit[1], fit)


def check_explain_all(c, page, size, plan):
    """With the window open: every county's phase in the window is its color on the map, and every outlined range
    holds the value next to it."""
    every = js(page, EXPLAIN_ALL)
    expected = {f: '' if p is None else str(p) for f, p in plan['fips'].items()}
    wrong = [(f, every.get(f, {}).get('phase'), expected[f]) for f in expected
             if every.get(f, {}).get('phase') != expected[f]]
    c.check(f'{size}: for all {len(expected)} counties the window\'s phase is the phase on the map',
            len(expected) == 115 and len(every) == 115 and not wrong, wrong[:5])
    off = [(f, r) for f, v in every.items() for r in v['rows'] if r[2] is not None and not range_holds(*r)]
    c.check(f'{size}: every outlined trigger range holds the county\'s value', not off, off[:5])


def check_explain_keys(c, page, size):
    """Tab stays in the window; Esc closes it, gives focus back to the button and keeps the page as it was."""
    page.locator('.plan-explain select').focus()
    inside = True
    for _ in range(12):
        page.keyboard.press('Tab')
        inside = inside and js(page, FOCUS_INSIDE)
    page.locator('.plan-explain select').focus()
    page.keyboard.press('Shift+Tab')
    inside = inside and js(page, FOCUS_INSIDE)
    c.check(f'{size}: Tab and Shift+Tab stay in the window', inside)
    if size == 'phone':
        fit = js(page, '''const r = document.querySelector(".plan-explain").getBoundingClientRect();
          return [r.left, r.right, innerWidth, document.documentElement.scrollWidth];''')
        c.check(f'{size}: the window fits the screen width', fit[0] >= 0 and fit[1] <= fit[2] and fit[3] <= fit[2], fit)
    close_explain(page)
    c.check(f'{size}: Esc closes the window and focus returns to the button',
            js(page, 'return document.activeElement === document.querySelector(".plan-how");'))
    c.check(f'{size}: Esc in the window leaves the page statewide on Plan indices',
            selected_fips(page) == '29000' and current_view(page) == 'plan', (selected_fips(page), current_view(page)))


def check_explain_county(c, page, size, plan, out):
    """A picked county: the window opens on it, Esc keeps it picked; another view hides the button."""
    open_fresh(page, f'{PLAN}&county={BOONE}')
    open_explain(page)
    boone = js(page, 'return [document.getElementById("plan-explain-county").value, '
                     'document.querySelector(".plan-explain .answer").dataset.phase, '
                     'Boolean(document.querySelector(".plan-explain .example"))];')
    phase = '' if plan['fips'][BOONE] is None else str(plan['fips'][BOONE])
    c.check(f'{size}: with Boone County picked, the window opens on Boone with its map phase',
            boone == [BOONE, phase, False], boone)
    shot(page, f'{out}/plan-{size}-explain-boone.png')
    close_explain(page)
    c.check(f'{size}: Esc closes the window and Boone County stays picked', selected_fips(page) == BOONE)
    page.get_by_role('radio', name='Drought Monitor').click()
    smoke.wait_map_idle(page, 90)
    c.check(f'{size}: the button is hidden on other views', not page.locator('.plan-how').is_visible())


def check_explain(c, page, size, plan, out):
    check_explain_open(c, page, size, plan, out)
    check_explain_all(c, page, size, plan)
    check_explain_keys(c, page, size)
    check_explain_county(c, page, size, plan, out)


smoke_base = ''


def main():
    global smoke_base
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--base', required=True, help='address of the served site, e.g. http://127.0.0.1:8821/')
    parser.add_argument('--out', required=True, help='folder for the screenshots')
    args = parser.parse_args()
    smoke_base = args.base if args.base.endswith('/') else args.base + '/'
    os.makedirs(args.out, exist_ok=True)
    started = time.time()
    c = Checks()
    errors = []
    with sync_playwright() as playwright:
        browser = smoke.launch(playwright)
        for size, viewport in SIZES:
            page = smoke.new_page(browser, viewport, errors)
            steps = [
                lambda: open_at(page, PLAN),
                lambda: check_map_and_legend(c, page, size, plan_file(page)),
                lambda: check_rail(c, page, 'statewide', 'Drought plan indices across Missouri', size),
                lambda: shot_rail(page, f'{args.out}/plan-{size}-statewide-rail.png'),
                lambda: shot(page, f'{args.out}/plan-{size}-statewide.png', full_page=size == 'phone'),
                lambda: check_county_click(c, page, size, args.out),
                lambda: check_keyboard(c, page, size),
                lambda: check_deep_link(c, page, size, args.out),
                lambda: check_explain(c, page, size, plan_file(page), args.out),
            ]
            if size != 'phone':
                steps.append(lambda: check_hover(c, page, size, plan_file(page)))
            for step in steps:
                try:
                    step()
                except Exception as error:  # a step that crashes counts as a failure; the others still run
                    c.check(f'{size}: step ran without crashing ({error.__class__.__name__})', False, str(error)[:300])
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
