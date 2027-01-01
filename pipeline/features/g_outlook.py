# ---------------------------------------------------------------- the Outlook tab: every part of its five views about its own outlook
# The four outlooks of the Climate Prediction Center (c610p, c814p: precipitation; c610t, c814t: temperature) and the
# hazards outlook for days 3-7 (haz). Written here: their paragraphs, numbers and hover words (tailor_view), and the data
# of their bottom charts, dock/outlook.json (site/js/dock/outlook.js) and dock/haz.json (site/js/dock/haz.js).
#
# What the sources say, and what is therefore never claimed:
# - CPC sorts the years 1991-2020 into three equal groups (below, near and above normal), so 33% is equal chances. It gives
#   only the leading group and its chance; the chances of the other two groups are not given, so they are not shown.
# - The hazards outlook (Weather Prediction Center) draws its drought area by one rule: "Areas at or above D2 on the
#   U.S. Drought Monitor" (https://www.wpc.ncep.noaa.gov/threats/about_hazards.pdf and the description of HAZARDS_URL;
#   the label of its shapes is "Severe Drought"). It says where severe drought is a hazard in the days ahead. It does
#   not say that drought will spread, start or worsen anywhere.
OUTLOOK_KIND = {"c610p": "Precipitation", "c814p": "Precipitation", "c610t": "Temperature", "c814t": "Temperature"}
OUTLOOK_PAIR = {"c610p": "c814p", "c814p": "c610p", "c610t": "c814t", "c814t": "c610t"}   # the same kind, other days
WAYS = {"p": {1: "wetter", -1: "drier"}, "t": {1: "warmer", -1: "colder"}}
EQUAL_CHANCES = 33      # percent: one of three equal groups


# ---------------------------------------------------------------- the outlooks' own shapes: exact maps and county values
# The notebook reads these five maps from NOAA's pictures and the counties' values from simplified shapes. Two things go
# wrong there (seen Dec 31, 2026). The services outline their areas (black around the hazards area, gray between two CPC
# areas) and the picture reader takes the outline for another class: cells along the edge of the risk area were lost
# (Cedar County 4% instead of 22%), and a gray line of "near normal" ran between two wetter areas. And simplified neighbors have
# hairline gaps: a county center in one got "equal chances", which CPC did not say. Here the outlooks are read again from the
# shapes, with exact edges, and take the place of the notebook's: the map, legend, headline, cards and charts all show them.
# When this download fails and its last good copy is of another issue, the notebook's stay, and the cards leave out the map
# shares and say "part of the county" for the hazards area.
IN_STATE = missouri_cells(OUTLINE)
CELL_LONS, CELL_LATS = (a.ravel() for a in np.meshgrid(GRID_LONS, GRID_LATS))
COUNTY_CELLS = cells_by_county(COUNTIES)


def exact_areas(url, layer):
    """The areas of one NOAA vector layer around Missouri, edges to about 100 m (the notebook's query_polygons: 1 km)."""
    return http_get(f"{url}/{layer}/query", {
        "where": "1=1", "geometry": ",".join(str(v) for v in MO_BBOX), "geometryType": "esriGeometryEnvelope",
        "inSR": 4326, "spatialRel": "esriSpatialRelIntersects", "outFields": "*", "returnGeometry": "true", "outSR": 4326,
        "maxAllowableOffset": 0.001, "geometryPrecision": 4, "f": "json"}, timeout=NOAA_TIMEOUT, tries=2).get("features", [])


def cells_inside(area):
    """True for the map cells in Missouri whose centers are in an area."""
    return points_in_rings(area["geometry"]["rings"], CELL_LONS, CELL_LATS).reshape(IN_STATE.shape) & IN_STATE


def cpc_at(areas, xs, ys):
    """Per point, [category, percent] of the CPC area it is in, or None."""
    found = polygons_at(areas, xs, ys, lambda a: (float(a.get("prob") or 0), a.get("cat") or ""))
    return [[hit[1], hit[0]] if hit else None for hit in found]


def cpc_near(areas, lon, lat):
    """The outlook at a county center in no area: that of the nearest area, looked for up to about 5 km away in eight
    directions (a gap between two areas), else equal chances, for which CPC draws no area."""
    for reach in (0.01, 0.02, 0.05):
        turns = [i * math.pi / 4 for i in range(8)]
        around = [hit for hit in cpc_at(areas, [lon + reach * math.cos(t) for t in turns], [lat + reach * math.sin(t) for t in turns]) if hit]
        if around:
            return max(around, key=lambda hit: (around.count(hit), hit[1]))
    return ["EC", None]


def fetch_cpc_areas(counties):
    """The four CPC outlooks from their shapes: the dates, the outlook at each county center, and the class of each map cell."""
    out = {"dates": {}, "county": {}, "grids": {}}
    for view, (period, layer) in CPC_PRODUCTS.items():
        areas = exact_areas(CPC_URLS[period], layer)
        if not areas:
            raise RuntimeError("an outlook layer returned no areas")
        a = areas[0]["attributes"]
        out["dates"][view] = {k: ms_date(a.get(field)) for k, field in (("start", "start_date"), ("end", "end_date"), ("issued", "fcst_date"))}
        at_centers = cpc_at(areas, [c["cx"] for c in counties], [c["cy"] for c in counties])
        for c, hit in zip(counties, at_centers):
            out["county"].setdefault(c["fips"], {})[view] = hit or cpc_near(areas, c["cx"], c["cy"])
        grid = np.full(IN_STATE.shape, -1)
        for area in sorted(areas, key=lambda f: float(f["attributes"].get("prob") or 0)):       # the higher chance on top
            grid[cells_inside(area)] = cpc_k_class(f"{area['attributes'].get('cat')}, {area['attributes'].get('prob')}%")
        grid = fill_seams(grid, IN_STATE)
        out["grids"][view] = np.where(IN_STATE & (grid < 0), 2, grid).tolist()     # no area = equal chances (class 2)
    return out


