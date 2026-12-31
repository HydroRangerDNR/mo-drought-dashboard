# ---------------------------------------------------------------- the two Palmer index views, each about its own data
# "Palmer index" (pdsi) answers "how long has this been building?" and "How rare is this" (rare) answers "how does it
# compare with the droughts since 1895?". This file writes their paragraphs and numbers, the Palmer view's hover words,
# and the facts their bottom charts draw (site/js/dock/pdsi.js and rare.js). It downloads nothing: the monthly values
# since 1895 come from f_rare.py (NOAA NCEI) and the latest month's county values from the notebook (PALMER, NOAA too).
#
# Missouri has two Palmer numbers, and each view names the one it shows. The Palmer index view averages the 115 county
# values, as its headline does. How rare is this uses NOAA's own statewide index, which has a record to rank against.

PALMER_CHART_MONTHS = 120       # months the Palmer chart can show: it draws 5 years, more when the spell is longer
PALMER_MIN_COUNTIES = 100       # fewer county values than this in a month give no state average
PALMER_SPELL_SIZE = 1           # a dry or wet spell must reach -1 or +1 ("slightly dry", "slightly wet") at least once
PALMER_LISTED = 3               # driest and wettest counties named in the numbers
RARE_NAMED = 12                 # deepest droughts of a place the chart may name; it names those with room
RARE_FEW = 4                    # up to this many earlier droughts are named one by one


# ---------------------------------------------------------------- monthly values to the month the headline shows
def palmer_series(fips):
    """A county's monthly Palmer index since 1895, ending in the notebook's latest month (the headline's), as
    {"first": "YYYY-MM", "values": [value or None per month]}; None without a history or a latest month."""
    s = series_of(fips, "pdsi")
    if not s or not PALMER_MONTH:
        return None
    months = months_between(s["first"], PALMER_MONTH)
    values = [value_in(s, m) for m in months]
    values[-1] = PALMER.get(fips, values[-1])
    return {"first": s["first"], "values": values}


def palmer_average(series):
    """The average of the county values month by month, in the same form; a month with values for fewer than
    PALMER_MIN_COUNTIES counties has None."""
    if not series:
        return None
    first = min(s["first"] for s in series)
    values = []
    for month in months_between(first, PALMER_MONTH):
        have = [v for v in (value_in(s, month) for s in series) if v is not None]
        values.append(sum(have) / len(have) if len(have) >= PALMER_MIN_COUNTIES else None)
    return {"first": first, "values": values}


PALMER_SERIES = {f: s for f in county_fips() if (s := palmer_series(f))}
PALMER_SERIES[STATE_FIPS] = palmer_average(list(PALMER_SERIES.values()))


# ---------------------------------------------------------------- spells: how long it has been building
def side_of(value):
    """-1 below normal, 1 above, 0 at normal or without a value."""
    return 0 if not value else -1 if value < 0 else 1


def palmer_spells(values):
    """Dry and wet spells: months in a row on the same side of normal (0) that reached PALMER_SPELL_SIZE on that side
    at least once -> [(first index, last index)]. A run that stayed closer to 0 than that is near normal, no spell."""
    spells, start = [], 0
    for i in range(1, len(values) + 1):
        if i < len(values) and side_of(values[i]) == side_of(values[start]):
            continue
        if side_of(values[start]) and max(abs(v) for v in values[start:i]) >= PALMER_SPELL_SIZE:
            spells.append((start, i - 1))
        start = i
    return spells


def palmer_now(s):
    """Where a place stands: {"side": "dry", "wet" or "near", "words": the latest value's class ("slightly dry"),
    "months": how many in a row, "since": first month}, and for a spell its lowest (dry) or highest (wet) month as
    "peak" and "peak_month". None without a latest value."""
    values = s["values"] if s else []
    if not values or values[-1] is None:
        return None
    last, words = len(values) - 1, palmer_words(values[-1])
    spells = palmer_spells(values)
    if spells and spells[-1][1] == last:
        first = spells[-1][0]
        peak = max(range(first, last + 1), key=lambda i: (abs(values[i]), i))
        return {"side": "dry" if values[last] < 0 else "wet", "words": words, "months": last - first + 1,
                "since": month_after(s["first"], first), "peak": round(values[peak], 2),
                "peak_month": month_after(s["first"], peak)}
    first = last
    while first > 0 and values[first - 1] is not None and abs(values[first - 1]) < PALMER_SPELL_SIZE:
        first -= 1
    return {"side": "near", "words": words, "months": last - first + 1, "since": month_after(s["first"], first)}


