# ---------------------------------------------------------------- Feature: drought plan trigger scorecard ("Plan indices")
# The 2023 Missouri Drought Mitigation and Response Plan (Appendix E, Table E1 "Drought Response System Phases and
# Triggers") sets trigger values for five primary indices (U.S. Drought Monitor, Standardized Precipitation Index,
# Palmer Drought Severity Index, Crop Moisture Index, 28-day streamflow) and two secondary ones (Evaporative Demand
# Drought Index, QuickDRI). This view shows, for each county, where each index falls in that table.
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
#   1- and 6-month values are shown under "Also watched, not counted".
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
PLAN_EDDI_LOW = 30                    # below this percentile the category is EW0 to EW4 (lower demand than usual)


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


def middle_phase(phases):
    """The median of the phases that have a value; with an even count, the lower of the two middle ones."""
    have = sorted(p for p in phases if p is not None)
    return have[(len(have) - 1) // 2] if have else None


def middle_name(phases):
    """What the middle phase is called: "Lower middle" when two different phases are in the middle, else "Middle"."""
    have = sorted(p for p in phases if p is not None)
    return "Lower middle" if have and have[len(have) // 2] != middle_phase(have) else "Middle"


def phase_text(p):
    return f"Phase {p} ({PLAN_PHASES[p][1]})"


def dry_wet_words(v):
    """Plain words for SPI, PDSI and CMI values (below 0 is drier than normal). Category words such as "near normal"
    are not used, because they would sit beside a phase the plan sets from -0.50 down."""
    return "drier than normal" if v < 0 else "wetter than normal" if v > 0 else "normal"


def eddi_words(pct):
    return ("higher than usual" if pct >= PLAN_EDDI_EDGES[0] else "near normal" if pct >= PLAN_EDDI_LOW else
            "lower than usual")


def months_text(end_month, months):
    """'2026-11', 3 -> 'Sep-Nov'; 1 month -> 'November'."""
    end = pd.Period(end_month, "M")
    if months == 1:
        return MONTHS[end.month - 1]
    return f"{(end - (months - 1)).strftime('%b')}-{end.strftime('%b')}"


# ---------------------------------------------------------------- SPI (NOAA NCEI nClimDiv)
# NCEI publishes SPI for climate divisions, not counties; each county takes its climate division's value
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
    """1-, 3- and 6-month SPI for Missouri's six climate divisions."""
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
        spi[str(months)] = {f"23{d:02d}": climdiv_series(by_div, f"23{d:02d}{element}") for d in range(1, 7)}
    counted = spi[str(PLAN_SPI_ROW)]
    month = max(m for series in counted.values() for m in series)
    if any(month not in series for series in counted.values()):
        raise RuntimeError(f"3-month SPI for {month} is missing for some climate divisions")
    return {"procdate": procdate, "month": month, "division_of": divisions,
            "spi": {m: {"divisions": {d: series[month] for d, series in by_div.items() if month in series}}
                    for m, by_div in spi.items()}}


# ---------------------------------------------------------------- Crop Moisture Index (NOAA CPC through Drought.gov)
# CPC's weekly Palmer and Crop Moisture Index tables are marked discontinued for data quality, with a replacement in
# progress (checked Dec 22, 2026), and Drought.gov's weekly file has no Missouri values. An empty file is not a failure
# (no warning every day); the row explains, and the values are used as soon as they come back.
PLAN_CMI_NOTE = "NOAA stopped publishing it"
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
        path = whole_record_file(site_id)
        gage_daily_record(site_id).to_csv(path + ".part", index=False, compression="gzip")
        os.replace(path + ".part", path)        # a run stopped while it writes never leaves half a record behind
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


# ---------------------------------------------------------------- the scorecard rows of one county
def index_row(name, when, value, words, phase, counted):
    """One index of one county: its period, its value ("-4.88") and what that means in words ("drier than normal"), and
    the phase it points to. Without a value the phase is None and `words` says why."""
    return {"name": name, "when": when, "value": value, "words": words, "phase": phase, "counted": counted}


def usdm_row(place):
    k = county_worst(place["fips"])
    when = f"{day_text(DM_NOW)} map" if DM_NOW else ""
    if k is None:
        return index_row("U.S. Drought Monitor", when, NA, "", None, True)
    value, words = (f"D{k}", DM_WORDS[k]) if k >= 0 else (cat_name(k), "")
    return index_row("U.S. Drought Monitor", when, value, words, usdm_phase(k), True)


def spi_value(place, months):
    spi = (PLAN_NCEI.get("spi") or {}).get(str(months)) or {}
    return (spi.get("divisions") or {}).get((PLAN_NCEI.get("division_of") or {}).get(place["fips"]))


def number_row(name, when, v, edges, counted):
    """The row of an index whose value is a number below 0 when it is drier than normal (SPI, PDSI, CMI)."""
    if not is_num(v):
        return index_row(name, when, NA, "", None, counted)
    return index_row(name, when, f"{v:+.2f}", dry_wet_words(v), phase_at_or_below(v, edges), counted)


def spi_row(place, months, counted):
    v = spi_value(place, months)
    month = PLAN_NCEI.get("month")
    when = months_text(month, months) if month else ""
    if counted:
        return number_row("Precipitation (SPI)", f"{months} months" + (f", {when}" if when else ""), v, PLAN_SPI_EDGES, True)
    return number_row(f"Precipitation, {months} month{'s' if months > 1 else ''}", when, v, PLAN_SPI_EDGES, False)


def pdsi_row(place):
    when = MONTHS[int(PALMER_MONTH[5:7]) - 1] if PALMER_MONTH else ""
    return number_row("Palmer index (PDSI)", when, PALMER.get(place["fips"]), PLAN_PDSI_EDGES, True)


def cmi_row(place):
    divisions = PLAN_CMI.get("divisions") or {}
    if not divisions:
        return index_row("Crop Moisture Index", "", NA, PLAN_CMI_NOTE, None, True)
    v = divisions.get((PLAN_NCEI.get("division_of") or {}).get(place["fips"]))
    return number_row("Crop Moisture Index", f"Week to {day_text(PLAN_CMI['week_end'])}", v, PLAN_CMI_EDGES, True)


def flow_missing_words(fips):
    """Why none of a county's streamgages has a 28-day percentile now."""
    if not PLAN_FLOW:                       # the source failed and there is no saved copy: no gage is to blame
        return ""
    years = [g["years"] for g in PLAN_FLOW if g["fips"] == fips]
    if not years:                           # the gage's last daily value is too old (PLAN_FLOW_MAX_AGE_DAYS)
        return "no recent flow data"
    return "too few recent days of flow data" if max(years) >= PLAN_FLOW_MIN_YEARS else "less than 10 years of flow data"


def flow_row(place):
    gages = PLAN_FLOW_BY_FIPS.get(place["fips"], [])
    name = "Streamflow (28-day)"
    if not gages and not GAGES_BY_FIPS.get(place["fips"]):
        return index_row(name, "", "No streamgage", "nearby ones are on the Streams tab", None, True)
    if not gages:
        return index_row(name, "", NA, flow_missing_words(place["fips"]), None, True)
    pct = round(float(np.median([g["pctl"] for g in gages])))      # whole numbers, as the plan's bands
    end = max(g["end"] for g in gages)
    when = f"To {day_text(end)}" + (f", {len(gages)} gages" if len(gages) > 1 else "")
    phase, words = flow_phase(pct), percentile_class(pct).lower()
    if phase and words == "normal":         # exactly 25: the site's normal class starts where the plan's Phase 1 ends
        words = "low end of normal"
    return index_row(name, when, f"{ordinal(pct)} percentile", words, phase, True)


def eddi_row(place, weeks):
    d = PLAN_EDDI.get(str(weeks)) or {}
    z = (d.get("county") or {}).get(place["fips"])
    name = "Evaporative demand"
    when = f"{weeks} week{'s' if weeks > 1 else ''}" + (f" to {day_text(d['date'])}" if d.get("date") else "")
    if not is_num(z):
        return index_row(name, when, NA, "", None, False)
    pct = math.floor(eddi_percentile(z))     # whole numbers, cut down so the category is the same as the exact value's
    return index_row(name, when, f"{ordinal(pct)} percentile", eddi_words(pct), eddi_phase(pct), False)


def scorecard_rows(place):
    """(primary rows, rows shown for comparison and not counted) for one county."""
    primary = [usdm_row(place), spi_row(place, PLAN_SPI_ROW, True), pdsi_row(place), cmi_row(place), flow_row(place)]
    other_periods = [spi_row(place, months, False) for months in PLAN_SPI_ELEMENTS if months != PLAN_SPI_ROW]
    return primary, other_periods + [eddi_row(place, weeks) for weeks in PLAN_EDDI_FILES]


def place_phase(place):
    """The phase a county's primary indices point to (their middle phase), or None when none has a value."""
    return middle_phase([r["phase"] for r in scorecard_rows(place)[0]])


def summary_line(primary):
    phases = [r["phase"] for r in primary if r["phase"] is not None]
    if not phases:
        return "No primary index has a value yet."
    if len(phases) == 1:
        return f"The one index with a value points to {phase_text(phases[0])}."
    return f"{middle_name(phases)} of {len(phases)} indices: {phase_text(middle_phase(phases))}"


# ---------------------------------------------------------------- HTML (inline styles and tables, as design K)
def phase_cell_html(phase):
    """The phase an index points to, on that phase's color."""
    color, name = PLAN_PHASES[phase]
    return (f'<td style="padding:2px 4px;border-bottom:1px solid {LINE};border-left:1px solid rgba(0,0,0,.12);width:66px;'
            f'background:{color};color:{PLAN_PHASE_TEXT[phase]};font-size:11px;line-height:1.2;text-align:center;'
            f'vertical-align:middle">Phase {phase}<br>{esc(name)}</td>')


def uncounted_cell_html(phase):
    """The phase of an index that does not count, in plain gray: in the phase's color it would outshine the county's."""
    return (f'<td style="padding:2px 4px;border-bottom:1px solid {LINE};width:66px;color:{INK2};font-size:11px;'
            f'line-height:1.2;text-align:center;vertical-align:middle">Phase {phase}<br>not counted</td>')


def value_cells_html(row):
    """The value with its meaning under it, then the phase it points to; a row with no phase says why across both."""
    style = f"padding:2px 4px;border-bottom:1px solid {LINE};vertical-align:top;line-height:1.25"
    if row["phase"] is None:
        why = f": {row['words']}" if row["words"] else ""
        return f'<td colspan="2" style="{style}">{esc(row["value"] + why)}</td>'
    words = f'<div style="font-size:11px;color:{INK2}">{esc(row["words"])}</div>' if row["words"] else ""
    return (f'<td style="{style}"><b style="white-space:nowrap">{esc(row["value"])}</b>{words}</td>'
            f'{(phase_cell_html if row["counted"] else uncounted_cell_html)(row["phase"])}')


def scorecard_table_html(rows):
    cells = "".join(
        f'<tr><td style="padding:2px 0;border-bottom:1px solid {LINE};width:42%;vertical-align:top;line-height:1.25">'
        f'{esc(r["name"])}'
        + (f'<div style="font-size:11px;color:{INK2}">{esc(r["when"])}</div>' if r["when"] else "")
        + f'</td>{value_cells_html(r)}</tr>' for r in rows)
    return f'<table style="border-collapse:collapse;width:100%;font-size:12px;color:{INK}">{cells}</table>'


def phase_hover_line(place):
    """One line about a county, read by the headline (site/js/features/headline.js) and the guided tour (tour.js)."""
    phases = [r["phase"] for r in scorecard_rows(place)[0] if r["phase"] is not None]
    if not phases:
        return "No primary index has a value yet"
    p = middle_phase(phases)
    return f"Indices point to {phase_text(p)} · {phases.count(p)} of {len(phases)} primary indices"


PLAN_SUMMARY_NAMES = 3                # counties at the highest phase the summary line still names
PLAN_NAMES_MAX = 40                   # counties a list of the statewide card still names


def statewide_summary_line():
    """The counties at the highest phase on the map, by name when they are few. (The headline has their number.)"""
    phases = {c["fips"]: place_phase(c) for c in COUNTIES}
    top = max((p for p in phases.values() if p is not None), default=None)
    if top is None:
        return "No primary index has a value yet."
    if top == 0:
        return "In every county, the primary indices point to Phase 0 (Advisory)."
    names = [c["county_name"] for c in COUNTIES if phases[c["fips"]] == top]
    if len(names) > PLAN_SUMMARY_NAMES:
        return f"In {len(names)} counties, the primary indices point to {phase_text(top)}, the highest on the map."
    who = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
    return f"In {who}, the primary indices point to {phase_text(top)}, the highest on the map."


def summary_html(text, phase):
    swatch = "" if phase is None else (f'<span style="display:inline-block;width:12px;height:12px;border:1px solid '
                                       f'rgba(0,0,0,.28);background:{PLAN_PHASES[phase][0]};margin-right:5px;'
                                       f'vertical-align:middle"></span>')
    return (f'<div style="font-size:12.5px;font-weight:600;line-height:1.3;margin:0 0 4px;color:{INK}">{swatch}'
            f'<span style="vertical-align:middle">{esc(text)}</span></div>')


def names_html(title, color, counties):
    """A list of counties by name under a line with what they share; only their number when there are too many to read."""
    swatch = "" if color is None else (f'<span style="display:inline-block;width:11px;height:11px;border:1px solid '
                                       f'rgba(0,0,0,.35);background:{color};margin-right:5px;vertical-align:-1px"></span>')
    names = ", ".join(c["county_name"].removesuffix(" County") for c in counties)
    return (f'<div style="border-top:1px solid {LINE};margin-top:7px;padding-top:6px;line-height:1.4;color:{INK}">'
            f'<div style="font-size:12.5px;font-weight:600">{swatch}{esc(title)}: {len(counties)} '
            f'{"county" if len(counties) == 1 else "counties"}</div>'
            + (f'<div style="font-size:12.5px">{esc(names)}</div>' if len(counties) <= PLAN_NAMES_MAX else "") + "</div>")


def statewide_lists_html():
    """The counties by name at the two highest phases, and those whose indices are farthest apart. (The counts of every
    phase are in the chart; a county the summary line already names is not listed again.)"""
    phases = {c["fips"]: place_phase(c) for c in COUNTIES}
    top = max((p for p in phases.values() if p is not None), default=0)
    lists = []
    for phase in (top, top - 1):
        counties = [c for c in COUNTIES if phases[c["fips"]] == phase]
        if phase > 0 and counties and not (phase == top and len(counties) <= PLAN_SUMMARY_NAMES):
            lists.append(names_html(phase_text(phase), PLAN_PHASES[phase][0], counties))
    ends = {}                               # (lowest, highest phase of the indices) -> counties
    for c in COUNTIES:
        have = [r["phase"] for r in scorecard_rows(c)[0] if r["phase"] is not None]
        if have:
            ends.setdefault((min(have), max(have)), []).append(c)
    apart = max((high - low for low, high in ends), default=0)
    if apart >= 2:
        lists += [names_html(f"Indices farthest apart, from Phase {low} to {high}", None, counties)
                  for (low, high), counties in sorted(ends.items()) if high - low == apart]
    return "".join(lists)


def scorecard_html(place):
    source = "Trigger values: 2023 Missouri Drought Mitigation and Response Plan, Table E1."
    if place is None:
        return panel_html(head_html("Drought plan indices across Missouri"), summary_html(statewide_summary_line(), None),
                          statewide_lists_html(), small_html(source))
    primary, not_counted = scorecard_rows(place)
    return panel_html(head_html(f"Drought plan indices, {place['county_name']}"),
                      summary_html(summary_line(primary), middle_phase([r["phase"] for r in primary])),
                      group_html("Primary indices"), scorecard_table_html(primary),
                      group_html("Also watched, not counted"), scorecard_table_html(not_counted),
                      small_html(f"{source} Precipitation is for the county's climate division, a group of counties."))


# ---------------------------------------------------------------- run
run_source("plan_ncei", "Plan indices: precipitation index, SPI (NOAA NCEI)", fetch_plan_ncei)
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
# The view's paragraph, hover lines and chart are in g_plan.py.
PLAN_CLASSES = [(color, f"Phase {i} {name}") for i, (color, name) in enumerate(PLAN_PHASES)]
add_view("Drought", "plan", "Plan indices", "counties", classes=PLAN_CLASSES, after="rare", module="plan",
         rail="tall")   # keeps the scorecard's small table text, so it fits beside the chart
add_file("views/plan.json", {"classes": [list(c) for c in PLAN_CLASSES],
                             "fips": {c["fips"]: place_phase(c) for c in COUNTIES},
                             "hover": {c["fips"]: phase_hover_line(c) for c in COUNTIES}})
add_view_panels("plan", scorecard_html)
# The plan's name for Phase 0 sounds like a warning; it "represents the lack of drought conditions" (page E-1). Its longer
# label takes a line of its own on a phone (.plan-phase-0 in site/js/features/plan.css), where two classes share a line.
add_legend("plan", legend_items_html("Drought plan phases", "Dashboard's reading, not a declaration",
                                     [(c, l + (" (no drought)" if i == 0 else ""), "box")
                                      for i, (c, l) in enumerate(PLAN_CLASSES)])
           .replace("<td ", '<td class="plan-phase-0" ', 1))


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


add_source(("plan_ncei",), "Precipitation index (SPI), for the plan indices",
           "National Oceanic and Atmospheric Administration, National Centers for Environmental Information "
           "(climate division values)", "Monthly", plan_ncei_latest)
if PLAN_CMI.get("divisions"):              # only while NOAA publishes Missouri values (see the Crop Moisture Index notes)
    add_source(("plan_cmi",), "Crop Moisture Index", "National Oceanic and Atmospheric Administration, Climate "
               "Prediction Center, through Drought.gov", "Weekly", plan_cmi_latest)
add_source(("plan_eddi",), "Evaporative demand, 1 and 4 weeks", "National Oceanic and Atmospheric Administration, "
           "Climate Prediction Center (Evaporative Demand Drought Index)", "Daily", plan_eddi_latest)
add_source(("plan_flow28",), "Streamflow, 28-day average percentile", "U.S. Geological Survey daily mean streamflow; "
           "percentiles computed by this site from each streamgage's full daily record", "Daily", plan_flow_latest)
log(f"Plan indices: {sum(1 for c in COUNTIES if place_phase(c) is not None)} counties colored.")
