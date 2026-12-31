# ---------------------------------------------------------------- the "Drought forecast" view in its own words
# Dec 31, 2026 (Zack: every part of a view must be about its own dataset; "when I'm looking at drought forecasts ...
# it's a bunch of bars"). f_droughtcast.py downloads the USGS River DroughtCast and puts it on the map. This file writes
# what the view says about it, for Missouri and every county: the paragraph, the numbers, the hover box, and the title
# and layout of the bottom chart (dock/dcast.json, drawn by site/js/dock/dcast.js; the forecasts themselves are in
# dcast/sites.json).
#
# "In drought" here means streamflow drought: the most likely flow is among the lowest 20% for the time of year. A week
# without a forecast or a reading is counted nowhere: it is not "no drought". Percentiles only rank and class the
# streamgages; none is ever shown (DECISIONS.md: USGS trained its model on low flows only).
DCAST_REGIONS = [("north", "North", "northern Missouri"), ("central", "Central", "central Missouri"),
                 ("south", "South", "southern Missouri")]     # key, chart label, in a sentence; top to bottom
DCAST_WORST_LISTED = 6             # streamgages named in the statewide numbers
DCAST_STEADY = 5                   # statewide counts that stay within this many streamgages "hold steady"
EARTH_MILES = 3958.8
COMPASS = ["north", "northeast", "east", "southeast", "south", "southwest", "west", "northwest"]


# ---------------------------------------------------------------- arithmetic
def dcast_is_dry(key):
    return key in DCAST_DRIEST_FIRST


def dcast_site_classes(site):
    """The category of each forecast week, None where USGS gives no value."""
    return [dcast_class(p) for p in site["pd"]]


def dcast_dry_weeks(site):
    return sum(1 for key in dcast_site_classes(site) if dcast_is_dry(key))


def dcast_severe_weeks(site):
    return sum(1 for key in dcast_site_classes(site) if key in ("extreme", "severe"))


def dcast_rank(site):
    """Sorts the streamgages driest forecast first: most weeks in drought, then most weeks severe or extreme."""
    return (-dcast_dry_weeks(site), -dcast_severe_weeks(site), mean_of(site["pd"]), site["site_no"])


def dcast_driest_week(site):
    """The forecast week (1 to 13) with the lowest most likely flow for its date."""
    return min((w for w in DCAST_WEEKS if is_num(site["pd"][w - 1])), key=lambda w: site["pd"][w - 1])


def dcast_dry_of(sites, week):
    """(streamgages in drought, streamgages with a value) in one week; week 0 is the observed one."""
    counts = dcast_counts(sites, week)
    return sum(counts[key] for key in DCAST_DRIEST_FIRST), sum(counts.values())


def dcast_peak(sites):
    """The first week with the most streamgages in drought."""
    return max(DCAST_WEEKS, key=lambda w: (dcast_dry_of(sites, w)[0], -w))


def dcast_region(fips):
    """'north', 'central' or 'south', by the notebook's own region words ('northwest Missouri', 'west-central ...')."""
    name = region_name([fips])
    return next((key for key in ("north", "south") if name.startswith(key)), "central")


def dcast_nearest(place):
    """(streamgage, miles, compass direction) of the forecast streamgage nearest to a county's center."""
    def miles_and_bearing(site):
        lat1, lon1, lat2, lon2 = (math.radians(v) for v in (place["cy"], place["cx"], site["lat"], site["lon"]))
        east = math.cos(lat2) * math.sin(lon2 - lon1)
        north = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(lon2 - lon1)
        up = math.sin(lat1) * math.sin(lat2) + math.cos(lat1) * math.cos(lat2) * math.cos(lon2 - lon1)
        return EARTH_MILES * math.atan2(math.hypot(east, north), up), math.degrees(math.atan2(east, north)) % 360
    site = min(DCAST_SITES, key=lambda s: miles_and_bearing(s)[0])
    miles, bearing = miles_and_bearing(site)
    return site, round(miles), COMPASS[round(bearing / 45) % 8]


# ---------------------------------------------------------------- words
def dcast_weeks_words(site):
    """When the streamgage is forecast in drought: 'in drought all 13 weeks', 'in drought through Feb 24', 'in drought
    from Jan 13 to Mar 17', 'in drought in 8 of the next 13 weeks', 'out of drought through Mar 31'."""
    known = [w for w in DCAST_WEEKS if is_num(site["pd"][w - 1])]
    dry = [w for w in known if dcast_is_dry(dcast_class(site["pd"][w - 1]))]
    if not dry:
        return f"out of drought through {day_text(DCAST_DATES[known[-1]])}"
    if len(dry) == len(DCAST_WEEKS):
        return f"in drought all {len(DCAST_WEEKS)} weeks"
    if known != DCAST_WEEKS or dry != list(range(dry[0], dry[-1] + 1)):
        of = f"next {len(known)} weeks" if known == DCAST_WEEKS else f"{len(known)} weeks with a forecast"
        return f"in drought in {len(dry)} of the {of}"
    first, last = day_text(DCAST_DATES[dry[0]]), day_text(DCAST_DATES[dry[-1]])
    if len(dry) == 1:
        return f"in drought only around {first}"
    if dry[0] == DCAST_WEEKS[0]:
        return f"in drought through {last}"
    return f"in drought from {first} " + ("on" if dry[-1] == DCAST_WEEKS[-1] else f"to {last}")


