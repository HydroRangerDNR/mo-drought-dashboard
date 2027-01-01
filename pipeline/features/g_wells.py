# ---------------------------------------------------------------- Groundwater: what each of its two map views says
# "Level vs normal" (wlvl) asks how far each well is from its own normal level; "30-day trend" (wtr) asks whether
# groundwater is turning around. This file gives both their own paragraph, numbers and hover words, and writes the data
# of their bottom charts (site/js/dock/wlvl.js and wtr.js):
#   dock/wlvl.json          every ranked well, from farthest below its normal level to farthest above
#   dock/wtr.json           for each week of the past year, how many wells were rising, steady and falling, with the
#                           share that is usually rising on that date
#   dock/wells/<fips>.json  the county's featured well: a year of daily depths with the normal range for each date
# Nothing is downloaded. The wells are the map's (section 6), the year of daily depths is the hydrographs' (section 9c),
# and the earlier years are the 10-year record section 6 keeps in gw_history.csv.gz. Depths are feet below the ground,
# so a larger depth is less water; "ft" is feet above (+) or below (-) the well's usual level for the date (the middle one
# of its past years), as in section 6.
# Two words are kept apart, because a well can be many feet from its usual level and still in its normal range:
#   "usual"   the middle of the past years for the date: the zero line of the feet
#   "normal"  the map's class, which says how unusual the level is for that well. "Below normal" is said of a well only
#             when its class says so.
TREND_DAYS = 30             # the map's trend covers the 30 days up to a well's newest level
TREND_MIN_VALUES = 15       # ... and needs at least 15 daily levels in them
USUAL_MIN_YEARS = 5         # years needed to say what is usual for a date (the notebook's rule for "normal")
REGION_MIN_WELLS = 5        # a part of the state with fewer wells is not called worst or best
FAR_FT = 20                 # "20 feet or more below usual" in the numbers and the chart's title
TITLE_NAME = 52             # letters of a well's name that leave room for the rest of a chart's title (95 letters)
SWINGS_FT = 10              # a well this far from its usual level and still "Normal" gets a line that says why
END_DAYS = 3                # feet moved in 30 days: the average of the last 3 days against the average of the first 3
WELL_ORDER = sorted(WELLS, key=lambda w: (not is_num(w["ft"]), w["ft"] if is_num(w["ft"]) else 0, w["name"]))
WELLS_DATE = max((w["date"] for w in WELLS), default=None)


# ---------------------------------------------------------------- daily levels and trends
def read_well_history():
    """The 10-year record as it is on disk: section 6 has just refreshed it, or kept the last one when USGS was down."""
    path = cache_path("gw_history.csv.gz")
    if not os.path.exists(path):
        return {}
    try:
        hist = pd.read_csv(path, parse_dates=["time"])
    except (OSError, EOFError, ValueError) as e:      # half a file, from a run that was stopped while it wrote it
        os.remove(path)                               # section 6 downloads it again at the next run
        log(f"NOTE  The saved well history cannot be read ({str(e)[:80]}); the next run downloads it again.")
        return {}
    return {sid: h.set_index("time")["value"].sort_index() for sid, h in hist.groupby("site_id")}


def trend_threshold(past):
    """Feet a well must move in 30 days to count as rising or falling: the rule inside fetch_groundwater (section 6),
    a quarter of the well's typical 30-day movement and at least 0.10 ft."""
    if past is None or len(past) <= 120:
        return 0.10
    moves = past.resample("D").mean().interpolate(limit=10).diff(30).abs().dropna().iloc[::30]
    return max(0.10, 0.25 * float(moves.median())) if len(moves) >= 6 else 0.10


def trend_changes(days, ends):
    """Feet a well rose (+) or fell (-) in the 30 days up to its newest level on or before each day of `ends`: what the
    map would have shown that day. days: one depth per day, NaN where missing; ends: positions in it. NaN when the
    newest level is more than 30 days old or the 30 days hold fewer than 15 levels. The slope is the notebook's
    theil_sen (the median of all pairwise slopes), worked out for many days at once."""
    days, ends = np.asarray(days, float), np.asarray(ends)
    newest = np.maximum.accumulate(np.where(np.isnan(days), -1, np.arange(len(days))))[ends]
    known = (newest >= TREND_DAYS - 1) & (ends - newest <= TREND_DAYS)
    out = np.full(len(ends), np.nan)
    windows = days[newest[known][:, None] + np.arange(1 - TREND_DAYS, 1)]
    enough = (~np.isnan(windows)).sum(axis=1) >= TREND_MIN_VALUES
    i, j = np.triu_indices(TREND_DAYS, 1)
    where = np.flatnonzero(known)[enough]
    if len(where):
        out[where] = -TREND_DAYS * np.nanmedian((windows[enough][:, j] - windows[enough][:, i]) / (j - i), axis=1)
    return out


