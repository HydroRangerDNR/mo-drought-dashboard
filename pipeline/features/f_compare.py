# ---------------------------------------------------------------- Feature: compare a past Drought Monitor map (swipe)
# In the Drought Monitor view the page module "compare" (site/js/features/compare.js) adds a Compare control: a past
# week's Drought Monitor map covers the part of the map left of a divider the reader drags, and this week's map shows
# on the right. This file builds the past maps. Each is the national weekly map from the Drought Monitor archive,
# clipped to the box around Missouri with the notebook's own clip_ring and simplify (as fetch_dm_map does for this
# week) and written to compare/<date>.geojson; compare/index.json lists the weeks the picker offers, in groups.
#
# The archive does not change once a week is published (checked Dec 22, 2026: the only later edits were one
# re-release of the older weeks in Aug 2022), so each clipped week is kept in the cache for good and only new weeks
# download. The first run needs about 340 weeks (about 3.3 GB, about 4 minutes when the service is quick); a run stops
# starting new downloads after COMPARE_TIME_LIMIT and the next runs fetch the rest, so a slow day never holds up the
# site. After that, 1 to 3 new weeks a week.

USDM_WEEK_MAP = "https://droughtmonitor.unl.edu/data/json/usdm_{}.json"   # {} = YYYYMMDD; Jan 4, 2000 and later
COMPARE_BOX = (MO_BBOX[0] - 0.6, MO_BBOX[1] - 0.6, MO_BBOX[2] + 0.6, MO_BBOX[3] + 0.6)   # the box fetch_dm_map uses
DROUGHT_YEAR_SHARE = 25         # % of Missouri in severe drought or worse (D2-D4) in some week: a drought year
COMPARE_MAX_NEW_WEEKS = 400     # downloads per run at most; more than the first run needs, so a mistake cannot run away
COMPARE_TIME_LIMIT = 8 * 60     # seconds per run; no new download starts later (worst case about 12 minutes in all)
COMPARE_BATCH = 4               # weeks downloaded at once (one round of 4 workers) between two looks at the clock


def year_text(d):
    """'Aug 28, 2012'."""
    return f"{day_text(d)}, {to_date(d).year}"


def fetch_dm_history():
    """Weekly share of Missouri in each category or worse since 2000 (Drought Monitor statistics type 1, cumulative)
    -> {date: [D0-D4, D1-D4, D2-D4, D3-D4, D4] percent}."""
    txt = http_get(USDM_STATE_API, {"aoi": "29", "startdate": "01/04/2000", "enddate": f"{TODAY:%m/%d/%Y}",
                                    "statisticsType": 1}, expect="text", tries=2, timeout=90)
    df = pd.read_csv(io.StringIO(txt))
    history = {}
    for r in df.to_dict("records"):
        d = dt.datetime.strptime(str(r["MapDate"]), "%Y%m%d").date().isoformat()
        history[d] = [float(r[c]) for c in ("D0", "D1", "D2", "D3", "D4")]
    if len(history) < 52 * 20:
        raise RuntimeError(f"only {len(history)} weeks of statewide history")
    return history


def worst_week(history, year):
    """The week of a year with the largest share of Missouri in severe drought or worse; a tie goes to the week with
    more in extreme drought or worse, then more in exceptional drought, then the earlier week."""
    best = None
    for d in sorted(history):
        if d[:4] == str(year) and (best is None or history[d][2:] > history[best][2:]):
            best = d
    return best


def recent_weeks(history, now):
    """'1 year ago' and '2 years ago': the maps exactly 52 and 104 weeks before this week's."""
    weeks = []
    for years in (1, 2):
        d = (to_date(now) - dt.timedelta(weeks=52 * years)).isoformat()
        if d in history:
            weeks.append({"date": d, "label": f"{years} year{'s' if years > 1 else ''} ago", "note": year_text(d)})
    return weeks


def drought_year_weeks(history, now):
    """The worst week of each past year in which a quarter or more of Missouri reached severe drought or worse. The
    current year joins once it has ended."""
    weeks = []
    for year in range(int(min(history)[:4]), to_date(now).year):
        d = worst_week(history, year)
        if d and history[d][2] >= DROUGHT_YEAR_SHARE:
            weeks.append({"date": d, "label": str(year),
                          "note": f"{year_text(d)}: {round(history[d][2])}% in severe drought or worse"})
    return weeks


