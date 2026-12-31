# ---------------------------------------------------------------- the Outlook tab: every part of its five views about its own outlook
# The four outlooks of the Climate Prediction Center (c610p, c814p: precipitation; c610t, c814t: temperature) and the
# hazards outlook for days 3-7 (haz). Written here: their paragraphs, numbers and hover words (tailor_view), and the data
# of their bottom charts, dock/outlook.json (site/js/dock/outlook.js) and dock/haz.json (site/js/dock/haz.js).
#
# What the sources say, and what is therefore never claimed:
# - CPC sorts the years 1991-2020 into three equal groups (below, near and above normal), so 33% is even odds. It gives
#   only the leading group and its chance; the chances of the other two groups are not given, so they are not shown.
# - The hazards outlook (Weather Prediction Center) draws its drought area by one rule: "Areas at or above D2 on the
#   U.S. Drought Monitor" (https://www.wpc.ncep.noaa.gov/threats/about_hazards.pdf and the description of HAZARDS_URL;
#   the label of its shapes is "Severe Drought"). It says where severe drought is a hazard in the days ahead. It does
#   not say that drought will spread, start or worsen anywhere.
OUTLOOK_KIND = {"c610p": "Precipitation", "c814p": "Precipitation", "c610t": "Temperature", "c814t": "Temperature"}
OUTLOOK_PAIR = {"c610p": "c814p", "c814p": "c610p", "c610t": "c814t", "c814t": "c610t"}   # the same kind, other days
EVEN_ODDS = 33          # percent: one of three equal groups


# ---------------------------------------------------------------- normal temperatures: what "warmer than normal" starts from
def fetch_temperature_normals(counties):
    """1991-2020 average high and low of each month, per county (NOAA NCEI, the same service as the rain normals)."""
    def one(item):
        county, what = item
        j = http_get(f"{CAG}/MO-{county['fips'][2:]}/{what}/1/0/1991-2020/data.json", timeout=60)
        by_month = {}
        for ym, v in (j.get("data") or {}).items():
            v = v.get("value") if isinstance(v, dict) else v
            if v is not None and float(v) > -90:                 # -99 = missing
                by_month.setdefault(int(ym[4:6]), []).append(float(v))
        return [round(float(np.mean(by_month[m])), 1) for m in range(1, 13)]
    got = {}
    for (county, what), months in parallel(one, [(c, w) for c in counties for w in ("tmax", "tmin")]):
        if not isinstance(months, Exception):
            got.setdefault(county["fips"], {})["high" if what == "tmax" else "low"] = months
    got = {f: v for f, v in got.items() if len(v) == 2}
    if len(got) < 110:
        raise ServiceUnavailable(CAG, f"temperature normals for only {len(got)} counties")
    return {"normals": got}


run_source("temp_normals", "Temperature normals 1991-2020 (NOAA NCEI)", lambda: fetch_temperature_normals(COUNTIES), keep_days=180)
add_source(("temp_normals",), "Normal temperature (for the outlooks)", "National Centers for Environmental Information, "
           "1991-2020 county averages", "Fixed", lambda: (None, None, "Fixed"))
RAIN_NORMALS = result("normals", "normals", {})
TEMP_NORMALS = result("temp_normals", "normals", {})


# ---------------------------------------------------------------- one outlook's step at a place
def outlook_step(fips, view):
    """An outlook at a county: {"words": "Leans wetter", "chance": "33-40% chance of above normal", "side": 1 | 0 | -1,
    "lo", "hi": the range of the chance in percent (None for equal chances), "cls": its class on the map}. None = no data."""
    if fips not in CPC:
        return None
    cat, prob = CPC[fips].get(view, ["EC", None])
    words, _, chance = outlook_words(view, cat, prob).partition(" (")
    chance = chance.rstrip(")")
    side = {"Above": 1, "Below": -1}.get(cat, 0) if is_num(prob) else 0
    numbers = [int(n) for n in re.findall(r"\d+", chance)]
    return {"words": words, "chance": chance, "side": side, "lo": numbers[0] if numbers else None,
            "hi": numbers[-1] if numbers else None, "cls": cpc_k_class(f"{cat}, {prob}%") if side else 2}


