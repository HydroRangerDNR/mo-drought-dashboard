# ---------------------------------------------------------------- Feature: drought plan trigger scorecard ("Plan indices")
# The 2023 Missouri Drought Mitigation and Response Plan (Appendix E, Table E1 "Drought Response System Phases and
# Triggers") sets trigger values for five primary indices (U.S. Drought Monitor, Standardized Precipitation Index,
# Palmer Drought Severity Index, Crop Moisture Index, 28-day streamflow) and two secondary ones (Evaporative Demand
# Drought Index, QuickDRI). This view shows, for each county and for Missouri, where each index falls in that table.
# Phases are declared by the committees, the department director and the governor under the plan, so the words are
# always "points to", never "is in Phase N".
#
# Readings of the plan table (decisions, Dec 22 2026):
# - The published table drops the minus sign in the Phase 4 column ("≤2.00", "≤ 4.00", "≤ 3.00"). They are read as
#   -2.00, -4.00 and -3.00, the only values that continue each row.
# - The map colors a county by the middle phase (median) of the primary indices that have a value; with an even number
#   of values the lower of the two middle phases is used. The plan asks for the five primary indices to be used "in
#   concert with each other using a convergence of evidence approach".
# - The precipitation index row is the 3-month SPI (the plan: "a 3- or 6-month SPI provides a seasonal estimate"); the
#   1- and 6-month values are shown under it and are not counted.
# - Streamflow percentiles are rounded to whole numbers before the table is read, because its bands are whole numbers
#   (6 to 9, 2 to 5).
# - NOAA's Climate Prediction Center discontinued its weekly Crop Moisture Index tables (replacement in progress, Dec
#   2026). The row says so, with no Sources row and no warning; the feature still reads Drought.gov's weekly file every
#   run and uses the values, with a Sources row, as soon as Missouri has some again.
# (color, name) of Phases 0-4, from the column headers of Table E1 (the Office theme colors the table was made with).
PLAN_PHASES = [("#FFFFFF", "Advisory"), ("#FBE4D5", "Incipient"), ("#F4B083", "Alert"), ("#C55A11", "Conservation"),
               ("#FF0000", "Emergency")]
PLAN_PHASE_TEXT = [INK, INK, INK, "#000000", "#000000"]   # text on each phase color, contrast 4.5:1 or more
# Phase 1-4 edges for indices where lower is drier: a value at or below the nth edge points to Phase n or higher.
PLAN_SPI_EDGES = [-0.50, -1.00, -1.50, -2.00]
PLAN_PDSI_EDGES = [-0.50, -1.50, -3.00, -4.00]
PLAN_CMI_EDGES = [0.00, -1.00, -2.00, -3.00]
# EDDI percentiles where categories ED0, ED1, ED2 and ED3 begin (EDDI User Guide, NOAA, 2017). The plan: Phase 0 normal
# or below normal (EW0-EW4), Phase 1 ED0, Phase 2 ED1, Phase 3 ED2, Phase 4 ED3 or ED4.
PLAN_EDDI_EDGES = [70, 80, 90, 95]
PLAN_EDDI_NAMES = [(98, "ED4"), (95, "ED3"), (90, "ED2"), (80, "ED1"), (70, "ED0"), (30, "near normal"), (20, "EW0"),
                   (10, "EW1"), (5, "EW2"), (2, "EW3"), (0, "EW4")]


def phase_at_or_below(value, edges):
    """Phase 0-4 for an index where lower values are drier (SPI, PDSI, CMI); None without a value."""
    if not is_num(value):
        return None
    return sum(1 for edge in edges if value <= edge)


def usdm_phase(k):
    """Worst Drought Monitor category (-1 none, 0-4 = D0-D4): none Phase 0, D0 1, D1 2, D2 3, D3 or D4 Phase 4."""
    return None if k is None else min(k + 1, 4)


def flow_phase(pct):
    """28-day streamflow percentile: over 25 Phase 0, 10 to 25 Phase 1, 6 to 9 Phase 2, 2 to 5 Phase 3, under 2 Phase 4."""
    if not is_num(pct):
        return None
    p = round(pct)
    return 0 if p > 25 else 1 if p >= 10 else 2 if p >= 6 else 3 if p >= 2 else 4


def eddi_percentile(z):
    """EDDI is published as a standard normal z-score; its percentile is the normal distribution's."""
    return 50 * (1 + math.erf(z / math.sqrt(2)))


def eddi_phase(pct):
    return None if not is_num(pct) else sum(1 for edge in PLAN_EDDI_EDGES if pct >= edge)


def eddi_category(pct):
    return next(name for low, name in PLAN_EDDI_NAMES if pct >= low)


