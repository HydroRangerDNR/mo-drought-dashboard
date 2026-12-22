# ---------------------------------------------------------------- chart rows
# One serial chart serves every topic: grouped by week, split by series, summed and stacked. Each county writes its own
# rows, and one statewide "offset" row per week and series equals the statewide value minus the sum of the county
# rows. Unfiltered, the sums are exactly the statewide values; a county click leaves only that county's rows.
CHART_SERIES = {"Rain": "30-day rain, % of normal", "Streams": "Flow percentile for the date",
                "Groundwater": "Feet above or below normal"}


def positive_share(fips, week, k):
    """A county's share of category k in one week, or None when it is zero or unknown (no row is written)."""
    s = county_shares(fips, week)
    return s[k + 1] if s and s[k + 1] > 0 else None


def chart_rows():
    rows = []

    def add(topic, fips, week, series, v):
        rows.append({"topic": topic, "fips": fips, "week": week, "series": series, "v": round(float(v), 4)})

    def add_topic(topic, weeks, county_values, state_values, series):
        """county_values: fips -> [value per week]; state_values: [value per week]."""
        for i, w in enumerate(weeks):
            total = 0.0
            for fips, vals in county_values.items():
                if vals[i] is not None:
                    add(topic, fips, w, series, vals[i])
                    total += vals[i]
            target = state_values[i] if state_values[i] is not None else 0.0
            if abs(target - total) > 1e-6:
                add(topic, STATE_FIPS, w, series, target - total)
    weeks = DM_DATES[-52:]
    quiet = [c["fips"] for c in COUNTIES if not any(positive_share(c["fips"], w, k) for w in weeks for k in range(5))]
    for topic in ("Drought", "Outlook"):           # Outlook shows the Drought Monitor history for context
        for k in range(5):
            county = {c["fips"]: [positive_share(c["fips"], w, k) for w in weeks] for c in COUNTIES}
            state = [(DM_STATE.get(w) or [None] * 6)[k + 1] for w in weeks]
            add_topic(topic, weeks, county, state, DM_NAMES[k])
        for fips in quiet if weeks else []:   # zeros at both ends give a county with no dryness a 12-month axis
            add(topic, fips, weeks[0], DM_NAMES[0], 0)
            add(topic, fips, weeks[-1], DM_NAMES[0], 0)
    hist = RESULTS.get("history")
    if hist:
        county = {f: v for f, v in hist["pct"].items() if f in BY_FIPS}
        state = [mean_of([v[i] for v in county.values()]) for i in range(len(hist["weeks"]))]
        add_topic("Rain", hist["weeks"], county, state, CHART_SERIES["Rain"])
    weeks = [w.isoformat() for w in CHART_WEEKS]
    for topic, sites, weekly in (("Streams", GAGES_BY_FIPS, FLOW_WEEKLY), ("Groundwater", WELLS_BY_FIPS, GW_WEEKLY)):
        county = {}
        for fips, group in sites.items():
            s = featured_site(group, weekly, "pctl")
            if s is not None and len(weekly[s["site_id"]]) == len(weeks):
                county[fips] = weekly[s["site_id"]]
        every = [v for v in weekly.values() if len(v) == len(weeks)]
        state = []
        for i in range(len(weeks)):
            col = [v[i] for v in every if v[i] is not None]
            state.append(float(np.median(col)) if col else None)
        if every:
            add_topic(topic, weeks, county, state, CHART_SERIES[topic])
    return rows


# ---------------------------------------------------------------- map shapes
def view_features():
    """Every polygon map view as rows of one layer: view_key, class, label, color (design K colors)."""
    feats = []

    def add(view, cls, rings):
        color, label = VIEW_CLASSES[view][cls]
        feats.append({"geometry": rings_to_merc(rings), "attributes": {"view_key": view, "cls": cls, "label": label,
                                                                        "color": color}})
    for a in result("dm_map", "areas", []):
        add("dm", a["dm"], a["rings"])
    grids = {"soil": result("soil", "grid"), "pdsi": result("palmer_map", "grid"), "eddi": result("eddi", "grid"),
             "qpf": result("forecast", "grid"),
             "haz": result("hazards", "grid"), **result("rain_maps", "grids", {}), **result("cpc", "grids", {})}
    for view, grid in grids.items():
        for cls, ring in grid_to_rects(grid or []):
            add(view, cls, [ring])
    return feats


def county_features():
    """The clickable county layer: name, FIPS and the Drought Monitor category for its pop-up."""
    feats = []
    for c in COUNTIES:
        k = county_worst(c["fips"])
        cat = NA if k is None else cat_name(k) + (" (not drought)" if k == 0 else "")
        feats.append({"geometry": rings_to_merc(c["rings"]), "attributes": {
            "fips": c["fips"], "county": c["county"], "county_name": c["county_name"], "dm_cat": cat,
            "dm_color": cat_color(k if k is not None else -1),
            "dm_date": f"U.S. Drought Monitor, {day_text(DM_NOW)}" if DM_NOW else "U.S. Drought Monitor"}})
    return feats


def point(lon, lat):
    x, y = to_merc(lon, lat)
    return {"x": x, "y": y, "spatialReference": {"wkid": 102100}}


