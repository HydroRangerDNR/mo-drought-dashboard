GW_HISTORY_YEARS = 10


def gw_daily(start, end):
    """Daily depth to water (feet below land surface) for every Missouri well with data in the window."""
    feats = usgs_features("daily", {"state_name": "Missouri", "parameter_code": "72019", "statistic_id": "00003",
                                    "time": f"{start.isoformat()}/{end.isoformat()}", "limit": 50000,
                                    "skipGeometry": "true", "properties": "monitoring_location_id,time,value"})
    df = pd.DataFrame([f["properties"] for f in feats], columns=["monitoring_location_id", "time", "value"])
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    df["time"] = pd.to_datetime(df["time"])
    return df.dropna(subset=["value"]).rename(columns={"monitoring_location_id": "site_id"})


def gw_long_record():
    """Ten years of daily levels before the chart's year, downloaded a year at a time and cached for 30 days."""
    path = cache_path("gw_history.csv.gz")
    if os.path.exists(path) and (time.time() - os.path.getmtime(path)) / 86400 < 30:
        return pd.read_csv(path, parse_dates=["time"])
    parts, end = [], TODAY - dt.timedelta(days=380)
    for _ in range(GW_HISTORY_YEARS):
        start = end - dt.timedelta(days=365)
        parts.append(gw_daily(start, end))
        end = start - dt.timedelta(days=1)
    hist = pd.concat(parts).drop_duplicates(["site_id", "time"])
    hist.to_csv(path, index=False)
    return hist


def same_season(past, day):
    """Each past year's mean depth within 7 days of this day of the year; None if fewer than 5 years."""
    gap = np.abs(past.index.dayofyear - day.dayofyear)
    win = past[np.minimum(gap, 365 - gap) <= 7]
    return win.groupby(win.index.year).mean() if win.index.year.nunique() >= 5 else None


def theil_sen(x, y):
    """Median of all pairwise slopes: a trend that one odd reading cannot swing."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    i, j = np.triu_indices(len(x), 1)
    ok = (x[j] - x[i]) != 0
    return float(np.median((y[j] - y[i])[ok] / (x[j] - x[i])[ok])) if ok.any() else 0.0


def fetch_groundwater(counties):
    """Latest level, rank and feet vs normal for the date, 30-day trend and weekly history for every active well."""
    recent = gw_daily(TODAY - dt.timedelta(days=400), TODAY)
    if recent.empty:
        raise RuntimeError("no daily groundwater levels returned")
    hist = gw_long_record()
    info = site_info(recent["site_id"].unique(), "gw_sites.json")
    history = {sid: h.set_index("time")["value"].sort_index() for sid, h in hist.groupby("site_id")}
    wells, weekly = [], {}
    for sid, g in recent.groupby("site_id"):
        g = g.sort_values("time").set_index("time")["value"]
        meta = info.get(sid, {})
        c = site_county(counties, meta)
        last_day = g.index.max()
        past = history.get(sid)
        if c is None or (pd.Timestamp(TODAY) - last_day).days > 30:
            continue
        now_depth = g[g.index > last_day - pd.Timedelta(days=7)].mean()
        years = same_season(past, last_day) if past is not None else None
        pct = ft = None
        if years is not None:
            pct = 100.0 * (np.sum(years.values > now_depth) + 0.5 * np.sum(years.values == now_depth)) / len(years)
            ft = round(float(years.median() - now_depth), 1)   # positive = more water than normal
        last30 = g[g.index > last_day - pd.Timedelta(days=30)]
        trend = None
        if len(last30) >= 15:
            change = -theil_sen((last30.index - last30.index[0]).days, last30.values) * 30   # level = -depth
            threshold = 0.10
            if past is not None and len(past) > 120:   # a quarter of this well's typical 30-day movement
                moves = past.resample("D").mean().interpolate(limit=10).diff(30).abs().dropna().iloc[::30]
                threshold = max(0.10, 0.25 * float(moves.median())) if len(moves) >= 6 else 0.10
            trend = "Rising" if change >= threshold else "Falling" if change <= -threshold else "Steady"
        series = []
        for w in CHART_WEEKS:
            wk = g[(g.index > pd.Timestamp(w - dt.timedelta(days=7))) & (g.index <= pd.Timestamp(w))]
            yrs = same_season(past, pd.Timestamp(w)) if len(wk) and past is not None else None
            series.append(round(float(yrs.median() - wk.mean()), 2) if yrs is not None else None)
        weekly[sid] = series
        wells.append({"site_id": sid, "site_no": sid.split("-", 1)[1], "name": site_title(meta.get("name") or sid),
                      "fips": c["fips"], "county": c["county"], "lon": meta.get("lon"), "lat": meta.get("lat"),
                      "date": last_day.date().isoformat(), "pctl": round(pct) if pct is not None else None,
                      "ft": ft, "trend": trend, "link": f"https://waterdata.usgs.gov/monitoring-location/{sid}/"})
    if len(wells) < 20:
        raise RuntimeError(f"only {len(wells)} active wells")
    return {"wells": wells, "weekly": weekly}