def dcast_state_shape():
    """How the number of streamgages in drought moves over the 13 weeks: 'none', 'steady', 'ease', 'grow' or 'peak'."""
    dry = [dcast_dry_of(DCAST_SITES, w)[0] for w in DCAST_WEEKS]
    if not max(dry):
        return "none"
    if max(dry) - min(dry) <= DCAST_STEADY:
        return "steady"
    if dry[-1] == max(dry):
        return "grow" if dry[0] < max(dry) - DCAST_STEADY else "peak"
    return "ease" if dry[0] == max(dry) else "peak"


def dcast_state_title():
    first, last, peak = DCAST_WEEKS[0], DCAST_WEEKS[-1], dcast_peak(DCAST_SITES)
    count = {w: dcast_dry_of(DCAST_SITES, w) for w in DCAST_WEEKS}
    end = day_text(DCAST_DATES[last])
    shape = dcast_state_shape()
    if shape == "none":
        return f"No streamflow drought is forecast through {end} at any of {count[last][1]} gages"
    if shape == "steady":
        dry = [d for d, _ in count.values()]
        span = f"{min(dry)} to {max(dry)}" if min(dry) < max(dry) else f"{max(dry)}"
        return f"Streamflow drought is forecast to hold steady through {end}, at {span} of {count[last][1]} gages"
    if shape == "peak":
        return (f"Streamflow drought is forecast to peak in {part_of_month(DCAST_DATES[peak])}, "
                f"at {count[peak][0]} of {count[peak][1]} gages")
    return (f"Streamflow drought is forecast to {shape}, from {count[first][0]} of {count[first][1]} gages on "
            f"{day_text(DCAST_DATES[first])} to {count[last][0]} by {end}")


def dcast_place_name(site, sites):
    """'Spencer Creek', or the whole name when another of the county's forecast streamgages is on the same stream."""
    short = short_site(site["name"])
    return site["name"] if sum(1 for s in sites if short_site(s["name"]) == short) > 1 else short


def dcast_place_title(place):
    if place is None:
        return dcast_state_title()
    sites = DCAST_BY_FIPS.get(place["fips"], [])
    if len(sites) > 1:
        return f"Driest of {len(sites)} forecast gages here: {dcast_place_name(sites[0], sites)}, {dcast_weeks_words(sites[0])}"
    if sites and dcast_dry_weeks(sites[0]):
        return f"{sites[0]['name']} is forecast {dcast_weeks_words(sites[0])}"
    if sites:
        return f"No drought is forecast at {sites[0]['name']} through {day_text(DCAST_DATES[DCAST_WEEKS[-1]])}"
    region = dcast_region(place["fips"])
    words = next(w for key, _, w in DCAST_REGIONS if key == region)
    dry, known = dcast_dry_of(DCAST_BY_REGION[region], dcast_peak(DCAST_BY_REGION[region]))
    return (f"{place['county_name']} has no forecast gage. {words[0].upper()}{words[1:]}: "
            + (f"up to {dry} of {known} in drought" if dry else f"no drought at any of {known}"))


def dcast_sure_words(site):
    """How far the 90% range leaves the answer open, for one streamgage; '' when USGS gives no ranges."""
    ranged = [w for w in DCAST_WEEKS if is_num(site["lo"][w - 1]) and is_num(site["hi"][w - 1]) and is_num(site["pd"][w - 1])]
    dry = [w for w in ranged if dcast_is_dry(dcast_class(site["pd"][w - 1]))]
    if not ranged:
        return ""
    if dry:
        open_ = sum(1 for w in dry if not dcast_is_dry(dcast_class(site["hi"][w - 1])))
        weeks = ("the week" if len(dry) == 1 else f"all {open_} weeks" if open_ == len(dry) else f"{open_} of the {len(dry)} weeks")
        return (f"It is not certain: in {weeks} forecast in drought, the USGS's 90% range also includes no drought." if open_
                else "The USGS's whole 90% range is in drought in those weeks, so the forecast is firm.")
    risk = sum(1 for w in ranged if dcast_is_dry(dcast_class(site["lo"][w - 1])))
    return (f"It is not certain: the USGS's 90% range dips into drought in {risk} of {len(ranged)} weeks." if risk
            else "The USGS's whole 90% range stays out of drought, so the forecast is firm.")


