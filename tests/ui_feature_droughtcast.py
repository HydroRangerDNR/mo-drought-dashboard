"""Browser test of the River DroughtCast feature (site/js/features/droughtcast.js) on the real data of the last run.

It checks the Streams view "Drought forecast": the week slider at the bottom center of the map (mouse, keyboard and
touch), the recolored streamgages and their hover line for each week, the week kept in the page link (a link with a
week opens that week, other parameters stay), the card "Streamflow drought forecast, next 13 weeks" in the pop-ups of
the view's points and of forecast streamgages in "Streamflow vs normal" (and no card for a gage without a forecast),
the bottom chart (js/dock/dcast.js: its box is the map's week, dragged or clicked; its dots name and open streamgages),
reduced motion, and Zack's rules: clicks never move the map, hovering names the point, the pop-up never covers what
was clicked; at 1400 x 875, 1280 x 800 and 390 x 844, with no console errors and no NaN/null/undefined text.

Usage (from the repository root, with the site served locally):
    python3 -m http.server 8823 --directory site &
    python3 tests/ui_feature_droughtcast.py --base http://127.0.0.1:8823/ --out /tmp/dcast-shots

Exit code 0 when every check passes, 1 otherwise.
"""
import argparse
import json
import os
import sys
import time

from playwright.sync_api import sync_playwright

import ui_smoke as u

VIEW = 'dcast'
LAPTOP = {'width': 1280, 'height': 800}

# The colors the point layer holds now: {site_no: color}.
POINT_COLORS = '''const m = window.droughtMap; const out = {};
  m.querySourceFeatures("view-dcast").forEach((f) => { out[f.properties.id] = f.properties.color; }); return out;'''
POINT_XY = '''const m = window.droughtMap; const f = m.querySourceFeatures("view-dcast").find((x) => x.properties.id === {});
  if (!f) return null; const p = m.project(f.geometry.coordinates); const r = m.getCanvas().getBoundingClientRect();
  return {{ x: p.x + r.left, y: p.y + r.top }};'''
TIP = 'const t = document.querySelector(".hover-tip"); return t && !t.hidden ? t.innerText : "";'
DETAIL = 'const d = document.querySelector(".popup .dcast-detail"); return d ? d.innerText : "";'
WEEK_PARAM = 'return new URLSearchParams(location.hash.slice(1)).get("week");'


def slow_ok(page):
    """Playwright's own waits (navigation, screenshots) get 90 s: a busy test machine can take longer than 30 s."""
    page.set_default_timeout(90000)
    return page


def load_forecast(page):
    return u.js(page, 'return fetch("data/dcast/sites.json").then((r) => r.json());')


def expected_colors(forecast, week):
    classes = forecast['classes']
    return {site_no: (classes[s['cls'][week - 1]]['color'] if s['cls'][week - 1] else forecast['missing_color'])
            for site_no, s in forecast['sites'].items()}


def open_site(page, base, hash_=''):
    """ui_smoke's open_site with longer waits: a new browser window on a busy test machine can take over 40 s to load
    the page's data the first time."""
    page.goto(base + hash_)
    u.wait_until(page, 'return document.documentElement.dataset.ready === "true";', 120, 'the page to start')
    u.wait_map_idle(page, 120)


def open_fresh(page, base, hash_):
    """Loads the page anew from a link, as a shared link opens (not a change of the address in the open page)."""
    page.goto('about:blank')
    open_site(page, base, hash_)


def open_view(page, base, extra='', fresh=False):
    """Opens the forecast view; fresh=True loads the page anew from that link."""
    if fresh:
        open_fresh(page, base, f'#topic=Streams&view={VIEW}{extra}')
    else:
        open_site(page, base, f'#topic=Streams&view={VIEW}{extra}')
    u.wait_until(page, 'return (document.documentElement.dataset.features || "").includes("droughtcast");', 20,
                 'the droughtcast module')
    u.wait_until(page, 'return window.droughtMap.querySourceFeatures("view-dcast").length > 0;', 20, 'the points')
    u.wait_map_idle(page)


def slider_label(page):
    return u.js(page, 'const l = document.querySelector(".dcast-week-label"); return l ? l.textContent : "";')


