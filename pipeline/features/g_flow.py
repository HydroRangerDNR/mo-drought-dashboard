# ---------------------------------------------------------------- Streamflow vs normal: the view's own words and chart data
# Every part of the "flow" view about streamflow only: the paragraph, the numbers, the hover lines, and the data of its
# bottom chart (site/js/dock/flow.js). Nothing is downloaded here: the values are the streamgages of section 5 (GAGES,
# the same readings and ranks as the dots on the map), the USGS day-of-year statistics it keeps (flow_stats.json) and
# the year of daily flow of section 9c (HYDRO_FILES).
#
# "Usual flow" is the median of all past years for the date. "Low" is below the 25th percentile for the date, the
# map's "Below normal" and "Much below normal" together; "high" is above the 75th.
FLOW_STATS = load_cache("flow_stats.json") or {}
FLOW_LOW, FLOW_HIGH = 25, 75          # percentiles where the map's "Below normal" ends and "Above normal" begins
FLOW_REPORTING = 50                   # ranked streamgages a past day needs before its share is told (as section 5's rule)
FLOW_NEAREST = 3                      # streamgages named for a county that has none
FLOW_AROUND = (40, 60, 80)            # miles around such a county its paragraph looks: the first with 3 ranked or more
FLOW_NAMED = 5                        # rivers listed by name in the statewide numbers
FLOW_REGION_MIN = 5                   # ranked streamgages a part of the state needs before the paragraph names it
FLOW_TIME = max((g["time"] for g in GAGES), default=None)
FLOW_DAY = day_text(FLOW_TIME) if FLOW_TIME else None
FLOW_RANKED = [g for g in GAGES if is_num(g["pctl"])]


def flow_usual(g):
    """The median flow of past years for the date of a streamgage's latest reading; None for one too new to rank."""
    row = (FLOW_STATS.get(g["site_id"], {}).get("doy") or {}).get(g["time"][5:10])
    return row[PCTS.index(50)] if row and is_num(g["pctl"]) and is_num(row[PCTS.index(50)]) else None


def miles_between(lon1, lat1, lon2, lat2):
    """Great-circle distance, as in the page's county card (site/js/features/glance.js), so both name the same gage."""
    a = (math.sin(math.radians(lat2 - lat1) / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2))
         * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 2 * 3958.8 * math.asin(math.sqrt(a))


def gages_around(place):
    """[(miles, gage)] of every streamgage by distance from a county's center, the nearest first."""
    placed = [g for g in GAGES if is_num(g.get("lon")) and is_num(g.get("lat"))]
    return sorted(((miles_between(place["cx"], place["cy"], g["lon"], g["lat"]), g) for g in placed), key=lambda m: m[0])


def nearest_gages(place):
    return gages_around(place)[:FLOW_NEAREST]


def gage_year(g):
    """The year of daily flow of one streamgage with its normal range (section 9c), or {}."""
    return (HYDRO_FILES.get(f"hydro/{g['site_no']}.json") or {}).get("daily") or {}


# ---------------------------------------------------------------- the chart's data
def flow_dot(g):
    """One streamgage for the chart: its rank for the date, its reading and its usual flow, as on the map."""
    return {"site_no": g["site_no"], "name": g["name"], "fips": g["fips"], "county": g["county"], "pctl": g["pctl"],
            "flow": g["flow"], "usual": three_digits(flow_usual(g))}


def county_flow_file(place):
    """dock/flow/<fips>.json: the county's streamgages; the year of the one the county's chart follows (the notebook's
    featured_site: the lowest for the date among those with a year of history); for a county without one, the nearest."""
    mine = GAGES_BY_FIPS.get(place["fips"], [])
    g = featured_site(mine, FLOW_WEEKLY, "pctl")
    year = gage_year(g) if g else {}
    if not any(is_num(v) for v in year.get("values", [])):
        g, year = None, {}
    return {"gages": [flow_dot(x) for x in mine], "featured": g["site_no"] if g else None,
            "time": g["time"] if g else None, "year": year,
            "nearest": [] if g else [{"site_no": n["site_no"], "miles": round(m)} for m, n in nearest_gages(place)]}