def middle_phase(phases):
    """The median of the phases that have a value; with an even count, the lower of the two middle ones."""
    have = sorted(p for p in phases if p is not None)
    return have[(len(have) - 1) // 2] if have else None


def phase_text(p):
    return f"Phase {p} ({PLAN_PHASES[p][1]})"


def dry_wet_words(v):
    """Plain words for SPI, PDSI and CMI values (below 0 is drier than normal). Category words such as "near normal"
    are not used, because they would sit beside a phase the plan sets from -0.50 down."""
    return "drier than normal" if v < 0 else "wetter than normal" if v > 0 else "normal"


def eddi_words(pct, category):
    """'84th percentile, higher than usual (ED1)'."""
    if category == "near normal":
        return f"{ordinal(pct)} percentile, near normal"
    side = "higher" if pct >= 70 else "lower"
    return f"{ordinal(pct)} percentile, {side} than usual ({category})"


def months_text(end_month, months):
    """'2026-11', 3 -> 'Sep-Nov'; 1 month -> 'November'."""
    end = pd.Period(end_month, "M")
    if months == 1:
        return MONTHS[end.month - 1]
    return f"{(end - (months - 1)).strftime('%b')}-{end.strftime('%b')}"


# ---------------------------------------------------------------- SPI and statewide Palmer index (NOAA NCEI nClimDiv)
# NCEI publishes SPI for climate divisions and states, not counties; each county takes its climate division's value
# (NCEI's own county-to-division list, matched by county centroid). The files are rewritten once a month (procdate.txt).
# NCEI's documented address /pub/data/cirs/climdiv/ redirects here; the redirect itself took 60 seconds or more on
# Dec 22, 2026 while this address answered in seconds, so the files are read here directly.
PLAN_CLIMDIV = "https://www.ncei.noaa.gov/monitoring-content/data/us/climdiv/monthly/current"
PLAN_SPI_ELEMENTS = {1: "71", 3: "73", 6: "74"}      # months -> nClimDiv element code
PLAN_SPI_ROW = 3                                     # the SPI that is counted (see the readings above)
PLAN_NCEI_TIME_BUDGET = 300                          # seconds each NCEI source (SPI files, EDDI files) may take


def climdiv_series(text, code):
    """{'YYYY-MM': value} for one nClimDiv record: the lines whose first characters are `code` (state, division and
    element), each a year of 12 monthly values; -99.99 marks a month not yet available."""
    out = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) == 13 and parts[0].startswith(code):
            year = parts[0][-4:]
            for month, value in enumerate(parts[1:], start=1):
                if float(value) > -99:
                    out[f"{year}-{month:02d}"] = float(value)
    return out


def county_divisions(text):
    """{county FIPS: climate division '23DD'} for Missouri from NCEI's county-to-climdivs.txt."""
    out = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[0].startswith("29") and parts[2].startswith("23"):
            out[parts[0]] = parts[2]
    return out


def ncei_get(url, deadline, expect="text"):
    """One NCEI file, unless the source has used up its time (NCEI answered a file a minute on Dec 22, 2026): then the
    source fails as an outage and keeps its last good values, so a slow NCEI cannot hold up the daily run."""
    left = deadline - time.time()
    if left <= 0:
        raise ServiceUnavailable(url, f"no answer within {PLAN_NCEI_TIME_BUDGET // 60} minutes")
    return http_get(url, expect=expect, timeout=min(60, max(5, left)), tries=2)


def fetch_plan_ncei():
    """1-, 3- and 6-month SPI for Missouri's six climate divisions and the state, and the statewide Palmer index."""
    deadline = time.time() + PLAN_NCEI_TIME_BUDGET
    procdate = ncei_get(f"{PLAN_CLIMDIV}/procdate.txt", deadline).strip()
    kept = load_cache("source_plan_ncei.json")
    if kept and kept.get("procdate") == procdate:
        return kept                         # nothing new since the last run (NCEI updates these files monthly)
    divisions = county_divisions(ncei_get(f"{PLAN_CLIMDIV}/county-to-climdivs.txt", deadline))
    if len(divisions) != 115:
        raise RuntimeError(f"county-to-division list has {len(divisions)} Missouri counties")
    spi = {}
    for months, element in PLAN_SPI_ELEMENTS.items():
        by_div = ncei_get(f"{PLAN_CLIMDIV}/climdiv-sp{months:02d}dv-v1.0.0-{procdate}", deadline)
        state = ncei_get(f"{PLAN_CLIMDIV}/climdiv-sp{months:02d}st-v1.0.0-{procdate}", deadline)
        spi[str(months)] = {"divisions": {f"23{d:02d}": climdiv_series(by_div, f"23{d:02d}{element}") for d in range(1, 7)},
                            "state": climdiv_series(state, f"0230{element}")}
    pdsi_state = climdiv_series(ncei_get(f"{PLAN_CLIMDIV}/climdiv-pdsist-v1.0.0-{procdate}", deadline), "023005")
    month = max(spi[str(PLAN_SPI_ROW)]["state"])
    if any(month not in s for s in spi[str(PLAN_SPI_ROW)]["divisions"].values()):
        raise RuntimeError(f"3-month SPI for {month} is missing for some climate divisions")
    return {"procdate": procdate, "month": month, "division_of": divisions,
            "spi": {m: {"divisions": {d: s[month] for d, s in v["divisions"].items() if month in s},
                        "state": v["state"].get(month)} for m, v in spi.items()},
            "pdsi_state": {"month": max(pdsi_state), "value": pdsi_state[max(pdsi_state)]}}


