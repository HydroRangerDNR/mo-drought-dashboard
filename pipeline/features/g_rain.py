# ---------------------------------------------------------------- Rain: every view about its own dataset (Dec 31, 2026)
# The four Rain views each get their own chart data, paragraph, numbers and hover lines:
#   p30  is rain keeping up with normal?          chart: dock/p30.json, the 30-day value of each of the last 52 weeks
#   r7   on which days did it rain?               chart: dock/r7.json, daily rain for 30 days
#   d120 how did the shortfall (or lead) build?   chart: dock/d120.json, daily rain for 120 days and normal per day
#   qpf  how much is coming, when, is it enough?  chart: dock/qpf.json, the forecast by day and a normal week
#
# The map and the cards show rain from the National Weather Service (NWS), so the charts do too: its daily files, added up,
# give the map's own 7-day, 30-day and 120-day numbers (checked in pipeline/tests/test_dock_rain.py). PRISM's history, which
# the notebook's chart used, is a second estimate that can differ from the map by 50 points in a county.
# A rain day runs from 12:00 UTC to 12:00 UTC (6 AM to 6 AM Central standard time). The NWS names it after the morning it
# ends. The charts and words name it after the day it starts, because 18 of its 24 hours fall on that date: rain "on Dec
# 22" fell between 6 AM Dec 22 and 6 AM Dec 23.
import zlib
from collections import Counter

DAILY_URL = "https://water.noaa.gov/resources/downloads/precip/stageIV"
D120_DAYS, R7_DAYS = 120, 30   # days in the charts of d120 and r7
P30_WEEKS, P30_DAYS = 52, 30   # weeks in the chart of p30, and the days each of its values covers
P30_KNOWN = 27                 # of those days that must have data, as in the notebook's fetch_rain_history
CHART_DAYS = 7 * (P30_WEEKS - 1) + P30_DAYS    # days the charts need: the first week's 30 days to the newest
DAILY_DAYS = CHART_DAYS + 3    # days kept: a few more, in case the newest file is late
DAILY_TIME_BUDGET = 300        # seconds for the files (4 MB each): about 11 on most days, all 390 at the first run
DAILY_PART = "rain_daily_part.json"    # the days of a first run that ran out of time, for the next one to go on from
RECHECK_DAYS = 10              # the NWS writes each day's file again for 8 days, so these are downloaded at every run
MOST_HOLES = 10                # days without a file among the newest 120 that the charts can do without
WET, GOOD_RAIN = 0.01, 0.25    # inches in a day: "it rained" (the map's first class), and a rain that helps
DRY, WETTER = 90, 110          # % of normal: the ends of the 30-day map's "near normal" class
SERVICE_LEFT, SERVICE_TOP = -14926889.0747, 7939478.9564    # corner of the map service's cells, web map meters
SERVICE_CELL = 5369.914        # their size, meters
FORECAST_PARTS = [1, 2, 3, 4, 5]   # WPC layers: day 1, day 2, day 3, days 4-5, days 6-7 (layer 11 is all 7 days)
ONE_DAY = dt.timedelta(days=1)


# ---------------------------------------------------------------- downloads
def geotiff_values(data, bands, cells):
    """Values at (row, column) cells in some bands of an NWS daily rain file: 32-bit numbers in compressed tiles, each
    band on its own, each number stored as its difference from the one to its left. (Pillow reads the first band only.)"""
    tags = Image.open(io.BytesIO(data)).tag_v2
    layout = (data[:2], tags.get(258), tags.get(259), tags.get(277), tags.get(284), tags.get(317))
    if layout != (b"II", (32, 32, 32, 32), 8, 4, 2, 2):
        raise RuntimeError(f"the daily rain file has a new layout: {layout}")
    tall, wide = tags[323], tags[322]
    across, down = math.ceil(tags[256] / wide), math.ceil(tags[257] / tall)
    tiles = {}

    def value(band, row, column):
        i = band * across * down + row // tall * across + column // wide
        if i not in tiles:
            packed = data[tags[324][i]:tags[324][i] + tags[325][i]]
            steps = np.frombuffer(zlib.decompress(packed), dtype="<u4").reshape(tall, wide)
            tiles[i] = np.cumsum(steps, axis=1, dtype="<u4").view("<f4")
        return float(tiles[i][row % tall, column % wide])
    return [[value(band, *cell) for cell in cells] for band in bands]


def rain_cell(lon, lat):
    """(row, column) in the files' grid of the value the map service gives for a place. The service redraws the files on
    square web-map cells of 5,370 m and answers with the value at the middle of the place's cell, so the place is moved
    there first: with this step a county's days add up to the card's total within about 0.03 in, without it 0.16.
    The files' grid (HRAP) has cells of 4,762.5 m on a polar stereographic map of a sphere, true at 60 degrees north, with
    105 degrees west upright. The numbers are the corners and cell sizes the service and the files state."""
    x, y = to_merc(lon, lat)
    x = SERVICE_LEFT + (math.floor((x - SERVICE_LEFT) / SERVICE_CELL) + 0.5) * SERVICE_CELL
    y = SERVICE_TOP - (math.floor((SERVICE_TOP - y) / SERVICE_CELL) + 0.5) * SERVICE_CELL
    turn = x / 6378137 + math.radians(105)
    half_colat = math.radians(45) - (math.atan(math.exp(y / 6378137)) - math.pi / 4)
    radius = 6371200 * (1 + math.sin(math.radians(60))) * math.tan(half_colat)
    return (int((radius * math.cos(turn) - 3423783.69569394) / 4762.5),
            int((radius * math.sin(turn) + 1904912.11073866) / 4762.5))