def points_within(county, step=0.01):
    """Longitudes and latitudes of points about 1 km apart over a county (its map cells, 0.05 degrees wide, are too few to
    measure a share by: up to 6 points off)."""
    x0, y0, x1, y1 = county["bbox"]
    lon, lat = (a.ravel() for a in np.meshgrid(np.arange(x0 + step / 2, x1, step), np.arange(y0 + step / 2, y1, step)))
    inside = points_in_rings(county["rings"], lon, lat)
    return lon[inside], lat[inside]


def fetch_hazard_areas(counties):
    """The drought area of the hazards outlook from its shapes: the map cells in it, the percent of each county in it, and
    the counties it reaches (at least half a percent, or a cell on the map). The dates are those of the layer, as in the
    notebook: on a day without drought near Missouri it has no area here."""
    areas = [f for f in exact_areas(HAZARDS_URL, 7) if "drought" in (f["attributes"].get("label") or "").lower()]
    dates = http_get(f"{HAZARDS_URL}/7/query", {"where": "1=1", "outFields": "start_date,end_date,idp_filedate", "f": "json",
                                                "returnGeometry": "false", "resultRecordCount": 1}, timeout=NOAA_TIMEOUT, tries=2)
    a = (dates.get("features") or [{"attributes": {}}])[0]["attributes"]
    grid = np.full(IN_STATE.shape, -1)
    for area in areas:
        grid[cells_inside(area)] = 0
    share, reached, sizes = {}, {}, {}
    for c in counties:
        lon, lat = points_within(c)
        inside = np.zeros(len(lon), dtype=bool)
        for area in areas:
            inside |= points_in_rings(area["geometry"]["rings"], lon, lat)
        percent = 100.0 * float(inside.mean())
        reached[c["fips"]] = percent >= 0.5 or bool((grid.ravel()[COUNTY_CELLS[c["fips"]]] >= 0).any())
        share[c["fips"]] = round(percent, 2) if reached[c["fips"]] else 0.0
        sizes[c["fips"]] = float(np.cos(np.radians(lat)).sum())          # a degree of longitude is shorter in the north
    state = sum(share[f] * sizes[f] for f in share) / sum(sizes.values())
    return {"start": ms_date(a.get("start_date")), "end": ms_date(a.get("end_date")), "issued": ms_date(a.get("idp_filedate")),
            "county": reached, "share": share, "state_share": round(state, 2), "grid": grid.tolist()}


def use_exact(key, exact):
    """Puts the download from shapes in the place of the notebook's when it is today's, or of the same issue. True if so."""
    mine, theirs = RESULTS.get(exact), RESULTS.get(key)
    issue = lambda r: [r.get(k) for k in ("dates", "start", "end", "issued")]      # noqa: E731
    if not mine or (FETCHED.get(exact) and not (theirs and issue(mine) == issue(theirs))):
        return False
    RESULTS[key], FETCHED[key] = mine, FETCHED.get(exact)
    return True


run_source("cpc_areas", "6-10 and 8-14 day outlooks, exact areas (CPC)", lambda: fetch_cpc_areas(COUNTIES))
run_source("hazard_areas", "Hazards outlook, exact area (WPC)", lambda: fetch_hazard_areas(COUNTIES))
EXACT = set()           # the views read from the shapes
if use_exact("cpc", "cpc_areas"):
    EXACT.update(CPC_PRODUCTS)
    CPC, CPC_DATES = result("cpc", "county", {}), result("cpc", "dates", {})
if use_exact("hazards", "hazard_areas"):
    EXACT.add("haz")
    HAZARD = result("hazards", "county", {})
_VIEW_GRIDS = None      # section 9d's copy of the map grids: read again at the next view_grid

# The notebook's words for the hazards area, "forecast; not a Drought Monitor category", say the opposite of the source's
# rule (top of this file), and its issuer since 2019 is the Weather Prediction Center. The map's class, the legend and the
# Sources row say what it is.
VIEW_CLASSES["haz"] = [(VIEW_CLASSES["haz"][0][0], "Drought risk area (D2 or worse)")]
for _row in LEGEND_ROWS:
    if _row["view_key"] in (*OUTLOOK_KIND, "haz"):
        _row["html"] = legend_html(_row["view_key"])
SOURCE_TABLE[:] = [(keys, data, "National Oceanic and Atmospheric Administration, Weather Prediction Center. Its drought area "
                    "marks places at D2 or worse on the Drought Monitor." if keys == ("hazards",) else source, cadence)
                   for keys, data, source, cadence in SOURCE_TABLE]


