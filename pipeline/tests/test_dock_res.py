"""Checks on what pipeline/features/g_res.py wrote for the Reservoirs view: the chart's file (dock/res.json), the
paragraph and the hover words of every place, against the lakes' own files. Skipped before the pipeline has run.

    python -m unittest pipeline.tests.test_dock_res -v
"""
import datetime as dt
import json
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.environ.get("SITE_DATA_DIR") or os.path.join(ROOT, "site", "data")
# The counties the lakes lie in: Ralls, Monroe | Macon | Camden, Morgan, Benton, Miller | Taney, Ozark | Hickory, Polk |
# Wayne, Butler | Henry, St. Clair | Cedar, Dade | Stone, Barry | Reynolds | Clay, Clinton.
LAKE_COUNTIES = {"29173", "29137", "29121", "29029", "29141", "29015", "29131", "29213", "29153", "29085", "29167", "29223",
                 "29023", "29083", "29185", "29039", "29057", "29209", "29009", "29179", "29047", "29049"}
BAD_TEXT = re.compile(r"\bNone\b|\bnan\b|\bnull\b|\bundefined\b|—|Drought Monitor", re.I)


def load(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        return json.load(f)


@unittest.skipUnless(os.path.exists(os.path.join(DATA, "dock", "res.json")), "the pipeline has not written dock/res.json")
class ReservoirDock(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dock = load("dock/res.json")
        cls.lakes = {lake["id"]: lake for lake in cls.dock["lakes"]}
        cls.points = {f["properties"]["id"]: f["properties"] for f in load("views/res.geojson")["features"]}
        cls.counties = [f["properties"] for f in load("counties.geojson")["features"]]

    def test_every_county_has_its_lakes_or_the_nearest_ones(self):
        self.assertEqual(set(self.dock["counties"]), {c["fips"] for c in self.counties})
        for fips, entry in self.dock["counties"].items():
            self.assertEqual("lakes" in entry, fips in LAKE_COUNTIES, fips)
            if "near" in entry:
                self.assertEqual(len(set(entry["near"])), 6, fips)
                self.assertGreater(entry["miles"], 0, fips)

    def test_a_dam_is_in_a_county_of_its_lake(self):
        for lake_id, p in self.points.items():
            if p["fips"]:
                self.assertIn(lake_id, self.dock["counties"][p["fips"]]["lakes"])

    def test_days_and_since_match_the_lake_files(self):
        for lake_id, days in self.dock["days"].items():
            record = load(f"reservoirs/{lake_id}.json")
            daily = record["daily"]
            self.assertEqual(self.dock["start"], daily["start"])
            self.assertEqual(days["pool"], daily["pool"], lake_id)
            self.assertEqual(days["normal"], daily["normal_pool"] if record["compared"] else None, lake_id)
            since = self.lakes[lake_id]["since"]
            feet = self.lakes[lake_id]["feet"]
            self.assertEqual(since is not None, feet is not None and feet < 0, lake_id)
            if since:
                start = (dt.date.fromisoformat(since) - dt.date.fromisoformat(daily["start"])).days
                gaps = [p - n for p, n in zip(daily["pool"][start:], daily["normal_pool"][start:]) if p is not None]
                self.assertLess(max(gaps), -0.04, f"{lake_id} was not below normal pool all the time since {since}")

    def test_words_of_every_place(self):
        panels, hover = load("panels.json"), load("hover.json")["res"]
        self.assertTrue(hover["what"].startswith("Reservoir levels, "))
        for fips, by_view in panels.items():
            take = re.sub(r"<[^>]+>", "", by_view["res"]["take_html"])
            self.assertTrue(20 < len(take) < 420, f"{fips}: {take}")
            lines = [] if fips == "29000" else hover["fips"][fips]
            self.assertTrue(fips == "29000" or 1 <= len(lines) <= 2, fips)
            for text in [take, *lines]:
                self.assertIsNone(BAD_TEXT.search(text), f"{fips}: {text}")
            entry = self.dock["counties"].get(fips, {})
            for lake_id in entry.get("lakes") or entry.get("near", [])[:1]:
                about_dams = "near" in entry and "Six dams upstream" in take     # a county on the Missouri River
                self.assertTrue(about_dams or self.lakes[lake_id]["name"] in take, f"{fips}: {take}")
                self.assertIn(self.lakes[lake_id]["name"], " ".join(lines), fips)


if __name__ == "__main__":
    unittest.main()
