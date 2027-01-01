USGS_OGC = "https://api.waterdata.usgs.gov/ogcapi/v1/collections"
USGS_STATS = "https://api.waterdata.usgs.gov/statistics/v0/observationNormals"
USGS_LEGACY_STATS = "https://waterservices.usgs.gov/nwis/stat/"
PCTS = [5, 10, 25, 50, 75, 90, 95]
SMALL_WORDS = {"at", "near", "of", "the", "and", "on", "in", "to", "above", "below"}


def usgs_headers():
    return {"X-Api-Key": USGS_API_KEY} if USGS_API_KEY else {}


def usgs_features(collection, params):
    """Every feature of a USGS Water Data API collection, following its 'next' links."""
    data = http_get(f"{USGS_OGC}/{collection}/items", {"f": "json", **params}, headers=usgs_headers(), timeout=180, tries=5)
    feats = []
    while True:
        feats += data.get("features", [])
        nxt = next((l["href"] for l in data.get("links", []) if l.get("rel") == "next"), None)
        if not nxt or not data.get("features"):
            return feats
        data = http_get(nxt, headers=usgs_headers(), timeout=180, tries=5)


def site_info(site_ids, cache_name):
    """Name, county and location of each monitoring site, cached and topped up as new sites appear."""
    cache = load_cache(cache_name) or {}
    need = sorted(set(site_ids) - set(cache))
    for i in range(0, len(need), 50):
        for f in usgs_features("monitoring-locations", {"id": ",".join(need[i:i + 50]), "limit": 500}):
            p = f["properties"]
            lon, lat = (f.get("geometry") or {}).get("coordinates", [None, None])[:2]
            cache[f["id"]] = {"name": p.get("monitoring_location_name"), "county_code": p.get("county_code"),
                              "lon": lon, "lat": lat}
    if need:
        save_cache(cache_name, cache)
    return cache


def site_title(name):
    """'HINKSON CREEK AT COLUMBIA, MO' -> 'Hinkson Creek at Columbia'."""
    name = re.sub(r",?\s+(MO|Mo|Missouri)\.?$", "", (name or "").strip())
    words = []
    for i, w in enumerate(name.split()):
        low = "near" if w.lower() == "nr" else w.lower()
        words.append(low if i > 0 and low in SMALL_WORDS else
                     w[:1].upper() + w[1:].lower() if (w.isupper() or w.islower()) else w)
    # GitHub version: the department's own name, and "above", which the USGS shortens to "AB"
    return re.sub(r"(?<=\w) Ab\b", " above", " ".join(words)).replace("Modnr", "MoDNR")


def site_county(counties, info):
    """County record for a site: from its USGS county code, or by its location."""
    by_fips = {c["fips"]: c for c in counties}
    fips = "29" + str(info.get("county_code") or "").zfill(3)
    if fips in by_fips:
        return by_fips[fips]
    return county_of_point(counties, info["lon"], info["lat"]) if info.get("lon") is not None else None


def flow_statistics(site_ids):
    """Day-of-year flow percentiles (5th..95th) per gage, cached; each gage is refreshed every 30 days. The legacy
    USGS statistics service answers 10 gages per request; gages it misses use the newer statistics API."""
    cache = load_cache("flow_stats.json") or {}
    # GitHub version: "all" marks gages asked for with every statistic (see below); the others are asked again once.
    need = [s for s in site_ids if (TODAY - to_date(cache.get(s, {}).get("fetched", "2000-01-01"))).days >= 30
            or not cache.get(s, {}).get("all")]
    nums = [s.split("-", 1)[1] for s in need]
    for i in range(0, len(nums), 10):
        try:
            txt = http_get(USGS_LEGACY_STATS, {"format": "rdb", "sites": ",".join(nums[i:i + 10]), "statReportType": "daily",
                                               # asked for by name, the 90th percentile comes back blank for every gage
                                               "statTypeCd": "all", "parameterCd": "00060"},
                           expect="text", timeout=240, tries=2)
        except (RuntimeError, ValueError) as e:     # the newer API below covers these gages
            log("  legacy statistics request failed:", str(e)[:120])
            continue
        lines = [l for l in txt.splitlines() if l and not l.startswith("#")]
        header = lines[0].split("\t") if lines else []
        fresh = {}      # GitHub version: a new answer replaces the saved one (setdefault below kept the old values)
        for line in lines[2:]:
            r = dict(zip(header, line.split("\t")))
            rec = fresh.setdefault("USGS-" + r["site_no"], {"doy": {}, "years": 0, "all": True})
            rec["fetched"] = TODAY.isoformat()
            key = f"{int(r['month_nu']):02d}-{int(r['day_nu']):02d}"
            rec["doy"].setdefault(key, [float(r[f"p{p:02d}_va"]) if r.get(f"p{p:02d}_va") else None for p in PCTS])
            rec["years"] = max(rec["years"], int(r.get("count_nu") or 0))
        cache.update(fresh)
    missing = [s for s in need if cache.get(s, {}).get("fetched") != TODAY.isoformat()][:60]

    def newer_api(sid):
        j = http_get(USGS_STATS, {"monitoring_location_id": sid, "parameter_code": "00060",
                                  "computation_type": "percentile"}, headers=usgs_headers(), timeout=90, tries=2)
        doy, years = {}, 0
        for f in j.get("features", []):
            for d in f["properties"].get("data", []):
                for v in d.get("values", []):
                    if v.get("time_of_year_type") == "day_of_year" and "values" in v:
                        pc = [int(x) for x in v["percentiles"]]
                        vals = [float(x) if x not in (None, "") and math.isfinite(float(x)) else None for x in v["values"]]
                        doy[v["time_of_year"]] = [vals[pc.index(p)] if p in pc else None for p in PCTS]
                        years = v.get("sample_count") or years
        return {"doy": doy, "years": years, "fetched": TODAY.isoformat()}
    for sid, r in parallel(newer_api, missing, workers=3):
        if not isinstance(r, Exception):   # a failed request is retried on the next run
            cache[sid] = {**r, "all": True}
    save_cache("flow_stats.json", cache)
    return cache


