"""Checks on the files the USGS River DroughtCast feature (pipeline/features/f_droughtcast.py) wrote to site/data/:
the "Drought forecast" map view in the Streams topic, its points, dcast/sites.json for the streamgage pop-up card, its
chart and its panels. Skipped when the pipeline has not written them yet.

    python -m unittest pipeline.tests.test_feature_droughtcast -v
"""
import datetime as dt
import json
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.environ.get("SITE_DATA_DIR") or os.path.join(ROOT, "site", "data")
VIEW = "dcast"
WEEKS = 13
# USGS River DroughtCast's categories: a percentile below 5 is extreme, below 10 severe, below 20 moderate.
BREAKS = [(5, "extreme"), (10, "severe"), (20, "moderate")]
COLORS = {"extreme": "#6B3D08", "severe": "#A0652A", "moderate": "#CFA15F", "none": "#D9D9D9"}
BAD_TEXT = re.compile(r"\bNone\b|\bNaN\b|\bnan\b|\bundefined\b|\bnull\b")


def load(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        return json.load(f)


def usgs_class(percentile):
    if percentile is None:
        return None
    for below, key in BREAKS:
        if percentile < below:
            return key
    return "none"


def strings_in(obj):
    """Every text value inside a JSON object."""
    if isinstance(obj, str):
        return [obj]
    if isinstance(obj, dict):
        return [s for v in obj.values() for s in strings_in(v)]
    if isinstance(obj, list):
        return [s for v in obj for s in strings_in(v)]
    return []


@unittest.skipUnless(os.path.exists(os.path.join(DATA, f"views/{VIEW}.geojson")), "the pipeline has not written the view yet")
class DroughtForecast(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.meta = load("meta.json")
        cls.points = load(f"views/{VIEW}.geojson")["features"]
        cls.forecast = load("dcast/sites.json")
        cls.gages = {f["properties"]["site_no"]: f["properties"] for f in load("gages.geojson")["features"]}

    def setUp(self):
        if not self.forecast["sites"]:
            self.skipTest("no forecast yet (the USGS files could not be downloaded and nothing was kept)")

    def test_view_button_and_module(self):
        streams = [b["key"] for b in self.meta["view_buttons"] if b["topic"] == "Streams"]
        self.assertEqual(streams[0], "flow")
        self.assertIn(VIEW, streams)
        self.assertEqual(self.meta["view_info"][VIEW], {"kind": "points", "file": f"views/{VIEW}.geojson",
                                                         "module": "droughtcast"})
        self.assertEqual(self.meta["chart_view_data"][VIEW], VIEW)

    def test_points_are_dashboard_streamgages(self):
        self.assertGreaterEqual(len(self.points), 40)            # 58 in Missouri on Dec 22, 2026
        ids = [f["properties"]["id"] for f in self.points]
        self.assertEqual(len(ids), len(set(ids)))
        for f in self.points:
            p = f["properties"]
            self.assertEqual(p["id"], p["site_no"])
            self.assertIn(p["site_no"], self.forecast["sites"])
            if p["site_no"] in self.gages:                       # a gage not reporting today is not on the gage layer
                self.assertEqual(p["fips"], self.gages[p["site_no"]]["fips"])
            self.assertTrue(p["fips"].startswith("29"))
            self.assertTrue(p["link"].startswith("https://water.usgs.gov/"))
            self.assertEqual(len(p["lines"]), 2)                 # issued and observed; the card shows the weeks

    def test_point_categories_follow_usgs_breaks(self):
        for f in self.points:
            p = f["properties"]
            for week in range(1, WEEKS + 1):
                self.assertEqual(p[f"cls_w{week}"], usgs_class(p[f"pd_w{week}"]), f"{p['site_no']} week {week}")
            self.assertEqual(p["color"], COLORS[p["cls_w1"]] if p["cls_w1"] else "#FFFFFF")
            self.assertEqual(p["hover_line"], self.forecast["sites"][p["site_no"]]["week_lines"][0][0])

    def test_weeks_are_weekly_after_the_issue_date(self):
        weeks = self.forecast["weeks"]
        self.assertEqual([w["week"] for w in weeks], list(range(1, WEEKS + 1)))
        issued = dt.date.fromisoformat(self.forecast["issued"])
        for w in weeks:
            self.assertEqual(dt.date.fromisoformat(w["date"]), issued + dt.timedelta(days=7 * w["week"]))
            self.assertTrue(w["slider_text"].endswith(f"week {w['week']} of 13"))
            self.assertEqual(w["slider_label"], f"Week {w['week']} · {w['day']}")

    def test_site_entries(self):
        for site_no, s in self.forecast["sites"].items():
            for key in ("pd", "lo", "hi", "cls", "week_lines"):
                self.assertEqual(len(s[key]), WEEKS, f"{site_no} {key}")
            for p, lo, hi, cls, lines in zip(s["pd"], s["lo"], s["hi"], s["cls"], s["week_lines"]):
                self.assertEqual(cls, usgs_class(p))
                self.assertTrue(lines and lines[0].startswith("Forecast for "))
                if lo is not None and hi is not None and p is not None:
                    self.assertLessEqual(lo, hi)
            self.assertTrue(s["observed_line"].startswith("Observed "))

    def test_chart_counts_match_the_points(self):
        chart = load("chart.json")[VIEW]
        self.assertEqual(chart["weeks"], [w["date"] for w in self.forecast["weeks"]])
        state = chart["places"]["29000"]
        for i in range(WEEKS):
            for name in ("Moderate", "Severe", "Extreme"):
                expected = sum(1 for f in self.points if f["properties"][f"cls_w{i + 1}"] == name.lower())
                self.assertEqual(state[name][i], expected, f"week {i + 1} {name}")

    def test_panels_for_every_place(self):
        panels = load("panels.json")
        self.assertEqual(len(panels), 116)
        for fips, by_view in panels.items():
            row = by_view[VIEW]
            self.assertTrue(row["nums_html"] and row["chart_title_html"] and row["chart_note"], fips)
        # The numbers count streamgages by how many of the 13 weeks they are forecast in drought (g_dcast.py).
        weeks = [sum(p is not None and p < 20 for p in s["pd"]) for s in self.forecast["sites"].values()]
        text = re.sub(r"<[^>]+>", "|", panels["29000"][VIEW]["nums_html"])
        for label, count in (("Forecast in drought all 13 weeks", weeks.count(WEEKS)),
                             ("Forecast in drought some weeks", sum(0 < w < WEEKS for w in weeks)),
                             ("Not forecast in drought in any week", weeks.count(0))):
            self.assertRegex(text, rf"{label}\|+{count}\|")

    def test_no_bad_words(self):
        texts = strings_in(self.forecast) + strings_in([f["properties"] for f in self.points])
        texts += strings_in([by_view[VIEW] for by_view in load("panels.json").values()])
        texts += strings_in(load("legend.json")[VIEW])
        bad = [t[:80] for t in texts if BAD_TEXT.search(t)]
        self.assertEqual(bad, [])

    def test_source_row(self):
        rows = [s for s in self.meta["sources"] if s["data"] == "Streamflow drought forecast"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["source"], "U.S. Geological Survey, River DroughtCast")
        self.assertTrue(rows[0]["latest"].startswith("Issued "))


if __name__ == "__main__":
    unittest.main()