def slider_shown(page):
    return u.js(page, 'const s = document.querySelector(".dcast-week"); return !!s && !s.hidden && s.offsetParent !== null;')


def colors_match(page, forecast, week):
    u.wait_until(page, f'const want = {json.dumps(expected_colors(forecast, week))}; const now = (() => {{ {POINT_COLORS} }})();'
                       ' return Object.keys(want).every((k) => now[k] === undefined || now[k] === want[k]);', 5,
                 f'week {week} colors')
    now = u.js(page, POINT_COLORS)
    want = expected_colors(forecast, week)
    return bool(now) and all(now[k] == want[k] for k in now)


def reachable(page, source, key, order, apart=14):
    """The first site number of `order` that a click on the map reaches: its symbol is not under a card, a button or the
    edge, and no other symbol of the source is within `apart` px. The files list the sites in another order from day to
    day, so a test that took the first one could land on one it cannot click (Jan 1, 2027)."""
    u.wait_until(page, f'return window.droughtMap.querySourceFeatures("{source}").length > 0;', 20, source)
    found = u.js(page, f'''const m = window.droughtMap; const r = m.getCanvas().getBoundingClientRect(); const at = new Map();
      m.querySourceFeatures("{source}").forEach((f) => {{ const p = m.project(f.geometry.coordinates);
        at.set(f.properties.{key}, [p.x + r.left, p.y + r.top]); }});
      return {json.dumps(order)}.find((id) => at.has(id) && document.elementFromPoint(...at.get(id)) === m.getCanvas()
        && [...at].every(([other, q]) => other === id || Math.hypot(q[0] - at.get(id)[0], q[1] - at.get(id)[1]) > {apart})) || null;''')
    assert found, f'no site of {source} can be clicked'
    return found


def drought_first(forecast):
    """The forecast streamgages, those in severe or extreme drought in week 1 first (their cards have a drought dot and a
    range), then those in moderate drought."""
    rank = {'extreme': 0, 'severe': 0, 'moderate': 1}
    return sorted(forecast['sites'], key=lambda n: (rank.get(forecast['sites'][n]['cls'][0], 2), forecast['sites'][n]['lo'][0] is None))


def drought_site(page, forecast):
    """A forecast streamgage to click in the forecast view."""
    return reachable(page, 'view-dcast', 'id', drought_first(forecast))


def site_in_the_open(page, forecast):
    """A streamgage a finger can reach on the phone's map, with no other one near it."""
    return reachable(page, 'view-dcast', 'id', drought_first(forecast), apart=24)


def rects_overlap(a, b):
    return not (a['right'] <= b['left'] or b['right'] <= a['left'] or a['bottom'] <= b['top'] or b['bottom'] <= a['top'])


def box(page, selector):
    return u.js(page, f'''const e = document.querySelector({json.dumps(selector)}); if (!e) return null;
                         const r = e.getBoundingClientRect();
                         return {{ left: r.left, right: r.right, top: r.top, bottom: r.bottom, width: r.width }};''')


# ---------------------------------------------------------------------------------------------- steps
def test_view_and_slider(c, page, base, out, forecast, size_name):
    open_view(page, base)
    c.check(f'{size_name}: the Streams topic has the "Drought forecast" button',
            page.locator(f'#view-pills .pill[data-key="{VIEW}"]').count() == 1)
    drawn = u.rendered_count(page, [f'view-{VIEW}'])
    c.check(f'{size_name}: every forecast streamgage is drawn', drawn == len(forecast['sites']),
            f'{drawn} of {len(forecast["sites"])}')
    c.check(f'{size_name}: the week slider shows in this view', slider_shown(page))
    first = forecast['weeks'][0]
    c.check(f'{size_name}: the slider opens on week 1 ("{first["slider_label"]}")', slider_label(page) == first['slider_label'],
            slider_label(page))
    c.check(f'{size_name}: the page link carries week=1', u.js(page, WEEK_PARAM) == '1', u.current_hash(page))
    c.check(f'{size_name}: points have the week 1 colors', colors_match(page, forecast, 1))
    # Layout 1A (Dec 30): the map runs under the floating cards, so "the map" here is its open area between them.
    slider, mapbox = box(page, '.dcast-week'), box(page, '#map-open')
    if size_name != 'phone':
        middle = (slider['left'] + slider['right']) / 2
        c.check(f'{size_name}: the slider sits at the bottom center of the open map',
                abs(middle - (mapbox['left'] + mapbox['right']) / 2) < 2 and mapbox['bottom'] - slider['bottom'] < 60,
                (slider, mapbox))
    for other in ('.ui-zoom', '.scale-bar', '.attribution'):
        other_box = box(page, other)
        c.check(f'{size_name}: the slider does not cover {other}', not other_box or not rects_overlap(slider, other_box),
                (slider, other_box))
    c.check(f'{size_name}: the slider label is shown in full',
            u.js(page, 'const l = document.querySelector(".dcast-week-label"); return l.scrollWidth <= l.clientWidth + 1;'))
    page.screenshot(path=f'{out}/dcast-{size_name}-week1.png')


