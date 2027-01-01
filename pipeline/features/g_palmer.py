# ---------------------------------------------------------------- the two Palmer index views, each about its own data
# "Palmer index" (pdsi) answers "how long has this been building?" and "How rare is this" (rare) answers "how does it
# compare with the droughts since 1895?". This file writes their paragraphs, numbers and hover words, the Palmer view's
# legend line, and the facts their bottom charts draw (site/js/dock/pdsi.js and rare.js). It downloads nothing: the
# monthly values since 1895 come from f_rare.py (NOAA NCEI) and the latest month's county values from the notebook
# (PALMER, NOAA too).
#
# Missouri has two Palmer numbers, and each view names the one it shows. The Palmer index view averages the 115 county
# values, as its headline does. How rare is this uses NOAA's own statewide index, which has a record to rank against.
# The Palmer index map is a third thing: gridMET's estimate, a few weeks newer than NOAA's monthly values, and in some
# counties on the other side of normal. The chart's note and those counties' paragraphs say so.

PALMER_CHART_MONTHS = 120       # months the Palmer chart can show: it draws 5 years, more when the spell is longer
PALMER_MIN_COUNTIES = 100       # fewer county values than this in a month give no state average
PALMER_SPELL_SIZE = 1           # a dry or wet spell must reach -1 or +1 ("slightly dry", "slightly wet") at least once
PALMER_LISTED = 3               # driest and wettest counties named in the numbers
PALMER_CHANGED = 1              # a change of less than this in 11 months is "little"
RARE_NAMED = 12                 # deepest droughts of a place the chart may name; it names those with room
RARE_FEW = 4                    # up to this many earlier droughts are named one by one
RARE_MIDDLE = 4                 # "30th-70th (near normal)" in RARE_CLASSES


# ---------------------------------------------------------------- monthly values to the month the headline shows
def hundredths(v):
    """A value as every part of the page shows it: two decimals, and 0.0 for a -0.0, which would print as "-0.00"."""
    return None if v is None else round(v, 2) + 0.0


PALMER_AVERAGE = hundredths(mean_of(PALMER.values()))     # the headline's statewide number


def palmer_series(fips):
    """A county's monthly Palmer index since 1895, ending in the notebook's latest month (the headline's), as
    {"first": "YYYY-MM", "values": [value or None per month]}; None without a history or a latest month."""
    s = series_of(fips, "pdsi")
    if not s or not PALMER_MONTH:
        return None
    values = [hundredths(value_in(s, m)) for m in months_between(s["first"], PALMER_MONTH)]
    values[-1] = hundredths(PALMER.get(fips, values[-1]))
    return {"first": s["first"], "values": values}


def palmer_average(series):
    """The average of the county values month by month, in the same form; a month with values for fewer than
    PALMER_MIN_COUNTIES counties has None. The latest month is the headline's average, which also counts a county whose
    history could not be downloaded."""
    if not series:
        return None
    first = min(s["first"] for s in series)
    values = []
    for month in months_between(first, PALMER_MONTH):
        have = [v for v in (value_in(s, month) for s in series) if v is not None]
        values.append(hundredths(mean_of(have)) if len(have) >= PALMER_MIN_COUNTIES else None)
    values[-1] = PALMER_AVERAGE
    return {"first": first, "values": values}


PALMER_SERIES = {f: s for f in county_fips() if (s := palmer_series(f))}
PALMER_SERIES[STATE_FIPS] = palmer_average(list(PALMER_SERIES.values()))


# ---------------------------------------------------------------- spells: how long it has been building
def side_of(value):
    """-1 below normal, 1 above, 0 at normal or without a value."""
    return 0 if not value else -1 if value < 0 else 1


def palmer_spells(values, over_gaps=False):
    """Dry and wet spells: months in a row on the same side of normal (0) that reached PALMER_SPELL_SIZE on that side
    at least once -> [(first index, last index)]. A run that stayed closer to 0 than that is near normal, no spell.
    A month without a value ends a spell, as nobody can say it went on (cut_short then says so); with over_gaps it does
    not, so that a missing month never makes two droughts of one when spells are counted."""
    runs = []       # [side, first index, last index]
    for i, v in enumerate(values):
        if v is None and over_gaps:
            continue
        if runs and runs[-1][0] == side_of(v):
            runs[-1][2] = i
        else:
            runs.append([side_of(v), i, i])
    return [(a, b) for side, a, b in runs
            if side and max(abs(v) for v in values[a:b + 1] if v is not None) >= PALMER_SPELL_SIZE]


