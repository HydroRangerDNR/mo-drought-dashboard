# ---------------------------------------------------------------- GitHub version: hooks for features added after design K
# Each feature added on GitHub (Dec 22, 2026 and later) is one file in pipeline/features/, run in name order after this
# section and before the export. Features use only the helpers below. The helpers add to the same lists the notebook
# builds (VIEW_BUTTONS, VIEW_ROWS, LEGEND_ROWS, SOURCE_TABLE), so the export writes new map views, panels, legends and
# Sources rows exactly like the design K ones, and the notebook-derived sections stay word for word.
#
# A feature downloads through the notebook's own run_source(key, label, fn), so a failure keeps its last good result,
# shows in the Sources window and gives a WARN line, like every design K source.

EXTRA_FILES = {}        # path under site/data -> object, written by the export (section 10)
VIEW_INFO = {}          # view key -> {"kind": "polygons" | "points" | "counties", "file": path, "module": page module}
CHART_FOR_VIEW = {}     # view key -> chart key of add_chart
EXTRA_CHARTS = {}       # chart key -> chart written to chart.json (add_chart)
CHART_FILES = {}        # chart key -> file under site/data, for large ones (add_chart with own_file=True)
EXTRA_LATEST = {}       # source key -> function returning (newest data date, usual days old, Latest column text)
RAIL_LINES = {}         # fips ("29000" = statewide) -> [html line] shown under the takeaway
HOVER_WORDS = {}        # view key -> {"what": "Rain, last 30 days, to Dec 31", "fips": {fips: [line, ...]}} (hover.json)
VIEW_KINDS = ("polygons", "points", "counties")


def add_view(topic, key, label, kind, *, file=None, module=None, classes=None, after=None, rail=None):
    """Adds a map view button to a topic (after `after`, else last in the topic). kind "polygons": the feature writes
    views/<key>.geojson (Polygon features with a `color`); "points": views/<key>.geojson (Point features, see
    pipeline/features/README.md); "counties": views/<key>.json ({"classes": [[color, label]], "fips": {fips: index}}).
    classes, when given, are the legend classes [(color, label)] (as VIEW_CLASSES). rail="tall" is for views whose
    numbers are long tables: the data card keeps all their columns (layout.css .rail-tall).
    The view's bottom chart is a module of its own in site/js/dock/ (README.md there)."""
    if kind not in VIEW_KINDS:
        raise ValueError(f"unknown view kind {kind}")
    if key in VIEW_TOPIC:
        raise ValueError(f"view {key} already exists")
    in_topic = [i for i, (t, k, _) in enumerate(VIEW_BUTTONS) if t == topic]
    anchor = next((i for i, (t, k, _) in enumerate(VIEW_BUTTONS) if k == after), in_topic[-1] if in_topic else len(VIEW_BUTTONS) - 1)
    VIEW_BUTTONS.insert(anchor + 1, (topic, key, label))
    VIEW_TOPIC[key] = topic
    if classes:
        VIEW_CLASSES[key] = list(classes)
    default_file = f"views/{key}.json" if kind == "counties" else f"views/{key}.geojson"
    VIEW_INFO[key] = {"kind": kind, "file": file or default_file, **({"module": module} if module else {}),
                      **({"rail": rail} if rail else {})}


def add_view_panels(key, numbers, chart_title=None, chart_note=None):
    """The right rail for a new view, for every place: numbers(place) -> HTML for the numbers panel (place None =
    statewide, else a county record). chart_title(place) -> HTML and chart_note(place) -> text go into panels.json in
    place of the topic's line above the chart and note under it. The page no longer shows either: the view's chart
    module writes its own title and note, and only the Drought Monitor's chart uses the lines of panels.json."""
    topic = VIEW_TOPIC[key]
    for place in [None] + COUNTIES:
        fips = STATE_FIPS if place is None else place["fips"]
        title, note = chart_lines(place, topic)
        VIEW_ROWS.append({"fips": fips, "county": "Missouri" if place is None else place["county"],
                          "sort": 0 if place is None else 1, "view_key": key, "topic": topic,
                          "nums_html": numbers(place),
                          "chart_title_html": chart_title(place) if chart_title else title,
                          "chart_note": chart_note(place) if chart_note else note})


# ---------------------------------------------------------------- making every part of a page about its dataset
# Dec 31, 2026 (Zack): "every aspect of the view, when looking at a specific dataset, [must serve] that purpose ...
# otherwise we should cut it". The files pipeline/features/g_*.py, which run after the f_*.py that add views, give each
# map view its own paragraph, numbers and hover words with tailor_view, and its own chart data with add_file
# (dock/<view>.json, read by site/js/dock/<view>.js).
CITY_FIPS = "29510"      # St. Louis City is no county


