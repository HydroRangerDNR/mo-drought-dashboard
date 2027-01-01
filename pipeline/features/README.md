# Feature files (GitHub version)

Every `*.py` file in this folder runs after the notebook-derived sections and section 9d, in name order, before the
export. It shares their names (COUNTIES, RESULTS, run_source, http_get, day_text, esc, head_html, rows_html, ...),
exactly like one more notebook cell. A feature must use only the helpers in `sections/s09d_extensions.py` to add what the
page shows, and must never edit a notebook-derived section (`pipeline/tests/test_matches_notebook.py` checks that).

| Helper | What it adds |
|---|---|
| `run_source(key, label, fn, keep_days=0)` | (notebook) downloads with retries; a failure keeps the last good result and shows in the Sources window |
| `add_view(topic, key, label, kind, file=None, module=None, classes=None, after=None, rail=None)` | a map view button; kind "polygons", "points" or "counties"; `rail="tall"` keeps all the columns of a long table in the numbers panel |
| `add_view_panels(key, numbers)` | the right rail for that view, for every place (None = statewide) |
| `tailor_view(key, take=None, numbers=None, hover=None, hover_what=None)` | a view's own paragraph, numbers and hover words; the `g_*.py` files, which run after the `f_*.py`, use it |
| `view_grid(view)`, `grid_shares(view, place=None)`, `shares_html(view, place=None)` | a gridded view's classes per map cell, and each class's share of a place, as numbers and as HTML |
| `add_legend(key, html)` with `legend_items_html(title, note, items)` | the legend row under the map, in the design K style |
| `add_file(path, obj)` | any file under `site/data/`: `views/<key>.geojson`, or `dock/<view>.json` with the data of the view's bottom chart |
| `add_chart(chart_key, chart, views=(), own_file=False)` | chart data by date in `chart.json` or a file of its own; only `f_droughtcast.py` and `f_rare.py` use it (a new view writes `dock/<view>.json`) |
| `add_service_name(host_end, agency)` | names the agency in outage messages for a new web host |
| `add_source(keys, data, source, cadence, latest)` | a row in the Sources window with the notebook's Up to date / Late / Not updated rule |
| `add_rail_line(fips, html)` | a small line under the takeaway for one place (`"29000"` = statewide) |
| `point_feature(lon, lat, props)`, `feature_collection(features)`, `fips_at(lon, lat)` | GeoJSON helpers |
| `miles_between(lon1, lat1, lon2, lat2)` | distance as the page's county card measures it |

The chart in the bottom dock is the one part that is not written here: a new map view also needs a chart module in
`site/js/dock/` (see the README.md there).

Legend shapes: box, circle, diamond, square, up, down. Point properties the page understands: `id` (unique), `name`, `color`, `shape` (circle, square, diamond,
triangle-up, triangle-down), `size` (points), `hover_line`, `kind_label`, `lines` (list of plain text), `link`,
`link_text`, `fips` (a click also selects that county). Counties file: `{"classes": [[color, label]], "fips": {fips:
class index or null}}`. All text goes through `esc()` before it becomes HTML. Missing values read "Not available"
(`NA`), never None or NaN.

Minimal example (not a real feature):

```python
def fetch_example():
    j = http_get("https://example.gov/api/points.json")
    return {"points": [{"lon": p["x"], "lat": p["y"], "name": p["name"]} for p in j["items"]]}


run_source("example", "Example points (Example agency)", fetch_example)
POINTS = result("example", "points", [])
add_view("Drought", "example", "Example points", "points")
add_file("views/example.geojson", feature_collection(
    point_feature(p["lon"], p["lat"], {"id": str(i), "name": p["name"], "color": "#2F73B3",
                                       "kind_label": "Example point", "lines": [], "fips": fips_at(p["lon"], p["lat"])})
    for i, p in enumerate(POINTS)))
add_view_panels("example", lambda place: panel_html(head_html("Example"), rows_html([("Points", str(len(POINTS)), False)])))
add_legend("example", legend_items_html("Example points", "Daily", [("#2F73B3", "A point", "circle")]))
add_source(("example",), "Example points", "Example agency", "Daily", lambda: (None, None, "Daily"))
```
