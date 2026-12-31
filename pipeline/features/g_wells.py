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
# so a larger depth is less water; "ft" is feet above (+) or below (-) normal, as in section 6.
TREND_DAYS = 30             # the map's trend covers the 30 days up to a well's newest level
TREND_MIN_VALUES = 15       # ... and needs at least 15 daily levels in them
USUAL_MIN_YEARS = 5         # years needed to say what is usual for a date (the notebook's rule for "normal")
REGION_MIN_WELLS = 5        # a part of the state with fewer wells is not called worst or best
FAR_FT = 20                 # "20 feet or more below normal" in the numbers and the chart's title
SWINGS_FT = 10              # a well this far from its middle level and still "Normal" gets a line that says why
WELL_ORDER = sorted(WELLS, key=lambda w: (not is_num(w["ft"]), w["ft"] if is_num(w["ft"]) else 0, w["name"]))
WELLS_DATE = max((w["date"] for w in WELLS), default=None)


# ---------------------------------------------------------------- daily levels and trends
def read_well_history():
    """The 10-year record as it is on disk: section 6 has just refreshed it, or kept the last one when USGS was down."""
    path = cache_path("gw_history.csv.gz")
    if not os.path.exists(path):
        return {}
    hist = pd.read_csv(path, parse_dates=["time"])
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


def well_facts():
    """site_id -> what the views say about each well beyond section 6: its year of daily depths, how deep the water is
    now, the past years it is compared with, and its change over the last 30 days and the 30 days before."""
    history, facts = read_well_history(), {}
    for w in WELLS:
        daily = (HYDRO_FILES.get(f"hydro/{w['site_no']}.json") or {}).get("daily")
        if not daily:
            continue
        past, year = history.get(w["site_id"]), np.array(daily["values"], float)
        last = (to_date(w["date"]) - to_date(daily["start"])).days
        if last < 0:
            continue
        if last >= len(year):       # the hydrographs could not be refreshed today: the newest days are missing
            year = np.append(year, np.full(last + 1 - len(year), np.nan))
        week, first_week = year[max(0, last - 6):last + 1], year[:7]
        now = float(np.nanmean(week)) if (~np.isnan(week)).any() else None
        years = same_season(past, pd.Timestamp(w["date"])) if past is not None else None
        threshold = trend_threshold(past)
        change, before = trend_changes(year, [last, max(0, last - TREND_DAYS)])     # now, and 30 days earlier
        facts[w["site_id"]] = {
            "daily": daily, "levels": year, "last": last, "now": now, "threshold": threshold, "past": past,
            "year_ago": float(np.nanmean(first_week)) if last >= 355 and (~np.isnan(first_week)).sum() >= 3 else None,
            "years": len(years) if years is not None else 0,
            "years_higher": int((years.values < now).sum()) if years is not None and now is not None else 0,
            "years_lower": int((years.values > now).sum()) if years is not None and now is not None else 0,
            "change": None if np.isnan(change) else float(change), "before": None if np.isnan(before) else float(before)}
    return facts


WELL_FACTS = well_facts()


def fact(w, name):
    return (WELL_FACTS.get(w["site_id"]) or {}).get(name)


def trend_weeks():
    """How many wells were rising, steady and falling on each week of the past year, by the map's own rule, and the
    percent of wells usually rising on that date (the middle one of the past years). The last week is the map's."""
    history_end = max((f["past"].index.max() for f in WELL_FACTS.values() if f["past"] is not None), default=None)
    if history_end is None:         # without the 10-year record the wells' thresholds are unknown
        return {"weeks": [], "rising": [], "steady": [], "falling": [], "usual_rising": []}
    start = min(to_date(f["daily"]["start"]) for f in WELL_FACTS.values())
    end = to_date(WELLS_DATE)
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
def miles_between(lon1, lat1, lon2, lat2):
    x = (lon2 - lon1) * np.cos(np.radians((lat1 + lat2) / 2))
    return float(np.hypot(x, lat2 - lat1)) * 69.0


def wells_near(place, wanted, count=1):
    """[(miles from the middle of the county, well)] of the nearest wells for which wanted(well) is true."""
    near = [(miles_between(place["cx"], place["cy"], w["lon"], w["lat"]), w) for w in WELLS if w["lon"] is not None and wanted(w)]
    return sorted(near, key=lambda pair: pair[0])[:count]


