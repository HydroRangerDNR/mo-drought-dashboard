# ---------------------------------------------------------------- GitHub version: USGS River DroughtCast
# New on GitHub (Dec 22, 2026; Zack: "Droughtcast yes"). Every day the USGS forecasts, for about 3,000 streamgages with
# 40-year records, whether each will be in streamflow drought 1 to 13 weeks ahead (USGS River DroughtCast,
# https://water.usgs.gov/vizlab/streamflow-drought-forecasts/). 58 of them are in Missouri, and each is also a
# streamgage on this dashboard's map. This file adds:
#   - the Streams map view "Drought forecast": the forecast streamgages, colored for week 1; the page module
#     "droughtcast" (site/js/features/droughtcast.js) has a week slider (1 to 13) that recolors them;
#   - dcast/sites.json, the 13 weeks of each forecast streamgage, for the card in every streamgage pop-up;
#   - the rail numbers, a chart of forecast streamgages in drought by week, the legend and a Sources row.
#
# The files are the ones the USGS River DroughtCast page itself reads (USGS cloud storage, open to anyone):
#   date_info.csv                 the issue date and the date of each week (week 0 = observed, the day before issue)
#   site_info.csv                 every forecast streamgage: number, name, state, location
#   conditions/conditions_wN.csv  each streamgage's percentile for week N (the value USGS colors its map by)
#   forecasts/<site>.csv          one streamgage: the most likely percentile and its 90% range for weeks 1 to 13
# A percentile here compares flow with the same day of the year in 1981-2020 (5 = only 5% of those days were lower;
# USGS uses the 7-day average flow for the observed value). USGS's categories: below 20 moderate, below 10 severe,
# below 5 extreme streamflow drought. USGS's model predicts only low flows well, so a forecast at or above 20 means
# "no streamflow drought", not a measure of how wet.
# USGS publishes once a day, about noon Central, so the 7 AM run shows the forecast issued the day before.
# Every Missouri forecast streamgage is shown, including the highly regulated and non-perennial ones, as USGS's own map
# does (it only marks them in its site summary).
import csv

DCAST_HOST = "dfi09q69oy2jm.cloudfront.net"   # USGS's cloud storage for its visualizations
DCAST_BASE = f"https://{DCAST_HOST}/visualizations/streamflow-drought-forecasts/"
DCAST_APP = "https://water.usgs.gov/vizlab/streamflow-drought-forecasts/?extent=Missouri"
DCAST_WEEKS = list(range(1, 14))          # forecast weeks; week 0 is the observed value
DCAST_RAIL_WEEKS = [1, 4, 8, 13]          # weeks counted in the statewide numbers
DCAST_COUNTY_WEEKS = [1, 4, 13]           # weeks listed for each streamgage in a county
DCAST_UNAVAILABLE = 999                   # USGS's value for "current streamflow unavailable" (week 0 only)
DCAST_MIN_SITES = 40                      # Missouri has 58; fewer than this means USGS sent an incomplete list

# USGS's three streamflow drought categories, in the design K dry colors (the same breaks and colors as the soil
# moisture view's driest classes). "below": the percentile a value must be under to be in the category.
DCAST_CLASSES = {
    "extreme": {"below": 5, "color": "#6B3D08", "label": "Extreme: below 5th percentile", "short": "Extreme",
                "words": "extreme streamflow drought (below 5th percentile)", "range": "extreme drought"},
    "severe": {"below": 10, "color": "#A0652A", "label": "Severe: 5th-10th", "short": "Severe",
               "words": "severe streamflow drought (5th-10th percentile)", "range": "severe drought"},
    "moderate": {"below": 20, "color": "#CFA15F", "label": "Moderate: 10th-20th", "short": "Moderate",
                 "words": "moderate streamflow drought (10th-20th percentile)", "range": "moderate drought"},
    "none": {"below": None, "color": "#D9D9D9", "label": "No streamflow drought", "short": "No drought",
             "words": "no streamflow drought (20th percentile or higher)", "range": "no drought"}}