FLOW_COUNTY = {c["fips"]: county_flow_file(c) for c in COUNTIES}
add_file("dock/flow.json", {"time": FLOW_TIME, "gages": [flow_dot(g) for g in GAGES]})
for _fips, _file in FLOW_COUNTY.items():
    add_file(f"dock/flow/{_fips}.json", _file)


# ---------------------------------------------------------------- words
def is_low(g):
    return is_num(g["pctl"]) and g["pctl"] < FLOW_LOW


def rank_words(pctl):
    """'lower than in 93 of 100 past years'. The ranks stop at the 5th and 95th percentile: 4 and 96 stand for beyond."""
    if pctl < 5:
        return "lower than in more than 95 of 100 past years"
    if pctl > 95:
        return "higher than in more than 95 of 100 past years"
    return f"lower than in {100 - pctl} of 100 past years" if pctl < 50 else f"higher than in {pctl} of 100 past years"


def rank_line(g):
    """A streamgage's rank in words. A dry creek gets none: no flow is as low as in every other dry year, often many."""
    return rank_words(g["pctl"]) if g["flow"] > 0 else "no flow now"


def usual_words(g, date="the date"):
    """'268 is usual for the date' (date None: '268 is usual'), or None for a streamgage too new to rank."""
    usual = flow_usual(g)
    if usual is None:
        return None
    return f"{flow_text(usual) if usual > 0 else 'no flow'} is usual" + (f" for {date}" if date else "")


def low_days(g):
    """Per day of gage_year: True below the normal range for the date, False not, None without a reading or a range."""
    year = gage_year(g)
    return [None if not (is_num(v) and is_num(edge)) else v < edge for v, edge in zip(year.get("values", []), year.get("p25", []))]


def year_day(g, i):
    return day_text(to_date(gage_year(g)["start"]) + dt.timedelta(days=i))


def low_history(g):
    """Since when a streamgage has been below normal, or when it last was, as a sentence ('' when its record cannot say)."""
    days = low_days(g)
    known = [i for i, low in enumerate(days) if low is not None]
    if not known:
        return ""
    last_low = max((i for i in known if days[i]), default=None)
    if is_low(g):
        if last_low != known[-1]:
            return "It has just dropped below normal."
        others = [i for i in known if not days[i]]
        if not others:
            return "It has been below normal all year."
        run = [i for i in known if i > others[-1]]
        if len(run) == run[-1] - run[0] + 1:
            return f"It has been below normal since {year_day(g, run[0])}."
        return f"Every reading since {year_day(g, run[0])} has been below normal."      # some days have none
    if last_low is None:
        return "It was never below normal in the past year."
    return f"It was last below normal on {year_day(g, last_low)}."


def low_shares():
    """Day -> percent of the ranked streamgages below normal that day, over the past year; days with few readings are
    left out."""
    by_day = {}
    for g in FLOW_RANKED:
        start = to_date(gage_year(g)["start"]) if gage_year(g) else None
        for i, low in enumerate(low_days(g)):
            if low is not None:
                by_day.setdefault(start + dt.timedelta(days=i), []).append(low)
    return {day: 100 * sum(low) / len(low) for day, low in by_day.items() if len(low) >= FLOW_REPORTING}


def flow_regions():
    """Part of the state -> (ranked streamgages, how many are below normal, how many above)."""
    out = {}
    for g in FLOW_RANKED:
        n, low, high = out.get(region_name([g["fips"]]), (0, 0, 0))
        out[region_name([g["fips"]])] = (n + 1, low + is_low(g), high + (g["pctl"] > FLOW_HIGH))
    return {name: counts for name, counts in out.items() if counts[0] >= FLOW_REGION_MIN}


FLOW_SHARES = low_shares()