def county_wells(place):
    """The county's wells, lowest for the date first; the farthest below normal first among equals."""
    return sorted(WELLS_BY_FIPS.get(place["fips"], []),
                  key=lambda w: (w["pctl"] if is_num(w["pctl"]) else 999, w["ft"] if is_num(w["ft"]) else 0, w["name"]))


def featured_well(place):
    """The well a county's charts follow: the notebook's featured_site, with the farthest below normal first among
    equals; a well too new to be ranked only when the county has no other."""
    wells = county_wells(place)
    return featured_site(wells, GW_WEEKLY, "pctl") or next((w for w in wells if w["site_id"] in WELL_FACTS), None)


FEATURED = {c["fips"]: featured_well(c) for c in COUNTIES}


def trend_steps(f):
    """The last 90 days of a well in three steps of 30 days, oldest first: the change over each and the ends of its trend
    line (depths). The last step is the map's trend. A step without enough levels is left out."""
    values, first, steps = f["levels"], to_date(f["daily"]["start"]), []
    for end in (f["last"] - 2 * TREND_DAYS, f["last"] - TREND_DAYS, f["last"]):
        if end < TREND_DAYS - 1:
            continue
        change = float(trend_changes(values, [end])[0])
        if np.isnan(change):
            continue
        x = np.arange(end + 1 - TREND_DAYS, end + 1)
        slope = -change / TREND_DAYS                                            # depth per day
        level = float(np.nanmedian(values[x] - slope * (x - x[0])))             # the line's depth on its first day
        steps.append({"from": (first + dt.timedelta(days=int(x[0]))).isoformat(), "to": (first + dt.timedelta(days=int(end))).isoformat(),
                      "change": round(change, 2), "trend": trend_class(change, f["threshold"]),
                      "line": [round(level, 2), round(level + slope * (TREND_DAYS - 1), 2)]})
    return steps


def county_file(place):
    wells, w = county_wells(place), FEATURED[place["fips"]]
    if w is None or w["site_id"] not in WELL_FACTS:
        near = wells_near(place, lambda n: is_num(n["ft"]))
        return {"wells": len(wells), "well": None, "nearest": near[0][1]["site_no"] if near else None}
    f = WELL_FACTS[w["site_id"]]
    return {"wells": len(wells), "nearest": None,
            "well": {"site_no": w["site_no"], "name": well_title(w["name"]), "date": w["date"], "ft": w["ft"],
                     "level": percentile_class(w["pctl"]), "trend": w["trend"], "threshold": round(f["threshold"], 2),
                     "steps": trend_steps(f)},
            **{key: f["daily"][key] for key in ("start", "values", "p25", "p50", "p75")}}


add_file("dock/wlvl.json", {"date": WELLS_DATE, "unranked": sum(1 for w in WELLS if not is_num(w["ft"])), "wells": [
    {"site_no": w["site_no"], "name": w["name"], "county": BY_FIPS[w["fips"]]["county_name"], "fips": w["fips"], "ft": w["ft"],
     "level": percentile_class(w["pctl"])} for w in WELL_ORDER if is_num(w["ft"])]})
add_file("dock/wtr.json", TREND_WEEKS)
for _c in COUNTIES:
    add_file(f"dock/wells/{_c['fips']}.json", county_file(_c))


# ---------------------------------------------------------------- words shared by both views
def feet(v, noun=" ft"):
    """3.44 -> '3.4 ft', 121.4 -> '121 ft': tenths only where they matter."""
    return f"{abs(v):.0f}{noun}" if abs(v) >= 99.5 else f"{abs(v):.1f}{noun}"


def vs_normal(ft, noun=" ft"):
    if not is_num(ft):
        return "too short a record to compare"
    return "at normal" if abs(ft) < 0.05 else f"{feet(ft, noun)} {'below' if ft < 0 else 'above'} normal"


def capital(text):
    return text[0].upper() + text[1:]


def level_cell(w):
    """['Much below normal', '10.3 ft lower']: the map's class first, because feet alone do not say how unusual a level is."""
    if not is_num(w["ft"]):
        return ["Record too short"]
    return [percentile_class(w["pctl"])] + ([f"{feet(w['ft'])} {'lower' if w['ft'] < 0 else 'higher'}"] if abs(w["ft"]) >= 0.05 else [])


def moved(change):
    return "no change" if abs(change) < 0.05 else f"{'up' if change > 0 else 'down'} {feet(change)}"