def gage_features():
    feats = []
    for g in GAGES:
        flow, vs, way = gage_lines(g)
        feats.append({"geometry": point(g["lon"], g["lat"]), "attributes": {
            "site_no": g["site_no"], "site_name": g["name"], "fips": g["fips"], "county": g["county"],
            "flow_class": percentile_class(g["pctl"]), "view_key": "flow", "line1": flow, "line2": vs, "line3": way,
            "link": g["link"]}})
    return feats


def well_features():
    feats = []
    for w in WELLS:
        if w["lon"] is None:
            continue
        trend = {"Rising": "↑ Level rising over 30 days", "Falling": "↓ Level falling over 30 days",
                 "Steady": "Level steady over 30 days"}.get(w["trend"], "Not enough data for a 30-day trend")
        feats.append({"geometry": point(w["lon"], w["lat"]), "attributes": {
            "site_no": w["site_no"], "site_name": w["name"], "fips": w["fips"], "county": w["county"],
            "level_class": percentile_class(w["pctl"]), "trend_class": w["trend"] or "Not enough data",
            "view_lvl": "wlvl", "view_trend": "wtr", "line1": well_level_text(w, short=False), "line2": trend,
            "link": w["link"]}})
    return feats


# ---------------------------------------------------------------- Sources window and header date
# (source keys, data, source, how often). Statuses follow one rule: a source is Late when its newest data is more
# than 2 days older than usual for that source.
SOURCE_TABLE = [
    (("dm_counties", "dm_state", "dm_map"), "Drought Monitor categories",
     "U.S. Drought Monitor: National Drought Mitigation Center (University of Nebraska-Lincoln), U.S. Department of "
     "Agriculture, National Oceanic and Atmospheric Administration", "Weekly"),
    (("soil",), "Soil moisture, 0-100 cm", "National Aeronautics and Space Administration, Short-term Prediction "
     "Research and Transition Center land model", "Daily"),
    (("palmer", "palmer_map"), "Palmer index", "National Oceanic and Atmospheric Administration, National Centers for "
     "Environmental Information (county values); map: gridMET gridded Palmer index, Western Regional Climate Center "
     "and Climate Engine, through Drought.gov", "Monthly"),
    (("eddi",), "Evaporative demand and flash drought signal", "National Oceanic and Atmospheric Administration, "
     "Physical Sciences Laboratory (Evaporative Demand Drought Index)", "Daily"),
    (("rain", "rain_maps"), "Observed rain", "National Weather Service, multi-sensor precipitation estimates", "Daily"),
    ((), "Normal rain (for % of normal)", "PRISM Climate Group, Oregon State University, 1991-2020 normals", "Fixed"),
    (("forecast",), "Rain forecast, next 7 days", "National Weather Service, Weather Prediction Center", "Daily"),
    (("flow",), "Streamflow", "U.S. Geological Survey, National Water Information System", "Every 15 minutes"),
    (("gw",), "Groundwater levels", "U.S. Geological Survey, National Water Information System", "Daily"),
    (("cpc",), "6-10 and 8-14 day outlooks", "National Oceanic and Atmospheric Administration, Climate Prediction Center",
     "Daily"),
    (("hazards",), "Hazards outlook, days 3-7", "National Oceanic and Atmospheric Administration, Climate Prediction "
     "Center. Its drought risk areas are forecasts, not Drought Monitor categories.", "Weekdays"),
    (("counties",), "County boundaries", "U.S. Census Bureau", "Fixed"),
    (("history", "normals"), "Rain history for the chart", "PRISM Climate Group daily rain through the Regional Climate "
     "Centers' Applied Climate Information System; 1991-2020 county normals from the National Centers for "
     "Environmental Information", "Daily")]


def source_latest(keys):
    """(the newest data date, how many days old it usually is at a 7 AM run, the Latest column text)."""
    key = keys[0] if keys else None
    if key in ("dm_counties", "dm_state", "dm_map"):
        return (DM_NOW, 9, f"Map of {day_text(DM_NOW)}, released {day_text(to_date(DM_NOW) + dt.timedelta(days=2))}") if DM_NOW else (None, 9, NA)
    if key == "soil":
        return (SOIL_DATE, 3, day_text(SOIL_DATE)) if SOIL_DATE else (None, 3, NA)
    if key == "palmer" and PALMER_MONTH:
        month_end = (pd.Period(PALMER_MONTH, "M").end_time).date()
        return month_end, 42, PALMER_MONTH_NAME + (f"; map {day_text(PALMER_MAP_DATE)}" if PALMER_MAP_DATE else "")
    if key == "eddi":
        return (EDDI_DATE, 4, f"2 weeks to {day_text(EDDI_DATE)}") if EDDI_DATE else (None, 4, NA)
    if key == "rain":
        return (RAIN_END.astimezone(CENTRAL).date(), 1, f"To {RAIN_END_TEXT}") if RAIN_END else (None, 1, NA)
    if key == "forecast":
        d = result("forecast", "issued")
        return (d, 1, f"Issued {day_text(d)}") if d else (None, 1, NA)
    if key == "flow":
        t = max((dt.datetime.fromisoformat(g["time"]) for g in GAGES), default=None)
        return (t.date(), 1, f"{day_text(t)}, {time_text(t)}") if t else (None, 1, NA)
    if key == "gw":
        d = max((w["date"] for w in WELLS), default=None)
        return (d, 2, day_text(d)) if d else (None, 2, NA)
    if key == "cpc":
        d = (CPC_DATES.get("c610p") or {}).get("issued")
        return (d, 2, f"Issued {day_text(d)}") if d else (None, 2, NA)
    if key == "hazards":
        d = result("hazards", "issued")
        return (d, 4, f"Issued {day_text(d)}") if d else (None, 4, NA)
    if key == "history":
        d = result("history", "through")
        return (d, 2, f"To {day_text(d)}") if d else (None, 2, NA)
    return None, None, "Fixed"


