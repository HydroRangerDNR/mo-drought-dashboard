# ---------------------------------------------------------------- GitHub version: hydrographs for the site pop-ups
# New in the GitHub version (the notebook has no hydrographs): one small file per streamgage and well with a year of
# daily values and the normal range for each date, plus the NWS river forecast point (and its flood stages) at each
# streamgage that is one. The site's pop-up draws them; it loads the last 7 days of 15-minute data and the NWS forecast
# itself, live. This section reuses the notebook's own helpers and caches: USGS daily values (usgs_features, gw_daily),
# the day-of-year flow percentiles that section 5 keeps in flow_stats.json, and the 10 years of well levels that
# section 6 keeps in gw_history.csv.gz. Like every source it runs through run_source, so a failure keeps yesterday's
# files.
HYDRO_DAYS = 366                                   # a year of daily values, ending today
NWPS_GAUGES = "https://api.water.noaa.gov/nwps/v1/gauges"
BAND_PCTS = [10, 25, 50, 75, 90]                   # flow percentiles drawn as the normal range (from PCTS of section 5)


def hydro_days():
    start = TODAY - dt.timedelta(days=HYDRO_DAYS - 1)
    return start, [start + dt.timedelta(days=i) for i in range(HYDRO_DAYS)]


def three_digits(v):
    """Flow rounded to 3 significant digits (USGS reports about that many)."""
    if not is_num(v):
        return None
    return float(f"{v:.3g}")


def two_decimals(v):
    return round(float(v), 2) if is_num(v) else None


def values_by_day(series, days, rounder):
    """A pandas Series indexed by date -> one value (or None) for each day in days."""
    lookup = {d: v for d, v in zip(series.index, series.values)}
    return [rounder(lookup.get(d)) for d in days]


# ---------------------------------------------------------------- streamgages
def gage_hydrographs(gages):
    """Daily mean flow for the last year and the 10th-90th percentiles for each date (USGS day-of-year statistics,
    shown only for gages with 10 or more years, the notebook's ranking rule)."""
    start, days = hydro_days()
    daily = pd.DataFrame([f["properties"] for f in usgs_features("daily", {
        "state_name": "Missouri", "parameter_code": "00060", "statistic_id": "00003", "limit": 50000,
        "time": f"{start.isoformat()}/{TODAY.isoformat()}", "skipGeometry": "true",
        "properties": "monitoring_location_id,time,value"})], columns=["monitoring_location_id", "time", "value"])
    daily["value"] = pd.to_numeric(daily["value"], errors="coerce")
    daily["time"] = pd.to_datetime(daily["time"]).dt.date
    daily = daily.dropna(subset=["value"])
    by_site = {sid: g.set_index("time")["value"] for sid, g in daily.groupby("monitoring_location_id")}
    stats = load_cache("flow_stats.json") or {}
    files = {}
    for g in gages:
        st = stats.get(g["site_id"]) or {}
        ranked = (st.get("years") or 0) >= 10
        band = {f"p{p}": [] for p in BAND_PCTS}
        for d in days:
            row = (st.get("doy") or {}).get(f"{d.month:02d}-{d.day:02d}") if ranked else None
            for p in BAND_PCTS:
                band[f"p{p}"].append(three_digits(row[PCTS.index(p)]) if row else None)
        values = values_by_day(by_site.get(g["site_id"], pd.Series(dtype=float)), days, three_digits)
        files[g["site_no"]] = {"site_no": g["site_no"], "kind": "gage", "name": g["name"],
                               "units": "cubic feet per second",
                               "daily": {"start": start.isoformat(), "values": values, **band}, "nws": None}
    if sum(1 for f in files.values() if any(v is not None for v in f["daily"]["values"])) < 50:
        raise RuntimeError("daily flow for fewer than 50 streamgages")
    return files