DCAST_DRIEST_FIRST = ["extreme", "severe", "moderate"]
DCAST_MISSING_COLOR = "#FFFFFF"           # a week with no value (white, as "Not ranked" streamgages)


# ---------------------------------------------------------------- download
def dcast_csv(name):
    """One USGS River DroughtCast CSV file as a list of rows (dicts of text)."""
    return list(csv.DictReader(io.StringIO(http_get(DCAST_BASE + name, expect="text"))))


def dcast_number(text):
    """A number from a USGS file, or None for NA and blanks."""
    try:
        v = float(text)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(v) else v


def dcast_percentile(text):
    """A percentile with one decimal (as USGS's map files), or None (also for the 'unavailable' code 999)."""
    v = dcast_number(text)
    return None if v is None or v == DCAST_UNAVAILABLE else round(v, 1)


def dcast_flow(text):
    """Flow in cubic feet per second with 3 significant digits (as section 9c rounds), or None."""
    v = dcast_number(text)
    return None if v is None else float(f"{v:.3g}")


def dcast_issue():
    """(issue date, {week: date}) from date_info.csv. Week 0 is the observed day, the day before the issue date."""
    rows = dcast_csv("date_info.csv")
    issued = {r["issue_date"] for r in rows}
    dates = {int(r["f_w"]): r["dt"] for r in rows}
    if len(issued) != 1 or sorted(dates) != [0] + DCAST_WEEKS:
        raise RuntimeError(f"date_info.csv lists issue dates {sorted(issued)} and weeks {sorted(dates)}")
    return issued.pop(), dates


def dcast_missouri_sites():
    """The Missouri streamgages USGS forecasts: [{site_no, usgs_name, lon, lat}]. Locations come as 'c(lon, lat)'."""
    sites = []
    for r in dcast_csv("site_info.csv"):
        found = re.match(r"c\(\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*\)", r["geometry"])
        if r["state"] == "Missouri" and found:
            sites.append({"site_no": r["StaID"], "usgs_name": r["station_nm"],
                          "lon": float(found.group(1)), "lat": float(found.group(2))})
    if len(sites) < DCAST_MIN_SITES:
        raise RuntimeError(f"site_info.csv lists only {len(sites)} Missouri streamgages")
    return sites


def dcast_week_values(week, wanted_date, site_nos):
    """{site_no: percentile or None} for one week. Every row must carry that week's date, because USGS replaces its
    files one by one around noon Central and a run at that moment could otherwise mix two issue days."""
    values = {}
    for r in dcast_csv(f"conditions/conditions_w{week}.csv"):
        if r["StaID"] not in site_nos:
            continue
        if r["dt"] != wanted_date:
            raise RuntimeError(f"conditions_w{week}.csv is for {r['dt']}, not {wanted_date} (USGS is updating)")
        values[r["StaID"]] = dcast_percentile(r["pd"])
    return values


def dcast_site_ranges(site_no, dates):
    """{week: {lo, hi, flow, flow_lo, flow_hi}} for one streamgage: the 90% range of the forecast percentile (the
    model's 5% and 95% predictions) and the flows in cubic feet per second. Empty when the file is from another issue
    day than date_info.csv (USGS writes these files some minutes after the map files)."""
    by_week = {}
    for r in dcast_csv(f"forecasts/{site_no}.csv"):
        week = int(r["f_w"])
        if dates.get(week) != r["dt"]:
            return {}
        by_week.setdefault(week, {})[r["parameter"]] = r
    ranges = {}
    for week, p in by_week.items():
        if {"pred_interv_05", "median", "pred_interv_95"} <= set(p):
            ranges[week] = {"lo": dcast_percentile(p["pred_interv_05"]["pd"]),
                            "hi": dcast_percentile(p["pred_interv_95"]["pd"]),
                            "flow": dcast_flow(p["median"]["result"]),
                            "flow_lo": dcast_flow(p["pred_interv_05"]["result"]),
                            "flow_hi": dcast_flow(p["pred_interv_95"]["result"])}
    return ranges


