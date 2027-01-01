# ---------------------------------------------------------------- GitHub version of sections 10-12: write the site's data
# The notebook wrote these rows into one hosted feature layer and built a web map and a Dashboards item. Here the same
# rows go into plain JSON and GeoJSON files in site/data/, which the web page reads. Every piece of wording comes from
# section 9 unchanged; this section only reshapes it. Shapes are written in lon/lat (GeoJSON), not Web Mercator.
# The file list and fields are described in site/data/README.md.
import shutil

STATE_KEY = STATE_FIPS          # "29000" = statewide, as in the hosted layer
COORD_DIGITS = 5                # about 1 m; plenty for county and grid shapes


def lonlat_ring(ring):
    return [[round(float(p[0]), COORD_DIGITS), round(float(p[1]), COORD_DIGITS)] for p in ring]


def ring_inside(ring, other):
    """True when most of ring's corners lie inside other (a majority vote, because clipped rings share edges)."""
    pts = np.asarray(ring)[:, :2]
    return points_in_rings([other], pts[:, 0], pts[:, 1]).mean() > 0.5


def polygon_geometry(rings):
    """Esri-style rings (outer rings and holes in one list) -> a GeoJSON MultiPolygon, using the even-odd rule of the
    notebook's own point tests: a ring inside an even number of other rings is an outer ring, a ring inside an odd
    number is a hole of the ring just outside it."""
    rings = [r for r in rings if len(r) >= 4]
    if len(rings) == 1:
        return {"type": "MultiPolygon", "coordinates": [[lonlat_ring(rings[0])]]}
    inside = [[j for j, other in enumerate(rings) if j != i and ring_inside(ring, other)] for i, ring in enumerate(rings)]
    depth = [len(x) for x in inside]
    polygons = {i: [rings[i]] for i in range(len(rings)) if depth[i] % 2 == 0}
    for i in range(len(rings)):
        if depth[i] % 2 == 1:
            parent = next((j for j in inside[i] if depth[j] == depth[i] - 1 and j in polygons), None)
            if parent is not None:
                polygons[parent].append(rings[i])
    return {"type": "MultiPolygon", "coordinates": [[lonlat_ring(r) for r in poly] for poly in polygons.values()]}


def feature(geometry, properties):
    return {"type": "Feature", "geometry": geometry, "properties": properties}