def trend_cell(change, threshold, shown=None):
    """'↑ Up 0.9 ft', '↓ Down 7.1 ft' or 'Steady', in the map's three classes. shown: the map's own class, said alone
    when the daily levels behind it are missing."""
    name = trend_class(change, threshold)
    if name is None and shown:
        return {"Rising": "↑ ", "Falling": "↓ "}.get(shown, "") + shown
    if name in (None, "Steady"):
        return name or "Not enough data"
    return f"{'↑' if name == 'Rising' else '↓'} {capital(moved(change))}"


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


def no_well_html(place, wanted, value):
    """A county without a well: the three nearest wells, with what the view shows about each."""
    head = head_html(f"Wells in {place['county_name']}")
    if not WELLS:
        return panel_html(head, empty_html("Groundwater levels are not available. See Sources."))
    near = [(f"{well_and_county(w)} ({miles:.0f} miles)", value(w), False) for miles, w in wells_near(place, wanted, 3)]
    return panel_html(head, empty_html(f"No monitoring well in {place['county_name']}."),
                      group_html("Nearest wells, from the county's middle") + rows_html(near) if near else "")


# ---------------------------------------------------------------- Level vs normal
def level_take(place):
    ranked = [w for w in WELLS if is_num(w["ft"])]
    if not ranked:
        return "Groundwater levels are not available today. See Sources."
    if place is not None:
        return county_level_take(place)
    parts = []
    worst = region_counts(ranked, lambda w: is_level(w, "Much below normal"))
    if worst and worst[0][1]:
        _, n, total, region = worst[0]
        parts.append(f"Levels are lowest in {region}, where {n} of {n_wells(total)} {'is' if n == 1 else 'are'} much below normal.")
    best = region_counts(ranked, lambda w: is_level(w, "Above normal", "Much above normal"))
    if best and best[0][1] and best[0][3] != (worst[0][3] if worst else None):
        _, n, total, region = best[0]
        parts.append(f"They are highest in {region}, where {n} of {total} {'is' if n == 1 else 'are'} above normal.")
    now, then = float(np.median([w["ft"] for w in ranked])), middle_level(-13)
    if is_num(then) and abs(now - then) >= 0.3:
        parts.append(f"The middle well is now {vs_normal(now, ' feet')}; 12 weeks ago it was {vs_normal(then, ' feet')}.")
    return " ".join(parts) or f"{n_wells(len(ranked))} can be compared with normal today."


def middle_level(week):
    """The middle well's feet above or below normal in one of the weeks of section 6 (-1 = this week, -13 = 12 weeks ago)."""
    values = [v[week] for v in GW_WEEKLY.values() if len(v) >= abs(week) and is_num(v[week])]
    return float(np.median(values)) if values else None


def county_level_take(place):
    w, wells = FEATURED[place["fips"]], county_wells(place)
    if w is None:
        near = wells_near(place, lambda n: is_num(n["ft"]))
        miles, n = near[0]
        return (f"The nearest well to the middle of the county is {n['name']} in {BY_FIPS[n['fips']]['county_name']}, about "
                f"{miles:.0f} miles away. Its level is {vs_normal(n['ft'], ' feet')} for the date.")
    name, now, ft = well_title(w["name"]), fact(w, "now"), w["ft"]
    if now is None:
        return f"The {name} is {vs_normal(ft, ' feet')} for the date." if is_num(ft) else f"The {name} has no daily levels to describe today."
    parts = [f"In the {name}, water stands {feet(now, ' feet')} below the ground."]
    years, lower = fact(w, "years"), ft is not None and ft < 0
    if is_num(ft) and years:
        count = fact(w, "years_higher") if lower else fact(w, "years_lower")
        text = (f"That is {'lower' if lower else 'higher'} than at this time of year in "
                f"{f'all {years}' if count == years else f'{count} of the {years}'} past years it is compared with")
        ago = fact(w, "year_ago")
        if ago is not None and abs(ago - now) >= 0.1:
            higher = now < ago
            text += f"{', but' if higher == lower else ', and'} {feet(ago - now, ' feet')} {'higher' if higher else 'lower'} than a year ago"
        parts.append(text + ".")
    else:
        parts.append(f"It is {vs_normal(ft, ' feet')} for the date." if is_num(ft) else "Its record is too short to say what is normal.")
    return " ".join(parts)


