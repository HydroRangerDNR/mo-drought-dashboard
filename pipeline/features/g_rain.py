# ---------------------------------------------------------------- Rain: every view about its own dataset (Dec 31, 2026)
# The four Rain views each get their own chart data, paragraph, numbers and hover lines:
#   p30  is rain keeping up with normal?          chart: the weekly history that chart.json already has
#   r7   on which days did it rain?               chart: dock/r7.json, daily rain for 30 days
#   d120 how did the shortfall (or lead) build?   chart: dock/d120.json, daily rain for 120 days and normal per day
#   qpf  how much is coming, when, is it enough?  chart: dock/qpf.json, the forecast by day and a normal week
#
# The map and the cards show rain from the National Weather Service (NWS), so the charts do too: its daily files, added up,
# give the map's own 7-day and 120-day numbers (checked in pipeline/tests/test_dock_rain.py). Only the weekly history of
# p30 is PRISM's, because chart.json has it for a whole year.
# A rain day runs from 12:00 UTC to 12:00 UTC (6 AM to 6 AM Central standard time). The NWS names it after the morning it
# ends. The charts and words name it after the day it starts, because 18 of its 24 hours fall on that date: rain "on Dec
# 22" fell between 6 AM Dec 22 and 6 AM Dec 23.
import zlib
from collections import Counter

DAILY_URL = "https://water.noaa.gov/resources/downloads/precip/stageIV"
DAILY_DAYS = 123               # days kept: the 120-day window, and a few more in case the newest file is late
RECHECK_DAYS = 5               # the NWS corrects the newest days, so these are downloaded again at every run
D120_DAYS, R7_DAYS = 120, 30   # days in each chart
WET, GOOD_RAIN = 0.01, 0.25    # inches in a day: "it rained" (the map's first class), and a rain that helps
SERVICE_LEFT, SERVICE_TOP = -14926889.0747, 7939478.9564    # corner of the map service's cells, web map meters
SERVICE_CELL = 5369.914        # their size, meters
FORECAST_PARTS = [1, 2, 3, 4, 5]   # WPC layers: day 1, day 2, day 3, days 4-5, days 6-7 (layer 11 is all 7 days)
EVEN_GAP = 0.05                # inches from normal that count as "about normal", as below_text does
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
    return (int((radius * math.cos(turn) - 3423783.69569394) / 4762.5), int((radius * math.sin(turn) + 1904912.11073866) / 4762.5))


def fetch_rain_daily(counties):
    """NWS rain and normal rain per county and day (inches), by the morning the day ends: the mean at the same points of
    each county as fetch_observed_rain uses, so the days add up to the card's totals."""
    points = [(c["fips"], *rain_cell(*p)) for c in counties for p in c["samples"][:3]]
    cells = [p[1:] for p in points]

    def day_values(day):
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
    kept = (load_cache("source_rain_daily.json") or {}).get("days", {})
    wanted = [TODAY - n * ONE_DAY for n in range(DAILY_DAYS)]
    days = {d.isoformat(): kept[d.isoformat()] for d in wanted[RECHECK_DAYS:] if d.isoformat() in kept}
    failed = {}
    for day, values in parallel(day_values, [d for d in wanted if d.isoformat() not in days], workers=4):
        if isinstance(values, Exception) and day.isoformat() in kept:
            days[day.isoformat()] = kept[day.isoformat()]
        elif isinstance(values, Exception):
            failed[day] = values
        else:
            days[day.isoformat()] = values
    failed.pop(TODAY, None)                                    # today's file may come out after this run
    if failed:
        raise RuntimeError(f"daily rain is missing for {len(failed)} days: {str(next(iter(failed.values())))[:120]}")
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


def fetch_forecast_days(counties):
    """WPC forecast for each part of the 7 days: the band covering most of each county, as fetch_rain_forecast finds it
    for the 7-day total."""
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
    return {"start": start, "end": end, "issued": issued, "parts": parts}


run_source("rain_daily", "Daily rain for the charts (NWS)", lambda: fetch_rain_daily(COUNTIES))
run_source("forecast_days", "Rain forecast by day (WPC)", lambda: fetch_forecast_days(COUNTIES))


# ---------------------------------------------------------------- the values
RAIN_NORMALS = result("normals", "normals", {})
RAIN_NORMALS = {**RAIN_NORMALS, STATE_FIPS: [mean_of([n[m] for n in RAIN_NORMALS.values()]) for m in range(12)]} if RAIN_NORMALS else {}