def fetch_rain_daily(counties):
    """NWS rain and normal rain per county and day (inches), by the morning the day ends: the mean at the same points of
    each county as fetch_observed_rain uses, so the days add up to the card's totals."""
    points = [(c["fips"], *rain_cell(*p)) for c in counties for p in c["samples"][:3]]
    cells = [p[1:] for p in points]
    deadline = time.time() + DAILY_TIME_BUDGET

    def day_values(day):
        if time.time() > deadline:
            raise RuntimeError("time budget used up")
        name = f"nws_precip_1day_{day:%Y%m%d}_conus.tif"
        data = http_get(f"{DAILY_URL}/{day:%Y/%m/%d}/{name}", expect="bytes", timeout=NOAA_TIMEOUT, tries=2)
        means = []
        for values in geotiff_values(data, (0, 1), cells):     # the file's bands: rain, normal rain, two comparisons
            by_county = {}
            for (fips, _, _), v in zip(points, values):
                if v >= 0:                                     # the files mark "no data" with a huge negative number
                    by_county.setdefault(fips, []).append(v)
            means.append({f: round(float(np.mean(v)), 3) for f, v in by_county.items()})
        return {"rain": means[0], "normal": means[1]}
    kept = (load_cache("source_rain_daily.json") or load_cache(DAILY_PART) or {}).get("days", {})
    wanted = [TODAY - n * ONE_DAY for n in range(DAILY_DAYS)]  # newest first: if the time runs out, old days wait
    days = {d.isoformat(): kept[d.isoformat()] for d in wanted[RECHECK_DAYS:] if d.isoformat() in kept}
    yesterday = TODAY - ONE_DAY
    try:
        days[yesterday.isoformat()] = day_values(yesterday)    # first, so a service that is down fails at once
    except ValueError as e:                                    # the service answers, but has no such file (yet)
        log(f"NOTE  Daily rain: {str(e)[:140]}")
    for day, values in parallel(day_values, [d for d in wanted if d.isoformat() not in days], workers=4):
        if not isinstance(values, Exception):
            days[day.isoformat()] = values
        elif day.isoformat() in kept:
            days[day.isoformat()] = kept[day.isoformat()]
    # A day without a file is left out, asked for again at the next run, and the charts step over it: the NWS never
    # published the one of Apr 8, 2026. (Today's may come out after this run.)
    holes = [d for d in wanted[1:] if d.isoformat() not in days]
    if sum(1 for d in holes if d > wanted[D120_DAYS]) > MOST_HOLES:
        save_cache(DAILY_PART, {"days": days})
        raise RuntimeError(f"daily rain is missing for {len(holes)} days")
    if holes:
        log(f"NOTE  Daily rain: no file for {len(holes)} of {DAILY_DAYS} days, the newest {holes[0]}")
    return {"days": days}


def wpc_period(layer):
    """(start, end, issued) of a WPC forecast layer, "2026-12-31 12:00:00" in UTC. Asked for the whole country: a layer
    without any rain over Missouri has no shape there, and that is a dry forecast, not a missing one."""
    j = http_get(f"{WPC_URL}/{layer}/query", {"where": "1=1", "outFields": "start_time,end_time,issue_time",
                                              "returnGeometry": "false", "f": "json"}, timeout=NOAA_TIMEOUT, tries=2)
    rows = [f["attributes"] for f in j.get("features", [])]
    if not rows:
        raise RuntimeError(f"the rain forecast layer {layer} is empty")
    return rows[0]["start_time"], rows[0]["end_time"], rows[0]["issue_time"]


def join_up(parts):
    """Whether each part of the forecast starts when the one before it ends."""
    return all(a["end"] == b["start"] for a, b in zip(parts, parts[1:]))


def fetch_forecast_days(counties):
    """WPC forecast for each part of the 7 days: the band covering most of each county, as fetch_rain_forecast finds it
    for the 7-day total. The parts are renewed one by one through the day, so at some hours the last ones belong to the
    next forecast and leave a gap of 12 hours; parts saved earlier that go with the same 7-day total are kept then. So
    they are when the first part starts later than the total (seen on Jan 1, 2027 at 1 AM)."""
    parts = []
    for layer in FORECAST_PARTS:
        start, end, issued = wpc_period(layer)
        feats = query_polygons(WPC_URL, layer)
        band = {}
        for c in counties:
            xs, ys = [p[0] for p in c["samples"]], [p[1] for p in c["samples"]]
            vals = [v or 0.0 for v in polygons_at(feats, xs, ys, lambda a: a.get("qpf"))]
            band[c["fips"]] = max(set(vals), key=lambda v: (vals.count(v), v))
        parts.append({"start": start, "end": end, "issued": issued, "band": band})
    start, end, issued = wpc_period(11)
    kept = load_cache("source_forecast_days.json")
    whole = join_up(parts) and parts[0]["start"] == start
    if not whole and kept and kept["issued"] == issued and join_up(kept["parts"]) and kept["parts"][0]["start"] == kept["start"]:
        return kept
    return {"start": start, "end": end, "issued": issued, "parts": parts}


run_source("rain_daily", "Daily rain for the charts (NWS)", lambda: fetch_rain_daily(COUNTIES))
run_source("forecast_days", "Rain forecast by day (WPC)", lambda: fetch_forecast_days(COUNTIES))


# ---------------------------------------------------------------- the values
NWS_DAYS = (RESULTS.get("rain_daily") or {}).get("days") or {}
# The files spread each month's normal evenly over its days, the same every year, so any file of a month has the normal of
# all its days: a day without a file, and the days to come.
MONTH_NORMAL = {date[5:7]: day["normal"] for date, day in sorted(NWS_DAYS.items())}


