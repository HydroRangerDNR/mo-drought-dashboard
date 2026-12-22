def result(key, part, default=None):
    """One part of a source's result, or default when that source has no data at all."""
    return (RESULTS.get(key) or {}).get(part, default)


BY_FIPS = {c["fips"]: c for c in COUNTIES}
STATE_FIPS = "29000"
DM_COUNTY = result("dm_counties", "shares", {})          # fips -> date -> [none, D0, D1, D2, D3, D4] percent
DM_STATE = result("dm_state", "shares", {})               # date -> [none, D0, D1, D2, D3, D4] percent
DM_DATES = sorted(DM_STATE) or sorted({d for v in DM_COUNTY.values() for d in v})
DM_NOW = DM_DATES[-1] if DM_DATES else None
RAIN = result("rain", "county", {})
RAIN_END = dt.datetime.fromisoformat(result("rain", "end")) if result("rain", "end") else None
FORECAST = result("forecast", "band", {})
SOIL, SOIL_DATE = result("soil", "county", {}), result("soil", "date")
EDDI, EDDI_DATE = result("eddi", "county", {}), result("eddi", "date")
PALMER, PALMER_MONTH = result("palmer", "values", {}), result("palmer", "month")
PALMER_MAP_DATE = result("palmer_map", "date")
CPC, CPC_DATES = result("cpc", "county", {}), result("cpc", "dates", {})
HAZARD = result("hazards", "county", {})
GAGES, FLOW_WEEKLY = result("flow", "gages", []), result("flow", "weekly", {})
WELLS, GW_WEEKLY = result("gw", "wells", []), result("gw", "weekly", {})
GAGES_BY_FIPS, WELLS_BY_FIPS = {}, {}
for _g in GAGES:
    GAGES_BY_FIPS.setdefault(_g["fips"], []).append(_g)
for _w in WELLS:
    WELLS_BY_FIPS.setdefault(_w["fips"], []).append(_w)
PALMER_MONTH_NAME = MONTHS[int(PALMER_MONTH[5:7]) - 1] if PALMER_MONTH else None
RAIN_END_TEXT = f"{RAIN_END.astimezone(CENTRAL).hour % 12 or 12} AM {day_text(RAIN_END.astimezone(CENTRAL))}" if RAIN_END else None


# ---------------------------------------------------------------- Drought Monitor arithmetic
def weeks_before(n):
    """The Drought Monitor date n weeks before the latest one, if that week is in the data."""
    d = (to_date(DM_NOW) - dt.timedelta(weeks=n)).isoformat() if DM_NOW else None
    return d if d in DM_DATES else None


def in_drought(shares):
    """Percent of the area in moderate drought or worse (D1-D4)."""
    return sum(shares[2:]) if shares else None


def worst10(shares):
    """Worst category covering 10% or more of the area: 0-4 for D0-D4, -1 for none, None if unknown."""
    if not shares:
        return None
    return next((k for k in range(4, -1, -1) if sum(shares[k + 1:]) >= 10), -1)


def severity(shares):
    """Drought Severity and Coverage Index (0-500): weights each category's share by its level."""
    return sum((k + 1) * shares[k + 1] for k in range(5)) if shares else None


def direction(now, before, step):
    """'Worse', 'Better' or 'About the same', comparing two numbers where higher is drier."""
    if now is None or before is None:
        return None
    return "Worse" if now - before >= step else "Better" if before - now >= step else "About the same"


def county_shares(fips, date):
    return DM_COUNTY.get(fips, {}).get(date) if date else None


def county_worst(fips, weeks=0):
    return worst10(county_shares(fips, weeks_before(weeks) if weeks else DM_NOW))


def county_direction(fips):
    return direction(severity(county_shares(fips, DM_NOW)), severity(county_shares(fips, weeks_before(4))), 10)


def cat_name(k):
    return "No drought" if k == -1 else DM_NAMES[k]


def cat_word(k):
    return "No drought" if k == -1 else DM_WORDS[k]


def cat_color(k):
    return "#FFFFFF" if k == -1 else DM_COLORS[k]


def text_on(k):
    """White text on extreme and exceptional drought, dark text elsewhere (contrast 4.5:1 or more)."""
    return "#FFFFFF" if k in (3, 4) else INK if k == -1 else "#2B2205"


def palmer_words(v):
    for limit, words in ((-4, "extremely dry"), (-3, "very dry"), (-2, "dry"), (-1, "slightly dry")):
        if v <= limit:
            return words
    return "near normal" if v < 1 else "slightly wet" if v < 2 else "wet"


def flash_signal(fips):
    """'Signal present', 'Watch' or 'None': high evaporative demand on dry soil, or a jump of 2+ categories."""
    z, soil = EDDI.get(fips), SOIL.get(fips)
    now, before = county_worst(fips), county_worst(fips, 4)
    if z is None and soil is None:
        return NA
    if (now is not None and before is not None and now - before >= 2) or \
            (is_num(z) and z >= 1.282 and soil is not None and soil <= 3):
        return "Signal present"
    if is_num(z) and z >= 0.842 and soil is not None and soil <= 4:
        return "Watch"
    return "None"


def mean_of(values):
    vals = [v for v in values if is_num(v)]
    return sum(vals) / len(vals) if vals else None