def level_numbers(place):
    if place is not None:
        return county_level_numbers(place)
    head, ranked = head_html("Well levels across Missouri"), [w for w in WELL_ORDER if is_num(w["ft"])]
    if not ranked:
        return panel_html(head, empty_html("Groundwater levels are not available. See Sources."))
    # shares of all wells, "Not ranked" included: the page shows them in the legend, class by class
    shares = [(c, name, 100 * sum(1 for w in WELLS if percentile_class(w["pctl"]) == name) / len(WELLS)) for c, name in SITE_CLASSES]
    middle = float(np.median([w["ft"] for w in ranked]))
    rows = [("Wells with a normal to compare with", f"{len(ranked)} of {len(WELLS)}", False),
            ("The middle well", capital(vs_normal(middle)), False),
            (f"{FAR_FT} ft or more below normal", n_wells(sum(1 for w in ranked if w["ft"] <= -FAR_FT)), False),
            ("Counties with no monitoring well", str(sum(1 for c in COUNTIES if c["fips"] not in WELLS_BY_FIPS)), False)]
    low = [(well_and_county(w), vs_normal(w["ft"]), False) for w in ranked[:5] if w["ft"] < 0]
    high = [(well_and_county(w), vs_normal(w["ft"]), False) for w in ranked[::-1][:3] if w["ft"] > 0]
    return panel_html(head, bar_html([s for s in shares if s[2] >= 0.05]), rows_html(rows),
                      group_html("Farthest below normal") + rows_html(low) if low else "",
                      group_html("Farthest above normal") + rows_html(high) if high else "")


def county_level_numbers(place):
    wells = county_wells(place)
    if not wells:
        return no_well_html(place, lambda w: is_num(w["ft"]), lambda w: capital(vs_normal(w["ft"])))
    rows = [(w["name"], feet(fact(w, "now")) if is_num(fact(w, "now")) else NA, level_cell(w),
             is_level(w, "Much below normal")) for w in wells]
    rule = small_html("Red: driest 10% for the date.") if any(r[3] for r in rows) else ""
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
        return ["No monitoring well in this county"] + [f"Nearest: {w['name']}, {vs_normal(w['ft'])}" for _, w in near]
    w, count = FEATURED[place["fips"]] or wells[0], len(wells)
    if count == 1:
        return [f"{well_title(w['name'])}: {vs_normal(w['ft'])}"]
    below = sum(1 for x in wells if is_level(x, "Below normal", "Much below normal"))
    return [f"{below} of {count} wells below normal", f"Lowest for the date: {well_title(w['name'])}, {vs_normal(w['ft'])}"]


# ---------------------------------------------------------------- 30-day trend
def trend_counts(wells, since="trend"):
    """(rising, falling, steady) wells: now, or over the 30 days before (since="before")."""
    names = [w["trend"] if since == "trend" else trend_class(fact(w, "before"), fact(w, "threshold")) for w in wells]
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
                     f"{rising} of 100, against {usual} in a typical year.")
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
        near = wells_near(place, lambda n: is_num(fact(n, "change")))
        if not near:
            return "The county has no monitoring well."
        miles, n = near[0]
        return (f"The nearest well to the middle of the county is {n['name']} in {BY_FIPS[n['fips']]['county_name']}, about "
                f"{miles:.0f} miles away. Its water {went(fact(n, 'change'), fact(n, 'threshold'))} in the last 30 days.")
    change, before = fact(w, "change"), fact(w, "before")
    if change is None:
        return (f"The {well_title(w['name'])} is {w['trend'].lower()}, by its levels of the last 30 days." if w["trend"] else
                f"The {well_title(w['name'])} has too few daily levels in the last 30 days to show a trend.")
    threshold = fact(w, "threshold")
    now, then = trend_class(change, threshold), trend_class(before, threshold)
    text = f"In the {well_title(w['name'])}, water {went(change, threshold)} in the last 30 days"
    if then and then == now:
        text += " and in the 30 days before" if now == "Steady" else f" and {feet(before, ' feet')} in the 30 days before"
    elif then:
        turned = {now, then} == {"Rising", "Falling"}
        text += f", {'a turn from the 30 days before, when' if turned else 'after'} it {went(before, threshold)}{'' if turned else ' in the 30 days before'}"
    parts = [text + "."]
    if is_num(w["ft"]):
        still = (now == "Rising" and w["ft"] <= -0.05) or (now == "Falling" and w["ft"] >= 0.05)
        parts.append(f"It is {'still ' if still else ''}{vs_normal(w['ft'], ' feet')} for the date.")
    if len(wells) > 1:
        up, down, steady = trend_counts(wells)
        counts = [(n, name) for n, name in ((up, "rising"), (down, "falling"), (steady, "steady")) if n]
        if len(counts) == 1 and counts[0][0] == len(wells):
            parts.append(f"{'Both' if len(wells) == 2 else f'All {len(wells)}'} of the county's wells are {counts[0][1]}.")
        else:
            said = [f"{n} {'is' if n == 1 else 'are'} {name}" for n, name in counts]
            parts.append(f"Of the county's {len(wells)} wells, {', '.join(said[:-1])} and {said[-1]}." if len(said) > 1
                         else f"Of the county's {len(wells)} wells, {said[0]}." if said else "")
    return " ".join(p for p in parts if p)