def test_keyboard_slider(c, page, base, out, forecast):
    open_view(page, base)
    start = u.camera(page)
    reached = False
    page.locator('body').click(position={'x': 5, 'y': 300})
    for _ in range(80):
        page.keyboard.press('Tab')
        if u.js(page, 'return document.activeElement && document.activeElement.classList.contains("dcast-week-range");'):
            reached = True
            break
    c.check('keyboard: Tab reaches the week slider', reached)
    if not reached:
        page.focus('.dcast-week-range')
    for _ in range(7):
        page.keyboard.press('ArrowRight')
    week8 = forecast['weeks'][7]
    c.check('keyboard: Right arrow moves the slider a week at a time (week 8)', slider_label(page) == week8['slider_label'],
            slider_label(page))
    c.check('keyboard: the arrows move the slider, not the map view', 'view=dcast' in u.current_hash(page))
    c.check('keyboard: the link follows the slider (week=8)', u.js(page, WEEK_PARAM) == '8')
    c.check('keyboard: the slider tells screen readers the week',
            u.js(page, 'return document.querySelector(".dcast-week-range").getAttribute("aria-valuetext");')
            == week8['slider_text'])
    c.check('week 8: points have the week 8 colors', colors_match(page, forecast, 8))
    page.keyboard.press('End')
    c.check('keyboard: End goes to week 13', u.js(page, WEEK_PARAM) == '13' and colors_match(page, forecast, 13))
    page.keyboard.press('Home')
    c.check('keyboard: Home goes back to week 1', u.js(page, WEEK_PARAM) == '1')
    c.check('the slider never moves the map', u.camera(page) == start)

    # hover: the name and the slider week's forecast
    page.locator('.dcast-week-range').fill('8')
    site_no = drought_site(page, forecast)
    p = u.js(page, POINT_XY.format(json.dumps(site_no)))
    page.mouse.move(p['x'] + 1, p['y'] + 1)
    time.sleep(0.4)
    tip = u.js(page, TIP)
    site = forecast['sites'][site_no]
    c.check('hover: a point shows its name and the forecast of the slider week',
            tip.startswith(site['name']) and site['week_lines'][7][0] in tip, repr(tip))
    page.mouse.move(5, 5)
    page.screenshot(path=f'{out}/dcast-desktop-week8.png')


