QPE_URL = "https://mapservices.weather.noaa.gov/raster/rest/services/obs/rfc_qpe/MapServer"
QPE_LAYERS = {28: "obs_24h", 40: "obs_72h", 56: "obs_7d", 227: "pn_30d", 186: "dep_120d"}
QPE_VIEWS = {"p30": 227, "r7": 56, "d120": 186}
WPC_URL = "https://mapservices.weather.noaa.gov/vector/rest/services/precip/wpc_qpf/MapServer"
WPC_BANDS = [0.01, 0.1, 0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0, 4.0, 5.0, 7.0, 10.0, 15.0, 20.0]
ACIS_URL = "https://data.rcc-acis.org/GridData"
# Class breaks that turn a NOAA legend range into a design K class (see VIEW_CLASSES).
K_BREAKS = {"p30": [25, 50, 75, 90, 110, 150], "r7": [0.01, 0.25, 0.5, 1, 2], "d120": [-4, -2, -1, 1, 2, 4],
            "qpf": [0.1, 0.25, 0.5, 1, 2]}
CHART_WEEKS = [TODAY - dt.timedelta(weeks=w) for w in range(51, -1, -1)]   # 52 weekly dates ending today


def k_class_of_label(view, label):
    """NOAA legend label -> design K class index for a rain view, using the middle of the label's range."""
    rng = label_range(label)
    if rng is None:
        return -1
    lo, hi = rng
    if hi is None:
        value = lo
    elif lo == -math.inf:
        value = hi - 1
    elif hi == math.inf:
        value = lo + 1
    else:
        value = (lo + hi) / 2
    return sum(1 for b in K_BREAKS[view] if value >= b)


def picture_view(url, sub, inside, to_class, blank_class=-1):
    """A NOAA map picture read onto the grid and recoded to design K classes with to_class(legend label). Cells where
    nothing is drawn get blank_class (for example "None" on the 7-day rain map, where no rain draws nothing)."""
    legend = noaa_legend(url, sub)
    raw = noaa_picture_classes(url, sub, legend)
    k = np.array([to_class(lab) for lab, _ in legend])[np.clip(raw, 0, None)]
    k = np.where(raw == -1, -1, np.where(raw == -2, blank_class, k))
    return np.where(inside, fill_seams(k, inside), -1).tolist()


def qpe_period_end():
    """NWS daily rain totals end at 12:00 UTC (6 AM Central standard time)."""
    end = RUN_STARTED.replace(hour=12, minute=0, second=0, microsecond=0)
    return end if RUN_STARTED >= end + dt.timedelta(minutes=45) else end - dt.timedelta(days=1)


QPE_TIME_BUDGET = 300   # seconds for sampling 345 points; the NWS service sometimes answers very slowly


def fetch_observed_rain(counties):
    """County averages of NWS observed rain at up to 3 points per county. One test request first, so a service that
    is down fails in about a minute, and a time budget, so a slow service cannot hold up the whole run."""
    # every county's first point, then every county's second, ...: if time runs out, each county still has a value
    points = [(c["fips"], c["samples"][i][0], c["samples"][i][1])
              for i in range(3) for c in counties if i < len(c["samples"])]
    deadline = time.time() + QPE_TIME_BUDGET

    def identify(p):
        if time.time() > deadline:
            raise RuntimeError("time budget used up")
        j = http_get(QPE_URL + "/identify", {
            "geometry": f"{p[1]},{p[2]}", "geometryType": "esriGeometryPoint", "sr": 4326,
            "layers": "all:" + ",".join(str(k) for k in QPE_LAYERS), "tolerance": 0, "mapExtent": "-96,35,-89,41",
            "imageDisplay": "800,600,96", "returnGeometry": "false", "f": "json"}, timeout=NOAA_TIMEOUT, tries=2)
        vals = {}
        for r in j.get("results", []):
            v = r.get("attributes", {}).get("Service Pixel Value")
            try:
                if r.get("layerId") in QPE_LAYERS and float(v) > -9000:
                    vals[QPE_LAYERS[r["layerId"]]] = float(v)
            except (TypeError, ValueError):
                pass
        return vals
    identify(points[0])
    sums = {}
    results = parallel(identify, points, workers=10)
    # GitHub version: a point whose request failed is asked once more, more slowly, so a few busy-server errors do
    # not leave counties blank (15 were blank on Dec 29, 2026). The time budget still applies.
    failed = [p for p, r in results if isinstance(r, Exception)]
    if failed and time.time() < deadline:
        retried = dict(parallel(identify, failed, workers=3))
        results = [(p, retried.get(p, r)) if isinstance(r, Exception) else (p, r) for p, r in results]
    for p, r in results:
        if not isinstance(r, Exception):
            for k, v in r.items():
                sums.setdefault(p[0], {}).setdefault(k, []).append(v)
    if len(sums) < 100:
        raise ServiceUnavailable(QPE_URL, f"rain values for only {len(sums)} counties")
    county = {f: {k: round(float(np.mean(v)), 2) for k, v in d.items()} for f, d in sums.items()}
    return {"end": qpe_period_end().isoformat(), "county": county}