def write_json(name, obj):
    path = os.path.join(SITE_DATA_DIR, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return os.path.getsize(path)


# ---------------------------------------------------------------- the map: counties, outline, sites, map views
def counties_geojson():
    """The clickable county layer with its pop-up fields (section 9's county_features, in lon/lat)."""
    feats = []
    for c in COUNTIES:
        k = county_worst(c["fips"])
        cat = NA if k is None else cat_name(k) + (" (not drought)" if k == 0 else "")
        feats.append(feature(polygon_geometry(c["rings"]), {
            "fips": c["fips"], "county": c["county"], "county_name": c["county_name"], "dm_cat": cat,
            "dm_color": cat_color(k if k is not None else -1), "dm_k": k,
            "dm_date": f"U.S. Drought Monitor, {day_text(DM_NOW)}" if DM_NOW else "U.S. Drought Monitor",
            "cx": round(c["cx"], COORD_DIGITS), "cy": round(c["cy"], COORD_DIGITS),
            "bbox": [round(v, COORD_DIGITS) for v in c["bbox"]]}))
    return {"type": "FeatureCollection", "features": feats}


def outline_geojson():
    return {"type": "FeatureCollection", "features": [feature(polygon_geometry(OUTLINE), {"name": "Missouri"})]}


def point_geometry(lon, lat):
    return {"type": "Point", "coordinates": [round(float(lon), COORD_DIGITS), round(float(lat), COORD_DIGITS)]}


def gages_geojson():
    """Streamgages with the pop-up lines of section 9 (gage_features, in lon/lat)."""
    feats = []
    for g in GAGES:
        if g.get("lon") is None or g.get("lat") is None:
            continue
        flow, vs, way = gage_lines(g)
        feats.append(feature(point_geometry(g["lon"], g["lat"]), {
            "site_no": g["site_no"], "site_name": g["name"], "fips": g["fips"], "county": g["county"],
            "flow_class": percentile_class(g["pctl"]), "pctl": g["pctl"], "trend": g["trend"],
            "line1": flow, "line2": vs, "line3": way, "link": g["link"],
            "nws_lid": (NWS_BY_USGS.get(g["site_no"]) or {}).get("lid")}))
    return {"type": "FeatureCollection", "features": feats}


def wells_geojson():
    """Wells with the pop-up lines of section 9 (well_features, in lon/lat)."""
    feats = []
    for w in WELLS:
        if w.get("lon") is None or w.get("lat") is None:
            continue
        trend = {"Rising": "↑ Level rising over 30 days", "Falling": "↓ Level falling over 30 days",
                 "Steady": "Level steady over 30 days"}.get(w["trend"], "Not enough data for a 30-day trend")
        feats.append(feature(point_geometry(w["lon"], w["lat"]), {
            "site_no": w["site_no"], "site_name": w["name"], "fips": w["fips"], "county": w["county"],
            "level_class": percentile_class(w["pctl"]), "trend_class": w["trend"] or "Not enough data",
            "pctl": w["pctl"], "ft": w["ft"], "line1": well_level_text(w, short=False), "line2": trend,
            "link": w["link"]}))
    return {"type": "FeatureCollection", "features": feats}


def view_geojson_by_key():
    """Every polygon map view (section 9's view_features), one FeatureCollection per view key."""
    # design K views only; the views added by pipeline/features/ write their own files (VIEW_INFO, section 9d)
    out = {key: [] for _, key, _ in VIEW_BUTTONS if key not in ("flow", "wlvl", "wtr") and key not in VIEW_INFO}

    def add(view, cls, rings):
        color, label = VIEW_CLASSES[view][cls]
        out[view].append(feature(polygon_geometry(rings), {"cls": int(cls), "label": label, "color": color}))
    for a in result("dm_map", "areas", []):
        add("dm", a["dm"], a["rings"])
    grids = {"soil": result("soil", "grid"), "pdsi": result("palmer_map", "grid"), "eddi": result("eddi", "grid"),
             "qpf": result("forecast", "grid"), "haz": result("hazards", "grid"), **result("rain_maps", "grids", {}),
             **result("cpc", "grids", {})}
    for view, grid in grids.items():
        for cls, ring in grid_to_rects(grid or []):
            add(view, cls, [ring])
    return {key: {"type": "FeatureCollection", "features": feats} for key, feats in out.items()}


# ---------------------------------------------------------------- the right rail and the legend row
def places_json():
    """Headline and takeaway per place (the 'Place summary' table): fips -> fields. '29000' is statewide."""
    out = {}
    for row in PLACE_ROWS:
        c = BY_FIPS.get(row["fips"])
        out[row["fips"]] = {"county": row["county"], "county_name": c["county_name"] if c else "Missouri",
                            "hero_html": row["hero_html"], "hero_bg": row["hero_bg"], "hero_fg": row["hero_fg"],
                            "take_html": row["take_html"]}
    return out


def panels_json():
    """Numbers, chart line and chart note per place and map view (the 'View panels' table): fips -> view -> fields."""
    out = {}
    for row in VIEW_ROWS:
        out.setdefault(row["fips"], {})[row["view_key"]] = {
            "nums_html": row["nums_html"], "chart_title_html": row["chart_title_html"], "chart_note": row["chart_note"],
            **({"take_html": row["take_html"]} if row.get("take_html") else {})}      # the view's own (tailor_view, 9d)
    return out


# ---------------------------------------------------------------- the chart
def chart_json():
    """The chart rows of section 9, summed the way the Dashboards chart summed them: statewide = every row (county rows
    plus the statewide offset rows), a county = only its own rows. Weeks with no rows stay null (no bar)."""
    colors = dict(zip(DM_NAMES, DM_COLORS))
    sums = {}       # topic -> place -> series -> week -> value
    for r in CHART_ROWS:
        if r["topic"] == "Outlook":      # the Outlook chart repeats the Drought rows (see meta.chart_topic_data)
            continue
        places = [STATE_KEY] if r["fips"] == STATE_KEY else [STATE_KEY, r["fips"]]
        for place in places:
            week_values = sums.setdefault(r["topic"], {}).setdefault(place, {}).setdefault(r["series"], {})
            week_values[r["week"]] = week_values.get(r["week"], 0.0) + r["v"]
    out = {}
    for topic, by_place in sums.items():
        weeks = sorted({w for series in by_place.values() for values in series.values() for w in values})
        names = DM_NAMES if topic == "Drought" else [CHART_SERIES[topic]]
        out[topic] = {
            "weeks": weeks,
            "series": [{"name": n, "color": colors.get(n, "#2F73B3")} for n in names],
            "places": {place: {name: [round(values[w], 3) if w in values else None for w in weeks]
                               for name, values in series.items()}
                       for place, series in by_place.items()}}
    return {**out, **EXTRA_CHARTS}          # charts of their own from pipeline/features/ (section 9d)


def dm_weekly_json():
    """For the 12-month Drought Monitor playback: each county's worst category (10% rule) and the statewide share in
    drought, week by week."""
    weeks = DM_DATES[-52:]
    return {"weeks": weeks,
            "state_in_drought": [None if in_drought(DM_STATE.get(w)) is None else round(in_drought(DM_STATE.get(w)), 1)
                                 for w in weeks],
            "county_worst": {c["fips"]: [worst10(county_shares(c["fips"], w)) for w in weeks] for c in COUNTIES},
            "colors": DM_COLORS, "names": DM_NAMES, "words": DM_WORDS}


# ---------------------------------------------------------------- page settings and source status
# These four texts were fixed text in the Dashboards definition (section 12); the page shows them the same way.
MAP_TITLE_TEXT = "Click a county for details. Click outside Missouri or press Clear selection to return to statewide."
SIDEBAR_NOTE = ("<p style='font-size:12.5px;color:#4C5868;line-height:1.45;margin:0 0 8px'>Find a county by name with the "
                "search button on the map.</p><p style='font-size:12.5px;color:#4C5868;line-height:1.45;margin:0 0 8px'>"
                "Streamgages (Streams) and wells (Groundwater): click one for its details. The same click also selects "
                "the county it is in.</p><p style='font-size:12.5px;color:#4C5868;line-height:1.45;margin:0 0 8px'>For "
                "awareness only. Data are provisional. Sources and dates: menu at top right.</p>")
NO_DATA = {"hero": "No Drought Monitor statistics for this week yet. See Sources.",
           "take": "No Drought Monitor statistics for this week yet. See Sources.",
           "nums": "No numbers for this place and view yet. See Sources.",
           "chart": "No history to chart for this place and topic.",
           "legend": "No legend for this view."}


def status_rows():
    rows = []
    for keys, data, source, cadence in SOURCE_TABLE:
        status, why, level = source_status(keys)
        rows.append({"data": data, "source": source, "cadence": cadence, "latest": source_latest(keys)[2],
                     "status": status, "reason": why, "level": level})
    return rows


def meta_json():
    return {"title": DASHBOARD_TITLE, "design": "K", "run_started": RUN_STARTED.isoformat(), "run_text": RUN_TEXT,
            "subtitle": f"Data refreshed {RUN_TEXT}", "dm_now": DM_NOW, "statewide_fips": STATE_KEY,
            "bbox": list(MO_BBOX), "topics": TOPICS,
            "view_buttons": [{"topic": t, "key": k, "label": l} for t, k, l in VIEW_BUTTONS],
            "chart_topic_data": {"Drought": "Drought", "Rain": "Rain", "Streams": "Streams",
                                 "Groundwater": "Groundwater", "Outlook": "Drought"},
            "site_classes": [{"color": c, "label": l} for c, l in SITE_CLASSES],
            "trend_classes": [{"color": c, "label": l} for c, l in TREND_CLASSES],
            # the map classes of each view, [[color, label], ...]: the charts of js/dock/ use the map's own colors
            "view_classes": {view: [list(c) for c in classes] for view, classes in VIEW_CLASSES.items()},
            "map_title": MAP_TITLE_TEXT, "sidebar_note_html": SIDEBAR_NOTE, "no_data": NO_DATA,
            "sources_html": sources_html(), "sources": status_rows(),
            "view_info": VIEW_INFO, "chart_view_data": CHART_FOR_VIEW,      # section 9d: views added on GitHub
            "chart_files": CHART_FILES,
            # the data of the views' own charts (js/dock/), which the offline app stores when it is installed (sw.js)
            "dock_files": sorted(path for path in EXTRA_FILES if path.startswith("dock/"))}


# ---------------------------------------------------------------- write everything (into a fresh folder, then swap)
# Files are written to site/data.new and moved into place only when all of them are written, so a failed run never
# leaves the site with half of today's files and half of yesterday's (the notebook's "add, then delete" rule).
FINAL_DATA_DIR = SITE_DATA_DIR
SITE_DATA_DIR = FINAL_DATA_DIR + ".new"
shutil.rmtree(SITE_DATA_DIR, ignore_errors=True)
WRITTEN_FILES = {}
WRITTEN_FILES["meta.json"] = write_json("meta.json", meta_json())
WRITTEN_FILES["places.json"] = write_json("places.json", places_json())
WRITTEN_FILES["panels.json"] = write_json("panels.json", panels_json())
WRITTEN_FILES["legend.json"] = write_json("legend.json", {r["view_key"]: r["html"] for r in LEGEND_ROWS})
WRITTEN_FILES["chart.json"] = write_json("chart.json", chart_json())
WRITTEN_FILES["dm_weekly.json"] = write_json("dm_weekly.json", dm_weekly_json())
WRITTEN_FILES["counties.geojson"] = write_json("counties.geojson", counties_geojson())
WRITTEN_FILES["outline.geojson"] = write_json("outline.geojson", outline_geojson())
WRITTEN_FILES["gages.geojson"] = write_json("gages.geojson", gages_geojson())
WRITTEN_FILES["wells.geojson"] = write_json("wells.geojson", wells_geojson())
for _key, _fc in view_geojson_by_key().items():
    WRITTEN_FILES[f"views/{_key}.geojson"] = write_json(f"views/{_key}.geojson", _fc)
for _name, _obj in {**HYDRO_FILES, **EXTRA_FILES}.items():  # sections 9c and 9d (hydrographs, feature files)
    WRITTEN_FILES[_name] = write_json(_name, _obj)
WRITTEN_FILES["hover.json"] = write_json("hover.json", HOVER_WORDS)   # the map's hover words per view (section 9d)
WRITTEN_FILES["rail_lines.json"] = write_json("rail_lines.json", RAIL_LINES)   # always written, {} when empty
shutil.copy(os.path.join(REPO_ROOT, "pipeline", "DATA_README.md"), os.path.join(SITE_DATA_DIR, "README.md"))
shutil.rmtree(FINAL_DATA_DIR + ".old", ignore_errors=True)
if os.path.isdir(FINAL_DATA_DIR):
    os.rename(FINAL_DATA_DIR, FINAL_DATA_DIR + ".old")
os.rename(SITE_DATA_DIR, FINAL_DATA_DIR)
shutil.rmtree(FINAL_DATA_DIR + ".old", ignore_errors=True)
SITE_DATA_DIR = FINAL_DATA_DIR
log(f"Wrote {len(WRITTEN_FILES)} data files ({sum(WRITTEN_FILES.values()) / 1e6:.1f} MB) to {SITE_DATA_DIR}.")