def cut_short(values, first, last):
    """True when the month before or after a run has no value, so the run may have been longer."""
    return any(0 <= i < len(values) and values[i] is None for i in (first - 1, last + 1))


def palmer_now(s):
    """Where a place stands: {"side": "dry", "wet" or "near", "words": the latest value's class ("slightly dry"),
    "months": how many in a row, "since": first month}, "open": True when there may be more months, and for a spell its
    lowest (dry) or highest (wet) month as "peak" and "peak_month". None without a latest value."""
    values = s["values"] if s else []
    if not values or values[-1] is None:
        return None
    last, spells, peak = len(values) - 1, palmer_spells(values), {}
    if spells and spells[-1][1] == last:
        side, first = "dry" if values[last] < 0 else "wet", spells[-1][0]
        at = max(range(first, last + 1), key=lambda i: (abs(values[i]), i))
        peak = {"peak": values[at], "peak_month": month_after(s["first"], at)}
    else:
        side, first = "near", last
        while first > 0 and values[first - 1] is not None and abs(values[first - 1]) < PALMER_SPELL_SIZE:
            first -= 1
    return {"side": side, "words": palmer_words(values[last]), "months": last - first + 1,
            "since": month_after(s["first"], first), **({"open": True} if cut_short(values, first, last) else {}), **peak}


PALMER_NOW = {f: now for f, s in PALMER_SERIES.items() if (now := palmer_now(s))}


def palmer_chart_file():
    """dock/pdsi.json: {"month": latest month, "first": month of the first value, "places": {fips: {"values": [one per
    month], "spells": [[first index, last index]], "now": palmer_now}}}. A spell that began before the first value has
    a first index below 0; one that a month without a value cuts short has a third item, 1."""
    places = {}
    for fips, now in PALMER_NOW.items():
        values = PALMER_SERIES[fips]["values"]
        cut = max(0, len(values) - PALMER_CHART_MONTHS)
        places[fips] = {"values": values[cut:], "now": now,
                        "spells": [[a - cut, b - cut] + ([1] if cut_short(values, a, b) else [])
                                   for a, b in palmer_spells(values) if b >= cut]}
    return {"month": PALMER_MONTH, "first": month_after(PALMER_MONTH, 1 - PALMER_CHART_MONTHS) if PALMER_MONTH else None,
            "places": places}


# ---------------------------------------------------------------- the Palmer index view: words and numbers
PALMER_WHAT_IT_IS = "The index weighs rain against heat over many months."


def count_months(now):
    """'17 months', or 'at least 4 months' after a month without a value."""
    return f"{'at least ' if now.get('open') else ''}{now['months']} month{'' if now['months'] == 1 else 's'}"


def county_rank(fips):
    """'5th driest of 115' for a county below normal, '3rd wettest of 115' for one above; ties share a rank."""
    v = PALMER[fips]
    n = 1 + sum(1 for x in PALMER.values() if (x < v if v < 0 else x > v))
    word = "driest" if v < 0 else "wettest"
    return f"{word if n == 1 else f'{ordinal(n)} {word}'} of {len(PALMER)}"


def change_sentence(name, s):
    """How the place got to where it is: from the month of the 11 before the latest that differs most from it (the card
    has the month a year earlier)."""
    now, last = s["values"][-1], len(s["values"]) - 1
    past = [(abs(now - s["values"][i]), i) for i in range(max(0, last - 11), last) if s["values"][i] is not None]
    if not past:
        return ""

    def since(i):
        return f"since {month_name(month_after(s['first'], i)).removesuffix(f' {PALMER_MONTH[:4]}')}"
    size, at = max(past)
    if size < PALMER_CHANGED:
        return f"{name} has changed little {since(past[0][1])}."
    before = s["values"][at]
    how = ("dried" if now < before else "become less dry") if now < 0 else ("become less wet" if now < before else "become wetter")
    return f"{name} has {how} {since(at)}, from {before:+.2f} to {now:+.2f}."


def map_sentence(place):
    """Says that the newer map shows most of the county dry or wet where its monthly value does not; "" elsewhere."""
    shares, v = grid_shares("pdsi", place), PALMER[place["fips"]]
    if not shares or not PALMER_MAP_DATE:
        return ""
    dry, wet = sum(shares[:4]), sum(shares[5:])      # VIEW_CLASSES["pdsi"]: four dry classes, near normal, two wet
    seen = "wet" if wet >= 50 and v < PALMER_SPELL_SIZE else "dry" if dry >= 50 and v > -PALMER_SPELL_SIZE else ""
    return f"By {day_text(PALMER_MAP_DATE)} the map shows most of {place['county_name']} on the {seen} side." if seen else ""