def month_weeks(history):
    """The first map of every month, newest first."""
    firsts = {}
    for d in sorted(history):
        firsts.setdefault(d[:7], d)
    return [{"date": d, "label": f"{MONTHS[int(d[5:7]) - 1]} {d[:4]}", "note": year_text(d)}
            for d in sorted(firsts.values(), reverse=True)]


def compare_groups(history):
    """The picker's groups of weeks; this week's own map is left out (it is the right side already)."""
    now = max(history)
    groups = [{"label": "Recent", "note": "", "weeks": recent_weeks(history, now)},
              {"label": "Worst week of each drought year",
               "note": "Years when a quarter or more of Missouri was in severe drought or worse",
               "weeks": drought_year_weeks(history, now)},
              {"label": "Pick a month", "note": "The first map of each month", "weeks": month_weeks(history)}]
    for g in groups:
        g["weeks"] = [w for w in g["weeks"] if w["date"] != now]
    return groups


def near_compare_box(ring):
    xs, ys = [p[0] for p in ring], [p[1] for p in ring]
    x0, y0, x1, y1 = COMPARE_BOX
    return not (max(xs) < x0 or min(xs) > x1 or max(ys) < y0 or min(ys) > y1)


def clip_week(geojson):
    """One national weekly map -> [{"dm": category, "polygons": [[outer ring, hole, ...], ...]}] near Missouri.
    Each ring is clipped and simplified exactly as fetch_dm_map does. Unlike fetch_dm_map, a polygon keeps its holes
    with it, because the export's grouping of loose rings into polygons (section 10) runs after the features."""
    if not geojson.get("features"):
        raise RuntimeError("the weekly map has no areas")   # every national map has some; an empty file is broken
    areas = []
    for f in geojson["features"]:
        dm = f["properties"].get("DM")
        g = f.get("geometry") or {}
        polys = g.get("coordinates") if g.get("type") == "MultiPolygon" else [g.get("coordinates") or []]
        kept = []
        for poly in polys:
            if not poly or not poly[0] or not near_compare_box(poly[0]):
                continue
            outer = clip_ring(poly[0], COMPARE_BOX)
            if not outer:
                continue
            holes = [clip_ring(ring, COMPARE_BOX) for ring in poly[1:] if ring and near_compare_box(ring)]
            kept.append([simplify(ring, 0.002) for ring in [outer] + [h for h in holes if h]])
        if kept and dm is not None:
            areas.append({"dm": int(dm), "polygons": kept})
    return areas


def week_cache_name(date):
    return f"dm_week_{date}.json"


def have_week(date):
    """Whether a week is saved and readable (a run that was stopped while it wrote can leave half a file)."""
    return load_cache(week_cache_name(date)) is not None


def fetch_week(date):
    """One past week, clipped; saved in the cache for good (an empty list = nothing near Missouri that week). Two
    tries of 2 minutes at most, so one slow file cannot hold up the run."""
    areas = clip_week(http_get(USDM_WEEK_MAP.format(date.replace("-", "")), tries=2, timeout=120))
    save_cache(week_cache_name(date), areas)
    return areas


def download_order(groups):
    """Every week the picker offers, once: recent weeks first, then drought years, then months (newest first), so a
    run that stops early has the most used weeks."""
    order = []
    for g in groups:
        order += [w["date"] for w in g["weeks"] if w["date"] not in order]
    return order


def download_weeks(dates, deadline):
    """Downloads the weeks a few at a time until the deadline (time.time() value) -> (downloaded, failed, not tried).
    A round already started finishes: at most 2 tries of 2 minutes plus 15 seconds of waits, about 4 minutes."""
    done, failed = [], []
    for i in range(0, len(dates), COMPARE_BATCH):
        if time.time() > deadline:
            return done, failed, dates[i:]
        for date, r in parallel(fetch_week, dates[i:i + COMPARE_BATCH], workers=4):
            (failed if isinstance(r, Exception) else done).append(date)
    return done, failed, []