def went(change, threshold):
    """'rose 0.4 feet', 'fell 12.4 feet' or 'held steady', by the map's classes."""
    name = trend_class(change, threshold)
    return "held steady" if name == "Steady" else f"{'rose' if name == 'Rising' else 'fell'} {feet(change, ' feet')}"


def trend_numbers(place):
    if place is not None:
        return county_trend_numbers(place)
    head, judged = head_html("Which way well levels are moving"), [w for w in WELLS if w["trend"]]
    if not judged:
        return panel_html(head, empty_html("Groundwater levels are not available. See Sources."))
    (up, down, steady), (up0, down0, steady0) = trend_counts(judged), trend_counts(judged, "before")
    usual = (TREND_WEEKS["usual_rising"] or [None])[-1]
    when = part_of_month(WELLS_DATE)
    rows = [("Rising over the last 30 days", f"↑ {up} of {len(judged)}", False), ("Falling", f"↓ {down}", False), ("Steady", str(steady), False),
            ("Over the 30 days before", f"↑ {up0} rising · ↓ {down0} falling" if up0 + down0 + steady0 else NA, False),
            (f"Usually rising in {when}", f"{usual}% of wells (now {round(100 * up / len(judged))}%)" if usual is not None else NA, False)]
    order = sorted((w for w in judged if is_num(fact(w, "change"))), key=lambda w: fact(w, "change"))
    rose = [(well_and_county(w), trend_cell(fact(w, "change"), fact(w, "threshold")), False) for w in [w for w in order[::-1] if w["trend"] == "Rising"][:4]]
    fell = [(well_and_county(w), trend_cell(fact(w, "change"), fact(w, "threshold")), False) for w in [w for w in order if w["trend"] == "Falling"][:4]]
    return panel_html(head, rows_html(rows), group_html("Rose most in 30 days") + rows_html(rose) if rose else "",
                      group_html("Fell most in 30 days") + rows_html(fell) if fell else "")


def county_trend_numbers(place):
    wells = county_wells(place)
    if not wells:
        return no_well_html(place, lambda w: is_num(fact(w, "change")), lambda w: trend_cell(fact(w, "change"), fact(w, "threshold")))
    rows = [(w["name"], trend_cell(fact(w, "change"), fact(w, "threshold"), w["trend"]), [trend_cell(fact(w, "before"), fact(w, "threshold"))], False)
            for w in wells]
    return panel_html(head_html(f"Wells in {place['county_name']} ({len(wells)}), to {day_text(max(w['date'] for w in wells))}"),
                      well_table(("Well", "Last 30 days", "30 days before"), rows))


def in_30_days(w):
    """'up 4.9 ft in 30 days' or 'steady over 30 days', by the map's classes."""
    if w["trend"] == "Steady" or not is_num(fact(w, "change")):
        return f"{w['trend'].lower()} over 30 days" if w["trend"] else "not enough data for a trend"
    return f"{moved(fact(w, 'change'))} in 30 days"


def trend_hover(place):
    if not WELLS:
        return []
    wells = county_wells(place)
    if not wells:
        near = wells_near(place, lambda w: is_num(fact(w, "change")))
        return ["No monitoring well in this county"] + [f"Nearest: {w['name']}, {in_30_days(w)}" for _, w in near]
    w = FEATURED[place["fips"]] or wells[0]
    line = f"{well_title(w['name'])}: {in_30_days(w)}"
    if len(wells) == 1:
        return [line]
    up, down, steady = trend_counts(wells)
    return [f"{len(wells)} wells: " + ", ".join(f"{n} {name}" for n, name in ((up, "rising"), (down, "falling"), (steady, "steady")) if n), line]


# ---------------------------------------------------------------- hand both views their parts
_to = f", to {day_text(WELLS_DATE)}" if WELLS_DATE else ""
tailor_view("wlvl", take=level_take, numbers=level_numbers, hover=level_hover, hover_what=f"Well level vs normal for the date{_to}")
tailor_view("wtr", take=trend_take, numbers=trend_numbers, hover=trend_hover, hover_what=f"Well level, 30-day trend{_to}")