def normal_week_ahead(fips, mornings):
    """Normal rain (inches) for the days ending on these mornings, from each month's 1991-2020 normal spread evenly over
    its days, as fetch_rain_history does: the NWS files have no normals for days to come. None without normals."""
    normals = RAIN_NORMALS.get(fips)
    return sum(normals[d.month - 1] / pd.Period(d, "M").days_in_month for d in mornings) if normals else None


def daily_rain():
    """(mornings, rain, normal): the 120 mornings to the newest, and per place the inches of each day. While the newest
    day has no file, its rain is the card's 24-hour total and its normal that of the day before. Statewide = the mean of
    the counties, as everywhere. None where there is no value."""
    days = (RESULTS.get("rain_daily") or {}).get("days")
    if not days:
        return [], {}, {}
    newest_file = max(days)
    newest = max(to_date(newest_file), RAIN_END.date()) if RAIN_END else to_date(newest_file)
    mornings = [newest - n * ONE_DAY for n in range(D120_DAYS - 1, -1, -1)]

    def value(fips, morning, part):
        day = morning.isoformat()
        if day in days:
            return days[day][part].get(fips)
        if morning != newest or newest - to_date(newest_file) != ONE_DAY:
            return None
        return (RAIN.get(fips) or {}).get("obs_24h") if part == "rain" else days[newest_file][part].get(fips)
    tables = []
    for part in ("rain", "normal"):
        table = {f: [value(f, m, part) for m in mornings] for f in BY_FIPS}
        table[STATE_FIPS] = [mean_of([table[f][i] for f in BY_FIPS]) for i in range(len(mornings))]
        tables.append(table)
    return mornings, *tables


MORNINGS, DAILY, DAILY_NORMAL = daily_rain()


def normal_past(fips, days):
    """Normal rain (inches) for the last 7, 30 or 120 days, by the NWS; None when a day is missing."""
    values = (DAILY_NORMAL.get(fips) or [])[-days:]
    return sum(values) if len(values) == days and all(is_num(v) for v in values) else None


def rounded(values, digits=3):
    return [round(v, digits) if is_num(v) else None for v in values]


def last_good_rain(fips):
    """(the day it began, days since) of the newest day with GOOD_RAIN or more in the r7 chart's 30 days; None without."""
    values = (DAILY.get(fips) or [])[-R7_DAYS:]
    since = next((n for n, v in enumerate(reversed(values)) if is_num(v) and v >= GOOD_RAIN), None)
    return None if since is None else (MORNINGS[-1] - (since + 1) * ONE_DAY, since)


# ---------------------------------------------------------------- the forecast by day
def band_top(low):
    """Upper end of a WPC band (0.01 for the driest); the lower end when the band is open."""
    return next((b for b in WPC_BANDS if b > (low or 0) + 1e-9), low)


def band_range(bands):
    """[low, high, middle] of a place's forecast. One band for a county. Statewide the means of the counties' lows, highs
    and middles: the average rain lies between the first two, and the third is the card's own number."""
    bands = [b if b >= 0.01 else 0.0 for b in bands]
    return [round(mean_of(v), 3) for v in (bands, [band_top(b) for b in bands], [band_middle(b) for b in bands])]


def forecast_days():
    """The parts of the forecast when they belong to the 7-day forecast on the map, else []."""
    source = RESULTS.get("forecast_days")
    if not source or not FORECAST or source["issued"][:10] != result("forecast", "issued"):
        return []
    return source["parts"]


PARTS = forecast_days()


def utc(text):
    return dt.datetime.fromisoformat(str(text).replace("Z", "")).replace(tzinfo=dt.timezone.utc)


def week_mornings():
    """The 7 mornings on which the days of the 7-day forecast end."""
    source = RESULTS.get("forecast_days") or {}
    first = utc(source["start"]).date() if PARTS else to_date(result("forecast", "issued") or TODAY)
    return [first + n * ONE_DAY for n in range(1, 8)]


def week_range(fips):
    bands = [FORECAST.get(f) for f in (BY_FIPS if fips == STATE_FIPS else [fips])]
    bands = [b for b in bands if is_num(b)]
    return band_range(bands) if bands else None


def part_range(part, fips):
    return band_range(list(part["band"].values()) if fips == STATE_FIPS else [part["band"][fips]])