def palmer_take(place):
    """What the index is, and what the headline, card and chart do not say: where the state is driest, how the county
    changed in the past year, or that the map now shows it otherwise."""
    if place is None:
        if not PALMER:
            return "No Palmer index values from NOAA yet. See Sources."
        dry = [f for f, v in PALMER.items() if v <= -3]
        where = ("No county is very dry (-3 or lower)" if not dry else f"All {len(dry)} counties are very dry or worse"
                 if len(dry) == len(PALMER) else f"{len(dry)} {'county is' if len(dry) == 1 else 'counties are'} very dry or "
                 f"worse, centered on {region_name(dry)}")
        return f"{where}. {PALMER_WHAT_IT_IS}"
    fips, name = place["fips"], place["county_name"]
    if fips not in PALMER:
        return f"NOAA has no Palmer index for {name} this month. The map shows its area."
    if map_sentence(place):
        return f"{map_sentence(place)} {PALMER_WHAT_IT_IS}"
    s = PALMER_SERIES.get(fips)
    changed = change_sentence(name, s) if s else f"The month-by-month record for {name} is not available today."
    return f"{PALMER_WHAT_IT_IS} {changed}".strip()


def palmer_value(v):
    return f"{hundredths(v):+.2f}, {palmer_words(hundredths(v))}" if is_num(v) else NA


def spell_rows(fips):
    """Rows about the spell the chart shows: how long, and its lowest or highest month (unknown when a month without a
    value cuts it short)."""
    now = PALMER_NOW.get(fips)
    if not now:
        return []
    label = {"dry": "Dry side of normal", "wet": "Wet side of normal", "near": "Near normal"}[now["side"]]
    rows = [(label, count_months(now) + (" in a row" if now["months"] > 1 else ""), False)]
    if now["side"] != "near" and not now.get("open"):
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
        rows = [(f"Palmer index, {month}, state average", palmer_value(PALMER_AVERAGE), False)]
        if not PALMER:
            return panel_html(head, shares_html("pdsi"), rows_html(rows))
        rows += [*spell_rows(STATE_FIPS), *year_ago_row(STATE_FIPS),
                 ("Counties at -3 or lower", f"{sum(1 for v in PALMER.values() if v <= -3)} of {len(PALMER)}", False),
                 ("Counties at +1 or higher", f"{sum(1 for v in PALMER.values() if v >= 1)} of {len(PALMER)}", False)]
        driest = sorted(PALMER, key=lambda f: (PALMER[f], f))
        statewide = value_in(series_of(STATE_FIPS, "pdsi"), PALMER_MONTH)
        note = "The state average counts every county the same."
        if statewide is not None:
            note += f" NOAA's own statewide index, used in How rare is this, was {hundredths(statewide):+.2f}."
        return panel_html(head, shares_html("pdsi"), rows_html(rows), named_counties(f"Driest counties, {month}", driest),
                          named_counties(f"Wettest counties, {month}", driest[::-1]), small_html(note))
    fips = place["fips"]
    v = PALMER.get(fips)
    rows = [(f"Palmer index, {month} (monthly)", palmer_value(v), False)]
    if is_num(v):
        rows += [("County rank", county_rank(fips), False), *spell_rows(fips),
                 *year_ago_row(fips), (f"State average, {month}", palmer_value(PALMER_AVERAGE), False)]
    return panel_html(head, shares_html("pdsi", place), rows_html(rows))


def month_of_spell(now):
    """'Month 17 in a row on the dry side', 'First month on the wet side' or 'At least 4 months near normal'."""
    where = {"dry": "on the dry side", "wet": "on the wet side", "near": "near normal"}[now["side"]]
    if now.get("open"):
        return f"{count_months(now).capitalize()} {where}"
    return f"First month {where}" if now["months"] == 1 else f"Month {now['months']} in a row {where}"


def palmer_hover(place):
    v, now = PALMER.get(place["fips"]), PALMER_NOW.get(place["fips"])
    return [f"County in {PALMER_MONTH_NAME}: {palmer_value(v)}" if is_num(v) else None, month_of_spell(now) if now else None]


def palmer_hover_what():
    return "Palmer index" + (f", map of {day_text(PALMER_MAP_DATE)}" if PALMER_MAP_DATE else "")


def palmer_legend():
    """The legend in plain words: the notebook's note compares the map with the Drought Monitor, another dataset."""
    title = "Palmer index" + (f", {day_text(PALMER_MAP_DATE)}" if PALMER_MAP_DATE else "")
    return legend_items_html(title, "Updated about every 5 days", [(c, l, "box") for c, l in VIEW_CLASSES["pdsi"]])


