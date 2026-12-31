# ---------------------------------------------------------------- Soil moisture and evaporative demand: a page about each
# Everything these two views say, about their own dataset (tailor_view), and the data of their bottom charts
# (site/js/dock/soil.js and eddi.js).
#
# Soil moisture: every county's map area in each class of the map (grid_shares), and its rank from driest to wettest.
# Evaporative demand: NOAA publishes the index of the map (the past 2 weeks) for other lengths of time too, all ending on
# the same day. Eight of them, from the past 12 months to the past week, show whether the air's thirst is speeding up.
#
# Readings (decisions, Dec 31 2026):
# - "Driest" means the largest share of the county in the driest 10% for the date, the measure of the page's headline.
#   Equal counties are ordered by their share in the driest 5%, then 20%, 30% and 70%; counties equal in all of them
#   share a rank.
# - A county's class ("5th-10th percentile") is the notebook's: the median of its map cells (SOIL).
# - An index value is a z-score; its percentile is the normal distribution's (eddi_percentile, f_scorecard.py), cut down,
#   not rounded, so "90" always lies in the map's 90th-95th class.
# - "Speeding up" means the past week is at least one map class (0.4 of the z-score: 0.842, 1.282, 1.645, 2.054) above the
#   past 4 weeks; "easing", as far below.
EDDI_LADDER_URL = "https://www.ncei.noaa.gov/pub/data/nidis/geotiff/eddi/EDDI_{}.tif"
EDDI_LADDER = [("12mn", "12 months"), ("09mn", "9 months"), ("06mn", "6 months"), ("12wk", "12 weeks"), ("08wk", "8 weeks"),
               ("04wk", "4 weeks"), ("02wk", "2 weeks"), ("01wk", "week")]
EDDI_STEP = 0.4            # of the z-score: about one class of the map
EDDI_HIGH_Z = 0.842        # z-score of the 80th percentile, where the map's "high" classes begin (eddi_k_class)
REGION_MIN = 5             # counties a part of the state needs to be named as the driest or wettest
WINTER = (11, 12, 1, 2)    # months in which plants and air take little water in Missouri


def part_words(percent):
    """'all', 'none', 'less than 1%' or '88%' of something."""
    return "all" if percent >= 99.95 else "none" if percent < 0.05 else "less than 1%" if percent < 0.5 else \
        "almost all" if percent >= 99.5 else f"{round(percent)}%"


def cap1(text):
    return text[:1].upper() + text[1:]


def rank_words(value, values, top, bottom, from_top):
    """('40th driest', 0): the place of a value among all and how many others share it. top is the word for the largest
    values, bottom for the smallest. Counted from the nearer end, or always from the top with from_top: a county that
    is itself dry is "82nd driest", never "34th wettest"."""
    above, below = sum(1 for v in values if v > value), sum(1 for v in values if v < value)
    n, word = (above + 1, top) if from_top or above <= below else (below + 1, bottom)
    return f"{'' if n == 1 else ordinal(n) + ' '}{word}", len(values) - above - below - 1


def rank_text(words, tied, count, unit=""):
    """'40th driest of 115', 'Wettest of 115 counties (tied with 3)' (unit " counties")."""
    return cap1(f"{words} of {count}{unit}" + (f" (tied with {tied})" if tied else ""))


def area_word(place):
    """'the county', or 'the city' for St. Louis City, which is its own county."""
    return "the city" if place["county_name"].endswith(" City") else "the county"


def map_regions():
    """The parts of the state with REGION_MIN counties or more: {'south-central Missouri': [county, ...]}."""
    parts = {}
    for c in COUNTIES:
        parts.setdefault(region_name([c["fips"]]), []).append(c)
    return {name: cs for name, cs in parts.items() if len(cs) >= REGION_MIN}