def test_links(c, page, base, forecast):
    open_view(page, base, '&county=29019&week=5', fresh=True)
    c.check('link: a link with week=5 opens week 5', slider_label(page) == forecast['weeks'][4]['slider_label']
            and colors_match(page, forecast, 5), slider_label(page))
    params = u.js(page, 'return Object.fromEntries(new URLSearchParams(location.hash.slice(1)));')
    c.check('link: the other parameters stay (topic, view, county)',
            params.get('topic') == 'Streams' and params.get('view') == VIEW and params.get('county') == '29019'
            and params.get('week') == '5', params)
    page.click('#view-pills .pill[data-key="flow"]')
    u.wait_map_idle(page)
    c.check('link: another view drops the week and hides the slider',
            u.js(page, WEEK_PARAM) is None and not slider_shown(page), u.current_hash(page))
    page.go_back()
    u.wait_until(page, f'return location.hash.includes("view={VIEW}");', 10, 'Back')
    u.wait_map_idle(page)
    c.check('link: Back returns to the forecast view at week 5', slider_label(page) == forecast['weeks'][4]['slider_label']
            and u.js(page, WEEK_PARAM) == '5', (slider_label(page), u.current_hash(page)))
    open_view(page, base, '&week=99', fresh=True)
    c.check('link: a week that does not exist opens week 1', u.js(page, WEEK_PARAM) == '1'
            and slider_label(page) == forecast['weeks'][0]['slider_label'], (u.current_hash(page), slider_label(page)))
    page.locator('.dcast-week-range').fill('6')
    js_hash = u.current_hash(page).replace('week=6', 'week=0')
    u.js(page, f'location.hash = {json.dumps(js_hash)};')
    time.sleep(0.3)
    c.check('link: a week edited by hand to one that does not exist is put back (week=6)',
            u.js(page, WEEK_PARAM) == '6' and slider_label(page) == forecast['weeks'][5]['slider_label'],
            u.current_hash(page))
    open_fresh(page, base, '#topic=Rain&view=p30&week=3')
    u.wait_until(page, 'return (document.documentElement.dataset.features || "").includes("droughtcast");', 20, 'module')
    c.check('link: a week in a link to another view is dropped', u.js(page, WEEK_PARAM) is None, u.current_hash(page))
    u.js(page, f'location.hash = "#topic=Streams&view={VIEW}";')
    u.wait_until(page, 'const s = document.querySelector(".dcast-week"); return !!s && !s.hidden;', 20, 'the slider')
    c.check('link: the forecast view opened after it starts on week 1', slider_label(page) == forecast['weeks'][0]['slider_label'],
            slider_label(page))


def check_card(c, page, forecast, site, where, picked_week):
    u.draw_all_cards(page)
    title = u.js(page, '''return [...document.querySelectorAll(".popup .hydro-card .hydro-title")].map((t) => t.textContent);''')
    c.check(f'{where}: the pop-up has the card "{forecast["card_title"]}"', forecast['card_title'] in title, title)
    facts = u.js(page, '''const svg = document.querySelector(".popup .dcast-chart"); if (!svg) return null;
      return { dots: svg.querySelectorAll("circle").length, ranges: svg.querySelectorAll("line").length,
               bands: svg.querySelectorAll("rect:not(.dcast-hit)").length - 1, hits: svg.querySelectorAll(".dcast-hit").length,
               key: [...document.querySelectorAll(".popup .dcast-chart")].length &&
                    [...svg.closest(".hydro-card").querySelectorAll(".hydro-key-item")].map((k) => k.textContent) };''')
    weeks = len(forecast['weeks'])
    with_range = sum(1 for lo, hi in zip(site['lo'], site['hi']) if lo is not None and hi is not None)
    c.check(f'{where}: the card draws 4 category bands, {weeks} dots and {with_range} ranges',
            facts and facts['bands'] == 4 and facts['dots'] == weeks and facts['ranges'] == with_range
            and facts['hits'] == weeks, facts)
    c.check(f'{where}: the card key names the categories and the 90% range',
            facts and facts['key'] == [k['text'] for k in forecast['card_key']], facts and facts['key'])
    detail = u.js(page, DETAIL)
    c.check(f'{where}: the card opens on the slider week ({picked_week})',
            detail.split('\n')[0] == site['week_lines'][picked_week - 1][0], repr(detail))


