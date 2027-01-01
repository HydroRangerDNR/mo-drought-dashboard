# ---------------------------------------------------------------- How rare is this (GitHub feature F5, Dec 22, 2026)
# A Drought tab map view that answers "how does today compare with every year since 1895?" for each county and
# statewide. It ranks the latest month's Palmer index, and the 3-month and 12-month precipitation totals, against the
# same month of every year since 1895 (NOAA NCEI Climate at a Glance, the service the notebook already uses for its
# Palmer values). g_palmer.py writes the view's paragraph and numbers.
#
# The long histories change only when NOAA publishes a new month (about the 7th of each month). Every day one tiny
# request asks NOAA for its newest month; the 348 history requests run only when that month is newer than the cached
# history, or when the cached history is 30 days old.

RARE_VIEW = "rare"
RARE_CAG = "https://www.ncei.noaa.gov/access/monitoring/climate-at-a-glance"
RARE_FIRST_YEAR = 1895                  # the first year of NOAA's county and statewide records
RARE_STATE_CODE = "23"                  # Missouri in NOAA's climate division numbering (not the Census code 29)
RARE_SERIES = {"pdsi": "pdsi/1",        # our name -> NOAA parameter / months in each value
               "pcp3": "pcp/3",         # precipitation total of the 3 months ending in the month of the key
               "pcp12": "pcp/12"}       # precipitation total of the 12 months ending in the month of the key
RARE_HISTORY_DAYS = 30
RARE_TIME_BUDGET = 15 * 60              # seconds for the 348 history requests; about 90 when the service is well
RARE_DRY_PALMER = -3                    # "very dry" in palmer_words; the chart shades statewide spells at or below it
RARE_DRY_MONTHS = 3                     # a spell must last this many months in a row to be shaded
RARE_SAME_DROUGHT_MONTHS = 12           # spells closer together than this share one label (1953-1957 is one drought)
# Percent of years as dry or drier -> class. The same classes and colors as the Soil moisture view, so the two
# Drought tab maps read the same way (design K has four dry shades, so the driest 2% cannot have a shade of its own).
RARE_CLASSES = [("#6B3D08", "Driest 5%"), ("#A0652A", "5th-10th"), ("#CFA15F", "10th-20th"), ("#EAD8AE", "20th-30th"),
                ("#D9D9D9", "30th-70th (near normal)"), ("#9FD39A", "Wetter than 70th")]
RARE_CLASS_TOPS = [5, 10, 20, 30, 70]   # upper edge of each class but the last, in percent of years
RARE_CHART_NOTE = "Shaded: Missouri at -3 or lower for 3+ months."


# ---------------------------------------------------------------- downloads
def rare_cag_url(fips, series, first_year, last_year):
    """NOAA Climate at a Glance time series of one place, every month of the years asked for."""
    place = f"statewide/time-series/{RARE_STATE_CODE}" if fips == STATE_FIPS else f"county/time-series/MO-{fips[2:]}"
    return f"{RARE_CAG}/{place}/{RARE_SERIES[series]}/0/{first_year}-{last_year}/data.json"


def month_key(year, month):
    return f"{year:04d}-{month:02d}"


