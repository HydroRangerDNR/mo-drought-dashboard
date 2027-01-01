# ---------------------------------------------------------------- Reservoirs: the paragraph, hover words and chart data
# The bottom chart (site/js/dock/res.js) shows every lake as a tank statewide, and the last 13 months of a county's own
# lakes. Everything here comes from the numbers of f_reservoirs.py, so the chart, the card and the map agree.

from itertools import takewhile

# Where the lakes lie, for the paragraph: (words that end "The lowest lakes are ...", lake ids).
LAKE_AREAS = [
    ("on the White River along the Arkansas line", ("table_rock", "bull_shoals", "norfork")),
    ("in the Osage River basin in southwest Missouri", ("stockton", "pomme_de_terre", "truman")),
    ("in northern Missouri and just over the Iowa line", ("smithville", "long_branch", "mark_twain", "rathbun")),
    ("in southeast Missouri", ("clearwater", "wappapello")),
]
LOW_FEET = -2      # feet: the map's class "within 2 ft of normal" ends here
NEAREST_LAKES = 6  # the most lakes the chart can show on a phone, where 13 tanks do not fit


def and_list(words):
    """'A', 'A and B' or 'A, B and C'."""
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} and {words[-1]}"


def low_sentence():
    """The part of the state with the lowest lake, and the lowest lakes there. The list ends at the first lake of another
    area, so that no lake left out is lower than one it names."""
    ranked = sorted((n for n in RES_NUMBERS if n["feet"] is not None), key=lowest_lakes_first)
    if not ranked:
        return "No lake level can be compared with normal pool today."
    low = [n for n in ranked if n["feet"] < LOW_FEET]
    if not low:
        return "No lake is more than 2 ft below its normal pool."
    words, ids = next(area for area in LAKE_AREAS if low[0]["lake"]["id"] in area[1])
    tied = [n["lake"] for n in low if n["feet"] == low[0]["feet"]]
    if any(lake["id"] not in ids for lake in tied):      # equally low in two parts of the state
        return (f"{len(tied)} lakes are equally low, in several parts of the state." if len(tied) > 3 else
                f"The lowest lakes are {and_list([lake['short'] for lake in tied])}.")
    here = [n["lake"]["short"] for n in takewhile(lambda n: n["lake"]["id"] in ids, low)]
    return f"The lowest {'lake is' if len(here) == 1 else 'lakes are'} {words}: {and_list(here)}."


def year_sentence():
    """How many lakes were below normal pool a year ago and are now, over the lakes with both numbers."""
    pairs = [(n["feet"] < 0, n["feet_year_ago"] < 0) for n in RES_NUMBERS if n["feet"] is not None and n["feet_year_ago"] is not None]
    if not pairs:
        return ""
    now, then = sum(a for a, _ in pairs), sum(b for _, b in pairs)
    return f" A year ago {then} of these {len(pairs)} lakes {'was' if then == 1 else 'were'} below normal pool. Now {now} {'is' if now == 1 else 'are'}."


def moved(n):
    """'It fell 0.5 ft in the last 30 days.'"""
    change = n["month_change"]
    if change is None:
        return ""
    return " It did not change in the last 30 days." if change == 0 else (
        f" It {'fell' if change < 0 else 'rose'} {abs(change):.1f} ft in the last 30 days.")


def lake_state(n):
    """How long a lake has been low, for a county's paragraph."""
    name = n["lake"]["name"]
    if n["pool"] is None:
        return f"{name} has no recent reading."
    if not n["compared"]:
        return f"Ameren Missouri lowers {name} each winter on a schedule, so it is not compared with a normal pool."
    if n["feet"] is None:
        return f"{name} is at {n['pool']:.1f} ft above sea level. Its normal pool is not available today."
    if n["since"]:
        return f"{name} has been below its normal pool since {since_text(n['since'])}."
    return f"{name} is {'at' if n['feet'] == 0 else 'above'} its normal pool."


def lake_sentences(n):
    """All a county's paragraph says about its one lake: how long it has been low, which way it goes, a year ago."""
    year = "" if n["feet_year_ago"] is None else f" A year ago it was {low_first(vs_normal_text(n['feet_year_ago']))}."
    return f"{lake_state(n)}{moved(n)}{year}"