def region_shares(view, last_class):
    """Percent of each part of the state's map area in the view's classes 0 to last_class: {region name: percent}."""
    grid, cells = view_grid(view), cells_by_county(COUNTIES)
    if grid is None:
        return {}
    out = {}
    for name, counties in map_regions().items():
        values = np.concatenate([grid.ravel()[cells[c["fips"]]] for c in counties])
        values = values[values >= 0]
        if len(values):
            out[name] = 100.0 * float(np.mean(values <= last_class))
    return out


# ---------------------------------------------------------------- soil moisture
def soil_dryness(shares):
    """What counties are ranked by: percent of the county in the driest 10%, then 5%, 20%, 30% and 70%."""
    s5, s10, s20, s30, s70 = (round(sum(shares[:k]), 1) for k in range(1, 6))
    return s10, s5, s20, s30, s70


def soil_ranking():
    """The counties from the driest to the wettest: [{fips, rank (1 + the number of drier counties), words ("40th
    driest"), tied (how many others share the rank), driest10 (percent of the county in the driest 10%), shares}]."""
    rows = [(c, grid_shares("soil", c)) for c in COUNTIES]
    rows = [(c, shares, soil_dryness(shares)) for c, shares in rows if shares]
    rows.sort(key=lambda r: ([-v for v in r[2]], r[0]["county"]))
    keys = [key for _, _, key in rows]
    out = []
    for c, shares, key in rows:
        words, tied = rank_words(key, keys, "driest", "wettest", from_top=sum(shares[:4]) >= 50)
        out.append({"fips": c["fips"], "rank": 1 + sum(1 for k in keys if k > key), "words": words, "tied": tied,
                    "driest10": key[0], "shares": shares})
    return out


SOIL_RANKING = soil_ranking()
SOIL_RANK = {r["fips"]: r for r in SOIL_RANKING}
SOIL_REGIONS = region_shares("soil", 1)          # percent of each part of the state in the driest 10%
SOIL_STATE = grid_shares("soil")


def soil_rank_text(row, unit=""):
    return rank_text(row["words"], row["tied"], len(SOIL_RANKING), unit)


def soil_end(rows):
    """The first counties of a list sorted from one end: 'Douglas, Wright, Ralls'; all that share the first rank when
    they are three or four, and only their number when they are more."""
    names = [BY_FIPS[r["fips"]]["county"] for r in rows if r["rank"] == rows[0]["rank"]]
    if len(names) > 4:
        return f"{len(names)} counties tied"
    return ", ".join(sorted(names) if len(names) >= 3 else [BY_FIPS[r["fips"]]["county"] for r in rows[:3]])


def soil_take(place):
    if not SOIL_RANKING:
        return "Soil moisture is not available today. See Sources."
    if place is None:
        text = "The map covers the top 3 feet of ground, where most roots are."
        dry, wet = max(SOIL_REGIONS, key=SOIL_REGIONS.get), min(SOIL_REGIONS, key=SOIL_REGIONS.get)
        if SOIL_REGIONS[dry] >= 0.5:
            text += (f" It is driest in {dry}, where {part_words(SOIL_REGIONS[dry])} of the soil is in its driest 10%"
                     f" for the date. In {wet}, {part_words(SOIL_REGIONS[wet])} is.")
        else:
            text += " No part of the state has much soil in its driest 10% for the date."
        return text
    row, area = SOIL_RANK.get(place["fips"]), area_word(place)
    if not row:
        return f"The soil moisture map has no values in {place['county_name']}."
    driest, below, wetter = row["driest10"], sum(row["shares"][:4]), row["shares"][5]
    if driest:
        text = (f"In {part_words(driest)} of {area} the soil is drier than in 9 of 10 years for the date. Statewide, that"
                f" is {part_words(sum(SOIL_STATE[:2]))}.")
    elif below >= 0.05:
        text = f"In {part_words(below)} of {area} the soil is drier than normal for the date, but none is in its driest 10%."
    else:
        text = f"No part of {area} has soil that is drier than normal for the date."
    if driest >= 50:
        text += " Ground this dry soaks up much of the next rain before it reaches streams, ponds and wells."
    elif wetter >= 50:
        text += f" In {part_words(wetter)} of it the soil is wetter than normal, so there is water in the ground to draw on."
    return text