# ---------------------------------------------------------------- normal temperatures: what "warmer than normal" starts from
TEMP_TIME_BUDGET = 300      # seconds for the 230 downloads, about 60 when the service is well


def fetch_temperature_normals(counties, earlier):
    """1991-2020 average high and low of each month, per county (NOAA NCEI, the same service as the rain normals). One
    test request first and a time budget, so a service that is down or slow cannot hold up the run. earlier: the normals of
    the last download, for counties missing from this one."""
    deadline = time.time() + TEMP_TIME_BUDGET

    def one(item):
        county, what = item
        if time.time() > deadline:
            raise RuntimeError("time budget used up")
        j = http_get(f"{CAG}/MO-{county['fips'][2:]}/{what}/1/0/1991-2020/data.json", timeout=NOAA_TIMEOUT, tries=2)
        by_month = {}
        for ym, v in (j.get("data") or {}).items():
            v = v.get("value") if isinstance(v, dict) else v
            if v is not None and float(v) > -90:                 # -99 = missing
                by_month.setdefault(int(ym[4:6]), []).append(float(v))
        if len(by_month) < 12:
            raise RuntimeError(f"no {what} normals for {county['county']}")
        return [round(float(np.mean(by_month[m])), 1) for m in range(1, 13)]
    one((counties[0], "tmax"))
    got = {}
    for (county, what), months in parallel(one, [(c, w) for c in counties for w in ("tmax", "tmin")]):
        if not isinstance(months, Exception):
            got.setdefault(county["fips"], {})["high" if what == "tmax" else "low"] = months
    got = {**earlier, **{f: v for f, v in got.items() if len(v) == 2}}
    if len(got) < 110:
        raise ServiceUnavailable(CAG, f"temperature normals for only {len(got)} counties")
    return {"normals": got}


# A full copy is reused for 180 days; a copy with counties missing only until the next run, which asks again.
_earlier = (load_cache("source_temp_normals.json") or {}).get("normals", {})
run_source("temp_normals", "Temperature normals 1991-2020 (NOAA NCEI)", lambda: fetch_temperature_normals(COUNTIES, _earlier),
           keep_days=180 if len(_earlier) == len(COUNTIES) else 0)
add_source(("temp_normals",), "Normal temperature (for the outlooks)", "National Centers for Environmental Information, "
           "1991-2020 county averages", "Fixed", lambda: (None, None, "Fixed"))
RAIN_NORMALS = result("normals", "normals", {})
TEMP_NORMALS = result("temp_normals", "normals", {})


# ---------------------------------------------------------------- one outlook's step at a place
def outlook_step(fips, view):
    """An outlook at a county: {"words": "Leans wetter", "chance": "33-40% chance of above normal", "side": 1 | 0 | -1,
    "lo", "hi": the range of the chance in percent (None for equal chances), "cls": its class on the map}. None = no data.
    The notebook's words for near normal, "(36% chance)", get their object: alone they read as a 36% chance of rain."""
    if fips not in CPC:
        return None
    cat, prob = CPC[fips].get(view, ["EC", None])
    words, _, chance = outlook_words(view, cat, prob).partition(" (")
    chance = re.sub(r"% chance$", "% chance of near normal", chance.rstrip(")"))
    side = {"Above": 1, "Below": -1}.get(cat, 0) if is_num(prob) else 0
    numbers = [int(n) for n in re.findall(r"\d+", chance)]
    return {"words": words, "chance": chance, "side": side, "lo": numbers[0] if numbers else None,
            "hi": numbers[-1] if numbers else None, "cls": cpc_k_class(f"{cat}, {prob}%") if side else 2}


STEPS = {v: {c["fips"]: outlook_step(c["fips"], v) for c in COUNTIES if c["fips"] in CPC} for v in CPC_PRODUCTS}


def step_key(step):
    return step["side"], step["lo"] or 0, step["words"]


def step_text(step):
    """'Leans wetter (33-40% chance of above normal)', 'Equal chances'; the headline splits it at the parenthesis."""
    return NA if step is None else f"{step['words']} ({step['chance']})" if step["chance"] else step["words"]


def step_groups(view):
    """[(step, [fips, ...])] of an outlook, most counties first."""
    groups = {}
    for fips, step in STEPS[view].items():
        groups.setdefault(step_key(step), (step, []))[1].append(fips)
    return sorted(groups.values(), key=lambda g: (-len(g[1]), -g[0]["cls"]))


def kind_of(step):
    """The kind of an outlook: 1 (wetter, warmer), -1 (drier, colder), "normal" or "even" (equal chances)."""
    return step["side"] or ("even" if step["lo"] is None else "normal")


def kind_counts(view):
    """How many counties have each kind of outlook."""
    kinds = [kind_of(s) for s in STEPS[view].values()]
    return {k: kinds.count(k) for k in kinds}


def main_step(view):
    """The step that speaks for the state (in the headline, the card's rows and the chart), or None: of the kind most counties
    have, the most common step. Not simply the most common step: with 45 counties near normal, 40 at 33-40% and 30 at 40-50%
    for wetter, most of Missouri leans wetter."""
    counts = kind_counts(view)
    return max((s for s, _ in step_groups(view)), key=lambda s: counts[kind_of(s)], default=None)