def state_flow_take():
    if not FLOW_RANKED:
        return "Streamflow is not available today. See Sources."
    parts, regions = [], flow_regions()
    if regions:
        dry, (n, low, _) = max(regions.items(), key=lambda r: (r[1][1] / r[1][0], r[1][0]))
        wet, (m, _, high) = max(regions.items(), key=lambda r: (r[1][2] / r[1][0], r[1][0]))
        lowest = f"lowest in {dry} ({low} of {n} ranked streamgages below normal)" if low else ""
        highest = f"highest in {wet} ({high} of {m} above normal)" if high else ""
        if lowest or highest:
            parts.append(f"Rivers are {' and '.join(filter(None, (lowest, highest)))}.")
    now = 100 * sum(map(is_low, FLOW_RANKED)) / len(FLOW_RANKED)
    then = FLOW_SHARES.get(to_date(FLOW_TIME) - dt.timedelta(weeks=4))
    if then is not None:
        worst = max(FLOW_SHARES, key=FLOW_SHARES.get)
        peak = (f" and peaked at {round(FLOW_SHARES[worst])}% in {part_of_month(worst)}"
                if FLOW_SHARES[worst] >= max(now, then) + 3 else "")
        parts.append(f"The share below normal was {round(then)}% four weeks ago{peak}.")
    return " ".join(parts)


def around_take(place):
    """The paragraph of a county without a streamgage: how the rivers around it stand."""
    around = gages_around(place)
    ranked = [(m, g) for m, g in around if is_num(g["pctl"])]
    reach = next((r for r in FLOW_AROUND if sum(1 for m, _ in ranked if m <= r) >= 3), FLOW_AROUND[-1])
    within = [g for m, g in ranked if m <= reach]
    miles, nearest = around[0]
    low = sum(map(is_low, within))
    count = f"all {low}" if low == len(within) else f"{low or 'none'} of the {len(within)}"
    near = f"The nearest, {nearest['name']} ({round(miles)} miles), is {percentile_class(nearest['pctl']).lower()}."
    return (f"Within {reach} miles of the center of the county, {count} ranked streamgages "
            f"{'is' if low == 1 else 'are'} below normal. {near}" if within else near)


def flow_take(place):
    if place is None:
        return state_flow_take()
    if not GAGES:
        return "Streamflow is not available today. See Sources."
    gages = GAGES_BY_FIPS.get(place["fips"], [])
    if not gages:
        return around_take(place)
    g = featured_site(gages, FLOW_WEEKLY, "pctl") or gages[0]
    flow = f"{flow_text(g['flow'])} cubic feet per second" if g["flow"] > 0 else "no flow now"
    if len(gages) > 1 and is_num(g["pctl"]):
        tie = "among the " if sum(1 for x in gages if x["pctl"] == g["pctl"]) > 1 else ""
        usual = usual_words(g, None)
        text = (f"Of {len(gages)} streamgages, {g['name']} is {tie}lowest for the date: {flow}"
                f"{f', when {usual}' if usual else ''}.")
    else:
        usual = usual_words(g, day_text(g["time"]))
        text = f"{g['name']} {'is flowing at' if g['flow'] > 0 else 'has'} {flow}{f', when {usual}' if usual else ''}."
    if not is_num(g["pctl"]):
        return text + " Its record is too short to compare with normal."
    return f"{text} {low_history(g)}".strip()


# ---------------------------------------------------------------- numbers
def gage_block(g, extra=None):
    """One streamgage in the data card: its name, then its flow, rank and direction in plain words."""
    flow, unranked, way = gage_lines(g)
    if is_num(g["pctl"]):
        usual, rank = usual_words(g), rank_line(g)
        middle = [percentile_class(g["pctl"]) + (f" ({usual})" if usual else ""), rank[0].upper() + rank[1:]]
    else:
        middle = [unranked]
    lines = [extra, flow, *middle, way]
    return (f'<div style="padding:6px 0;border-bottom:1px solid {LINE};line-height:1.45">'
            f'<div style="font-size:13px;font-weight:600">{esc(g["name"])}</div>'
            + "".join(f"<div>{esc(x)}</div>" for x in lines if x) + "</div>")