def normal_day(fips, morning):
    """Normal rain (inches) of the day that ends on a morning; None when no file has that month."""
    return MONTH_NORMAL.get(f"{morning:%m}", {}).get(fips)


def daily_rain():
    """(mornings, rain): the mornings the charts need, to the newest, and per place the inches of the day that ends on
    each. While the newest day has no file, its rain is the card's 24-hour total. Statewide = the mean of the counties,
    as everywhere. None where there is no value."""
    if not NWS_DAYS:
        return [], {}
    newest_file = to_date(max(NWS_DAYS))
    newest = max(newest_file, RAIN_END.date()) if RAIN_END else newest_file
    mornings = [newest - n * ONE_DAY for n in range(CHART_DAYS - 1, -1, -1)]

    def value(fips, morning):
        day = NWS_DAYS.get(morning.isoformat())
        if day:
            return day["rain"].get(fips)
        return (RAIN.get(fips) or {}).get("obs_24h") if morning == newest == newest_file + ONE_DAY else None
    rain = {f: [value(f, m) for m in mornings] for f in BY_FIPS}
    rain[STATE_FIPS] = [mean_of([rain[f][i] for f in BY_FIPS]) for i in range(len(mornings))]
    return mornings, rain


def rain_values(values, digits):
    return [round(v, digits) if is_num(v) else None for v in values]


MORNINGS, DAILY = daily_rain()
DAILY_NORMAL = {f: [normal_day(f, m) for m in MORNINGS] for f in BY_FIPS}
DAILY_NORMAL[STATE_FIPS] = [mean_of([DAILY_NORMAL[f][i] for f in BY_FIPS]) for i in range(len(MORNINGS))]
# The days as the r7 and qpf charts show them, in hundredths of an inch, so "0.25 in or more" is true of the number on screen.
SHOWN = {f: rain_values(days, 2) for f, days in DAILY.items()}


def cards_are_newest():
    """Whether the cards' totals are for the newest morning of the charts, so the charts can end on the cards' own numbers.
    They are not when the map service failed and yesterday's totals were kept, nor when it answered with yesterday's
    totals because it was late: then its 7-day totals fit the daily files of the 7 days before better."""
    if not MORNINGS or not RAIN_END or RAIN_END.date() != MORNINGS[-1]:
        return False

    def misfit(late):
        ends = len(MORNINGS) - late
        off = [abs(RAIN[f]["obs_7d"] - total(DAILY[f][ends - 7:ends])) for f in BY_FIPS
               if is_num((RAIN.get(f) or {}).get("obs_7d")) and total(DAILY[f][ends - 7:ends]) is not None]
        return sum(off) / len(off) if off else 0
    return misfit(0) <= misfit(1)


def total(values):
    """The sum of a place's values, None when there are none or one is missing."""
    return sum(values) if values and all(is_num(v) for v in values) else None


def normal_past(fips, days):
    """Normal rain (inches) for the last 7, 30 or 120 days, by the NWS."""
    return total((DAILY_NORMAL.get(fips) or [])[-days:])


def normal_ahead(fips, mornings):
    """Normal rain (inches) for the days to come that end on these mornings, by the NWS."""
    return total([mean_of([normal_day(f, m) for f in (BY_FIPS if fips == STATE_FIPS else [fips])]) for m in mornings])


def observed(fips, key):
    """An NWS observed-rain value of a place, as the cards show it (statewide: the mean of the counties)."""
    return state_mean(key) if fips == STATE_FIPS else (RAIN.get(fips) or {}).get(key)


CARDS_ARE_NEWEST = cards_are_newest()


def percent_to(fips, morning):
    """Rain of the 30 days to a morning, % of normal, from the daily files; None when more than 3 days are missing. A
    missing day counts neither as rain nor as normal. Statewide = the mean of the counties' percentages, as in the card."""
    if fips == STATE_FIPS:
        return mean_of([percent_to(f, morning) for f in BY_FIPS])
    if morning not in MORNINGS[P30_DAYS - 1:]:
        return None
    end = MORNINGS.index(morning) + 1
    pairs = zip(DAILY[fips][end - P30_DAYS:end], DAILY_NORMAL[fips][end - P30_DAYS:end])
    known = [(rain, normal) for rain, normal in pairs if is_num(rain) and is_num(normal)]
    return 100 * sum(r for r, _ in known) / sum(n for _, n in known) if len(known) >= P30_KNOWN else None


def percent_history():
    """(mornings, {place: [% of normal]}): the 30 days to each of 52 mornings a week apart, the newest last, in whole
    percent as the cards show it. The newest is the card's own number when that is for the same morning."""
    weeks = [MORNINGS[-1] - 7 * n * ONE_DAY for n in range(P30_WEEKS - 1, -1, -1)] if MORNINGS else []
    history = {}
    for f in [*BY_FIPS, STATE_FIPS]:
        values = [percent_to(f, morning) for morning in weeks]
        if CARDS_ARE_NEWEST and is_num(observed(f, "pn_30d")):
            values[-1] = observed(f, "pn_30d")
        history[f] = rain_values(values, None)
    return weeks, history


WEEKS, PERCENT = percent_history()


def last_good_rain(fips):
    """(day, sure): the newest day of the year with GOOD_RAIN or more, by the date it starts, and whether the amount of
    every day since is known; (None, False) when there is none."""
    days = SHOWN.get(fips) or []
    i = max((i for i, v in enumerate(days) if is_num(v) and v >= GOOD_RAIN), default=None)
    return (None, False) if i is None else (MORNINGS[i] - ONE_DAY, all(is_num(v) for v in days[i + 1:]))