def is_split(view):
    """True when no kind of outlook holds in more than half of the counties."""
    counts = kind_counts(view)
    return max(counts.values()) * 2 <= sum(counts.values())


def step_at(place, view):
    return main_step(view) if place is None else STEPS[view].get(place["fips"])


def row_text(place, view):
    """An outlook in a row of the card, which the headline reads. A state that is split has no outlook of most counties:
    "Split (38 counties wetter, 38 drier, 39 with no lean)", as in the chart's title."""
    if place is not None or not STEPS[view] or not is_split(view):
        return step_text(step_at(place, view))
    counts = kind_counts(view)
    flat = "near normal" if "even" not in counts else "equal chances" if "normal" not in counts else "with no lean"
    parts = [(counts.get(1), WAYS[view[-1]][1]), (counts.get(-1), WAYS[view[-1]][-1]), (counts.get("normal", 0) + counts.get("even", 0), flat)]
    said = [f"{n} {word}" for n, word in parts if n]
    return f"Split ({said[0].replace(' ', ' counties ', 1)}, {', '.join(said[1:])})"


def area_word(fips_list):
    """Where in the state a set of counties is: 'north' or 'south' for a group on one side that is large or reaches most of the
    way across, else the notebook's region words ('northwest', 'south-central'). region_name takes the middle of a group, which
    for a strip along the whole southern border is "south-central"."""
    here = [BY_FIPS[f] for f in fips_list]
    wide = lambda places, k: max(c[k] for c in places) - min(c[k] for c in places)      # noqa: E731
    if len(here) >= 30 or any(wide(here, k) > 0.6 * wide(COUNTIES, k) for k in ("cx", "cy")):
        lat, lon = (mean_of([c[k] for c in here]) - mean_of([c[k] for c in COUNTIES]) for k in ("cy", "cx"))
        if max(abs(lat), abs(lon)) >= 0.5:
            return ("north" if lat > 0 else "south") if abs(lat) >= abs(lon) else ("east" if lon > 0 else "west")
    return region_name(fips_list).removesuffix(" Missouri")


def area_name(fips_list):
    word = area_word(fips_list)
    return f"{word + 'ern' if word in ('north', 'south', 'east', 'west') else word} Missouri"


def outlook_days(view):
    """The days an outlook covers, or [] when its dates are not known."""
    d = CPC_DATES.get(view) or {}
    if not d.get("start") or not d.get("end"):
        return []
    first, last = to_date(d["start"]), to_date(d["end"])
    return [first + dt.timedelta(days=i) for i in range((last - first).days + 1)]


def outlook_when(view):
    days = outlook_days(view)
    return range_text(days[0], days[-1]) if days else ("days 6-10" if "610" in view else "days 8-14")


def passed(last_day):
    """True when an outlook's last day is over: its service has not answered for days and the last good one was kept."""
    return bool(last_day) and to_date(last_day) < TODAY


PASSED_NOTE = "These days have passed, and a newer outlook could not be downloaded."


# ---------------------------------------------------------------- what normal is for those days
def normal_rain(fips, view):
    """Inches of rain in a normal year over an outlook's days: each day's share of its month's 1991-2020 average."""
    months, days = RAIN_NORMALS.get(fips), outlook_days(view)
    if not months or not days:
        return None
    return sum(months[d.month - 1] / pd.Period(d, "M").days_in_month for d in days)


def normal_temperature(fips, view):
    """[high, low] in degrees F of a normal day in the month most of the outlook's days are in."""
    normals, month = TEMP_NORMALS.get(fips), outlook_month(view)
    return [normals["high"][month - 1], normals["low"][month - 1]] if normals and month else None


