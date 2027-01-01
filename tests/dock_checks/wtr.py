"""The trend chart (site/js/dock/wtr.js) against an independent calculation: the last week is today's map, other weeks are
recounted from the wells' daily levels with a plain median-of-slopes loop, and each county's three steps are recomputed
from its well's hydrograph file: the class from the slope, the feet from the first and last 3 days. Rising may only be said
with feet up, falling with feet down, and the cards must repeat the feet of a title."""
import datetime as dt
import itertools
import json
import re
import statistics
import urllib.request

from dock_checks.wlvl import axis_problems, cards, feet_not_in, year_of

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


def measured(values, end):
    """Feet the water ended higher (+) or lower (-) in the 30 days up to `end`, by the average of 3 days at each end."""
    ends = [[v for v in values[a:a + 3] if v is not None] for a in (end - 29, end - 2)]
    return statistics.mean(ends[0]) - statistics.mean(ends[1]) if all(ends) else None


def step_problems(step, slope, change, threshold, by_the_map):
    """What is wrong with a step of a county chart, given the slope and the measured change of the daily levels. by_the_map:
    the class cannot be worked out again, because the map is newer than the levels or the well's threshold is unknown."""
    if not by_the_map and (slope is None or (abs(abs(slope) - threshold) > 0.01 and name_of(slope, threshold) != step["trend"])):
        return "another class"
    if (change is None) != (step["change"] is None) or (change is not None and abs(change - step["change"]) > 0.056):
        return f"measured {change}"
    if change is None:
        return None
    agrees = {"Rising": step["change"] > 0, "Falling": step["change"] < 0, "Steady": abs(change) < (threshold or 0.1) + 0.01}[step["trend"]]
    return None if agrees or step["mixed"] else "its feet go against its trend and nothing says so"


def title_problem(title, step):
    """A title may only say up (down) for a rising (falling) step whose water ended higher (lower)."""
    up, down = "up " in title, "down " in title
    if up or down:
        fine = not step["mixed"] and step["trend"] == ("Rising" if up else "Falling") and (step["change"] > 0) == up
    else:
        fine = step["trend"].lower() in title.lower() and (not step["mixed"] or re.search(r"but (it )?ended", title))
    return None if fine else f"title {title!r} for {step}"


def near_problem(said, wells, hydro, date):
    """The paragraph of a county without a well may not call its nearest well rising (falling) when its water ended the 30
    days lower (higher) and leave that out."""
    name = re.search(r"The nearest well to the middle of the (?:county|city) is (.+?) in ([^,]+?)(?: County| City)?, about", said)
    well = next((w for w in wells if name and w["site_name"] == name[1] and name[2].startswith(w["county"].split(" City")[0])), None)
    if well is None:
        return f"no nearest well in {said[:90]!r}"
    daily = hydro[well["site_no"]]
    change = daily and measured(daily["values"], (dt.date.fromisoformat(date) - dt.date.fromisoformat(daily["start"])).days)
    against = change is not None and ((well["trend_class"] == "Rising" and change < -0.05) or (well["trend_class"] == "Falling" and change > 0.05))
    return f"nothing says that {well['site_name']} ended {change:.1f} ft against its trend" if against and "but the water ended" not in said else None


def check(c, lab, base):
    wells = [f["properties"] for f in fetch(base, "wells.geojson")["features"]]
    counties = [f["properties"]["fips"] for f in fetch(base, "counties.geojson")["features"]]
    hydro = {w["site_no"]: year_of(base, w["site_no"]) for w in wells}

    facts, state = lab.build("wtr"), fetch(base, "dock/wtr.json")
    if state["weeks"]:
        check_weeks(c, facts, wells, hydro)
    else:                                       # USGS gave no daily levels or no long record
        c.check("wtr: without past weeks the chart says so", "not available" in facts["empty"], facts)
    if not wells:                               # USGS did not answer and nothing was saved
        return
    check_counties(c, lab, base, wells, counties, hydro, facts)