def test_point_popup(c, page, base, out, forecast):
    open_view(page, base, '&week=2')
    start = u.camera(page)
    site_no = drought_site(page, forecast)
    site = forecast['sites'][site_no]
    p = u.js(page, POINT_XY.format(json.dumps(site_no)))
    page.mouse.click(p['x'], p['y'])
    u.wait_until(page, 'return !!document.querySelector(".popup-title");', 10, 'the pop-up')
    page.mouse.move(5, 870)
    c.check('point pop-up: titled with the streamgage name', u.text_of(page, '.popup-title') == site['name'],
            u.text_of(page, '.popup-title'))
    body = u.text_of(page, '.popup')
    c.check('point pop-up: issued and observed lines', forecast['issued_line'] in body and site['observed_line'] in body,
            body[:300])
    check_card(c, page, forecast, site, 'point pop-up', 2)
    c.check('point pop-up: does not cover the clicked point', not u.js(page, u.POPUP_OVER.format(*[json.dumps(p)] * 4)), p)
    c.check('point pop-up: the click did not move the map', u.camera(page) == start)

    # pointing at a week in the chart shows its words
    page.locator('.popup .dcast-hit').nth(5).hover()
    c.check('card: pointing at week 6 shows its lines', u.js(page, DETAIL).split('\n')[0] == site['week_lines'][5][0],
            u.js(page, DETAIL))
    # keyboard on the chart
    page.focus('.popup .dcast-chart')
    page.keyboard.press('ArrowRight')
    c.check('card: Right arrow on the chart picks the next week (7), and the map view stays',
            u.js(page, DETAIL).split('\n')[0] == site['week_lines'][6][0] and 'view=dcast' in u.current_hash(page),
            u.js(page, DETAIL))
    page.keyboard.press('End')
    c.check('card: End picks week 13; the chart is a labeled slider for screen readers',
            u.js(page, '''const s = document.querySelector(".popup .dcast-chart");
                          return s.getAttribute("role") === "slider" && s.getAttribute("aria-valuenow") === "13"
                            && s.getAttribute("aria-valuetext").startsWith("Forecast for ");'''))
    # the open card follows the map slider
    page.locator('.dcast-week-range').fill('4')
    c.check('card: moving the map slider moves the open card to that week',
            u.js(page, DETAIL).split('\n')[0] == site['week_lines'][3][0], u.js(page, DETAIL))
    c.check('point pop-up: no NaN, null or undefined text', not u.bad_text(page), u.bad_text(page))
    page.screenshot(path=f'{out}/dcast-desktop-point-popup.png')
    page.keyboard.press('Escape')
    u.popup_closed(page)


def test_gage_popups(c, page, base, out, forecast):
    gages = u.js(page, 'return fetch("data/gages.geojson").then((r) => r.json()).then((d) => d.features.map((f) => f.properties.site_no));')
    open_site(page, base, '#topic=Streams&view=flow')
    u.wait_until(page, 'return (document.documentElement.dataset.features || "").includes("droughtcast");', 20, 'module')
    start = u.camera(page)
    with_forecast = reachable(page, 'gages', 'site_no', drought_first(forecast))
    without = reachable(page, 'gages', 'site_no', [g for g in gages if g not in forecast['sites']])
    u.open_site_popup(page, 'gages', with_forecast)
    site = forecast['sites'][with_forecast]
    check_card(c, page, forecast, site, 'gage pop-up (Streamflow vs normal), opens on week 1 outside the view', 1)
    card_text = u.js(page, '''const svg = document.querySelector(".popup .dcast-chart");
                              return svg ? svg.closest(".hydro-card").innerText : "";''')
    c.check('gage pop-up: the card says when it was issued and what was observed',
            forecast['issued_line'] in card_text and site['observed_line'] in card_text, card_text[:300])
    c.check('gage pop-up: the forecast card comes after the hydrographs',
            u.js(page, '''const cards = [...document.querySelectorAll(".popup .hydro-card")];
                          return cards.length > 1 && cards[cards.length - 1].querySelector(".dcast-chart") !== null;'''))
    c.check('gage pop-up: no NaN, null or undefined text', not u.bad_text(page), u.bad_text(page))
    u.scroll_to_card(page, forecast['card_title'])
    page.screenshot(path=f'{out}/dcast-desktop-gage-popup.png')
    page.keyboard.press('Escape')
    u.popup_closed(page)
    u.open_site_popup(page, 'gages', without)
    u.draw_all_cards(page)
    c.check('gage pop-up: a gage without a USGS forecast gets no forecast card',
            u.js(page, 'return document.querySelectorAll(".popup .dcast-chart").length;') == 0)
    c.check('gage pop-ups: clicks did not move the map', u.camera(page) == start)
    page.keyboard.press('Escape')
    u.popup_closed(page)


# Where one streamgage's dot of a week is on the page (dataset 1 holds every week's dots, the observed day first).
CHART_DOT = '''const c = window.Chart.getChart(document.getElementById("chart")); if (!c) return null;
  const i = c.data.datasets[1].data.findIndex((d) => d.id === {0} && d.w === {1}); if (i < 0) return null;
  const e = c.getDatasetMeta(1).data[i]; const r = c.canvas.getBoundingClientRect();
  return {{ x: r.left + e.x, y: r.top + e.y, top: r.top + c.chartArea.top }};'''
