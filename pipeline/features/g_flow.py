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


def flow_past(g):
    """Percentile -> flow of past years for the date of a streamgage's latest reading, those USGS gives: all of PCTS for a
    long record, fewer for a short one, none ({}) for one too new to rank."""
    row = (FLOW_STATS.get(g["site_id"], {}).get("doy") or {}).get(g["time"][5:10])
    return {p: v for p, v in zip(PCTS, row or []) if is_num(v)} if is_num(g["pctl"]) else {}


def flow_usual(g):
    """The median flow of past years for the date; None for a streamgage too new to rank."""
    return flow_past(g).get(50)


def miles_between(lon1, lat1, lon2, lat2):
    """Great-circle distance, as in the page's county card (site/js/features/glance.js), so both name the same gage."""
    a = (math.sin(math.radians(lat2 - lat1) / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2))
         * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 2 * 3958.8 * math.asin(math.sqrt(a))


def gages_around(place):
    """[(miles, gage)] of every streamgage by distance from a county's center, the nearest first."""
    placed = [g for g in GAGES if is_num(g.get("lon")) and is_num(g.get("lat"))]
    return sorted(((miles_between(place["cx"], place["cy"], g["lon"], g["lat"]), g) for g in placed), key=lambda m: m[0])


def miles_text(miles):
    return f"{round(miles)} mile{'' if round(miles) == 1 else 's'}"


def gage_year(g):
    """The year of daily flow of one streamgage with its normal range (section 9c), or {} when it has no reading."""
    year = (HYDRO_FILES.get(f"hydro/{g['site_no']}.json") or {}).get("daily") or {}
    return year if any(map(is_num, year.get("values", []))) else {}


def lowest_of(gages):
    """The streamgage lowest against its own past, one too new to rank only when all are. Of several equally low the one
    that usually carries the most water (the notebook's featured_site takes the first, which can be a city drain)."""
    return min(gages, key=lambda g: (g["pctl"] if is_num(g["pctl"]) else 101, -(flow_usual(g) or 0)))


def county_gage(gages):
    """The streamgage a county's chart and paragraph follow: its lowest with a year of daily flow (as featured_site)."""
    return lowest_of([g for g in gages if gage_year(g)] or gages)


# ---------------------------------------------------------------- the chart's data
def flow_dot(g):
    """One streamgage for the chart: its rank for the date, its reading and its usual flow, as on the map, and the lowest
    and highest percentile known for the date (`known`, see rank_words)."""
    past = flow_past(g)
    return {"site_no": g["site_no"], "name": g["name"], "fips": g["fips"], "county": g["county"], "pctl": g["pctl"],
            "flow": g["flow"], "usual": three_digits(flow_usual(g)), "known": [min(past), max(past)] if past else None}


def nearest_ranked(place):
    """The streamgages around a county without one, the nearest first, up to the third with a rank: the chart names
    those, and says so when a nearer one is too new to rank."""
    around = gages_around(place)
    ranked = [i for i, (_, g) in enumerate(around) if is_num(g["pctl"])]
    last = ranked[:FLOW_NEAREST][-1] + 1 if ranked else FLOW_NEAREST
    return [{"site_no": g["site_no"], "miles": round(miles)} for miles, g in around[:last]]


def county_flow_file(place):
    """dock/flow/<fips>.json: the county's streamgages and the year of the one its chart follows (`featured`, None when
    no daily flow came for any); for a county without a streamgage, the nearest ones."""
    mine = GAGES_BY_FIPS.get(place["fips"], [])
    g = county_gage(mine) if any(map(gage_year, mine)) else None
    return {"gages": [flow_dot(x) for x in mine], "featured": g["site_no"] if g else None,
            "time": g["time"] if g else None, "year": gage_year(g) if g else {},
            "nearest": [] if mine else nearest_ranked(place)}


FLOW_COUNTY = {c["fips"]: county_flow_file(c) for c in COUNTIES}
add_file("dock/flow.json", {"time": FLOW_TIME, "gages": [flow_dot(g) for g in GAGES]})
for _fips, _file in FLOW_COUNTY.items():
    add_file(f"dock/flow/{_fips}.json", _file)


# ---------------------------------------------------------------- words
def is_low(g):
    return is_num(g["pctl"]) and g["pctl"] < FLOW_LOW


def rank_words(g):
    """'lower than in 93 of 100 past years'. The notebook ranks a flow beyond the percentiles USGS gives for the date 4 or
    96. A record of less than about 20 years has no 5th or 95th percentile, so the words go as far as the last one given:
    'lower than in more than 90 of 100 past years' when that is the 10th."""
    pctl, past = g["pctl"], flow_past(g)
    if pctl < 5:
        return f"lower than in more than {100 - min(past)} of 100 past years"
    if pctl > 95:
        return f"higher than in more than {max(past)} of 100 past years"
    return f"lower than in {100 - pctl} of 100 past years" if pctl < 50 else f"higher than in {pctl} of 100 past years"


def rank_line(g):
    """A streamgage's rank in words. A dry creek gets none: no flow is as low as in every other dry year, often many."""
    return rank_words(g) if g["flow"] > 0 else "no flow now"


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
        if g["flow"] <= 0 and flow_past(g).get(FLOW_LOW) == 0:
            return "No flow is common on this date."      # ranked low, yet as in many past years: no drop to date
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


def enough_years(gages):
    """What to add to a count of the ranked streamgages among `gages` when some have too short a record to be ranked."""
    return "" if all(is_num(g["pctl"]) for g in gages) else " with enough past years"