def soil_numbers(place):
    name = "Missouri" if place is None else place["county_name"]
    head = head_html(f"Soil moisture in {name}")
    if not SOIL_RANKING:
        return panel_html(head, empty_html("Soil moisture is not available today. See Sources."))
    day = f", {day_text(SOIL_DATE)}" if SOIL_DATE else ""
    if place is None:
        whole = sum(1 for r in SOIL_RANKING if r["driest10"] == 100)
        none = sum(1 for r in SOIL_RANKING if r["driest10"] == 0)
        # headline.js reads the first row by its label
        rows = [(f"Soil moisture driest 10%{day}", f"{sum(1 for v in SOIL.values() if v <= 2)} counties", False),
                ("Counties with all their soil in the driest 10%", str(whole), False),
                ("Counties with none in the driest 10%", str(none), False)]
        ends = [("Driest", soil_end(SOIL_RANKING), False), ("Wettest", soil_end(SOIL_RANKING[::-1]), False)]
        # two tables: the long names in the second would squeeze the labels of the first
        return panel_html(head, shares_html("soil"), rows_html(rows), rows_html(ends),
                          small_html("The first row counts counties whose middle (median) value is in the driest 10%."))
    row, k = SOIL_RANK.get(place["fips"]), SOIL.get(place["fips"])
    if not row:
        return panel_html(head, empty_html(f"The soil moisture map has no values in {place['county_name']}."))
    rows = [(f"Soil moisture, 0-100 cm{day}", f"{SPORT_LABELS[k]} percentile" if k is not None else NA,
             k is not None and k <= 2),                                    # headline.js reads this row by its label
            ("Rank among counties", soil_rank_text(row), False),
            (f"Share of {area_word(place)} in the driest 10%", cap1(part_words(row["driest10"])), False),
            ("Share of Missouri in the driest 10%", cap1(part_words(sum(SOIL_STATE[:2]))), False)]
    rule = small_html("Red: driest 10% for the date.") if rows[0][2] else ""
    return panel_html(head, shares_html("soil", place), rows_html(rows), rule)


def soil_hover(place):
    row = SOIL_RANK.get(place["fips"])
    if not row:
        return ["No soil moisture values here"]
    return [f"{cap1(part_words(row['driest10']))} of {area_word(place)} in the driest 10%", soil_rank_text(row, " counties")]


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


def eddi_cut(z):
    """Percentile of a z-score, cut down to 0.1."""
    return math.floor(10 * eddi_percentile(z)) / 10


def eddi_years(z):
    """'93 of 100 years': in how many years of 100 the demand was lower at this time of year."""
    return f"{math.floor(eddi_cut(z))} of 100 years"


def eddi_turn(zs):
    """'up', 'down' or 'steady': the past week against the past 4 weeks."""
    change = round(zs[WEEK] - zs[FOUR_WEEKS], 2)
    return "up" if change >= EDDI_STEP else "down" if change <= -EDDI_STEP else "steady"