DOCK_TIP = 'const t = document.querySelector(".dock-tip"); return t && !t.hidden ? t.innerText : "";'
POPUP_TITLE = 'const t = document.querySelector(".popup-title"); return t ? t.textContent : "";'


def week_box(page):
    """Whether the week box's grip is painted: the dark bar above the plot, at the week on the map."""
    return u.js(page, '''const c = window.Chart.getChart(document.getElementById("chart")); const week = Number(document.querySelector(".dcast-week-range").value);
      const k = c.currentDevicePixelRatio; const at = [c.scales.x.getPixelForValue(week) * k, (c.chartArea.top - 8) * k];
      const [r, g, b, a] = c.ctx.getImageData(Math.round(at[0]), Math.round(at[1]), 1, 1).data; return a > 200 && r + g + b < 200;''')


def test_chart(c, page, base, out, forecast):
    # The chart's week box needs the slider, which the feature module makes. Holding the list of feature modules back
    # makes the chart draw first, as on a slow connection.
    page.route('**/js/features/index.js', lambda route: (time.sleep(3), route.continue_()))
    open_view(page, base, fresh=True)
    page.unroute('**/js/features/index.js')
    u.wait_until(page, 'return !document.querySelector(".dcast-week").hidden;', 10, 'the slider')
    c.check('chart: it can be dragged as soon as the week slider is there',
            u.js(page, 'return document.getElementById("chart").classList.contains("scrubbable");'))
    start = u.camera(page)
    site_no = drought_site(page, forecast)
    site = forecast['sites'][site_no]
    dot = lambda week: u.js(page, CHART_DOT.format(json.dumps(site_no), week))
    if not c.check('chart: every forecast streamgage has a dot in the bottom chart', dot(8)):
        return
    p = dot(8)
    page.mouse.move(p['x'], p['y'])
    page.wait_for_timeout(300)
    tip = u.js(page, DOCK_TIP)
    c.check('chart: pointing at a dot names the streamgage and gives that week\'s forecast',
            tip.startswith(site['name']) and site['week_lines'][7][0] in tip, repr(tip))
    c.check('chart: pointing at a dot lights up the streamgage on the map',
            u.js(page, f'return (window.droughtMap.getFeatureState({{ source: "view-dcast", id: "{site_no}" }}).grow || 0) > 0;'))
    page.screenshot(path=f'{out}/dcast-desktop-chart-hover.png')
    page.mouse.click(p['x'], p['top'] + 6)
    c.check('chart: a click above the dots shows that week on the map and opens nothing',
            u.js(page, WEEK_PARAM) == '8' and colors_match(page, forecast, 8) and not u.js(page, POPUP_TITLE),
            (u.current_hash(page), u.js(page, POPUP_TITLE)))
    a, b = dot(8), dot(11)
    page.mouse.move(a['x'], a['y'])
    page.mouse.down()
    page.mouse.move((a['x'] + b['x']) / 2, a['y'], steps=4)
    page.mouse.move(b['x'], b['y'], steps=4)
    page.mouse.up()
    page.wait_for_timeout(300)
    c.check('chart: dragging moves the map to the week under the pointer, and the drag opens no streamgage',
            u.js(page, WEEK_PARAM) == '11' and slider_label(page) == forecast['weeks'][10]['slider_label']
            and not u.js(page, POPUP_TITLE), (u.current_hash(page), u.js(page, POPUP_TITLE)))
    p = dot(3)
    page.mouse.click(p['x'], p['y'])
    u.wait_until(page, 'return !!document.querySelector(".popup-title");', 10, 'the pop-up')
    c.check('chart: a click on a dot shows its week and opens its streamgage on the map',
            u.js(page, WEEK_PARAM) == '3' and u.js(page, POPUP_TITLE) == site['name'], u.js(page, POPUP_TITLE))
    c.check('chart: none of it moved the map', u.camera(page) == start)
    page.keyboard.press('Escape')
    u.popup_closed(page)
    # The week box is in every chart as soon as it is drawn, also while the pointer rests: a county's, and after Back.
    county = '29145' if site['fips'] != '29145' else '29097'
    pick = f'''const p = new URLSearchParams(location.hash.slice(1)); p.set("county", "{county}"); location.hash = p;'''
    for where, go in (('a newly picked county', lambda: u.js(page, pick)), ('Back', page.go_back)):
        before = u.text_of(page, '#chart-title')
        go()
        u.wait_until(page, f'return document.getElementById("chart-title").textContent.trim() !== {json.dumps(before.strip())};', 10, where)
        page.wait_for_timeout(500)
        c.check(f'chart: the week box is there after {where}, without the pointer moving', week_box(page))