def state_flow_take():
    if not FLOW_RANKED:
        return "Streamflow is not available today. See Sources."
    parts, regions = [], flow_regions()
    if regions:
        dry, (n, low, _) = max(regions.items(), key=lambda r: (r[1][1] / r[1][0], r[1][0]))
        wet, (m, _, high) = max(regions.items(), key=lambda r: (r[1][2] / r[1][0], r[1][0]))
        lowest = f"lowest in {dry} ({low} of {n} streamgages below normal)" if low else ""
        highest = f"highest in {wet} ({high} of {m} above)" if high else ""
        if lowest or highest:
            parts.append(f"Rivers are {' and '.join(filter(None, (lowest, highest)))}.")
    now = 100 * sum(map(is_low, FLOW_RANKED)) / len(FLOW_RANKED)
    then = FLOW_SHARES.get(to_date(FLOW_TIME) - dt.timedelta(weeks=4))
    if then is not None:
        worst = max(FLOW_SHARES, key=FLOW_SHARES.get)
        peak = (f"; the year's peak was {round(FLOW_SHARES[worst])}%, in {part_of_month(worst)}"
                if FLOW_SHARES[worst] >= max(now, then) + 3 else "")
        parts.append(f"Four weeks ago {round(then)}% were below normal{peak}.")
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
    state = f"is {percentile_class(nearest['pctl']).lower()}" if is_num(nearest["pctl"]) else "has too short a record to compare"
    near = f"The nearest, {nearest['name']} ({miles_text(miles)}), {state}."
    enough = enough_years([g for m, g in around if m <= reach])
    return (f"Within {reach} miles of the center of the county, {count} streamgages{enough} "
            f"{'is' if low == 1 else 'are'} below normal. {near}" if within else near)


def flow_take(place):
    if place is None:
        return state_flow_take()
    if not GAGES:
        return "Streamflow is not available today. See Sources."
    gages = GAGES_BY_FIPS.get(place["fips"], [])
    if not gages:
        return around_take(place)
    g, ranked = county_gage(gages), [x for x in gages if is_num(x["pctl"])]
    n, enough = len(ranked), enough_years(gages)
    flow = f"{flow_text(g['flow'])} cubic feet per second" if g["flow"] > 0 else "no flow now"
    as_low = sum(1 for x in ranked if x["pctl"] == g["pctl"])
    if n > 1 and any(map(is_low, ranked)) and g["pctl"] == min(x["pctl"] for x in ranked):
        # "Lowest" is against each river's own past, never the least water: that is said first.
        usual = usual_words(g, None)
        text = (f"Compared with its own past, {g['name']} is {'among the' if as_low > 1 else 'the'} lowest of {n} "
                f"streamgages{enough}: {flow}{f', when {usual}' if usual else ''}.")
    else:
        usual = usual_words(g, day_text(g["time"]))
        text = f"{g['name']} {'is flowing at' if g['flow'] > 0 else 'has'} {flow}{f', when {usual}' if usual else ''}."
        if n > 1 and not any(map(is_low, ranked)):
            text = f"{'Both' if n == 2 else f'All {n}'} streamgages{enough} are at normal or above. {text}"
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
        # How many are below normal is in the headline and the chart, so it is not repeated here.
        rows = [(f"Streamgages reporting, {FLOW_DAY}", str(len(GAGES)), False),
                ("With enough past years to compare", str(len(FLOW_RANKED)), False),
                ("Flow over the last 7 days", f"↓ {down} down, ↑ {up} up", False),
                ("Counties with no streamgage", str(sum(1 for c in COUNTIES if c["fips"] not in GAGES_BY_FIPS)), False)]
        return panel_html(head_html("Streams across Missouri"), rows_html(rows), big_low_rivers())
    gages = GAGES_BY_FIPS.get(place["fips"], [])
    if not gages:
        names = {c["fips"]: c["county_name"] for c in COUNTIES}
        return panel_html(head_html(f"Streamgages nearest to {place['county_name']}"), "".join(
            gage_block(g, f"{names[g['fips']]}, {miles_text(m)} from the center of {place['county_name']}")
            for m, g in gages_around(place)[:FLOW_NEAREST]))
    lowest_first = sorted(gages, key=lambda g: (not is_num(g["pctl"]), g["pctl"] if is_num(g["pctl"]) else 0, g["name"]))
    return panel_html(head_html(f"Streamgages in {place['county_name']} ({len(gages)})"), "".join(map(gage_block, lowest_first)))


# ---------------------------------------------------------------- the map's hover box
def flow_hover(place):
    gages = GAGES_BY_FIPS.get(place["fips"], [])
    if not GAGES:
        return []
    if not gages:
        miles, g = gages_around(place)[0]
        return ["No streamgage in the county",
                f"Nearest to its center: {g['name']}, {miles_text(miles)}, {percentile_class(g['pctl']).lower()}"]
    ranked = [g for g in gages if is_num(g["pctl"])]
    if not ranked:
        return [f"{gages[0]['name']}: too short a record to rank"]
    lowest = lowest_of(ranked)
    if len(gages) == 1:
        return [lowest["name"], f"{percentile_class(lowest['pctl'])}: {rank_line(lowest)}"]
    low = sum(map(is_low, ranked))
    return [f"{low} of {len(gages)} streamgages below normal",
            *([f"Lowest: {lowest['name']}, {percentile_class(lowest['pctl']).lower()}"] if low else [])]


tailor_view("flow", take=flow_take, numbers=flow_numbers, hover=flow_hover,
            hover_what=f"Streamflow vs normal, {FLOW_DAY}" if FLOW_DAY else "Streamflow vs normal")
