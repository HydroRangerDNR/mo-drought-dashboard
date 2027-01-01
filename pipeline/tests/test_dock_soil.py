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
RULES = {"g_soil.py": ["EDDI_STEP", "EDDI_HIGH_Z", "WEEK", "MAX_TIED", "part_words", "cap1", "end_names", "first_classes",
                       "soil_standing", "soil_compared", "eddi_cut", "thirst_words", "eddi_turn", "eddi_level", "eddi_two_weeks",
                       "eddi_flash", "eddi_rank"],
         "f_scorecard.py": ["eddi_percentile"]}
NO_DATA = "is not available today"
BAD_TEXT = re.compile(r"\bNone\b(?! of| ?<)|\bNaN\b|\bnan\b|\bundefined\b|\bnull\b|—")
ELSEWHERE = re.compile(r"drought monitor|\bD[0-4]\b|abnormally dry|moderate drought|severe drought|half of normal rain", re.I)


def load(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        return json.load(f)


def ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def rules(**given):
    """The feature's own rules: top-level functions and constants, run without the rest of the pipeline. given: the data
    they read (BY_FIPS, EDDI ...)."""
    names = {"math": math, "ordinal": ordinal, "NA": "Not available", **given}
    for file, wanted in RULES.items():
        with open(os.path.join(FEATURES, file), encoding="utf-8") as f:
            tree = ast.parse(f.read())
        found = set()
        for node in tree.body:
            targets = [node.name] if isinstance(node, ast.FunctionDef) else []
            if isinstance(node, ast.Assign):
                targets = [n.id for t in node.targets for n in ast.walk(t) if isinstance(n, ast.Name)]
            if set(targets) & set(wanted):
                exec(compile(ast.Module([node], []), file, "exec"), names)
                found.update(targets)
        assert set(wanted) <= found, f"{file} has no {set(wanted) - found}"
    return names


class Rules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = rules()

    def test_shares_in_words(self):
        words = self.r["part_words"]
        self.assertEqual([words(v) for v in (0, 0.3, 0.6, 88.4, 99.4, 99.7, 100)],
                         ["none", "less than 1%", "1%", "88%", "99%", "almost all", "all"])

    def test_a_share_is_rounded_once(self):
        # Callaway County, Dec 30 2026: 23 and 54 of 87 map cells are 26.4% and 62.1%, together 88.5057%.
        self.assertEqual(round(self.r["first_classes"]([23, 54, 9, 1, 0, 0], 2)), 89)

    def test_ends_never_name_a_part_of_a_tie(self):
        names = rules(BY_FIPS={k: {"county": k.upper()} for k in "abcdefg"})["end_names"]
        self.assertEqual(names({"a": 3, "b": 9, "c": 5, "d": 1}), "B, C, A")
        self.assertEqual(names({"a": 3, "b": 9, "c": 5, "d": 1}, largest=False), "D, A, C")
        self.assertEqual(names({"a": 9, "b": 5, "c": 5, "d": 5}), "A")
        self.assertEqual(names({"a": 9, "b": 9, "c": 9, "d": 9, "e": 1}), "A, B, C, D")
        self.assertEqual(names({k: 9 for k in "abcde"}), "5 counties tied")

    def test_a_county_s_place_by_its_share(self):
        r = rules(SOIL_RANKING=[None] * 115)
        for rank, tied, share, card, hover in (
                (40, 0, 88.5, "40th of 115", "40th most of 115 counties"),
                (29, 1, 97.9, "29th, tied with 1", "Tied for 29th most of 115 counties"),
                (1, 26, 100, "1st, tied with 26", "As in 26 other counties"),
                (1, 0, 100, "1st of 115", "The most of 115 counties"),
                (82, 33, 0, "Last, tied with 33", "As in 33 other counties"),
                (1, 114, 0, "Last, tied with 114", "As in every other county")):
            row = {"rank": rank, "tied": tied, "driest10": share}
            self.assertEqual((r["soil_standing"](row), r["soil_compared"](row)), (card, hover))

    def test_percentiles_are_cut_down_so_the_map_class_holds(self):
        cut = self.r["eddi_cut"]
        for below, above, floor in ((1.28, 1.29, 90), (1.64, 1.65, 95), (2.05, 2.06, 98), (0.84, 0.85, 80)):
            self.assertLess(cut(below), floor)
            self.assertGreaterEqual(cut(above), floor)
        self.assertEqual(cut(0), 50.0)
        self.assertEqual(self.r["thirst_words"](1.28), "thirstier than 89 of 100 years")
        self.assertEqual(self.r["thirst_words"](-1.5), "less thirsty than 93 of 100 years")

    def test_a_turn_is_one_map_class(self):
        turn = self.r["eddi_turn"]
        self.assertEqual([turn(1.0, 1.4), turn(1.0, 1.39), turn(1.0, 0.6), turn(-2.0, -1.0)], ["up", "steady", "down", "up"])

    def test_the_paragraph_ties_the_map_to_the_past_week(self):
        said = self.r["eddi_two_weeks"]
        start = " Over the 2 weeks on the map it was "
        for before, z, week, text in (
                (1.38, 1.45, 2.16, "high here, and it rose further in the past week."),
                (0.42, 0.48, 1.25, "near normal here, but it rose to high in the past week."),
                (-1.2, -1.5, -0.5, "low here, but it rose in the past week."),
                (1.3, 1.45, 0.2, "high here, but it fell in the past week."),
                (0.2, 0.1, -1.0, "near normal here, and it fell in the past week."),
                (None, 0.1, None, "near normal here.")):
            self.assertEqual(said(z, week, before), start + text)
        self.assertEqual((said(1.45, 1.5, 1.4), said(1.45, None, None)), ("", ""))       # the headline says it is high

    def test_the_paragraph_names_no_rise_the_title_does_not(self):
        said = self.r["eddi_two_weeks"]
        # Marion County, Dec 26 2026: a class above its 2 weeks, not above its 4 weeks ("has stayed thirsty").
        self.assertEqual(said(1.04, 1.77, 1.51), "")
        self.assertEqual(said(0.5, 0.95, 0.8), " Over the 2 weeks on the map it was near normal here.")
        # The title says "getting thirstier" (0 to 0.9), so the paragraph does not say that it fell (1.5 to 0.9).
        self.assertEqual(said(1.5, 0.9, 0.0), "")

    def test_a_rank_counts_from_the_nearer_end_unless_demand_is_high(self):
        rank = rules(EDDI=dict(enumerate([2.0, 1.5, 1.5, 0.9, 0.5, 0.3, 0.3])))["eddi_rank"]
        self.assertEqual([rank(z) for z in (2.0, 1.5, 0.9, 0.5, 0.3)],
                         ["Strongest of 7", "Tied for 2nd strongest of 7", "4th strongest of 7", "3rd weakest of 7",
                          "Tied for weakest of 7"])

    def test_no_flash_drought_signal_only_with_both_sources(self):
        def flash(signal, eddi, soil):
            return rules(flash_signal=lambda fips: signal, EDDI=eddi, SOIL=soil)["eddi_flash"]("29027")
        both, none = {"29027": 0}, {}
        self.assertEqual(flash("None", both, both), "None")
        self.assertEqual((flash("None", both, none), flash("None", none, both)), ("Not available", "Not available"))
        self.assertEqual(flash("Signal present", both, none), "Signal present")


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
        """headline.js finds these rows by their labels. A day without the soil map has a sentence in their place."""
        for fips, views in self.panels.items():
            card = views["soil"]["nums_html"]
            if not self.soil["counties"]:
                self.assertIn(NO_DATA, card, fips)
            elif fips == "29000":
                self.assertRegex(card, r">Soil moisture driest 10%, [^<]+</td><td[^>]*>\d+ count(y|ies)<")
            else:
                self.assertRegex(card, r">Soil moisture, 0-100 cm, [^<]+</td>|has no values in", fips)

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
            self.assertAlmostEqual(r["driest10"], sum(r["shares"][:2]), delta=0.101)      # each rounded on its own
            self.assertAlmostEqual(r["percent"], r["driest10"], delta=0.501)
            self.assertEqual(sum(1 for o in rows if o["rank"] == r["rank"]) - 1, r["tied"])

    def test_eddi_file(self):
        """Empty when NOAA's files could not be read and none are saved: the page then shows a sentence."""
        if not self.eddi["places"]:
            self.assertEqual((self.eddi["date"], self.eddi["windows"]), (None, []))
            return
        self.assertEqual(len(self.eddi["windows"]), 8)
        self.assertIn("29000", self.eddi["places"])
        for fips, place in self.eddi["places"].items():
            self.assertEqual(len(place["pct"]), 8, fips)
            self.assertTrue(all(0 <= p < 100 for p in place["pct"]), fips)
            self.assertIn(place["turn"], ("up", "down", "steady"))
            take = self.panels[fips]["eddi"]["take_html"]
            self.assertFalse("it rose" in take and place["turn"] != "up", fips)
            self.assertFalse("it fell" in take and place["turn"] != "down", fips)


if __name__ == "__main__":
    unittest.main()