STEPS = {v: {c["fips"]: outlook_step(c["fips"], v) for c in COUNTIES if c["fips"] in CPC} for v in CPC_PRODUCTS}


def step_key(step):
    return step["side"], step["lo"] or 0, step["words"]


def main_step(view):
    """The step of most counties (the one the headline and the rows of the right card name), or None."""
    steps = list(STEPS[view].values())
    label = most_common([f"{s['words']} ({s['chance']})" if s["chance"] else s["words"] for s in steps])
    return next((s for s in steps if (f"{s['words']} ({s['chance']})" if s["chance"] else s["words"]) == label), None)


def step_at(place, view):
    return main_step(view) if place is None else STEPS[view].get(place["fips"])


def outlook_days(view):
    """The days an outlook covers, or [] when its dates are not known."""
    d = CPC_DATES.get(view) or {}
    if not d.get("start") or not d.get("end"):
        return []
    first, last = to_date(d["start"]), to_date(d["end"])
    return [first + dt.timedelta(days=i) for i in range((last - first).days + 1)]


def outlook_when(view):
    days = outlook_days(view)
    return range_text(days[0], days[-1]) if days else ("days 6-10" if "610" in view else "days 8-14")


# ---------------------------------------------------------------- what normal is for those days
def normal_rain(fips, view):
    """Inches of rain in a normal year over an outlook's days: each day's share of its month's 1991-2020 average."""
    months, days = RAIN_NORMALS.get(fips), outlook_days(view)
    if not months or not days:
        return None
    return sum(months[d.month - 1] / pd.Period(d, "M").days_in_month for d in days)


def normal_temperature(fips, view):
    """[high, low] in degrees F of a normal day in the month most of the outlook's days are in."""
    normals, month = TEMP_NORMALS.get(fips), outlook_month(view)
    return [normals["high"][month - 1], normals["low"][month - 1]] if normals and month else None