def eddi_take(place):
    text = "Evaporative demand is how hard the air pulls water out of soil, plants and ponds."
    if not EDDI:
        return text + " It is not available today. See Sources."
    if place is None:
        means = {name: mean_of([EDDI.get(c["fips"]) for c in counties]) for name, counties in map_regions().items()}
        means = {name: z for name, z in means.items() if z is not None}
        text += (f" In these 2 weeks it was strongest for the season in {max(means, key=means.get)} and weakest in"
                 f" {min(means, key=means.get)}.")
        high = mean_of(EDDI.values()) >= EDDI_HIGH_Z
    else:
        z, k = EDDI.get(place["fips"]), SOIL.get(place["fips"])
        high = is_num(z) and z >= EDDI_HIGH_Z
        if high and k is not None:
            text += (" The soil here is already in its driest 10% for the date, so it has little water left to give." if k <= 2
                     else " The soil here is already drier than normal, so this adds to the strain." if k <= 4
                     else " The soil here is not dry, so there is water to spare.")
        elif is_num(z):
            text += (" Here it was somewhat higher than usual for the season." if eddi_percentile(z) >= 60
                     else " Here it was lower than usual for the season." if eddi_percentile(z) < 40
                     else " Here it was about usual for the season.")
    if high and to_date(EDDI_DATE).month in WINTER:
        text += " Winter air takes far less water than summer air, so the drying is slow."
    return text


def eddi_numbers(place):
    name = "Missouri" if place is None else place["county_name"]
    head = head_html(f"Evaporative demand in {name}")
    ends = []
    if place is None:
        order = sorted(EDDI, key=lambda f: (-EDDI[f], BY_FIPS[f]["county"]))
        by_fips = lambda fips: ", ".join(BY_FIPS[f]["county"] for f in fips) or NA
        signals = [flash_signal(c["fips"]) for c in COUNTIES]
        counties = [LADDER[f] for f in LADDER if f != STATE_FIPS]
        rows = [("Counties with high demand",
                 f"{sum(1 for z in EDDI.values() if z >= EDDI_HIGH_Z)} of {len(EDDI)}" if EDDI else NA, False),
                ("Counties where it rose in the past week",
                 f"{sum(1 for zs in counties if eddi_turn(zs) == 'up')} of {len(counties)}" if counties else NA, False),
                ("Counties with a flash drought signal", str(signals.count("Signal present")) if EDDI or SOIL else NA, False)]
        ends = [("Strongest", by_fips(order[:3]), False), ("Weakest", by_fips(order[:-4:-1]), False)]
    else:
        z, zs = EDDI.get(place["fips"]), LADDER.get(place["fips"])
        rows = [("County average, 2 weeks", f"above {eddi_years(z)}" if is_num(z) else NA, False),
                ("Past week", f"above {eddi_years(zs[WEEK])}" if zs else NA, False),
                ("Rank among counties",
                 rank_text(*rank_words(z, list(EDDI.values()), "strongest", "weakest", from_top=z >= EDDI_HIGH_Z), len(EDDI))
                 if is_num(z) else NA, False),
                ("Flash drought signal", flash_signal(place["fips"]), False)]
    note = small_html("Flash drought signal: high demand over dry soil, or a sudden jump in drought level.")
    return panel_html(head, shares_html("eddi", place), rows_html(rows), rows_html(ends) if ends else "", note)


def eddi_hover(place):
    z, zs = EDDI.get(place["fips"]), LADDER.get(place["fips"])
    return [f"County average: above {eddi_years(z)}" if is_num(z) else "No values for this county",
            f"Past week: above {eddi_years(zs[WEEK])}" if zs else None]


tailor_view("eddi", take=eddi_take, numbers=eddi_numbers, hover=eddi_hover,
            hover_what="Evaporative demand" + (f", 2 weeks to {day_text(EDDI_DATE)}" if EDDI_DATE else ""))
add_file("dock/eddi.json", {"date": LADDER_DATE, "windows": result("eddi_ladder", "windows", []),
                            "places": {f: {"pct": [eddi_cut(z) for z in zs], "turn": eddi_turn(zs)} for f, zs in LADDER.items()}})
add_source(("eddi_ladder",), "Evaporative demand, past 12 months to past week", "National Oceanic and Atmospheric "
           "Administration, Climate Prediction Center (Evaporative Demand Drought Index)", "Daily",
           lambda: (LADDER_DATE, 4, f"To {day_text(LADDER_DATE)}") if LADDER_DATE else (None, 4, NA))
