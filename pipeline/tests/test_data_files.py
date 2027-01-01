"""Checks on the data files the pipeline wrote to site/data/ (run after the pipeline, before publishing).

They test the shape the web page relies on: every place has its headline and every map view's panels, every map view
has a legend and shapes, the chart and the map files are well formed, and no text shows NaN, null or undefined.

    python -m unittest pipeline.tests.test_data_files -v
"""
import json
import math
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.environ.get("SITE_DATA_DIR") or os.path.join(ROOT, "site", "data")
STATEWIDE = "29000"
SITE_VIEWS = {"flow", "wlvl", "wtr"}          # point views: drawn from gages.geojson and wells.geojson
# The row of the Sources window that tells of each map's download. A map may be empty only when that row says it failed:
# a service that is down on a day with nothing saved leaves its view without data, and the other views still go out.
SOURCE_OF = {"soil": "Soil moisture, 0-100 cm", "pdsi": "Palmer index", "eddi": "Evaporative demand and flash drought signal",
             "p30": "Observed rain", "r7": "Observed rain", "d120": "Observed rain", "qpf": "Rain forecast, next 7 days",
             "c610p": "6-10 and 8-14 day outlooks", "c814p": "6-10 and 8-14 day outlooks",
             "c610t": "6-10 and 8-14 day outlooks", "c814t": "6-10 and 8-14 day outlooks",
             "flow": "Streamflow", "wlvl": "Groundwater levels"}
BAD_TEXT = re.compile(r"\bNaN\b|\bnan\b|\bundefined\b|\bnull\b")