def trend_class(change, threshold):
    if not is_num(change) or np.isnan(change):
        return None
    return "Rising" if change >= threshold else "Falling" if change <= -threshold else "Steady"


def thirty_days(levels, first, end, trend, threshold):
    """What a well did in the 30 days up to position `end` of its daily levels (first: the date of position 0).
    trend: the map's class, from the slope of all 30 days. The feet are measured instead: the average of the last 3 days
    against that of the first 3 ("start" and "stop", depths). Where the water jumps, slope and feet differ a lot: in
    December 2026 the Rogersville well had a falling trend of 8.9 ft and ended 5.4 ft higher. "change" is rounded here,
    once, so that the charts and the cards print the same feet; it is None when either end has no levels. "mixed": the
    water did not end where the trend says (higher when rising, lower when falling, within the well's threshold when
    steady)."""
    ends = levels[end + 1 - TREND_DAYS:end + 1 - TREND_DAYS + END_DAYS], levels[end + 1 - END_DAYS:end + 1]
    step = {"from": (first + dt.timedelta(days=end + 1 - TREND_DAYS)).isoformat(), "to": (first + dt.timedelta(days=end)).isoformat(),
            "trend": trend, "change": None, "mixed": False, "start": None, "stop": None}
    if all((~np.isnan(days)).any() for days in ends):
        start, stop = (float(np.nanmean(days)) for days in ends)
        change = round(start - stop, 1) or 0.0                    # (or 0.0: never "-0.0")
        as_said = {"Rising": change > 0, "Falling": change < 0, "Steady": abs(start - stop) < threshold}[trend]
        step.update(change=change, mixed=not as_said, start=round(start, 2), stop=round(stop, 2))
    return step


WELL_HISTORY = read_well_history()


def well_facts():
    """site_id -> what the views say about each well beyond section 6: its year of daily depths, how deep the water is
    now, how deep it was a year ago, and what it did in each of the last three times 30 days ("steps", oldest first,
    None where the levels are too few). The newest step has the map's own class. When the hydrographs could not be
    refreshed today, the newest days are missing: "levels_to" then says where the levels end."""
    facts = {}
    for w in WELLS:
        daily = (HYDRO_FILES.get(f"hydro/{w['site_no']}.json") or {}).get("daily")
        if not daily:
            continue
        past, year, first = WELL_HISTORY.get(w["site_id"]), np.array(daily["values"], float), to_date(daily["start"])
        last = (to_date(w["date"]) - first).days
        known = np.flatnonzero(~np.isnan(year[:last + 1])) if last >= 0 else []
        if not len(known):
            continue
        if last >= len(year):
            year = np.append(year, np.full(last + 1 - len(year), np.nan))
        threshold, week, first_week = trend_threshold(past), year[max(0, last - 6):last + 1], year[:7]
        ends = [end for end in (last - 2 * TREND_DAYS, last - TREND_DAYS, last) if end >= TREND_DAYS - 1]
        trends = [trend_class(change, threshold) for change in trend_changes(year, ends)]
        if not WELL_HISTORY:        # without the 10-year record the thresholds, and so the earlier classes, are unknown
            trends = [None] * len(ends)
        if ends:
            trends[-1] = w["trend"]
        facts[w["site_id"]] = {
            "daily": daily, "levels": year, "last": last, "threshold": threshold, "past": past,
            "steps": [thirty_days(year, first, end, trend, threshold) if trend else None for end, trend in zip(ends, trends)],
            "levels_to": (first + dt.timedelta(days=int(known[-1]))).isoformat() if known[-1] < last else None,
            "now": float(np.nanmean(week)) if known[-1] == last else None,
            "year_ago": float(np.nanmean(first_week)) if last >= 355 and (~np.isnan(first_week)).sum() >= 3 else None}
    return facts


WELL_FACTS = well_facts()


def fact(w, name):
    return (WELL_FACTS.get(w["site_id"]) or {}).get(name)


def last_30_days(w, back=0):
    """The well's step (thirty_days) for the last 30 days, or the 30 days before with back=1; None without one. A well
    whose daily levels are missing keeps the map's class, without feet."""
    steps = fact(w, "steps") or []
    if len(steps) > back:
        return steps[-1 - back]
    return {"trend": w["trend"], "change": None, "mixed": False} if w["trend"] and not back else None