# ---------------------------------------------------------------- the forecast by day
def band_top(low):
    """Upper end of a WPC band (0.01 for the driest); the lower end when the band is open."""
    return next((b for b in WPC_BANDS if b > (low or 0) + 1e-9), low)


def band_range(bands):
    """[low, high, middle] of a place's forecast. One band for a county. Statewide the means of the counties' lows, highs
    and middles: the average rain lies between the first two, and the third is the card's own number."""
    bands = [b if b >= 0.01 else 0.0 for b in bands]
    return [round(mean_of(v), 3) for v in (bands, [band_top(b) for b in bands], [band_middle(b) for b in bands])]


def forecast_by_day():
    """The forecast by day when it belongs to the 7-day forecast on the map, else None."""
    source = RESULTS.get("forecast_days")
    return source if source and FORECAST and source["issued"][:10] == result("forecast", "issued") else None


def parts_apart(source):
    """The parts of the forecast, when each has its own days: they start with the 7 days, and none starts before the one
    before it ends. The weather service renews them one by one, in no fixed order. When the last ones are newer, they leave a
    gap, which the chart shows; in any other order two parts would share a day, and the chart shows the 7-day total alone: []."""
    parts = source["parts"] if source else []
    apart = all(a["end"] <= b["start"] for a, b in zip(parts, parts[1:]))
    return parts if apart and parts and parts[0]["start"] == source["start"] else []


BY_DAY = forecast_by_day()
PARTS = parts_apart(BY_DAY)


def utc(text):
    return dt.datetime.fromisoformat(str(text).replace("Z", "")).replace(tzinfo=dt.timezone.utc)


def week_start():
    """When the 7 days of the forecast start: 12:00 UTC, or 00:00 UTC in the evening's forecast."""
    return utc(BY_DAY["start"] if BY_DAY else f"{result('forecast', 'issued') or TODAY} 12:00:00")


def week_mornings():
    """The 7 mornings on which the days of the 7-day forecast end. (An evening forecast starts at 00:00 UTC, 6 PM the
    evening before its first date; most hours of its days fall on the UTC dates too.)"""
    return [week_start().date() + n * ONE_DAY for n in range(1, 8)]


def week_range(fips):
    bands = [FORECAST.get(f) for f in (BY_FIPS if fips == STATE_FIPS else [fips])]
    bands = [b for b in bands if is_num(b)]
    return band_range(bands) if bands else None


def part_range(part, fips):
    return band_range(list(part["band"].values()) if fips == STATE_FIPS else [part["band"][fips]])


def against_normal(fips):
    """Is the 7-day forecast "more", "less" or "about" a normal week's rain? "about" when normal lies in its range."""
    week, normal = week_range(fips), normal_ahead(fips, week_mornings())
    if not week or not normal:
        return None
    return "more" if week[0] > normal else "less" if week[1] < normal else "about"


def wettest_part(fips):
    """[index of the part with the most rain in the forecast, whether it brings most of the week's rain]; None when no part
    has rain or two are alike."""
    middles = [part_range(p, fips)[2] for p in PARTS]
    top = max(middles, default=0)
    if top < WET or middles.count(top) > 1:
        return None
    return [middles.index(top), top >= 0.6 * sum(middles)]


# ---------------------------------------------------------------- chart files
def daily_spread(month):
    """Statewide, for each day: counties with any rain, counties with a good rain, and the county with the most; None for
    a day without data."""
    spread = []
    for i in range(len(month[STATE_FIPS])):
        seen = {f: month[f][i] for f in BY_FIPS if is_num(month[f][i])}
        most = max(seen, key=seen.get) if seen else None
        spread.append([sum(1 for v in seen.values() if v >= WET), sum(1 for v in seen.values() if v >= GOOD_RAIN),
                       BY_FIPS[most]["county_name"], seen[most]] if seen else None)
    return spread


def write_chart_files():
    """The files of the four charts. They are always written, without days when there is no data, so the page can say so."""
    places = [STATE_FIPS] + list(BY_FIPS)
    starts = [(d - ONE_DAY).isoformat() for d in MORNINGS]
    add_file("dock/p30.json", {"weeks": [d.isoformat() for d in WEEKS], "percent": PERCENT,
                               "dry": [sum(1 for f in BY_FIPS if is_num(PERCENT[f][i]) and PERCENT[f][i] < DRY)
                                       for i in range(len(WEEKS))]})
    month = {f: SHOWN[f][-R7_DAYS:] for f in places} if starts else {}
    good = {f: last_good_rain(f) for f in places}
    add_file("dock/r7.json", {"days": starts[-R7_DAYS:], "rain": month, "spread": daily_spread(month) if starts else [],
                              "good": {f: [day.isoformat(), sure] for f, (day, sure) in good.items() if day}})
    cards = {f: round(observed(f, "dep_120d"), 2) for f in places if is_num(observed(f, "dep_120d"))} if CARDS_ARE_NEWEST else {}
    add_file("dock/d120.json", {
        "days": starts[-D120_DAYS:], "rain": {f: rain_values(DAILY[f][-D120_DAYS:], 3) for f in places} if starts else {},
        "normal": {f: rain_values(DAILY_NORMAL[f][-D120_DAYS:], 3) for f in places} if starts else {}, "cards": cards})
    add_file("dock/qpf.json", {
        "days": starts[-7:], "rain": {f: SHOWN[f][-7:] for f in places} if starts else {},
        "issued": result("forecast", "issued"),
        "parts": [{"start": utc(p["start"]).isoformat(), "end": utc(p["end"]).isoformat(),
                   "range": {f: part_range(p, f) for f in places}} for p in PARTS],
        "week": {"start": week_start().isoformat(), "end": (week_start() + 7 * ONE_DAY).isoformat(),
                 "range": {f: week_range(f) for f in places if week_range(f)},
                 "normal": {f: round(normal_ahead(f, week_mornings()), 3) for f in places if normal_ahead(f, week_mornings())},
                 "against": {f: against_normal(f) for f in places if against_normal(f)},
                 "wettest": {f: wettest_part(f) for f in places if wettest_part(f)}} if FORECAST else None})