def source_status(keys):
    """(status for the Sources window, reason, run-summary level). Upstream outages and late data are WARN; only a
    fault in this notebook is FAIL."""
    newest, usual, _ = source_latest(keys)
    failed = [FETCHED[k] for k in keys if FETCHED.get(k)]
    level = "FAIL" if any(f["kind"] == "error" for f in failed) else "WARN"
    if keys and all(RESULTS.get(k) is None for k in keys):
        return "Not available", f"{failed[0]['text']}; will retry at the next run" if failed else "no data yet", level
    if usual is not None and newest is not None and (TODAY - to_date(newest)).days > usual + 2:
        return "Late", f"newest data is from {day_text(newest)}", level
    if failed:
        return "Not updated today", f"{failed[0]['text']}; yesterday's values kept; will retry at the next run", level
    return "Up to date", "", "PASS"


RUN_TEXT = f"{day_text(RUN_STARTED.astimezone(CENTRAL))}, {time_text(RUN_STARTED)}"


def sources_html():
    th = f"text-align:left;font-size:12px;color:{INK2};border-bottom:1px solid #CBD3DA;padding:5px 8px 5px 0"
    td = f"border-bottom:1px solid {LINE};padding:6px 8px 6px 0;vertical-align:top"
    rows = ""
    for keys, data, source, cadence in SOURCE_TABLE:
        status = source_status(keys)[0]
        color = "#1F6B37" if status == "Up to date" else RED
        latest_text = cadence if cadence == "Fixed" else f"{cadence}. {source_latest(keys)[2]}"
        rows += (f'<tr><td style="{td}">{esc(data)}</td><td style="{td}">{esc(source)}</td><td style="{td}">{esc(latest_text)}</td>'
                 f'<td style="{td};color:{color};font-weight:600;white-space:nowrap">{esc(status)}</td></tr>')
    return (f'<div style="font-size:13px;line-height:1.45;color:{INK}"><p style="margin:0 0 10px">The site refreshes every '
            f'source daily at 7 AM Central and rewrote this list on {RUN_TEXT}. A source is marked <b>Late</b> when it misses '
            f'its usual update by more than 2 days; its last values stay on the dashboard with their dates.</p>'
            f'<table style="border-collapse:collapse;width:100%"><tr><th style="{th};width:24%">Data</th><th style="{th}">Source</th>'
            f'<th style="{th};width:20%">Latest</th><th style="{th};width:10%">Status</th></tr>{rows}</table></div>')


# ---------------------------------------------------------------- everything the hosted layer gets this run
PLACES = [None] + COUNTIES                    # None = statewide
PLACE_ROWS, VIEW_ROWS = [], []
for _place in PLACES:
    _fips = STATE_FIPS if _place is None else _place["fips"]
    _county = "Missouri" if _place is None else _place["county"]
    _sort = 0 if _place is None else 1
    _hero, _bg, _fg = hero(_place)
    PLACE_ROWS.append({"fips": _fips, "county": _county, "sort": _sort, "hero_html": _hero, "hero_bg": _bg,
                       "hero_fg": _fg, "take_html": takeaway_html(_place)})
    _lines = {t: chart_lines(_place, t) for t in TOPICS}
    for _topic, _view, _label in VIEW_BUTTONS:
        VIEW_ROWS.append({"fips": _fips, "county": _county, "sort": _sort, "view_key": _view, "topic": _topic,
                          "nums_html": numbers_html(_place, _view), "chart_title_html": _lines[_topic][0],
                          "chart_note": _lines[_topic][1]})
BUTTON_ROWS = [{"topic": t, "topic_sort": TOPICS.index(t) + 1, "view_key": v, "view_label": l,
                "view_sort": i + 1} for i, (t, v, l) in enumerate(VIEW_BUTTONS)]
LEGEND_ROWS = [{"view_key": v, "html": legend_html(v)} for _, v, _ in VIEW_BUTTONS]
CHART_ROWS = chart_rows()
VIEW_FEATURES = view_features()
log(f"Prepared {len(PLACE_ROWS)} place rows, {len(VIEW_ROWS)} panel rows, {len(CHART_ROWS):,} chart rows, "
    f"{len(VIEW_FEATURES):,} map shapes, {len(GAGES)} streamgages and {len(WELLS)} wells.")