def below_text(v):
    """-2.43 -> '2.43 in below normal'."""
    if not is_num(v):
        return NA
    if abs(v) < 0.05:
        return "About normal"
    return f"{round(abs(v), 2):g} in {'below' if v < 0 else 'above'} normal"


# ---------------------------------------------------------------- HTML pieces (inline styles copy design K)
def head_html(text):
    return f'<div style="font-size:13.5px;font-weight:600;margin:0 0 4px;color:{INK}">{esc(text)}</div>'


def rows_html(rows):
    """[(label, value, red)] -> label on the left, value on the right; red values use the one red rule."""
    cells = "".join(
        f'<tr><td style="padding:1px 0;border-bottom:1px solid {LINE};vertical-align:top;line-height:1.3">{esc(l)}</td>'
        f'<td style="padding:1px 0 1px 8px;border-bottom:1px solid {LINE};text-align:right;white-space:nowrap;'
        f'vertical-align:top{";color:" + RED + ";font-weight:600" if red else ""}">{esc(v)}</td></tr>' for l, v, red in rows)
    return f'<table style="border-collapse:collapse;width:100%;font-size:12px;color:{INK}">{cells}</table>'


def bar_html(parts):
    """[(color, name, percent)] -> a stacked bar with a two-column key of category names. Tables only: ArcGIS Online
    rejects rows whose HTML uses CSS it does not allow (flex layout, rounded corners), so none is used here."""
    bar = "".join(f'<td style="width:{p:.1f}%;height:12px;padding:0;background:{c}"></td>' for c, _, p in parts)
    keys = [f'<td style="width:50%;padding:1px 0;vertical-align:middle"><span style="display:inline-block;width:11px;'
            f'height:11px;border:1px solid rgba(0,0,0,.35);background:{c};margin-right:5px;vertical-align:middle"></span>'
            f'{esc(n)} {round(p)}%</td>' for c, n, p in parts]
    rows = "".join("<tr>" + "".join(keys[i:i + 2]) + "</tr>" for i in range(0, len(keys), 2))
    return (f'<table style="width:100%;border-collapse:collapse;table-layout:fixed;border:1px solid #C9D1D8;'
            f'margin:1px 0 3px"><tr>{bar}</tr></table>'
            f'<table style="width:100%;border-collapse:collapse;font-size:11.5px;line-height:1.25;margin-bottom:2px;'
            f'color:{INK}">{rows}</table>')


def small_html(text):
    return f'<div style="font-size:11.5px;color:{INK2};margin-top:6px">{esc(text)}</div>'


def empty_html(text):
    return f'<div style="font-size:13px;color:{INK};padding:6px 0">{esc(text)}</div>'


def group_html(text):
    return f'<div style="font-size:12px;color:{INK2};font-weight:600;padding:4px 0 0">{esc(text)}</div>'


def outlook_rows_html(rows):
    cells = "".join(f'<tr><td style="padding:2px 0;border-bottom:1px solid {LINE};width:62px;white-space:nowrap;'
                    f'color:{INK2};vertical-align:top">{esc(l)}</td><td style="padding:2px 0 2px 4px;border-bottom:1px solid '
                    f'{LINE};font-size:11.5px;line-height:1.3;vertical-align:top">{esc(v)}</td></tr>' for l, v in rows)
    return f'<table style="border-collapse:collapse;width:100%;font-size:12.5px;color:{INK}">{cells}</table>'


def panel_html(*parts):
    return f'<div style="color:{INK};font-size:12.5px">{"".join(parts)}</div>'


# ---------------------------------------------------------------- the headline and takeaway (one per place)
STRIP = [("12 weeks ago", 12), ("8 weeks ago", 8), ("4 weeks ago", 4), ("Now", 0)]


def hero(place):
    """(html, background, text color) of the headline box."""
    name = "Missouri" if place is None else place["county_name"]
    kicker = f"{name} · U.S. Drought Monitor" + (f", {day_text(DM_NOW)}" if DM_NOW else "")
    bg, fg = "#E3EAF2", "#14284A"
    if place is None:
        now, before = in_drought(DM_STATE.get(DM_NOW)), in_drought(DM_STATE.get(weeks_before(4)))
        words = direction(now, before, 3)
        big = f"{round(now)}% of Missouri in drought" if now is not None else "No Drought Monitor statistics yet"
        sub = f"{words} {'as' if words == 'About the same' else 'than'} 4 weeks ago ({round(before)}%)" if words else ""
    else:
        k = county_worst(place["fips"])
        words = county_direction(place["fips"])
        big = cat_name(k) if k is not None else "No Drought Monitor statistics yet"
        sub = f"{words} {'as' if words == 'About the same' else 'than'} 4 weeks ago" if words else ""
        if k is not None:
            bg, fg = cat_color(k), text_on(k)
    html_ = (f'<div style="color:{fg};line-height:1.15"><div style="font-size:12.5px">{esc(kicker)}</div>'
             f'<div style="font-size:20px;font-weight:700">{esc(big)}</div>'
             f'<div style="font-size:13.5px">{esc(sub or "See Sources for dates.")}</div></div>')
    return html_, bg, fg