def month_after(first, n):
    """The month key n months after first (n may be negative)."""
    year, month = int(first[:4]), int(first[5:7]) - 1 + n
    return month_key(year + month // 12, month % 12 + 1)


def months_apart(a, b):
    """How many months b is after a."""
    return (int(b[:4]) - int(a[:4])) * 12 + int(b[5:7]) - int(a[5:7])


def months_between(first, last):
    """Every month key from first to last, both included."""
    return [month_after(first, n) for n in range(months_apart(first, last) + 1)]


def cag_values(url):
    """{"YYYY-MM": value} from a Climate at a Glance answer. NOAA keys months as "YYYYMM" and marks a missing value
    as -99 or lower (the notebook's fetch_palmer rule)."""
    found = {}
    for ym, v in (http_get(url, timeout=60).get("data") or {}).items():
        value = v.get("value") if isinstance(v, dict) else v
        if value is not None and float(value) > -99:
            found[f"{ym[:4]}-{ym[4:]}"] = float(value)
    return found


def noaa_newest_month():
    """The newest month of NOAA's Missouri Palmer index. NOAA refuses (HTTP 404) a range that ends in a year with no
    values yet, which is every January until January's values come out in early February, so last year is asked
    then."""
    for year in (TODAY.year, TODAY.year - 1):
        try:
            found = cag_values(rare_cag_url(STATE_FIPS, "pdsi", year, year))
        except ValueError:      # http_get's answer to a refused request
            continue
        if found:
            return max(found)
    raise ServiceUnavailable(RARE_CAG, "no Palmer values for this year or last year")


def rare_cag_series(fips, series, last_year):
    """One place's series as {"first": "YYYY-MM", "values": [one value per month, None where NOAA has none]}."""
    found = cag_values(rare_cag_url(fips, series, RARE_FIRST_YEAR, last_year))
    if not found:
        return None
    months = months_between(min(found), max(found))
    return {"first": months[0], "values": [found.get(m) for m in months]}


def download_rare_history(last_year):
    """Palmer index and 3- and 12-month precipitation since 1895 for Missouri and every county: 348 small requests,
    8 at a time (about 90 seconds). A service that answers very slowly is given up on after RARE_TIME_BUDGET and asked again
    the next day; the page keeps the month before."""
    jobs = [(fips, series) for fips in [STATE_FIPS] + county_fips() for series in RARE_SERIES]
    deadline = time.time() + RARE_TIME_BUDGET

    def one(job):
        if time.time() > deadline:
            raise RuntimeError("time budget used up")
        return rare_cag_series(job[0], job[1], last_year)
    places = {}
    for (fips, series), got in parallel(one, jobs):
        if got and not isinstance(got, Exception):
            places.setdefault(fips, {})[series] = got
    complete = [f for f, s in places.items() if f != STATE_FIPS and len(s) == len(RARE_SERIES)]
    if len(complete) < 100 or len(places.get(STATE_FIPS, {})) < len(RARE_SERIES):
        raise ServiceUnavailable(RARE_CAG, f"full histories for only {len(complete)} counties")
    return places


def history_is_current(kept, newest):
    """True when the cached history already has NOAA's newest month and was downloaded less than 30 days ago (so
    any change NOAA makes to past months reaches the site within a month)."""
    return bool(kept and kept.get("fetched") and kept.get("month") == newest
                and (TODAY - to_date(kept["fetched"])).days < RARE_HISTORY_DAYS)


def fetch_rare_history():
    """The cached history while it is current; else a fresh download."""
    newest = noaa_newest_month()
    kept = load_cache("source_rare_history.json")
    if history_is_current(kept, newest):
        return kept
    places = download_rare_history(int(newest[:4]))
    return {"month": newest, "fetched": TODAY.isoformat(), "places": places}


run_source("rare_history", "How rare is this: Palmer index and precipitation since 1895 (NOAA NCEI)",
           fetch_rare_history)
RARE_MONTH = result("rare_history", "month")
RARE_PLACES = result("rare_history", "places", {})
# The notebook asks NOAA for every county's newest value each day. NOAA can correct a month after this history was downloaded,
# and a busy NOAA can leave some counties unanswered. So today's values replace the saved ones, and a county without an
# answer today keeps its saved one: the two Palmer views never show two numbers, or one and none, for a county and month.
if RARE_MONTH and RARE_MONTH == PALMER_MONTH:
    for _fips in county_fips():
        _saved = (RARE_PLACES.get(_fips) or {}).get("pdsi")
        if not _saved or month_after(_saved["first"], len(_saved["values"]) - 1) != RARE_MONTH:
            continue
        if _fips in PALMER:
            _saved["values"][-1] = PALMER[_fips]
        elif _saved["values"][-1] is not None:
            PALMER[_fips] = _saved["values"][-1]


# ---------------------------------------------------------------- ranks against every year since 1895
def place_fips(place):
    return STATE_FIPS if place is None else place["fips"]


def place_name(place):
    return "Missouri" if place is None else place["county_name"]


def series_of(fips, series):
    return (RARE_PLACES.get(fips) or {}).get(series)


def value_in(s, key):
    """The value of a series for one month key, or None."""
    i = months_apart(s["first"], key) if s else -1
    return s["values"][i] if 0 <= i < len(s["values"]) else None


def same_month_values(s, key):
    """{year: value} for the calendar month of key in every year on record."""
    month = int(key[5:7])
    out = {}
    for i, v in enumerate(s["values"] if s else []):
        k = month_after(s["first"], i)
        if int(k[5:7]) == month and v is not None:
            out[int(k[:4])] = v
    return out


def rank_in_history(s, key):
    """(rank from the driest, rank from the wettest, number of years) of the value for key among the same month of
    every year; ties share a rank. None when the month has no value."""
    by_year = same_month_values(s, key)
    v = by_year.get(int(key[:4]))
    if v is None:
        return None
    others = list(by_year.values())
    return 1 + sum(1 for x in others if x < v), 1 + sum(1 for x in others if x > v), len(others)


def percent_as_dry(rank):
    """Percent of years as dry or drier than this one (1 = the driest year on record)."""
    dry, _, n = rank
    return 100 * dry / n


def rare_class(rank):
    """Index into RARE_CLASSES, or None when there is no rank."""
    if rank is None:
        return None
    pct = percent_as_dry(rank)
    return next((i for i, top in enumerate(RARE_CLASS_TOPS) if pct <= top), len(RARE_CLASS_TOPS))


def rank_text(rank):
    """'12th driest' in the drier half, '40th wettest' in the wetter half."""
    if rank is None:
        return NA
    dry, wet, _ = rank
    return f"{ordinal(dry)} driest" if dry <= wet else f"{ordinal(wet)} wettest"


def is_rare_dry(rank):
    """The one red rule of design K: the driest 10%."""
    return rank is not None and percent_as_dry(rank) <= 10


def month_name(key):
    return f"{MONTHS[int(key[5:7]) - 1]} {key[:4]}"


def driest_on_record(s, key):
    """(year, value) of the lowest value for the calendar month of key; the earliest year wins a tie."""
    by_year = same_month_values(s, key)
    if not by_year:
        return None
    year = min(by_year, key=lambda y: (by_year[y], y))
    return year, by_year[year]


# ---------------------------------------------------------------- the right rail
def short_month(key):
    """'Nov 2026'."""
    return f"{dt.date(int(key[:4]), int(key[5:7]), 1):%b %Y}"


def rare_chart_title(place):
    # statewide: NOAA's own statewide series (see the rail); short enough for one line at 1280 px
    title = (f"NOAA statewide Palmer index since {RARE_FIRST_YEAR}" if place is None
             else f"{place['county_name']}: Palmer index since {RARE_FIRST_YEAR}")
    return f'<div style="font-size:12px;font-weight:600;line-height:1.3;color:{INK}">{esc(title)}</div>'


# ---------------------------------------------------------------- the chart: monthly Palmer index since 1895
def dry_spells(s):
    """Runs of RARE_DRY_MONTHS or more months in a row at or below RARE_DRY_PALMER: [(first month, last month)]."""
    spells, start, length = [], None, 0
    for i, v in enumerate(s["values"]):
        if v is not None and v <= RARE_DRY_PALMER:
            start, length = (start if length else month_after(s["first"], i)), length + 1
            continue
        if length >= RARE_DRY_MONTHS:
            spells.append((start, month_after(s["first"], i - 1)))
        length = 0
    if length >= RARE_DRY_MONTHS:
        spells.append((start, month_after(s["first"], len(s["values"]) - 1)))
    return spells


def lowest_between(s, first, last):
    """The lowest value of a series from month first to month last."""
    values = s["values"][months_apart(s["first"], first):months_apart(s["first"], last) + 1]
    return min(v for v in values if v is not None)


def spell_marks(s, spells):
    """Chart marks for the statewide dry spells. Spells less than a year apart are one drought: the first one carries
    the label with all its years (for example "1953-1957") and the others none, so labels do not pile up. Where two
    labels would collide on the narrow chart, the page keeps the one with the lower "priority": the drought with the
    lowest statewide value gets 1, so 1953-1957, 1934, 1901-1902, 1980-1981 and 2012 win over their neighbors."""
    groups = []
    for spell in spells:
        if groups and months_apart(groups[-1][-1][1], spell[0]) < RARE_SAME_DROUGHT_MONTHS:
            groups[-1].append(spell)
        else:
            groups.append([spell])
    lowest = [min(lowest_between(s, a, b) for a, b in group) for group in groups]
    by_severity = sorted(range(len(groups)), key=lambda g: lowest[g])
    marks = []
    for g, group in enumerate(groups):
        first_year, last_year = group[0][0][:4], group[-1][1][:4]
        label = first_year if first_year == last_year else f"{first_year}-{last_year}"
        for i, (start, end) in enumerate(group):
            # months as "YYYY-MM": the page shades from the start of the first month to the end of the last
            mark = {"from": start, "to": end, "label": label if i == 0 else ""}
            if i == 0:
                mark["priority"] = by_severity.index(g) + 1
            marks.append(mark)
    return marks


def rare_chart():
    """Monthly Palmer index for every place, one value per month from January 1895 to the latest month."""
    months = months_between(f"{RARE_FIRST_YEAR}-01", RARE_MONTH)
    places = {}
    for fips in [STATE_FIPS] + county_fips():
        s = series_of(fips, "pdsi")
        if s:
            places[fips] = {"Palmer index": [value_in(s, m) for m in months]}
    statewide = series_of(STATE_FIPS, "pdsi")
    marks = spell_marks(statewide, dry_spells(statewide)) if statewide else []
    # NOAA's two decimals, so the tooltip ("Nov 1953", "Palmer index: -6.29") reads as the rail does; the file is
    # 1 MB (310 KB compressed) and the page loads it only when the view opens.
    return {"weeks": [f"{m}-01" for m in months], "series": [{"name": "Palmer index", "color": "#2F73B3"}],
            "places": places, "type": "line", "x": "month", "marks": marks, "decimals": 2}


# ---------------------------------------------------------------- the map view, legend and Sources rows
def rare_hover_line(rank):
    """The county tooltip's line in this view (site/js/features/rare.js): '3rd driest November since 1895'."""
    if rank is None or not RARE_MONTH:
        return NA
    return f"{rank_text(rank)} {MONTHS[int(RARE_MONTH[5:7]) - 1]} since {RARE_FIRST_YEAR}"


def rare_view_file():
    """{"classes": [[color, label]], "fips": {fips: class index or None}, "hover": {fips: tooltip line}} for the
    counties view."""
    by_fips, hover = {}, {}
    for fips in county_fips():
        s = series_of(fips, "pdsi")
        rank = rank_in_history(s, RARE_MONTH) if s and RARE_MONTH else None
        by_fips[fips], hover[fips] = rare_class(rank), rare_hover_line(rank)
    return {"classes": [[c, l] for c, l in RARE_CLASSES], "fips": by_fips, "hover": hover}


def rare_legend():
    if RARE_MONTH:
        title = f"How rare is this: Palmer index, {month_name(RARE_MONTH)}"
        note = f"Ranked against every {MONTHS[int(RARE_MONTH[5:7]) - 1]} since {RARE_FIRST_YEAR}"
    else:
        title, note = "How rare is this: Palmer index", f"Ranked against the same month since {RARE_FIRST_YEAR}"
    return legend_items_html(title, note, [(c, l, "box") for c, l in RARE_CLASSES])


def rare_history_latest():
    """(end of the latest month, 42 days usual age at a 7 AM run as for the notebook's Palmer row, Latest text)."""
    if not RARE_MONTH:
        return None, 42, NA
    return pd.Period(RARE_MONTH, "M").end_time.date(), 42, month_name(RARE_MONTH)


add_view("Drought", RARE_VIEW, "How rare is this", "counties", classes=RARE_CLASSES, after="eddi", module="rare")
add_file(f"views/{RARE_VIEW}.json", rare_view_file())
# Without NOAA's history there is no chart of its own, so the view keeps the Drought topic's chart and its lines.
# The numbers are g_palmer.py's (rare_card).
add_view_panels(RARE_VIEW, lambda place: "", chart_title=rare_chart_title if RARE_MONTH else None,
                chart_note=(lambda place: RARE_CHART_NOTE) if RARE_MONTH else None)
add_legend(RARE_VIEW, rare_legend())
if RARE_MONTH:
    # a file of its own (charts/rare_palmer.json), loaded only when the view opens: 132 years for 116 places
    add_chart("rare_palmer", rare_chart(), views=(RARE_VIEW,), own_file=True)
else:
    add_file("charts/rare_palmer.json", {"weeks": [], "places": {}})     # the view's chart reads it and says there is none
add_source(("rare_history",), "How rare is this: Palmer index and precipitation since 1895",
           "National Oceanic and Atmospheric Administration, National Centers for Environmental Information, Climate "
           "at a Glance (county and statewide time series)", "Monthly", rare_history_latest)
