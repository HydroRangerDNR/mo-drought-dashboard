# ---------------------------------------------------------------- Soil moisture and evaporative demand: a page about each
# Everything these two views say, about their own dataset (tailor_view), and the data of their bottom charts
# (site/js/dock/soil.js and eddi.js).
#
# Soil moisture: every county's map area in each class of the map, and its rank by the share in the driest 10%.
# Evaporative demand: NOAA publishes the index of the map (the past 2 weeks) for other lengths of time too, all ending on
# the same day. Eight of them, from the past 12 months to the past week, show whether the air's thirst is speeding up.
#
# Readings (decisions, Dec 31 2026):
# - Counties are ranked by one plain measure, the share of the county in the driest 10% for the date, and the page always
#   names it. It never calls a county "the driest": the map compares each place with its own past, and by the notebook's
#   class of a county (the median of its map cells, SOIL, "5th-10th percentile") the order is another one.
# - Shares are counted from the map cells and rounded once. (Two class shares, each rounded, can add up to a point off.)
# - An index value is a z-score; its percentile is the normal distribution's (eddi_percentile, f_scorecard.py), cut down,
#   not rounded, so "90" always lies in the map's 90th-95th class.
# - "Rising" means at least one map class (0.4 of the z-score: 0.842, 1.282, 1.645, 2.054) higher; "easing", as far lower.
#   The chart's title and the count of counties compare the past week with the past 4 weeks; a county's paragraph compares
#   it with the 2 weeks on the map, and speaks of a rise or fall only when the title does too.
EDDI_LADDER_URL = "https://www.ncei.noaa.gov/pub/data/nidis/geotiff/eddi/EDDI_{}.tif"
EDDI_LADDER = [("12mn", "12 months"), ("09mn", "9 months"), ("06mn", "6 months"), ("12wk", "12 weeks"), ("08wk", "8 weeks"),
               ("04wk", "4 weeks"), ("02wk", "2 weeks"), ("01wk", "week")]
EDDI_STEP = 0.4            # of the z-score: about one class of the map
EDDI_HIGH_Z = 0.842        # z-score of the 80th percentile, where the map's "high" classes begin (eddi_k_class)
REGION_MIN = 5             # counties a part of the state needs to be named in a paragraph
WINTER = (11, 12, 1, 2)    # months in which plants and air take little water in Missouri
MAX_TIED = 4               # counties that share a first place are named up to this many, else counted


def part_words(percent):
    """'all', 'none', 'less than 1%' or '88%' of something."""
    return "all" if percent >= 99.95 else "none" if percent < 0.05 else "less than 1%" if percent < 0.5 else \
        "almost all" if percent >= 99.5 else f"{round(percent)}%"


def cap1(text):
    return text[:1].upper() + text[1:]


def county_word(place):
    """'the county', or 'the city' for St. Louis City, which is its own county."""
    return "the city" if place["county_name"].endswith(" City") else "the county"


def end_names(values, largest=True):
    """The counties at one end of {fips: value}: 'Douglas, Wright, Ralls'. Never a part of a tie: fewer than three when
    the next ones are tied, all that share the first place when they are MAX_TIED or fewer, else 'N counties tied'."""
    order = sorted(values, key=lambda f: (-values[f] if largest else values[f], BY_FIPS[f]["county"]))
    clear = next((n for n in (3, 2, 1) if n >= len(order) or values[order[n - 1]] != values[order[n]]), 0)
    names = [BY_FIPS[f]["county"] for f in order[:clear] or [f for f in order if values[f] == values[order[0]]]]
    return ", ".join(names) if len(names) <= MAX_TIED else f"{len(names)} counties tied"


def map_regions():
    """The parts of the state with REGION_MIN counties or more: {'south-central Missouri': [county, ...]}."""
    parts = {}
    for c in COUNTIES:
        parts.setdefault(region_name([c["fips"]]), []).append(c)
    return {name: cs for name, cs in parts.items() if len(cs) >= REGION_MIN}


# ---------------------------------------------------------------- soil moisture
def soil_cell_counts():
    """{fips: [map cells in each class of the soil map, driest first]} for the counties the map has values in."""
    grid = view_grid("soil")
    if grid is None:
        return {}
    out = {}
    for fips, cells in cells_by_county(COUNTIES).items():
        values = grid.ravel()[cells]
        if (values >= 0).any():
            out[fips] = np.bincount(values[values >= 0], minlength=len(VIEW_CLASSES["soil"])).tolist()
    return out


def first_classes(counts, k):
    """Percent of the cells in the first k classes of [cells per class]."""
    return 100.0 * sum(counts[:k]) / sum(counts)