PALMER_NOW = {f: now for f, s in PALMER_SERIES.items() if (now := palmer_now(s))}


def palmer_chart_file():
    """dock/pdsi.json: {"month": latest month, "first": month of the first value, "places": {fips: {"values": [one per
    month], "spells": [[first index, last index]], "now": palmer_now}}}. A spell that began before the first value has
    a first index below 0."""
    places = {}
    for fips, now in PALMER_NOW.items():
        s = PALMER_SERIES[fips]
        cut = max(0, len(s["values"]) - PALMER_CHART_MONTHS)
        places[fips] = {"values": [None if v is None else round(v, 2) for v in s["values"][cut:]],
                        "spells": [[a - cut, b - cut] for a, b in palmer_spells(s["values"]) if b >= cut], "now": now}
    return {"month": PALMER_MONTH, "first": month_after(PALMER_MONTH, 1 - PALMER_CHART_MONTHS) if PALMER_MONTH else None,
            "places": places}


# ---------------------------------------------------------------- the Palmer index view: words and numbers
PALMER_WHAT_IT_IS = "This index tracks slow-building drought."


def count_months(n):
    return f"{n} month{'' if n == 1 else 's'}"


def in_a_row(now):
    """'Below normal 17 months in a row', 'Near normal 4 months in a row', or 'Below normal since November'."""
    where = {"dry": "Below normal", "wet": "Above normal", "near": "Near normal"}[now["side"]]
    if now["months"] == 1:
        return f"{where} since {MONTHS[int(now['since'][5:7]) - 1]}"
    return f"{where} {count_months(now['months'])} in a row"


def county_rank(fips):
    """'5th driest of 115' for a county below normal, '3rd wettest of 115' for one above; ties share a rank."""
    v = PALMER[fips]
    n = 1 + sum(1 for x in PALMER.values() if (x < v if v < 0 else x > v))
    word = "driest" if v < 0 else "wettest"
    return f"{word if n == 1 else f'{ordinal(n)} {word}'} of {len(PALMER)}"


def spell_sentence(who, now):
    """How long the spell or the near-normal stretch has lasted; its depth is in the numbers (spell_rows)."""
    if now["side"] == "near":
        return (f"{who} has been near normal for {count_months(now['months'])} in a row." if now["months"] > 1
                else f"{who} came back to near normal in {month_name(now['since'])}.")
    where = "below" if now["side"] == "dry" else "above"
    if now["months"] == 1:
        return f"{who} moved {where} normal in {month_name(now['since'])}."
    return f"{who} has been {where} normal every month since {month_name(now['since'])}."


def palmer_take(place):
    if place is None:
        if STATE_FIPS not in PALMER_NOW or not PALMER:
            return "No Palmer index values from NOAA yet. See Sources."
        dry = [f for f, v in PALMER.items() if v <= -3]
        where = (f"{len(dry)} {'county is' if len(dry) == 1 else 'counties are'} very dry or worse, centered on "
                 f"{region_name(dry)}" if dry else "No county is very dry (-3 or lower)")
        return f"{where}. {spell_sentence('The county average', PALMER_NOW[STATE_FIPS])} {PALMER_WHAT_IT_IS}"
    fips = place["fips"]
    if fips not in PALMER or fips not in PALMER_NOW:
        return f"NOAA has no Palmer index for {place['county_name']} this month. The map shows its area."
    return f"{spell_sentence(place['county_name'], PALMER_NOW[fips])} {PALMER_WHAT_IT_IS}"


def palmer_value(v):
    return f"{v:+.2f}, {palmer_words(v)}" if is_num(v) else NA


