"""The trend chart (site/js/dock/wtr.js) against an independent calculation: the last week is today's map, other weeks are
recounted from the wells' daily levels with a plain median-of-slopes loop, and each county's three steps are recomputed
from its well's hydrograph file."""
import datetime as dt
import itertools
import json
import statistics
import urllib.request

SAMPLE_WEEKS = (0, 13, 26, 39)          # a plain loop over every week would take minutes


def fetch(base, path):
    with urllib.request.urlopen(f"{base}data/{path}") as answer:
        return json.load(answer)


def rise(values, end):
    """Feet the water rose in the 30 days up to its newest level at `end` or before; None without 15 levels."""
    newest = next((i for i in range(end, max(-1, end - 31), -1) if values[i] is not None), None)
    if newest is None or newest < 29:
        return None
    points = [(i, values[i]) for i in range(newest - 29, newest + 1) if values[i] is not None]
    if len(points) < 15:
        return None
    return -30 * statistics.median((b[1] - a[1]) / (b[0] - a[0]) for a, b in itertools.combinations(points, 2))


def name_of(change, threshold):
    return "Rising" if change >= threshold else "Falling" if change <= -threshold else "Steady"


def check(c, lab, base):
    wells = [f["properties"] for f in fetch(base, "wells.geojson")["features"]]
    counties = [f["properties"]["fips"] for f in fetch(base, "counties.geojson")["features"]]
    hydro = {w["site_no"]: fetch(base, f"hydro/{w['site_no']}.json")["daily"] for w in wells}

    facts = lab.build("wtr")
    rows = facts["table"]["rows"]
    today = [sum(1 for w in wells if w["trend_class"] == name) for name in ("Rising", "Steady", "Falling")]
    c.check("wtr: the last week is today's map", rows[-1][1:4] == today, (rows[-1], today))
    lead = "rising than falling" if today[0] > today[2] else "falling than rising" if today[2] > today[0] else "As many wells"
    c.check("wtr: the title says which way more wells are moving", lead in facts["title"], facts["title"])
    days = [dt.date.fromisoformat(r[0]) for r in rows]
    c.check("wtr: one row per week, most of the past year", len(rows) >= 44 and all((b - a).days == 7 for a, b in zip(days, days[1:])), len(rows))
    usual = [r[4] for r in rows if r[4] is not None]
    c.check("wtr: the usual share is a percent of the wells", len(usual) >= 40 and all(0 <= u <= 100 for u in usual), len(usual))

    # The threshold of a well is in its county's file only when the well is featured, so weeks are recounted for those wells:
    # the class of each step, and for the sampled weeks the direction (up or down) of every well.
    problems = []
    for n in SAMPLE_WEEKS:
        ups = downs = judged = 0
        for daily in hydro.values():
            change = rise(daily["values"], (days[n] - dt.date.fromisoformat(daily["start"])).days)
            if change is not None:
                judged, ups, downs = judged + 1, ups + (change >= 0.1), downs + (change <= -0.1)
        # every well needs at least 0.1 ft to count, and many need more: the chart can only show as many or fewer
        if judged != sum(rows[n][1:4]) or rows[n][1] > ups or rows[n][3] > downs or (rows[n][1] > rows[n][3]) != (ups > downs):
            problems.append((rows[n], judged, ups, downs))
    c.check("wtr: the weeks agree with a recount from the daily levels", not problems, problems)

    problems, charts = [], 0
    for fips in counties:
        own, chart = fetch(base, f"dock/wells/{fips}.json"), lab.build("wtr", fips)
        if not own["wells"]:
            if "has no monitoring well" not in chart["title"] or chart["table"]["rows"] != rows:
                problems.append((fips, chart["title"]))
            continue
        well = own["well"]
        daily, shown = hydro[well["site_no"]], next(w for w in wells if w["site_no"] == well["site_no"])
        start = dt.date.fromisoformat(daily["start"])
        charts += 1
        for step in well["steps"]:
            change = rise(daily["values"], (dt.date.fromisoformat(step["to"]) - start).days)
            if change is None or abs(change - step["change"]) > 0.011 or (
                    abs(abs(change) - well["threshold"]) > 0.01 and name_of(change, well["threshold"]) != step["trend"]):
                problems.append((fips, step, change))
        if well["steps"][-1]["to"] != well["date"] or well["steps"][-1]["trend"] != shown["trend_class"]:
            problems.append((fips, "the last step is not the map's trend", well["steps"][-1], shown["trend_class"]))
        levels = [(r[0], r[1]) for r in chart["table"]["rows"]]
        want = [((dt.date.fromisoformat(well["date"]) - dt.timedelta(days=89 - i)).isoformat()) for i in range(90)]
        if levels != [(d, daily["values"][(dt.date.fromisoformat(d) - start).days]) for d in want]:
            problems.append((fips, "the 90 days differ from the well's hydrograph"))
    c.check(f"wtr: {charts} county charts are their well's own 90 days and trends; the other counties say they have no well", not problems, problems[:4])