def big_low_rivers():
    """The largest rivers (by usual flow) that are much below normal, each once, as rows of the statewide numbers; those
    below normal when none is much below."""
    for limit, title in ((10, "Largest rivers much below normal"), (FLOW_LOW, "Largest rivers below normal")):
        rows, seen = [], set()
        for g in sorted((g for g in FLOW_RANKED if g["pctl"] < limit and flow_usual(g)), key=flow_usual, reverse=True):
            if short_site(g["name"]) not in seen and len(rows) < FLOW_NAMED:
                seen.add(short_site(g["name"]))
                rows.append((g["name"], f"{flow_text(g['flow'])} (usual {flow_text(flow_usual(g))})", False))
        if rows:
            note = f"Cubic feet per second now, and the usual flow for {FLOW_DAY} (the middle of past years)."
            return group_html(title) + rows_html(rows) + small_html(note)
    return ""


def flow_numbers(place):
    if not GAGES:
        return streams_numbers(place)      # the notebook's "not available" words
    if place is None:
        up, down = (sum(1 for g in GAGES if g["trend"] == way) for way in ("up", "down"))
        low, much = sum(map(is_low, FLOW_RANKED)), sum(1 for g in FLOW_RANKED if g["pctl"] < 10)
        rows = [(f"Streamgages reporting, {FLOW_DAY}", f"{len(GAGES)} ({len(FLOW_RANKED)} ranked)", False),
                ("Below normal for the date", f"{low} ({round(100 * low / len(FLOW_RANKED))}% of ranked)" if FLOW_RANKED else NA, False),
                ("Much below normal (driest 10%)", str(much) if FLOW_RANKED else NA, False),
                ("Flow over the last 7 days", f"↓ {down} down, ↑ {up} up", False),
                ("Counties with no streamgage", str(sum(1 for c in COUNTIES if c["fips"] not in GAGES_BY_FIPS)), False)]
        return panel_html(head_html("Streams across Missouri"), rows_html(rows), big_low_rivers())
    gages = GAGES_BY_FIPS.get(place["fips"], [])
    if not gages:
        return panel_html(head_html(f"Streamgages nearest to {place['county_name']}"),
                          "".join(gage_block(g, f"{g['county']} County, {round(m)} miles away") for m, g in nearest_gages(place)))
    lowest_first = sorted(gages, key=lambda g: (not is_num(g["pctl"]), g["pctl"] if is_num(g["pctl"]) else 0, g["name"]))
    return panel_html(head_html(f"Streamgages in {place['county_name']} ({len(gages)})"), "".join(map(gage_block, lowest_first)))


# ---------------------------------------------------------------- the map's hover box
def flow_hover(place):
    gages = GAGES_BY_FIPS.get(place["fips"], [])
    if not GAGES:
        return []
    if not gages:
        miles, g = nearest_gages(place)[0]
        return ["No streamgage in the county", f"Nearest: {g['name']}, {round(miles)} miles, {percentile_class(g['pctl']).lower()}"]
    ranked = [g for g in gages if is_num(g["pctl"])]
    if not ranked:
        return [f"{gages[0]['name']}: too short a record to rank"]
    lowest = min(ranked, key=lambda g: g["pctl"])
    if len(gages) == 1:
        return [lowest["name"], f"{percentile_class(lowest['pctl'])}: {rank_line(lowest)}"]
    low = sum(map(is_low, ranked))
    return [f"{low} of {len(gages)} streamgages below normal",
            f"Lowest: {lowest['name']}, {percentile_class(lowest['pctl']).lower()}"]


tailor_view("flow", take=flow_take, numbers=flow_numbers, hover=flow_hover,
            hover_what=f"Streamflow vs normal, {FLOW_DAY}" if FLOW_DAY else "Streamflow vs normal")