def percentile_in(value, stats):
    """Where a flow falls among the 5th..95th percentiles for its date (interpolated); None if too few."""
    pairs = [(p, v) for p, v in zip(PCTS, stats or []) if is_num(v)]
    if not is_num(value) or len(pairs) < 4:
        return None
    ps, vs = zip(*pairs)
    if value <= vs[0]:
        return float(min(ps[0], 4.0)) if value < vs[0] else float(ps[0])
    if value >= vs[-1]:
        return float(max(ps[-1], 96.0)) if value > vs[-1] else float(ps[-1])
    return float(np.interp(value, vs, ps))


def fetch_streamflow(counties):
    """Latest flow, rank for the date, 7-day direction and a weekly percentile history for every active gage."""
    latest = {}
    for f in usgs_features("latest-continuous", {"state_name": "Missouri", "parameter_code": "00060", "limit": 2000,
                                                 "skipGeometry": "true"}):
        p = f["properties"]
        try:
            t, v = pd.Timestamp(p["time"]).tz_convert("UTC"), float(p["value"])
        except (TypeError, ValueError, KeyError):
            continue
        if p["monitoring_location_id"] not in latest or t > latest[p["monitoring_location_id"]][0]:
            latest[p["monitoring_location_id"]] = (t, v)
    now = pd.Timestamp.now(tz="UTC")
    latest = {s: tv for s, tv in latest.items() if (now - tv[0]).total_seconds() < 3 * 86400}
    if len(latest) < 50:
        raise RuntimeError(f"only {len(latest)} gages reporting")
    info = site_info(latest, "flow_sites.json")
    stats = flow_statistics(sorted(latest))
    start = CHART_WEEKS[0] - dt.timedelta(days=7)
    daily = pd.DataFrame([f["properties"] for f in usgs_features("daily", {
        "state_name": "Missouri", "parameter_code": "00060", "statistic_id": "00003", "limit": 50000,
        "time": f"{start.isoformat()}/{TODAY.isoformat()}", "skipGeometry": "true",
        "properties": "monitoring_location_id,time,value"})], columns=["monitoring_location_id", "time", "value"])
    daily["value"] = pd.to_numeric(daily["value"], errors="coerce")
    daily["time"] = pd.to_datetime(daily["time"]).dt.date
    daily = daily.dropna(subset=["value"])
    gages, weekly = [], {}
    for sid, (t, value) in latest.items():
        meta = info.get(sid, {})
        c = site_county(counties, meta)
        if c is None:
            continue
        st = stats.get(sid, {})
        doy = st.get("doy") or {}
        local = t.tz_convert(CENTRAL)
        ranked = (st.get("years") or 0) >= 10
        pct = percentile_in(value, doy.get(f"{local.month:02d}-{local.day:02d}")) if ranked else None
        g = daily[daily["monitoring_location_id"] == sid].sort_values("time")
        trend = None
        if len(g) >= 10:
            recent = g["value"].iloc[-3:].mean()
            before = g[g["time"] <= g["time"].iloc[-1] - dt.timedelta(days=7)]["value"].tail(3).mean()
            if before and before > 0:
                change = 100 * (recent - before) / before
                trend = "up" if change >= 10 else "down" if change <= -10 else "steady"
        series = []
        if ranked and len(g):
            daily_pct = {d: percentile_in(v, doy.get(f"{d.month:02d}-{d.day:02d}")) for d, v in zip(g["time"], g["value"])}
            for w in CHART_WEEKS:
                week = [daily_pct.get(w - dt.timedelta(days=i)) for i in range(1, 8)]
                week = [x for x in week if x is not None]
                series.append(round(float(np.mean(week)), 1) if week else None)
        weekly[sid] = series
        gages.append({"site_id": sid, "site_no": sid.split("-", 1)[1], "name": site_title(meta.get("name") or sid),
                      "fips": c["fips"], "county": c["county"], "lon": meta["lon"], "lat": meta["lat"],
                      "flow": value, "time": local.isoformat(), "pctl": round(pct) if pct is not None else None,
                      "trend": trend, "link": f"https://waterdata.usgs.gov/monitoring-location/{sid}/"})
    return {"gages": gages, "weekly": weekly}