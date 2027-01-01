# ---------------------------------------------------------------- Reservoirs (feature added on GitHub, Dec 2026)
# A "Reservoirs" map view on the Streams tab: the major lakes that matter for Missouri water supply in a drought, each
# colored by its pool level compared with its normal pool. A lake's pop-up draws its pool hydrographs from
# reservoirs/<id>.json; the right rail says how long each lake has been low (statewide), or everything about the lakes in
# a county. Statewide and in the counties on the Missouri River the rail also shows how much water the six Missouri River
# dams upstream (Montana to South Dakota) hold, because navigation and water supply on the river depend on their releases.
# The bottom chart, the paragraph and the hover words of the view are in g_res.py.
#
# Source: the U.S. Army Corps of Engineers' Corps Water Management System (CWMS) Data API (open, no key). Every
# time-series and level name below was checked against the API on Dec 22, 2026 (scout/f4-reservoirs/NOTES.md). Things
# to know:
#   - The Kansas City District's lakes are filed under office NWDM (Missouri River Region), not NWK.
#   - "Normal pool" is the Corps' top of the conservation (multipurpose) pool. Where the district sets it by season
#     (Little Rock District lakes) or holds a seasonal guide curve (Wappapello), the normal pool is that day's value,
#     which the API works out for each day (levels/<id>/timeseries).
#   - Percent of conservation storage needs the storage at the top and bottom of the conservation pool. The Kansas
#     City District's storage levels are older than its storage tables (Pomme de Terre: 237,356 acre-feet in the
#     level, 218,639 in the table the district's own bulletin uses), so for the Kansas City and Little Rock lakes those
#     storages are read from the same elevation-storage table that turns their pool into storage ("storage_table").
#     The St. Louis District's storage series does not follow its published tables, so its storage levels are used, and
#     for the summer pool of Wappapello, which has no storage level, the lake's own readings (storage_at_normal).
#   - Lake of the Ozarks (Ameren Missouri) is shown with its level and 7-day change but not compared with a normal
#     pool: Ameren lowers it each winter by its guide curve ("a series of target elevations for each day", Ameren's
#     lake level reports page), and the Corps records only its 660 ft full pool.
from urllib.parse import quote

CWMS_API = "https://cwms-data.usace.army.mil/cwms-data"
CWMS_PAGE = 5000          # readings per page of a time-series request
RES_RECENT_DAYS = 10      # days downloaded again every run; older days come from the cache
RES_STALE_DAYS = 3        # a lake whose newest reading is older than this many days is shown as Not available
RES_CACHE = "reservoir_days.json"
BAD_QUALITY = (2, 8)      # CWMS validity codes for "missing" and "rejected" readings, which are skipped


def kansas_city_lake(lake_id, name, short, code, lon, lat):
    """A Kansas City District lake: its CWMS names all start with the project code (HAST, STON, ...)."""
    return {"id": lake_id, "name": name, "short": short, "office": "NWDM",
            "operator": "U.S. Army Corps of Engineers, Kansas City District", "lon": lon, "lat": lat,
            "pool": f"{code}.Elev.Inst.1Hour.0.Best-NWK", "storage": f"{code}.Stor.Inst.1Hour.0.Best-NWK", "datum": None,
            "normal": f"{code}.Elev.Inst.0.Top of Conservation", "flood": f"{code}.Elev.Inst.0.Top of Flood",
            "storage_table": f"{code}.Elev;Stor.Linear.Step", "bottom": f"{code}.Elev.Inst.0.Bottom of Conservation",
            "storage_levels": None, "compared": True,
            "link": f"https://water.usace.army.mil/overview/nwk/locations/{code.lower()}"}


def little_rock_lake(lake_id, name, short, dam, lon, lat):
    """A Little Rock District lake: pool at '<dam>-Headwater', levels on '<dam>' (the conservation pool is seasonal)."""
    return {"id": lake_id, "name": name, "short": short, "office": "SWL",
            "operator": "U.S. Army Corps of Engineers, Little Rock District", "lon": lon, "lat": lat,
            "pool": f"{dam}-Headwater.Elev.Inst.1Hour.0.Decodes-rev",
            "storage": f"{dam}-Headwater.Stor-Res.Inst.1Hour.0.CCP-Comp", "datum": None,
            "normal": f"{dam}.Elev-Pool.Inst.0.Top of Conservation", "flood": f"{dam}.Elev-Pool.Inst.0.Top of Flood",
            "storage_table": f"{dam}-Headwater.Elev;Stor-Res.Standard.Production",
            "bottom": f"{dam}.Elev-Pool.Inst.0.Top of Inactive", "storage_levels": None, "compared": True,
            "link": f"https://water.usace.army.mil/overview/swl/locations/{dam.lower()}"}