def nws_forecast_points():
    """NWS river forecast points in Missouri: USGS site number -> forecast point id, name and flood stages."""
    listing = http_get(NWPS_GAUGES, {"bbox.xmin": MO_BBOX[0], "bbox.ymin": MO_BBOX[1], "bbox.xmax": MO_BBOX[2],
                                     "bbox.ymax": MO_BBOX[3], "srid": "EPSG_4326"}, timeout=60)
    lids = [g["lid"] for g in listing.get("gauges", []) if (g.get("state") or {}).get("abbreviation") == "MO"]

    def one(lid):
        d = http_get(f"{NWPS_GAUGES}/{lid}", timeout=30, tries=2)
        cats = (d.get("flood") or {}).get("categories") or {}
        flood = {}
        for level in ("action", "minor", "moderate", "major"):
            stage = (cats.get(level) or {}).get("stage")
            flood[level] = stage if is_num(stage) and stage > -999 else None
        return {"lid": lid, "usgs": (d.get("usgsId") or "").strip(), "name": d.get("name"), "flood": flood, "units": "ft"}
    points = [r for _, r in parallel(one, lids) if not isinstance(r, Exception)]
    if len(points) < 0.8 * len(lids) or not points:
        raise ServiceUnavailable(NWPS_GAUGES, f"details for only {len(points)} of {len(lids)} forecast points")
    return {"by_usgs": {p["usgs"]: {k: p[k] for k in ("lid", "name", "flood", "units")} for p in points if p["usgs"]}}


# ---------------------------------------------------------------- wells
def season_years(past_doy, past_year, past_values, day):
    """The notebook's same_season rule (section 6) for numpy arrays: each past year's mean depth within 7 days of this
    day of the year, or None when fewer than 5 years have values."""
    gap = np.abs(past_doy - day.timetuple().tm_yday)
    in_window = np.minimum(gap, 365 - gap) <= 7
    years = past_year[in_window]
    if len(np.unique(years)) < 5:
        return None
    sums = pd.Series(past_values[in_window]).groupby(years).mean()
    return sums.values


def well_hydrographs(wells):
    """Daily depth for the last year with the 25th-75th percentile of the same dates in the well's past 10 years, and a
    weekly record of all the years on file."""
    start, days = hydro_days()
    recent = gw_daily(start - dt.timedelta(days=7), TODAY)
    hist = gw_long_record()
    files = {}
    for w in wells:
        sid = w["site_id"]
        now = recent[recent["site_id"] == sid].set_index("time")["value"].sort_index()
        now.index = now.index.date
        past = hist[hist["site_id"] == sid].set_index("time")["value"].sort_index()
        band = {"p25": [], "p50": [], "p75": []}
        if len(past):
            doy, year, vals = past.index.dayofyear.values, past.index.year.values, past.values.astype(float)
        for d in days:
            yearly = season_years(doy, year, vals, d) if len(past) else None
            for p in (25, 50, 75):
                band[f"p{p}"].append(two_decimals(np.percentile(yearly, p)) if yearly is not None else None)
        everything = pd.concat([past, pd.Series(now.values, index=pd.to_datetime(list(now.index)))])
        everything = everything[~everything.index.duplicated(keep="last")].sort_index()
        weekly = everything.resample("7D").mean() if len(everything) else everything
        files[w["site_no"]] = {
            "site_no": w["site_no"], "kind": "well", "name": w["name"], "units": "feet below land surface",
            "daily": {"start": start.isoformat(), "values": values_by_day(now, days, two_decimals), **band},
            "longterm": {"start": weekly.index[0].date().isoformat() if len(weekly) else start.isoformat(),
                         "step_days": 7, "values": [two_decimals(v) for v in weekly.values]}}
    if len(files) < 20:
        raise RuntimeError(f"hydrographs for only {len(files)} wells")
    return files


# ---------------------------------------------------------------- run both (each keeps its last good result on failure)
def fetch_hydrographs():
    return {"files": {**gage_hydrographs(GAGES), **well_hydrographs(WELLS)}}


run_source("nws", "NWS river forecast points", nws_forecast_points, keep_days=30)
run_source("hydro", "Hydrographs for the site pop-ups (USGS)", fetch_hydrographs)
NWS_BY_USGS = result("nws", "by_usgs", {})
HYDRO_FILES = {}
for _site_no, _file in (result("hydro", "files", {}) or {}).items():
    if _file["kind"] == "gage":
        _file = {**_file, "nws": NWS_BY_USGS.get(_site_no)}
    HYDRO_FILES[f"hydro/{_site_no}.json"] = _file
log(f"Prepared {len(HYDRO_FILES)} hydrograph files; {sum(1 for f in HYDRO_FILES.values() if f.get('nws'))} streamgages "
    "are NWS forecast points.")