def fetch_rain_maps(outline):
    """NWS pictures of 30-day % of normal, 7-day rain and 120-day departure, read onto the map grid."""
    inside = missouri_cells(outline)
    grids = {}
    for view, sub in QPE_VIEWS.items():
        grids[view] = picture_view(QPE_URL, sub, inside, lambda label: k_class_of_label(view, label),
                                   blank_class=0 if view == "r7" else -1)
    return {"grids": grids}


def fetch_rain_normals(counties):
    """1991-2020 average rain for each month, per county (NOAA NCEI), for the chart's % of normal."""
    def one(c):
        j = http_get(f"{CAG}/MO-{c['fips'][2:]}/pcp/1/0/1991-2020/data.json", timeout=60)
        by_month = {}
        for ym, v in (j.get("data") or {}).items():
            v = v.get("value") if isinstance(v, dict) else v
            if v is not None and float(v) >= 0:
                by_month.setdefault(int(ym[4:6]), []).append(float(v))
        return [round(float(np.mean(by_month[m])), 3) for m in range(1, 13)]
    got = {c["fips"]: r for c, r in parallel(one, counties) if not isinstance(r, Exception)}
    if len(got) < 110:
        raise ServiceUnavailable(CAG, f"normals for only {len(got)} counties")
    return {"normals": got}


def fetch_rain_history(counties, normals):
    """For each chart week and county: rain in the 30 days before that date as % of the 1991-2020 normal."""
    if not normals:
        raise RuntimeError("the 1991-2020 rain normals are not available")
    start = CHART_WEEKS[0] - dt.timedelta(days=31)
    j = http_post_json(ACIS_URL, {"state": "MO", "grid": "21", "sdate": start.isoformat(), "edate": TODAY.isoformat(),
                                  "elems": [{"name": "pcpn", "area_reduce": "county_mean"}]})
    daily = {}
    for day, vals in j.get("data", []):
        for fips, v in (vals or {}).items():
            if fips.startswith("29") and v is not None and v > -900:
                daily.setdefault(fips, {})[day] = float(v)
    if len(daily) < 100:
        raise RuntimeError(f"daily rain for only {len(daily)} counties")
    last_day = max(max(d) for d in daily.values())
    pct = {}
    for c in counties:
        days, nrm = daily.get(c["fips"], {}), normals.get(c["fips"])
        series = []
        for w in CHART_WEEKS:
            window = [w - dt.timedelta(days=i) for i in range(1, 31)]
            have = [days[d.isoformat()] for d in window if d.isoformat() in days]
            normal = sum(nrm[d.month - 1] / pd.Period(d, "M").days_in_month for d in window) if nrm else 0
            series.append(round(100 * sum(have) / normal) if len(have) >= 27 and normal > 0 else None)
        pct[c["fips"]] = series
    return {"weeks": [w.isoformat() for w in CHART_WEEKS], "pct": pct, "through": last_day}


def polygons_at(features, xs, ys, value_fn):
    """For Esri JSON polygons in lon/lat: per point, the largest value_fn(attributes) of the polygons containing it."""
    xs, ys = np.asarray(xs, float), np.asarray(ys, float)
    out = [None] * len(xs)
    for f in features:
        rings = (f.get("geometry") or {}).get("rings")
        if not rings:
            continue
        hit = points_in_rings(rings, xs, ys)
        v = value_fn(f["attributes"])
        for i in np.where(hit)[0]:
            if v is not None and (out[i] is None or v > out[i]):
                out[i] = v
    return out


def query_polygons(base, layer, out_fields="*"):
    """Polygons of one NOAA vector layer that touch the box around Missouri, in lon/lat."""
    j = http_get(f"{base}/{layer}/query", {
        "where": "1=1", "geometry": ",".join(str(v) for v in MO_BBOX), "geometryType": "esriGeometryEnvelope",
        "inSR": 4326, "spatialRel": "esriSpatialRelIntersects", "outFields": out_fields, "returnGeometry": "true",
        "outSR": 4326, "maxAllowableOffset": 0.01, "f": "json"}, timeout=NOAA_TIMEOUT, tries=2)
    return j.get("features", [])


def fetch_rain_forecast(counties, outline):
    """WPC 7-day forecast: the band covering most of each county, and the map picture."""
    feats = query_polygons(WPC_URL, 11)
    issued = feats[0]["attributes"].get("issue_time") if feats else None
    county = {}
    for c in counties:
        xs, ys = [p[0] for p in c["samples"]], [p[1] for p in c["samples"]]
        vals = [v or 0.0 for v in polygons_at(feats, xs, ys, lambda a: a.get("qpf"))]
        county[c["fips"]] = max(set(vals), key=lambda v: (vals.count(v), v))   # most common band; ties go wetter
    grid = picture_view(WPC_URL, 11, missouri_cells(outline), lambda label: k_class_of_label("qpf", label), blank_class=0)
    return {"issued": str(issued or TODAY)[:10], "band": county, "grid": grid}


def band_text(lo):
    """WPC band lower bound -> '0.25 to 0.5 in'."""
    if not is_num(lo) or lo < 0.01:
        return "Less than 0.01 in"
    hi = next((b for b in WPC_BANDS if b > lo + 1e-9), None)
    return f"{lo:g} to {hi:g} in" if hi else f"{lo:g} in or more"


def band_middle(lo):
    hi = next((b for b in WPC_BANDS if b > (lo or 0) + 1e-9), None)
    return 0.0 if not lo or lo < 0.01 else (lo + hi) / 2 if hi else lo