def outlook_month(view):
    days = outlook_days(view)
    return days[len(days) // 2].month if days else None


def normal_at(place, view):
    """Normal rain (inches) or [high, low] (degrees F) at a place; statewide = the average of the counties. None = no data."""
    get = normal_rain if view.endswith("p") else normal_temperature
    if place is not None:
        return get(place["fips"], view)
    values = [v for v in (get(c["fips"], view) for c in COUNTIES) if v is not None]
    if not values:
        return None
    return float(np.mean(values)) if view.endswith("p") else [float(v) for v in np.mean(values, axis=0)]


def rain_text(v):
    return f"{v:.1f} in" if v >= 0.095 else "under 0.1 in"


def rain_word(view):
    """The normals count melted snow, which matters from November to March."""
    return "rain and melted snow" if (outlook_month(view) or 7) in (11, 12, 1, 2, 3) else "rain"


# ---------------------------------------------------------------- the paragraph
TILT = {"p": {1: "wet weather", -1: "dry weather"}, "t": {1: "warmth", -1: "cold"}}


def tilt_sentence(place, view):
    """How strong the signal is and where it is strongest: "The tilt toward wet weather is small (33% would be even odds)
    and strongest in southeast Missouri."."""
    step, kind = step_at(place, view), view[-1]
    rest = [] if place is not None else [(s, f) for f, s in STEPS[view].items() if step_key(s) != step_key(step)]
    if step["side"]:
        size = "small" if step["lo"] < 40 else "clear" if step["lo"] < 50 else "strong" if step["lo"] < 70 else "very strong"
        text = f"The tilt toward {TILT[kind][step['side']]} is {size} ({EVEN_ODDS}% would be even odds)"
        more = [(s["lo"], f) for s, f in rest if s["side"] == step["side"] and s["lo"] > step["lo"]]
        if more:
            text += f" and strongest in {region_name([f for lo, f in more if lo == max(more)[0]])}"
        return text + "."
    if step["lo"] is None:
        text = ("The outlook does not lean either way: "
                + ("wet, dry" if kind == "p" else "warm, cold") + " and near-normal weather are equally likely.")
    else:
        text = "The outlook leans toward ordinary " + ("rain, neither wet nor dry." if kind == "p" else "temperatures, neither warm nor cold.")
    for side in (1, -1):
        leaning = [f for s, f in rest if s["side"] == side]
        if leaning:
            one = len(leaning) == 1
            text += f" {len(leaning)} {'county' if one else 'counties'} in {region_name(leaning)} {'leans' if one else 'lean'} toward {TILT[kind][side]}."
    return text


def normal_sentence(place, view):
    v = normal_at(place, view)
    if v is None:
        return ""
    if view.endswith("p"):
        return f"Normal for those {len(outlook_days(view))} days is about {rain_text(v)} of {rain_word(view)}."
    return f"A normal {MONTHS[outlook_month(view) - 1]} day has a high near {round(v[0])}°F and a low near {round(v[1])}°F."


def meaning_sentence(place, view):
    """What this one outlook means for drought: the notebook's outlook_meaning, for one kind of signal."""
    side = step_at(place, view)["side"]
    if place is None:
        share = in_drought(DM_STATE.get(DM_NOW))
        k = None if share is None else 1 if share >= 10 else 0
    else:
        k = county_worst(place["fips"])
    if k is None:
        return ""
    if view.endswith("t"):
        if side > 0:
            return "Warm weather raises evaporation, " + ("which slows recovery from drought." if k >= 1 else "so the soil can dry faster.")
        return "Cool weather slows evaporation, so moisture lasts longer." if side < 0 else ""
    if k >= 1:
        pn = None if place is None else (RAIN.get(place["fips"]) or {}).get("pn_30d")
        if side > 0 and is_num(pn) and pn <= 60:
            return f"One wet spell will not make up for 30 days at {round(pn)}% of normal, so drought should hold or ease slowly."
        return {1: "Expect drought to hold or ease slowly.", -1: "Drought is likely to continue or worsen.", 0: "Expect drought to hold."}[side]
    if k == 0:
        return {1: "That may keep dryness from becoming drought.", -1: "Dryness could become drought.",
                0: "Watch for dryness to become drought."}[side]
    return "Watch for dryness to develop." if side < 0 else ""


def outlook_take(place, view):
    if step_at(place, view) is None:
        return "This outlook could not be downloaded today. See Sources."
    return " ".join(s for s in (tilt_sentence(place, view), normal_sentence(place, view), meaning_sentence(place, view)) if s)


# ---------------------------------------------------------------- the numbers
def name_list(fips_list, most=8):
    """'Barry, Dade and Greene', or the first `most` names 'and 12 more'."""
    names = sorted(BY_FIPS[f]["county"] for f in fips_list)
    if len(names) > most:
        return ", ".join(names[:most]) + f" and {len(names) - most} more"
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def outlook_card(place, view):
    """The right card: this outlook and the other days of the same kind (the headline reads these rows), how many
    counties are at each step, and what normal is."""
    kind, other = OUTLOOK_KIND[view], OUTLOOK_PAIR[view]
    name = "Missouri" if place is None else place["county_name"]
    # the bar of map shares goes to the legend (js/story-legend.js); one color all over is not worth a bar
    several = sum(share >= 0.05 for share in grid_shares(view, place) or []) > 1
    parts = [shares_html(view, place) if several else "", head_html(f"{kind} outlook for {name}"),
             group_html(f"{kind}, chance vs normal" + (" (most counties)" if place is None else "")),
             outlook_rows_html([outlook_row(place, v) for v in (view, other)])]
    steps = STEPS[view]
    if place is None and steps:
        by_step = {}
        for f, s in steps.items():
            by_step.setdefault((step_key(s), f"{s['words']}, {s['lo']}-{s['hi']}%" if s["side"] else s["words"]), []).append(f)
        ranked = sorted(by_step.items(), key=lambda kv: kv[0][0], reverse=True)
        parts += [group_html(f"Counties at each chance, {outlook_when(view)}"),
                  rows_html([(label, str(len(f)), False) for (_, label), f in ranked])]
        (_, label), few = min(ranked, key=lambda kv: len(kv[1]))
        if len(ranked) > 1 and len(few) <= 12:
            parts.append(small_html(f"{label}: {name_list(few, 12)}."))
    elif place is not None and place["fips"] in steps:
        here = step_key(steps[place["fips"]])
        ahead = [f for f, s in steps.items() if s["side"] == (here[0] or 1) and (s["lo"] > here[1] or not here[0])]
        same = sum(1 for s in steps.values() if step_key(s) == here)
        word = TILT[view[-1]][here[0] or 1]
        rows = [("Counties with the same outlook", f"{same} of {len(steps)}", False)]
        if ahead:
            rows.append((f"Counties with better odds of {word}", str(len(ahead)), False))
        parts += [group_html(f"Compared with the rest of Missouri, {outlook_when(view)}"), rows_html(rows)]
    normal = normal_at(place, view)
    if normal is not None:
        rows = [(f"{rain_word(view).capitalize()}, {len(outlook_days(view))} days", rain_text(normal), False)] if view.endswith("p") else [
            ("Daily high", f"{round(normal[0])}°F", False), ("Daily low", f"{round(normal[1])}°F", False)]
        when = outlook_when(view) if view.endswith("p") else MONTHS[outlook_month(view) - 1]
        parts += [group_html(f"Normal for {when}" + (", county average" if place is None else "")), rows_html(rows)]
    parts.append(small_html(f"{EVEN_ODDS}% is even odds: a third of past years were " + (
        "wet, a third near normal and a third dry for these days." if view.endswith("p")
        else "warm, a third near normal and a third cold for these days.")))
    return panel_html(*parts)


def outlook_hover(place, view):
    step = STEPS[view].get(place["fips"])
    if step is None:
        return []
    normal = normal_at(place, view)
    lines = [f"County center: {step['words'].lower()}" + (f", {step['chance']}" if step["chance"] else "")]
    if normal is not None:
        lines.append(f"Normal for those {len(outlook_days(view))} days: {rain_text(normal)}" if view.endswith("p")
                     else f"Normal in {MONTHS[outlook_month(view) - 1]}: high {round(normal[0])}°F, low {round(normal[1])}°F")
    return lines


for _view, _kind in OUTLOOK_KIND.items():
    _issued = (CPC_DATES.get(_view) or {}).get("issued")
    tailor_view(_view, take=lambda place, v=_view: outlook_take(place, v), numbers=lambda place, v=_view: outlook_card(place, v),
                hover=lambda place, v=_view: outlook_hover(place, v),
                hover_what=f"{_kind} outlook, {outlook_when(_view)}" + (f", issued {day_text(_issued)}" if _issued else ""))


# ---------------------------------------------------------------- the chart of the four outlooks: dock/outlook.json
def outlook_chart():
    """{"today", "periods": view -> {start, end, issued}, "steps": view -> [step, ...], "counties": fips -> view -> index
    into steps, "most": view -> the index of most counties, "normal": fips ("29000" = county average) -> view ->
    [inches of rain, the same in words as the card says it] or [high, low]}."""
    out = {"today": TODAY.isoformat(), "periods": CPC_DATES, "steps": {}, "counties": {}, "most": {}, "normal": {}}
    for view in CPC_PRODUCTS:
        steps = sorted({step_key(s): s for s in STEPS[view].values()}.values(), key=step_key)
        index = {step_key(s): i for i, s in enumerate(steps)}
        out["steps"][view] = steps
        if steps:
            out["most"][view] = index[step_key(main_step(view))]
        for fips, s in STEPS[view].items():
            out["counties"].setdefault(fips, {})[view] = index[step_key(s)]
        for place in [None] + COUNTIES:
            v = normal_at(place, view)
            if v is not None:
                out["normal"].setdefault(STATE_FIPS if place is None else place["fips"], {})[view] = (
                    [round(v, 2), rain_text(v)] if view.endswith("p") else [round(x) for x in v])
    return out


add_file("dock/outlook.json", outlook_chart())


# ---------------------------------------------------------------- the hazards outlook
HAZARD_START, HAZARD_END, HAZARD_ISSUED = (result("hazards", k) for k in ("start", "end", "issued"))
HAZARD_WHEN = range_text(HAZARD_START, HAZARD_END) if HAZARD_START and HAZARD_END else "days 3-7"
_hazard_grid = view_grid("haz")
_cells = cells_by_county(COUNTIES)


def hazard_share(place):
    """Percent of a place inside the drought area (map cells); None without data."""
    if not HAZARD or _hazard_grid is None:
        return None
    cells = _hazard_grid[missouri_cells(OUTLINE)] if place is None else _hazard_grid.ravel()[_cells[place["fips"]]]
    return 100.0 * float(np.mean(cells >= 0)) if len(cells) else None


HAZARD_SHARE = {c["fips"]: hazard_share(c) for c in COUNTIES}
# A county is in the area when one of its test points is (HAZARD, the notebook's rule) or the map draws the area in it: the
# first misses an edge between the points, the second one between cell centers, and the reader sees both.
IN_HAZARD = {f: bool(inside) or (HAZARD_SHARE.get(f) or 0) > 0 for f, inside in HAZARD.items()}
HAZARD_FIPS = [f for f, inside in IN_HAZARD.items() if inside]
WORST_NOW = {c["fips"]: county_worst(c["fips"]) for c in COUNTIES}      # -1 none, 0 to 4 = D0 to D4, None = no data


def share_text(share):
    """'all', 'about 24%', 'less than 1%' of a county the area reaches ('part' when the share is not known)."""
    return "part" if share is None else "all" if share >= 99.5 else "less than 1%" if share < 1 else f"about {round(share)}%"


def now_text(k):
    """'severe drought (D2)', 'no dryness' for a county's Drought Monitor category."""
    return "no dryness" if k < 0 else f"{DM_WORDS[k].lower()} (D{k})"


def is_now(k):
    """'is in severe drought (D2)', 'is abnormally dry (D0)', 'has no dryness'."""
    return f"{'has' if k < 0 else 'is' if k == 0 else 'is in'} {now_text(k)}"


HAZARD_RULE = "The drought risk area marks places the Drought Monitor already shows in severe drought (D2) or worse."


def hazard_take(place):
    if not HAZARD:
        return "The hazards outlook could not be downloaded today. See Sources."
    if place is None:
        if not HAZARD_FIPS:
            return (f"The outlook would mark any place in severe drought (D2) or worse on the Drought Monitor. It marks none in "
                    f"Missouri for {HAZARD_WHEN}.")
        share = hazard_share(None)
        size = f"covers {round(share)}% of the state, centered on" if share is not None and share >= 0.5 else "is in"
        return (f"{HAZARD_RULE} National forecasters list it as a hazard for {HAZARD_WHEN}. It {size} {region_name(HAZARD_FIPS)}, "
                "and does not say drought will spread.")
    k, inside, name = WORST_NOW[place["fips"]], IN_HAZARD.get(place["fips"]), place["county_name"]
    share = share_text(HAZARD_SHARE[place["fips"]])
    if k is None:
        return f"{HAZARD_RULE} {f'{share.capitalize()} of {name} is inside' if inside else f'{name} is outside'} for {HAZARD_WHEN}."
    if inside:
        return f"{HAZARD_RULE} {name} {is_now(k)} now, and {share} of it is inside for {HAZARD_WHEN}."
    return f"{HAZARD_RULE} {name} {is_now(k)} now, {'so it is' if k < 2 else 'but it is'} outside for {HAZARD_WHEN}."


def hazard_date_note():
    """Why the area and this week's Drought Monitor can differ at the edges, when the outlook is the older of the two."""
    if HAZARD_ISSUED and DM_NOW and to_date(HAZARD_ISSUED) < to_date(DM_NOW) + dt.timedelta(days=2):
        return (f" It was issued {day_text(HAZARD_ISSUED)}, before this week's Drought Monitor came out, so the two can differ "
                "at the edges.")
    return ""


def hazard_card(place):
    """The right card. The headline reads its sentence "29 counties: drought risk area ..." or "Drought risk area ..."."""
    name = "Missouri" if place is None else place["county_name"]
    head = head_html(f"Hazards outlook for {name}")
    if not HAZARD:
        return panel_html(head, empty_html(NA))
    color, label = VIEW_CLASSES["haz"][0]
    share = hazard_share(None) if place is None else HAZARD_SHARE[place["fips"]]
    bar = "" if share is None or not 0.5 <= share < 99.5 else bar_html([(color, label, share), ("#FFFFFF", "Outside risk areas", 100 - share)])
    line = lambda text: f'<div style="padding:1px 0 4px">{esc(text)}</div>'      # noqa: E731
    if place is None:
        n = len(HAZARD_FIPS)
        severe = [f for f, k in WORST_NOW.items() if k is not None and k >= 2]
        both = [f for f in severe if IN_HAZARD.get(f)]
        less = [f for f in HAZARD_FIPS if f not in severe]
        rows = [("In severe drought or worse now", str(len(severe)), False), ("Of those, in the risk area", str(len(both)), False),
                ("In the risk area with less than that", str(len(less)), False)] if DM_NOW else []
        body = [line(f"{n} {'county' if n == 1 else 'counties'}: drought risk area, all or part of the county" if n
                     else "No counties in a drought risk area"),
                group_html("Counties") if rows else "", rows_html(rows) if rows else ""]
        if n:
            whole = [f for f in HAZARD_FIPS if HAZARD_SHARE[f] >= 99.5]
            part = [f for f in HAZARD_FIPS if f not in whole]
            body += [small_html(f"All inside: {name_list(whole, 30)}.") if whole else "",
                     small_html(f"Partly inside: {name_list(part, 30)}.") if part else ""]
    else:
        inside, shares, k = IN_HAZARD.get(place["fips"]), county_shares(place["fips"], DM_NOW), WORST_NOW[place["fips"]]
        rows = [("Share of the county in the risk area", share_text(share).capitalize() if inside else "0%", False)]
        if shares and k is not None:
            rows += [("Drought Monitor category now", now_text(k)[:1].upper() + now_text(k)[1:], False),
                     ("Share in severe drought or worse now", f"{round(sum(shares[3:]))}%", False)]
        body = [line(f"Drought risk area for {HAZARD_WHEN}" if inside else f"Not in a drought risk area for {HAZARD_WHEN}"), rows_html(rows)]
    rule = small_html("Forecasters draw the area where the Drought Monitor shows severe drought (D2) or worse." + hazard_date_note())
    return panel_html(bar, head, *body, rule)


def hazard_hover(place):
    k, share = WORST_NOW[place["fips"]], HAZARD_SHARE[place["fips"]]
    if not HAZARD:
        return []
    inside = f"In the risk area: {share_text(share)} of the county" if IN_HAZARD.get(place["fips"]) else "Not in the drought risk area"
    return [inside] + ([f"Drought Monitor now: {now_text(k)}"] if k is not None else [])


tailor_view("haz", take=hazard_take, numbers=hazard_card, hover=hazard_hover,
            hover_what=f"Hazards outlook, {HAZARD_WHEN}" + (f", issued {day_text(HAZARD_ISSUED)}" if HAZARD_ISSUED else ""))
add_file("dock/haz.json", {
    "start": HAZARD_START, "end": HAZARD_END, "issued": HAZARD_ISSUED, "drought_monitor": DM_NOW,
    "counties": {f: {"in": inside, "share": None if HAZARD_SHARE[f] is None else round(HAZARD_SHARE[f], 1), "now": WORST_NOW[f]}
                 for f, inside in IN_HAZARD.items()}})