def region_name(fips_list):
    """Rough part of the state where a set of counties lies: 'southwest Missouri', 'south-central Missouri'."""
    lon = mean_of([BY_FIPS[f]["cx"] for f in fips_list])
    lat = mean_of([BY_FIPS[f]["cy"] for f in fips_list])
    ns = "north" if lat > 39.3 else "south" if lat < 37.9 else ""
    ew = "west" if lon < -93.6 else "east" if lon > -91.5 else ""
    if ns and ew:
        return f"{ns}{ew} Missouri"
    return f"{ns or ew}-central Missouri" if (ns or ew) else "central Missouri"


def statewide_takeaway():
    now, then = in_drought(DM_STATE.get(DM_NOW)), in_drought(DM_STATE.get(weeks_before(12)))
    if now is None:
        return "No Drought Monitor statistics for this week yet. See Sources."
    if now < 0.5:
        d0 = DM_STATE[DM_NOW][1]
        return "No part of Missouri is in drought this week." + (f" {round(d0)}% is abnormally dry." if d0 >= 0.5 else "")
    text = f"Drought covers {round(now)}% of Missouri"
    if then is not None:
        change = "up from" if now - then >= 3 else "down from" if then - now >= 3 else "about the same as"
        text += f", {change} {round(then)}% in {part_of_month(weeks_before(12))}"
    text += "."
    worst = max([k for k in range(1, 5) if DM_STATE[DM_NOW][k + 1] >= 0.5] or [1])
    have = [c["fips"] for c in COUNTIES if sum((county_shares(c["fips"], DM_NOW) or [0] * 6)[worst + 1:]) > 0]
    if have:
        text += (f" It is worst in {region_name(have)}, where {len(have)} {'county has' if len(have) == 1 else 'counties have'}"
                 f" some {DM_WORDS[worst].lower()}.")
    return text


def short_site(name):
    """'Hinkson Creek at Columbia' -> 'Hinkson Creek'."""
    return re.split(r" (?:at|near|above|below) ", name)[0]


def water_sentence(fips):
    gages, wells = GAGES_BY_FIPS.get(fips, []), WELLS_BY_FIPS.get(fips, [])
    if not gages and not wells:
        return "The county has no streamgage or monitoring well."
    g_bad = sum(1 for g in gages if is_num(g["pctl"]) and g["pctl"] < 25)
    if len(gages) == 1:
        g_text = f"{short_site(gages[0]['name'])} is {percentile_class(gages[0]['pctl']).lower()}"
    elif gages:
        g_text = f"{g_bad} of {len(gages)} streamgages are below normal"
    else:
        g_text = "there is no streamgage"
    w_much = sum(1 for w in wells if is_num(w["pctl"]) and w["pctl"] < 10)
    w_low = sum(1 for w in wells if is_num(w["pctl"]) and w["pctl"] < 25)
    if not wells:
        w_text, w_bad = "there is no monitoring well", False
    elif w_much:
        w_text, w_bad = f"{w_much} of {len(wells)} {'well is' if len(wells) == 1 else 'wells are'} much below normal", True
    elif w_low:
        w_text, w_bad = f"{w_low} of {len(wells)} {'well is' if len(wells) == 1 else 'wells are'} below normal", True
    else:
        w_text, w_bad = f"no well is below normal", False
    joiner = ", but " if bool(g_bad) != w_bad and gages and wells else ", and " if gages and wells else "; "
    text = g_text + joiner + w_text
    return text[0].upper() + text[1:] + "."


def county_takeaway(place):
    fips, short = place["fips"], place["county"]
    k = county_worst(fips)
    parts = []
    if k is None:
        parts.append("No Drought Monitor statistics for this week yet.")
    elif k >= 1:
        run_start, before = DM_NOW, None
        for weeks in range(1, 13):
            w = county_worst(fips, weeks)
            if w != k:
                before = w
                break
            run_start = weeks_before(weeks)
        if before is None:
            parts.append(f"{short} has been in {DM_WORDS[k].lower()} for at least 12 weeks.")
        else:
            verb = "moved into" if before < k else "improved to"
            parts.append(f"{short} {verb} {DM_WORDS[k].lower()} in {part_of_month(run_start)}.")
    elif k == 0:
        parts.append(f"{short} is abnormally dry but not in drought.")
    else:
        parts.append(f"{short} is not in drought.")
    pn = (RAIN.get(fips) or {}).get("pn_30d")
    if is_num(pn):
        parts.append(f"Rain in the last 30 days was {round(pn)}% of normal.")
    parts.append(water_sentence(fips))
    return " ".join(parts)


def strip_html(place):
    """The 12/8/4-weeks-ago and now strip under the takeaway."""
    small = f'font-size:11px;color:{INK2};display:block;white-space:nowrap'
    cells = []
    for when, weeks in STRIP:
        date = weeks_before(weeks) if weeks else DM_NOW
        if place is None:
            v = in_drought(DM_STATE.get(date)) if date else None
            body = f'<div style="font-size:17px;font-weight:700">{round(v)}%</div>' if v is not None else \
                f'<div style="font-size:13px">{NA}</div>'
        else:
            k = county_worst(place["fips"], weeks)
            body = (f'<div style="height:10px;border:1px solid rgba(0,0,0,.45);margin-bottom:4px;background:{cat_color(k)}"></div>'
                    f'<div style="font-weight:600;min-height:26px;line-height:1.15;font-size:11.5px">{esc(cat_word(k))}</div>') if k is not None else \
                f'<div style="font-weight:600;min-height:44px">{NA}</div>'
        cells.append(f'<td style="width:25%;vertical-align:top;padding:0 6px 0 0;font-size:12px;line-height:1.25">{body}'
                     f'<span style="{small}">{when}</span><span style="{small}">{day_text(date) if date else ""}</span></td>')
    head = "Share of Missouri in drought (moderate or worse)" if place is None else \
        "Worst category covering 10% or more of the county"
    return (f'<div style="margin-top:8px;border-top:1px solid #E1E6EB;padding-top:6px">'
            f'<div style="font-size:11.5px;color:{INK2};margin-bottom:5px">{head}</div>'
            f'<table style="width:100%;table-layout:fixed;border-collapse:collapse;color:{INK}"><tr>{"".join(cells)}</tr></table></div>')