def against_normal(fips):
    """Is the 7-day forecast "more", "less" or "about" a normal week's rain? "about" when normal lies in its range."""
    week, normal = week_range(fips), normal_week_ahead(fips, week_mornings())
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
def write_chart_files():
    places = [STATE_FIPS] + list(BY_FIPS)
    starts = [(d - ONE_DAY).isoformat() for d in MORNINGS]
    if starts:
        month = {f: [DAILY[f][-R7_DAYS + i] for i in range(R7_DAYS)] for f in BY_FIPS}
        spread = []     # statewide, per day: counties with any rain, with a good rain, and the county with the most
        for i in range(R7_DAYS):
            seen = {f: v[i] for f, v in month.items() if is_num(v[i])}
            most = max(seen, key=seen.get) if seen else None
            spread.append([sum(1 for v in seen.values() if v >= WET), sum(1 for v in seen.values() if v >= GOOD_RAIN),
                           BY_FIPS[most]["county_name"], round(seen[most], 2)] if seen else None)
        add_file("dock/r7.json", {"days": starts[-R7_DAYS:], "rain": {f: rounded(DAILY[f][-R7_DAYS:]) for f in places},
                                  "spread": spread})
        add_file("dock/d120.json", {"days": starts, "rain": {f: rounded(DAILY[f]) for f in places},
                                    "normal": {f: rounded(DAILY_NORMAL[f]) for f in places}})
    if FORECAST:
        mornings = week_mornings()
        add_file("dock/qpf.json", {
            "days": starts[-7:], "rain": {f: rounded(DAILY[f][-7:]) for f in places} if starts else {},
            "issued": result("forecast", "issued"),
            "parts": [{"start": utc(p["start"]).isoformat(), "end": utc(p["end"]).isoformat(),
                       "range": {f: part_range(p, f) for f in places}} for p in PARTS],
            "week": {"first": (mornings[0] - ONE_DAY).isoformat(),
                     "range": {f: week_range(f) for f in places if week_range(f)},
                     "normal": {f: round(normal_week_ahead(f, mornings), 3) for f in places if f in RAIN_NORMALS},
                     "against": {f: against_normal(f) for f in places if against_normal(f)},
                     "wettest": {f: wettest_part(f) for f in places if wettest_part(f)}}})


# ---------------------------------------------------------------- words
def observed(fips, key):
    """An NWS observed-rain value of a place, as the cards show it (statewide: the mean of the counties)."""
    return state_mean(key) if fips == STATE_FIPS else (RAIN.get(fips) or {}).get(key)


def fips_of(place):
    return STATE_FIPS if place is None else place["fips"]


def ranked(key):
    """Counties with an NWS value, lowest first: [(value, fips)]."""
    return sorted((RAIN[f][key], f) for f in BY_FIPS if is_num((RAIN.get(f) or {}).get(key)))


def ordinal(n):
    return f"{n}{'th' if 10 < n % 100 < 14 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def rank_text(key, fips):
    """'8th driest' of the counties, or '3rd wettest' in the upper half; None without a value."""
    order = [f for _, f in ranked(key)]
    if fips not in order:
        return None
    n = order.index(fips) + 1
    place, word = (n, "driest") if n <= (len(order) + 1) // 2 else (len(order) + 1 - n, "wettest")
    return f"{ordinal(place)} {word}" if place > 1 else word.capitalize()


def rank_sentence(key, place):
    """'Compared with normal, Iron County is the driest of the 115 counties.' The middle third gets no rank."""
    count, rank = len(ranked(key)), rank_text(key, place["fips"])
    middle = abs([f for _, f in ranked(key)].index(place["fips"]) + 0.5 - count / 2) <= count / 6
    return (f"Compared with normal, {place['county_name']} is "
            + (f"near the middle of the {count} counties." if middle else f"the {rank[0].lower() + rank[1:]} of the {count} counties."))


def rank_row(key, fips):
    return (f"Rank among {len(ranked(key))} counties", rank_text(key, fips) or NA, False)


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
    """The chart's value 4 weeks ago, % of normal, or None."""
    hist = RESULTS.get("history") or {}
    column = [v[-5] for f, v in (hist.get("pct") or {}).items() if f == fips or fips == STATE_FIPS]
    return mean_of(column)