# ---------------------------------------------------------------- words
def fips_of(place):
    return STATE_FIPS if place is None else place["fips"]


def ranked(key):
    """Counties with an NWS value, lowest first: [(value, fips)]."""
    return sorted((RAIN[f][key], f) for f in BY_FIPS if is_num((RAIN.get(f) or {}).get(key)))


NORMAL_IS = {"pn_30d": 100, "dep_120d": 0}     # the value that means normal


def standing(key, fips):
    """(counties with less rain for their normal, counties with exactly as much, all counties with a value)."""
    values, mine = [v for v, _ in ranked(key)], RAIN[fips][key]
    return sum(1 for v in values if v < mine), values.count(mine) - 1, len(values)


def rain_rank(key, fips):
    """'8th driest' for a county with less rain than normal, '3rd wettest' for one with more, so the word never argues
    with the county's number; 'Tied for driest' when others have the very same value, as after a month without any rain;
    None without a value."""
    if not is_num((RAIN.get(fips) or {}).get(key)):
        return None
    drier, tied, n = standing(key, fips)
    place, word = (drier + 1, "driest") if RAIN[fips][key] < NORMAL_IS[key] else (n - drier - tied, "wettest")
    rank = f"{ordinal(place)} {word}" if place > 1 else word
    return f"Tied for {rank}" if tied else rank[0].upper() + rank[1:]


def rank_sentence(key, fips):
    """'Compared with normal, the county is the 8th driest of the 115 counties.' The middle third gets no rank."""
    drier, tied, n = standing(key, fips)
    if tied == n - 1:
        return f"Compared with normal, all {n} counties are equal." if tied else ""
    if abs(drier + (tied + 1) / 2 - n / 2) <= n / 6:
        return f"Compared with normal, the county is near the middle of the {n} counties."
    if (RAIN[fips][key] < NORMAL_IS[key]) != (drier < n / 2):     # most counties are on its side of normal
        return f"Compared with normal, {drier} of the {n} counties are drier than this one."
    rank = rain_rank(key, fips)
    return f"Compared with normal, the county is {'' if tied else 'the '}{rank[0].lower() + rank[1:]} of the {n} counties."


def rank_rows(key, fips):
    rank = rain_rank(key, fips)
    return [("Rank, compared with normal", f"{rank} of {len(ranked(key))}", False)] if rank else []


def mostly_in(fips_list):
    """'southeast Missouri' or 'the southern half of the state' when most of the counties lie there, else None."""
    if not fips_list:
        return None
    region, n = Counter(region_name([f]) for f in fips_list).most_common(1)[0]
    if n >= 0.6 * len(fips_list):
        return region
    halves = {"northern": lambda c: c["cy"] > 38.3, "southern": lambda c: c["cy"] <= 38.3,
              "western": lambda c: c["cx"] < -92.4, "eastern": lambda c: c["cx"] >= -92.4}
    share, half = max((sum(1 for f in fips_list if inside(BY_FIPS[f])) / len(fips_list), h) for h, inside in halves.items())
    return f"the {half} half of the state" if share >= 0.8 else None


def counties_text(n):
    return f"{n} {'county' if n == 1 else 'counties'}"


def top_rows(pairs, fmt):
    return rows_html([(BY_FIPS[f]["county_name"], fmt(v), False) for v, f in pairs])


def ends_html(key, low_title, high_title, fmt):
    """The three lowest and three highest counties, each under its small heading."""
    order = ranked(key)
    if len(order) < 6:
        return ""
    return group_html(low_title) + top_rows(order[:3], fmt) + group_html(high_title) + top_rows(order[:-4:-1], fmt)


def average_row(fips, key, fmt):
    v = state_mean(key)
    return [("Missouri average", fmt(v) if is_num(v) else NA, False)] if fips != STATE_FIPS else []


def percent(v):
    return f"{round(v)}%" if is_num(v) else NA


RAIN_TO = f", to {RAIN_END_TEXT}" if RAIN_END_TEXT else ""
NO_RAIN = "No rain totals from the National Weather Service for this place today. See Sources."


# ---------------------------------------------------------------- 30 days, % of normal
def four_weeks_ago(fips):
    """% of normal four weeks before the card's, from the same source, or None."""
    return percent_to(fips, RAIN_END.date() - 28 * ONE_DAY) if RAIN_END else None


def whole_percents():
    """[(% of normal in whole percent, fips)], the driest first, so counts agree with the numbers on screen."""
    return [(round(v), f) for v, f in ranked("pn_30d")]


def p30_take(place):
    fips = fips_of(place)
    now, before = observed(fips, "pn_30d"), four_weeks_ago(fips)
    if not is_num(now):
        return NO_RAIN
    said = [] if place is None else [rank_sentence("pn_30d", fips)]
    if place is None:
        dry = [f for v, f in whole_percents() if v < DRY]
        wet = [f for v, f in whole_percents() if v >= WETTER]
        n = len(whole_percents())
        if n in (len(dry), len(wet)):
            said.append(f"All {n} counties got {'less than' if dry else 'at least'} {DRY if dry else WETTER}% of normal rain.")
        else:
            said.append(f"{counties_text(len(wet))} got at least {WETTER}% of normal rain and {len(dry)} got less than {DRY}%.")
        where = mostly_in(dry) if len(dry) < n else None
        if where and len(dry) >= 3:
            said.append(f"The drier ones are mostly in {where}.")
    if is_num(before):
        it = "The average" if place is None else "Rain here"
        said.append(f"{it} is about the same as four weeks ago, {round(before)}%." if abs(now - before) < 10 else
                    f"{it} is {'up' if now > before else 'down'} from {round(before)}% four weeks ago.")
    return " ".join(said)