# The St. Louis District reports pools in NAVD 1988 but its pool levels are in NGVD 1929, so its pools are converted
# to NGVD 1929 ("datum") to compare like with like (0.20 ft at Wappapello, 0.05 ft at Mark Twain).
RESERVOIRS = [
    kansas_city_lake("truman", "Harry S. Truman Lake", "Truman", "HAST", -93.40549, 38.26300),
    kansas_city_lake("stockton", "Stockton Lake", "Stockton", "STON", -93.76954, 37.69382),
    kansas_city_lake("pomme_de_terre", "Pomme de Terre Lake", "Pomme de Terre", "PODT", -93.31768, 37.90342),
    kansas_city_lake("smithville", "Smithville Lake", "Smithville", "SMIE", -94.55673, 39.39941),
    kansas_city_lake("long_branch", "Long Branch Lake", "Long Branch", "LNGB", -92.51515, 39.75216),
    kansas_city_lake("rathbun", "Rathbun Lake (Iowa)", "Rathbun (Iowa)", "RATN", -92.88733, 40.82610),
    # Lake of the Ozarks is Ameren Missouri's lake; the Kansas City District records its level (BAGL) but no storage.
    # It is not compared with a normal pool (see the top of this file). Its CWMS flood levels disagree (661 and 665 ft)
    # and Bagnell Dam has no flood control pool, so none is drawn.
    {"id": "lake_of_the_ozarks", "name": "Lake of the Ozarks", "short": "Lake of the Ozarks", "office": "NWDM",
     "operator": "Ameren Missouri", "lon": -92.62451, "lat": 38.20428,
     "pool": "BAGL.Elev.Inst.1Hour.0.Best-NWK", "storage": None, "datum": None,
     "normal": None, "flood": None,
     "storage_table": None, "bottom": None, "storage_levels": None, "compared": False,
     "link": "https://www.ameren.com/property/lake-of-the-ozarks/reports"},
    little_rock_lake("table_rock", "Table Rock Lake", "Table Rock", "Table_Rock_Dam", -93.31106, 36.59539),
    little_rock_lake("bull_shoals", "Bull Shoals Lake", "Bull Shoals", "Bull_Shoals_Dam", -92.57485, 36.36572),
    little_rock_lake("norfork", "Norfork Lake", "Norfork", "Norfork_Dam", -92.23786, 36.24863),
    little_rock_lake("clearwater", "Clearwater Lake", "Clearwater", "Clearwater_Dam", -90.77088, 37.13492),
    {"id": "wappapello", "name": "Wappapello Lake", "short": "Wappapello", "office": "MVS",
     "operator": "U.S. Army Corps of Engineers, St. Louis District", "lon": -90.28440, "lat": 36.92830,
     "pool": "Wappapello Lk-St Francis.Elev.Inst.30Minutes.0.lrgsShef-rev",
     "storage": "Wappapello Lk-St Francis.Stor.Inst.30Minutes.0.RatingCOE", "datum": "NGVD-29",
     # The district's seasonal guide curve (winter 354.74 ft, summer 359.74 ft). The summer pool is held in the flood
     # control pool, so the published storage at the top of the conservation pool is that of the winter pool only.
     "normal": "Wappapello Lk.Elev.Inst.0.Seasonal Rule Curve Production", "flood": "Wappapello Lk.Elev.Inst.0.Top of Flood",
     "storage_table": None, "bottom": None,
     "storage_levels": {"top": "Wappapello Lk.Stor.Inst.0.Top of Conservation",
                        "bottom": "Wappapello Lk.Stor.Inst.0.Bottom of Conservation",
                        "flood": "Wappapello Lk.Stor.Inst.0.Top of Flood", "winter_pool": 354.74},
     "compared": True,
     "link": "https://water.usace.army.mil/overview/mvs/locations/wappapello%20lk"},
    {"id": "mark_twain", "name": "Mark Twain Lake", "short": "Mark Twain", "office": "MVS",
     "operator": "U.S. Army Corps of Engineers, St. Louis District", "lon": -91.64491, "lat": 39.52595,
     "pool": "Mark Twain Lk-Salt.Elev.Inst.30Minutes.0.lrgsShef-rev",
     "storage": "Mark Twain Lk-Salt.Stor.Inst.30Minutes.0.RatingCOE", "datum": "NGVD-29",
     "normal": "Mark Twain Lk.Elev.Inst.0.Top of Conservation", "flood": "Mark Twain Lk.Elev.Inst.0.Top of Flood",
     "storage_table": None, "bottom": None,
     "storage_levels": {"top": "Mark Twain Lk.Stor.Inst.0.Top of Conservation",
                        "bottom": "Mark Twain Lk.Stor.Inst.0.Top of Inactive",
                        "flood": "Mark Twain Lk.Stor.Inst.0.Top of Flood"},
     "compared": True,
     "link": "https://water.usace.army.mil/overview/mvs/locations/mark%20twain%20lk"},
]

# The Missouri River mainstem dams (Missouri River Basin Water Management Division), upstream to downstream. Each has a
# daily storage series; the system's storage zones are the sums of the dams' zone levels (checked against the Corps'
# published 17.6, 56.1, 67.7 and 72.4 million acre-feet).
MAINSTEM_DAMS = [("FTPK", "Fort Peck"), ("GARR", "Garrison"), ("OAHE", "Oahe"), ("BEND", "Big Bend"),
                 ("FTRA", "Fort Randall"), ("GAPT", "Gavins Point")]
MAINSTEM_ZONES = {"permanent_top": "Top of Sediment", "flood_base": "Top of Conservation",
                  "exclusive_base": "Top of Multipurpose", "flood_top": "Top of Exclusive Flood Control"}

# The Missouri counties each lake lies in, with the acres of the lake there: the lake polygons of the USGS National
# Hydrography Dataset (hydro.nationalmap.gov, nhd/MapServer, layer 12) cut at the county lines, Dec 31, 2026. A lake's
# point on the map is its dam, which can be in the next county or state (Table Rock Lake is mostly in Stone County, its
# dam is in Taney County), so the point alone would tell Stone County that it has no lake.
LAKE_COUNTIES = {
    "truman": {"29015": 23444, "29083": 14729, "29185": 10708, "29085": 473},
    "stockton": {"29039": 13733, "29057": 9375, "29167": 1897},
    "pomme_de_terre": {"29085": 6799, "29167": 865},
    "smithville": {"29047": 5007, "29049": 2795},
    "long_branch": {"29121": 2750},
    "rathbun": {},
    "lake_of_the_ozarks": {"29029": 32836, "29141": 10303, "29015": 5672, "29131": 2338},
    "table_rock": {"29209": 29147, "29009": 7336, "29213": 3347},
    "bull_shoals": {"29213": 6667, "29153": 4801},
    "norfork": {"29153": 837},
    "clearwater": {"29179": 1568, "29223": 66},
    "wappapello": {"29223": 7329, "29023": 278},
    "mark_twain": {"29137": 13483, "29173": 4863},
}
# A few points on each lake's shore (longitude, latitude), to measure how far a county is from a lake: the lake can reach
# much nearer than its dam. Picked from the same outlines so that the distance from the middle of any county without a
# lake is within half a mile of the distance to the whole shore.
LAKE_SHORES = {
    "truman": [(-93.29, 38.03), (-93.62, 38.41), (-93.37, 38.3), (-93.41, 38.33), (-93.8, 38.34), (-93.73, 38.04),
               (-93.52, 38.38), (-93.33, 38.02), (-93.81, 38.29)],
    "stockton": [(-93.53, 37.54), (-93.75, 37.69), (-93.79, 37.69), (-93.87, 37.48), (-93.77, 37.42)],
    "pomme_de_terre": [(-93.31, 37.91), (-93.25, 37.84), (-93.4, 37.77), (-93.27, 37.81), (-93.39, 37.87),
                       (-93.26, 37.86)],
    "smithville": [(-94.44, 39.41), (-94.48, 39.54), (-94.53, 39.37), (-94.56, 39.41), (-94.55, 39.49)],
    "long_branch": [(-92.51, 39.75), (-92.52, 39.86), (-92.53, 39.76), (-92.5, 39.75)],
    "rathbun": [(-92.9, 40.82), (-93.11, 40.81), (-93.25, 40.95), (-92.87, 40.84)],
    "lake_of_the_ozarks": [(-92.53, 38.08), (-92.8, 38.34), (-93.41, 38.26), (-93.24, 38.32), (-92.81, 37.96),
                           (-92.63, 38.22), (-93.39, 38.23), (-92.73, 38.3)],
    "table_rock": [(-93.51, 36.8), (-93.26, 36.55), (-93.35, 36.67), (-93.85, 36.42), (-93.76, 36.55)],
    "bull_shoals": [(-93.1, 36.69), (-92.62, 36.62), (-92.5, 36.43), (-93.13, 36.66), (-92.58, 36.56)],
    "norfork": [(-92.29, 36.59), (-92.12, 36.32), (-92.36, 36.4), (-92.26, 36.55)],
    "clearwater": [(-90.8, 37.19), (-90.82, 37.15), (-90.78, 37.19), (-90.78, 37.13), (-90.77, 37.14)],
    "wappapello": [(-90.45, 37.08), (-90.29, 36.92), (-90.29, 37.02), (-90.41, 36.98), (-90.28, 36.94)],
    "mark_twain": [(-91.82, 39.39), (-91.94, 39.48), (-91.93, 39.44), (-91.67, 39.45), (-91.88, 39.55),
                   (-91.72, 39.58), (-91.64, 39.49)],
}
# The 25 counties the Missouri River touches (the same dataset's river lines, layer 6, against the county lines).
MISSOURI_RIVER_COUNTIES = {
    "29003", "29005", "29019", "29021", "29027", "29033", "29041", "29047", "29051", "29053", "29071", "29073", "29087",
    "29089", "29095", "29107", "29135", "29139", "29151", "29165", "29177", "29183", "29189", "29195", "29219"}