def spell_rows(fips):
    """Rows about the spell the chart shows: how long, and its lowest or highest month."""
    now = PALMER_NOW.get(fips)
    if not now:
        return []
    label = {"dry": "Drier than normal", "wet": "Wetter than normal", "near": "Near normal"}[now["side"]]
    rows = [(label, count_months(now["months"]) + (" in a row" if now["months"] > 1 else ""), False)]
    if now["side"] != "near":
        rows.append((f"{'Lowest' if now['side'] == 'dry' else 'Highest'} this spell",
                     f"{now['peak']:+.2f}, {short_month(now['peak_month'])}", False))
    return rows


def year_ago_row(fips):
    s = PALMER_SERIES.get(fips)
    before = value_in(s, month_after(PALMER_MONTH, -12)) if s else None
    return [(f"A year earlier ({short_month(month_after(PALMER_MONTH, -12))})", palmer_value(before), False)] \
        if before is not None else []


def named_counties(title, order):
    """A small heading and the counties at one end of the ranking, with their values."""
    rows = [(BY_FIPS[f]["county_name"], f"{PALMER[f]:+.2f}", False) for f in order[:PALMER_LISTED]]
    return group_html(title) + rows_html(rows)


def palmer_numbers(place):
    """The right card: the map's class shares, the value the headline reads (its label is fixed: headline.js finds the
    row by it), the spell, and which counties are driest and wettest."""
    month = PALMER_MONTH_NAME or "latest month"
    head = head_html("Palmer index across Missouri" if place is None else f"Palmer index in {place['county_name']}")
    if place is None:
        average = mean_of(PALMER.values())
        rows = [(f"Palmer index, {month}, state average", palmer_value(average), False)]
        if not PALMER:
            return panel_html(head, shares_html("pdsi"), rows_html(rows))
        rows += [*spell_rows(STATE_FIPS), *year_ago_row(STATE_FIPS),
                 ("Counties at -3 or lower", f"{sum(1 for v in PALMER.values() if v <= -3)} of {len(PALMER)}", False),
                 ("Counties at +1 or higher", f"{sum(1 for v in PALMER.values() if v >= 1)} of {len(PALMER)}", False)]
        driest = sorted(PALMER, key=lambda f: (PALMER[f], f))
        statewide = value_in(series_of(STATE_FIPS, "pdsi"), PALMER_MONTH)
        note = "The state average counts every county the same."
        if statewide is not None:
            note += f" NOAA's own statewide index, used in How rare is this, was {statewide:+.2f}."
        return panel_html(head, shares_html("pdsi"), rows_html(rows), named_counties(f"Driest counties, {month}", driest),
                          named_counties(f"Wettest counties, {month}", driest[::-1]), small_html(note))
    fips = place["fips"]
    v = PALMER.get(fips)
    rows = [(f"Palmer index, {month} (monthly)", palmer_value(v), False)]
    if is_num(v):
        rows += [("County rank", county_rank(fips), False), *spell_rows(fips),
                 *year_ago_row(fips), ("County average", palmer_value(mean_of(PALMER.values())), False)]
    return panel_html(head, shares_html("pdsi", place), rows_html(rows))


def palmer_hover(place):
    v, now = PALMER.get(place["fips"]), PALMER_NOW.get(place["fips"])
    return [f"County in {PALMER_MONTH_NAME}: {palmer_value(v)}" if is_num(v) else None, in_a_row(now) if now else None]


def palmer_hover_what():
    return "Palmer index" + (f", map of {day_text(PALMER_MAP_DATE)}" if PALMER_MAP_DATE else "")


# ---------------------------------------------------------------- How rare is this: today against the whole record
# The rarity of a month is counted in spells, by the rule above: a drought that stayed this dry for a year happened once.
def years_text(first, last):
    """'2012' or '1953-1957' from two month keys."""
    return first[:4] if first[:4] == last[:4] else f"{first[:4]}-{last[:4]}"