def takeaway_html(place):
    text = statewide_takeaway() if place is None else county_takeaway(place)
    return f'<div style="font-size:12.5px;line-height:1.36;color:{INK}">{esc(text)}{strip_html(place)}</div>'


# ---------------------------------------------------------------- topic numbers (one per place and map view)
def drought_numbers(place, view):
    name = "Missouri" if place is None else place["county_name"]
    head = head_html(f"Drought across Missouri" if place is None else f"Drought in {name}")
    shares = DM_STATE.get(DM_NOW) if place is None else county_shares(place["fips"], DM_NOW)
    if not shares:
        return panel_html(head, empty_html("No Drought Monitor statistics for this week yet. See Sources."))
    parts = [(c, n, p) for c, n, p in zip(["#FFFFFF"] + DM_COLORS, ["No drought"] + DM_NAMES, shares) if p >= 0.05]
    soil_day = f", {day_text(SOIL_DATE)}" if SOIL_DATE else ""
    if place is None:
        worst = [county_worst(c["fips"]) for c in COUNTIES]
        dirs = [county_direction(c["fips"]) for c in COUNTIES]
        rows = [("Counties in drought (moderate or worse)", f"{sum(1 for k in worst if k is not None and k >= 1)} of {len(COUNTIES)}", False),
                ("Counties in extreme or exceptional drought", str(sum(1 for k in worst if k is not None and k >= 3)), False),
                ("Counties worse / better than 4 weeks ago", f"{dirs.count('Worse')} / {dirs.count('Better')}", False),
                (f"Soil moisture driest 10%{soil_day}", f"{sum(1 for v in SOIL.values() if v <= 2)} counties" if SOIL else NA, False)]
        if view == "pdsi":
            avg = mean_of(PALMER.values())
            rows.append((f"Palmer index, {PALMER_MONTH_NAME or 'latest month'}, state average",
                         f"{avg:+.2f}, {palmer_words(avg)}" if avg is not None else NA, False))
    else:
        fips = place["fips"]
        before = in_drought(county_shares(fips, weeks_before(4)))
        soil = SOIL.get(fips)
        rows = [(f"In drought 4 weeks ago ({day_text(weeks_before(4))})" if weeks_before(4) else "In drought 4 weeks ago",
                 f"{round(before)}%" if before is not None else NA, False),
                (f"Soil moisture, 0-100 cm{soil_day}", f"{SPORT_LABELS[soil]} percentile" if soil is not None else NA,
                 soil is not None and soil <= 2),
                (f"Flash drought signal, {day_text(EDDI_DATE)}" if EDDI_DATE else "Flash drought signal", flash_signal(fips), False)]
        if view == "pdsi":
            v = PALMER.get(fips)
            month = PALMER_MONTH_NAME or "latest month"
            rows.append((f"Palmer index, {month} (monthly)", f"{v:+.2f}, {palmer_words(v)} for {month}" if is_num(v) else NA, False))
    rule = small_html(RED_RULE) if any(r[2] for r in rows) else ""
    return panel_html(head, bar_html(parts), rows_html(rows), rule)


def state_mean(key):
    """Average of one observed-rain value over all counties."""
    return mean_of([(RAIN.get(c["fips"]) or {}).get(key) for c in COUNTIES])


def rain_numbers(place):
    name = "Missouri" if place is None else place["county_name"]
    head = head_html("Rain across Missouri (county average)" if place is None else f"Rain in {name}")
    to = f", to {RAIN_END_TEXT}" if RAIN_END_TEXT else ""
    issued = result("forecast", "issued")
    if place is None:
        pn = state_mean("pn_30d")
        half = sum(1 for c in COUNTIES if is_num((RAIN.get(c["fips"]) or {}).get("pn_30d")) and RAIN[c["fips"]]["pn_30d"] <= 50)
        fc = mean_of([band_middle(FORECAST.get(c["fips"])) for c in COUNTIES]) if FORECAST else None
        rows = [(f"Last 24 hours{to}", inches(state_mean("obs_24h")), False),
                (f"Last 72 hours{to}", inches(state_mean("obs_72h")), False),
                (f"Last 7 days{to}", inches(state_mean("obs_7d")), False),
                ("Last 30 days, % of normal", f"{round(pn)}%" if pn is not None else NA, pn is not None and pn <= 50),
                ("Counties at half of normal or less (30 days)", str(half) if RAIN else NA, False),
                ("Last 120 days vs normal", below_text(state_mean("dep_120d")), False),
                (f"Next 7 days, forecast issued {day_text(issued)}" if issued else "Next 7 days, forecast",
                 f"about {fc:.1f} in" if fc is not None else NA, False)]
    else:
        r = RAIN.get(place["fips"]) or {}
        pn = r.get("pn_30d")
        fc = FORECAST.get(place["fips"])
        rows = [(f"Last 24 hours{to}", inches(r.get("obs_24h")), False), (f"Last 72 hours{to}", inches(r.get("obs_72h")), False),
                (f"Last 7 days{to}", inches(r.get("obs_7d")), False),
                ("Last 30 days, % of normal", f"{round(pn)}%" if is_num(pn) else NA, is_num(pn) and pn <= 50),
                ("Last 120 days vs normal", below_text(r.get("dep_120d")), False),
                (f"Next 7 days, forecast issued {day_text(issued)}" if issued else "Next 7 days, forecast",
                 band_text(fc) if fc is not None else NA, False)]
    rule = small_html(RED_RULE) if any(r[2] for r in rows) else ""
    return panel_html(head, rows_html(rows), rule)