# ---------------------------------------------------------------- How rare is this: today against the whole record
# The rarity of a month is counted in spells of any season, by the rule above: a drought that stayed this dry for a year
# happened once. The headline, the map and the block of bars in the right card (site/js/features/rare.js) compare the
# same month of each year instead, so every line here that counts the whole record says so ("any month").
def years_text(first, last):
    """'2012' or '1953-1957' from two month keys."""
    return first[:4] if first[:4] == last[:4] else f"{first[:4]}-{last[:4]}"


def rare_record(fips):
    """A place's monthly Palmer index from 1895 to RARE_MONTH, the month the map ranks; None when it has no value then."""
    s = series_of(fips, "pdsi")
    if not s or not RARE_MONTH or value_in(s, RARE_MONTH) is None:
        return None
    return {"first": s["first"], "values": s["values"][:months_apart(s["first"], RARE_MONTH) + 1]}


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
    """The latest value against the whole record: {"value", "side": dry, wet or near, "droughts", "spells": [first index,
    last index] of the spells that went as far as the latest value (for a place near normal, the dry ones that got very
    dry), the one going on included, and unless near normal "every": years of record per such spell, "earlier": the
    years of each such spell before this one, "last": the last month that was this dry (or wet) before this spell}.
    near: within 1 of 0, or in the map's near-normal class, so the chart never calls dry what the map shows as normal."""
    values, value = s["values"], s["values"][-1]
    middle = rare_class(rank_in_history(s, RARE_MONTH)) == RARE_MIDDLE
    side = "near" if middle or abs(value) < PALMER_SPELL_SIZE else "dry" if value < 0 else "wet"
    runs = palmer_spells(values, over_gaps=True)
    droughts = rare_droughts(s, month_after(s["first"], runs[-1][0]) if side == "dry" else None)
    limit = RARE_DRY_PALMER if side == "near" else value

    def as_far(v):
        return v is not None and (v >= limit if side == "wet" else v <= limit)
    spells = [(a, b) for a, b in runs if any(as_far(v) for v in values[a:b + 1])]
    facts = {"value": value, "side": side, "droughts": droughts, "spells": [list(x) for x in spells]}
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


RARE_FACTS = {f: rare_facts(s) for f in [STATE_FIPS] + county_fips() if (s := rare_record(f))}


def list_words(items):
    """'1954', '1954 and 1981', '1901-1902, 1954 and 1981'."""
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"


def earlier_sentence(facts, where=""):
    """When the place was this dry (or wet) in any month before the spell going on now; nothing for one near normal.
    where: " in Missouri", for a paragraph that has spoken of counties."""
    if facts["side"] == "near":
        return ""
    word, earlier = facts["side"], facts["earlier"]
    if not earlier:      # record_sentence says it for a drought that is the deepest of the record
        deepest = facts["droughts"] and facts["droughts"][0].get("now")
        return "" if deepest else f" Before this spell, no month since {RARE_FIRST_YEAR} was this {word}{where}."
    if len(earlier) <= RARE_FEW:
        return f" Earlier months this {word}{where} came only in {list_words(earlier)}."
    return f" Before this spell, the last month this {word}{where} was {month_name(facts['last'])}."


def record_sentence(facts):
    """The deepest drought before the one going on now, and whether this one has gone deeper."""
    past = [d for d in facts["droughts"] if not d.get("now")]
    if not past:
        return ""
    reached = f"reached {past[0]['low']:+.2f} in {month_name(past[0]['low_month'])}."
    if facts["droughts"][0].get("now"):
        return f" The drought going on now is the deepest since {RARE_FIRST_YEAR}. The next deepest {reached}"
    return f" The deepest drought {reached}"


def no_rare_value(place):
    """For a place without a record, or whose newest month NOAA has not published yet."""
    if not RARE_MONTH or not series_of(place_fips(place), "pdsi"):
        return f"NOAA has no long Palmer record for {place_name(place)} yet. See Sources."
    return f"NOAA has no Palmer index for {place_name(place)} for {month_name(RARE_MONTH)} yet. See Sources."