RES_CLASSES = [("#6B3D08", "Over 5 ft below normal"), ("#CFA15F", "2-5 ft below normal"),
               ("#D9D9D9", "Within 2 ft of normal"), ("#2F73B3", "Over 2 ft above normal"),
               ("#EFEDE8", "Not compared"), ("#FFFFFF", NA)]
CLASS_NOT_COMPARED, CLASS_NA = 4, 5
NOT_COMPARED_LINE = "Ameren Missouri lowers this lake on a seasonal schedule, so it is not compared with a normal pool."


# ---------------------------------------------------------------- downloads
def cwms_time(day):
    """Midnight Central at the start of a date, as the UTC text the API expects."""
    midnight = dt.datetime.combine(day, dt.time(0), CENTRAL)
    return midnight.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def thirteen_months_before(day):
    return (pd.Timestamp(day) - pd.DateOffset(months=13)).date()


def quality_validity(code):
    """The validity part of a CWMS quality code (bits 2-5): 0 unknown, 1 okay, 2 missing, 4 questionable, 8 rejected.
    The API sends the code as a signed 32-bit number, so it is read as unsigned first."""
    unsigned = (code or 0) & 0xFFFFFFFF
    return (unsigned >> 1) & 0xF


def datum_shift(page, datum):
    """Feet to add to the readings of a page to put them in `datum` ("NGVD-29"), from the offsets the API sends.
    (The API's own datum conversion stops after the first page, so the readings are converted here.)"""
    info = page.get("vertical-datum-info") or {}
    if not datum or info.get("native-datum") == datum:
        return 0.0
    for offset in info.get("offsets") or []:
        if offset.get("to-datum") == datum and is_num(offset.get("value")):
            return float(offset["value"])
    raise RuntimeError(f"no {datum} offset for {page.get('name')}")


def cwms_readings(office, ts_id, first_day, datum=None):
    """[(UTC time, value)] of one time series from the start of first_day to now, in English units (and in `datum`
    when given), without missing or rejected readings. Follows the API's pages."""
    params = {"office": office, "name": ts_id, "begin": cwms_time(first_day),
              "end": RUN_STARTED.strftime("%Y-%m-%dT%H:%M:%SZ"), "unit": "EN", "page-size": CWMS_PAGE}
    readings = []
    while True:
        page = http_get(f"{CWMS_API}/timeseries", params, headers={"Accept": "application/json;version=2"}, timeout=60)
        shift = datum_shift(page, datum)
        for millis, value, quality in page.get("values") or []:
            if is_num(value) and quality_validity(quality) not in BAD_QUALITY:
                readings.append((dt.datetime.fromtimestamp(millis / 1000, dt.timezone.utc), float(value) + shift))
        if not page.get("next-page"):
            return readings
        params["page"] = page["next-page"]


def level_by_day(office, level_id, unit, first_day, last_day):
    """{date: value} of a Corps location level (a constant, or a seasonal curve the API works out for each day)."""
    answer = http_get(f"{CWMS_API}/levels/{quote(level_id, safe='')}/timeseries",
                      {"office": office, "begin": cwms_time(first_day),
                       "end": cwms_time(last_day + dt.timedelta(days=1)), "interval": "1Day", "unit": unit},
                      headers={"Accept": "application/json"}, timeout=60)
    by_day = {}
    for millis, value, _ in answer.get("values") or []:
        if is_num(value):
            day = dt.datetime.fromtimestamp(millis / 1000, dt.timezone.utc).astimezone(CENTRAL).date()
            by_day[day.isoformat()] = float(value)
    return by_day


def level_today(office, level_id, unit):
    """Today's value of a Corps location level, or None."""
    if not level_id:
        return None
    return level_by_day(office, level_id, unit, TODAY, TODAY).get(TODAY.isoformat())


def storage_table(office, rating_id):
    """(elevations, storages) of a lake's elevation-storage table in feet and acre-feet (its newest version)."""
    answer = http_get(f"{CWMS_API}/ratings/{quote(rating_id, safe='')}", {"office": office, "method": "EAGER"},
                      headers={"Accept": "application/json;version=2"}, timeout=60)
    versions = answer.get("simple-rating")
    if isinstance(versions, dict):
        versions = [versions]
    newest = max(versions or [{}], key=lambda version: version.get("effective-date") or "")
    if newest.get("units-id") != "ft;ac-ft":
        raise RuntimeError(f"{rating_id}: storage table in {newest.get('units-id')}, not ft;ac-ft")
    points = (newest.get("rating-points") or {}).get("point") or []
    return [float(p["ind"]) for p in points], [float(p["dep"]) for p in points]