def fetch_compare():
    """The picker's weeks and every one of them clipped (only weeks not in the cache download). The index lists only
    the weeks that are in the cache, so a run that stops early still gives a working picker."""
    deadline = time.time() + COMPARE_TIME_LIMIT
    history = fetch_dm_history()
    groups = compare_groups(history)
    missing = [d for d in download_order(groups) if not have_week(d)]
    done, failed, later = download_weeks(missing[:COMPARE_MAX_NEW_WEEKS], deadline)
    if failed and not done:
        raise ServiceUnavailable(USDM_WEEK_MAP, f"none of {len(failed)} past maps could be downloaded")
    left = len(failed) + len(later) + len(missing[COMPARE_MAX_NEW_WEEKS:])
    if left:
        log(f"      Drought Monitor past maps: {len(done)} downloaded, {left} left for the next runs")
    for g in groups:
        g["weeks"] = [w for w in g["weeks"] if have_week(w["date"])]
    return {"now": max(history), "groups": groups}


def rounded_ring(ring):
    return [[round(float(x), 5), round(float(y), 5)] for x, y in ring]


def week_geojson(areas):
    """Clipped areas -> GeoJSON with the same fields and colors as views/dm.geojson (cls, label, color)."""
    features = []
    for a in areas:
        color, label = VIEW_CLASSES["dm"][a["dm"]]
        coordinates = [[rounded_ring(ring) for ring in poly] for poly in a["polygons"]]
        features.append({"type": "Feature", "geometry": {"type": "MultiPolygon", "coordinates": coordinates},
                         "properties": {"cls": a["dm"], "label": label, "color": color}})
    return feature_collection(features)


run_source("dm_compare", "Drought Monitor past maps (Compare)", fetch_compare)
COMPARE = RESULTS.get("dm_compare") or {"now": None, "groups": []}
COMPARE_WRITTEN = set()
for _group in COMPARE["groups"]:
    _group["weeks"] = [w for w in _group["weeks"] if have_week(w["date"])]
    for _week in _group["weeks"]:
        _week["file"] = f"compare/{_week['date']}.geojson"
        if _week["date"] not in COMPARE_WRITTEN:
            add_file(_week["file"], week_geojson(load_cache(week_cache_name(_week["date"]))))
            COMPARE_WRITTEN.add(_week["date"])
add_file("compare/index.json", {"now": COMPARE["now"], "now_label": year_text(COMPARE["now"]) if COMPARE["now"] else NA,
                                "groups": COMPARE["groups"]})


def compare_latest():
    dates = sorted(COMPARE_WRITTEN)
    if not dates:
        return None, 9, NA
    return COMPARE["now"], 9, f"{len(dates)} past maps, {year_text(dates[0])} to {year_text(dates[-1])}"


add_source(("dm_compare",), "Past Drought Monitor maps (Compare)",
           "U.S. Drought Monitor weekly map archive: National Drought Mitigation Center (University of "
           "Nebraska-Lincoln), U.S. Department of Agriculture, National Oceanic and Atmospheric Administration",
           "Weekly", compare_latest)
log(f"Prepared {len(COMPARE_WRITTEN)} past Drought Monitor maps for Compare.")


# ---------------------------------------------------------------- this week's map in a wet spell
# When no dry area touches Missouri or the 40 miles around it, as for months in 2010, 2016, 2019 and 2020, the notebook's
# fetch_dm_map takes the empty map for incomplete data and keeps the last one that had areas: drought that is over. When the
# week's statistics say that none of Missouri is dry, the empty map is right, and it is shown.
_dm_map = FETCHED.get("dm_map") or {}
if "no Drought Monitor areas near Missouri" in (_dm_map.get("detail") or "") and (DM_STATE.get(DM_NOW) or [0])[0] >= 99.95:
    RESULTS["dm_map"], FETCHED["dm_map"] = {"areas": []}, None
    save_cache("source_dm_map.json", RESULTS["dm_map"])
    log("OK    Drought Monitor map areas: none near Missouri this week.")