def gage_lines(g):
    """(flow line, compared-with-normal line, direction line) for one streamgage."""
    t = dt.datetime.fromisoformat(g["time"])
    flow = f"{flow_text(g['flow'])} cubic feet per second, {day_text(t)}, {time_text(t)}"
    vs = (f"{percentile_class(g['pctl'])} for the date ({ordinal(g['pctl'])} percentile)" if is_num(g["pctl"])
          else "Not ranked: too little record for this date")
    way = {"up": "↑ Flow up over 7 days", "down": "↓ Flow down over 7 days", "steady": "Flow steady over 7 days"}.get(
        g["trend"], "Not enough recent data for a 7-day direction")
    return flow, vs, way


def streams_numbers(place):
    if place is None:
        ranked = [g for g in GAGES if is_num(g["pctl"])]
        below = sum(1 for g in ranked if g["pctl"] < 25)
        latest = max((dt.datetime.fromisoformat(g["time"]) for g in GAGES), default=None)
        rows = [(f"Streamgages reporting, {day_text(latest)}" if latest else "Streamgages reporting",
                 f"{len(GAGES)} ({len(ranked)} ranked)" if GAGES else NA, False),
                ("Below normal for the date", f"{below} ({round(100 * below / len(ranked))}% of ranked)" if ranked else NA, False),
                ("Much below normal (driest 10%)", str(sum(1 for g in ranked if g["pctl"] < 10)) if ranked else NA, False),
                ("Flow down over the last 7 days", f"↓ {sum(1 for g in GAGES if g['trend'] == 'down')} of {len(GAGES)}" if GAGES else NA, False),
                ("Counties with no streamgage", str(sum(1 for c in COUNTIES if c["fips"] not in GAGES_BY_FIPS)) if GAGES else NA, False)]
        return panel_html(head_html("Streams across Missouri"), rows_html(rows))
    gages = sorted(GAGES_BY_FIPS.get(place["fips"], []), key=lambda g: g["name"])
    if not gages:
        return panel_html(head_html(f"Streamgages in {place['county_name']}"),
                          empty_html(f"No streamgages in {place['county_name']}." if GAGES else "Streamflow is not available. See Sources."))
    blocks = "".join(f'<div style="padding:6px 0;border-bottom:1px solid {LINE};line-height:1.45">'
                     f'<div style="font-size:13px;font-weight:600">{esc(g["name"])}</div>{"".join(f"<div>{esc(x)}</div>" for x in gage_lines(g))}</div>'
                     for g in gages)
    return panel_html(head_html(f"Streamgages in {place['county_name']} ({len(gages)})"), blocks)


def well_level_text(w, short=True):
    if not is_num(w["pctl"]):
        return "Not ranked: short record"
    cls = percentile_class(w["pctl"])
    if short or not is_num(w["ft"]):
        return cls if short else f"{cls} for the date"
    return f"{cls} for the date ({abs(w['ft']):.1f} ft {'below' if w['ft'] < 0 else 'above'} normal)"


