"""Checks on the files the Reservoirs feature (pipeline/features/f_reservoirs.py) wrote to site/data/: the map view,
one pop-up file per lake, the Missouri River system file, the panels, the legend and the Sources row. Skipped when the
pipeline has not written them yet.

    python -m unittest pipeline.tests.test_feature_reservoirs -v
"""
import datetime as dt
import json
import math
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.environ.get("SITE_DATA_DIR") or os.path.join(ROOT, "site", "data")
VIEW = "res"
CLASSES = {"#6B3D08": "Over 5 ft below normal", "#CFA15F": "2-5 ft below normal",
           "#D9D9D9": "Within 2 ft of normal", "#2F73B3": "Over 2 ft above normal",
           "#EFEDE8": "Not compared", "#FFFFFF": "Not available"}
LAKES = {"truman", "stockton", "pomme_de_terre", "smithville", "long_branch", "rathbun", "lake_of_the_ozarks",
         "table_rock", "bull_shoals", "norfork", "clearwater", "wappapello", "mark_twain"}
RIVER_COUNTIES = 25     # Missouri counties on the Missouri River
BAD_TEXT = re.compile(r"\bNone\b|\bNaN\b|\bnan\b|\bundefined\b|\bnull\b")
POINT_KEYS = {"id", "name", "color", "shape", "size", "hover_line", "kind_label", "lines", "link", "link_text", "fips"}