def fetch_droughtcast():
    """The latest USGS River DroughtCast for the Missouri streamgages: issue date, week dates, and per streamgage the
    observed percentile (week 0) and the forecast percentiles (weeks 1-13), with their 90% ranges where available."""
    issued, dates = dcast_issue()
    sites = dcast_missouri_sites()
    site_nos = {s["site_no"] for s in sites}
    weeks = dict(parallel(lambda w: dcast_week_values(w, dates[w], site_nos), [0] + DCAST_WEEKS))
    for got in weeks.values():
        if isinstance(got, Exception):
            raise got
    ranges = dict(parallel(lambda n: dcast_site_ranges(n, dates), sorted(site_nos)))
    without_ranges = 0
    for s in sites:
        r = ranges.get(s["site_no"])
        if isinstance(r, Exception) or not r:     # a missing or older per-site file only drops the ranges
            r = {}
            without_ranges += 1
        s["observed"] = weeks[0].get(s["site_no"])
        s["pd"] = [weeks[w].get(s["site_no"]) for w in DCAST_WEEKS]
        for part in ("lo", "hi", "flow", "flow_lo", "flow_hi"):
            s[part] = [r[w][part] if w in r else None for w in DCAST_WEEKS]
    if without_ranges:
        log(f"NOTE  USGS River DroughtCast: no 90% ranges for {without_ranges} of {len(sites)} streamgages today")
    if sum(1 for s in sites if any(is_num(v) for v in s["pd"])) < DCAST_MIN_SITES:
        raise RuntimeError(f"fewer than {DCAST_MIN_SITES} Missouri streamgages have a forecast")
    return {"issued": issued, "dates": {str(w): d for w, d in dates.items()}, "sites": sites}


# ---------------------------------------------------------------- words
def dcast_class(p):
    """USGS category key for a percentile ("extreme", "severe", "moderate" or "none"), or None without a value."""
    if not is_num(p):
        return None
    for key in DCAST_DRIEST_FIRST:
        if p < DCAST_CLASSES[key]["below"]:
            return key
    return "none"


def dcast_color(key):
    return DCAST_CLASSES[key]["color"] if key else DCAST_MISSING_COLOR


def dcast_words(key):
    return DCAST_CLASSES[key]["words"] if key else NA


def dcast_short(key):
    return DCAST_CLASSES[key]["short"] if key else NA


def dcast_week_text(week):
    """'Jan 5 (week 2)'."""
    return f"{day_text(DCAST_DATES[week])} (week {week})"


def dcast_forecast_line(site, week):
    """'Forecast for Jan 5 (week 2): severe streamflow drought (5th-10th percentile)'."""
    return f"Forecast for {dcast_week_text(week)}: {dcast_words(dcast_class(site['pd'][week - 1]))}"


def dcast_observed_line(site):
    """'Observed Dec 21: moderate streamflow drought (10th-20th percentile)'."""
    return f"Observed {day_text(DCAST_DATES[0])}: {dcast_words(dcast_class(site['observed']))}"


def dcast_range_line(site, week):
    """'Likely range (90%): severe drought to no drought', or None without a range. The low percentile is the dry end."""
    lo, hi = dcast_class(site["lo"][week - 1]), dcast_class(site["hi"][week - 1])
    if lo is None or hi is None:
        return None
    if lo == hi:
        return f"Likely range (90%): {DCAST_CLASSES[lo]['range']}"
    return f"Likely range (90%): {DCAST_CLASSES[lo]['range']} to {DCAST_CLASSES[hi]['range']}"


def dcast_flow_line(site, week):
    """'Most likely flow 45 cubic feet per second (26 to 60)', or None without a flow."""
    q, lo, hi = site["flow"][week - 1], site["flow_lo"][week - 1], site["flow_hi"][week - 1]
    if not is_num(q):
        return None
    if is_num(lo) and is_num(hi):
        return f"Most likely flow {flow_text(q)} cubic feet per second ({flow_text(lo)} to {flow_text(hi)})"
    return f"Most likely flow {flow_text(q)} cubic feet per second"