# ---------------------------------------------------------------- Crop Moisture Index (NOAA CPC through Drought.gov)
# CPC's weekly Palmer and Crop Moisture Index tables are marked discontinued for data quality, with a replacement in
# progress (checked Dec 22, 2026), and Drought.gov's weekly file has no Missouri values. An empty file is not a failure
# (no warning every day); the row explains, and the values are used as soon as they come back.
PLAN_CMI_NOTE = "NOAA discontinued the weekly Crop Moisture Index; a replacement is in progress"
PLAN_CMI_JSON = "https://storage.googleapis.com/noaa-nidis-drought-gov-data/current-conditions/json/v1/us/cmi/climdiv-CMI.json"


def fetch_plan_cmi():
    """Crop Moisture Index for Missouri's six climate divisions, for the week ending on the file's date ({} while
    NOAA publishes none)."""
    j = http_get(PLAN_CMI_JSON, timeout=60)
    values = {}
    for g in j["objects"]["climdiv-CMI"]["geometries"]:
        p = g.get("properties") or {}
        if str(p.get("ID", "")).startswith("23") and is_num(p.get("CMI")):
            values[str(p["ID"])] = float(p["CMI"])
    return {"week_end": dt.datetime.strptime(str(j["date"]), "%Y%m%d").date().isoformat(), "divisions": values}


# ---------------------------------------------------------------- Evaporative demand, 1 and 4 weeks (NOAA CPC)
# The same GeoTIFF family the notebook reads for the 2-week map (section 7), one file per time window.
PLAN_EDDI_FILES = {1: "https://www.ncei.noaa.gov/pub/data/nidis/geotiff/eddi/EDDI_01wk.tif",
                   4: "https://www.ncei.noaa.gov/pub/data/nidis/geotiff/eddi/EDDI_04wk.tif"}


def grid_value_at(arr, geo, lons, lats):
    """Values of a north-up grid at lon/lat points (NaN outside it); geo = (x0, x step, y0, y step) from read_geotiff."""
    x0, sx, y0, sy = geo
    rows, cols = ((np.asarray(lats) - y0) / sy).astype(int), ((np.asarray(lons) - x0) / sx).astype(int)
    ok = (rows >= 0) & (rows < arr.shape[0]) & (cols >= 0) & (cols < arr.shape[1])
    out = np.full(rows.shape, np.nan)
    out[ok] = arr[rows[ok], cols[ok]]
    return out


def file_date(meta):
    """The date in an EDDI file's metadata ('EDDI for 2026/12/17')."""
    m = re.search(r"(\d{4})/(\d{2})/(\d{2})", meta or "") or re.search(r"(\d{4})(\d{2})(\d{2})", meta or "")
    if not m:
        raise RuntimeError("no date in the EDDI file")
    return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"


def fetch_plan_eddi(counties):
    """1- and 4-week EDDI (z-score) per county: the mean of its sample points, as the notebook does for 2 weeks."""
    out = {}
    deadline = time.time() + PLAN_NCEI_TIME_BUDGET
    for weeks, url in PLAN_EDDI_FILES.items():
        arr, geo, meta = read_geotiff(ncei_get(url, deadline, expect="bytes"))
        county = {}
        for c in counties:
            v = grid_value_at(arr, geo, [p[0] for p in c["samples"]], [p[1] for p in c["samples"]])
            if np.isfinite(v).any():
                county[c["fips"]] = round(float(np.nanmean(v)), 2)
        if len(county) < 100:
            raise RuntimeError(f"{weeks}-week EDDI for only {len(county)} counties")
        out[str(weeks)] = {"date": file_date(meta), "county": county}
    return out