def res_take(place):
    """A county without a lake: the dams upstream where the Missouri River touches it, else how long its nearest lake has
    been low. (Which lake is nearest, and its level, are in the chart's title and the card.)"""
    if RES_NEWEST is None:
        return "Reservoir levels are not available today."
    if place is None:
        return low_sentence() + year_sentence()
    lakes = county_lakes(place)
    if len(lakes) == 1:
        return lake_sentences(lakes[0])
    if lakes:
        return " ".join(lake_state(n) for n in lakes)
    full, _ = system_shares()
    if place["fips"] in MISSOURI_RIVER_COUNTIES and full is not None:
        return ("Six dams upstream, from Montana to South Dakota, help feed the Missouri River here. Their storage for dry "
                f"years is {'full' if full >= 100 else f'{round(full)}% full'}.")
    return lake_state(lakes_by_distance(place)[0][1]) + " It is the nearest lake on the map."


def lake_hover(n, sep=":"):
    """'Table Rock Lake: 6.7 ft below normal pool'."""
    if n["pool"] is None:
        words = "no recent reading"
    elif n["feet"] is None:
        words = f"{n['pool']:.1f} ft, {'normal pool not available' if n['compared'] else 'not compared with normal'}"
    else:
        words = low_first(vs_normal_text(n["feet"]))
    return f"{n['lake']['name']}{sep} {words}"


def res_hover(place):
    lakes = county_lakes(place)
    if lakes:
        return [lake_hover(n) for n in lakes]
    return ["No lake on the map is in this county", f"Nearest: {lake_hover(lakes_by_distance(place)[0][1], ',')}"]


tailor_view("res", take=res_take, hover=res_hover,
            hover_what=f"Reservoir levels, {day_text(RES_NEWEST.astimezone(CENTRAL))}" if RES_NEWEST else "Reservoir levels")


# ---------------------------------------------------------------- the chart's file
def rounded(v, digits=1):
    return round(v, digits) if is_num(v) else None


def lake_entry(n):
    """One tank of the chart: the numbers of the card and the pop-up, plus the storage in acre-feet."""
    record = n["record"]
    shown = n["conservation"] is not None
    storage, top = storage_and_top(record)
    return {"id": n["lake"]["id"], "name": n["lake"]["name"], "short": n["lake"]["short"], "compared": n["compared"],
            "class": n["class"], "pool": rounded(n["pool"], 2), "normal": rounded(normal_today(record), 1) if n["feet"] is not None else None,
            "feet": n["feet"], "change_7_days": n["change"], "since": n["since"],
            "since_text": since_text(n["since"]) if n["since"] else None,
            "full": rounded(n["conservation"], 2), "flood": rounded(n["flood"], 2),
            "storage": acre_feet(storage) if shown else None,
            "lowest_storage": acre_feet(record["conservation_bottom"]) if shown else None,
            "full_storage": acre_feet(top) if shown else None}


def system_entry():
    full, flood = system_shares()
    if full is None:
        return None
    return {"date": SYSTEM_DATE, "full": rounded(full, 2), "flood": rounded(flood, 2), "storage": million_af(SYSTEM_DAYS[SYSTEM_DATE]),
            "full_storage": million_af(SYSTEM_ZONES["flood_base"]), "lowest_storage": million_af(SYSTEM_ZONES["permanent_top"])}


def lake_days(n):
    """13 months of the pool and the normal pool of a lake and the feet between them, rounded as on the card, one value
    per day (None = no reading)."""
    first_day, pools, normals = dt.date.fromisoformat(RES_FIRST_DAY), n["record"]["pool_days"], n["record"].get("normal_days") or {}
    feet = {day: feet_from_normal(pool, normals.get(day)) for day, pool in pools.items()}
    return {"pool": series_for_days(pools, first_day, feet_2),
            "normal": series_for_days(normals, first_day, feet_2) if n["compared"] else None,
            "feet": series_for_days(feet, first_day, tenths) if n["compared"] else None}


def county_entry(place):
    """The lakes a county's chart draws: its own, or the nearest ones with the miles to the first."""
    lakes = county_lakes(place)
    if lakes:
        return {"lakes": [n["lake"]["id"] for n in lakes]}
    near = lakes_by_distance(place)[:NEAREST_LAKES]
    return {"near": [n["lake"]["id"] for _, n in near], "miles": round(near[0][0])}


# Always written, without lakes when none has a recent reading, so that the chart can say so.
add_file("dock/res.json", {
    "date": RES_NEWEST.astimezone(CENTRAL).date().isoformat(), "start": RES_FIRST_DAY,
    "lakes": [lake_entry(n) for n in sorted(RES_NUMBERS, key=lowest_lakes_first)],
    "system": system_entry(),
    "days": {n["lake"]["id"]: lake_days(n) for n in RES_NUMBERS if n["pool"] is not None},
    "counties": {c["fips"]: county_entry(c) for c in COUNTIES}} if RES_NEWEST else {"lakes": [], "counties": {}})