def p30_take(place):
    fips = fips_of(place)
    now, before, normal = observed(fips, "pn_30d"), four_weeks_ago(fips), normal_past(fips, 30)
    if not is_num(now):
        return NO_RAIN
    said = []
    if place is None:
        dry = [f for v, f in ranked("pn_30d") if v < 90]
        wet = [f for v, f in ranked("pn_30d") if v >= 110]
        said.append(f"{counties_text(len(wet))} got more than 110% of normal rain and {len(dry)} got less than 90%.")
        where = mostly_in(dry)
        if where and len(dry) >= 3:
            said.append(f"The drier ones are mostly in {where}.")
    else:
        said.append(rank_sentence("pn_30d", place))
        if normal:
            said.append(f"Normal for these 30 days is {normal:.2f} in.")
    if is_num(before):
        change = "about the same as" if abs(now - before) < 10 else "up from" if now > before else "down from"
        said.append(f"The {'average' if place is None else 'county'} is {change} four weeks ago, {round(before)}%."
                    if change.startswith("about") else
                    f"The {'average' if place is None else 'county'} is {change} {round(before)}% four weeks ago.")
    return " ".join(said)


def p30_numbers(place):
    fips = fips_of(place)
    now, normal = observed(fips, "pn_30d"), normal_past(fips, 30)
    rows = [("Last 30 days, % of normal", percent(now), is_num(now) and now <= 50)]
    if place is None:
        values = [v for v, _ in ranked("pn_30d")]
        rows += [("Counties below 90% of normal", str(sum(1 for v in values if v < 90)) if values else NA, False),
                 ("Counties at half of normal or less", str(sum(1 for v in values if v <= 50)) if values else NA, False)]
    else:
        rows += [rank_row("pn_30d", fips)] + average_row(fips, "pn_30d", percent)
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
    """'Dec 22' for the numbers; the chart's title says the same day."""
    last = last_good_rain(fips)
    if not DAILY.get(fips):
        return NA
    return day_text(last[0]) if last else f"None in {R7_DAYS} days"


def r7_take(place):
    fips = fips_of(place)
    now = observed(fips, "obs_7d")
    if not is_num(now):
        return NO_RAIN
    normal, everywhere = normal_past(fips, 7), state_mean("obs_7d")
    said = []
    if normal and now < WET:
        said.append(f"A normal week at this time of year brings {normal:.2f} in.")
    elif normal:
        how = "about the same as" if 0.8 * normal <= now <= 1.2 * normal else "more than" if now > normal else "less than"
        said.append(f"That is {how} a normal week at this time of year, {normal:.2f} in.")
    if place is not None:
        said.append(f"The Missouri average is {inches(everywhere)}.")
        return " ".join(said)
    order = ranked("obs_7d")
    top, most = order[-1]
    dry = sum(1 for v, _ in order if v < WET)
    if top < WET:
        said.append("No county got measurable rain.")
    else:
        said.append(f"The most fell in {BY_FIPS[most]['county_name']}, {inches(top)}.")
        said.append(f"{counties_text(dry)} got no rain." if dry else "Every county got some rain.")
    return " ".join(said)


def r7_numbers(place):
    fips = fips_of(place)
    rows = [(f"Last 7 days{RAIN_TO}", inches(observed(fips, "obs_7d")), False),
            ("Last 72 hours", inches(observed(fips, "obs_72h")), False),
            ("Last 24 hours", inches(observed(fips, "obs_24h")), False),
            ("Normal week at this time of year", inches(normal_past(fips, 7)), False)]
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
    now = observed(place["fips"], "obs_7d")
    if not is_num(now):
        return ["No 7-day rain total today"]
    last = last_good_rain(place["fips"])
    return ["County average: no rain" if now < WET else f"County average: {inches(now)}",
            f"Last day with 0.25 in or more: {day_text(last[0])}" if last else
            f"No day with 0.25 in or more in {R7_DAYS} days" if DAILY.get(place["fips"]) else None]


# ---------------------------------------------------------------- 120 days against normal
def d120_take(place):
    fips = fips_of(place)
    now, normal = observed(fips, "dep_120d"), normal_past(fips, 120)
    if not is_num(now):
        return NO_RAIN
    if place is not None:
        said = []
        if normal:
            share = round(100 * abs(now) / normal)
            said.append(f"The county got {f"{share}% {'less' if now < 0 else 'more'} than" if share >= 3 else 'about'} the {normal:.1f} in that is "
                        "normal for these 120 days.")
        return " ".join(said + [rank_sentence("dep_120d", place)])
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
    now, normal = observed(fips, "dep_120d"), normal_past(fips, 120)
    rows = [("Last 120 days vs normal", below_text(now), False), ("Normal for these 120 days", inches(normal), False)]
    if place is None:
        values = [v for v, _ in ranked("dep_120d")]
        rows += [("Counties 4 in or more below", str(sum(1 for v in values if v <= -4)) if values else NA, False),
                 ("Counties 4 in or more above", str(sum(1 for v in values if v >= 4)) if values else NA, False)]
    else:
        rows += [rank_row("dep_120d", fips)] + average_row(fips, "dep_120d", below_text)
    return panel_html(head_html(f"120-day rain: {'Missouri, county average' if place is None else place['county_name']}"),
                      shares_html("d120", place), rows_html(rows),
                      ends_html("dep_120d", "Furthest below normal", "Furthest above normal", below_text) if place is None else "")