# ---------------------------------------------------------------- Streamflow, 28-day average percentile (USGS)
# USGS WaterWatch, which mapped 28-day average streamflow percentiles, has been retired. This computes the same thing
# for every streamgage on the Streams tab: the mean of the last 28 daily mean flows, ranked among the 28-day means
# ending on the same date in every earlier year of the gage's daily record (Weibull plotting position, the USGS hyswap
# default). A 28-day mean needs 25 or more of its 28 days (USGS leaves a day blank now and then; the notebook's rain
# history likewise allows 3 missing days in 30). A gage is ranked with 10 or more earlier years (the notebook's rule).
#
# Each gage's whole daily record is downloaded once (CSV, about 20 bytes a day) into its own cache file and downloaded
# again after 180 days (20 gages a run at most) to pick up USGS revisions. The last 40 days come fresh every run, so
# the record between the download and 40 days ago may be missing; that never matters, because earlier years' windows
# are more than a year old and the current window is in the last 40 days.
PLAN_FLOW_DIR = "flow_daily"                # one gzipped CSV per gage, under the cache folder
PLAN_FLOW_REFRESH_DAYS = 180
PLAN_FLOW_REFRESH_PER_RUN = 20
PLAN_FLOW_RECENT_DAYS = 40
PLAN_FLOW_ROW_LIMIT = 50000                 # the API's largest page; a longer CSV answer is an arbitrary subset
PLAN_FLOW_SPLIT = ("../1950-12-31", "1951-01-01/..")    # two halves for the few records longer than one page
PLAN_FLOW_TIME_BUDGET = 900                 # seconds of whole-record downloads per run; the rest wait for the next run
PLAN_FLOW_WINDOW, PLAN_FLOW_MIN_DAYS = 28, 25
PLAN_FLOW_MIN_YEARS = 10
PLAN_FLOW_MAX_AGE_DAYS = 3                  # a gage whose last daily value is older than this is not ranked


def daily_csv(site_id, time_span=None):
    """Daily mean flows (cubic feet per second) of one gage as a DataFrame of time and value, from the USGS Water Data
    API's CSV output (no paging there, so a full page means the answer was cut)."""
    params = {"f": "csv", "monitoring_location_id": site_id, "parameter_code": "00060", "statistic_id": "00003",
              "skipGeometry": "true", "properties": "time,value", "limit": PLAN_FLOW_ROW_LIMIT}
    if time_span:
        params["time"] = time_span
    text = http_get(f"{USGS_OGC}/daily/items", params, headers=usgs_headers(), expect="text", timeout=300, tries=3)
    if not text.strip():                    # the API sends nothing at all for a gage without daily values
        return pd.DataFrame(columns=["time", "value"])
    return pd.read_csv(io.StringIO(text), usecols=["time", "value"])


def gage_daily_record(site_id):
    """The whole daily record of one gage; asked for in two halves when it is longer than one page."""
    df = daily_csv(site_id)
    if len(df) < PLAN_FLOW_ROW_LIMIT:
        return df
    halves = [daily_csv(site_id, span) for span in PLAN_FLOW_SPLIT]
    if any(len(half) >= PLAN_FLOW_ROW_LIMIT for half in halves):
        raise RuntimeError(f"{site_id}: more than {PLAN_FLOW_ROW_LIMIT} daily values in half of its record")
    return pd.concat(halves, ignore_index=True)


def whole_record_file(site_id):
    return cache_path(os.path.join(PLAN_FLOW_DIR, f"{site_id}.csv.gz"))


def file_age_days(path):
    return (time.time() - os.path.getmtime(path)) / 86400


def download_whole_records(site_ids):
    """Whole daily records for gages not yet in the cache, then for the 20 oldest cached ones past 180 days, within the
    time budget. Returns how many were downloaded."""
    os.makedirs(cache_path(PLAN_FLOW_DIR), exist_ok=True)
    new = [s for s in site_ids if not os.path.exists(whole_record_file(s))]
    stale = sorted((s for s in site_ids if s not in new and file_age_days(whole_record_file(s)) >= PLAN_FLOW_REFRESH_DAYS),
                   key=lambda s: os.path.getmtime(whole_record_file(s)))[:PLAN_FLOW_REFRESH_PER_RUN]
    deadline = time.time() + PLAN_FLOW_TIME_BUDGET

    def one(site_id):
        if time.time() > deadline:
            raise RuntimeError("time budget used up")
        gage_daily_record(site_id).to_csv(whole_record_file(site_id), index=False, compression="gzip")
    done = sum(1 for _, r in parallel(one, new + stale, workers=4) if not isinstance(r, Exception))
    log(f"  28-day streamflow: {done} of {len(new) + len(stale)} whole daily records downloaded")
    return done