def soil_ranking(cell_counts):
    """The counties by their share in the driest 10%, largest first: [{fips, rank (1 + the counties with a larger share),
    tied (how many others have the same share), percent (the share, a whole number), driest10 (to 0.001, so that shares
    close to each other stay apart), shares (percent in each class)}]. Equal counties stand in the order of their shares
    in the driest 5%, 20%, 30% and 70%."""
    rows = []
    for fips, counts in cell_counts.items():
        s5, s10, s20, s30, s70 = (first_classes(counts, k) for k in range(1, 6))
        rows.append(([-s10, -s5, -s20, -s30, -s70], BY_FIPS[fips]["county"], fips, s10))
    rows.sort()
    dry = [s10 for *_, s10 in rows]
    return [{"fips": fips, "rank": 1 + sum(1 for v in dry if v > s10), "tied": dry.count(s10) - 1, "percent": round(s10),
             "driest10": round(s10, 3), "shares": grid_shares("soil", BY_FIPS[fips])} for _, _, fips, s10 in rows]


SOIL_CELLS = soil_cell_counts()
SOIL_RANKING = soil_ranking(SOIL_CELLS)
SOIL_RANK = {r["fips"]: r for r in SOIL_RANKING}


def soil_region_shares():
    """Percent of the soil that is in its driest 10% in each part of the state: {'central Missouri': 67.6}."""
    parts = {name: [SOIL_CELLS[c["fips"]] for c in counties if c["fips"] in SOIL_CELLS]
             for name, counties in map_regions().items()}
    return {name: first_classes([sum(k) for k in zip(*counts)], 2) for name, counts in parts.items() if counts}


def soil_state_share():
    """Percent of Missouri's map cells in the driest 10%; None without a map."""
    grid = view_grid("soil")
    return None if grid is None else 100.0 * float(np.mean(grid[grid >= 0] <= 1))


SOIL_REGIONS = soil_region_shares()
SOIL_STATE = soil_state_share()


def soil_standing(row):
    """The county's place by that share, for the card: '40th of 115', '1st, tied with 26', 'Last, tied with 33'."""
    place = "Last" if row["driest10"] == 0 else ordinal(row["rank"])
    return f"{place}, tied with {row['tied']}" if row["tied"] else f"{place} of {len(SOIL_RANKING)}"


def soil_compared(row):
    """The same in a sentence of the hover box: '40th most of 115 counties', 'As in 26 other counties' (all or none)."""
    count = len(SOIL_RANKING)
    if row["driest10"] in (0, 100) and row["tied"]:
        return "As in every other county" if row["tied"] == count - 1 else \
            f"As in {row['tied']} other {'county' if row['tied'] == 1 else 'counties'}"
    place = "the" if row["rank"] == 1 else ordinal(row["rank"])
    return cap1(f"{'tied for ' if row['tied'] else ''}{place} most of {count} counties")


def soil_take(place):
    if not SOIL_RANKING:
        return "Soil moisture is not available today. See Sources."
    if place is None:
        text = "The map covers the top 3 feet of ground, where most roots are."
        dry, wet = max(SOIL_REGIONS, key=SOIL_REGIONS.get), min(SOIL_REGIONS, key=SOIL_REGIONS.get)
        if part_words(SOIL_REGIONS[wet]) == "all":      # as in the worst weeks of a great drought
            text += " All of the soil, in every part of the state, is in its driest 10% for the date."
        elif SOIL_REGIONS[dry] >= 0.5:
            text += (f" It is driest in {dry}, where {part_words(SOIL_REGIONS[dry])} of the soil is in its driest 10% for"
                     f" the date. In {wet}, {part_words(SOIL_REGIONS[wet])} is.")
        else:
            text += " No part of the state has much soil in its driest 10% for the date."
        return text
    row, area = SOIL_RANK.get(place["fips"]), county_word(place)
    if not row:
        return f"The soil moisture map has no values in {place['county_name']}."
    # The county's own share in the driest 10% is the chart's title, so it is not said here again.
    counts = SOIL_CELLS[place["fips"]]
    below, wetter = first_classes(counts, 4), 100.0 - first_classes(counts, 5)
    state = part_words(SOIL_STATE)
    if row["driest10"]:
        region = region_name([place["fips"]])
        near = f"In {region}, {part_words(SOIL_REGIONS[region])} of the soil is" if region in SOIL_REGIONS else ""
        text = '"Driest 10%" means drier than in 9 of 10 years for the date. ' + \
            (f"{near} that dry. Statewide, {state} is." if near else f"Statewide, {state} of the soil is that dry.")
        if row["driest10"] >= 50:
            return text + " Ground this dry soaks up much of the next rain before it reaches streams, ponds and wells."
        return text + f" In {part_words(below)} of {area} the soil is drier than normal."
    if below:
        return (f"In {part_words(below)} of {area} the soil is drier than normal for the date, but none is in its driest"
                f" 10%. Statewide, {state} is.")
    text = f"No part of {area} has soil that is drier than normal for the date."
    if wetter >= 50:
        text += f" In {part_words(wetter)} of it the soil is wetter than normal."
    return text + f" Statewide, {state} of the soil is in its driest 10%."