def storage_at(table, elevation):
    """Storage at an elevation, read straight-line between the table's rows, as the districts compute it (this
    reproduces their storage readings exactly)."""
    if not is_num(elevation):
        return None
    elevations, storages = table
    return float(np.interp(elevation, elevations, storages))


def storage_bounds(lake, normal_days, flood, first_day):
    """({date: storage at the top of the conservation pool}, storage at its bottom, storage at the top of the flood
    pool) in acre-feet, from the lake's storage table or, for the St. Louis District, its storage levels."""
    office = lake["office"]
    if lake["storage_table"]:
        table = storage_table(office, lake["storage_table"])
        tops = {day: storage_at(table, elevation) for day, elevation in normal_days.items()}
        return tops, storage_at(table, level_today(office, lake["bottom"], "ft")), storage_at(table, flood)
    if lake["storage_levels"]:
        levels = lake["storage_levels"]
        tops = level_by_day(office, levels["top"], "ac-ft", first_day, TODAY)
        return tops, level_today(office, levels["bottom"], "ac-ft"), level_today(office, levels["flood"], "ac-ft")
    return {}, None, None


def last_of_each_day(readings):
    """{Central date: the day's last reading} (readings in time order)."""
    days = {}
    for time_utc, value in readings:
        days[time_utc.astimezone(CENTRAL).date().isoformat()] = value
    return days


def daily_history(cache, office, ts_id, first_day, datum=None):
    """(13 months of daily values {date: value}, the readings downloaded now). Only the days since the last run (at
    least RES_RECENT_DAYS) are downloaded; older days come from the cache, which keeps the 13 months."""
    key = f"{office}/{ts_id}"
    kept = {d: v for d, v in (cache.get(key) or {}).items() if d >= first_day.isoformat()}
    begin = first_day
    if kept:
        newest = dt.date.fromisoformat(max(kept))
        begin = max(first_day, min(newest, TODAY - dt.timedelta(days=RES_RECENT_DAYS)) - dt.timedelta(days=1))
    readings = cwms_readings(office, ts_id, begin, datum)
    kept.update(last_of_each_day(readings))
    cache[key] = kept
    return kept, readings


def value_near(readings, when, hours=3):
    """The reading closest to `when` within `hours`, or None."""
    best, best_gap = None, hours * 3600
    for time_utc, value in readings:
        gap = abs((time_utc - when).total_seconds())
        if gap <= best_gap:
            best, best_gap = value, gap
    return best


def fetch_lake(lake, cache, first_day):
    """Pool, storage and levels of one lake: today's numbers and the daily series for its pop-up charts."""
    office = lake["office"]
    pool_days, pool_readings = daily_history(cache, office, lake["pool"], first_day, lake["datum"])
    storage_days = daily_history(cache, office, lake["storage"], first_day)[0] if lake["storage"] else {}
    normal_days = level_by_day(office, lake["normal"], "ft", first_day, TODAY) if lake["normal"] else {}
    flood = level_today(office, lake["flood"], "ft")
    conservation_days, conservation_bottom, flood_storage = storage_bounds(lake, normal_days, flood, first_day)
    latest = pool_readings[-1] if pool_readings else None
    week_ago = value_near(pool_readings, latest[0] - dt.timedelta(days=7)) if latest else None
    return {"id": lake["id"], "pool_days": pool_days, "storage_days": storage_days, "normal_days": normal_days,
            "conservation_days": conservation_days,
            "latest_time": latest[0].isoformat() if latest else None, "latest_pool": latest[1] if latest else None,
            "pool_week_ago": week_ago, "flood": flood, "flood_storage": flood_storage, "conservation_bottom": conservation_bottom}


def fetch_mainstem(cache, first_day):
    """Daily storage of each Missouri River mainstem dam (acre-feet) and the system's storage zones (sums)."""
    dams = {}
    for code, name in MAINSTEM_DAMS:
        days, _ = daily_history(cache, "NWDM", f"{code}.Stor.Inst.~1Day.0.Best-MRBWM", first_day)
        dams[code] = days
    zones = {}
    for key, level_name in MAINSTEM_ZONES.items():
        values = [level_today("NWDM", f"{code}.Stor.Inst.0.{level_name}", "ac-ft") for code, _ in MAINSTEM_DAMS]
        zones[key] = sum(values) if all(is_num(v) for v in values) else None
    return {"dams": dams, "zones": zones}


def fetch_reservoirs():
    """Every lake and the Missouri River system. A lake that fails is left out (shown as Not available) unless most
    fail: then the whole source fails and the last good result is kept."""
    first_day = thirteen_months_before(TODAY)
    cache = load_cache(RES_CACHE) or {}     # the lakes run at once; each writes only its own keys
    answers = parallel(lambda lake: fetch_lake(lake, cache, first_day), RESERVOIRS, workers=6)
    lakes, failures = {}, []
    for lake, answer in answers:
        if isinstance(answer, Exception):
            failures.append(answer)
            log(f"WARN  Reservoir {lake['name']}: {str(answer)[:160]}")
        else:
            lakes[lake["id"]] = answer
    if failures and all(isinstance(e, ServiceUnavailable) for e in failures) and not lakes:
        raise failures[0]
    if len(lakes) < len(RESERVOIRS) / 2:
        raise RuntimeError(f"levels for only {len(lakes)} of {len(RESERVOIRS)} reservoirs")
    mainstem = fetch_mainstem(cache, first_day)
    save_cache(RES_CACHE, cache)
    return {"first_day": first_day.isoformat(), "lakes": lakes, "mainstem": mainstem}


add_service_name("usace.army.mil", "U.S. Army Corps of Engineers")
run_source("reservoirs", "Reservoir levels (U.S. Army Corps of Engineers)", fetch_reservoirs)


def last_thirteen_months(record):
    """A record with each of its {date: value} parts cut to the 13 months up to today. The last good result of a service
    that has been silent for some days starts as many days too early."""
    return {part: {day: v for day, v in days.items() if day >= RES_FIRST_DAY} if isinstance(days, dict) else days
            for part, days in record.items()}


RES_FIRST_DAY = result("reservoirs", "first_day")
if RES_FIRST_DAY:
    RES_FIRST_DAY = max(RES_FIRST_DAY, thirteen_months_before(TODAY).isoformat())
RES_LAKES = {lake_id: last_thirteen_months(record) for lake_id, record in result("reservoirs", "lakes", {}).items()}
RES_MAINSTEM = result("reservoirs", "mainstem", {})
if RES_MAINSTEM:
    RES_MAINSTEM = {**RES_MAINSTEM, "dams": last_thirteen_months(RES_MAINSTEM.get("dams") or {})}