def recent_daily(site_ids):
    """{site id: Series of daily mean flow} for the last 40 days (the notebook's paged JSON request for all gages)."""
    start = TODAY - dt.timedelta(days=PLAN_FLOW_RECENT_DAYS)
    feats = usgs_features("daily", {"state_name": "Missouri", "parameter_code": "00060", "statistic_id": "00003",
                                    "time": f"{start.isoformat()}/{TODAY.isoformat()}", "limit": 50000,
                                    "skipGeometry": "true", "properties": "monitoring_location_id,time,value"})
    df = pd.DataFrame([f["properties"] for f in feats], columns=["monitoring_location_id", "time", "value"])
    df = df[df["monitoring_location_id"].isin(site_ids)]
    return {sid: daily_series(g) for sid, g in df.groupby("monitoring_location_id")}


def daily_series(df):
    """A DataFrame of time and value -> a Series of flows indexed by day, without blanks."""
    values = pd.to_numeric(df["value"], errors="coerce")
    return pd.Series(values.values, index=pd.to_datetime(df["time"])).dropna().sort_index()


def gage_daily(site_id, recent):
    """The cached whole record of one gage with the last 40 days on top (a fresh value replaces a cached one)."""
    path = whole_record_file(site_id)
    cached = daily_series(pd.read_csv(path)) if os.path.exists(path) else pd.Series(dtype=float)
    fresh = recent.get(site_id, pd.Series(dtype=float))
    both = pd.concat([cached[~cached.index.isin(fresh.index)], fresh]).sort_index()
    return both[both.index < pd.Timestamp(TODAY)]       # a value for today is the mean of a partial day


def same_date_in(year, end):
    """The date with end's month and day in another year (February 28 when that year has no February 29)."""
    day = 28 if (end.month, end.day) == (2, 29) and not pd.Timestamp(year=year, month=1, day=1).is_leap_year else end.day
    return dt.date(year, end.month, day)


def weibull_percentile(value, past):
    """Percentile of value among past values: the k-th lowest of n is the 100k/(n+1) percentile (Weibull plotting
    position), with straight lines between; below the lowest is 0 and above the highest is 100."""
    xs = np.sort(np.asarray(past, dtype=float))
    if value < xs[0]:
        return 0.0
    if value > xs[-1]:
        return 100.0
    return float(np.interp(value, xs, 100 * np.arange(1, len(xs) + 1) / (len(xs) + 1)))


def flow28_rank(daily):
    """For one gage's daily flows (a Series indexed by day): (end day, 28-day mean, percentile, earlier years used)."""
    end = daily.index[-1]
    full = daily.reindex(pd.date_range(daily.index[0], end, freq="D"))       # missing days become NaN
    mean28 = full.rolling(PLAN_FLOW_WINDOW, min_periods=PLAN_FLOW_MIN_DAYS).mean()
    now = mean28.iloc[-1]
    past = [mean28.get(pd.Timestamp(same_date_in(year, end.date()))) for year in range(daily.index[0].year, end.year)]
    past = [v for v in past if is_num(v)]
    if not is_num(now) or len(past) < PLAN_FLOW_MIN_YEARS:
        return end, now, None, len(past)
    return end, now, weibull_percentile(now, past), len(past)


def fetch_plan_flow28(gages):
    """28-day average flow percentile for every streamgage on the Streams tab."""
    site_ids = sorted({g["site_id"] for g in gages})
    download_whole_records(site_ids)
    recent = recent_daily(site_ids)
    out = []
    for g in gages:
        daily = gage_daily(g["site_id"], recent)
        if daily.empty or (pd.Timestamp(TODAY) - daily.index[-1]).days > PLAN_FLOW_MAX_AGE_DAYS:
            continue
        end, mean28, pct, years = flow28_rank(daily)
        out.append({"site_id": g["site_id"], "name": g["name"], "fips": g["fips"], "end": end.date().isoformat(),
                    "mean28": round(float(mean28), 3) if is_num(mean28) else None,
                    "pctl": round(pct, 1) if pct is not None else None, "years": years})
    ranked = sum(1 for r in out if r["pctl"] is not None)
    if ranked < 50:
        raise RuntimeError(f"28-day percentiles for only {ranked} gages")
    return {"gages": out}


# ---------------------------------------------------------------- the scorecard rows for one place
def index_row(name, when, value, phase, counted):
    return {"name": name, "when": when, "value": value, "phase": phase, "counted": counted}


def usdm_row(place):
    k = worst10(DM_STATE.get(DM_NOW)) if place is None else county_worst(place["fips"])
    when = f"{day_text(DM_NOW)} map" if DM_NOW else NA
    return index_row("U.S. Drought Monitor", when, cat_name(k) if k is not None else NA, usdm_phase(k), True)