def place_words(text, place):
    """A view's words about a place, with "the city" for "the county" in St. Louis City."""
    if place is None or place["fips"] != CITY_FIPS:
        return text
    return re.sub(r"\b([Tt]he|[Tt]his) county\b", r"\1 city", text)


def tailor_view(key, *, take=None, numbers=None, hover=None, hover_what=None):
    """Replaces the parts of a view that were about its whole topic with parts about its own dataset, for every place
    (place None = statewide, else a county record). Leave a part out to keep it as it is.
    take(place) -> plain text: the story card's paragraph, one to three short sentences (escaped here).
    numbers(place) -> HTML of the data card (panel_html, head_html, rows_html, shares_html ...).
    hover(place) -> [plain text line, ...] (county only): what the map's hover box says about the county.
    hover_what: the dataset and its date, the hover box's last line ("Rain, last 30 days, to Dec 31")."""
    rows = {r["fips"]: r for r in VIEW_ROWS if r["view_key"] == key}
    if not rows:
        raise ValueError(f"unknown view {key}")
    for place in [None] + COUNTIES:
        row = rows[STATE_FIPS if place is None else place["fips"]]
        if take:
            row["take_html"] = f'<div style="font-size:12.5px;line-height:1.36;color:{INK}">{esc(place_words(take(place), place))}</div>'
        if numbers:
            row["nums_html"] = place_words(numbers(place), place)
    if hover:
        lines = {c["fips"]: [place_words(str(l), c) for l in (hover(c) or []) if l] for c in COUNTIES}
        HOVER_WORDS[key] = {"what": hover_what or "", "fips": {f: l for f, l in lines.items() if l}}


_VIEW_GRIDS = None
_COUNTY_CELLS = None


def view_grid(view):
    """The class of each map cell of a gridded view (soil, pdsi, eddi, p30, r7, d120, qpf, the outlooks, haz) as a 2-D
    array on GRID_LATS x GRID_LONS: an index into VIEW_CLASSES[view], -1 where the map shows nothing. None = no data."""
    global _VIEW_GRIDS
    if _VIEW_GRIDS is None:
        _VIEW_GRIDS = {"soil": result("soil", "grid"), "pdsi": result("palmer_map", "grid"), "eddi": result("eddi", "grid"),
                       "qpf": result("forecast", "grid"), "haz": result("hazards", "grid"),
                       **(result("rain_maps", "grids") or {}), **(result("cpc", "grids") or {})}
    grid = _VIEW_GRIDS.get(view)
    return None if grid is None else np.asarray(grid)


def grid_shares(view, place=None):
    """Percent of the place's map area in each class of a gridded view, in the order of VIEW_CLASSES[view]; None when
    the view has no data there. The cells of a county are those whose centers it contains, as for the soil numbers."""
    global _COUNTY_CELLS
    grid = view_grid(view)
    if grid is None:
        return None
    if place is None:
        cells = grid.ravel()
    else:
        if _COUNTY_CELLS is None:
            _COUNTY_CELLS = cells_by_county(COUNTIES)
        cells = grid.ravel()[_COUNTY_CELLS[place["fips"]]]
    cells = cells[cells >= 0]
    if not len(cells):
        return None
    return [round(100.0 * float(np.mean(cells == k)), 1) for k in range(len(VIEW_CLASSES[view]))]


def shares_html(view, place=None):
    """The bar and list of class shares of a gridded view, as the Drought Monitor's numbers have them. The page moves
    the list into the story card's legend, so each class there gets its share of the place (js/story-legend.js)."""
    shares = grid_shares(view, place)
    if not shares:
        return ""
    return bar_html([(color, label, share) for (color, label), share in zip(VIEW_CLASSES[view], shares) if share >= 0.05])