def gw_numbers(place):
    if place is None:
        ranked = [w for w in WELLS if is_num(w["pctl"])]
        latest = max((w["date"] for w in WELLS), default=None)
        trends = [w["trend"] for w in WELLS]
        rows = [(f"Wells reporting, {day_text(latest)}" if latest else "Wells reporting", str(len(WELLS)) if WELLS else NA, False),
                ("Below normal for the date", str(sum(1 for w in ranked if w["pctl"] < 25)) if ranked else NA, False),
                ("Much below normal (driest 10%)", str(sum(1 for w in ranked if w["pctl"] < 10)) if ranked else NA, False),
                ("30-day trend", f"↓ {trends.count('Falling')} falling · ↑ {trends.count('Rising')} rising" if WELLS else NA, False),
                ("Counties with no monitoring well", str(sum(1 for c in COUNTIES if c["fips"] not in WELLS_BY_FIPS)) if WELLS else NA, False)]
        return panel_html(head_html("Groundwater across Missouri"), rows_html(rows))
    wells = sorted(WELLS_BY_FIPS.get(place["fips"], []), key=lambda w: (w["pctl"] if is_num(w["pctl"]) else 999, w["name"]))
    if not wells:
        return panel_html(head_html(f"Wells in {place['county_name']}"),
                          empty_html(f"No monitoring wells in {place['county_name']}." if WELLS else "Groundwater levels are not available. See Sources."))
    th = f'text-align:left;font-size:12px;color:{INK2};font-weight:600;border-bottom:1px solid #CBD3DA;padding:3px 6px 3px 0'
    td = f'padding:4px 6px 4px 0;border-bottom:1px solid {LINE};vertical-align:top'
    trend_words = {"Rising": "↑ Rising", "Falling": "↓ Falling", "Steady": "Steady"}
    body = "".join(f'<tr><td style="{td}">{esc(w["name"])}</td>'
                   f'<td style="{td};white-space:nowrap{";color:" + RED + ";font-weight:600" if is_num(w["pctl"]) and w["pctl"] < 10 else ""}">'
                   f'{esc(well_level_text(w))}</td><td style="{td};white-space:nowrap">{trend_words.get(w["trend"], "Not enough data")}</td></tr>'
                   for w in wells)
    latest = max(w["date"] for w in wells)
    table = (f'<table style="border-collapse:collapse;width:100%;font-size:12.5px;color:{INK}"><tr><th style="{th}">Well</th>'
             f'<th style="{th}">Level vs normal</th><th style="{th}">30-day trend</th></tr>{body}</table>')
    rule = small_html(RED_RULE) if any(is_num(w["pctl"]) and w["pctl"] < 10 for w in wells) else ""
    return panel_html(head_html(f"Wells in {place['county_name']} ({len(wells)}), daily levels to {day_text(latest)}"), table, rule)


def outlook_words(view, cat, prob):
    """('Above', 40) -> 'Leans wetter (40-50% chance of above normal)'."""
    if cat in ("Above", "Below") and is_num(prob):
        steps = [33, 40, 50, 60, 70, 80, 90, 100]
        lo = max(s for s in steps[:-1] if s <= prob)
        hi = steps[steps.index(lo) + 1]
        wet = {"Above": "wetter", "Below": "drier"} if view.endswith("p") else {"Above": "warmer", "Below": "colder"}
        return f"{'Likely' if lo >= 50 else 'Leans'} {wet[cat]} ({lo}-{hi}% chance of {cat.lower()} normal)"
    if cat == "Normal" and is_num(prob):
        return f"Near normal ({round(prob)}% chance)"
    return "Equal chances"


def outlook_label(fips, view):
    cat, prob = (CPC.get(fips) or {}).get(view, ["EC", None])
    return outlook_words(view, cat, prob)


def most_common(labels):
    labels = [l for l in labels if l]
    return max(set(labels), key=labels.count) if labels else NA


def outlook_row(place, view):
    """(dates, words) of one outlook row. The numbers panel and the "What this means" sentence both use this, so the
    sentence can never contradict the rows."""
    d = CPC_DATES.get(view) or {}
    when = range_text(d["start"], d["end"]) if d.get("start") and d.get("end") else ("6-10 days" if "610" in view else "8-14 days")
    if not CPC:
        return when, NA
    if place is None:
        return when, most_common([outlook_label(c["fips"], view) for c in COUNTIES])
    return when, outlook_label(place["fips"], view)


def outlook_numbers(place):
    issued = result("forecast", "issued")
    rain_label = f"Rain forecast, 7 days from {day_text(issued)}" if issued else "Rain forecast, 7 days"
    groups = []
    for title, views in (("Precipitation, chance vs normal", ("c610p", "c814p")), ("Temperature, chance vs normal", ("c610t", "c814t"))):
        rows = [outlook_row(place, v) for v in views]
        groups.append(group_html(title + (" (most counties)" if place is None else "")) + outlook_rows_html(rows))
    hs, he = result("hazards", "start"), result("hazards", "end")
    haz_title = f"Hazards, {range_text(hs, he)}" if hs and he else "Hazards, days 3-7"
    risk = "drought risk area (forecast; not a Drought Monitor category)"
    if not HAZARD:
        haz = NA
    elif place is None:
        n = sum(1 for v in HAZARD.values() if v)
        haz = f"{n} {'county' if n == 1 else 'counties'}: {risk}" if n else "No counties in a drought risk area"
    else:
        haz = risk[0].upper() + risk[1:] if HAZARD.get(place["fips"]) else "Not in a drought risk area"
    if place is None:
        fc = mean_of([band_middle(FORECAST.get(c["fips"])) for c in COUNTIES]) if FORECAST else None
        rain = f"{fc:.1f} in, county average" if fc is not None else NA
    else:
        rain = band_text(FORECAST[place["fips"]]) if place["fips"] in FORECAST else NA
    name = "Missouri" if place is None else place["county_name"]
    return panel_html(head_html(f"Outlook for {name}"), rows_html([(rain_label, rain, False)]), "".join(groups),
                      group_html(haz_title), f'<div style="padding:1px 0 4px">{esc(haz)}</div>')


def numbers_html(place, view):
    topic = VIEW_TOPIC[view]
    if topic == "Drought":
        return drought_numbers(place, view)
    return {"Rain": rain_numbers, "Streams": streams_numbers, "Groundwater": gw_numbers, "Outlook": outlook_numbers}[topic](place)