def rare_droughts(s, since):
    """The place's droughts, deepest first, for the names on its chart: months at -3 or lower for 3 or more in a row,
    those less than a year apart counted as one (f_rare.py) -> [{"years", "from", "to", "low", "low_month", "now": True
    for the one going on}]. since: the first month of the dry spell going on, None when the place is not dry now."""
    found = []
    for mark in spell_marks(s, dry_spells(s)):
        if mark["label"]:
            found.append([mark["from"], mark["to"]])
        else:
            found[-1][1] = mark["to"]
    out = []
    for a, b in found:
        part = s["values"][months_apart(s["first"], a):months_apart(s["first"], b) + 1]
        low = min(v for v in part if v is not None)
        out.append({"years": years_text(a, b), "from": a, "to": b, "low": low, "low_month": month_after(a, part.index(low)),
                    **({"now": True} if since and b >= since else {})})
    return sorted(out, key=lambda d: d["low"])


def rare_facts(s):
    """The latest value against the whole record: {"value", "month", "side": dry, wet or near, "droughts", "spells":
    [first index, last index] of the spells that went as far as the latest value (for a place near normal, the dry ones
    that got very dry), the one going on included, and unless near normal "every": years of record per such spell,
    "earlier": the years of each such spell before this one, "last": the last month that was this dry (or wet) before
    this spell}."""
    values, now = s["values"], palmer_now(s)
    value, side = values[-1], now["side"] if abs(values[-1]) >= PALMER_SPELL_SIZE else "near"
    droughts = rare_droughts(s, now["since"] if side == "dry" else None)
    limit = RARE_DRY_PALMER if side == "near" else value

    def as_far(v):
        return v is not None and (v >= limit if side == "wet" else v <= limit)
    spells = [(a, b) for a, b in palmer_spells(values) if any(as_far(v) for v in values[a:b + 1])]
    facts = {"value": value, "month": month_after(s["first"], len(values) - 1), "side": side, "droughts": droughts,
             "spells": [list(x) for x in spells]}
    if side == "near":
        return facts
    earlier = []
    for a, b in spells[:-1]:
        months = [month_after(s["first"], i) for i in range(a, b + 1) if as_far(values[i])]
        named = next((d for d in droughts if side == "dry" and d["from"] <= months[-1] and d["to"] >= months[0]), None)
        earlier.append(named["years"] if named else years_text(months[0], months[-1]))
        facts["last"] = months[-1]
    years = sum(1 for v in values if v is not None) / 12
    return {**facts, "every": round(years / len(spells)), "earlier": earlier}


RARE_FACTS = {f: rare_facts(s) for f in [STATE_FIPS] + county_fips()
              if (s := series_of(f, "pdsi")) and s["values"][-1] is not None}


def list_words(items):
    """'1954', '1954 and 1981', '1901-1902, 1954 and 1981'."""
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"


def earlier_sentence(name, facts):
    """When the place was this dry (or wet) before the spell going on now; nothing for a place near normal."""
    if facts["side"] == "near":
        return ""
    word, earlier = facts["side"], facts["earlier"]
    if not earlier:      # record_sentence says it for a drought that is the deepest of the record
        deepest = facts["droughts"] and facts["droughts"][0].get("now")
        return "" if deepest else f" {name} never got this {word} before since {RARE_FIRST_YEAR}."
    if len(earlier) <= RARE_FEW:
        return f" {name} got this {word} before only in {list_words(earlier)}."
    return f" Before this spell, {name} was last this {word} in {month_name(facts['last'])}."


def record_sentence(facts):
    """The deepest drought before the one going on now, and whether this one has gone deeper."""
    past = [d for d in facts["droughts"] if not d.get("now")]
    if not past:
        return ""
    reached = f"reached {past[0]['low']:+.2f} in {month_name(past[0]['low_month'])}."
    if facts["droughts"][0].get("now"):
        return f" The drought going on now is the deepest since {RARE_FIRST_YEAR}. The next deepest {reached}"
    return f" The deepest drought since {RARE_FIRST_YEAR} {reached}"