def p30_numbers(place):
    fips = fips_of(place)
    now, normal = observed(fips, "pn_30d"), normal_past(fips, P30_DAYS)
    rows = [("Last 30 days, % of normal", percent(now), is_num(now) and now <= 50)]
    if place is None:
        values = [v for v, _ in whole_percents()]
        rows += [(f"Counties below {DRY}% of normal", str(sum(1 for v in values if v < DRY)) if values else NA, False),
                 ("Counties at half of normal or less", str(sum(1 for v in values if v <= 50)) if values else NA, False)]
    else:
        rows += rank_rows("pn_30d", fips) + average_row(fips, "pn_30d", percent)
    rows.append(("Normal rain for these 30 days", inches(normal), False))
    return panel_html(head_html(f"30-day rain: {'Missouri, county average' if place is None else place['county_name']}"),
                      shares_html("p30", place), rows_html(rows),
                      ends_html("pn_30d", "Least rain for its normal", "Most rain for its normal", percent) if place is None else "",
                      small_html(RED_RULE) if any(r[2] for r in rows) else "")


def p30_hover(place):
    now, before = observed(place["fips"], "pn_30d"), four_weeks_ago(place["fips"])
    if not is_num(now):
        return ["No 30-day rain total today"]
    return [f"County average: {percent(now)} of normal", f"Four weeks ago: {percent(before)}" if is_num(before) else None]


# ---------------------------------------------------------------- last 7 days
def good_rain_text(fips):
    """'Dec 22' for the numbers and the hover box; the chart's title says the same day."""
    last, sure = last_good_rain(fips)
    return day_text(last) + ("" if sure else " (last known)") if last else NA


def dry_days_sentence(month):
    """'It did not rain on 19 of the last 30 days.'"""
    known = [v for v in month if is_num(v)]
    dry = sum(1 for v in known if v < WET)
    days = f"the last {len(month)} days" if len(known) == len(month) else f"the {len(known)} days with data"
    if dry in (0, len(known)):
        return f"It {'did not rain on any' if dry else 'rained on every one'} of {days}."
    return f"It did not rain on {dry} of {days}."


def big_days_sentence(month, of="rain"):
    """'Most of the month's rain, 2.98 of 3.99 in, fell on Dec 3 and 5.' when 1 to 3 days brought most of it, else None."""
    known = [v for v in month if is_num(v)]
    fell = sum(known)
    if fell < GOOD_RAIN:
        return None
    days = [MORNINGS[i - len(month)] - ONE_DAY for i in range(len(month))]
    pairs = sorted(((v, d) for v, d in zip(month, days) if is_num(v)), reverse=True)
    for n in (1, 2, 3):
        if sum(v for v, _ in pairs[:n]) >= 0.6 * fell:
            best = sorted(d for _, d in pairs[:n])
            names = [day_text(d) if i == 0 or d.month != best[i - 1].month else str(d.day) for i, d in enumerate(best)]
            return (f"Most of the {of} of the last {len(month)} days, {sum(v for v, _ in pairs[:n]):.2f} of {fell:.2f} in, fell on "
                    f"{names[0] if n == 1 else ', '.join(names[:-1]) + ' and ' + names[-1]}.")
    return None


def r7_take(place):
    fips = fips_of(place)
    now, normal = observed(fips, "obs_7d"), normal_past(fips, 7)
    if not is_num(now):
        return NO_RAIN
    said = []
    if normal and now >= WET:
        how = "about" if 0.8 * normal <= now <= 1.2 * normal else "more than" if now > normal else "less than"
        said.append(f"That is {how} normal for these 7 days.")
    month = (SHOWN.get(fips) or [])[-R7_DAYS:]
    if place is not None:
        if any(is_num(v) for v in month):
            said += [dry_days_sentence(month), big_days_sentence(month)]
        return " ".join(line for line in said if line) or "The map shows where it rained."
    wet = [f for v, f in ranked("obs_7d") if v >= WET]
    if not wet:
        said.append("No county got measurable rain.")
    else:
        where = mostly_in(wet) if len(wet) <= 0.7 * len(BY_FIPS) else None
        said.append(f"It rained in {counties_text(len(wet))}{', mostly in ' + where if where else ''}.")
    return " ".join(line for line in said + [big_days_sentence(month, "average rain") if month else None] if line)


def normal_row(mornings, value):
    """'Normal for Dec 24-30': normal rain changes with the season, so the card names its days (the dates they start)."""
    days = f" for {range_text(mornings[0] - ONE_DAY, mornings[-1] - ONE_DAY)}" if mornings else " for 7 days"
    return (f"Normal{days}", inches(value), False)


def r7_numbers(place):
    fips = fips_of(place)
    rows = [(f"Last 7 days{RAIN_TO}", inches(observed(fips, "obs_7d")), False),
            ("Last 72 hours", inches(observed(fips, "obs_72h")), False),
            ("Last 24 hours", inches(observed(fips, "obs_24h")), False), normal_row(MORNINGS[-7:], normal_past(fips, 7))]
    extra = ""
    if place is None:
        order = ranked("obs_7d")
        rows.append(("Counties with no rain", f"{sum(1 for v, _ in order if v < WET)} of {len(order)}" if order else NA, False))
        wettest = [(v, f) for v, f in order[:-4:-1] if v >= WET]
        extra = group_html("Most rain in 7 days") + top_rows(wettest, inches) if wettest else ""
    else:
        rows += average_row(fips, "obs_7d", inches)
        rows.append(("Last day with 0.25 in or more", good_rain_text(fips), False))
    return panel_html(head_html(f"7-day rain: {'Missouri, county average' if place is None else place['county_name']}"),
                      shares_html("r7", place), rows_html(rows), extra)