def load(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        return json.load(f)


class DataFiles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.meta = load("meta.json")
        cls.views = [b["key"] for b in cls.meta["view_buttons"]]
        cls.counties = load("counties.geojson")["features"]
        cls.places = [STATEWIDE] + [f["properties"]["fips"] for f in cls.counties]
        cls.level = {row["data"]: row["level"] for row in cls.meta["sources"]}

    def may_be_empty(self, view):
        """Whether the view's source failed today, by its row in the Sources window."""
        return self.level[SOURCE_OF[view]] != "PASS"

    def test_meta(self):
        self.assertEqual(self.meta["topics"], ["Drought", "Rain", "Streams", "Groundwater", "Outlook"])
        self.assertGreaterEqual(len(self.views), 16)          # 16 design K views, plus the GitHub features
        self.assertTrue(self.meta["subtitle"].startswith("Data refreshed "))
        self.assertGreaterEqual(len(self.meta["sources"]), 13)
        for key in ("hero", "take", "nums", "chart", "legend"):
            self.assertTrue(self.meta["no_data"][key])

    def test_115_counties_with_pop_up_fields(self):
        self.assertEqual(len(self.counties), 115)
        for f in self.counties:
            p = f["properties"]
            self.assertTrue(p["fips"].startswith("29") and len(p["fips"]) == 5)
            for key in ("county", "county_name", "dm_cat", "dm_color", "dm_date"):
                self.assertTrue(p[key], f"{p['fips']} has no {key}")
            self.assertEqual(f["geometry"]["type"], "MultiPolygon")

    def test_every_place_has_headline_and_takeaway(self):
        places = load("places.json")
        self.assertEqual(sorted(places), sorted(self.places))
        for fips, row in places.items():
            for key in ("hero_html", "hero_bg", "hero_fg", "take_html"):
                self.assertTrue(row[key], f"{fips} has no {key}")

    def test_every_place_has_every_view_panel(self):
        panels = load("panels.json")
        self.assertEqual(sorted(panels), sorted(self.places))
        for fips, by_view in panels.items():
            self.assertEqual(sorted(by_view), sorted(self.views), f"{fips} is missing a view")
            for view, row in by_view.items():
                self.assertTrue(row["nums_html"] and row["chart_title_html"] and row["chart_note"], f"{fips} {view}")

    def test_every_view_has_a_legend_and_shapes(self):
        legend = load("legend.json")
        self.assertEqual(sorted(legend), sorted(self.views))
        info = self.meta.get("view_info", {})
        for view in self.views:
            if view in SITE_VIEWS:
                continue
            kind = info.get(view, {}).get("kind", "polygons")
            if kind == "counties":                            # a county choropleth: classes and a class per county
                obj = load(info[view]["file"])
                self.assertTrue(obj["classes"], f"view {view} has no classes")
                for fips, cls in obj["fips"].items():
                    self.assertTrue(cls is None or 0 <= cls < len(obj["classes"]), f"{view} {fips}")
                continue
            shapes = load(info.get(view, {}).get("file", f"views/{view}.geojson"))["features"]
            if kind == "points":
                for f in shapes:
                    self.assertEqual(f["geometry"]["type"], "Point")
                    for key in ("id", "name", "color"):
                        self.assertTrue(f["properties"].get(key), f"{view} point without {key}")
                continue
            for f in shapes:
                self.assertIn("color", f["properties"])
            # a view can be empty on a quiet day (no drought risk area, no Drought Monitor area near Missouri)
            if view not in ("haz", "dm") and not (view in SOURCE_OF and self.may_be_empty(view)):
                self.assertGreater(len(shapes), 0, f"view {view} has no shapes")

    def test_sites(self):
        gages, wells = load("gages.geojson")["features"], load("wells.geojson")["features"]
        for view, sites, least in (("flow", gages, 50), ("wlvl", wells, 20)):
            if sites or not self.may_be_empty(view):
                self.assertGreaterEqual(len(sites), least, view)
        for f in gages:
            self.assertTrue(f["properties"]["line1"] and f["properties"]["link"].startswith("https://"))
        for f in wells:
            self.assertTrue(f["properties"]["line1"] and f["properties"]["link"].startswith("https://"))

    def test_hydrographs(self):
        """GitHub version only: one hydrograph file per site, with one value per day and matching normal-range arrays.
        Sites come and go from day to day, so some have no file while the last good hydrographs are kept."""
        if not os.path.isdir(os.path.join(DATA, "hydro")):
            self.skipTest("no hydrographs: the USGS did not answer and none were saved")
        gages = [f["properties"] for f in load("gages.geojson")["features"]]
        wells = [f["properties"] for f in load("wells.geojson")["features"]]
        have = set(os.listdir(os.path.join(DATA, "hydro")))
        missing = [s["site_no"] for s in gages + wells if f"{s['site_no']}.json" not in have]
        self.assertLessEqual(len(missing), 0.25 * (len(gages) + len(wells)), f"no hydrograph file for {missing[:10]}")
        for site in gages + wells:
            if f"{site['site_no']}.json" not in have:
                continue
            h = load(f"hydro/{site['site_no']}.json")
            days = h["daily"]["values"]
            for key in ("p25", "p50", "p75") + (("p10", "p90") if h["kind"] == "gage" else ()):
                self.assertEqual(len(h["daily"][key]), len(days), f"{site['site_no']} {key}")
            if h["kind"] == "gage":
                self.assertEqual(bool(h["nws"]), bool(site["nws_lid"]), f"{site['site_no']} forecast point")
            else:
                self.assertEqual(h["longterm"]["step_days"], 7)
        points = sum(1 for s in gages if s["nws_lid"])       # none when the list of points could never be downloaded
        self.assertTrue(points == 0 or points > 10, f"only {points} NWS forecast points matched")

    def test_chart(self):
        chart = load("chart.json")
        for topic in set(self.meta["chart_topic_data"].values()) | set(self.meta.get("chart_view_data", {}).values()):
            if topic not in chart:
                continue      # a source that failed with no earlier values; the page shows the no-data sentence
            weeks = chart[topic]["weeks"]
            self.assertEqual(weeks, sorted(weeks))
            names = {s["name"] for s in chart[topic]["series"]}
            for fips, series in chart[topic]["places"].items():
                for name, values in series.items():
                    self.assertIn(name, names)
                    self.assertEqual(len(values), len(weeks), f"{topic} {fips} {name}")
                    for v in values:
                        self.assertTrue(v is None or (isinstance(v, (int, float)) and math.isfinite(v)))
        self.assertIn("Drought", chart)
        self.assertIn(STATEWIDE, chart["Drought"]["places"])

    def test_playback(self):
        weekly = load("dm_weekly.json")
        self.assertEqual(len(weekly["weeks"]), len(weekly["state_in_drought"]))
        self.assertEqual(len(weekly["county_worst"]), 115)
        for values in weekly["county_worst"].values():
            self.assertEqual(len(values), len(weekly["weeks"]))
            self.assertTrue(all(v is None or -1 <= v <= 4 for v in values))

    def test_no_bad_words_in_any_text(self):
        for name in ("meta.json", "places.json", "panels.json", "legend.json"):
            with open(os.path.join(DATA, name), encoding="utf-8") as f:
                # JSON's own null is a value, not text: check only inside the strings
                strings = re.findall(r'"((?:[^"\\]|\\.)*)"', f.read())
            bad = [s[:80] for s in strings if BAD_TEXT.search(s)]
            self.assertEqual(bad, [], f"{name} shows NaN, null or undefined")


if __name__ == "__main__":
    unittest.main()