def rare_take(place):
    facts = RARE_FACTS.get(place_fips(place))
    if not facts:
        return "NOAA has no long Palmer record for this place yet. See Sources."
    month = MONTHS[int(facts["month"][5:7]) - 1]
    if place is None:
        rare = [f for f in county_fips() if rare_class(rank_in_history(series_of(f, "pdsi"), RARE_MONTH)) == 0]
        lead = (f"{len(rare)} {'county had one of its' if len(rare) == 1 else 'counties had one of their'} driest 5% of {month}s since "
                f"{RARE_FIRST_YEAR}, centered on {region_name(rare)}." if rare
                else f"No county had one of its driest 5% of {month}s since {RARE_FIRST_YEAR}.")
        return lead + earlier_sentence("Missouri", facts)
    name = place["county_name"]
    if facts["side"] == "near":
        return f"{name} was close to its normal in {month}, so this is not a rare month there." + record_sentence(facts)
    return (earlier_sentence(name, facts) + record_sentence(facts)).strip()


def rare_card(place):
    """The right card: where the latest month ranks among the same month of every year, for the Palmer index and for
    precipitation (f_rare.py's ranks), and how many spells since 1895 got this dry or wet, as the chart draws them. The
    label of the first row is fixed: headline.js finds the row by it. f_rare.py's own card also counted Drought Monitor
    weeks since 2000; "longest run, 44 weeks" beside a drought of three years in the chart read as a contradiction."""
    fips = place_fips(place)
    facts, pdsi = RARE_FACTS.get(fips), series_of(fips, "pdsi")
    if not facts:
        return rare_numbers(place)      # the sentence for a place without a record
    value, rank, record = value_in(pdsi, RARE_MONTH), rank_in_history(pdsi, RARE_MONTH), driest_on_record(pdsi, RARE_MONTH)
    rows = [(f"Palmer index, {short_month(RARE_MONTH)}", f"{value:+.2f}, {rank_text(rank)}" if is_num(value) else NA,
             is_rare_dry(rank)),
            (f"Driest {short_month(RARE_MONTH)[:3]} since {RARE_FIRST_YEAR}", f"{record[0]} ({record[1]:+.2f})", False)]
    for series, months in (("pcp3", 3), ("pcp12", 12)):
        total, total_rank = value_in(series_of(fips, series), RARE_MONTH), rank_in_history(series_of(fips, series), RARE_MONTH)
        rows.append((f"{months}-month precipitation", f"{inches(total)}, {rank_text(total_rank)}" if is_num(total) else NA,
                     is_rare_dry(total_rank)))
    if facts["side"] != "near":
        rows.append((f"Spells this {facts['side']} since {RARE_FIRST_YEAR}", f"{len(facts['spells'])}, this one included", False))
        rows.append((f"Last this {facts['side']} before", short_month(facts["last"]) if "last" in facts else "Never", False))
    rule = small_html(RED_RULE) if any(r[2] for r in rows) else ""
    return panel_html(head_html(f"How rare is this {'for' if place is None else 'in'} {place_name(place)}"), rows_html(rows), rule)


def rare_chart_facts():
    """dock/rare.json: what the chart of the long record says about each place (its values are in charts/rare_palmer.json,
    f_rare.py): rare_facts with at most RARE_NAMED droughts and "earlier" only where the chart names them. "average": the
    county average the Palmer index view shows for the same month, so the note can tell the two statewide numbers
    apart."""
    average = mean_of(PALMER.values()) if PALMER_MONTH == RARE_MONTH else None
    places = {}
    for fips, facts in RARE_FACTS.items():
        start = months_apart(f"{RARE_FIRST_YEAR}-01", series_of(fips, "pdsi")["first"])   # the chart file's first month
        places[fips] = {k: v for k, v in facts.items() if k not in ("earlier", "last", "month")}
        places[fips].update(droughts=facts["droughts"][:RARE_NAMED], spells=[[a + start, b + start] for a, b in facts["spells"]])
        if len(facts.get("earlier", [])) <= RARE_FEW and "earlier" in facts:
            places[fips]["earlier"] = facts["earlier"]
    return {"average": None if average is None else round(average, 2), "places": places}


# ---------------------------------------------------------------- onto the page
add_file("dock/pdsi.json", palmer_chart_file())
add_file("dock/rare.json", rare_chart_facts())
tailor_view("pdsi", take=palmer_take, numbers=palmer_numbers, hover=palmer_hover, hover_what=palmer_hover_what())
# Its hover line (site/js/features/rare.js) is about this view already.
tailor_view("rare", take=rare_take, numbers=rare_card)
