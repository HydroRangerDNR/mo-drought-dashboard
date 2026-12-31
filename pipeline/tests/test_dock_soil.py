"""Checks on the soil moisture and evaporative demand pages (pipeline/features/g_soil.py).

Two parts:
- the words and rules, read from the feature file and run on their own (no data files needed);
- the files the pipeline wrote: the bottom charts' data (dock/soil.json, dock/eddi.json), and that the paragraph, the
  numbers and the hover box of both views are there for every place and say nothing about another dataset. Skipped when
  the pipeline has not run.

    python -m unittest pipeline.tests.test_dock_soil -v
"""
import ast
import json
import math
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.environ.get("SITE_DATA_DIR") or os.path.join(ROOT, "site", "data")
FEATURES = os.path.join(ROOT, "pipeline", "features")
RULES = {"g_soil.py": ["EDDI_STEP", "WEEK", "part_words", "cap1", "rank_words", "rank_line", "area_word", "soil_dryness",
                       "eddi_cut", "eddi_years", "eddi_turn"],
         "f_scorecard.py": ["eddi_percentile"]}
BAD_TEXT = re.compile(r"\bNone\b(?! of| ?<)|\bNaN\b|\bnan\b|\bundefined\b|\bnull\b|—")
ELSEWHERE = re.compile(r"drought monitor|\bD[0-4]\b|abnormally dry|moderate drought|severe drought|half of normal rain", re.I)


def load(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        return json.load(f)


def ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def rules():
    """The feature's own rules: top-level functions and constants, run without the rest of the pipeline."""
    names = {"math": math, "ordinal": ordinal}
    for file, wanted in RULES.items():
        with open(os.path.join(FEATURES, file), encoding="utf-8") as f:
            tree = ast.parse(f.read())
        for node in tree.body:
            targets = [node.name] if isinstance(node, ast.FunctionDef) else []
            if isinstance(node, ast.Assign):
                targets = [n.id for t in node.targets for n in ast.walk(t) if isinstance(n, ast.Name)]
            if set(targets) & set(wanted):
                exec(compile(ast.Module([node], []), file, "exec"), names)
    return names


class Rules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = rules()

    def test_shares_in_words(self):
        words = self.r["part_words"]
        self.assertEqual([words(v) for v in (0, 0.3, 0.6, 88.4, 99.4, 99.7, 100)],
                         ["none", "less than 1%", "1%", "88%", "99%", "almost all", "all"])

    def test_ranks_count_from_the_nearer_end_unless_the_county_is_dry(self):
        words, values = self.r["rank_words"], [9, 8, 8, 5, 3, 1, 1]
        self.assertEqual(words(9, values, "driest", "wettest", True), ("driest", 0))
        self.assertEqual(words(8, values, "driest", "wettest", True), ("2nd driest", 1))
        self.assertEqual(words(3, values, "driest", "wettest", False), ("3rd wettest", 0))
        self.assertEqual(words(3, values, "driest", "wettest", True), ("5th driest", 0))
        self.assertEqual(words(1, values, "driest", "wettest", False), ("wettest", 1))
        self.assertEqual(self.r["rank_line"]("2nd driest", 1, 7, " counties"), "Tied for 2nd driest of 7 counties")
        self.assertEqual(self.r["rank_line"]("driest", 0, 7), "Driest of 7")

    def test_dryness_puts_the_driest_ten_percent_first(self):
        key = self.r["soil_dryness"]
        warren, jasper = key([0, 100, 0, 0, 0, 0]), key([81.5, 16.9, 0, 0, 1.6, 0])
        self.assertGreater(warren, jasper)
        self.assertGreater(key([20, 30, 0, 0, 50, 0]), key([10, 40, 50, 0, 0, 0]))

    def test_percentiles_are_cut_down_so_the_map_class_holds(self):
        cut = self.r["eddi_cut"]
        for below, above, floor in ((1.28, 1.29, 90), (1.64, 1.65, 95), (2.05, 2.06, 98), (0.84, 0.85, 80)):
            self.assertLess(cut(below), floor)
            self.assertGreaterEqual(cut(above), floor)
        self.assertEqual(cut(0), 50.0)
        self.assertEqual(self.r["eddi_years"](1.28), "89 of 100 years")

    def test_turn_compares_the_past_week_with_the_past_four_weeks(self):
        turn = self.r["eddi_turn"]
        self.assertEqual(turn([0, 0, 0, 0, 0, 1.0, 1.2, 1.4]), "up")
        self.assertEqual(turn([2, 2, 2, 2, 2, 1.0, 1.2, 1.39]), "steady")
        self.assertEqual(turn([0, 0, 0, 0, 0, 1.0, 0.9, 0.6]), "down")


@unittest.skipUnless(os.path.exists(os.path.join(DATA, "dock", "soil.json")), "the pipeline has not written the chart files")
class Files(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.panels, cls.hover = load("panels.json"), load("hover.json")
        cls.soil, cls.eddi = load("dock/soil.json"), load("dock/eddi.json")

    def test_every_place_has_its_own_paragraph_and_numbers(self):
        for fips, views in self.panels.items():
            for view in ("soil", "eddi"):
                for part in ("take_html", "nums_html"):
                    html = views[view][part]
                    self.assertTrue(re.sub(r"<[^>]+>", "", html).strip(), (fips, view, part))
                    self.assertIsNone(BAD_TEXT.search(html), (fips, view, part))
                    self.assertIsNone(ELSEWHERE.search(html), (fips, view, part))

    def test_headline_rows_are_kept(self):
        self.assertRegex(self.panels["29000"]["soil"]["nums_html"],
                         r">Soil moisture driest 10%, [^<]+</td><td[^>]*>\d+ counties<")
        for fips, views in self.panels.items():
            if fips != "29000":
                self.assertRegex(views["soil"]["nums_html"], r">Soil moisture, 0-100 cm, [^<]+</td>")

    def test_hover_lines(self):
        for view in ("soil", "eddi"):
            self.assertEqual(len(self.hover[view]["fips"]), 115)
            self.assertTrue(self.hover[view]["what"])
            for fips, lines in self.hover[view]["fips"].items():
                self.assertTrue(1 <= len(lines) <= 2, (view, fips))
                self.assertIsNone(BAD_TEXT.search(" ".join(lines)), (view, fips))

    def test_soil_file(self):
        rows = self.soil["counties"]
        self.assertEqual(len(rows), len({r["fips"] for r in rows}))
        self.assertEqual([r["rank"] for r in rows], sorted(r["rank"] for r in rows))
        for r in rows:
            self.assertAlmostEqual(sum(r["shares"]), 100, delta=0.31)
            self.assertAlmostEqual(r["driest10"], sum(r["shares"][:2]), delta=0.051)
            self.assertEqual(sum(1 for o in rows if o["rank"] == r["rank"]) - 1, r["tied"])

    def test_eddi_file(self):
        self.assertEqual(len(self.eddi["windows"]), 8)
        self.assertIn("29000", self.eddi["places"])
        for fips, place in self.eddi["places"].items():
            self.assertEqual(len(place["pct"]), 8, fips)
            self.assertTrue(all(0 <= p < 100 for p in place["pct"]), fips)
            self.assertIn(place["turn"], ("up", "down", "steady"))


if __name__ == "__main__":
    unittest.main()