def spi_value(place, months):
    spi = (PLAN_NCEI.get("spi") or {}).get(str(months)) or {}
    if place is None:
        return spi.get("state")
    return (spi.get("divisions") or {}).get((PLAN_NCEI.get("division_of") or {}).get(place["fips"]))


def spi_row(place, months, counted):
    v = spi_value(place, months)
    month = PLAN_NCEI.get("month")
    division = None if place is None else (PLAN_NCEI.get("division_of") or {}).get(place["fips"])
    period = f"{months} month{'s' if months > 1 else ''}"
    when = months_text(month, months) if month else NA
    if counted:
        when = f"{period}, {when}"
    if division and counted:
        when += f", climate division {int(division[2:])}"
    name = "Precipitation index (SPI)" if counted else f"SPI, {period}"
    return index_row(name, when, f"{v:+.2f}, {dry_wet_words(v)}" if is_num(v) else NA,
                     phase_at_or_below(v, PLAN_SPI_EDGES), counted)


def pdsi_row(place):
    if place is None:
        state = PLAN_NCEI.get("pdsi_state") or {}
        v, month = state.get("value"), state.get("month")
    else:
        v, month = PALMER.get(place["fips"]), PALMER_MONTH
    when = MONTHS[int(month[5:7]) - 1] if month else NA
    return index_row("Palmer index (PDSI)", when, f"{v:+.2f}, {dry_wet_words(v)}" if is_num(v) else NA,
                     phase_at_or_below(v, PLAN_PDSI_EDGES), True)


def cmi_row(place):
    divisions = PLAN_CMI.get("divisions") or {}
    division = None if place is None else (PLAN_NCEI.get("division_of") or {}).get(place["fips"])
    v = divisions.get(division) if division else None
    if not divisions:
        return index_row("Crop Moisture Index", "", f"{NA}: {PLAN_CMI_NOTE}", None, True)
    when = f"Week to {day_text(PLAN_CMI['week_end'])}"
    if division:
        when += f", climate division {int(division[2:])}"
    if not is_num(v):
        return index_row("Crop Moisture Index", when, f"{NA}: no statewide value" if place is None else NA, None, True)
    return index_row("Crop Moisture Index", when, f"{v:+.2f}, {dry_wet_words(v)}", phase_at_or_below(v, PLAN_CMI_EDGES),
                     True)


def flow_row(place):
    gages = PLAN_FLOW_BY_FIPS.get(place["fips"], []) if place else [g for g in PLAN_FLOW if g["pctl"] is not None]
    name = "Streamflow (28-day)"
    if not gages and place is not None and not GAGES_BY_FIPS.get(place["fips"]):
        return index_row(name, "Streamgages in neighboring counties are on the Streams tab", "No streamgage", None, True)
    if not gages:
        return index_row(name, "", f"{NA}: no streamgage here has 10 years of record and 25 of the last 28 days", None,
                         True)
    pct = round(float(np.median([g["pctl"] for g in gages])))      # whole numbers, as the plan's bands
    end = max(g["end"] for g in gages)
    value = f"{ordinal(pct)} percentile, {percentile_class(pct).lower()}"
    if len(gages) > 1:
        value += f" (middle of {len(gages)} streamgages)"
    return index_row(name, f"28 days to {day_text(end)}", value, flow_phase(pct), True)


def eddi_row(place, weeks):
    d = PLAN_EDDI.get(str(weeks)) or {}
    z = (d.get("county") or {}).get(place["fips"]) if place else None
    name = "Evaporative demand (EDDI)"
    when = f"{weeks} week{'s' if weeks > 1 else ''} to {day_text(d['date'])}" if d.get("date") else NA
    if place is None:
        return index_row(name, when, f"{NA}: no statewide value", None, False)
    if not is_num(z):
        return index_row(name, when, NA, None, False)
    pct = math.floor(eddi_percentile(z))     # whole numbers, cut down so the category is the same as the exact value's
    return index_row(name, when, eddi_words(pct, eddi_category(pct)), eddi_phase(pct), False)


def quickdri_row():
    return index_row("QuickDRI", "", f"{NA}: published as a map only (quickdri.unl.edu)", None, False)


def scorecard_rows(place):
    """(primary rows, other SPI periods, secondary rows) for one place (None = statewide)."""
    primary = [usdm_row(place), spi_row(place, PLAN_SPI_ROW, True), pdsi_row(place), cmi_row(place), flow_row(place)]
    other_spi = [spi_row(place, months, False) for months in PLAN_SPI_ELEMENTS if months != PLAN_SPI_ROW]
    secondary = [eddi_row(place, 1), eddi_row(place, 4), quickdri_row()]
    return primary, other_spi, secondary


def place_phase(place):
    """The phase a place's primary indices point to (their middle phase), or None when none has a value."""
    return middle_phase([r["phase"] for r in scorecard_rows(place)[0]])


