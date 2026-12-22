SPORT_TILES = "https://storage.googleapis.com/noaa-nidis-drought-gov-data/current-conditions/tile/v1/nasa-sport-3km"
SPORT_COLORS = ["#730000", "#E60000", "#FFAA00", "#FCD37F", "#FFFF00", "#C8C8C8", "#E1FFFF", "#96D2FA", "#50A5F5",
                "#2882F0", "#1464D2"]
SPORT_LABELS = ["0-2nd", "2nd-5th", "5th-10th", "10th-20th", "20th-30th", "30th-70th", "70th-80th", "80th-90th",
                "90th-95th", "95th-98th", "98th-100th"]
SPORT_TO_K = [0, 0, 1, 2, 3, 4, 5, 5, 5, 5, 5]      # SPoRT class -> design K soil class
EDDI_URL = "https://www.ncei.noaa.gov/pub/data/nidis/geotiff/eddi/EDDI_02wk.tif"
CPC_URLS = {"610": "https://mapservices.weather.noaa.gov/vector/rest/services/outlooks/cpc_6_10_day_outlk/MapServer",
            "814": "https://mapservices.weather.noaa.gov/vector/rest/services/outlooks/cpc_8_14_day_outlk/MapServer"}
CPC_PRODUCTS = {"c610p": ("610", 1), "c814p": ("814", 1), "c610t": ("610", 0), "c814t": ("814", 0)}
HAZARDS_URL = "https://mapservices.weather.noaa.gov/vector/rest/services/hazards/cpc_weather_hazards/MapServer"


def cells_by_county(counties):
    """Indexes of the grid cells whose centers fall in each county."""
    lon, lat = np.meshgrid(GRID_LONS, GRID_LATS)
    out = {}
    for c in counties:
        x0, y0, x1, y1 = c["bbox"]
        near = np.where((lon.ravel() >= x0) & (lon.ravel() <= x1) & (lat.ravel() >= y0) & (lat.ravel() <= y1))[0]
        out[c["fips"]] = near[points_in_rings(c["rings"], lon.ravel()[near], lat.ravel()[near])]
    return out


def fetch_soil(counties, outline):
    """Soil moisture percentile class per grid cell (from map tile colors) and the median class per county."""
    info = http_get(SPORT_TILES + "/info.json", timeout=30)
    sport = tile_classes(SPORT_TILES, SPORT_COLORS)
    county = {}
    for fips, idx in cells_by_county(counties).items():
        vals = sport.ravel()[idx]
        vals = vals[vals >= 0]
        if len(vals):
            county[fips] = int(np.median(vals))
    if len(county) < 100:
        raise RuntimeError(f"soil moisture for only {len(county)} counties")
    inside = missouri_cells(outline)
    k = np.where(sport >= 0, np.array(SPORT_TO_K)[np.clip(sport, 0, 10)], -1)
    return {"date": dt.datetime.strptime(str(info["date"]), "%Y%m%d").date().isoformat(), "county": county,
            "grid": np.where(inside, fill_seams(k, inside), -1).tolist()}


def read_geotiff(b):
    """Minimal reader for the uncompressed, single-band GeoTIFF that NOAA publishes for EDDI."""
    bo = "<" if b[:2] == b"II" else ">"
    off = struct.unpack(bo + "I", b[4:8])[0]
    sizes = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 11: 4, 12: 8, 16: 8}
    fmt = {1: "B", 3: "H", 4: "I", 11: "f", 12: "d", 16: "Q"}
    tags = {}
    for i in range(struct.unpack(bo + "H", b[off:off + 2])[0]):
        e = b[off + 2 + 12 * i: off + 14 + 12 * i]
        tag, typ, cnt = struct.unpack(bo + "HHI", e[:8])
        size = sizes.get(typ, 1) * cnt
        data = e[8:12] if size <= 4 else b[struct.unpack(bo + "I", e[8:12])[0]:][:size]
        if typ == 2:
            tags[tag] = data[:cnt].decode("latin-1").rstrip("\x00")
        elif typ in fmt:
            tags[tag] = struct.unpack(bo + fmt[typ] * cnt, data[:size])
    if tags.get(259, (1,))[0] != 1:
        raise RuntimeError("the EDDI GeoTIFF is compressed; this reader handles uncompressed files only")
    w, h = tags[256][0], tags[257][0]
    dtype = {(3, 64): "f8", (3, 32): "f4"}[(tags.get(339, (1,))[0], tags[258][0])]
    raw = b"".join(b[o:o + c] for o, c in zip(tags[273], tags[279]))
    arr = np.frombuffer(raw, dtype=np.dtype(dtype).newbyteorder(bo)).astype(float)[: w * h].reshape(h, w)
    sx, sy = tags[33550][0], tags[33550][1]
    tie = tags[33922]
    nodata = float(tags[42113]) if 42113 in tags else None
    if nodata is not None:
        arr[arr == nodata] = np.nan
    arr[arr < -900] = np.nan
    return arr, (tie[3] - tie[0] * sx, sx, tie[4] + tie[1] * sy, -sy), tags.get(42112, "")