def r7_hover(place):
    now, good = observed(place["fips"], "obs_7d"), good_rain_text(place["fips"])
    if not is_num(now):
        return ["No 7-day rain total today"]
    return ["County average: no rain" if now < WET else f"County average: {inches(now)}",
            f"Last day with 0.25 in or more: {good}" if good != NA else None]


# ---------------------------------------------------------------- 120 days against normal
def d120_take(place):
    fips = fips_of(place)
    now, normal = observed(fips, "dep_120d"), normal_past(fips, D120_DAYS)
    if not is_num(now):
        return NO_RAIN
    if place is not None:
        said = []
        if normal:
            share = round(100 * abs(now) / normal)
            said.append(f"Normal for these 120 days is {normal:.1f} in, so the county got "
                        + (f"{share}% {'less' if now < 0 else 'more'}." if share >= 3 else "about that."))
        return " ".join(said + [rank_sentence("dep_120d", fips)])
    order = ranked("dep_120d")
    low, high = [f for v, f in order if v <= -4], [f for v, f in order if v >= 4]
    said = []
    if low and high:
        said.append("The average hides a split.")
    for fips_list, word in ((low, "below"), (high, "above")):
        if fips_list:
            where = mostly_in(fips_list)
            said.append(f"{counties_text(len(fips_list)).capitalize()} {'is' if len(fips_list) == 1 else 'are'} 4 in or more "
                        f"{word} normal{', mostly in ' + where if where else ''}.")
    if not low and not high:
        said.append("No county is 4 in or more above or below normal.")
    return " ".join(said)


def d120_numbers(place):
    fips = fips_of(place)
    now, normal = observed(fips, "dep_120d"), normal_past(fips, D120_DAYS)
    rows = [("Last 120 days vs normal", below_text(now), False), ("Normal for these 120 days", inches(normal), False)]
    if place is None:
        values = [v for v, _ in ranked("dep_120d")]
        rows += [("Counties 4 in or more below", str(sum(1 for v in values if v <= -4)) if values else NA, False),
                 ("Counties 4 in or more above", str(sum(1 for v in values if v >= 4)) if values else NA, False)]
    else:
        rows += rank_rows("dep_120d", fips) + average_row(fips, "dep_120d", below_text)
    return panel_html(head_html(f"120-day rain: {'Missouri, county average' if place is None else place['county_name']}"),
                      shares_html("d120", place), rows_html(rows),
                      ends_html("dep_120d", "Furthest below normal", "Furthest above normal", below_text) if place is None else "")


def d120_hover(place):
    now, normal = observed(place["fips"], "dep_120d"), normal_past(place["fips"], D120_DAYS)
    if not is_num(now):
        return ["No 120-day rain total today"]
    text = below_text(now)
    return [f"County average: {text[0].lower() + text[1:]}", f"Normal for 120 days: {normal:.1f} in" if normal else None]


# ---------------------------------------------------------------- next 7 days
def about_text(middle):
    """A statewide forecast amount in the card's style: 'about 0.8 in'. A half goes up, as in the chart's own words: 2.25,
    when the whole state is in the band of 2 to 2.5 in, reads 2.3 in both."""
    return "under 0.05 in" if middle < 0.05 else f"about {middle + 1e-9:.1f} in"


def part_days(part):
    """'Thu, Dec 31' or 'Sun-Mon, Jan 3-4': the dates most of the part's hours fall on. (Between two forecast runs a part
    can start at 00:00 UTC, 6 PM the evening before; its UTC dates are the right ones then too.)"""
    first, last = utc(part["start"]).date(), utc(part["end"]).date() - ONE_DAY
    if first >= last:
        return f"{first:%a}, {day_text(first)}"
    return f"{first:%a}-{last:%a}, {range_text(first, last)}"


def part_text(part, fips):
    return about_text(part_range(part, fips)[2]) if fips == STATE_FIPS else band_text(part["band"][fips])


VERDICT = {"more": "more than", "less": "less than", "about": "about"}
SHORTFALL = 1      # inches from normal over 120 days: the end of the map's middle class, "Within 1 in"
FORECAST_SAYS = "The forecast says how much rain is likely over the next 7 days."


def gap_sentence(fips):
    """What the forecast could do for the county's shortfall of the last 120 days: only rain beyond normal closes it."""
    gap, normal = observed(fips, "dep_120d"), normal_ahead(fips, week_mornings())
    if not is_num(gap) or not normal:
        return None
    if gap > -SHORTFALL:
        return f"Over the last 120 days the county is {below_text(gap)}." if gap >= SHORTFALL else \
            "Over the last 120 days the county's rain is near normal."
    most = week_range(fips)[1] - normal     # the high end of the forecast, less the rain that is normal anyway
    closes = "none" if most <= 0 else "at most a small part" if most < -gap / 4 else "part" if most < -gap else "all"
    return f"The county is {below_text(gap)} over the last 120 days. This rain would close {closes} of that gap" \
        f"{' at most' if closes in ('part', 'all') else ''}."