def d120_hover(place):
    now, normal = observed(place["fips"], "dep_120d"), normal_past(place["fips"], 120)
    if not is_num(now):
        return ["No 120-day rain total today"]
    text = below_text(now)
    return [f"County average: {text[0].lower() + text[1:]}", f"Normal for 120 days: {normal:.1f} in" if normal else None]


# ---------------------------------------------------------------- next 7 days
def about_text(middle):
    """A statewide forecast amount in the card's style: 'about 0.8 in'."""
    return "under 0.05 in" if middle < 0.05 else f"about {middle:.1f} in"


def part_days(part):
    """'Thu, Dec 31' or 'Sun-Mon, Jan 3-4': the dates most of the part's hours fall on. (Between two forecast runs a part
    can start at 00:00 UTC, 6 PM the evening before; its UTC dates are the right ones then too.)"""
    first, last = utc(part["start"]).date(), utc(part["end"]).date() - ONE_DAY
    if first >= last:
        return f"{first:%a}, {day_text(first)}"
    return f"{first:%a}-{last:%a}, {range_text(first, last)}"


def part_text(part, fips):
    return about_text(part_range(part, fips)[2]) if fips == STATE_FIPS else band_text(part["band"][fips])


VERDICT = {"more": "more than", "less": "less than", "about": "about the same as"}


def qpf_take(place):
    fips = fips_of(place)
    against, normal = against_normal(fips), normal_week_ahead(fips, week_mornings())
    if not week_range(fips):
        return "No rain forecast for this place today. See Sources."
    said = []
    if against:
        said.append(f"That is {VERDICT[against]} a normal week at this time of year, {normal:.2f} in.")
    best = wettest_part(fips)
    if best:
        said.append(f"{'Most of it is' if best[1] else 'The most rain in one stretch is'} expected {part_days(PARTS[best[0]])}.")
    if place is None:
        top = max(FORECAST.values())
        most = [f for f, v in FORECAST.items() if v == top]
        where = mostly_in(most)
        if top >= WET and len(most) < len(FORECAST):
            said.append(f"The most, {band_text(top)}, is forecast for {counties_text(len(most))}"
                        f"{' in ' + where if where else ''}.")
    return " ".join(said) or "The forecast says how much rain is likely over the next 7 days."


def qpf_numbers(place):
    fips = fips_of(place)
    issued, week = result("forecast", "issued"), week_range(fips)
    label = f"Next 7 days, forecast issued {day_text(issued)}" if issued else "Next 7 days, forecast"
    value = NA if not week else f"about {week[2]:.1f} in" if place is None else band_text(FORECAST[fips])
    rows = [(label, value, False), ("Normal week at this time of year", inches(normal_week_ahead(fips, week_mornings())), False)]
    if place is not None and FORECAST:
        rows.append(("Missouri average", f"about {week_range(STATE_FIPS)[2]:.1f} in", False))
    whole_days = all(utc(p["start"]).hour == 12 for p in PARTS)     # false between two forecast runs, see the chart's note
    days = group_html("By day, each from 6 AM to 6 AM" if whole_days else "By day") + rows_html([(part_days(p), part_text(p, fips), False) for p in PARTS]) if PARTS and week else ""
    return panel_html(head_html(f"Rain forecast: {'Missouri, county average' if place is None else place['county_name']}"),
                      shares_html("qpf", place), rows_html(rows), days)


def qpf_hover(place):
    fips = place["fips"]
    if not is_num(FORECAST.get(fips)):
        return ["No rain forecast today"]
    normal, best = normal_week_ahead(fips, week_mornings()), wettest_part(fips)
    return [f"Most of the county: {band_text(FORECAST[fips])[0].lower() + band_text(FORECAST[fips])[1:]}"
            + (f" (normal week {normal:.2f} in)" if normal else ""),
            f"Wettest: {part_days(PARTS[best[0]])}" if best else None]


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


add_source(("rain_daily",), "Daily rain for the charts, last 120 days", "National Weather Service, multi-sensor "
           "precipitation estimates and normals, daily files", "Daily", daily_latest)
add_source(("forecast_days",), "Rain forecast by day", "National Weather Service, Weather Prediction Center", "Daily", parts_latest)