def legend_items_html(title, note, items):
    """A legend row in the design K style (the notebook's legend_html markup): title · note, then the classes.
    items: [(color, label, shape)] with shape "box", "circle", "diamond", "square", "up" or "down"."""
    def swatch(color, shape):
        if shape in ("up", "down"):
            return (f'<span style="display:inline-block;color:{color};font-size:15px;line-height:14px;width:16px;'
                    f'text-align:center;vertical-align:middle">{"▲" if shape == "up" else "▼"}</span>')
        if shape in ("circle", "diamond"):
            return (f'<span style="display:inline-block;color:{color};font-size:{17 if shape == "circle" else 15}px;'
                    f'line-height:14px;width:16px;text-align:center;vertical-align:middle">'
                    f'{"●" if shape == "circle" else "◆"}</span>')
        return (f'<span style="display:inline-block;width:14px;height:14px;vertical-align:middle;border:1px solid '
                f'{NAVY if shape != "box" else "rgba(0,0,0,.28)"};background:{color}"></span>')
    cells = "".join(f'<td style="padding:0 8px 0 0;white-space:nowrap;font-size:11.5px;line-height:1.15;'
                    f'vertical-align:middle">{swatch(c, s)}<span style="margin-left:5px;vertical-align:middle">'
                    f'{esc(l)}</span></td>' for c, l, s in items)
    return (f'<div style="color:{INK};line-height:1.2;white-space:nowrap;overflow:hidden"><span style="font-size:13px;font-weight:600">'
            f'{esc(title)}</span><span style="font-size:12px;color:{INK2}"> · {esc(note)}</span></div>'
            f'<table style="border-collapse:collapse;margin-top:4px;color:{INK}"><tr>{cells}</tr></table>')


def add_legend(key, html):
    LEGEND_ROWS.append({"view_key": key, "html": html})


def add_source(keys, data, source, cadence, latest):
    """A row in the Sources window. keys: the run_source keys of the feature; latest() -> (newest data date or None,
    how many days old the data usually is at a 7 AM run, the Latest column text). Status follows the notebook's rule
    (Late when more than 2 days older than usual; Not updated today when the download failed)."""
    SOURCE_TABLE.append((tuple(keys), data, source, cadence))
    if keys:
        EXTRA_LATEST[keys[0]] = latest


_notebook_source_latest = source_latest


def source_latest(keys):     # noqa: F811 (wraps the notebook's function; new sources answer through EXTRA_LATEST)
    if keys and keys[0] in EXTRA_LATEST:
        return EXTRA_LATEST[keys[0]]()
    return _notebook_source_latest(keys)


def add_file(path, obj):
    if path in EXTRA_FILES:
        raise ValueError(f"{path} is written twice")
    EXTRA_FILES[path] = obj


def add_chart(chart_key, chart, views=(), own_file=False):
    """Chart data by date for the given views: {"weeks": [dates], "series": [{"name", "color"}], "places": {fips:
    {series name: [value or None per date]}}, optional "type": "bar" | "line", "x": "week" | "month" | "year",
    "marks": [{"from", "to", "label"}]}. It goes in chart.json; own_file=True writes charts/<key>.json instead (for
    long histories). The views' chart modules (site/js/dock/) draw the charts, so a new view does not need this: it
    writes dock/<view>.json with add_file. Two features still do, because the page reads their data: f_droughtcast.py
    (the forecast's week dates, js/features/headline.js) and f_rare.py (the Palmer index since 1895, js/dock/rare.js
    and js/features/rare.js)."""
    if own_file:
        CHART_FILES[chart_key] = f"charts/{chart_key}.json"
        add_file(CHART_FILES[chart_key], chart)
    else:
        EXTRA_CHARTS[chart_key] = chart
    for view in views:
        CHART_FOR_VIEW[view] = chart_key


def add_service_name(host_end, agency):
    """Names an agency in outage messages ("USGS service unavailable") for a new web host, as the notebook's
    SERVICE_NAMES does for its own hosts."""
    SERVICE_NAMES[host_end] = agency


def add_rail_line(fips, html):
    RAIL_LINES.setdefault(fips, []).append(html)


def county_fips():
    return [c["fips"] for c in COUNTIES]


def point_feature(lon, lat, properties):
    """One GeoJSON point (lon/lat rounded to about 1 m) for a "points" view."""
    return {"type": "Feature", "geometry": {"type": "Point", "coordinates": [round(float(lon), 5), round(float(lat), 5)]},
            "properties": properties}


def feature_collection(features):
    return {"type": "FeatureCollection", "features": list(features)}


def miles_between(lon1, lat1, lon2, lat2):
    """Great-circle distance in miles, as the page's county card measures it (site/js/features/glance.js)."""
    x1, y1, x2, y2 = (math.radians(v) for v in (lon1, lat1, lon2, lat2))
    h = math.sin((y2 - y1) / 2) ** 2 + math.cos(y1) * math.cos(y2) * math.sin((x2 - x1) / 2) ** 2
    return 2 * 3958.8 * math.asin(math.sqrt(h))


def fips_at(lon, lat):
    """The FIPS code of the Missouri county containing a point, or None (the notebook's county_of_point)."""
    c = county_of_point(COUNTIES, lon, lat)
    return c["fips"] if c else None