def eddi_k_class(z):
    """EDDI z-score -> design K class: top 2%, 95th-98th, 90th-95th, 80th-90th, near normal, lower than normal."""
    if not is_num(z):
        return -1
    for i, threshold in enumerate([2.054, 1.645, 1.282, 0.842]):
        if z >= threshold:
            return i
    return 4 if z > -0.842 else 5


def fetch_eddi(counties, outline):
    """2-week evaporative demand (a z-score) per county and per grid cell."""
    arr, (x0, sx, y0, sy), meta = read_geotiff(http_get(EDDI_URL, expect="bytes", timeout=120))

    def at(lons, lats):
        rows, cols = ((np.asarray(lats) - y0) / sy).astype(int), ((np.asarray(lons) - x0) / sx).astype(int)
        ok = (rows >= 0) & (rows < arr.shape[0]) & (cols >= 0) & (cols < arr.shape[1])
        out = np.full(rows.shape, np.nan)
        out[ok] = arr[rows[ok], cols[ok]]
        return out
    county = {}
    for c in counties:
        v = at([p[0] for p in c["samples"]], [p[1] for p in c["samples"]])
        if np.isfinite(v).any():
            county[c["fips"]] = round(float(np.nanmean(v)), 2)
    lon, lat = np.meshgrid(GRID_LONS, GRID_LATS)
    grid = np.vectorize(eddi_k_class)(at(lon, lat))
    m = re.search(r"(\d{4})/(\d{2})/(\d{2})", meta or "") or re.search(r"(\d{4})(\d{2})(\d{2})", meta or "")
    if not m:
        raise RuntimeError("no date in the EDDI file")
    return {"date": f"{m.group(1)}-{m.group(2)}-{m.group(3)}", "county": county,
            "grid": np.where(missouri_cells(outline), grid, -1).tolist()}


def cpc_k_class(label):
    """'Above, 40%' -> design K outlook class (0 likely drier/colder ... 4 likely wetter/warmer)."""
    m = re.match(r"(Above|Below)\D*(\d+)", label)
    if m:
        strong = int(m.group(2)) >= 50
        return (4 if strong else 3) if m.group(1) == "Above" else (0 if strong else 1)
    return 2 if "normal" in label.lower() else -1


def ms_date(ms):
    return dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).date().isoformat() if ms else None


def fetch_cpc_outlooks(counties, outline):
    """CPC 6-10 and 8-14 day outlooks: category and probability at each county center, the dates, and four maps."""
    inside = missouri_cells(outline)
    out = {"county": {}, "dates": {}, "grids": {}}
    for view, (period, layer) in CPC_PRODUCTS.items():
        feats = query_polygons(CPC_URLS[period], layer)
        if feats:
            a = feats[0]["attributes"]
            out["dates"][view] = {"start": ms_date(a.get("start_date")), "end": ms_date(a.get("end_date")),
                                  "issued": ms_date(a.get("fcst_date"))}
        for c in counties:
            hit = polygons_at(feats, [c["cx"]], [c["cy"]], lambda a: (float(a.get("prob") or 0), a.get("cat") or ""))[0]
            out["county"].setdefault(c["fips"], {})[view] = [hit[1], hit[0]] if hit else ["EC", None]
        out["grids"][view] = picture_view(CPC_URLS[period], layer, inside, cpc_k_class)
    if len(out["dates"]) < 4:
        raise RuntimeError("an outlook layer returned no areas")
    return out


def fetch_hazards(counties, outline):
    """CPC 3-7 day hazards outlook: which counties touch a drought risk area, the dates, and the map."""
    feats = [f for f in query_polygons(HAZARDS_URL, 7) if "drought" in (f["attributes"].get("label") or "").lower()]
    county = {}
    for c in counties:
        hits = polygons_at(feats, [p[0] for p in c["samples"]], [p[1] for p in c["samples"]], lambda a: 1)
        county[c["fips"]] = any(hits)
    meta = http_get(f"{HAZARDS_URL}/7/query", {"where": "1=1", "outFields": "start_date,end_date,idp_filedate",
                                               "returnGeometry": "false", "resultRecordCount": 1, "f": "json"},
                    timeout=NOAA_TIMEOUT, tries=2)
    a = (meta.get("features") or [{"attributes": {}}])[0]["attributes"]
    grid = picture_view(HAZARDS_URL, 7, missouri_cells(outline), lambda label: 0 if "drought" in label.lower() else -1)
    return {"county": county, "start": ms_date(a.get("start_date")), "end": ms_date(a.get("end_date")),
            "issued": ms_date(a.get("idp_filedate")), "grid": grid}