def trend_weeks():
    """How many wells were rising, steady and falling on each week of the past year, by the map's own rule, and the
    percent of wells usually rising on that date (the middle one of the past years). The last week is the map's. No weeks
    without the 10-year record (the thresholds are unknown) or when the daily levels end a week or more before the map's."""
    history_end = max((f["past"].index.max() for f in WELL_FACTS.values() if f["past"] is not None), default=None)
    levels_end = max((f["levels_to"] or w["date"] for w in WELLS if (f := WELL_FACTS.get(w["site_id"]))), default=None)
    if history_end is None or (to_date(WELLS_DATE) - to_date(levels_end)).days >= 7:
        return {"weeks": [], "rising": [], "steady": [], "falling": [], "usual_rising": []}
    end, start = to_date(WELLS_DATE), min(to_date(f["daily"]["start"]) for f in WELL_FACTS.values())
    weeks = [end - dt.timedelta(days=7 * k) for k in range(53) if end - dt.timedelta(days=7 * k + TREND_DAYS - 1) >= start][::-1]
    at_week = {name: [0] * len(weeks) for name in ("Rising", "Steady", "Falling")}
    past_rising, past_judged = np.zeros((GW_HISTORY_YEARS, len(weeks))), np.zeros((GW_HISTORY_YEARS, len(weeks)))
    for f in WELL_FACTS.values():
        first, last = to_date(f["daily"]["start"]), len(f["levels"]) - 1
        for n, change in enumerate(trend_changes(f["levels"], [min(last, (w - first).days) for w in weeks])):
            name = trend_class(change, f["threshold"])
            if name:
                at_week[name][n] += 1
        if f["past"] is None:
            continue
        past = f["past"].resample("D").mean()
        for back in range(GW_HISTORY_YEARS):
            days = [pd.Timestamp(w) - pd.DateOffset(years=back + 1) for w in weeks]
            spots = np.array([(d - past.index[0]).days if d <= history_end else -1 for d in days])
            inside = np.flatnonzero((spots >= 0) & (spots < len(past)))
            if len(inside):
                changes = trend_changes(past.values, spots[inside])
                past_judged[back, inside] += ~np.isnan(changes)
                past_rising[back, inside] += np.nan_to_num(changes, nan=-np.inf) >= f["threshold"]
    usual = []
    for n in range(len(weeks)):
        full = past_judged[:, n] >= len(WELL_FACTS) / 2      # a year with levels for half of the wells or more
        usual.append(round(100 * float(np.median(past_rising[full, n] / past_judged[full, n]))) if full.sum() >= USUAL_MIN_YEARS else None)
    today = [w["trend"] for w in WELLS]
    computed = {name: at_week[name][-1] for name in at_week}
    shown = {name: today.count(name) for name in at_week}
    if computed != shown:       # daily values here are rounded to 0.01 ft: a well at its threshold can fall either way
        log(f"Well trends: the last week was computed as {computed}; the map's {shown} are used.")
    for name in at_week:
        at_week[name][-1] = shown[name]
    return {"weeks": [w.isoformat() for w in weeks], "rising": at_week["Rising"], "steady": at_week["Steady"],
            "falling": at_week["Falling"], "usual_rising": usual}


TREND_WEEKS = trend_weeks()


# ---------------------------------------------------------------- the charts' files
def wells_near(place, wanted, count=1):
    """[(miles from the middle of the county, well)] of the nearest wells for which wanted(well) is true."""
    near = [(miles_between(place["cx"], place["cy"], w["lon"], w["lat"]), w) for w in WELLS if w["lon"] is not None and wanted(w)]
    return sorted(near, key=lambda pair: pair[0])[:count]


def county_wells(place):
    """The county's wells in the order of the map's classes, much below normal first; in a class, the lowest in feet first."""
    order = [name for _, name in SITE_CLASSES]
    return sorted(WELLS_BY_FIPS.get(place["fips"], []),
                  key=lambda w: (order.index(percentile_class(w["pctl"])), w["ft"] if is_num(w["ft"]) else 0, w["name"]))


def featured_well(place):
    """The well a county's charts follow: its first (county_wells) with a year of daily levels, else its first."""
    wells = county_wells(place)
    return next((w for w in wells if w["site_id"] in WELL_FACTS), wells[0] if wells else None)


FEATURED = {c["fips"]: featured_well(c) for c in COUNTIES}


def well_named(w):
    """'West Plains well', 'Norwood Well'. (The notebook's well_title would take 'Cardwell' for a name with 'well' in it.)"""
    return w["name"] if re.search(r"\bwell\b", w["name"], re.I) else f"{w['name']} well"


def range_end(w):
    """'low' or 'high' for a well in its normal class whose level lies past that end of the drawn normal range: the map
    ranks the 7-day average among the past years, and with about 10 years a rank and a drawn line can differ a little."""
    f = WELL_FACTS.get(w["site_id"])
    if not f or f["now"] is None or percentile_class(w["pctl"]) != "Normal":
        return None
    shallow, deep = (f["daily"][p][f["last"]] if f["last"] < len(f["daily"][p]) else None for p in ("p25", "p75"))
    return None if shallow is None or deep is None else "low" if f["now"] > deep else "high" if f["now"] < shallow else None