def summary_line(primary):
    phases = [r["phase"] for r in primary if r["phase"] is not None]
    if not phases:
        return "No primary index has a value yet."
    p = middle_phase(phases)
    agree = phases.count(p)
    counted = f"{len(phases)} primary {'index' if len(phases) == 1 else 'indices'}"
    if len(phases) < len(primary):
        counted += " with a value"
    return f"{agree} of {counted} {'points' if agree == 1 else 'point'} to {phase_text(p)}."


# ---------------------------------------------------------------- HTML (inline styles and tables, as design K)
def phase_cell_html(phase):
    """The phase an index points to, on that phase's color."""
    color, name = PLAN_PHASES[phase]
    return (f'<td style="padding:2px 4px;border-bottom:1px solid {LINE};border-left:1px solid rgba(0,0,0,.12);width:74px;'
            f'background:{color};color:{PLAN_PHASE_TEXT[phase]};font-size:11px;line-height:1.2;text-align:center;'
            f'vertical-align:middle">Phase {phase}<br>{esc(name)}</td>')


def value_cells_html(row):
    """The value, then the phase it points to; a row with no phase lets its words use both cells."""
    style = f"padding:2px 6px;border-bottom:1px solid {LINE};vertical-align:top;line-height:1.25"
    if row["phase"] is None:
        return f'<td colspan="2" style="{style}">{esc(row["value"])}</td>'
    return f'<td style="{style}">{esc(row["value"])}</td>{phase_cell_html(row["phase"])}'


def scorecard_table_html(rows):
    cells = "".join(
        f'<tr><td style="padding:2px 0;border-bottom:1px solid {LINE};vertical-align:top;line-height:1.25">{esc(r["name"])}'
        + (f'<div style="font-size:11px;color:{INK2}">{esc(r["when"])}</div>' if r["when"] else "")
        + f'</td>{value_cells_html(r)}</tr>' for r in rows)
    return f'<table style="border-collapse:collapse;width:100%;font-size:12px;color:{INK}">{cells}</table>'


def hover_line(place):
    """The map tooltip line for a county while this view is shown (site/js/features/plan.js)."""
    phases = [r["phase"] for r in scorecard_rows(place)[0] if r["phase"] is not None]
    if not phases:
        return "No primary index has a value yet"
    p = middle_phase(phases)
    return f"Indices point to {phase_text(p)} · {phases.count(p)} of {len(phases)} primary indices"


def statewide_summary_line():
    """Statewide, the plan works county by county, so the line counts counties instead of reading statewide values."""
    phases = [place_phase(c) for c in COUNTIES]
    n = sum(1 for p in phases if p is not None and p >= 1)
    return f"In {n} of {len(COUNTIES)} counties, the primary indices point to Phase 1 (Incipient) or higher."


def summary_html(text, phase):
    swatch = "" if phase is None else (f'<span style="display:inline-block;width:12px;height:12px;border:1px solid '
                                       f'rgba(0,0,0,.28);background:{PLAN_PHASES[phase][0]};margin-right:5px;'
                                       f'vertical-align:middle"></span>')
    return (f'<div style="font-size:12.5px;font-weight:600;line-height:1.3;margin:0 0 4px;color:{INK}">{swatch}'
            f'<span style="vertical-align:middle">{esc(text)}</span></div>')


def county_counts_html():
    """Statewide: how many counties' primary indices point to each phase."""
    phases = [place_phase(c) for c in COUNTIES]
    rows = [(PLAN_PHASES[p][0], phase_text(p), phases.count(p)) for p in range(5)]
    if phases.count(None):
        rows.append(("#FFFFFF", "No primary index value", phases.count(None)))
    cells = "".join(f'<tr><td style="padding:1px 0;border-bottom:1px solid {LINE}"><span style="display:inline-block;'
                    f'width:11px;height:11px;border:1px solid rgba(0,0,0,.35);background:{c};margin-right:5px;'
                    f'vertical-align:middle"></span>{esc(label)}</td><td style="padding:1px 0 1px 8px;border-bottom:1px '
                    f'solid {LINE};text-align:right">{n} {"county" if n == 1 else "counties"}</td></tr>'
                    for c, label, n in rows)
    return f'<table style="border-collapse:collapse;width:100%;font-size:12px;color:{INK}">{cells}</table>'


