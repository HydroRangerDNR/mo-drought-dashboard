"""The level chart (site/js/dock/wlvl.js) against the map's wells and the wells' own hydrograph files: every ranked well once,
in order, with the map's feet and class; the title's numbers, which the cards must repeat; each county's year of daily
depths; and the counties without a well. A title may only call a well below normal when the map's class does."""
import html
import json
import re
import statistics
import urllib.error
import urllib.request

CLASSES = ("Much below normal", "Below normal", "Normal", "Above normal", "Much above normal")
FEET = re.compile(r"[\d.]+(?= (?:feet|ft)\b)")


def fetch(base, path):
    with urllib.request.urlopen(f"{base}data/{path}") as answer:
        return json.load(answer)


def year_of(base, site_no):
    """A well's year of daily depths, or None without one or without any level in it. Empty days are added at the end: when USGS did not give new daily
    levels, the site keeps yesterday's, and the map is then newer than they are."""
    try:
        daily = fetch(base, f"hydro/{site_no}.json")["daily"]
    except urllib.error.HTTPError:
        return None
    if all(v is None for v in daily["values"]):
        return None
    return {key: value + [None] * 400 if isinstance(value, list) else value for key, value in daily.items()}


def cards(base, view):
    """fips -> the words of the view's paragraph and numbers."""
    return {fips: html.unescape(re.sub(r"<[^>]+>", " ", views[view]["take_html"] + " " + views[view]["nums_html"]))
            for fips, views in fetch(base, "panels.json").items()}


def feet_not_in(title, card):
    """The feet a title gives that the cards beside it do not."""
    return [n for n in FEET.findall(title) if n not in FEET.findall(card)]


def axis_problems(lab, view, places):
    """The drawn charts whose depth axis has fewer than two labels, or labels that touch, on a low laptop screen."""
    size, wrong = lab.page.viewport_size, []
    lab.page.set_viewport_size({"width": 1280, "height": 650})
    for fips in places:
        lab.draw(view, fips)
        at = lab.js("const c = window.chartNow; return c && c.scales.y.ticks.map((t) => c.scales.y.getPixelForValue(t.value));")
        if at is None:          # no levels to draw today
            continue
        at = sorted(at)
        if len(at) < 2 or min(b - a for a, b in zip(at, at[1:])) < 11:
            wrong.append((fips, len(at)))
    lab.page.set_viewport_size(size)
    return wrong


def check(c, lab, base):
    said = cards(base, "wlvl")
    wells = [f["properties"] for f in fetch(base, "wells.geojson")["features"]]
    names = {f["properties"]["fips"]: f["properties"]["county_name"] for f in fetch(base, "counties.geojson")["features"]}
    ranked = {w["site_no"]: w for w in wells if w["ft"] is not None}

    facts = lab.build("wlvl")
    if not facts["drawn"]:                      # USGS did not answer and nothing was saved
        c.check("wlvl: without wells the chart says so", not ranked and "not available" in facts["empty"], facts)
        return
    rows = facts["table"]["rows"]
    c.check("wlvl: every ranked well of the map is one stem", sorted(r[0] for r in rows) == sorted(ranked), (len(rows), len(ranked)))
    wrong = [r for r in rows if r[1:] != [ranked[r[0]]["site_name"], names[ranked[r[0]]["fips"]], ranked[r[0]]["ft"], ranked[r[0]]["level_class"]]]
    c.check("wlvl: each stem has the map's name, county, feet and class", not wrong, wrong[:3])
    feet = [r[3] for r in rows]
    c.check("wlvl: the stems run from farthest below to farthest above", feet == sorted(feet))
    middle, far = statistics.median(feet), sum(1 for v in feet if v <= -20)
    shown = re.search(r"are ([\d.]+) feet or more (below|above) usual", facts["title"])
    c.check("wlvl: the title gives the middle well and the wells 20 feet or more below",
            abs(middle) < 0.1 or (shown and abs(float(shown[1]) - abs(middle)) < 0.051 and (shown[2] == "below") == (middle < 0)
                                  and (middle > 0 or not far or re.search(rf"\b{far} (is|are) 20 feet or more", facts["title"]))),
            (facts["title"], middle, far))
    c.check("wlvl: the cards give the same feet for the middle well", not shown or shown[1] in FEET.findall(said["29000"]), facts["title"])

    with_wells = {}
    for w in wells:
        with_wells.setdefault(w["fips"], []).append(w)
    problems, year_charts = [], 0
    for fips, name in names.items():
        own, chart = fetch(base, f"dock/wells/{fips}.json"), lab.build("wlvl", fips)
        if fips not in with_wells:
            if "No monitoring well in" not in chart["title"] or len(chart["table"]["rows"]) != len(ranked):
                problems.append((fips, chart["title"]))
            continue
        if not own["well"]:
            if "No daily levels today" not in chart["title"] or any(year_of(base, x["site_no"]) for x in with_wells[fips]):
                problems.append((fips, "a county with wells has no year to chart"))
            continue
        w = next((x for x in with_wells[fips] if x["site_no"] == own["well"]["site_no"]), None)
        if w is None or own["wells"] != len(with_wells[fips]):
            problems.append((fips, "the charted well is not the county's"))
            continue
        lowest = min(((CLASSES.index(x["level_class"]), x["ft"]) for x in with_wells[fips]
                      if x["level_class"] in CLASSES and year_of(base, x["site_no"])), default=None)      # only these can be charted
        if lowest and (w["level_class"] not in CLASSES or (CLASSES.index(w["level_class"]), w["ft"]) != lowest):
            problems.append((fips, f"{w['site_name']} is not the lowest in the lowest class"))
        daily = year_of(base, w["site_no"])
        table = chart["table"]["rows"]
        year_charts += 1
        if [r[1:] for r in table] != [list(v) for v in zip(*(daily[k][:len(table)] for k in ("values", "p25", "p50", "p75")))]:
            problems.append((fips, "the year differs from the well's hydrograph"))
        # The feet in the title are the map's: normal for the newest day less the average of the last 7 days.
        week, normal = [r[1] for r in table[-7:] if r[1] is not None], table[-1][3]
        if w["ft"] is not None and abs(w["ft"]) >= 0.05 and not any(abs(float(n) - abs(w["ft"])) < (0.51 if abs(w["ft"]) >= 99.5 else 0.01)
                                                                    for n in FEET.findall(chart["title"])):
            problems.append((fips, f"title {chart['title']!r}, map {w['ft']} ft"))
        if feet_not_in(chart["title"], said[fips]):
            problems.append((fips, f"the cards do not give the feet of {chart['title']!r}"))
        if ("below normal" in chart["title"]) != (w["level_class"] in CLASSES[:2]) or ("normal range" in chart["title"]) != (w["level_class"] == "Normal"):
            problems.append((fips, f"title {chart['title']!r}, map class {w['level_class']}"))
        if w["ft"] is not None and not own["well"]["levels_to"] and abs((normal - statistics.mean(week)) - w["ft"]) > 0.07:
            problems.append((fips, f"normal less level is {normal - statistics.mean(week):.2f} ft, the map says {w['ft']}"))
    c.check(f"wlvl: {year_charts} county charts are their well's own year; the other counties say they have no well", not problems, problems[:4])
    crowded = axis_problems(lab, "wlvl", with_wells)
    c.check("wlvl: every county's depth axis has two labels or more, none touching", not crowded, crowded[:6])