def county_file(place):
    wells, w = county_wells(place), FEATURED[place["fips"]]
    if w is None or w["site_id"] not in WELL_FACTS:
        near = wells_near(place, lambda n: is_num(n["ft"]))
        return {"wells": len(wells), "well": None, "nearest": near[0][1]["site_no"] if near else None}
    f = WELL_FACTS[w["site_id"]]
    return {"wells": len(wells), "nearest": None,
            "well": {"site_no": w["site_no"], "name": report_trimmed(well_named(w), TITLE_NAME), "date": w["date"], "ft": w["ft"],
                     "level": percentile_class(w["pctl"]), "range_end": range_end(w), "levels_to": f["levels_to"],
                     "threshold": round(f["threshold"], 2) if WELL_HISTORY else None, "steps": [s for s in f["steps"] if s]},
            **{key: f["daily"][key] for key in ("start", "values", "p25", "p50", "p75")}}


# The middle well's feet, rounded once: half of the wells are lower, half higher.
_ranked = [w["ft"] for w in WELLS if is_num(w["ft"])]
MIDDLE_FT = round(float(np.median(_ranked)), 1) if _ranked else None
add_file("dock/wlvl.json", {"date": WELLS_DATE, "unranked": len(WELLS) - len(_ranked), "middle": MIDDLE_FT, "wells": [
    {"site_no": w["site_no"], "name": w["name"], "county": BY_FIPS[w["fips"]]["county_name"], "fips": w["fips"], "ft": w["ft"],
     "level": percentile_class(w["pctl"])} for w in WELL_ORDER if is_num(w["ft"])]})
add_file("dock/wtr.json", TREND_WEEKS)
for _c in COUNTIES:
    add_file(f"dock/wells/{_c['fips']}.json", county_file(_c))


# ---------------------------------------------------------------- words shared by both views
def feet(v, noun=" ft"):
    """3.44 -> '3.4 ft', 121.4 -> '121 ft': tenths only where they matter. (Halves go up, as in the charts' own words.)"""
    return f"{int(abs(v) + 0.5)}{noun}" if abs(v) >= 99.5 else f"{abs(v):.1f}{noun}"


def vs_usual(ft, noun=" ft"):
    return "at its usual level" if abs(ft) < 0.05 else f"{feet(ft, noun)} {'below' if ft < 0 else 'above'} usual"


def level_words(w, noun=" ft"):
    """'10.3 ft below normal' or 'in its normal range': a well is only called below normal when the map's class is."""
    name = percentile_class(w["pctl"])
    if name == "Not ranked":
        return "too short a record to compare"
    if name == "Normal":
        return "in its normal range"
    return f"{feet(w['ft'], noun)} {'below' if w['ft'] < 0 else 'above'} normal" if abs(w["ft"]) >= 0.05 else name.lower()


def capital(text):
    return text[0].upper() + text[1:]


def level_cell(w):
    """['Much below normal', '10.3 ft lower']: the map's class first, because feet alone do not say how unusual a level is."""
    if not is_num(w["ft"]):
        return ["Record too short"]
    return [percentile_class(w["pctl"])] + ([f"{feet(w['ft'])} {'lower' if w['ft'] < 0 else 'higher'}"] if abs(w["ft"]) >= 0.05 else [])


def has_feet(step):
    """Whether a step's feet can be said with its class: rose and up, fell and down."""
    return step["trend"] != "Steady" and step["change"] is not None and not step["mixed"]


def trend_cell(step):
    """'↑ Up 0.9 ft', '↓ Down 7.1 ft' or 'Steady', in the map's three classes; '↑ Rising' where the feet cannot be said."""
    if step is None:
        return "Not enough data"
    arrow = {"Rising": "↑ ", "Falling": "↓ ", "Steady": ""}[step["trend"]]
    return arrow + (f"{'Up' if step['change'] > 0 else 'Down'} {feet(step['change'])}" if has_feet(step) else step["trend"])


def well_and_county(w):
    return f"{w['name']}, {BY_FIPS[w['fips']]['county_name']}"


def n_wells(n, words=""):
    return f"{n} {'well' if n == 1 else 'wells'}{words}"


def region_counts(wells, test):
    """[(share, wells passing the test, wells, region)] for each part of the state with enough wells, highest first."""
    groups = {}
    for w in wells:
        groups.setdefault(region_name([w["fips"]]), []).append(bool(test(w)))
    return sorted(((sum(g) / len(g), sum(g), len(g), name) for name, g in groups.items() if len(g) >= REGION_MIN_WELLS),
                  key=lambda r: (-r[0], -r[1]))


def is_level(w, *names):
    return is_num(w["pctl"]) and percentile_class(w["pctl"]) in names