def outlook_month(view):
    days = outlook_days(view)
    return days[len(days) // 2].month if days else None


def normal_at(place, view):
    """Normal rain (inches) or [high, low] (degrees F) at a place; statewide = the average of the counties. None = no data."""
    get = normal_rain if view.endswith("p") else normal_temperature
    if place is not None:
        return get(place["fips"], view)
    values = [v for v in (get(c["fips"], view) for c in COUNTIES) if v is not None]
    if not values:
        return None
    return float(np.mean(values)) if view.endswith("p") else [float(v) for v in np.mean(values, axis=0)]


def rain_text(v):
    return f"{v:.1f} in" if v >= 0.095 else "under 0.1 in"


def rain_word(view):
    """The normals count melted snow, which matters from November to March."""
    return "rain and melted snow" if (outlook_month(view) or 7) in (11, 12, 1, 2, 3) else "rain"


# ---------------------------------------------------------------- the paragraph
TILT = {"p": {1: "wet weather", -1: "dry weather"}, "t": {1: "warmth", -1: "cold"}}


def strength(step):
    return "small" if step["lo"] < 40 else "clear" if step["lo"] < 50 else "strong" if step["lo"] < 70 else "very strong"


def odds(step):
    return f"{step['lo']}-{step['hi']}%"


def tilt_sentence(place, view):
    """How strong the signal is and where: "The tilt toward wet weather is small (33% means no tilt) and strongest in
    southeast Missouri (40-50%)." or, when most counties have the strongest signal, "... is very strong in northern
    Missouri (70-80%) and strong in southern Missouri (60-70%)."; when both have the same middle, "... is strong to very strong
    in central Missouri (60-80%)." Then the counties that lean another way."""
    step, kind = step_at(place, view), view[-1]
    split = place is None and is_split(view)
    groups = step_groups(view) if place is None else []
    rest = [(s, fips) for s, fips in groups if split or step_key(s) != step_key(step)]
    if split:
        text = "The outlook is split across Missouri."
    elif step["side"]:
        text = f"The tilt toward {TILT[kind][step['side']]} is {strength(step)}"
        same_way = [(s, fips) for s, fips in rest if s["side"] == step["side"]]
        if same_way and all(s["lo"] < step["lo"] for s, _ in same_way):
            weaker, there = same_way[0]
            here = next(fips for s, fips in groups if step_key(s) == step_key(step))
            most = len(here) > 0.6 * len(STEPS[view])
            if not most and area_name(here) == area_name(there):
                between = strength(step) if strength(weaker) == strength(step) else f"{strength(weaker)} to {strength(step)}"
                text = f"The tilt toward {TILT[kind][step['side']]} is {between} in {area_name(here)} ({weaker['lo']}-{step['hi']}%)"
            else:
                text += (f" in {'most of Missouri' if most else area_name(here)} ({odds(step)}) and "
                         f"{'less so' if strength(weaker) == strength(step) else strength(weaker)} in {area_name(there)} ({odds(weaker)})")
        else:
            text += f" ({EQUAL_CHANCES}% means no tilt)"
            if same_way:
                most, there = max(same_way, key=lambda g: g[0]["lo"])
                text += f" and strongest in {area_name(there)} ({odds(most)})"
        text += "."
    elif step["lo"] is None:
        text = ("The outlook does not lean either way: "
                + ("wet, dry" if kind == "p" else "warm, cold") + " and near-normal weather are equally likely.")
    else:
        text = "The outlook leans toward ordinary " + ("rain, neither wet nor dry." if kind == "p" else "temperatures, neither warm nor cold.")
    for side in (1, -1, 0):
        there = [f for s, fips in rest if s["side"] == side for f in fips]
        if there and (split or side != step["side"]):
            one = len(there) == 1
            text += (f" {len(there)} {'county' if one else 'counties'} in {area_name(there)} "
                     + (f"{'leans' if one else 'lean'} toward {TILT[kind][side]}." if side else f"{'leans' if one else 'lean'} neither way."))
    return text


def normal_sentence(place, view):
    v = normal_at(place, view)
    if v is None:
        return ""
    if view.endswith("p"):
        return f"Normal for those {len(outlook_days(view))} days is about {rain_text(v)} of {rain_word(view)}."
    return f"A normal {MONTHS[outlook_month(view) - 1]} day has a high near {round(v[0])}°F and a low near {round(v[1])}°F."


def meaning_sentence(place, view):
    """What this one outlook means for drought: the notebook's outlook_meaning, for one kind of signal. Nothing for a
    state that is split: it means different things in different places."""
    if place is None and is_split(view):
        return ""
    side = step_at(place, view)["side"]
    if place is None:
        shares = DM_STATE.get(DM_NOW)
        k = None if not shares else 1 if in_drought(shares) >= 10 else 0 if sum(shares[1:]) >= 10 else -1     # -1: hardly any dryness
    else:
        k = county_worst(place["fips"])
    if k is None:
        return ""
    if view.endswith("t"):
        if side > 0:
            return "Warm weather raises evaporation, " + ("which slows recovery from drought." if k >= 1 else "so the soil can dry faster.")
        return "Cool weather slows evaporation, so moisture lasts longer." if side < 0 else ""
    if k >= 1:
        pn = None if place is None else (RAIN.get(place["fips"]) or {}).get("pn_30d")
        if side > 0 and is_num(pn) and pn <= 60:
            return f"One wet spell will not make up for 30 days at {round(pn)}% of normal, so drought should hold or ease slowly."
        return {1: "Extra rain would help, but a few wet days rarely end a drought.",
                -1: "Less rain than normal would let drought continue or worsen.",
                0: "A few days of ordinary rain change drought little."}[side]
    if k == 0:
        return {1: "Extra rain may keep dryness from becoming drought.", -1: "Dryness could become drought.",
                0: ""}[side]
    return "Watch for dryness to develop." if side < 0 else ""


TAKE_LETTERS = 320      # a longer paragraph, as when some counties lean the other way and others neither, ends before its last sentence


def outlook_take(place, view):
    if step_at(place, view) is None:
        return "This outlook could not be downloaded today. See Sources."
    if passed((CPC_DATES.get(view) or {}).get("end")):
        return f"The newest outlook is for {outlook_when(view)}, which has passed. See Sources."
    said = [s for s in (tilt_sentence(place, view), normal_sentence(place, view), meaning_sentence(place, view)) if s]
    return " ".join(said if len(" ".join(said)) <= TAKE_LETTERS else said[:-1])


# ---------------------------------------------------------------- the numbers
def name_list(fips_list, most=8):
    """'Barry, Dade and Greene', or the first `most` names 'and 12 more'."""
    names = sorted(BY_FIPS[f]["county"] for f in fips_list)
    if len(names) > most:
        return ", ".join(names[:most]) + f" and {len(names) - most} more"
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def shares_bar(view, place):
    """The bar of map shares, which the page moves into the legend (js/story-legend.js): only from exact shapes, and only
    when at least two classes would read 1% or more (one color all over says nothing the legend does not)."""
    if view not in EXACT:
        return ""
    parts = [(color, label, share) for (color, label), share in zip(VIEW_CLASSES[view], grid_shares(view, place) or []) if share > 0.5]
    return bar_html(parts) if len(parts) > 1 else ""


def outlook_card(place, view):
    """The right card: this outlook and the other days of the same kind (the headline reads these rows), how many
    counties are at each step, and what normal is."""
    kind, other = OUTLOOK_KIND[view], OUTLOOK_PAIR[view]
    name = "Missouri" if place is None else place["county_name"]
    parts = [head_html(f"{kind} outlook for {name}"), shares_bar(view, place),
             group_html(f"{kind}, chance vs normal" + (" (most counties)" if place is None else "")),
             outlook_rows_html([(outlook_when(v), row_text(place, v)) for v in (view, other)])]
    if passed((CPC_DATES.get(view) or {}).get("end")):
        parts.append(small_html(PASSED_NOTE))
    steps = STEPS[view]
    if place is None and steps:
        ranked = sorted(step_groups(view), key=lambda g: step_key(g[0]), reverse=True)
        said = lambda s: f"{s['words']}, {odds(s)}" if s["side"] else f"{s['words']}, {s['lo']}%" if s["lo"] else s["words"]      # noqa: E731
        parts += [group_html(f"Counties at each chance, {outlook_when(view)}"),
                  rows_html([(said(s), str(len(fips)), False) for s, fips in ranked])]
        step, few = min(ranked, key=lambda g: len(g[1]))
        if len(ranked) > 1 and len(few) <= 12:
            parts.append(small_html(f"{said(step)}: {name_list(few, 12)}."))
    elif place is not None and place["fips"] in steps:
        here = step_key(steps[place["fips"]])
        ahead = [f for f, s in steps.items() if s["side"] == (here[0] or 1) and (s["lo"] > here[1] or not here[0])]
        same = sum(1 for s in steps.values() if step_key(s) == here)
        word = TILT[view[-1]][here[0] or 1]
        rows = [("Counties with the same outlook", f"{same} of {len(steps)}", False)]
        if ahead:
            rows.append((f"Counties with better odds of {word}", str(len(ahead)), False))
        parts += [group_html(f"Compared with the rest of Missouri, {outlook_when(view)}"), rows_html(rows)]
    normal = normal_at(place, view)
    if normal is not None:
        rows = [(f"{rain_word(view).capitalize()}, {len(outlook_days(view))} days", rain_text(normal), False)] if view.endswith("p") else [
            ("Daily high", f"{round(normal[0])}°F", False), ("Daily low", f"{round(normal[1])}°F", False)]
        when = outlook_when(view) if view.endswith("p") else MONTHS[outlook_month(view) - 1]
        parts += [group_html(f"Normal for {when}" + (", county average" if place is None else "")), rows_html(rows)]
    parts.append(small_html(f"{EQUAL_CHANCES}% means equal chances: a third of past years were " + (
        "wet, a third near normal and a third dry for these days." if view.endswith("p")
        else "warm, a third near normal and a third cold for these days.")))
    return panel_html(*parts)


def outlook_hover(place, view):
    """The county's own chance, which narrows the class the page writes above it ("Leans wetter (33-50%) here"). Where the
    map has two classes in a county, the line says that the value is the one at its center."""
    step = STEPS[view].get(place["fips"])
    if step is None:
        return []
    if passed((CPC_DATES.get(view) or {}).get("end")):
        return ["These days have passed"]
    center = "At its center: " if sum(share > 0.5 for share in grid_shares(view, place) or []) > 1 else ""
    line = center + (f"{step['chance']}" if step["chance"] else "equal chances of above, near and below normal")
    lines = [line[0].upper() + line[1:]]
    normal = normal_at(place, view)
    if normal is not None:
        lines.append(f"Normal for those {len(outlook_days(view))} days: {rain_text(normal)} of {rain_word(view)}" if view.endswith("p")
                     else f"Normal in {MONTHS[outlook_month(view) - 1]}: high {round(normal[0])}°F, low {round(normal[1])}°F")
    return lines


for _view, _kind in OUTLOOK_KIND.items():
    _issued = (CPC_DATES.get(_view) or {}).get("issued")
    tailor_view(_view, take=lambda place, v=_view: outlook_take(place, v), numbers=lambda place, v=_view: outlook_card(place, v),
                hover=lambda place, v=_view: outlook_hover(place, v),
                hover_what=f"{_kind} outlook, {outlook_when(_view)}" + (f", issued {day_text(_issued)}" if _issued else ""))


# ---------------------------------------------------------------- the chart of the four outlooks: dock/outlook.json
def outlook_chart():
    """{"today", "periods": view -> {start, end, issued}, "steps": view -> [step, ...] (each with "where", the part of the
    state its counties are in, when they are not nearly all of it), "counties": fips -> view -> index into steps, "most":
    view -> the index of the step that speaks for the state (main_step), "normal": fips ("29000" = county average) -> view -> [inches of rain, the same in
    words as the card says it] or [high, low]}."""
    out = {"today": TODAY.isoformat(), "periods": CPC_DATES, "steps": {}, "counties": {}, "most": {}, "normal": {}}
    for view in CPC_PRODUCTS:
        groups = sorted(step_groups(view), key=lambda g: step_key(g[0]))
        out["steps"][view] = [{**s, "where": area_word(fips) if len(fips) < 0.75 * len(STEPS[view]) else ""} for s, fips in groups]
        if groups:
            out["most"][view] = next(i for i, (s, _) in enumerate(groups) if s is main_step(view))
        for i, (_, fips_list) in enumerate(groups):
            for fips in fips_list:
                out["counties"].setdefault(fips, {})[view] = i
        for place in [None] + COUNTIES:
            v = normal_at(place, view)
            if v is not None:
                out["normal"].setdefault(STATE_FIPS if place is None else place["fips"], {})[view] = (
                    [round(v, 2), rain_text(v)] if view.endswith("p") else [round(x) for x in v])
    return out


add_file("dock/outlook.json", outlook_chart())


# ---------------------------------------------------------------- the hazards outlook
HAZARD_START, HAZARD_END, HAZARD_ISSUED = (result("hazards", k) for k in ("start", "end", "issued"))
HAZARD_WHEN = range_text(HAZARD_START, HAZARD_END) if HAZARD_START and HAZARD_END else "days 3-7"
_hazard_grid = view_grid("haz")


def hazard_share(place):
    """Percent of a place inside the drought area. None without data, and for a place partly inside when the map was read from
    NOAA's picture, which loses the edge of the area."""
    if not HAZARD:
        return None
    if "haz" in EXACT:
        return result("hazards", "state_share") if place is None else result("hazards", "share")[place["fips"]]
    if _hazard_grid is None:
        return None
    cells = _hazard_grid[IN_STATE] if place is None else _hazard_grid.ravel()[COUNTY_CELLS[place["fips"]]]
    share = 100.0 * float(np.mean(cells >= 0)) if len(cells) else 0.0
    return share if share >= 99.5 or (share == 0 and not (place and HAZARD.get(place["fips"]))) else None


HAZARD_SHARE = {c["fips"]: hazard_share(c) for c in COUNTIES}
IN_HAZARD = {f: bool(inside) or HAZARD_SHARE[f] != 0 for f, inside in HAZARD.items()}
HAZARD_FIPS = [f for f, inside in IN_HAZARD.items() if inside]
WORST_NOW = {c["fips"]: county_worst(c["fips"]) for c in COUNTIES}      # -1 none, 0 to 4 = D0 to D4, None = no data


def severe_share(fips, week=None):
    """Percent of a county in severe drought or worse on the Drought Monitor (this week's, or an earlier one), or None."""
    shares = county_shares(fips, week or DM_NOW)
    return sum(shares[3:]) if shares else None


def share_text(share):
    """'all', 'about 24%', 'less than 1%' of a county the area reaches ('part' when the share is not known)."""
    return "part" if share is None else "all" if share >= 99.5 else "less than 1%" if share < 1 else f"about {round(share)}%"


def now_text(k):
    """'severe drought (D2)', 'no dryness' for a county's Drought Monitor category."""
    return "no dryness" if k < 0 else f"{DM_WORDS[k].lower()} (D{k})"


def is_now(fips):
    """'is in severe drought (D2) now', 'has no dryness now', and for a county whose category is lower but which has some
    severe drought: 'is in moderate drought (D1) now, with severe drought in about 9% of it'."""
    k, severe = WORST_NOW[fips], severe_share(fips)
    # 10% would make the category severe, so 9.5% is not rounded up to it
    some = f", with severe drought in {'just under 10%' if severe >= 9.5 else share_text(severe)} of it" if k < 2 and severe >= 0.5 else ""
    return f"{'has' if k < 0 else 'is' if k == 0 else 'is in'} {now_text(k)} now{some}"


HAZARD_RULE = "The drought risk area marks places the Drought Monitor already shows in severe drought (D2) or worse."


def hazard_take(place):
    if not HAZARD:
        return "The hazards outlook could not be downloaded today. See Sources."
    if passed(HAZARD_END):
        return f"{HAZARD_RULE} The newest outlook is for {HAZARD_WHEN}, which has passed. See Sources."
    if place is None:
        if not HAZARD_FIPS:
            return (f"The outlook would mark any place in severe drought (D2) or worse on the Drought Monitor. It marks none in "
                    f"Missouri for {HAZARD_WHEN}.")
        share = hazard_share(None)
        where = f"is in {region_name(HAZARD_FIPS)}" if share is None or share < 0.5 else "covers the whole state" if share >= 99.5 \
            else f"covers {round(share)}% of the state, centered on {region_name(HAZARD_FIPS)}"
        return (f"{HAZARD_RULE} National forecasters list it as a hazard for {HAZARD_WHEN}. It {where}, "
                "and does not say drought will spread.")
    fips, name = place["fips"], place["county_name"]
    inside, share = IN_HAZARD.get(fips), share_text(HAZARD_SHARE[fips])
    if WORST_NOW[fips] is None:
        return f"{HAZARD_RULE} {f'{share.capitalize()} of {name} is inside' if inside else f'{name} is outside'} for {HAZARD_WHEN}."
    if inside:
        return f"{HAZARD_RULE} {name} {is_now(fips)}, and {share} of it is inside the area for {HAZARD_WHEN}."
    return f"{HAZARD_RULE} {name} {is_now(fips)}, {'so it is' if severe_share(fips) < 0.5 else 'but it is'} outside for {HAZARD_WHEN}."


def hazard_monitor_note():
    """Why the area can differ from this week's Drought Monitor at the edges: it was drawn from an earlier week's map, when
    that week's severe drought fits it better than this week's."""
    if "haz" not in EXACT or not HAZARD_FIPS:
        return ""

    def misfit(week):
        off = [abs(HAZARD_SHARE[c["fips"]] - severe_share(c["fips"], week)) for c in COUNTIES if county_shares(c["fips"], week)]
        return sum(off) / len(off) if off else math.inf
    week = min([w for w in (weeks_before(n) for n in range(3)) if w], key=misfit, default=DM_NOW)
    return "" if week == DM_NOW else f" It fits the map of {day_text(week)} best, so it can differ from this week's at the edges."


HAZARD_NOTE = "Forecasters draw the area where the Drought Monitor shows severe drought (D2) or worse." + hazard_monitor_note()


def hazard_line(place):
    """The card's sentence, which the headline (js/features/headline.js) reads by its first words: "29 counties: drought risk
    area ...", "Drought risk area for ...", "Drought risk area in part of the county ...", "... at the edge of ..."."""
    if place is None:
        n = len(HAZARD_FIPS)
        return (f"{n} {'county' if n == 1 else 'counties'}: drought risk area, all or part of the county" if n
                else "No counties in a drought risk area")
    share = HAZARD_SHARE[place["fips"]]
    if not IN_HAZARD.get(place["fips"]):
        return f"Not in a drought risk area for {HAZARD_WHEN}"
    where = "" if share is not None and share >= 99.5 else " at the edge of the county" if share is not None and share < 1 else " in part of the county"
    return f"Drought risk area{where} for {HAZARD_WHEN}"


def hazard_card(place):
    name = "Missouri" if place is None else place["county_name"]
    head = head_html(f"Hazards outlook for {name}")
    if not HAZARD:
        return panel_html(head, empty_html(NA))
    color, label = VIEW_CLASSES["haz"][0]
    share = hazard_share(None) if place is None else HAZARD_SHARE[place["fips"]]
    bar = "" if share is None or not 0.5 < share < 99.5 else bar_html([(color, label, share), ("#FFFFFF", "Outside risk areas", 100 - share)])
    body = [f'<div style="padding:1px 0 4px">{esc(hazard_line(place))}</div>']
    if passed(HAZARD_END):
        body.append(small_html(PASSED_NOTE))
    if place is None:
        severe = [f for f, k in WORST_NOW.items() if k is not None and k >= 2]
        if DM_NOW:
            body += [group_html("Counties"), rows_html([
                ("In severe drought or worse now", str(len(severe)), False),
                ("In severe drought and in the risk area", str(sum(1 for f in severe if IN_HAZARD.get(f))), False),
                ("In the risk area, but not in severe drought", str(sum(1 for f in HAZARD_FIPS if f not in severe)), False)])]
        whole = [f for f in HAZARD_FIPS if (HAZARD_SHARE[f] or 0) >= 99.5]
        part = [f for f in HAZARD_FIPS if f not in whole]
        body += [small_html(f"All inside: {name_list(whole, 30)}.") if whole else "",
                 small_html(f"Partly inside: {name_list(part, 30)}.") if part else ""]
    else:
        inside, k, severe = IN_HAZARD.get(place["fips"]), WORST_NOW[place["fips"]], severe_share(place["fips"])
        rows = [("Share of the county in the risk area", share_text(share).capitalize() if inside else "0%", False)]
        if k is not None:
            rows += [("Drought Monitor category now", now_text(k)[:1].upper() + now_text(k)[1:], False),
                     ("Share in severe drought or worse now", f"{severe:.1f}%" if 9.5 <= severe < 10 else f"{round(severe)}%", False)]
        body.append(rows_html(rows))
    rule = " A county's category is the worst one that covers at least 10% of it." if DM_NOW else ""
    return panel_html(head, bar, *body, small_html(HAZARD_NOTE + rule))


def hazard_hover(place):
    if not HAZARD:
        return []
    k, share = WORST_NOW[place["fips"]], HAZARD_SHARE[place["fips"]]
    inside = f"In the risk area: {share_text(share)} of the county" if IN_HAZARD.get(place["fips"]) else "Not in the drought risk area"
    return [inside] + ([f"Drought Monitor now: {now_text(k)}"] if k is not None else [])


tailor_view("haz", take=hazard_take, numbers=hazard_card, hover=hazard_hover,
            hover_what=f"Hazards outlook, {HAZARD_WHEN}" + (f", issued {day_text(HAZARD_ISSUED)}" if HAZARD_ISSUED else ""))
add_file("dock/haz.json", {
    "today": TODAY.isoformat(), "start": HAZARD_START, "end": HAZARD_END, "issued": HAZARD_ISSUED, "drought_monitor": DM_NOW,
    "counties": {f: {"in": inside, "share": None if HAZARD_SHARE[f] is None else round(HAZARD_SHARE[f], 1), "now": WORST_NOW[f]}
                 for f, inside in IN_HAZARD.items()}})