def rare_take(place):
    facts = RARE_FACTS.get(place_fips(place))
    if not facts:
        return no_rare_value(place)
    month = MONTHS[int(RARE_MONTH[5:7]) - 1]
    if place is None:
        rare = [f for f in county_fips() if rare_class(rank_in_history(series_of(f, "pdsi"), RARE_MONTH)) == 0]
        every = len(rare) == len(RARE_FACTS) - 1       # all counties with a record
        lead = (f"{'All ' if every else ''}{len(rare)} {'county had one of its' if len(rare) == 1 else 'counties had one of their'} "
                f"driest 5% of {month}s since {RARE_FIRST_YEAR}{'' if every else f', centered on {region_name(rare)}'}." if rare
                else f"No county had one of its driest 5% of {month}s since {RARE_FIRST_YEAR}.")
        return lead + earlier_sentence(facts, " in Missouri")
    name = place["county_name"]
    if facts["side"] == "near":
        return f"A {month} like this is not rare in {name}." + record_sentence(facts)
    return (earlier_sentence(facts) + record_sentence(facts)).strip()


def rare_card(place):
    """The right card: where the latest month ranks among the same month of every year, for the Palmer index and for
    precipitation (f_rare.py's ranks), and how many spells since 1895 got this dry or wet, as the chart draws them. The
    label of the first row is fixed: headline.js finds the row by it."""
    fips = place_fips(place)
    head = head_html(f"How rare is this {'for' if place is None else 'in'} {place_name(place)}")
    if fips not in RARE_FACTS:
        return panel_html(head, empty_html(no_rare_value(place)))
    facts, pdsi = RARE_FACTS[fips], series_of(fips, "pdsi")
    rank, record = rank_in_history(pdsi, RARE_MONTH), driest_on_record(pdsi, RARE_MONTH)
    rows = [(f"Palmer index, {short_month(RARE_MONTH)}", f"{hundredths(facts['value']):+.2f}, {rank_text(rank)}", is_rare_dry(rank)),
            (f"Driest {short_month(RARE_MONTH)[:3]} since {RARE_FIRST_YEAR}", f"{record[0]} ({hundredths(record[1]):+.2f})", False)]
    for series, months in (("pcp3", 3), ("pcp12", 12)):
        total, total_rank = value_in(series_of(fips, series), RARE_MONTH), rank_in_history(series_of(fips, series), RARE_MONTH)
        rows.append((f"{months}-month precipitation", f"{inches(total)}, {rank_text(total_rank)}" if is_num(total) else NA,
                     is_rare_dry(total_rank)))
    if facts["side"] != "near":
        rows.append((f"Spells this {facts['side']}, any month", f"{len(facts['spells'])}, with this one", False))
    rule = small_html(RED_RULE) if any(r[2] for r in rows) else ""
    return panel_html(head, rows_html(rows), rule)


def rare_hover(place):
    """The county's rank (the line of the map view's file, which the headline shows too) and its value."""
    facts = RARE_FACTS.get(place["fips"])
    if not facts:
        return [no_rare_value(place).replace(" See Sources.", "")]
    return [EXTRA_FILES[f"views/{RARE_VIEW}.json"]["hover"][place["fips"]], f"Palmer index {palmer_value(facts['value'])}"]


def rare_chart_facts():
    """dock/rare.json: what the chart of the long record says about each place (its values are in charts/rare_palmer.json,
    f_rare.py): rare_facts with at most RARE_NAMED droughts and "earlier" only where the chart names them. "average": the
    county average the Palmer index view shows for the same month, so the note can tell the two statewide numbers
    apart."""
    places = {}
    for fips, facts in RARE_FACTS.items():
        start = months_apart(f"{RARE_FIRST_YEAR}-01", series_of(fips, "pdsi")["first"])   # the chart file's first month
        places[fips] = {k: v for k, v in facts.items() if k not in ("earlier", "last")}
        places[fips].update(droughts=facts["droughts"][:RARE_NAMED], spells=[[a + start, b + start] for a, b in facts["spells"]])
        if len(facts.get("earlier", [])) <= RARE_FEW and "earlier" in facts:
            places[fips]["earlier"] = facts["earlier"]
    return {"average": PALMER_AVERAGE if PALMER_MONTH == RARE_MONTH else None, "places": places}


# ---------------------------------------------------------------- onto the page
add_file("dock/pdsi.json", palmer_chart_file())
add_file("dock/rare.json", rare_chart_facts())
tailor_view("pdsi", take=palmer_take, numbers=palmer_numbers, hover=palmer_hover, hover_what=palmer_hover_what())
tailor_view("rare", take=rare_take, numbers=rare_card, hover=rare_hover,
            hover_what=f"Palmer index, {month_name(RARE_MONTH)}" if RARE_MONTH else "Palmer index")
for _row in LEGEND_ROWS:
    if _row["view_key"] == "pdsi":
        _row["html"] = palmer_legend()