def well_table(head, rows):
    """A county's wells: the name wraps, the two values do not. rows: [(name, value, [line, ...], red)]."""
    th = f'text-align:left;font-size:12px;color:{INK2};font-weight:600;border-bottom:1px solid #CBD3DA;padding:3px 6px 3px 0;white-space:nowrap'
    td = f'padding:4px 6px 4px 0;border-bottom:1px solid {LINE};vertical-align:top'
    body = "".join(f'<tr><td style="{td}">{esc(name)}</td><td style="{td};white-space:nowrap">{esc(value)}</td>'
                   f'<td style="{td};white-space:nowrap{";color:" + RED + ";font-weight:600" if red else ""}">{"<br>".join(esc(l) for l in lines)}</td></tr>'
                   for name, value, lines, red in rows)
    heads = "".join(f'<th style="{th}">{esc(h)}</th>' for h in head)
    return f'<table style="border-collapse:collapse;width:100%;font-size:12.5px;color:{INK}"><tr>{heads}</tr>{body}</table>'


def no_well_html(place, wanted, value, note=lambda wells: ""):
    """A county without a well: the three nearest wells, with what the view shows about each, and a line under them."""
    head = head_html(f"Wells in {place['county_name']}")
    if not WELLS:
        return panel_html(head, empty_html("Groundwater levels are not available. See Sources."))
    near = wells_near(place, wanted, 3)
    rows, below = [(f"{well_and_county(w)} ({miles:.0f} miles)", value(w), False) for miles, w in near], note([w for _, w in near])
    return panel_html(head, empty_html(f"No monitoring well in {place['county_name']}."),
                      group_html("Nearest wells, from the county's middle") + rows_html(rows) if rows else "", small_html(below) if below else "")


# ---------------------------------------------------------------- Level vs normal
def level_take(place):
    ranked = [w for w in WELLS if is_num(w["ft"])]
    if not ranked:
        return "Groundwater levels are not available today. See Sources."
    if place is not None:
        return county_level_take(place)
    regions = []
    worst = region_counts(ranked, lambda w: is_level(w, "Much below normal"))
    if worst and worst[0][1]:
        _, n, total, region = worst[0]
        regions.append(f"lowest in {region} ({n} of {n_wells(total)} much below normal)")
    best = region_counts(ranked, lambda w: is_level(w, "Above normal", "Much above normal"))
    if best and best[0][1] and best[0][3] != (worst[0][3] if worst else None):
        _, n, total, region = best[0]
        regions.append(f"highest in {region} ({n} of {n_wells(total)} above normal)")
    parts, then = [f"Levels are {' and '.join(regions)}."] if regions else [], middle_level(-13)
    if is_num(then) and abs(MIDDLE_FT - then) >= 0.3:
        parts.append(f"The middle well {'gained' if MIDDLE_FT > then else 'lost'} {feet(MIDDLE_FT - then, ' feet')} against usual in 12 weeks.")
    return " ".join(parts) or f"{n_wells(len(ranked))} can be compared with normal today."


def middle_level(week):
    """The middle well's feet above or below usual in one of the weeks of section 6 (-1 = this week, -13 = 12 weeks ago)."""
    values = [v[week] for v in GW_WEEKLY.values() if len(v) >= abs(week) and is_num(v[week])]
    return round(float(np.median(values)), 1) if values else None


# What each of the map's classes means, in plain words (percentile_class).
AMONG_PAST = {"Much below normal": "among the lowest 10% of its past levels", "Below normal": "among the lowest 25% of its past levels",
              "Normal": "in the middle half of its past levels", "Above normal": "among the highest 25% of its past levels",
              "Much above normal": "among the highest 10% of its past levels"}


def nearest_well_take(place, wanted, sentence):
    """The paragraph of a county without a well: the nearest one that has what the view shows, and sentence(well) about it."""
    near = wells_near(place, wanted)
    if not near:
        return "The county has no monitoring well."
    miles, n = near[0]
    return (f"The nearest well to the middle of the county is {n['name']} in {BY_FIPS[n['fips']]['county_name']}, about "
            f"{miles:.0f} miles away. {sentence(n)}")


def levels_end(w):
    """' Its daily levels here end Dec 25.' on a day when the hydrographs could not be refreshed, else ''."""
    return f" Its daily levels here end {day_text(fact(w, 'levels_to'))}." if fact(w, "levels_to") else ""