def load(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        return json.load(f)


def text_of(html):
    return re.sub(r"<[^>]+>", " ", html)


@unittest.skipUnless(os.path.exists(os.path.join(DATA, "views", f"{VIEW}.geojson")), "the pipeline has not written the Reservoirs view")
class ReservoirFiles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.meta = load("meta.json")
        cls.points = load(f"views/{VIEW}.geojson")["features"]
        cls.by_id = {f["properties"]["id"]: f["properties"] for f in cls.points}
        # The Corps can be down for days. Then no lake has a recent level, and the view says so.
        cls.levels = not all(p["hover_line"].endswith("Not available") for p in cls.by_id.values())

    def test_view_button_and_info(self):
        buttons = [(b["topic"], b["key"], b["label"]) for b in self.meta["view_buttons"]]
        self.assertIn(("Streams", VIEW, "Reservoirs"), buttons)
        self.assertEqual(self.meta["view_info"][VIEW], {"kind": "points", "file": f"views/{VIEW}.geojson", "module": "reservoirs",
                                                     "rail": "tall"})

    def test_every_lake_is_a_point_with_the_page_properties(self):
        self.assertEqual(set(self.by_id), LAKES)
        for f in self.points:
            p = f["properties"]
            self.assertEqual(f["geometry"]["type"], "Point")
            self.assertLessEqual(POINT_KEYS, set(p), p["id"])
            self.assertEqual((p["shape"], p["size"]), ("diamond", 12))
            self.assertIn(p["color"], CLASSES, p["id"])
            self.assertTrue(p["hover_line"].startswith("Reservoir · "), p["hover_line"])
            self.assertTrue(p["link"].startswith("https://"), p["id"])
            self.assertTrue(p["fips"] is None or (p["fips"].startswith("29") and len(p["fips"]) == 5), p["id"])
            for line in p["lines"] + [p["hover_line"], p["kind_label"], p["link_text"]]:
                self.assertIsNone(BAD_TEXT.search(line), f"{p['id']}: {line}")
                self.assertNotIn("—", line)

    def test_class_matches_the_words(self):
        """The color and the hover words agree, and Lake of the Ozarks is never compared with a normal pool."""
        for lake_id, p in self.by_id.items():
            label = CLASSES[p["color"]]
            hover = p["hover_line"]
            if lake_id == "lake_of_the_ozarks":
                self.assertIn(label, ("Not compared", "Not available"))
                self.assertNotIn("normal pool", hover)
                continue
            m = re.search(r"([\d.]+) ft (below|above) normal pool$", hover)
            if label == "Not available":
                self.assertTrue(hover.endswith("Not available"), hover)
                continue
            feet = 0.0 if hover.endswith("At normal pool") else float(m.group(1)) * (-1 if m.group(2) == "below" else 1)
            expected = ("Over 5 ft below normal" if feet < -5 else "2-5 ft below normal" if feet < -2
                        else "Within 2 ft of normal" if feet <= 2 else "Over 2 ft above normal")
            self.assertEqual(label, expected, hover)

    def test_lake_files(self):
        today = dt.date.fromisoformat(self.meta["run_started"][:10])
        full = 0        # lakes with a level on most days: a gauge can be out for months, not most of them
        for lake_id in LAKES:
            path = os.path.join(DATA, "reservoirs", f"{lake_id}.json")
            if not os.path.exists(path):
                self.assertTrue(self.by_id[lake_id]["hover_line"].endswith("Not available"), f"{lake_id} has no file")
                continue
            r = load(f"reservoirs/{lake_id}.json")
            daily = r["daily"]
            start = dt.date.fromisoformat(daily["start"])
            self.assertTrue(390 <= len(daily["pool"]) <= 400, f"{lake_id}: {len(daily['pool'])} days")
            self.assertLessEqual(abs((start + dt.timedelta(days=len(daily["pool"]) - 1) - today).days), 1, lake_id)
            for key in ("normal_pool", "storage", "conservation_top", "conservation_percent", "flood_percent"):
                if daily[key] is not None:
                    self.assertEqual(len(daily[key]), len(daily["pool"]), f"{lake_id} {key}")
            for values in daily.values():
                if isinstance(values, list):
                    self.assertTrue(all(v is None or (isinstance(v, (int, float)) and math.isfinite(v)) for v in values))
            full += sum(v is not None for v in daily["pool"]) > 300
            self.assertEqual(r["compared"], lake_id != "lake_of_the_ozarks")
            if daily["conservation_percent"] is not None:
                shares = [v for v in daily["conservation_percent"] + daily["flood_percent"] if v is not None]
                self.assertTrue(all(0 <= v <= 100 for v in shares), lake_id)
            if lake_id == "lake_of_the_ozarks":
                self.assertTrue(all(v is None for v in daily["normal_pool"]))
                self.assertIsNone(r["flood_pool"])
            elif any(v is not None for v in daily["normal_pool"]) and r["flood_pool"] is not None:
                self.assertGreater(r["flood_pool"], max(v for v in daily["normal_pool"] if v is not None), lake_id)
        self.assertTrue(full >= 9 or not self.levels, f"only {full} lakes have a year of levels")

    def test_missouri_river_system(self):
        if not os.path.exists(os.path.join(DATA, "reservoirs", "mo_river_system.json")):
            self.skipTest("the Corps did not answer and nothing was saved")
        s = load("reservoirs/mo_river_system.json")
        zones = s["zones"]
        self.assertTrue(17 < zones["permanent_top"] < zones["flood_base"] < zones["exclusive_base"] < zones["flood_top"] < 80)
        self.assertAlmostEqual(zones["flood_base"], 56.1, delta=0.5)      # the Corps' base of the flood control zone
        latest = [v for v in s["daily"]["storage"] if v is not None]
        self.assertGreater(len(latest), 300)
        self.assertTrue(15 < latest[-1] < 80, latest[-1])

    def test_panels_legend_and_source(self):
        panels = load("panels.json")
        with_dams = {fips for fips, by_view in panels.items() if "Missouri River reservoirs upstream" in by_view[VIEW]["nums_html"]}
        self.assertEqual(len(with_dams), 1 + RIVER_COUNTIES if self.levels else 0)
        if self.levels:
            self.assertLessEqual({"29000", "29019", "29027"}, with_dams)     # Missouri, Boone, Callaway; not Howell
        self.assertNotIn("29091", with_dams)
        for fips, by_view in panels.items():
            html = by_view[VIEW]["nums_html"]
            words = text_of(html)
            self.assertIn("Reservoir levels", words, fips)
            self.assertIsNone(BAD_TEXT.search(words), fips)
        legend = text_of(load("legend.json")[VIEW])
        # "Not available" is in the legend only on a day when a lake has no number.
        missing = any(CLASSES[p["color"]] == "Not available" for p in self.by_id.values())
        shown = [label for label in CLASSES.values() if label != "Not available" or missing]
        for label in CLASSES.values():
            self.assertEqual(label in legend.replace("&#x27;", "'"), label in shown, label)
        self.assertEqual(load("legend.json")[VIEW].count("<path d=\"M7 1.2L12.8 7L7 12.8L1.2 7Z\""), len(shown))
        rows = [s for s in self.meta["sources"] if s["data"] == "Reservoir levels"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["source"], "U.S. Army Corps of Engineers")
        self.assertNotEqual(rows[0]["level"], "FAIL")


if __name__ == "__main__":
    unittest.main()