def dcast_card_lines(site, week):
    """The lines for one week of the pop-up card (shown when that week is hovered or tapped)."""
    lines = [dcast_forecast_line(site, week), dcast_range_line(site, week), dcast_flow_line(site, week)]
    return [line for line in lines if line]


# ---------------------------------------------------------------- the forecast streamgages on this dashboard
def dcast_sites_here():
    """The streamgages with a forecast, with this dashboard's name, location and county (from section 5's
    streamgages; one not reporting today keeps the USGS name and the county its USGS location falls in)."""
    ours = {g["site_no"]: g for g in GAGES}
    sites = []
    for s in DCAST.get("sites", []):
        if not any(is_num(v) for v in s["pd"]):
            continue                              # USGS makes no forecast after 30 days without flow data
        g = ours.get(s["site_no"])
        if g:
            sites.append({**s, "name": g["name"], "fips": g["fips"], "lon": g["lon"], "lat": g["lat"]})
        elif fips_at(s["lon"], s["lat"]):
            sites.append({**s, "name": re.sub(r",\s*MO$", "", s["usgs_name"]), "fips": fips_at(s["lon"], s["lat"])})
    return sorted(sites, key=lambda s: s["name"])


def dcast_point(site):
    """One point of the map view, shown for week 1. For the week the slider picks, the page module sets the color from
    cls_wN and the hover line from that week's line in dcast/sites.json. The pop-up lines name no week: the card under
    them (page module) shows the slider's week."""
    props = {"id": site["site_no"], "site_no": site["site_no"], "name": site["name"], "shape": "circle", "size": 10,
             "kind_label": "Streamgage", "fips": site["fips"], "link": DCAST_APP,
             "link_text": "USGS River DroughtCast for Missouri"}
    for week in DCAST_WEEKS:
        props[f"pd_w{week}"] = site["pd"][week - 1]
        props[f"cls_w{week}"] = dcast_class(site["pd"][week - 1])
    props["color"] = dcast_color(props["cls_w1"])
    props["hover_line"] = dcast_forecast_line(site, 1)
    props["lines"] = [DCAST_ISSUED_LINE, dcast_observed_line(site)]
    return point_feature(site["lon"], site["lat"], props)


def dcast_site_entry(site):
    """One streamgage in dcast/sites.json."""
    return {"name": site["name"], "observed": site["observed"], "observed_cls": dcast_class(site["observed"]),
            "observed_line": dcast_observed_line(site), "pd": site["pd"], "lo": site["lo"], "hi": site["hi"],
            "cls": [dcast_class(p) for p in site["pd"]],
            "week_lines": [dcast_card_lines(site, week) for week in DCAST_WEEKS]}


def dcast_sites_json():
    """dcast/sites.json: what the week slider and the pop-up card need, every word already written."""
    return {"issued": DCAST_ISSUED, "issued_line": DCAST_ISSUED_LINE, "link": DCAST_APP,
            "card_title": "Streamflow drought forecast, next 13 weeks",
            "weeks": [{"week": w, "date": DCAST_DATES[w], "day": day_text(DCAST_DATES[w]), "label": dcast_week_text(w),
                       "slider_label": f"Week {w} · {day_text(DCAST_DATES[w])}",
                       "slider_text": f"Forecast for {day_text(DCAST_DATES[w])}, week {w} of 13"} for w in DCAST_WEEKS],
            "classes": {key: {"color": c["color"], "label": c["label"], "words": c["words"]}
                        for key, c in DCAST_CLASSES.items()},
            # the key of the pop-up card: the category bands, then the line of the 90% range
            "card_key": [{"mark": "band", "color": c["color"], "text": c["short"]} for c in DCAST_CLASSES.values()]
                        + [{"mark": "line", "color": INK, "text": "90% likely range"}],
            "missing_color": DCAST_MISSING_COLOR,
            "sites": {s["site_no"]: dcast_site_entry(s) for s in DCAST_SITES}}