def county_level_take(place):
    w, wells = FEATURED[place["fips"]], county_wells(place)
    if w is None:
        return nearest_well_take(place, lambda n: is_num(n["ft"]), lambda n: f"It is {level_words(n, ' feet')} for the date.")
    name, now, level = well_named(w), fact(w, "now"), percentile_class(w["pctl"])
    if now is None:
        text = f"is {level_words(w, ' feet')} for the date" if is_num(w["ft"]) else "has no daily levels to describe today"
        return f"The {name} {text}.{levels_end(w)}"
    parts = [f"In the {name}, water averaged {feet(now, ' feet')} below the ground over the last 7 days."]
    if not is_num(w["ft"]):
        return " ".join(parts + ["Its record is too short to say what is normal."])
    text = (f"at the {range_end(w)} end of its normal range" if range_end(w) else AMONG_PAST[level]) + " for the date"
    change = None if fact(w, "year_ago") is None else fact(w, "year_ago") - now         # feet higher than a year ago
    if change is not None and abs(change) >= 0.05:
        against = (w["pctl"] < 25 and change > 0) or (w["pctl"] > 75 and change < 0)
        text += f"{', but' if against else ' and'} {feet(change, ' feet')} {'higher' if change > 0 else 'lower'} than a year ago"
    parts.append(f"That is {text}.")
    lowest = min((x for x in wells if is_num(x["ft"])), key=lambda x: x["ft"])
    if lowest["ft"] < w["ft"]:      # a well in a milder class can be farther down in feet, because it always moves more
        parts.append(f"{lowest['name']} is farther below in feet ({feet(lowest['ft'], '')}), but it swings more from year to year.")
    return " ".join(parts)


def level_numbers(place):
    if place is not None:
        return county_level_numbers(place)
    head, ranked = head_html("Well levels across Missouri"), [w for w in WELL_ORDER if is_num(w["ft"])]
    if not ranked:
        return panel_html(head, empty_html("Groundwater levels are not available. See Sources."))
    # shares of all wells, "Not ranked" included: the page shows them in the legend, class by class
    shares = [(c, name, 100 * sum(1 for w in WELLS if percentile_class(w["pctl"]) == name) / len(WELLS)) for c, name in SITE_CLASSES]
    rows = [("Wells with a normal to compare with", f"{len(ranked)} of {len(WELLS)}", False),
            ("The middle well", capital(vs_usual(MIDDLE_FT)), False),
            (f"{FAR_FT} ft or more below usual", n_wells(sum(1 for w in ranked if w["ft"] <= -FAR_FT)), False),
            ("Counties with no monitoring well", str(sum(1 for c in COUNTIES if c["fips"] not in WELLS_BY_FIPS)), False)]
    lowest, highest = [w for w in ranked[:5] if w["ft"] < 0], [w for w in ranked[::-1][:3] if w["ft"] > 0]
    normal = [w["name"] for w in lowest + highest if is_level(w, "Normal")]
    note = small_html(f"In the normal range all the same: {', '.join(normal)}. Some wells swing by many feet in most years.") if normal else ""
    return panel_html(head, bar_html([s for s in shares if s[2] >= 0.05]), rows_html(rows),
                      group_html("Farthest below usual") + rows_html([(well_and_county(w), feet(w["ft"]), False) for w in lowest]) if lowest else "",
                      group_html("Farthest above usual") + rows_html([(well_and_county(w), feet(w["ft"]), False) for w in highest]) if highest else "",
                      note)


def county_level_numbers(place):
    wells = county_wells(place)
    if not wells:
        return no_well_html(place, lambda w: is_num(w["ft"]), lambda w: capital(level_words(w)))
    rows = [(w["name"], feet(fact(w, "now")) if is_num(fact(w, "now")) else NA, level_cell(w),
             is_level(w, "Much below normal")) for w in wells]
    rule = small_html("Depth: average of the last 7 days." + (" Red: driest 10% for the date." if any(r[3] for r in rows) else ""))
    if any(is_level(w, "Normal") and abs(w["ft"]) >= SWINGS_FT for w in wells):
        rule += small_html("Some wells swing by many feet in most years, so a large gap can still be in the normal range.")
    return panel_html(head_html(f"Wells in {place['county_name']} ({len(wells)}), to {day_text(max(w['date'] for w in wells))}"),
                      well_table(("Well", "Depth to water", "Against normal"), rows), rule)


def level_hover(place):
    if not WELLS:
        return []
    wells = county_wells(place)
    if not wells:
        near = wells_near(place, lambda w: is_num(w["ft"]))
        return ["No monitoring well in this county"] + [f"Nearest: {w['name']}, {level_words(w)}" for _, w in near]
    w, count = FEATURED[place["fips"]], len(wells)
    words = level_words(w) + (f", {vs_usual(w['ft'])}" if is_level(w, "Normal") else "")
    if count == 1:
        return [f"{well_named(w)}: {words}"]
    below = [x for x in wells if is_level(x, "Below normal", "Much below normal")]
    return [f"{len(below)} of {count} wells below normal",
            f"{'Most unusually low' if w in below else 'Lowest for the date'}: {well_named(w)}, {words}"]


