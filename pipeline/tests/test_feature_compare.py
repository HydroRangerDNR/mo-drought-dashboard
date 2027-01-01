"""Checks on the files of the Compare feature (pipeline/features/f_compare.py) in site/data/: compare/index.json lists
the past weeks the picker offers, in three groups, and every week it lists has a well-formed compare/<date>.geojson in
the Drought Monitor colors, inside the box around Missouri. Skipped when the pipeline has not written the files.

    python -m unittest pipeline.tests.test_feature_compare -v
"""
import datetime as dt
import json
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.environ.get("SITE_DATA_DIR") or os.path.join(ROOT, "site", "data")
GROUPS = ["Recent", "Worst week of each drought year", "Pick a month"]
DM_COLORS = ["#FFFF00", "#FCD37F", "#FFAA00", "#E60000", "#730000"]       # design K, D0 to D4
BOX = (-95.80 - 0.6, 35.95 - 0.6, -89.05 + 0.6, 40.65 + 0.6)            # MO_BBOX widened as fetch_dm_map does
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]
DAY_TEXT = re.compile(r"^[A-Z][a-z]{2} \d{1,2}, \d{4}$")                 # "Aug 21, 2012"


def load(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        return json.load(f)


@unittest.skipUnless(os.path.exists(os.path.join(DATA, "compare", "index.json")), "compare/index.json not written")
class CompareFiles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = load("compare/index.json")
        if not cls.index["now"]:
            raise unittest.SkipTest("no past maps: the Drought Monitor archive did not answer and none were saved")
        cls.groups = {g["label"]: g["weeks"] for g in cls.index["groups"]}
        cls.weeks = [w for g in cls.index["groups"] for w in g["weeks"]]
        cls.now = dt.date.fromisoformat(cls.index["now"])

    def test_index_shape(self):
        self.assertEqual([g["label"] for g in self.index["groups"]], GROUPS)
        self.assertRegex(self.index["now_label"], DAY_TEXT)
        for w in self.weeks:
            self.assertEqual(sorted(w), ["date", "file", "label", "note"])
            self.assertEqual(w["file"], f"compare/{w['date']}.geojson")
            self.assertTrue(w["label"] and w["note"])
            self.assertGreaterEqual(w["date"], "2000-01-04")
            self.assertLess(w["date"], self.index["now"], "this week's own map is the right side, not a choice")
        for weeks in self.groups.values():
            dates = [w["date"] for w in weeks]
            self.assertEqual(len(dates), len(set(dates)))

    def test_recent_weeks_are_52_and_104_weeks_back(self):
        for w in self.groups["Recent"]:
            years = {"1 year ago": 1, "2 years ago": 2}[w["label"]]
            self.assertEqual(dt.date.fromisoformat(w["date"]), self.now - dt.timedelta(weeks=52 * years))

    def test_drought_years(self):
        years = [w["label"] for w in self.groups["Worst week of each drought year"]]
        self.assertEqual(len(years), len(set(years)))
        for w in self.groups["Worst week of each drought year"]:
            self.assertEqual(w["date"][:4], w["label"])
            self.assertLess(int(w["label"]), self.now.year, "the current year joins once it has ended")
            share = int(re.search(r": (\d+)% in severe drought or worse$", w["note"]).group(1))
            self.assertGreaterEqual(share, 25)

    def test_months_are_first_maps_newest_first(self):
        weeks = self.groups["Pick a month"]
        self.assertEqual([w["date"] for w in weeks], sorted((w["date"] for w in weeks), reverse=True))
        for w in weeks:
            d = dt.date.fromisoformat(w["date"])
            self.assertLessEqual(d.day, 7)
            self.assertEqual(w["label"], f"{MONTHS[d.month - 1]} {d.year}")

    def test_every_week_file(self):
        for w in self.weeks:
            shapes = load(w["file"])
            self.assertEqual(shapes["type"], "FeatureCollection")
            for f in shapes["features"]:
                cls = f["properties"]["cls"]
                self.assertIn(cls, range(5))
                self.assertEqual(f["properties"]["color"], DM_COLORS[cls])
                self.assertTrue(f["properties"]["label"].startswith(f"D{cls} "))
                self.assertEqual(f["geometry"]["type"], "MultiPolygon")
                for polygon in f["geometry"]["coordinates"]:
                    for ring in polygon:
                        self.assertGreaterEqual(len(ring), 4, w["file"])
                        self.assertEqual(ring[0], ring[-1], w["file"])
                        for x, y in ring:
                            self.assertTrue(BOX[0] - 1e-6 <= x <= BOX[2] + 1e-6 and BOX[1] - 1e-6 <= y <= BOX[3] + 1e-6,
                                            f"{w['file']} has a point outside the box")

    def test_sources_row(self):
        rows = [r for r in load("meta.json")["sources"] if r["data"] == "Past Drought Monitor maps (Compare)"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["cadence"], "Weekly")


if __name__ == "__main__":
    unittest.main()