def dcast_state_take():
    peak = dcast_peak(DCAST_SITES)
    dry, known = dcast_dry_of(DCAST_SITES, peak)
    if not dry:
        return (f"The most likely flow stays out of streamflow drought at all {known} forecast streamgages in every one "
                f"of the next {len(DCAST_WEEKS)} weeks.")
    where = ["{} of {} gages in the south", "{} of {} in central Missouri", "{} of {} in the north"]
    parts = [text.format(*dcast_dry_of(DCAST_BY_REGION[key], peak))
             for text, key in zip(where, ("south", "central", "north"))]
    text = f"Low flow is forecast to be most widespread around {day_text(DCAST_DATES[peak])}: {parts[0]}, {parts[1]} and {parts[2]}."
    last = DCAST_WEEKS[-1]
    after = dcast_dry_of(DCAST_SITES, last)[0]
    if after < dry:
        text += f" It eases to {after} gages statewide by {day_text(DCAST_DATES[last])}."
    in_drought = [s for s in DCAST_SITES if dcast_is_dry(dcast_class(s["pd"][peak - 1])) and is_num(s["hi"][peak - 1])]
    open_ = sum(1 for s in in_drought if not dcast_is_dry(dcast_class(s["hi"][peak - 1])))
    if open_:
        gages = f"all {dry}" if open_ == dry else f"{open_} of the {dry}"
        text += f" It is not certain: at {gages} gages in drought that week, the USGS's 90% range also includes no drought."
    return text


def dcast_county_take(place):
    name, end = place["county_name"], day_text(DCAST_DATES[DCAST_WEEKS[-1]])
    sites = DCAST_BY_FIPS.get(place["fips"], [])
    if not sites:
        site, miles, way = dcast_nearest(place)
        return (f"The USGS forecasts {len(DCAST_SITES)} Missouri streamgages with 40-year records, none of them in {name}. "
                f"The nearest, {site['name']}, about {miles} miles {way}, is forecast {dcast_weeks_words(site)}.")
    site = sites[0]
    who = dcast_place_name(site, sites)
    key = dcast_class(site["observed"])
    then = (f"had no flow reading on {day_text(DCAST_DATES[0])}" if key is None else
            f"was {'in ' + key if key != 'none' else 'not in'} streamflow drought on {day_text(DCAST_DATES[0])}")
    text = ""
    if len(sites) > 1:
        some = sum(1 for s in sites if dcast_dry_weeks(s))
        text = (f"{some} of the county's {len(sites)} forecast gages {'is' if some == 1 else 'are'} forecast in drought for a "
                "week or more. " if some else f"The county's {len(sites)} forecast gages all stay out of drought. ")
    text += f"{who} {then}"
    if dcast_dry_weeks(site):
        week = dcast_driest_week(site)
        text += f" and is forecast driest around {day_text(DCAST_DATES[week])} ({dcast_short(dcast_class(site['pd'][week - 1])).lower()})."
    else:
        text += f", and its most likely flow stays out of drought through {end}."
    return " ".join(t for t in (text, dcast_sure_words(site)) if t)


def dcast_take(place):
    if not DCAST_SITES:
        return "The USGS streamflow drought forecast is not available today. See Sources."
    return dcast_state_take() if place is None else dcast_county_take(place)


# ---------------------------------------------------------------- the data card
def dcast_meaning_html():
    return small_html("Streamflow drought: flow among the lowest 20% for the time of year (1981-2020). Severe: the lowest "
                      "10%. Extreme: the lowest 5%.")


def dcast_state_numbers():
    n = len(DCAST_WEEKS)
    weeks = [dcast_dry_weeks(s) for s in DCAST_SITES]
    dry, known = dcast_dry_of(DCAST_SITES, 0)
    rows = [(f"In drought when last read, {day_text(DCAST_DATES[0])}", f"{dry} of {known}", False),
            (f"Forecast in drought all {n} weeks", str(weeks.count(n)), False),
            ("Forecast in drought some weeks", str(sum(1 for w in weeks if 0 < w < n)), False),
            ("Forecast to stay out of drought", str(weeks.count(0)), False)]
    worst = [s for s in DCAST_RANKED if dcast_severe_weeks(s)]
    worst.sort(key=lambda s: -dcast_severe_weeks(s))
    listed = "" if not worst else (
        group_html("Most weeks forecast severe or extreme")
        + rows_html([(s["name"], f"{dcast_severe_weeks(s)} of {n}", False) for s in worst[:DCAST_WORST_LISTED]]))
    return panel_html(head_html(f"Missouri's {len(DCAST_SITES)} forecast streamgages"), rows_html(rows), listed,
                      dcast_meaning_html())