# ---------------------------------------------------------------- 30-day trend
def trend_counts(wells):
    """(rising, falling, steady) wells."""
    names = [w["trend"] for w in wells]
    return names.count("Rising"), names.count("Falling"), names.count("Steady")


def trend_take(place):
    judged = [w for w in WELLS if w["trend"]]
    if not judged:
        return "Groundwater trends are not available today. See Sources."
    if place is not None:
        return county_trend_take(place)
    parts, usual = [], (TREND_WEEKS["usual_rising"] or [None])[-1]
    rising = round(100 * trend_counts(judged)[0] / len(judged))
    if usual is not None:
        more = "More" if rising - usual >= 3 else "Fewer" if usual - rising >= 3 else "About as many"
        parts.append(f"{more} wells are rising {'as' if more.startswith('About') else 'than'} usual for {part_of_month(WELLS_DATE)}: "
                     f"{rising}% of wells, against {usual}% in a typical year.")
    up = region_counts(judged, lambda w: w["trend"] == "Rising")
    down = region_counts(judged, lambda w: w["trend"] == "Falling")
    if up and up[0][1]:
        parts.append(f"Wells are rising most widely in {up[0][3]} ({up[0][1]} of {up[0][2]})"
                     + (f" and falling most widely in {down[0][3]} ({down[0][1]} of {down[0][2]})"
                        if down and down[0][1] and down[0][3] != up[0][3] else "") + ".")
    return " ".join(parts) or f"{n_wells(len(judged))} have enough levels to judge."


def county_trend_take(place):
    w, wells = FEATURED[place["fips"]], county_wells(place)
    if w is None:
        return nearest_well_take(place, lambda n: n["trend"], nearest_trend)
    name, now = well_named(w), last_30_days(w)
    if now is None:
        return f"The {name} has too few daily levels in the last 30 days to show a trend."
    if now["mixed"]:
        text = f"The 30-day trend of the {name} is {now['trend'].lower()}, but the water ended {ended(now)}."
    elif now["trend"] == "Steady" or has_feet(now):
        text = f"In the {name}, water {did(now)} in the last 30 days{the_30_days_before(now, last_30_days(w, 1))}."
    else:
        text = f"The {name} is {now['trend'].lower()}, by its levels of the last 30 days."
    parts = [text + levels_end(w)]
    if is_num(w["ft"]):
        still = (now["trend"] == "Rising" and w["pctl"] < 25) or (now["trend"] == "Falling" and w["pctl"] > 75)
        parts.append(f"It is {'still ' if still else ''}{level_words(w, ' feet')} for the date.")
    if len(wells) > 1 and not levels_end(w):        # three sentences at most; the card beside them lists the wells
        up, down, steady = trend_counts(wells)
        counts = [(n, name) for n, name in ((up, "rising"), (down, "falling"), (steady, "steady")) if n]
        if len(counts) == 1 and counts[0][0] == len(wells):
            parts.append(f"{'Both' if len(wells) == 2 else f'All {len(wells)}'} of the county's wells are {counts[0][1]}.")
        else:
            said = [f"{n} {'is' if n == 1 else 'are'} {name}" for n, name in counts]
            parts.append(f"Of the county's {len(wells)} wells, {', '.join(said[:-1])} and {said[-1]}." if len(said) > 1
                         else f"Of the county's {len(wells)} wells, {said[0]}." if said else "")
    return " ".join(p for p in parts if p)


def nearest_trend(w):
    """'It is up 0.2 feet in 30 days.', or both where the water did not end where its trend says."""
    step = last_30_days(w)
    if step["mixed"]:
        return f"Its 30-day trend is {step['trend'].lower()}, but the water ended {ended(step)}."
    return f"It is {in_30_days(w, ' feet')}."


def did(step):
    """'rose 0.4 feet', 'fell 12.4 feet' or 'held steady'."""
    return f"{'rose' if step['change'] > 0 else 'fell'} {feet(step['change'], ' feet')}" if has_feet(step) else "held steady"


def ended(step, noun=" feet"):
    """'0.4 feet lower than it began': said when the water did not end where its trend says."""
    return f"{feet(step['change'], noun)} {'higher' if step['change'] > 0 else 'lower'} than it began" if step["change"] else "where it began"


def the_30_days_before(now, before):
    """The end of the sentence about the last 30 days: what the well did in the 30 days before them."""
    if before is None:
        return ""
    if before["trend"] == now["trend"] and has_feet(before) == has_feet(now) and not before["mixed"]:
        return f" and {feet(before['change'], ' feet') + ' ' if has_feet(before) else ''}in the 30 days before"
    if has_feet(before):
        words = f"{before['trend'].lower()} {feet(before['change'], ' feet')}"
    else:
        words = f"a {before['trend'].lower()} trend" if before["mixed"] or before["trend"] != "Steady" else "holding steady"
    return f", after {words} in the 30 days before"