# ---------------------------------------------------------------- the line above the chart and the note under it
def featured_site(sites, weekly, field):
    """The site a county's chart follows: the only one, or the one lowest for the date (smallest `field`) among the
    sites with a year of history."""
    with_history = [s for s in sites if any(v is not None for v in weekly.get(s["site_id"], []))]
    if not with_history:
        return None
    ranked = [s for s in with_history if is_num(s[field])]
    return min(ranked, key=lambda s: s[field]) if ranked else with_history[0]


def well_title(name):
    return name if "well" in name.lower() else f"{name} well"


def outlook_meaning(place):
    """A plain reading of the outlooks: rain signal, temperature signal, what it means for drought."""
    if not CPC:
        return "The 6-10 and 8-14 day outlooks are not available today. See Sources."
    rows = {v: outlook_row(place, v) for v in CPC_PRODUCTS}

    def when_leaning(views, word):
        """'over the next two weeks', 'for Dec 13-17' or '' for the rows whose words lean `word`."""
        hits = [rows[v][0] for v in views if re.match(rf"(Leans|Likely) {word}\b", rows[v][1])]
        return "over the next two weeks" if len(hits) == 2 else f"for {hits[0]}" if hits else ""
    wet, dry = when_leaning(("c610p", "c814p"), "wetter"), when_leaning(("c610p", "c814p"), "drier")
    warm, cool = when_leaning(("c610t", "c814t"), "warmer"), when_leaning(("c610t", "c814t"), "colder")
    if wet:
        rain = f"Rain is favored {wet}" + (f" and drier weather {dry}" if dry else "")
    elif dry:
        rain = f"Drier than normal weather is favored {dry}"
    else:
        rain = "Neither outlook favors wetter or drier weather"
    if warm:
        temp = "warm weather raises evaporation" if warm.startswith("over") else f"warmer weather {warm} raises evaporation"
    elif cool:
        temp = "cool weather slows evaporation" if cool.startswith("over") else f"cooler weather {cool} slows evaporation"
    else:
        temp = ""
    contrast = (wet and warm) or (dry and cool)
    text = rain + ((", but " if contrast else ", and ") + temp if temp else "") + "."
    if place is None:
        share = in_drought(DM_STATE.get(DM_NOW))
        k = 1 if share is not None and share >= 10 else 0 if share is not None else None
        pn = None
    else:
        k = county_worst(place["fips"])
        pn = (RAIN.get(place["fips"]) or {}).get("pn_30d")
    if k is not None and k >= 1:
        if wet and is_num(pn) and pn <= 60:
            text += f" One wet stretch won't make up 30 days at {round(pn)}% of normal, so drought should hold or ease slowly."
        else:
            text += (" Expect drought to hold or ease slowly." if wet else " Drought is likely to continue or worsen." if dry
                     else " Expect drought to hold.")
    elif k == 0:
        text += (" That may keep dryness from becoming drought." if wet else " Dryness could become drought." if dry
                 else " Watch for dryness to become drought.")
    elif dry:
        text += " Watch for dryness to develop."
    return text


def chart_lines(place, topic):
    """(html of the line above the chart, the note under it) for one place and topic."""
    name = "Missouri" if place is None else place["county_name"]
    note = {"Drought": "Blank weeks = no drought.", "Rain": "100 = normal rain for those 30 days.",
            "Streams": "50 = normal flow for the date. Below 25 = below normal.",
            "Groundwater": "0 = normal level for the date. Below 0 = lower than normal.",
            "Outlook": f"Chart for context: {name}, Drought Monitor, last 12 months. Blank weeks = no drought."}[topic]
    if topic == "Outlook":
        return (f'<div style="font-size:12px;line-height:1.3;color:{INK}"><span style="font-weight:600">What this means:</span> '
                f'<span>{esc(outlook_meaning(place))}</span></div>'), note
    if topic == "Drought":
        title = f"Share of {name} in each Drought Monitor category, weekly, last 12 months"
    elif topic == "Rain":
        title = f"{'Missouri average' if place is None else name}: rain in the 30 days before each week, % of normal"
    elif topic == "Streams" and place is None:
        title = "Missouri: median flow percentile of all streamgages, weekly"
    elif topic == "Streams":
        gages = GAGES_BY_FIPS.get(place["fips"], [])
        g = featured_site(gages, FLOW_WEEKLY, "pctl")
        if not gages:
            title, note = "No streamgage in this county, so there is no flow chart.", "Streamgages in neighboring counties are on the map."
        elif g is None:
            title = f"No streamgage in {name} has a year of daily flow to chart."
        else:
            why = "the county's only streamgage" if len(gages) == 1 else f"lowest for the date of {len(gages)} streamgages"
            title = f"{g['name']}, {why}: flow percentile for the date"
    elif place is None:
        title = "Missouri: median well level vs normal for the date, feet, weekly"
    else:
        wells = WELLS_BY_FIPS.get(place["fips"], [])
        w = featured_site(wells, GW_WEEKLY, "pctl")
        if not wells:
            title, note = "No monitoring well in this county, so there is no level chart.", "Wells in neighboring counties are on the map."
        elif w is None:
            title = f"No well in {name} has a year of daily levels to chart."
        else:
            why = "the county's only monitoring well" if len(wells) == 1 else "furthest below normal"
            title = f"{well_title(w['name'])}, {why}: feet above or below normal for the date"
    return f'<div style="font-size:12px;font-weight:600;line-height:1.3;color:{INK}">{esc(title)}</div>', note