# ---------------------------------------------------------------- numbers
def current_reading(record):
    """(pool elevation, its time) when the newest reading is recent enough, else (None, time or None)."""
    if not record or not record.get("latest_time"):
        return None, None
    time_utc = dt.datetime.fromisoformat(record["latest_time"])
    if RUN_STARTED - time_utc > dt.timedelta(days=RES_STALE_DAYS):
        return None, time_utc
    return record["latest_pool"], time_utc


def value_on(days, day):
    """The value of {date: value} on a date, or on the last day before it that has one. Never a later day: the Corps
    gives the levels for tomorrow too, and on the day before a seasonal step tomorrow's normal pool is feet off."""
    known = [d for d in days or {} if d <= day]
    return days[max(known)] if known else None


def reading_day(record):
    """The Central date of a lake's newest reading."""
    return dt.datetime.fromisoformat(record["latest_time"]).astimezone(CENTRAL).date()


def normal_today(record):
    """The normal pool on the day of the lake's newest reading; today's when it has no recent one."""
    pool, _ = current_reading(record)
    day = TODAY if pool is None else reading_day(record)
    return value_on((record or {}).get("normal_days"), day.isoformat())


def tenths(v):
    """v rounded to 0.1, with -0.0 written as 0.0."""
    rounded = round(v, 1)
    return 0.0 if rounded == 0 else rounded


def feet_from_normal(pool, normal):
    """Pool minus normal pool, to 0.1 ft (negative = below normal)."""
    if not is_num(pool) or not is_num(normal):
        return None
    return tenths(pool - normal)


def lake_class(feet):
    """Index into RES_CLASSES for feet above (+) or below (-) normal pool."""
    if feet is None:
        return CLASS_NA
    if feet < -5:
        return 0
    if feet < -2:
        return 1
    if feet <= 2:
        return 2
    return 3


def vs_normal_text(feet):
    """'6.0 ft below normal pool', 'At normal pool' or '2.3 ft above normal pool'."""
    if feet is None:
        return NA
    if feet == 0:
        return "At normal pool"
    return f"{abs(feet):.1f} ft {'below' if feet < 0 else 'above'} normal pool"


def week_change(record, pool):
    if not is_num(pool) or not is_num(record.get("pool_week_ago")):
        return None
    return tenths(pool - record["pool_week_ago"])


def pool_and_normal(record, days_ago):
    """(pool, normal pool) that many days before the newest reading; the day before that when the Corps has no reading
    for the day. A number that is missing is None."""
    for back in (days_ago, days_ago + 1):
        day = (reading_day(record) - dt.timedelta(days=back)).isoformat()
        if day in record["pool_days"]:
            return record["pool_days"][day], (record.get("normal_days") or {}).get(day)
    return None, None


def month_change(record, pool):
    """Feet the pool rose (+) or fell (-) in 30 days."""
    before = pool_and_normal(record, 30)[0] if is_num(pool) else None
    return tenths(pool - before) if is_num(before) else None


def below_since(record):
    """The first day of the unbroken run of days below normal pool that lasts to the newest reading, or None when the
    lake is not below normal now. Days without a reading do not break a run."""
    since = None
    for day in sorted(record["pool_days"], reverse=True):
        feet = feet_from_normal(record["pool_days"][day], (record.get("normal_days") or {}).get(day))
        if feet is None:
            continue
        if feet >= 0:
            break
        since = day
    return since


def since_text(since):
    """'Jul 14'; 'Dec 5, 2025' when the day was nearly a year ago or more; 'before Nov 30, 2025' when the lake was
    already low on the first day of the 13 months."""
    if since <= RES_FIRST_DAY:
        return f"before {day_text(since)}, {since[:4]}"
    long_ago = TODAY - dt.date.fromisoformat(since) > dt.timedelta(days=330)
    return f"{day_text(since)}, {since[:4]}" if long_ago else day_text(since)


def week_change_text(change):
    """'Down 0.2 ft in 7 days', 'Up 1.4 ft in 7 days' or 'No change in 7 days'."""
    if change is None:
        return NA
    if change == 0:
        return "No change in 7 days"
    return f"{'Down' if change < 0 else 'Up'} {abs(change):.1f} ft in 7 days"


def shares(storage, top, bottom, flood):
    """(percent of the conservation pool that is full, percent of the flood pool in use) for one storage, in
    acre-feet. The conservation pool runs from its bottom to its top for the date; flood storage is the storage above
    that top, as a share of the flood pool (top of flood pool minus top of conservation pool). (None, None) when a
    number is missing."""
    if not all(is_num(v) for v in (storage, top, bottom)) or top <= bottom:
        return None, None
    if storage <= top:
        return max(0.0, 100 * (storage - bottom) / (top - bottom)), 0.0
    flood_share = 100 * (storage - top) / (flood - top) if is_num(flood) and flood > top else None
    return 100.0, flood_share


def storage_and_top(record):
    """(the newest daily storage, the storage at that day's normal pool), or (None, None) when it is not recent."""
    days = record.get("storage_days") or {}
    if not days or (TODAY - dt.date.fromisoformat(max(days))).days > RES_STALE_DAYS:
        return None, None
    return days[max(days)], value_on(record.get("conservation_days"), max(days))


def storage_shares(record):
    """shares() for the newest storage."""
    storage, top = storage_and_top(record)
    return shares(storage, top, record.get("conservation_bottom"), record.get("flood_storage"))


def daily_shares(record, first_day):
    """shares() for each day from first_day to today (the day's storage and the day's top of the conservation pool),
    as two lists rounded to 0.1 percent, for the pop-up's storage chart."""
    storages, tops = record.get("storage_days") or {}, record.get("conservation_days") or {}
    conservation, flood, day = [], [], first_day
    while day <= TODAY:
        full, in_flood = shares(storages.get(day.isoformat()), tops.get(day.isoformat()),
                                record.get("conservation_bottom"), record.get("flood_storage"))
        conservation.append(round(full, 1) if full is not None else None)
        flood.append(round(in_flood, 1) if in_flood is not None else None)
        day += dt.timedelta(days=1)
    return conservation, flood