def qpf_take(place):
    fips = fips_of(place)
    against = against_normal(fips)
    if not week_range(fips):
        return "No rain forecast for this place today. See Sources."
    said = [f"That is {VERDICT[against]} normal for these 7 days."] if against else []
    if place is not None:
        return " ".join(line for line in said + [gap_sentence(fips)] if line) or FORECAST_SAYS
    top = max(FORECAST.values())
    most = [f for f, v in FORECAST.items() if v == top]
    where = mostly_in(most)
    if top >= WET and len(most) < len(FORECAST):
        said.append(f"The most, {band_text(top)}, is forecast for {counties_text(len(most))}{' in ' + where if where else ''}.")
    short = [f for v, f in ranked("dep_120d") if v <= -4 and f in FORECAST]
    if len(short) >= 3:
        helped = sum(1 for f in short if against_normal(f) == "more")
        said.append(f"Of the {len(short)} counties 4 in or more below normal over 120 days, {helped or 'none'} should get more "
                    "than a normal week's rain.")
    return " ".join(said) or FORECAST_SAYS


def hour_text(time):
    """'6 AM' in Central time."""
    hour = time.astimezone(CENTRAL).hour
    return f"{hour % 12 or 12} {'AM' if hour < 12 else 'PM'}"


def hole_after(i):
    """(start, end) of the hours between two parts of the forecast that no part covers, or None."""
    end, start = utc(PARTS[i]["end"]), utc(PARTS[i + 1]["start"]) if i + 1 < len(PARTS) else None
    return (end, start) if start and start > end else None


def by_day_html(fips):
    """The forecast by day; hours that only the 7-day total covers get their own row, so no day seems forgotten."""
    rows = []
    for i, part in enumerate(PARTS):
        rows.append((part_days(part), part_text(part, fips), False))
        hole = hole_after(i)
        if hole:
            start, end = hole
            rows.append((f"{start:%a}, {day_text(start)}, {hour_text(start)} to {hour_text(end)}", "In the total only", False))
    hour = hour_text(utc(PARTS[0]["start"]))
    days = f", each from {hour} to {hour}" if utc(PARTS[0]["start"]).hour == 12 else f", each to {hour}"
    return group_html(f"By day{days if join_up(PARTS) else ''}") + rows_html(rows)


def qpf_numbers(place):
    fips = fips_of(place)
    issued, week = result("forecast", "issued"), week_range(fips)
    label = f"Next 7 days, forecast issued {day_text(issued)}" if issued else "Next 7 days, forecast"
    value = NA if not week else about_text(week[2]) if place is None else band_text(FORECAST[fips])
    rows = [(label, value, False), normal_row(week_mornings(), normal_ahead(fips, week_mornings()))]
    if place is not None and FORECAST:
        rows.append(("Missouri average", about_text(week_range(STATE_FIPS)[2]), False))
    return panel_html(head_html(f"Rain forecast: {'Missouri, county average' if place is None else place['county_name']}"),
                      shares_html("qpf", place), rows_html(rows), by_day_html(fips) if PARTS and week else "")


def qpf_hover(place):
    fips = place["fips"]
    if not is_num(FORECAST.get(fips)):
        return ["No rain forecast today"]
    best, text = wettest_part(fips), band_text(FORECAST[fips])
    return [f"County forecast: {text[0].lower() + text[1:]}", f"Wettest: {part_days(PARTS[best[0]])}" if best else None]


# ---------------------------------------------------------------- the four views
# "None" on the 7-day map means no rain; in the hover box ("None here") and in a list of shares it needs the word.
_no_rain = (VIEW_CLASSES["r7"][0][0], "No rain")
for _row in LEGEND_ROWS:
    if _row["view_key"] == "r7":
        _row["html"] = _row["html"].replace(f">{VIEW_CLASSES['r7'][0][1]}</span>", f">{_no_rain[1]}</span>")
for _shape in VIEW_FEATURES:
    if _shape["attributes"]["view_key"] == "r7" and _shape["attributes"]["cls"] == 0:
        _shape["attributes"]["label"] = _no_rain[1]
VIEW_CLASSES["r7"][0] = _no_rain

write_chart_files()
tailor_view("p30", take=p30_take, numbers=p30_numbers, hover=p30_hover, hover_what=f"Rain, last 30 days{RAIN_TO}")
tailor_view("r7", take=r7_take, numbers=r7_numbers, hover=r7_hover, hover_what=f"Rain, last 7 days{RAIN_TO}")
tailor_view("d120", take=d120_take, numbers=d120_numbers, hover=d120_hover, hover_what=f"Rain, last 120 days{RAIN_TO}")
tailor_view("qpf", take=qpf_take, numbers=qpf_numbers, hover=qpf_hover,
            hover_what=f"Rain forecast, next 7 days, issued {day_text(result('forecast', 'issued'))}" if result("forecast", "issued")
            else "Rain forecast, next 7 days")


def daily_latest():
    days = (RESULTS.get("rain_daily") or {}).get("days")
    return (max(days), 1, f"To {day_text(max(days))}") if days else (None, 1, NA)


def parts_latest():
    source = RESULTS.get("forecast_days")
    return (source["issued"][:10], 1, f"Issued {day_text(source['issued'][:10])}") if source else (None, 1, NA)


add_source(("rain_daily",), "Daily rain for the charts, last year", "National Weather Service, multi-sensor "
           "precipitation estimates, with PRISM normals, daily files", "Daily", daily_latest)
add_source(("forecast_days",), "Rain forecast by day", "National Weather Service, Weather Prediction Center", "Daily", parts_latest)

# No view draws the notebook's PRISM rain history any more, so the Sources window does not list it.
SOURCE_TABLE[:] = [row for row in SOURCE_TABLE if row[0] != ("history", "normals")]