def test_laptop(c, browser, base, out, forecast, errors):
    page = slow_ok(u.new_page(browser, LAPTOP, errors))
    u.route_live(page)
    test_view_and_slider(c, page, base, out, forecast, 'laptop 1280x800')
    page.context.close()


def test_phone(c, browser, base, out, forecast, errors):
    page = slow_ok(u.new_page(browser, u.PHONE, errors, has_touch=True, is_mobile=True))
    u.route_live(page)
    test_view_and_slider(c, page, base, out, forecast, 'phone')
    rng = box(page, '.dcast-week-range')
    page.touchscreen.tap(rng['left'] + rng['width'] * 0.97, (rng['top'] + rng['bottom']) / 2)
    time.sleep(0.3)
    week = u.js(page, WEEK_PARAM)
    c.check('phone: tapping the slider track picks a week (near the end)', week is not None and int(week) >= 11, week)
    c.check('phone: the slider is tall enough to drag with a finger (28 px or more)', rng and
            u.js(page, 'return document.querySelector(".dcast-week-range").getBoundingClientRect().height;') >= 28)
    # A tap on the chart: the map shows that week, and the week's totals stay on screen (js/dock/render.js keeps a
    # tap's tooltip until the next tap elsewhere).
    dot = u.js(page, CHART_DOT.format(json.dumps(drought_site(page, forecast)), 8))
    page.touchscreen.tap(dot['x'], dot['y'])
    page.wait_for_timeout(1200)
    tip = u.js(page, DOCK_TIP)
    dry = sum(s['cls'][7] in ('extreme', 'severe', 'moderate') for s in forecast['sites'].values())
    c.check('phone: a tap on the chart shows that week on the map and keeps its totals on screen',
            u.js(page, WEEK_PARAM) == '8' and tip.startswith(forecast['weeks'][7]['label']) and f'{dry} of ' in tip,
            (u.js(page, WEEK_PARAM), tip))
    page.screenshot(path=f'{out}/dcast-phone-chart-tap.png')
    site_no = site_in_the_open(page, forecast)
    p = u.js(page, POINT_XY.format(json.dumps(site_no)))
    page.touchscreen.tap(p['x'], p['y'])
    u.wait_until(page, 'return !!document.querySelector(".popup-title");', 10, 'the pop-up')
    u.draw_all_cards(page)
    c.check('phone: the point pop-up has the forecast card', u.js(page, 'return !!document.querySelector(".popup .dcast-chart");'))
    # On a phone the pop-up is a bottom sheet over the lower part of the map (js/map-select.js); if
        # the tapped point would be under it, the map moves up just enough to show it (the one allowed camera move, never
        # a zoom).
    u.wait_until(page, 'return !window.droughtMap.isMoving();', 10, 'the map to settle')
    now = u.js(page, POINT_XY.format(json.dumps(site_no)))
    sheet = u.js(page, 'return document.querySelector(".ui-top-left").classList.contains("sheet");')
    c.check('phone: the pop-up is a bottom sheet that does not cover the tapped point',
            sheet and not u.js(page, u.POPUP_OVER.format(*[json.dumps(now)] * 4)), (p, now))
    c.check('phone: the open pop-up is above the week slider',
            u.js(page, '''const s = document.querySelector(".dcast-week").getBoundingClientRect();
                          const e = document.elementFromPoint(s.left + s.width / 2, s.top + s.height / 2);
                          const pop = document.querySelector(".popup").getBoundingClientRect();
                          const under = s.left + s.width / 2 >= pop.left && s.left + s.width / 2 <= pop.right
                            && s.top + s.height / 2 >= pop.top && s.top + s.height / 2 <= pop.bottom;
                          return !under || !!e.closest(".popup");'''))
    u.js(page, 'document.querySelector(".popup .dcast-chart").scrollIntoView({ block: "center" });')
    time.sleep(0.2)
    hit = u.js(page, '''const h = document.querySelectorAll(".popup .dcast-hit")[2]; const r = h.getBoundingClientRect();
                        return { x: r.left + r.width / 2, y: r.top + r.height / 2 };''')
    page.touchscreen.tap(hit['x'], hit['y'])
    site = forecast['sites'][site_no]
    c.check('phone: tapping week 3 in the chart shows its lines', u.js(page, DETAIL).split('\n')[0] == site['week_lines'][2][0],
            u.js(page, DETAIL))
    c.check('phone: no NaN, null or undefined text', not u.bad_text(page), u.bad_text(page))
    page.screenshot(path=f'{out}/dcast-phone-point-popup.png')
    page.context.close()