def check_weeks(c, facts, wells, hydro):
    rows = facts["table"]["rows"]
    today = [sum(1 for w in wells if w["trend_class"] == name) for name in ("Rising", "Steady", "Falling")]
    c.check("wtr: the last week is today's map", rows[-1][1:4] == today, (rows[-1], today))
    lead = "rising than falling" if today[0] > today[2] else "falling than rising" if today[2] > today[0] else "As many wells"
    week_ago = [rows[-2][1], rows[-2][3]]
    leap = max(abs(today[0] - week_ago[0]), abs(today[2] - week_ago[1])) >= 20
    c.check("wtr: the title says which way more wells are moving, or how much changed in a week",
            re.findall(r"\d+", facts["title"]) == [str(n) for n in (today[0], today[2], *week_ago)] if leap else lead in facts["title"], facts["title"])
    days = [dt.date.fromisoformat(r[0]) for r in rows]
    c.check("wtr: one row per week, most of the past year", len(rows) >= 44 and all((b - a).days == 7 for a, b in zip(days, days[1:])), len(rows))
    usual = [r[4] for r in rows if r[4] is not None]
    c.check("wtr: the usual share is a percent of the wells", len(usual) >= 40 and all(0 <= u <= 100 for u in usual), len(usual))

    # The threshold of a well is in its county's file only when the well is featured, so weeks are recounted for those wells:
    # the class of each step, and for the sampled weeks the direction (up or down) of every well.
    problems = []
    for n in SAMPLE_WEEKS:
        ups = downs = judged = 0
        for daily in filter(None, hydro.values()):
            change = rise(daily["values"], (days[n] - dt.date.fromisoformat(daily["start"])).days)
            if change is not None:
                judged, ups, downs = judged + 1, ups + (change >= 0.1), downs + (change <= -0.1)
        # every well needs at least 0.1 ft to count, and many need more: the chart can only show as many or fewer. Where more
        # than 10 wells make the lead in both counts, it must be the same lead (a close week can go either way).
        lead, recount = rows[n][1] - rows[n][3], ups - downs
        if judged != sum(rows[n][1:4]) or rows[n][1] > ups or rows[n][3] > downs or (lead * recount < 0 and min(abs(lead), abs(recount)) > 10):
            problems.append((rows[n], judged, ups, downs))
    c.check("wtr: the weeks agree with a recount from the daily levels", not problems, problems)


def check_counties(c, lab, base, wells, counties, hydro, statewide):
    problems, charts, said = [], 0, cards(base, "wtr")
    rows, newest = (statewide["table"] or {}).get("rows"), fetch(base, "dock/wlvl.json")["date"]
    for fips in counties:
        own, chart = fetch(base, f"dock/wells/{fips}.json"), lab.build("wtr", fips)
        if not own["wells"]:
            if rows and ("has no monitoring well" not in chart["title"] or chart["table"]["rows"] != rows):
                problems.append((fips, chart["title"]))
            wrong = near_problem(said[fips], wells, hydro, newest)
            if wrong:
                problems.append((fips, wrong))
            continue
        if not own["well"]:
            if any(hydro[w["site_no"]] for w in wells if w["fips"] == fips) or (rows and "No daily levels today" not in chart["title"]):
                problems.append((fips, "a county with wells has no 90 days to chart"))
            continue
        well = own["well"]
        daily, shown = hydro[well["site_no"]], next(w for w in wells if w["site_no"] == well["site_no"])
        start = dt.date.fromisoformat(daily["start"])
        charts += 1
        for step in well["steps"]:
            end = (dt.date.fromisoformat(step["to"]) - start).days
            by_the_map = well["threshold"] is None or (step["to"] == well["date"] and well["levels_to"])
            wrong = step_problems(step, rise(daily["values"], end), measured(daily["values"], end), well["threshold"], by_the_map)
            if wrong:
                problems.append((fips, step, wrong))
        if shown["trend_class"] == "Not enough data":
            if "too few daily levels" not in chart["title"]:
                problems.append((fips, chart["title"]))
            continue
        wrong = title_problem(chart["title"], well["steps"][-1]) or (
            f"the cards do not give the feet of {chart['title']!r}" if feet_not_in(chart["title"], said[fips]) else None)
        if wrong:
            problems.append((fips, wrong))
        if well["steps"][-1]["to"] != well["date"] or well["steps"][-1]["trend"] != shown["trend_class"]:
            problems.append((fips, "the last step is not the map's trend", well["steps"][-1], shown["trend_class"]))
        levels = [(r[0], r[1]) for r in chart["table"]["rows"]]
        want = [((dt.date.fromisoformat(well["date"]) - dt.timedelta(days=89 - i)).isoformat()) for i in range(90)]
        if levels != [(d, daily["values"][(dt.date.fromisoformat(d) - start).days]) for d in want]:
            problems.append((fips, "the 90 days differ from the well's hydrograph"))
    c.check(f"wtr: {charts} county charts are their well's own 90 days and trends; the other counties say they have no well", not problems, problems[:4])
    crowded = axis_problems(lab, "wtr", [w["fips"] for w in wells])
    c.check("wtr: every county's depth axis has two labels or more, none touching", not crowded, crowded[:6])
