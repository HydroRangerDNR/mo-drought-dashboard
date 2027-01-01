# ---------------------------------------------------------------- Plan indices: the view's own words and chart data
# The paragraph, the hover lines and the data of the bottom chart (site/js/dock/plan.js) of the "Plan indices" view.
# The same file, dock/plan.json, feeds the "How does this work?" window (site/js/features/plan.js), so neither applies
# a trigger value: every phase, count and trigger text they show is worked out here, from the rows of f_scorecard.py.
#
# The view's color is a judgment of this dashboard (the middle phase of a county's primary indices), so this file also
# works out what that judgment changes: the counties in each phase had the highest or the lowest index decided.

# The primary indices in the order of scorecard_rows and Table E1. `name` is for headings, `label` for a sentence,
# `short` for a small space; `measures` says in plain words what the index is (after the descriptions in Table E1);
# `triggers` are the values of Table E1 that point to Phases 0 to 4, as printed there, with the minus signs its Phase 4
# column leaves out (see the readings at the top of f_scorecard.py) and "No drought" for its "No condition".
PLAN_INDICES = [
    {"key": "usdm", "name": "U.S. Drought Monitor", "label": "the Drought Monitor", "short": "Drought Monitor",
     "measures": "Weekly map of drought, drawn from many kinds of data",
     "triggers": ["No drought", "D0", "D1", "D2", "D3 or D4"]},
    {"key": "spi", "name": "Precipitation index, 3 months", "label": "precipitation", "short": "Precipitation",
     "measures": "Rain and snow over 3 months against the average",
     "triggers": ["Above -0.50", "-0.50 to -0.99", "-1.00 to -1.49", "-1.50 to -1.99", "-2.00 or lower"]},
    {"key": "pdsi", "name": "Palmer index", "label": "the Palmer index", "short": "Palmer",
     "measures": "Long-term dryness, from temperature, rain and soil",
     "triggers": ["Above -0.50", "-0.50 to -1.49", "-1.50 to -2.99", "-3.00 to -3.99", "-4.00 or lower"]},
    {"key": "cmi", "name": "Crop Moisture Index", "label": "the crop moisture index", "short": "Crop Moisture",
     "measures": "Short-term moisture for crops",
     "triggers": ["Above 0.00", "0.00 to -0.99", "-1.00 to -1.99", "-2.00 to -2.99", "-3.00 or lower"]},
    {"key": "flow", "name": "Streamflow percentile, 28 days", "label": "streamflow", "short": "Streamflow",
     "measures": "28 days of flow ranked among past years; 0 is lowest",
     "triggers": ["Above 25", "10 to 25", "6 to 9", "2 to 5", "Below 2"]},
]


def plan_missing_why(row):
    """Why an index is skipped, in a few words."""
    return "no streamgage in the county" if row["value"] == "No streamgage" else row["words"] or "no value now"


def plan_chart_row(row):
    """One index of one county for the chart and the window."""
    if row["phase"] is None:
        return {"phase": None, "why": plan_missing_why(row)}
    return {"phase": row["phase"], "value": row["value"], "words": row["words"],
            "when": row["when"].removeprefix(f"{PLAN_SPI_ROW} months, ")}           # the index's name says "3 months"


PLAN_ROWS = {c["fips"]: [plan_chart_row(r) for r in scorecard_rows(c)[0]] for c in COUNTIES}


def plan_phases(fips):
    """The phases of a county's indices that have a value, lowest first."""
    return sorted(r["phase"] for r in PLAN_ROWS[fips] if r["phase"] is not None)


PLAN_SEEN = [p for p in (plan_phases(c["fips"]) for c in COUNTIES) if p]      # counties with at least one value


def plan_counts(phases):
    """Counties in each of Phases 0 to 4."""
    phases = list(phases)
    return [phases.count(p) for p in range(len(PLAN_PHASES))]


def plan_index_summary(i):
    """Statewide, one index: counties it puts in each phase, counties without a value, and in how many it points to a
    higher or a lower phase than the middle, which is the map's color."""
    pairs = [(rows[i]["phase"], middle_phase([r["phase"] for r in rows])) for rows in PLAN_ROWS.values()]
    have = [(p, middle) for p, middle in pairs if p is not None]
    return {"counts": plan_counts(p for p, _ in have), "missing": len(pairs) - len(have),
            "higher": sum(p > middle for p, middle in have), "lower": sum(p < middle for p, middle in have)}


def plan_without(key):
    """What the map would show had no county a value for one index: the counties in each phase, and how many would come
    out higher than now. (The window uses it to say what a missing streamgage can do.)"""
    i = [index["key"] for index in PLAN_INDICES].index(key)
    now = [middle_phase([r["phase"] for r in rows]) for rows in PLAN_ROWS.values()]
    then = [middle_phase([r["phase"] for r in rows[:i] + rows[i + 1:]]) for rows in PLAN_ROWS.values()]
    return {"counts": plan_counts(then), "raised": sum(b is not None and b > a for a, b in zip(now, then) if a is not None)}


PLAN_APART = sum(p[-1] - p[0] >= 2 for p in PLAN_SEEN)      # counties whose indices are two or more phases apart
PLAN_STATE = [plan_index_summary(i) for i in range(len(PLAN_INDICES))]
add_file("dock/plan.json", {
    "phases": [{"color": color, "text": text, "name": name} for (color, name), text in zip(PLAN_PHASES, PLAN_PHASE_TEXT)],
    "indices": PLAN_INDICES,
    "counties": PLAN_ROWS,                  # fips -> one row per index
    "statewide": {
        "indices": PLAN_STATE,
        "rules": {"highest": plan_counts(p[-1] for p in PLAN_SEEN),
                  "middle": plan_counts(middle_phase(p) for p in PLAN_SEEN),
                  "lowest": plan_counts(p[0] for p in PLAN_SEEN)},
        "no_value": len(COUNTIES) - len(PLAN_SEEN),
        "apart": PLAN_APART,
        # Counties with two different phases in the middle, where the lower one is used.
        "lower_of_two": sum(middle_name(p) == "Lower middle" for p in PLAN_SEEN),
        "without_flow": plan_without("flow"),
    }})