def soil_numbers(place):
    head = head_html(f"Soil moisture in {'Missouri' if place is None else place['county_name']}")
    if not SOIL_RANKING:
        return panel_html(head, empty_html("Soil moisture is not available today. See Sources."))
    day = f", {day_text(SOIL_DATE)}" if SOIL_DATE else ""
    if place is None:
        dry = sum(1 for v in SOIL.values() if v <= 2)
        # headline.js reads this row by its label
        rows = [(f"Soil moisture driest 10%{day}", f"{dry} {'county' if dry == 1 else 'counties'}", False)]
        darkest = {f: first_classes(counts, 1) for f, counts in SOIL_CELLS.items()}
        wettest = {f: 100.0 - first_classes(counts, 5) for f, counts in SOIL_CELLS.items()}
        ends = [("Most in the driest 5%", end_names(darkest) if max(darkest.values()) > 0 else "No county", False),
                ("Most wetter than normal", end_names(wettest) if max(wettest.values()) > 0 else "No county", False)]
        # two tables: the long names in the second would squeeze the label of the first
        rule = small_html("The first row counts the counties where the middle of all the map's values is in the driest 10%.")
        return panel_html(head, shares_html("soil"), rows_html(rows), rows_html(ends), rule)
    row, k = SOIL_RANK.get(place["fips"]), SOIL.get(place["fips"])
    if not row:
        return panel_html(head, empty_html(f"The soil moisture map has no values in {place['county_name']}."))
    rows = [(f"Soil moisture, 0-100 cm{day}", f"{SPORT_LABELS[k]} percentile" if k is not None else NA,
             k is not None and k <= 2)]                                    # headline.js reads this row by its label
    if row["tied"] < len(SOIL_RANKING) - 1:
        rows.append(("Rank by share in the driest 10%", soil_standing(row), False))
    rule = small_html("Red: driest 10% for the date.") if rows[0][2] else ""
    return panel_html(head, shares_html("soil", place), rows_html(rows), rule)


def soil_hover(place):
    row = SOIL_RANK.get(place["fips"])
    if not row:
        return ["No soil moisture values here"]
    share = {0: "None", 100: "All"}.get(row["driest10"], f"{row['percent']}%")
    return [f"{share} of {county_word(place)} in the driest 10%", soil_compared(row)]


tailor_view("soil", take=soil_take, numbers=soil_numbers, hover=soil_hover,
            hover_what="Soil moisture percentile for the date" + (f", {day_text(SOIL_DATE)}" if SOIL_DATE else ""))
add_file("dock/soil.json", {"date": SOIL_DATE, "counties": SOIL_RANKING})


# ---------------------------------------------------------------- evaporative demand
def fetch_eddi_ladder(counties):
    """The index for each length of time in EDDI_LADDER (z-score) per county: the mean of its sample points, as the
    notebook does for the map's 2 weeks."""
    deadline = time.time() + PLAN_NCEI_TIME_BUDGET
    dates, values = set(), {c["fips"]: [] for c in counties}
    for name, _ in EDDI_LADDER:
        arr, geo, meta = read_geotiff(ncei_get(EDDI_LADDER_URL.format(name), deadline, expect="bytes"))
        dates.add(file_date(meta))
        for c in counties:
            v = grid_value_at(arr, geo, [p[0] for p in c["samples"]], [p[1] for p in c["samples"]])
            values[c["fips"]].append(round(float(np.nanmean(v)), 2) if np.isfinite(v).any() else None)
    if len(dates) != 1:
        raise RuntimeError(f"the EDDI files are from different days: {', '.join(sorted(dates))}")
    have = sum(1 for v in values.values() if None not in v)
    if have < 100:
        raise RuntimeError(f"EDDI for only {have} counties")
    return {"date": dates.pop(), "windows": [text for _, text in EDDI_LADDER], "county": values}