# ---------------------------------------------------------------- the right rail and the chart
def dcast_counts(sites, week):
    """{category key: number of streamgages} for one week (week 0 = observed). Missing values are not counted."""
    counts = {key: 0 for key in DCAST_CLASSES}
    for s in sites:
        key = dcast_class(s["observed"] if week == 0 else s["pd"][week - 1])
        if key:
            counts[key] += 1
    return counts


def dcast_count_table_html(rows):
    """[(label, {key: count})] -> a table with a column per category, styled like rows_html."""
    order = ["moderate", "severe", "extreme", "none"]
    heads = [DCAST_CLASSES[key]["short"] for key in order]
    # Labels and headings may wrap and the number columns are a little narrower, so the table fits the rail at
    # 1280 px (on one line each, "Observed, Dec 21" and "No drought" pushed it 32 px past the rail, Dec 23).
    cell = f"padding:1px 0 1px 6px;border-bottom:1px solid {LINE};text-align:right;white-space:nowrap"
    head_cell = f"padding:1px 0 1px 6px;border-bottom:1px solid {LINE};text-align:right;vertical-align:bottom"
    first = f"padding:1px 0;border-bottom:1px solid {LINE};vertical-align:top"
    head = (f'<tr><td style="{first}"></td>'
            + "".join(f'<td style="{head_cell};color:{INK2};font-weight:600">{esc(h)}</td>' for h in heads) + "</tr>")
    body = ""
    for label, counts in rows:
        body += f'<tr><td style="{first}">{esc(label)}</td>' + "".join(f'<td style="{cell}">{counts[k]}</td>' for k in order) + "</tr>"
    return f'<table style="border-collapse:collapse;width:100%;font-size:12px;color:{INK}">{head}{body}</table>'


def dcast_state_numbers():
    rows = [(f"Observed, {day_text(DCAST_DATES[0])}", dcast_counts(DCAST_SITES, 0))]
    rows += [(f"Week {w}, {day_text(DCAST_DATES[w])}", dcast_counts(DCAST_SITES, w)) for w in DCAST_RAIL_WEEKS]
    note = (f"{len(DCAST_SITES)} Missouri streamgages with 40-year records, forecast by the USGS on "
            f"{day_text(DCAST_ISSUED)}. Streamflow drought: flow among the lowest 20% for the time of year (1981-2020).")
    unavailable = sum(1 for s in DCAST_SITES if not is_num(s["observed"]))
    if unavailable:
        note += f" {unavailable} had no flow data for {day_text(DCAST_DATES[0])}."
    return panel_html(head_html("Streamflow drought forecast across Missouri"), dcast_count_table_html(rows), small_html(note))


def dcast_county_numbers(place):
    sites = [s for s in DCAST_SITES if s["fips"] == place["fips"]]
    name = place["county_name"]
    if not sites:
        return panel_html(head_html(f"Streamflow drought forecast, {name}"),
                          empty_html(f"No streamgage in {name} has a USGS streamflow drought forecast."),
                          small_html(f"The USGS forecasts {len(DCAST_SITES)} Missouri streamgages with 40-year records; "
                                     "all are on the map."))
    blocks, any_red = "", False
    for s in sites:
        rows = []
        for week in DCAST_COUNTY_WEEKS:
            key = dcast_class(s["pd"][week - 1])
            red = key in ("severe", "extreme")      # below the 10th percentile: the driest 10% of the red rule
            any_red = any_red or red
            rows.append((f"Week {week}, {day_text(DCAST_DATES[week])}", dcast_short(key), red))
        blocks += (f'<div style="padding:6px 0 2px;line-height:1.45"><div style="font-size:13px;font-weight:600">'
                   f'{esc(s["name"])}</div>{rows_html(rows)}</div>')
    note = small_html(f"Forecast by the USGS on {day_text(DCAST_ISSUED)}. Streamflow drought: flow among the lowest "
                      "20% for the time of year (1981-2020).")
    return panel_html(head_html(f"Streamflow drought forecast, {name} ({len(sites)})"), blocks, note,
                      small_html(RED_RULE) if any_red else "")