def storage_text(conservation, flood):
    """'79% full', 'Full' or 'Full; 4% of flood storage in use'."""
    if conservation is None:
        return NA
    if conservation >= 100 and flood is not None and round(flood) > 0:
        return f"Full; {round(flood)}% of flood storage in use"
    return "Full" if conservation >= 100 else f"{round(conservation)}% full"


def storage_at_normal(record, winter_pool):
    """{date: storage at that day's normal pool} for Wappapello, whose published storage level is the winter pool's.
    In summer its normal pool is 5 ft higher, and measured against the winter level a lake 4 ft low would count as full.
    So the storage at a higher normal pool is read from the lake's own readings of level and storage, straight-line
    between the two around it. A day whose normal pool the lake did not reach in the 13 months is left out."""
    storages = record.get("storage_days") or {}
    readings = sorted((pool, storages[day]) for day, pool in record["pool_days"].items() if day in storages)
    published, at_normal = record.get("conservation_days") or {}, {}
    for day, normal in (record.get("normal_days") or {}).items():
        if normal < winter_pool + 0.05:
            at_normal[day] = published.get(day)
        elif readings and readings[0][0] <= normal <= readings[-1][0]:
            at_normal[day] = storage_at(tuple(zip(*readings)), normal)
    return at_normal


for _lake in RESERVOIRS:
    if (_lake["storage_levels"] or {}).get("winter_pool") and _lake["id"] in RES_LAKES:
        _record = RES_LAKES[_lake["id"]]
        _record["conservation_days"] = storage_at_normal(_record, _lake["storage_levels"]["winter_pool"])


def lake_numbers(lake):
    """Everything the map, pop-up and table say about one lake."""
    record = RES_LAKES.get(lake["id"]) or {}
    pool, time_utc = current_reading(record)
    feet = feet_from_normal(pool, normal_today(record))
    change = week_change(record, pool)
    conservation, flood = storage_shares(record) if pool is not None else (None, None)
    compared = lake["compared"]
    class_index = lake_class(feet) if compared or pool is None else CLASS_NOT_COMPARED
    return {"lake": lake, "record": record, "pool": pool, "time": time_utc, "feet": feet, "class": class_index,
            "compared": compared, "change": change, "conservation": conservation, "flood": flood,
            "month_change": month_change(record, pool), "since": below_since(record) if feet is not None else None,
            "feet_year_ago": feet_from_normal(*pool_and_normal(record, 365)) if pool is not None else None}


def lowest_lakes_first(n):
    """Sort key of the lakes in the table and the chart: furthest below normal pool first, then the lake that is not
    compared and any without a reading."""
    return (n["feet"] is None, n["pool"] is None, n["feet"] or 0, n["lake"]["short"])


RES_NUMBERS = [lake_numbers(lake) for lake in RESERVOIRS]


def county_lakes(place):
    """The numbers of the lakes in a county, the one with the most water surface there first."""
    fips = place["fips"]
    mine = [n for n in RES_NUMBERS if fips in LAKE_COUNTIES[n["lake"]["id"]]]
    return sorted(mine, key=lambda n: -LAKE_COUNTIES[n["lake"]["id"]][fips])


def lakes_by_distance(place):
    """[(miles from the county's middle to the lake's shore, lake numbers)], nearest first."""
    return sorted(((min(miles_between(place["cx"], place["cy"], *point) for point in LAKE_SHORES[n["lake"]["id"]]), n)
                   for n in RES_NUMBERS), key=lambda pair: pair[0])


RES_TIMES = [n["time"] for n in RES_NUMBERS if n["pool"] is not None]
RES_NEWEST = max(RES_TIMES) if RES_TIMES else None


# ---------------------------------------------------------------- the map view, pop-ups and pop-up chart files
def low_first(text):
    return text[:1].lower() + text[1:]


def no_reading(n):
    return f"No reading since {day_text(n['time'].astimezone(CENTRAL))}" if n["time"] else NA


def pool_line(n):
    if n["pool"] is None:
        return no_reading(n) if n["time"] else f"Lake level {low_first(NA)}"
    when = n["time"].astimezone(CENTRAL)
    return f"Lake level {n['pool']:.2f} ft, {day_text(when)}, {time_text(when)}"


def normal_line(n):
    normal = normal_today(n["record"])
    if n["feet"] is None:
        return f"Normal pool {normal:.1f} ft" if is_num(normal) else f"Normal pool {low_first(NA)}"
    return f"{vs_normal_text(n['feet'])} ({normal:.1f} ft)"


def lake_hover_line(n):
    """The tooltip's line under the lake's name, as the streamgages' "Streamgage · Below normal for the date":
    'Reservoir · 6.0 ft below normal pool', or the level of a lake that is not compared."""
    if n["compared"] or n["pool"] is None:
        return f"Reservoir · {vs_normal_text(n['feet'])}"
    return f"Reservoir · Level {n['pool']:.2f} ft"


def popup_lines(n):
    if not n["compared"]:
        return [pool_line(n), week_change_text(n["change"]), NOT_COMPARED_LINE]
    return [pool_line(n), normal_line(n), week_change_text(n["change"]),
            f"Storage: {storage_text(n['conservation'], n['flood'])}"]


def lake_feature(n):
    lake = n["lake"]
    color, _ = RES_CLASSES[n["class"]]
    return point_feature(lake["lon"], lake["lat"], {
        "id": lake["id"], "name": lake["name"], "color": color, "shape": "diamond", "size": 12,
        "hover_line": lake_hover_line(n),
        "kind_label": f"Reservoir · {lake['operator']}",
        "lines": popup_lines(n),
        "link": lake["link"],
        "link_text": "Ameren lake level reports" if lake["operator"] == "Ameren Missouri" else "Corps of Engineers lake data",
        "fips": fips_at(lake["lon"], lake["lat"])})


def series_for_days(days_by_date, first_day, rounder):
    """{date: value} -> one value (or None) for each day from first_day to today."""
    out, day = [], first_day
    while day <= TODAY:
        value = days_by_date.get(day.isoformat())
        out.append(rounder(value) if is_num(value) else None)
        day += dt.timedelta(days=1)
    return out


def feet_2(v):
    return round(v, 2)


def acre_feet(v):
    return int(round(v)) if is_num(v) else None