def scorecard_html(place):
    primary, other_spi, secondary = scorecard_rows(place)
    head = head_html("Drought plan indices across Missouri" if place is None else
                     f"Drought plan indices, {place['county_name']}")
    if place is None:
        parts = [head, summary_html(statewide_summary_line(), None),
                 group_html("Counties by the phase their primary indices point to"), county_counts_html(),
                 group_html("Primary indices, statewide values")]
    else:
        parts = [head, summary_html(summary_line(primary), middle_phase([r["phase"] for r in primary])),
                 group_html("Primary indices")]
    parts += [scorecard_table_html(primary),
              group_html("Precipitation index, other periods (not counted)"), scorecard_table_html(other_spi),
              group_html("Secondary indices (rapid change)"), scorecard_table_html(secondary)]
    parts.append(small_html("Trigger values from Table E1 of the 2023 Missouri Drought Mitigation and Response Plan. "
                            "Drought Monitor: the worst category covering 10% or more of the area. The summary and "
                            "map use the middle phase of the primary indices."))
    return panel_html(*parts)


# ---------------------------------------------------------------- run
run_source("plan_ncei", "Plan indices: SPI and statewide Palmer index (NOAA NCEI)", fetch_plan_ncei)
run_source("plan_cmi", "Plan indices: Crop Moisture Index (NOAA CPC via Drought.gov)", fetch_plan_cmi)
run_source("plan_eddi", "Plan indices: evaporative demand, 1 and 4 weeks (NOAA)", lambda: fetch_plan_eddi(COUNTIES))
run_source("plan_flow28", "Plan indices: 28-day streamflow percentiles (USGS)", lambda: fetch_plan_flow28(GAGES))
PLAN_NCEI = RESULTS.get("plan_ncei") or {}
PLAN_CMI = RESULTS.get("plan_cmi") or {}
PLAN_EDDI = RESULTS.get("plan_eddi") or {}
PLAN_FLOW = result("plan_flow28", "gages", [])
PLAN_FLOW_BY_FIPS = {}
for _g in PLAN_FLOW:
    if _g["pctl"] is not None:
        PLAN_FLOW_BY_FIPS.setdefault(_g["fips"], []).append(_g)


# ---------------------------------------------------------------- the map view, its panels, legend and Sources rows
PLAN_CLASSES = [(color, f"Phase {i} {name}") for i, (color, name) in enumerate(PLAN_PHASES)]
add_view("Drought", "plan", "Plan indices", "counties", classes=PLAN_CLASSES, after="rare", module="plan",
         rail="tall")   # the scorecard table needs the chart's space too
add_file("views/plan.json", {"classes": [list(c) for c in PLAN_CLASSES],
                             "fips": {c["fips"]: place_phase(c) for c in COUNTIES},
                             "hover": {c["fips"]: hover_line(c) for c in COUNTIES}})
add_view_panels("plan", scorecard_html)
add_legend("plan", legend_items_html("2023 drought plan triggers", "Middle phase of the primary indices",
                                     [(c, l, "box") for c, l in PLAN_CLASSES]))


def plan_ncei_latest():
    month = PLAN_NCEI.get("month")
    if not month:
        return None, 42, NA
    return pd.Period(month, "M").end_time.date(), 42, MONTHS[int(month[5:7]) - 1]


def plan_cmi_latest():
    week_end = PLAN_CMI.get("week_end")
    return (week_end, 9, f"Week to {day_text(week_end)}") if week_end else (None, 9, NA)


def plan_eddi_latest():
    d = (PLAN_EDDI.get("1") or {}).get("date")
    return (d, 4, f"To {day_text(d)}") if d else (None, 4, NA)


def plan_flow_latest():
    end = max((g["end"] for g in PLAN_FLOW), default=None)
    return (end, 1, f"28 days to {day_text(end)}") if end else (None, 1, NA)


add_source(("plan_ncei",), "Precipitation index (SPI) and statewide Palmer index, for the plan indices",
           "National Oceanic and Atmospheric Administration, National Centers for Environmental Information "
           "(climate division and statewide values)", "Monthly", plan_ncei_latest)
if PLAN_CMI.get("divisions"):              # only while NOAA publishes Missouri values (see the Crop Moisture Index notes)
    add_source(("plan_cmi",), "Crop Moisture Index", "National Oceanic and Atmospheric Administration, Climate "
               "Prediction Center, through Drought.gov", "Weekly", plan_cmi_latest)
add_source(("plan_eddi",), "Evaporative demand, 1 and 4 weeks", "National Oceanic and Atmospheric Administration, "
           "Climate Prediction Center (Evaporative Demand Drought Index)", "Daily", plan_eddi_latest)
add_source(("plan_flow28",), "Streamflow, 28-day average percentile", "U.S. Geological Survey daily mean streamflow; "
           "percentiles computed by this site from each streamgage's full daily record", "Daily", plan_flow_latest)
log(f"Plan indices: {sum(1 for c in COUNTIES if place_phase(c) is not None)} counties colored.")
