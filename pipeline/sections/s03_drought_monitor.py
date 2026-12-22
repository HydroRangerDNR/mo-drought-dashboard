USDM_COUNTY_API = "https://usdmdataservices.unl.edu/api/CountyStatistics/GetDroughtSeverityStatisticsByAreaPercent"
USDM_STATE_API = "https://usdmdataservices.unl.edu/api/StateStatistics/GetDroughtSeverityStatisticsByAreaPercent"
USDM_MAP = "https://droughtmonitor.unl.edu/data/json/usdm_current.json"
CAG = "https://www.ncei.noaa.gov/access/monitoring/climate-at-a-glance/county/time-series"
DM_WEEKS = 64   # 52 weeks for the chart plus 12 more for "12 weeks ago" comparisons


def usdm_shares(url, aoi, key_column):
    """Percent of area in None, D0..D4 (categorical: each category alone) per week -> {key: {date: [6 numbers]}}."""
    start = TODAY - dt.timedelta(weeks=DM_WEEKS)
    txt = http_get(url, {"aoi": aoi, "startdate": f"{start:%m/%d/%Y}", "enddate": f"{TODAY:%m/%d/%Y}",
                         "statisticsType": 2}, expect="text", timeout=180)
    df = pd.read_csv(io.StringIO(txt), dtype={key_column: str})
    out = {}
    for r in df.to_dict("records"):
        d = dt.datetime.strptime(str(r["MapDate"]), "%Y%m%d").date().isoformat()
        key = str(r[key_column]).zfill(5) if key_column == "FIPS" else "MO"
        out.setdefault(key, {})[d] = [float(r[c]) for c in ("None", "D0", "D1", "D2", "D3", "D4")]
    return out


def fetch_dm_counties():
    """Weekly Drought Monitor shares for every county."""
    shares = usdm_shares(USDM_COUNTY_API, "MO", "FIPS")
    if len(shares) < 100:
        raise RuntimeError(f"only {len(shares)} counties returned")
    return {"shares": shares}


def fetch_dm_state():
    """Weekly Drought Monitor shares for Missouri as a whole."""
    return {"shares": usdm_shares(USDM_STATE_API, "29", "StateAbbreviation")["MO"]}


def fetch_dm_map():
    """This week's Drought Monitor areas, clipped to a box around Missouri (the file carries no date; the map is the
    same week as the county statistics)."""
    j = http_get(USDM_MAP, timeout=240)
    box = (MO_BBOX[0] - 0.6, MO_BBOX[1] - 0.6, MO_BBOX[2] + 0.6, MO_BBOX[3] + 0.6)
    areas = []
    for f in j.get("features", []):
        dm = f["properties"].get("DM")
        g = f.get("geometry") or {}
        polys = g.get("coordinates") if g.get("type") == "MultiPolygon" else [g.get("coordinates") or []]
        rings = []
        for poly in polys:
            for ring in poly:
                xs, ys = [p[0] for p in ring], [p[1] for p in ring]
                if not ring or max(xs) < box[0] or min(xs) > box[2] or max(ys) < box[1] or min(ys) > box[3]:
                    continue
                clipped = clip_ring(ring, box)
                if clipped:
                    rings.append(simplify(clipped, 0.002))
        if rings and dm is not None:
            areas.append({"dm": int(dm), "rings": rings})
    if not areas:
        raise RuntimeError("no Drought Monitor areas near Missouri")
    return {"areas": areas}


def fetch_palmer(counties):
    """NOAA NCEI monthly Palmer Drought Severity Index for every county; the latest month most counties have."""
    def one(c):
        url = f"{CAG}/MO-{c['fips'][2:]}/pdsi/1/0/{{}}/data.json"
        try:
            j = http_get(url.format(f"{TODAY.year - 1}-{TODAY.year}"), timeout=60)
        except ValueError:
            # The service answers 404 while the newest year has no data yet (January until early February); then ask
            # for the two years before it.
            j = http_get(url.format(f"{TODAY.year - 2}-{TODAY.year - 1}"), timeout=60)
        vals = {ym: (v.get("value") if isinstance(v, dict) else v) for ym, v in (j.get("data") or {}).items()}
        return {ym: float(v) for ym, v in vals.items() if v is not None and float(v) > -99}
    got = {c["fips"]: r for c, r in parallel(one, counties) if not isinstance(r, Exception) and r}
    if len(got) < 100:
        raise ServiceUnavailable(CAG, f"Palmer values for only {len(got)} counties")
    month = pd.Series([max(v) for v in got.values()]).mode().iloc[0]
    return {"month": f"{month[:4]}-{month[4:]}", "values": {f: v[month] for f, v in got.items() if month in v}}

GRIDMET_TILES = "https://storage.googleapis.com/noaa-nidis-drought-gov-data/current-conditions/tile/v1/ce-wrcc-gridmet-pdsi"
# gridMET Palmer tile colors, from -5 or less (extreme drought) to +5 or more (extremely wet), and their design K class
GRIDMET_COLORS = ["#730000", "#E60000", "#FFAA00", "#FCD37F", "#FFFF00", "#FFFFFF", "#AAFF55", "#01FFFF", "#00AAFF",
                  "#0000FF", "#0000AA"]
GRIDMET_TO_K = [0, 0, 1, 2, 3, 4, 5, 6, 6, 6, 6]


def fetch_palmer_map(outline):
    """gridMET gridded Palmer index (Drought.gov map tiles, updated about every 5 days) for the Palmer map view; the
    numbers beside the map use the NCEI monthly county values above."""
    info = http_get(GRIDMET_TILES + "/info.json", timeout=30)
    raw = tile_classes(GRIDMET_TILES, GRIDMET_COLORS)
    inside = missouri_cells(outline)
    k = np.where(raw >= 0, np.array(GRIDMET_TO_K)[np.clip(raw, 0, 10)], -1)
    return {"date": str(info["date"])[:10], "grid": np.where(inside, fill_seams(k, inside), -1).tolist()}