def lake_file(n):
    """reservoirs/<id>.json: 13 months of daily pool elevation (the last reading of each day, Central time) with the
    normal pool for each day and the top of the flood pool, plus daily storage (acre-feet, and as percent of the
    conservation pool full and of the flood pool in use) when the Corps reports it."""
    lake, record = n["lake"], n["record"]
    first_day = dt.date.fromisoformat(RES_FIRST_DAY)
    has_storage = bool(record.get("storage_days"))
    conservation_percent, flood_percent = daily_shares(record, first_day) if has_storage else (None, None)
    return {"id": lake["id"], "name": lake["name"], "operator": lake["operator"], "compared": lake["compared"],
            "note": None if lake["compared"] else NOT_COMPARED_LINE, "units": "feet above sea level",
            "storage_units": "acre-feet" if has_storage else None,
            "flood_pool": round(record["flood"], 2) if is_num(record.get("flood")) else None,
            "conservation_bottom": acre_feet(record.get("conservation_bottom")) if has_storage else None,
            "flood_storage": acre_feet(record.get("flood_storage")) if has_storage else None,
            "daily": {"start": RES_FIRST_DAY,
                      "pool": series_for_days(record.get("pool_days") or {}, first_day, feet_2),
                      "normal_pool": series_for_days(record.get("normal_days") or {}, first_day, feet_2),
                      "storage": series_for_days(record.get("storage_days") or {}, first_day, acre_feet) if has_storage else None,
                      "conservation_top": series_for_days(record.get("conservation_days") or {}, first_day, acre_feet) if has_storage else None,
                      "conservation_percent": conservation_percent, "flood_percent": flood_percent},
            "latest": {"time": n["time"].isoformat() if n["pool"] is not None else None,
                       "pool": round(n["pool"], 2) if n["pool"] is not None else None,
                       "feet_from_normal": n["feet"], "change_7_days": n["change"],
                       "conservation_percent": round(n["conservation"], 1) if n["conservation"] is not None else None,
                       "flood_percent": round(n["flood"], 1) if n["flood"] is not None else None}}


# ---------------------------------------------------------------- Missouri River mainstem system
def system_storage_by_day():
    """{date: storage of all six dams, acre-feet} for the days every dam reported."""
    dams = (RES_MAINSTEM or {}).get("dams") or {}
    if len(dams) < len(MAINSTEM_DAMS):
        return {}
    shared = set.intersection(*(set(days) for days in dams.values()))
    return {d: sum(dams[code][d] for code, _ in MAINSTEM_DAMS) for d in sorted(shared)}


def million_af(v):
    return round(v / 1e6, 1)


SYSTEM_DAYS = system_storage_by_day()
SYSTEM_DATE = max(SYSTEM_DAYS) if SYSTEM_DAYS else None
SYSTEM_ZONES = (RES_MAINSTEM or {}).get("zones") or {}


def system_shares():
    """shares() for the system: its storage for dry years (the Corps' "carryover multiple use zone", from the top of the
    permanent pool to the base of the flood zones) and its flood storage. (None, None) when a number is missing."""
    if not SYSTEM_DATE:
        return None, None
    return shares(SYSTEM_DAYS[SYSTEM_DATE], SYSTEM_ZONES.get("flood_base"), SYSTEM_ZONES.get("permanent_top"),
                  SYSTEM_ZONES.get("flood_top"))


def system_rows():
    full, flood = system_shares()
    if full is None:
        return [("Water stored", NA, False)]
    rows = [(f"Water stored, {day_text(SYSTEM_DATE)}", f"{million_af(SYSTEM_DAYS[SYSTEM_DATE]):.1f} million acre-feet", False)]
    year_ago = (dt.date.fromisoformat(SYSTEM_DATE) - dt.timedelta(days=365)).isoformat()
    if year_ago in SYSTEM_DAYS:
        rows.append(("A year earlier", f"{million_af(SYSTEM_DAYS[year_ago]):.1f} million acre-feet", False))
    return rows + [("Storage for dry years", storage_text(full, flood), False)]


def wrapping_rows_html(rows):
    """rows_html, except that the values wrap: the notebook's keeps them on one line, and "Full; 2% of flood storage in
    use" beside a long label would run past the card's width."""
    line = f"border-bottom:1px solid {LINE};vertical-align:top;line-height:1.3"
    cells = "".join(f'<tr><td style="padding:1px 0;width:48%;{line}">{esc(label)}</td>'
                    f'<td style="padding:1px 0 1px 8px;text-align:right;{line}">{esc(value)}</td></tr>'
                    for label, value, _red in rows)
    return f'<table style="border-collapse:collapse;width:100%;font-size:12px;color:{INK}">{cells}</table>'


def system_file():
    """reservoirs/mo_river_system.json: daily storage of the six dams together (million acre-feet) and the zones."""
    first_day = dt.date.fromisoformat(RES_FIRST_DAY)
    return {"name": "Missouri River mainstem reservoir system", "units": "million acre-feet",
            "dams": [name for _, name in MAINSTEM_DAMS],
            "zones": {k: million_af(v) if is_num(v) else None for k, v in SYSTEM_ZONES.items()},
            "daily": {"start": RES_FIRST_DAY,
                      "storage": series_for_days(SYSTEM_DAYS, first_day, lambda v: round(v / 1e6, 2))}}


# ---------------------------------------------------------------- right rail
def feet_cell(feet):
    """Table wording: '6.0 ft below', 'At normal' or '2.3 ft above'."""
    if feet is None:
        return NA
    if feet == 0:
        return "At normal"
    return f"{abs(feet):.1f} ft {'below' if feet < 0 else 'above'}"


def change_cell(change):
    """Table wording: '-0.2 ft', '+1.4 ft' or '0.0 ft'."""
    if change is None:
        return NA
    if change == 0:
        return "0.0 ft"
    return f"{change:+.1f} ft"


LAKE_NOTE = "Normal pool: the level normally held on this date. Percent full: water stored above the lowest operating level."