# ---------------------------------------------------------------- the paragraph
def plan_and(words):
    """['a', 'b', 'c'] -> 'a, b and c'."""
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def plan_who(fips, phase, one, many):
    """The indices of a county that point to one phase, with the verb: 'the Drought Monitor and streamflow point'."""
    labels = [i["label"] for i, r in zip(PLAN_INDICES, PLAN_ROWS[fips]) if r["phase"] == phase]
    return f"{plan_and(labels)} {one if len(labels) == 1 else many}"


def plan_where(fips_list):
    """Where a set of counties lies: 'in southwest Missouri'. region_name() goes by their average position and would call
    a band across the whole state 'south-central', so a set that reaches from the west to the east is named by its ends."""
    by_lon = sorted((BY_FIPS[f] for f in fips_list), key=lambda c: c["cx"])
    first, last = by_lon[0], by_lon[-1]
    region = region_name(fips_list)
    if "west" not in region_name([first["fips"]]) or "east" not in region_name([last["fips"]]):
        return f"in {region}"
    part = {"north": "northern ", "south": "southern "}.get(region[:5], "")
    return f"across {part}Missouri, from {first['county_name'].removesuffix(' County')} to {last['county_name']}"


def plan_state_take():
    """Where the phases are highest, and how often the indices of a county disagree."""
    if not PLAN_SEEN:
        return "No primary index has a value yet."
    phase_of = {c["fips"]: middle_phase(plan_phases(c["fips"])) for c in COUNTIES}
    top = max(p for p in phase_of.values() if p is not None)
    # Phase 4 is often one or two counties, too few for a part of the state: Phases 3 and 4 are taken together.
    high = [f for f, p in phase_of.items() if p is not None and p >= min(top, 3)]
    same = len(set(phase_of.values())) == 1
    where = f"The middle index points to Phase {top} in every county. " if top and same else f"The phases are highest {plan_where(high)}. " if top else ""
    if not PLAN_APART:
        return where + "In no county are the indices two or more phases apart."
    return where + f"In {PLAN_APART} of {len(COUNTIES)} counties, the indices are two or more phases apart."


def plan_county_take(place):
    """What Phase 0 means, the index farthest from the middle, and how the county's phase compares with the others. (The
    chart shows the rest.)"""
    fips = place["fips"]
    phases = plan_phases(fips)
    if not phases:
        return "No primary index has a value for this county yet."
    mine, low, high = middle_phase(phases), phases[0], phases[-1]
    meaning = "" if mine else "In the plan, Phase 0 means no drought conditions. "
    if len(phases) == 1:
        text = "Only one of the plan's five primary indices has a value here."
    elif low == high:
        text = f"{'Both' if len(phases) == 2 else f'All {len(phases)}'} indices with a value point to the same phase."
    elif high - mine == mine - low:         # as far above the middle as below it
        text = (f"{plan_who(fips, high, 'points', 'point')} highest (Phase {high}); "
                f"{plan_who(fips, low, 'points', 'point')} lowest (Phase {low}).")
    else:
        far = high if high - mine > mine - low else low
        text = f"{plan_who(fips, far, 'is', 'are')} farthest from the middle, at Phase {far}."
    higher = sum(middle_phase(p) > mine for p in PLAN_SEEN)
    others = "No county points" if not higher else "1 county points" if higher == 1 else f"{higher} counties point"
    return f"{meaning}{text[0].upper()}{text[1:]} {others} to a higher phase."


# ---------------------------------------------------------------- the hover box
def plan_hover(place):
    """How many indices agree with the county's color, and which point elsewhere. (The page writes the phase itself.)"""
    phases = plan_phases(place["fips"])
    if not phases:
        return ["No primary index has a value yet"]
    mine = middle_phase(phases)
    agree = phases.count(mine)
    lines = [f"{middle_name(phases)} of {len(phases)} indices; {agree} {'points' if agree == 1 else 'point'} to this phase"
             if len(phases) > 1 else "The only index with a value"]
    for word, other in (("Higher", lambda p: p > mine), ("Lower", lambda p: p < mine)):
        names = [i["short"] for i, r in zip(PLAN_INDICES, PLAN_ROWS[place["fips"]]) if r["phase"] is not None and other(r["phase"])]
        if names:
            lines.append(f"{word}: {', '.join(names)}")
    return lines


# The indices are of different ages: monthly values, a weekly map and daily flows. The hover box gives the whole span.
PLAN_MONTHS = [m for m in (PALMER_MONTH, PLAN_NCEI.get("month")) if m]
PLAN_DAYS = [str(d) for d in [DM_NOW] + [g["end"] for g in PLAN_FLOW] if d]
PLAN_SPAN = " to ".join([MONTHS[int(m[5:7]) - 1][:3] for m in sorted(PLAN_MONTHS)[:1]] + [day_text(d) for d in sorted(PLAN_DAYS)[-1:]])
tailor_view("plan", take=lambda place: plan_state_take() if place is None else plan_county_take(place),
            hover=plan_hover, hover_what="Plan indices" + (f", {PLAN_SPAN}" if PLAN_SPAN else "") + ". Not a declaration.")
