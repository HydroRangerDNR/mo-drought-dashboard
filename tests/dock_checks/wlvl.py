"""The level chart (site/js/dock/wlvl.js) against the map's wells and the wells' own hydrograph files: every ranked well once,
in order, with the map's feet and class; the title's numbers; each county's year of daily depths; and the counties
without a well."""
import json
import statistics
import urllib.request


def fetch(base, path):
    with urllib.request.urlopen(f"{base}data/{path}") as answer:
        return json.load(answer)


def check(c, lab, base):
    wells = [f["properties"] for f in fetch(base, "wells.geojson")["features"]]
    names = {f["properties"]["fips"]: f["properties"]["county_name"] for f in fetch(base, "counties.geojson")["features"]}
    ranked = {w["site_no"]: w for w in wells if w["ft"] is not None}

    facts = lab.build("wlvl")
    rows = facts["table"]["rows"]
    c.check("wlvl: every ranked well of the map is one stem", sorted(r[0] for r in rows) == sorted(ranked), (len(rows), len(ranked)))
    wrong = [r for r in rows if r[1:] != [ranked[r[0]]["site_name"], names[ranked[r[0]]["fips"]], ranked[r[0]]["ft"], ranked[r[0]]["level_class"]]]
    c.check("wlvl: each stem has the map's name, county, feet and class", not wrong, wrong[:3])
    feet = [r[3] for r in rows]
    c.check("wlvl: the stems run from farthest below to farthest above", feet == sorted(feet))
    middle, far = statistics.median(feet), sum(1 for v in feet if v <= -20)
    c.check("wlvl: the title gives the middle well and the wells 20 feet or more below",
            f"{abs(middle):.1f} feet or more {'below' if middle < 0 else 'above'} normal" in facts["title"]
            and (middle > 0 or not far or f"{far} are 20 feet or more" in facts["title"]), (facts["title"], middle, far))

    with_wells = {}
    for w in wells:
        with_wells.setdefault(w["fips"], []).append(w)
    problems, year_charts = [], 0
    for fips, name in names.items():
        own, chart = fetch(base, f"dock/wells/{fips}.json"), lab.build("wlvl", fips)
        if fips not in with_wells:
            if "has no monitoring well" not in chart["title"] or len(chart["table"]["rows"]) != len(ranked):
                problems.append((fips, chart["title"]))
            continue
        if not own["well"]:
            problems.append((fips, "a county with wells has no year to chart"))
            continue
        w = next((x for x in with_wells[fips] if x["site_no"] == own["well"]["site_no"]), None)
        if w is None or own["wells"] != len(with_wells[fips]):
            problems.append((fips, "the charted well is not the county's"))
            continue
        lowest = min((x["pctl"], x["ft"]) for x in with_wells[fips] if x["pctl"] is not None) if any(
            x["pctl"] is not None for x in with_wells[fips]) else None
        if lowest and (w["pctl"], w["ft"]) != lowest:
            problems.append((fips, f"{w['site_name']} is not the lowest for the date"))
        daily = fetch(base, f"hydro/{w['site_no']}.json")["daily"]
        table = chart["table"]["rows"]
        year_charts += 1
        if [r[1:] for r in table] != [list(v) for v in zip(*(daily[k][:len(table)] for k in ("values", "p25", "p50", "p75")))]:
            problems.append((fips, "the year differs from the well's hydrograph"))
        # The feet in the title are the map's: normal for the newest day less the average of the last 7 days.
        week, normal = [r[1] for r in table[-7:] if r[1] is not None], table[-1][3]
        said = "at normal" if abs(w["ft"] or 0) < 0.05 else f"{abs(w['ft']):.0f} feet" if abs(w["ft"]) >= 99.5 else f"{abs(w['ft']):.1f} feet"
        if w["ft"] is not None and said not in chart["title"]:
            problems.append((fips, f"title {chart['title']!r}, map {w['ft']} ft"))
        if w["ft"] is not None and abs((normal - statistics.mean(week)) - w["ft"]) > 0.07:
            problems.append((fips, f"normal less level is {normal - statistics.mean(week):.2f} ft, the map says {w['ft']}"))
    c.check(f"wlvl: {year_charts} county charts are their well's own year; the other counties say they have no well", not problems, problems[:4])