def dcast_site_rows(site):
    """[(label, value, red)] for one streamgage; red as elsewhere on the site: observed among the driest 10% for the date."""
    observed, week = dcast_class(site["observed"]), dcast_driest_week(site)
    rows = [(f"Observed, {day_text(DCAST_DATES[0])}", dcast_short(observed), observed in ("extreme", "severe")),
            ("Weeks forecast in drought", f"{dcast_dry_weeks(site)} of {sum(1 for p in site['pd'] if is_num(p))}", False)]
    if dcast_dry_weeks(site):
        rows.append(("Driest week", f"{day_text(DCAST_DATES[week])}, {dcast_short(dcast_class(site['pd'][week - 1])).lower()}", False))
    q, lo, hi = site["flow"][0], site["flow_lo"][0], site["flow_hi"][0]
    if is_num(q) and is_num(lo) and is_num(hi):
        rows.append((f"Flow on {day_text(DCAST_DATES[1])}, cubic feet per second", f"{flow_text(q)} ({flow_text(lo)} to {flow_text(hi)})", False))
    return rows


def dcast_site_html(site):
    return (f'<div style="padding:6px 0 2px;line-height:1.45"><div style="font-size:13px;font-weight:600">{esc(site["name"])}</div>'
            f'{rows_html(dcast_site_rows(site))}</div>')


def dcast_county_numbers(place):
    name = place["county_name"]
    sites = DCAST_BY_FIPS.get(place["fips"], [])
    if sites:
        head, shown, note = f"Forecast streamgages in {name}", sites, ""
    else:
        site, miles, way = dcast_nearest(place)
        head, shown = f"Nearest forecast streamgage to {name}", [site]
        note = small_html(f"About {miles} miles {way} of the county's center. It may be on a different river system.")
    red = any(is_red for s in shown for _, _, is_red in dcast_site_rows(s))
    return panel_html(head_html(head), "".join(dcast_site_html(s) for s in shown), note,
                      small_html("Flow: the most likely value and its 90% range."), dcast_meaning_html(),
                      small_html("Red: observed flow in the lowest 10% for the date.") if red else "")


def dcast_numbers(place):
    if not DCAST_SITES:
        return panel_html(head_html("Streamflow drought forecast"),
                          empty_html("The streamflow drought forecast is not available. See Sources."))
    return dcast_state_numbers() if place is None else dcast_county_numbers(place)


# ---------------------------------------------------------------- the hover box and the chart
def dcast_hover(place):
    if not DCAST_SITES:
        return ["The forecast is not available today"]
    sites = DCAST_BY_FIPS.get(place["fips"], [])
    if not sites:
        site, miles, way = dcast_nearest(place)
        return ["No forecast streamgage here", f"Nearest: {short_site(site['name'])}, {miles} miles {way}"]
    words = f"{dcast_place_name(sites[0], sites)}: forecast {dcast_weeks_words(sites[0])}"
    return [words] if len(sites) == 1 else [f"{len(sites)} forecast streamgages. Driest:", words]


def dcast_dock_json():
    """dock/dcast.json: the streamgages of each part of the state, driest forecast first (each keeps that spot in every
    week of the chart), and for every place its title, its part of the state and the streamgage its own chart shows."""
    places = {}
    for place in [None] + COUNTIES:
        fips = STATE_FIPS if place is None else place["fips"]
        sites = DCAST_BY_FIPS.get(fips, [])
        places[fips] = {"title": dcast_place_title(place), "region": None if place is None else dcast_region(fips),
                        "site": sites[0]["site_no"] if sites else None}
    return {"regions": [{"key": key, "label": label, "sites": [s["site_no"] for s in DCAST_BY_REGION[key]]}
                        for key, label, _ in DCAST_REGIONS],
            "observed": {"date": DCAST_DATES[0], "day": day_text(DCAST_DATES[0])}, "places": places}


# ---------------------------------------------------------------- run
DCAST_RANKED = sorted(DCAST_SITES, key=dcast_rank)
DCAST_BY_FIPS, DCAST_BY_REGION = {}, {key: [] for key, _, _ in DCAST_REGIONS}
for _s in DCAST_RANKED:
    DCAST_BY_FIPS.setdefault(_s["fips"], []).append(_s)
    DCAST_BY_REGION[dcast_region(_s["fips"])].append(_s)

add_view_panels("dcast", dcast_numbers, chart_title=dcast_chart_title, chart_note=dcast_chart_note)
tailor_view("dcast", take=dcast_take, hover=dcast_hover,
            hover_what="Streamflow drought forecast" + (f", {day_text(DCAST_ISSUED)}" if DCAST_ISSUED else ""))
add_file("dock/dcast.json", dcast_dock_json() if DCAST_SITES else {"regions": [], "places": {}})