def test_reduced_motion(c, browser, base, forecast, errors):
    page = slow_ok(u.new_page(browser, u.DESKTOP, errors, reduced_motion='reduce'))
    open_view(page, base)
    page.locator('.dcast-week-range').fill('6')
    site_no = drought_site(page, forecast)
    p = u.js(page, POINT_XY.format(json.dumps(site_no)))
    page.mouse.click(p['x'], p['y'])
    u.wait_until(page, 'return !!document.querySelector(".popup-title");', 10, 'the pop-up')
    u.draw_all_cards(page)
    moving = u.js(page, '''return document.getAnimations().filter((a) => {
        const t = a.effect && a.effect.target; return t && t.closest && t.closest(".dcast-week, .dcast-card"); }).length
      + [...document.querySelectorAll(".dcast-week, .dcast-week *, .dcast-card, .dcast-card *")].filter((e) => {
        const s = getComputedStyle(e); return parseFloat(s.transitionDuration) > 0 || s.animationName !== "none"; }).length;''')
    c.check('reduced motion: nothing of the slider or the card animates', moving == 0, moving)
    page.context.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--base', default='http://127.0.0.1:8823/', help='address of the served site')
    parser.add_argument('--out', default='ui-shots-droughtcast', help='folder for the screenshots')
    args = parser.parse_args()
    base = args.base if args.base.endswith('/') else args.base + '/'
    os.makedirs(args.out, exist_ok=True)
    c = u.Checks()
    errors = []
    with sync_playwright() as playwright:
        browser = u.launch(playwright)
        page = slow_ok(u.new_page(browser, u.DESKTOP, errors))
        u.route_live(page)
        open_site(page, base)
        forecast = load_forecast(page)
        if not forecast.get('sites'):
            c.check('the last run has a River DroughtCast forecast (data/dcast/sites.json)', False, 'no sites')
        else:
            steps = [
                lambda: test_view_and_slider(c, page, base, args.out, forecast, 'desktop 1400x875'),
                lambda: test_keyboard_slider(c, page, base, args.out, forecast),
                lambda: test_links(c, page, base, forecast),
                lambda: test_point_popup(c, page, base, args.out, forecast),
                lambda: test_gage_popups(c, page, base, args.out, forecast),
                lambda: test_chart(c, page, base, args.out, forecast),
                lambda: test_laptop(c, browser, base, args.out, forecast, errors),
                lambda: test_phone(c, browser, base, args.out, forecast, errors),
                lambda: test_reduced_motion(c, browser, base, forecast, errors),
            ]
            for step in steps:
                try:
                    step()
                except Exception as error:  # a step that crashes counts as a failure; the others still run
                    c.check(f'step ran without crashing ({error.__class__.__name__})', False, str(error)[:300])
        browser.close()
    own_failures = [a for a in u.FAILED_ANSWERS if '://127.0.0.1' in a and not a.endswith('/data/rail_lines.json')]
    other_errors = [e for e in errors if 'Failed to load resource' not in e]
    c.check('no console errors or page errors', not other_errors and not own_failures,
            '\n'.join((other_errors + own_failures)[:10]))
    print(f'\n{c.passed} passed, {len(c.failed)} failed')
    for name in c.failed:
        print(f'  failed: {name}')
    sys.exit(1 if c.failed else 0)


if __name__ == '__main__':
    main()