run_source("eddi_ladder", "Evaporative demand, past 12 months to past week (NOAA)", lambda: fetch_eddi_ladder(COUNTIES))
LADDER = {f: v for f, v in (result("eddi_ladder", "county") or {}).items() if None not in v}
LADDER_DATE = result("eddi_ladder", "date")
if LADDER:
    LADDER[STATE_FIPS] = [sum(v[i] for v in LADDER.values()) / len(LADDER) for i in range(len(EDDI_LADDER))]
WEEK, FOUR_WEEKS = -1, -3      # places in EDDI_LADDER
# The ladder and the map are separate downloads: after a failed one, one of them can end on an older day.
PAST_WEEK = "past week" if not LADDER_DATE or LADDER_DATE == EDDI_DATE else f"week to {day_text(LADDER_DATE)}"


def eddi_cut(z):
    """Percentile of a z-score, cut down to 0.1."""
    return math.floor(10 * eddi_percentile(z)) / 10


def thirst_words(z):
    """'thirstier than 93 of 100 years': in how many years of 100 the demand was lower at this time of year. In the map's
    lowest class it is said the other way round: 'less thirsty than 84 of 100 years'."""
    p = eddi_cut(z)
    return f"{f'thirstier than {math.floor(p)}' if p >= 20 else f'less thirsty than {math.floor(100 - p)}'} of 100 years"


def eddi_turn(before, now):
    """'up', 'down' or 'steady': one z-score against another, by the rule at the top."""
    change = round(now - before, 2)
    return "up" if change >= EDDI_STEP else "down" if change <= -EDDI_STEP else "steady"


def eddi_level(z):
    """'high', 'near normal' or 'low': the map's four high classes, its middle one and its lowest one."""
    return "high" if z >= EDDI_HIGH_Z else "low" if z <= -EDDI_HIGH_Z else "near normal"


def eddi_two_weeks(z, week, before):
    """What the 2 weeks on the map were like in a county and how the past week differs (week: None when it ends on another
    day). It ties the map and the headline to the chart's title, so a rise or fall the title does not name (before: the
    past 4 weeks) is left out. Blank when both were high, which the headline says."""
    level, turn = eddi_level(z), eddi_turn(z, week) if week is not None else "steady"
    if week is not None and turn != eddi_turn(before, week):
        turn = "steady"
    if turn == "steady" and level == "high":
        return ""
    text = f" Over the 2 weeks on the map it was {level} here"
    if turn == "up":
        text += ", and it rose further in the past week" if level == "high" else \
            f", but it rose{' to high' if eddi_level(week) == 'high' else ''} in the past week"
    elif turn == "down":
        text += f", {'but' if level == 'high' else 'and'} it fell in the past week"
    return text + "."


def eddi_take(place):
    text = "Evaporative demand is how hard the air pulls water from soil and plants."
    if not EDDI:
        return text + " It is not available today. See Sources."
    winter = " Winter air takes far less water than summer air, so the drying is slow." \
        if to_date(EDDI_DATE).month in WINTER else ""
    if place is None:
        means = {name: mean_of([EDDI.get(c["fips"]) for c in counties]) for name, counties in map_regions().items()}
        means = {name: z for name, z in means.items() if z is not None}
        strong, weak = max(means, key=means.get), min(means, key=means.get)
        if means[strong] > means[weak]:
            text += f" In these 2 weeks it was strongest for the season in {strong} and weakest in {weak}."
        return text + (winter if mean_of(EDDI.values()) >= EDDI_HIGH_Z else "")
    z, k = EDDI.get(place["fips"]), SOIL.get(place["fips"])
    if z is None:
        return text + f" The map has no values in {place['county_name']}."
    zs = LADDER.get(place["fips"]) if LADDER_DATE == EDDI_DATE else None
    week, before = (zs[WEEK], zs[FOUR_WEEKS]) if zs else (None, None)
    high = z >= EDDI_HIGH_Z or (week is not None and week >= EDDI_HIGH_Z)
    said = eddi_two_weeks(z, week, before)
    text += said
    if high and k is not None:
        text += (" The soil here is already in its driest 10% for the date, so thirsty air adds to the strain." if k <= 2
                 else " The soil here is already drier than normal, so thirsty air adds to the strain." if k <= 4
                 else f" In most of {county_word(place)} the soil is not drier than normal for the date.")
    return text + (winter if high and not said else "")


def eddi_flash(fips):
    """The notebook's flash drought signal, which needs evaporative demand and soil moisture: 'None' and 'Watch' say
    nothing while one of them is missing (a jump in drought level alone is a signal)."""
    signal = flash_signal(fips)
    return signal if signal == "Signal present" or (EDDI.get(fips) is not None and SOIL.get(fips) is not None) else NA