def lake_table_html(numbers):
    """Lake | vs normal pool | 30-day change | below normal since, in the design K table style (rows_html, four
    columns), the lowest lake first. The storage and the 7-day change of each lake are in the bottom chart. Names and
    headings stay on one line, so that the 13 lakes and the dams fit in the card above the chart at 1440 x 900."""
    cell = f'padding:1px 0 1px 6px;border-bottom:1px solid {LINE};text-align:right;white-space:nowrap;vertical-align:top'
    head_cell = f'padding:1px 0 2px 6px;border-bottom:1px solid {LINE};text-align:right;font-weight:600;color:{INK2};vertical-align:bottom'
    head = (f'<tr><td style="padding:1px 0 2px;border-bottom:1px solid {LINE};font-weight:600;color:{INK2};vertical-align:bottom">Lake</td>'
            f'<td style="{head_cell}">Vs normal</td><td style="{head_cell}">30 days</td>'
            f'<td style="{head_cell}">Low since</td></tr>')
    rows = []
    for n in sorted(numbers, key=lowest_lakes_first):
        vs_normal = "Not compared" if n["pool"] is not None and not n["compared"] else feet_cell(n["feet"])
        rows.append(f'<tr><td style="padding:1px 0;border-bottom:1px solid {LINE};vertical-align:top;line-height:1.3;white-space:nowrap">'
                    f'{esc(n["lake"]["short"])}</td><td style="{cell}">{esc(vs_normal)}</td>'
                    f'<td style="{cell}">{esc(change_cell(n["month_change"]))}</td>'
                    f'<td style="{cell}">{esc(since_text(n["since"]) if n["since"] else "")}</td></tr>')
    return f'<table style="border-collapse:collapse;width:100%;font-size:12px;color:{INK}">{head}{"".join(rows)}</table>'


def lake_rows(n):
    """The rows about one lake in the rail of a county."""
    if n["pool"] is None:
        return [("Lake level", no_reading(n), False)]
    # The card's heading has the day of the newest reading of any lake. A reading of an earlier day gets its own date.
    when = n["time"].astimezone(CENTRAL)
    day = "" if when.date() == RES_NEWEST.astimezone(CENTRAL).date() else f"{day_text(when)}, "
    rows = [(f"Lake level, {day}{time_text(n['time'])}", f"{n['pool']:.2f} ft above sea level", False)]
    if n["compared"] and n["feet"] is None:
        rows.append(("Normal pool", NA, False))
    elif n["compared"]:
        rows += [("Normal pool for the date", f"{normal_today(n['record']):.1f} ft", False),
                 ("Compared with normal", feet_cell(n["feet"]), False)]
        if n["since"]:
            rows.append(("Below normal since", since_text(n["since"]), False))
    rows += [("Change in 7 days", change_cell(n["change"]), False), ("Change in 30 days", change_cell(n["month_change"]), False)]
    if n["compared"]:
        rows += [("A year ago", vs_normal_text(n["feet_year_ago"]), False),
                 ("Storage", storage_text(n["conservation"], n["flood"]), False)]
    return rows


def reservoir_numbers(place):
    """Statewide: how long each lake has been low, and the Missouri River dams upstream. A county: everything about its
    own lakes (or the nearest one, as the bottom chart shows all of them), and the dams where the river touches it."""
    if RES_NEWEST is None:
        return panel_html(head_html("Reservoir levels"), empty_html("Reservoir levels are not available. See Sources."))
    parts = [head_html(f"Reservoir levels, {day_text(RES_NEWEST.astimezone(CENTRAL))}")]
    if place is None:
        lakes = RES_NUMBERS
        parts.append(lake_table_html(lakes))
    else:
        lakes = county_lakes(place)
        heads = [n["lake"]["name"] for n in lakes]
        if not lakes:
            miles, nearest = lakes_by_distance(place)[0]
            lakes, heads = [nearest], [f"Nearest: {nearest['lake']['name']}, about {round(miles)} miles away"]
        for head, n in zip(heads, lakes):
            parts += [group_html(head), wrapping_rows_html(lake_rows(n))]
    if place is None or place["fips"] in MISSOURI_RIVER_COUNTIES:
        parts += [group_html("Missouri River reservoirs upstream (six dams)"), wrapping_rows_html(system_rows())]
    parts.append(small_html(LAKE_NOTE if any(n["compared"] for n in lakes) else NOT_COMPARED_LINE))
    return panel_html(*parts)


def diamond_swatch(color):
    """The map's lake symbol in the legend: a diamond with the navy outline the map draws (map-symbols.js). The hooks'
    diamond swatch is a plain colored character, which vanishes for the white and light gray classes. "flex:none" keeps
    its size beside a label of two lines."""
    return (f'<svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true" style="flex:none;vertical-align:middle">'
            f'<path d="M7 1.2L12.8 7L7 12.8L1.2 7Z" fill="{color}" stroke="{NAVY}" stroke-width="1"/></svg>')


def reservoir_legend_html(title, note):
    """legend_items_html (section 9d) with diamond_swatch in place of its swatches; same markup otherwise. "Not available"
    is listed only on a day when a lake has no number, because its white diamond looks much like "Not compared"."""
    missing = any(n["class"] == CLASS_NA for n in RES_NUMBERS)
    cells = "".join(f'<td style="padding:0 8px 0 0;white-space:nowrap;font-size:11.5px;line-height:1.15;'
                    f'vertical-align:middle">{diamond_swatch(color)}<span style="margin-left:5px;vertical-align:middle">'
                    f'{esc(label)}</span></td>' for color, label in RES_CLASSES if label != NA or missing)
    return (f'<div style="color:{INK};line-height:1.2;white-space:nowrap;overflow:hidden"><span style="font-size:13px;'
            f'font-weight:600">{esc(title)}</span><span style="font-size:12px;color:{INK2}"> · {esc(note)}</span></div>'
            f'<table style="border-collapse:collapse;margin-top:4px;color:{INK}"><tr>{cells}</tr></table>')


def reservoirs_latest():
    """(newest reading date, days old at a 7 AM run, Latest column text) for the Sources window."""
    if RES_NEWEST is None:
        return None, 1, NA
    when = RES_NEWEST.astimezone(CENTRAL)
    return when.date(), 1, f"{day_text(when)}, {time_text(when)}"


# ---------------------------------------------------------------- add the view
add_view("Streams", "res", "Reservoirs", "points", module="reservoirs", classes=RES_CLASSES,
         rail="tall")   # the lake table has four columns
add_file("views/res.geojson", feature_collection(lake_feature(n) for n in RES_NUMBERS))
if RES_FIRST_DAY:
    for _n in RES_NUMBERS:
        if _n["record"]:
            add_file(f"reservoirs/{_n['lake']['id']}.json", lake_file(_n))
    add_file("reservoirs/mo_river_system.json", system_file())
add_view_panels("res", reservoir_numbers)
add_legend("res", reservoir_legend_html(
    "Reservoir level vs normal pool",
    f"Corps of Engineers, {day_text(RES_NEWEST.astimezone(CENTRAL))}" if RES_NEWEST else "Corps of Engineers"))
add_source(("reservoirs",), "Reservoir levels", "U.S. Army Corps of Engineers", "Hourly; Missouri River system daily",
           reservoirs_latest)
