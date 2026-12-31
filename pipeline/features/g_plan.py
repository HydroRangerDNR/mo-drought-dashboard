# ---------------------------------------------------------------- Plan indices: the view's own words and chart data
# The paragraph, the hover lines and the data of the bottom chart (site/js/dock/plan.js) of the "Plan indices" view.
# The same file, dock/plan.json, feeds the "How does this work?" window (site/js/features/plan.js), so neither applies
# a trigger value: every phase, count and trigger text they show is worked out here, from the rows of f_scorecard.py.
#
# The view's color is a judgment of this dashboard (the middle phase of a county's primary indices), so this file also
# works out what that judgment changes: the counties in each phase had the highest or the lowest index decided.

# The primary indices in the order of scorecard_rows and Table E1. `name` is for headings, `label` for a sentence,
# `short` for a small space; `triggers` are the values of Table E1 that point to Phases 0 to 4, as printed there, with
# the minus signs its Phase 4 column leaves out (see the readings at the top of f_scorecard.py).
PLAN_INDICES = [
    {"key": "usdm", "name": "U.S. Drought Monitor", "label": "the Drought Monitor", "short": "Drought Monitor",
     "triggers": ["None", "D0", "D1", "D2", "D3 or D4"]},
    {"key": "spi", "name": "Precipitation index, 3 months", "label": "precipitation", "short": "Precipitation",
     "triggers": ["Above -0.50", "-0.50 to -0.99", "-1.00 to -1.49", "-1.50 to -1.99", "-2.00 or lower"]},
    {"key": "pdsi", "name": "Palmer index", "label": "the Palmer index", "short": "Palmer",
     "triggers": ["Above -0.50", "-0.50 to -1.49", "-1.50 to -2.99", "-3.00 to -3.99", "-4.00 or lower"]},
    {"key": "cmi", "name": "Crop Moisture Index", "label": "the crop moisture index", "short": "Crop Moisture",
     "triggers": ["Above 0.00", "0.00 to -0.99", "-1.00 to -1.99", "-2.00 to -2.99", "-3.00 or lower"]},
    {"key": "flow", "name": "Streamflow percentile, 28 days", "label": "streamflow", "short": "Streamflow",
     "triggers": ["Above 25", "10 to 25", "6 to 9", "2 to 5", "Below 2"]},
]


def plan_missing_why(row):
    """Why an index is skipped, in a few words."""
    if row["words"] == PLAN_CMI_NOTE:
        return PLAN_CMI_NOTE
    if row["value"] == "No streamgage":
        return "no streamgage in the county"
    if "10 years" in row["words"]:
        return "too little streamgage record"
    return "no value now"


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
        "lower_of_two": sum(p[len(p) // 2] > middle_phase(p) for p in PLAN_SEEN),
    }})


# ---------------------------------------------------------------- the paragraph
def plan_and(words):
    """['a', 'b', 'c'] -> 'a, b and c'."""
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def plan_points(fips, phase, how):
    """'the Palmer index and streamflow point highest (Phase 2)'"""
    labels = [i["label"] for i, r in zip(PLAN_INDICES, PLAN_ROWS[fips]) if r["phase"] == phase]
    return f"{plan_and(labels)} {'points' if len(labels) == 1 else 'point'} {how} (Phase {phase})"


def plan_state_take():
    """Where the phases are highest, and how often the indices of a county disagree."""
    if not PLAN_SEEN:
        return "No primary index has a value yet."
    phase_of = {c["fips"]: middle_phase(plan_phases(c["fips"])) for c in COUNTIES}
    top = max(p for p in phase_of.values() if p is not None)
    # Phase 4 is often one or two counties, too few for a part of the state: Phases 3 and 4 are taken together.
    high = [f for f, p in phase_of.items() if p is not None and p >= min(top, 3)]
    where = f"The phases are highest in {region_name(high)}. " if top else ""
    if not PLAN_APART:
        return where + "In no county are the indices two or more phases apart."
    return where + f"In {PLAN_APART} of {len(COUNTIES)} counties, the indices are two or more phases apart."


def plan_county_take(place):
    """Which index points highest and which lowest, and how the county's phase compares with the others."""
    phases = plan_phases(place["fips"])
    if not phases:
        return "No primary index has a value for this county yet."
    if len(phases) == 1:
        text = "Only one of the plan's five primary indices has a value here."
    elif phases[0] == phases[-1]:
        text = f"All {len(phases)} indices with a value point to the same phase."
    else:
        text = f"{plan_points(place['fips'], phases[-1], 'highest')}; {plan_points(place['fips'], phases[0], 'lowest')}."
        text = text[0].upper() + text[1:]
    higher = sum(middle_phase(p) > middle_phase(phases) for p in PLAN_SEEN)
    others = "No county points" if not higher else "1 county points" if higher == 1 else f"{higher} counties point"
    return f"{text} {others} to a higher phase."


# ---------------------------------------------------------------- the hover box
def plan_hover(place):
    """How many indices agree with the county's color, and which point elsewhere. (The page writes the phase itself.)"""
    phases = plan_phases(place["fips"])
    if not phases:
        return ["No primary index has a value yet"]
    mine = middle_phase(phases)
    agree = phases.count(mine)
    lines = [f"Middle of {len(phases)} indices; {agree} {'points' if agree == 1 else 'point'} to this phase"
             if len(phases) > 1 else "The only index with a value"]
    for word, other in (("Higher", lambda p: p > mine), ("Lower", lambda p: p < mine)):
        names = [i["short"] for i, r in zip(PLAN_INDICES, PLAN_ROWS[place["fips"]]) if r["phase"] is not None and other(r["phase"])]
        if names:
            lines.append(f"{word}: {', '.join(names)}")
    return lines


PLAN_NEWEST = max([str(d) for d in [DM_NOW] + [g["end"] for g in PLAN_FLOW] if d], default=None)   # the newest value's day
tailor_view("plan", take=lambda place: plan_state_take() if place is None else plan_county_take(place),
            hover=plan_hover, hover_what="Plan indices" + (f", to {day_text(PLAN_NEWEST)}" if PLAN_NEWEST else "")
            + ". Not a declaration.")
