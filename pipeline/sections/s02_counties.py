TIGER_COUNTIES = "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/State_County/MapServer/1/query"
TIGER_STATES = "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/State_County/MapServer/0/query"


def fetch_counties():
    """Census county boundaries (names, centroids, boxes, interior sample points) and the state outline."""
    j = http_get(TIGER_COUNTIES, {"where": "STATE='29'", "outFields": "GEOID,NAME", "returnGeometry": "true",
                                  "outSR": 4326, "maxAllowableOffset": 0.0008, "geometryPrecision": 5, "f": "json"})
    out = []
    for f in j["features"]:
        name = f["attributes"]["NAME"]
        short = "St. Louis City" if name.lower() == "st. louis city" else re.sub(r"\s+County$", "", name)
        rings = f["geometry"]["rings"]
        cx, cy = ring_centroid(max(rings, key=lambda r: abs(ring_area(r))))
        xs = [p[0] for r in rings for p in r]
        ys = [p[1] for r in rings for p in r]
        bbox = [min(xs), min(ys), max(xs), max(ys)]
        gx, gy = np.meshgrid(np.linspace(bbox[0], bbox[2], 7)[1:-1], np.linspace(bbox[1], bbox[3], 7)[1:-1])
        cand_x, cand_y = np.concatenate([[cx], gx.ravel()]), np.concatenate([[cy], gy.ravel()])
        inside = points_in_rings(rings, cand_x, cand_y)
        samples = [[float(x), float(y)] for x, y, k in zip(cand_x, cand_y, inside) if k][:9] or [[cx, cy]]
        out.append({"fips": f["attributes"]["GEOID"], "county": short,
                    "county_name": short if short == "St. Louis City" else f"{short} County",
                    "rings": [simplify(r, 0.002) for r in rings], "cx": cx, "cy": cy, "bbox": bbox, "samples": samples})
    if len(out) != 115:
        raise RuntimeError(f"expected 115 counties, got {len(out)}")
    # the state outline is drawn as a navy line on the map and keeps grid cells inside Missouri
    state = http_get(TIGER_STATES, {"where": "STATE='29'", "outFields": "NAME", "returnGeometry": "true", "outSR": 4326,
                                    "maxAllowableOffset": 0.002, "geometryPrecision": 4, "f": "json"})
    return {"counties": sorted(out, key=lambda c: c["county"]), "outline": state["features"][0]["geometry"]["rings"]}


def county_of_point(counties, lon, lat):
    """The county that contains a point, or None."""
    for c in counties:
        x0, y0, x1, y1 = c["bbox"]
        if x0 <= lon <= x1 and y0 <= lat <= y1 and points_in_rings(c["rings"], [lon], [lat])[0]:
            return c
    return None


def missouri_cells(outline):
    """True for grid cells whose center is inside Missouri."""
    lon, lat = np.meshgrid(GRID_LONS, GRID_LATS)
    return points_in_rings(outline, lon.ravel(), lat.ravel()).reshape(lon.shape)