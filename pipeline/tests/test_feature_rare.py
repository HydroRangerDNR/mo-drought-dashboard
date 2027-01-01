"""Checks on the files the "How rare is this" feature (pipeline/features/f_rare.py) wrote to site/data/. Skipped when
the pipeline has not run, or when that run had no NOAA history to build the view from.

    python -m unittest pipeline.tests.test_feature_rare -v
"""
import json
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.environ.get("SITE_DATA_DIR") or os.path.join(ROOT, "site", "data")
STATEWIDE = "29000"
VIEW = "rare"
CLASS_COLORS = ["#6B3D08", "#A0652A", "#CFA15F", "#EAD8AE", "#D9D9D9", "#9FD39A"]   # the Soil moisture view's colors
CLASS_TOPS = [5, 10, 20, 30, 70]       # percent of years as dry or drier at the top of each class (f_rare.py)
BAD_TEXT = re.compile(r"\bNaN\b|\bnan\b|\bundefined\b|\bnull\b|\bNone\b")


def load(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        return json.load(f)


def plain(html):
    return re.sub(r"<[^>]+>", " ", html)


def month_after(first, n):
    year, month = int(first[:4]), int(first[5:7]) - 1 + n
    return f"{year + month // 12:04d}-{month % 12 + 1:02d}"


@unittest.skipUnless(os.path.exists(os.path.join(DATA, "meta.json")), "no site/data: run the pipeline first")
class HowRareIsThis(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.meta = load("meta.json")
        if VIEW not in cls.meta.get("view_info", {}):
            raise unittest.SkipTest("the run did not add the How rare is this view")
        cls.view = load(cls.meta["view_info"][VIEW]["file"])
        cls.panels = load("panels.json")
        chart_file = cls.meta.get("chart_files", {}).get(cls.meta.get("chart_view_data", {}).get(VIEW))
        cls.chart = load(chart_file) if chart_file and os.path.exists(os.path.join(DATA, chart_file)) else None

    def test_button_follows_evaporative_demand(self):
        # other features may add Drought buttons after this one (Plan indices, Condition reports)
        drought = [b["key"] for b in self.meta["view_buttons"] if b["topic"] == "Drought"]
        self.assertEqual(drought[:5], ["dm", "soil", "pdsi", "eddi", VIEW])
        self.assertEqual(self.meta["view_info"][VIEW]["kind"], "counties")

    def test_map_classes(self):
        self.assertEqual([c for c, _ in self.view["classes"]], CLASS_COLORS)
        self.assertEqual(len(self.view["fips"]), 115)
        classed = [c for c in self.view["fips"].values() if c is not None]
        if self.chart is None:
            self.assertFalse(classed, "no county can have a rank without NOAA's history")
        else:
            self.assertGreaterEqual(len(classed), 100, "most counties should have a rank")
        self.assertTrue(all(0 <= c < len(CLASS_COLORS) for c in classed))

    def test_every_place_has_the_panel(self):
        for fips, by_view in self.panels.items():
            row = by_view[VIEW]
            text = plain(row["nums_html"])
            self.assertIn("How rare is this", text, fips)
            self.assertIsNone(BAD_TEXT.search(text), f"{fips}: {BAD_TEXT.search(text)}")
        if self.chart is not None:
            self.assertIn("NOAA statewide Palmer index", plain(self.panels[STATEWIDE][VIEW]["chart_title_html"]))

    def test_legend_and_sources(self):
        legend = plain(load("legend.json")[VIEW])
        self.assertIn("How rare is this: Palmer index", legend)
        self.assertIn("since 1895", legend)
        rows = [s["data"] for s in self.meta["sources"]]
        self.assertIn("How rare is this: Palmer index and precipitation since 1895", rows)

    def test_chart_file(self):
        if self.chart is None:
            self.skipTest("no chart file (no NOAA history this run)")
        weeks = self.chart["weeks"]
        self.assertEqual((self.chart["type"], self.chart["x"]), ("line", "month"))
        self.assertEqual(weeks[0], "1895-01-01")
        self.assertEqual(weeks, [f"{month_after('1895-01', i)}-01" for i in range(len(weeks))], "one value per month")
        self.assertIn(STATEWIDE, self.chart["places"])
        self.assertGreaterEqual(len(self.chart["places"]), 101)
        for fips, series in self.chart["places"].items():
            values = series["Palmer index"]
            self.assertEqual(len(values), len(weeks), fips)
            self.assertTrue(all(v is None or -15 < v < 15 for v in values), fips)
        self.assertTrue(self.chart["marks"], "the statewide record has dry spells to shade")
        for m in self.chart["marks"]:
            self.assertTrue(weeks[0] <= m["from"] <= m["to"] <= weeks[-1], m)
            self.assertIsInstance(m["label"], str)
        self.assertTrue(self.chart["marks"][0]["label"], "the first spell of a drought carries its label")

    def test_map_class_matches_the_rank_in_the_rail(self):
        """A county's color and its "Nth driest" or "Nth wettest" line must agree with its rank in the long record."""
        if self.chart is None:
            self.skipTest("no chart file (no NOAA history this run)")
        month = self.chart["weeks"][-1][5:7]
        checked = 0
        for fips, cls in self.view["fips"].items():
            line = re.search(r"Palmer index, \w+ \d{4}</td>[^>]*>[^<]*?, (\d+)(?:st|nd|rd|th) (driest|wettest)<",
                             self.panels[fips][VIEW]["nums_html"])
            if cls is None or not line or fips not in self.chart["places"]:
                continue
            values = [v for w, v in zip(self.chart["weeks"], self.chart["places"][fips]["Palmer index"])
                      if w[5:7] == month and v is not None]
            rank = {"driest": 1 + sum(v < values[-1] for v in values), "wettest": 1 + sum(v > values[-1] for v in values)}
            self.assertEqual(int(line[1]), rank[line[2]], f"{fips}: {line[0]}")
            percent = 100 * rank["driest"] / len(values)
            expected = next((i for i, top in enumerate(CLASS_TOPS) if percent <= top), len(CLASS_TOPS))
            self.assertEqual(cls, expected, f"{fips}: {rank} of {len(values)}")
            checked += 1
        self.assertGreater(checked, 0)


if __name__ == "__main__":
    unittest.main()