# in the words of flash_signal (s09_words.py): z-scores 1.282 and 0.842, soil classes up to 10th-20th and 20th-30th
EDDI_FLASH_NOTE = ("Flash drought is drought that forms in weeks. Signal: demand in its top 10% over soil in its driest 20%,"
                   " or drought 2 or more levels worse than 4 weeks ago.")
EDDI_WATCH_NOTE = " Watch: demand in its top 20% over soil in its driest 30%."


def eddi_numbers(place):
    head = head_html(f"Evaporative demand in {'Missouri' if place is None else place['county_name']}")
    if place is None:
        counties = [LADDER[f] for f in LADDER if f != STATE_FIPS]
        rises = sum(1 for zs in counties if eddi_turn(zs[FOUR_WEEKS], zs[WEEK]) == "up")
        signals = sum(1 for c in COUNTIES if flash_signal(c["fips"]) == "Signal present")
        rows = [("Counties with high demand",
                 f"{sum(1 for z in EDDI.values() if z >= EDDI_HIGH_Z)} of {len(EDDI)}" if EDDI else NA, False),
                (f"Counties with a clear rise, {PAST_WEEK} vs 4 weeks",
                 f"{rises} of {len(counties)}" if counties else NA, False),
                ("Counties with a flash drought signal", str(signals) if EDDI and SOIL else NA, False)]
        ends = rows_html([("Strongest", end_names(EDDI), False), ("Weakest", end_names(EDDI, largest=False), False)]
                         ) if EDDI else ""
        return panel_html(head, shares_html("eddi"), rows_html(rows), ends,
                          small_html(f"A clear rise is about one map class or more. {EDDI_FLASH_NOTE}"))
    fips = place["fips"]
    z, zs, flash = EDDI.get(fips), LADDER.get(fips), eddi_flash(fips)
    rows = [("Past 2 weeks, county average", thirst_words(z) if z is not None else NA, False),
            (f"Past week, to {day_text(LADDER_DATE)}" if zs else "Past week", thirst_words(zs[WEEK]) if zs else NA, False),
            ("Rank among counties, 2 weeks", eddi_rank(z) if z is not None else NA, False),
            ("Flash drought signal", flash, False)]
    note = small_html(EDDI_FLASH_NOTE + (EDDI_WATCH_NOTE if flash == "Watch" else ""))
    return panel_html(head, shares_html("eddi", place), rows_html(rows), note)


def eddi_rank(z):
    """'27th strongest of 115', 'Tied for 2nd weakest of 115': counted from the nearer end, but always from the strongest
    for a county with high demand."""
    values = list(EDDI.values())
    above, below = sum(1 for v in values if v > z), sum(1 for v in values if v < z)
    n, word = (above + 1, "strongest") if z >= EDDI_HIGH_Z or above <= below else (below + 1, "weakest")
    return cap1(f"{'tied for ' if values.count(z) > 1 else ''}{'' if n == 1 else ordinal(n) + ' '}{word} of {len(values)}")


def eddi_hover(place):
    z, zs = EDDI.get(place["fips"]), LADDER.get(place["fips"])
    if z is None and not zs:
        return ["No values for this county"]
    return [f"2 weeks: {thirst_words(z) if z is not None else 'not available'}",
            f"{cap1(PAST_WEEK)}: {thirst_words(zs[WEEK]) if zs else 'not available'}"]


tailor_view("eddi", take=eddi_take, numbers=eddi_numbers, hover=eddi_hover,
            hover_what="Evaporative demand" + (f", to {day_text(EDDI_DATE)}" if EDDI_DATE else ""))
# map_date: the chart marks its "2 weeks" as the map's only while both end on the same day
add_file("dock/eddi.json", {"date": LADDER_DATE, "map_date": EDDI_DATE, "windows": result("eddi_ladder", "windows", []),
                            "places": {f: {"pct": [eddi_cut(z) for z in zs], "turn": eddi_turn(zs[FOUR_WEEKS], zs[WEEK])}
                                       for f, zs in LADDER.items()}})
add_source(("eddi_ladder",), "Evaporative demand, past 12 months to past week", "National Oceanic and Atmospheric "
           "Administration, Climate Prediction Center (Evaporative Demand Drought Index, ranked against 1980 to 2021)",
           "Daily",
           lambda: (LADDER_DATE, 4, f"To {day_text(LADDER_DATE)}") if LADDER_DATE else (None, 4, NA))