def trend_numbers(place):
    if place is not None:
        return county_trend_numbers(place)
    head, judged = head_html("Which way well levels are moving"), [w for w in WELLS if w["trend"]]
    if not judged:
        return panel_html(head, empty_html("Groundwater levels are not available. See Sources."))
    up, down, steady = trend_counts(judged)
    rising, falling = TREND_WEEKS["rising"][:-1], TREND_WEEKS["falling"][:-1]       # the weeks before this one
    usual = (TREND_WEEKS["usual_rising"] or [None])[-1]
    when = part_of_month(WELLS_DATE)
    rows = [("Rising over the last 30 days", f"↑ {up} of {len(judged)}", False), ("Falling", f"↓ {down}", False), ("Steady", str(steady), False),
            ("A week ago", f"↑ {rising[-1]} rising · ↓ {falling[-1]} falling" if rising else NA, False),
            (f"Usually rising in {when}", f"{usual}% of wells (now {round(100 * up / len(judged))}%)" if usual is not None else NA, False)]
    # by the measured feet; a well that did not end where its trend says is in neither list
    order = sorted((w for w in judged if has_feet(last_30_days(w))), key=lambda w: last_30_days(w)["change"])
    rose, fell = ([(well_and_county(w), trend_cell(last_30_days(w)), False) for w in wells if w["trend"] == name][:4]
                  for name, wells in (("Rising", order[::-1]), ("Falling", order)))
    return panel_html(head, rows_html(rows), group_html("Rose most in 30 days") + rows_html(rose) if rose else "",
                      group_html("Fell most in 30 days") + rows_html(fell) if fell else "")


def county_trend_numbers(place):
    wells = county_wells(place)
    if not wells:
        return no_well_html(place, lambda w: w["trend"], lambda w: trend_cell(last_30_days(w)), lambda near: feet_note([last_30_days(w) for w in near]))
    steps = [(last_30_days(w), last_30_days(w, 1)) for w in wells]
    rows = [(w["name"], trend_cell(now), [trend_cell(before) if WELL_HISTORY else NA], False) for w, (now, before) in zip(wells, steps)]
    note = feet_note([step for pair in steps for step in pair])
    return panel_html(head_html(f"Wells in {place['county_name']} ({len(wells)}), to {day_text(max(w['date'] for w in wells))}"),
                      well_table(("Well", "Last 30 days", "30 days before"), rows), small_html(note) if note else "")


def feet_note(steps):
    """The line under a card's 30-day changes: how their feet are measured, and why a rising or falling well has none."""
    moving = [step for step in steps if step and step["trend"] != "Steady"]
    why = ["the water did not end where its trend says"] * any(step["mixed"] for step in moving)
    why += ["daily levels are missing"] * any(step["change"] is None for step in moving)
    return " ".join(["Feet: average of the last 3 days against the first 3."] * any(has_feet(step) for step in moving)
                    + [f"No feet: {', or '.join(why)}."] * bool(why))


def in_30_days(w, noun=" ft"):
    """'up 4.9 ft in 30 days', 'steady over 30 days', 'falling trend, but ended 5.4 ft higher than it began' or, where levels
    are missing, 'rising over 30 days'."""
    step = last_30_days(w)
    if step is None:
        return "not enough data for a trend"
    if has_feet(step):
        return f"{'up' if step['change'] > 0 else 'down'} {feet(step['change'], noun)} in 30 days"
    return f"{step['trend'].lower()} trend, but ended {ended(step, noun)}" if step["mixed"] else f"{step['trend'].lower()} over 30 days"


def trend_hover(place):
    if not WELLS:
        return []
    wells = county_wells(place)
    if not wells:
        near = wells_near(place, lambda w: w["trend"])
        return ["No monitoring well in this county"] + [f"Nearest: {w['name']}, {in_30_days(w)}" for _, w in near]
    w = FEATURED[place["fips"]]
    line = f"{well_named(w)}: {in_30_days(w)}"
    if len(wells) == 1:
        return [line]
    up, down, steady = trend_counts(wells)
    return [f"{len(wells)} wells: " + ", ".join(f"{n} {name}" for n, name in ((up, "rising"), (down, "falling"), (steady, "steady")) if n), line]


# ---------------------------------------------------------------- hand both views their parts
_to = f", to {day_text(WELLS_DATE)}" if WELLS_DATE else ""
tailor_view("wlvl", take=level_take, numbers=level_numbers, hover=level_hover, hover_what=f"Well level vs normal for the date{_to}")
tailor_view("wtr", take=trend_take, numbers=trend_numbers, hover=trend_hover, hover_what=f"Well level, 30-day trend{_to}")