# ---------------------------------------------------------------- the legend row under the map (one per map view)
def legend_html(view):
    """Title and date of the view, then its classes with color swatches, in one row."""
    rain_to = f"To {RAIN_END_TEXT}" if RAIN_END_TEXT else "Latest available"
    cpc = CPC_DATES.get(view) or {}
    cpc_when = range_text(cpc["start"], cpc["end"]) if cpc.get("start") and cpc.get("end") else None
    cpc_note = f"Chance vs normal. Issued {day_text(cpc['issued'])}" if cpc.get("issued") else "Chance vs normal"
    hs, he, hi = result("hazards", "start"), result("hazards", "end"), result("hazards", "issued")
    latest_well = max((w["date"] for w in WELLS), default=None)
    latest_gage = max((g["time"] for g in GAGES), default=None)
    titles = {
        "dm": (f"U.S. Drought Monitor, {day_text(DM_NOW)}" if DM_NOW else "U.S. Drought Monitor",
               f"Weekly map, released {day_text(to_date(DM_NOW) + dt.timedelta(days=2))}" if DM_NOW else "Weekly map"),
        "soil": (f"Soil moisture, 0-100 cm, {day_text(SOIL_DATE)}" if SOIL_DATE else "Soil moisture, 0-100 cm", "Percentile for the date"),
        "pdsi": (f"Palmer index, gridded, {day_text(PALMER_MAP_DATE)}" if PALMER_MAP_DATE else "Palmer index, gridded",
                 "About every 5 days; lags the weekly Drought Monitor"),
        "eddi": ("Evaporative demand", f"Percentile, 2 weeks to {day_text(EDDI_DATE)}" if EDDI_DATE else "Percentile, 2 weeks"),
        "p30": ("Rain, last 30 days, % of normal", rain_to), "r7": ("Rain, last 7 days", rain_to),
        "d120": ("Rain, last 120 days vs normal", rain_to),
        "qpf": ("Rain forecast, next 7 days", f"Issued {day_text(result('forecast', 'issued'))}" if result("forecast", "issued") else "Latest issued"),
        "flow": ("Streamflow vs normal for today's date", f"Streamgages, {day_text(latest_gage)}" if latest_gage else "Streamgages"),
        "wlvl": ("Well level vs normal for the date", f"Daily levels to {day_text(latest_well)}" if latest_well else "Daily levels"),
        "wtr": ("Well level, 30-day trend", f"To {day_text(latest_well)}" if latest_well else "Latest available"),
        "c610p": (f"Precipitation outlook, {cpc_when}" if cpc_when else "Precipitation outlook, 6-10 days", cpc_note),
        "c814p": (f"Precipitation outlook, {cpc_when}" if cpc_when else "Precipitation outlook, 8-14 days", cpc_note),
        "c610t": (f"Temperature outlook, {cpc_when}" if cpc_when else "Temperature outlook, 6-10 days", cpc_note),
        "c814t": (f"Temperature outlook, {cpc_when}" if cpc_when else "Temperature outlook, 8-14 days", cpc_note),
        "haz": (f"Hazards outlook, {range_text(hs, he)}" if hs and he else "Hazards outlook, days 3-7",
                f"Issued {day_text(hi)}" if hi else "Latest issued")}
    title, note = titles[view]

    def swatch(color, shape):
        # inline-block boxes and arrows only: ArcGIS Online rejects flex layout and rounded corners in stored HTML
        if shape in ("up", "down"):
            return (f'<span style="display:inline-block;color:{color};font-size:15px;line-height:14px;width:16px;'
                    f'text-align:center;vertical-align:middle">{"▲" if shape == "up" else "▼"}</span>')
        mark = "●" if shape == "circle" else ""
        if mark:
            return (f'<span style="display:inline-block;color:{color};font-size:17px;line-height:14px;width:16px;'
                    f'text-align:center;vertical-align:middle">{mark}</span>')
        return (f'<span style="display:inline-block;width:14px;height:14px;vertical-align:middle;border:1px solid '
                f'{NAVY if shape != "box" else "rgba(0,0,0,.28)"};background:{color}"></span>')
    if view == "flow":
        items = [(c, l, "circle") for c, l in SITE_CLASSES]
    elif view == "wlvl":
        items = [(c, l, "square") for c, l in SITE_CLASSES]
    elif view == "wtr":
        items = [(c, l, s) for (c, l), s in zip(TREND_CLASSES, ["up", "circle", "down", "circle"])]
    else:
        items = [(c, l, "box") for c, l in VIEW_CLASSES[view]] + ([("#FFFFFF", "Outside risk areas", "box")] if view == "haz" else [])
    cells = "".join(f'<td style="padding:0 8px 0 0;white-space:nowrap;font-size:11.5px;line-height:1.15;'
                    f'vertical-align:middle">{swatch(c, s)}<span style="margin-left:5px;vertical-align:middle">'
                    f'{esc(l)}</span></td>' for c, l, s in items)
    return (f'<div style="color:{INK};line-height:1.2;white-space:nowrap;overflow:hidden"><span style="font-size:13px;font-weight:600">'
            f'{esc(title)}</span><span style="font-size:12px;color:{INK2}"> · {esc(note)}</span></div>'
            f'<table style="border-collapse:collapse;margin-top:4px;color:{INK}"><tr>{cells}</tr></table>')