def dcast_numbers(place):
    if not DCAST_SITES:
        return panel_html(head_html("Streamflow drought forecast"),
                          empty_html("The streamflow drought forecast is not available. See Sources."))
    return dcast_state_numbers() if place is None else dcast_county_numbers(place)


def dcast_chart_title(place):
    name = "Missouri" if place is None else place["county_name"]
    n = len(DCAST_SITES) if place is None else sum(1 for s in DCAST_SITES if s["fips"] == place["fips"])
    if not DCAST_SITES:
        title = "The streamflow drought forecast is not available."
    elif n == 0:
        title = "No streamgage in this county has a USGS streamflow drought forecast."
    else:
        title = f"{name}: forecast streamgages in streamflow drought, weeks 1 to 13 ({n} forecast)"
    return f'<div style="font-size:12px;font-weight:600;line-height:1.3;color:{INK}">{esc(title)}</div>'


def dcast_chart_note(place):
    if not DCAST_SITES:
        return "See Sources."
    if place is not None and not any(s["fips"] == place["fips"] for s in DCAST_SITES):
        return "Forecast streamgages in neighboring counties are on the map."
    return f"Issued {day_text(DCAST_ISSUED)} by the USGS. Blank weeks = no streamflow drought."


def dcast_chart():
    """Stacked bars: for each forecast week, how many of the place's streamgages fall in each drought category."""
    series = [("Moderate", "moderate"), ("Severe", "severe"), ("Extreme", "extreme")]
    groups = {STATE_FIPS: DCAST_SITES}
    for s in DCAST_SITES:
        groups.setdefault(s["fips"], []).append(s)
    places = {}
    for fips, sites in groups.items():
        counts = [dcast_counts(sites, week) for week in DCAST_WEEKS]
        places[fips] = {name: [c[key] for c in counts] for name, key in series}
    return {"weeks": [DCAST_DATES[w] for w in DCAST_WEEKS], "type": "bar", "x": "week",
            "series": [{"name": name, "color": DCAST_CLASSES[key]["color"]} for name, key in series], "places": places}


# ---------------------------------------------------------------- run
add_service_name(DCAST_HOST, "USGS")
run_source("dcast", "Streamflow drought forecast (USGS River DroughtCast)", fetch_droughtcast)
DCAST = RESULTS.get("dcast") or {}
DCAST_ISSUED = DCAST.get("issued")
DCAST_DATES = {int(w): d for w, d in DCAST.get("dates", {}).items()}
DCAST_ISSUED_LINE = f"Forecast issued {day_text(DCAST_ISSUED)} by the USGS" if DCAST_ISSUED else NA
DCAST_SITES = dcast_sites_here()

add_view("Streams", "dcast", "Drought forecast", "points", module="droughtcast",
         classes=[(c["color"], c["label"]) for c in DCAST_CLASSES.values()])
# With no forecast at all (first run during an outage) the files are still written, empty, so the page shows its
# "not available" wording instead of failing to load them.
add_file("views/dcast.geojson", feature_collection(dcast_point(s) for s in DCAST_SITES))
add_file("dcast/sites.json", dcast_sites_json() if DCAST_SITES else {"weeks": [], "sites": {}})
add_chart("dcast", dcast_chart() if DCAST_SITES else {"weeks": [], "series": [], "places": {}}, views=["dcast"])
add_view_panels("dcast", dcast_numbers, chart_title=dcast_chart_title, chart_note=dcast_chart_note)
add_legend("dcast", legend_items_html(
    "Streamflow drought forecast",
    f"USGS, issued {day_text(DCAST_ISSUED)}" if DCAST_ISSUED else "USGS River DroughtCast",
    [(c["color"], c["label"], "circle") for c in DCAST_CLASSES.values()]))
add_source(("dcast",), "Streamflow drought forecast", "U.S. Geological Survey, River DroughtCast", "Daily",
           lambda: (DCAST_ISSUED, 1, f"Issued {day_text(DCAST_ISSUED)}") if DCAST_ISSUED else (None, 1, NA))
