"""Checks on the words of the "Drought forecast" view (pipeline/features/g_dcast.py): its titles, paragraphs and counts
for made-up forecasts of every shape (no drought, steady, growing, easing, a peak, values missing), because the real
forecast of a day shows only one of them, and on the files the last run wrote (skipped when there are none).

    python -m unittest pipeline.tests.test_dock_dcast -v
"""
import ast
import datetime as dt
import html
import json
import math
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.environ.get("SITE_DATA_DIR") or os.path.join(ROOT, "site", "data")
PIPELINE = os.path.join(ROOT, "pipeline")
DRY, WET = 15.0, 40.0
BAD_TEXT = re.compile(r"\bNone\b|\bNaN\b|\bnan\b|\bundefined\b|\bnull\b|—")


def pipeline_names():
    """The functions and constants of the sections and features the view's words use, without running any download:
    only definitions and plain constants are executed."""
    names = {"math": math, "re": re, "html": html, "dt": dt}
    for path in ("sections/s01_setup.py", "sections/s09_words.py", "features/f_droughtcast.py", "features/g_dcast.py"):
        with open(os.path.join(PIPELINE, path), encoding="utf-8") as f:
            tree = ast.parse(f.read())
        for node in tree.body:
            simple = isinstance(node, ast.Assign) and not any(
                isinstance(n, (ast.Call, ast.Name)) and not isinstance(getattr(n, "ctx", None), ast.Store)
                for n in ast.walk(node.value))
            if isinstance(node, ast.FunctionDef) or simple:
                exec(compile(ast.Module([node], []), path, "exec"), names)
    names["DCAST_WEEKS"] = list(range(1, 14))
    return names


def site(number, fips, pd, name="Test Creek at Town", observed=DRY, lat=38.5, lon=-92.0):
    known = [p is not None for p in pd]
    return {"site_no": number, "name": name, "fips": fips, "pd": pd, "observed": observed, "lat": lat, "lon": lon,
            "lo": [3.0 if k else None for k in known], "hi": [45.0 if k else None for k in known],
            "flow": [12.0] * 13, "flow_lo": [5.0] * 13, "flow_hi": [30.0] * 13}


class Words(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = pipeline_names()
        cls.p["COUNTIES"] = [
            {"fips": "29001", "county": "Upper", "county_name": "Upper County", "cx": -92.0, "cy": 40.0},
            {"fips": "29003", "county": "Middle", "county_name": "Middle County", "cx": -92.0, "cy": 38.5},
            {"fips": "29005", "county": "Lower", "county_name": "Lower County", "cx": -92.0, "cy": 37.0},
            {"fips": "29007", "county": "Empty", "county_name": "Empty County", "cx": -92.0, "cy": 38.0}]
        cls.p["BY_FIPS"] = {c["fips"]: c for c in cls.p["COUNTIES"]}
        start = dt.date(2026, 12, 30)
        cls.p["DCAST_DATES"] = {0: "2026-12-29", **{w: (start + dt.timedelta(days=7 * w)).isoformat() for w in range(1, 14)}}
        cls.p["DCAST_ISSUED"] = "2026-12-30"

    def load(self, sites):
        """Sets the forecast the view's words are about, as the end of g_dcast.py does."""
        p = self.p
        p["DCAST_SITES"] = sites
        ranked = sorted(sites, key=p["dcast_rank"])
        p["DCAST_RANKED"] = ranked
        p["DCAST_BY_FIPS"] = {f: [s for s in ranked if s["fips"] == f] for f in {s["fips"] for s in sites}}
        p["DCAST_BY_REGION"] = {r: [s for s in ranked if p["dcast_region"](s["fips"]) == r] for r in ("north", "central", "south")}

    def state(self, counts):
        """30 streamgages, 10 in each part of the state, of which counts[w] are in drought in week w + 1."""
        self.load([site(f"{i:02d}", ("29005", "29003", "29001")[i // 10], [DRY if i < n else WET for n in counts]) for i in range(30)])
        return self.p["dcast_place_title"](None)

    def test_statewide_titles(self):
        up = [2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 22, 24, 26]
        self.assertEqual(self.state([5, 8, 10, 12, 15, 18, 20, 22, 19, 15, 12, 10, 8]),
                         "Streamflow drought is forecast to peak in late February, at 22 of 30 gages")
        self.assertEqual(self.state(up), "Streamflow drought is forecast to grow, from 2 of 30 gages on Jan 6 to 26 by Mar 31")
        self.assertEqual(self.state(up[::-1]), "Streamflow drought is forecast to ease, from 26 of 30 gages on Jan 6 to 2 by Mar 31")
        self.assertEqual(self.state([10, 11, 12, 12, 11, 10, 9, 9, 10, 11, 12, 11, 10]),
                         "Streamflow drought is forecast to hold steady through Mar 31, at 9 to 12 of 30 gages")
        self.assertEqual(self.state([30] * 13), "Streamflow drought is forecast to hold steady through Mar 31, at 30 of 30 gages")
        self.assertEqual(self.state([0] * 13), "No streamflow drought is forecast through Mar 31 at any of 30 gages")
        self.assertIn("is out of streamflow drought at all 30", self.p["dcast_take"](None))
        # A count that falls and comes back does not simply "ease", nor "grow".
        self.assertEqual(self.state([30, 20, 12, 8, 6, 5, 5, 6, 10, 15, 20, 25, 29]),
                         "Streamflow drought is forecast to ease to 5 of 30 gages in early February, then rise to 29")
        self.assertEqual(self.state([12, 11, 10, 9, 8, 7, 5, 5, 6, 7, 8, 9, 10]),
                         "Streamflow drought is forecast to ease to 5 of 30 gages in mid-February, then rise to 10")
        self.assertEqual(self.state([28, 20, 12, 8, 6, 5, 5, 6, 10, 15, 20, 25, 30]),
                         "Streamflow drought is forecast to ease to 5 of 30 gages in early February, then rise to 30")
        self.assertEqual(self.state([10, 9, 8, 6, 4, 3, 3, 3, 4, 4, 5, 5, 5]),
                         "Streamflow drought is forecast to ease, from 10 of 30 gages on Jan 6 to 5 by Mar 31")

    def test_statewide_paragraph(self):
        self.state([5, 8, 10, 12, 15, 18, 20, 22, 19, 15, 12, 10, 8])
        self.assertEqual(self.p["dcast_take"](None),
                         "Low flow is forecast to be most widespread around Feb 24: 10 of 10 gages in the south, 10 of 10 in central Missouri "
                         "and 2 of 10 in the north. This is the most likely outcome, not a sure one: at all 22 gages, the range the "
                         "USGS is 90% sure of also covers flows above drought level.")
        self.state([0, 0, 1, *[0] * 10])
        self.assertIn("1 of 10 gages in the south, 0 of 10 in central", self.p["dcast_take"](None))
        self.assertIn("at that one gage, the range", self.p["dcast_take"](None))
        self.state([4] * 13)
        self.p["DCAST_SITES"][0]["hi"] = [19.0] * 13
        self.assertIn("at 3 of those 4 gages, the range", self.p["dcast_take"](None))

    def test_when_a_streamgage_is_in_drought(self):
        words = lambda dry, missing=(): self.p["dcast_weeks_words"](
            site("1", "29001", [None if w in missing else DRY if w in dry else WET for w in range(1, 14)]))
        self.assertEqual(words([]), "out of drought through Mar 31")
        self.assertEqual(words(range(1, 14)), "in drought all 13 weeks")
        self.assertEqual(words(range(1, 6)), "in drought through Feb 3")
        self.assertEqual(words(range(3, 14)), "in drought from Jan 20 on")
        self.assertEqual(words(range(2, 5)), "in drought from Jan 13 to Jan 27")
        self.assertEqual(words([8]), "in drought only around Feb 24")
        self.assertEqual(words([1, 2, 7]), "in drought in 3 of the next 13 weeks")
        # A week without a forecast is not "no drought": it is left out of both numbers.
        self.assertEqual(words(range(1, 12), missing=[13]), "in drought in 11 of the 12 weeks with a forecast")
        self.assertEqual(words([], missing=[13]), "out of drought through Mar 24")

    def test_county_words(self):
        self.load([site("1", "29001", [WET] * 13, "Big River at Upper", observed=None, lat=40.0),
                   site("2", "29003", [DRY] * 13, "Big River at Middle"), site("3", "29003", [4.0] * 13, "Big River near End"),
                   site("4", "29005", [None, *[DRY] * 12], "Elk Fork at Lower", lat=37.0)])
        title, take = self.p["dcast_place_title"], self.p["dcast_take"]
        upper, middle, lower, empty = self.p["COUNTIES"]
        self.assertEqual(title(upper), "No drought is forecast at Big River at Upper through Mar 31")
        self.assertIn("had no flow reading on Dec 29, and is forecast out of drought from Jan 6 through Mar 31.", take(upper))
        # Two streamgages on one river keep their whole names, and the one in the worse drought comes first.
        self.assertEqual(title(middle), "Driest of 2 forecast gages here: Big River near End, in drought all 13 weeks")
        self.assertEqual(title(lower), "Elk Fork at Lower is forecast in drought in 12 of the 12 weeks with a forecast")
        self.assertEqual(title(empty), "Empty County has no forecast gage. Central Missouri: up to 2 of 2 in drought")
        self.assertTrue(take(empty).startswith("The nearest forecast gage, Big River at Middle (about 35 miles north), is forecast "
                                               "in drought all 13 weeks."), take(empty))
        self.assertTrue(take(middle).startswith("Over the next 13 weeks, both of the county's forecast gages are forecast in drought "
                                                "for a week or more. Big River near End was in moderate"), take(middle))
        nearest, miles, way = self.p["dcast_nearest"](empty)
        self.assertEqual((nearest["fips"], way), ("29003", "north"))
        self.assertAlmostEqual(miles, 35, delta=1)            # half a degree of latitude is about 34.5 miles

    def test_a_dry_spell_that_ends(self):
        """In drought when last read, but not forecast in drought: the flow does not "stay" out of drought."""
        upper = self.p["COUNTIES"][0]
        self.load([site("1", "29001", [WET] * 13, "Big River at Upper")])
        self.assertIn("Big River was in moderate streamflow drought on Dec 29, but is forecast out of drought from Jan 6 through "
                      "Mar 31.", self.p["dcast_take"](upper))
        self.load([site("1", "29001", [WET] * 13, "Big River at Upper", observed=WET)])
        self.assertIn("was not in streamflow drought on Dec 29, and its most likely flow stays out of drought through Mar 31.",
                      self.p["dcast_take"](upper))
        self.load([site("1", "29001", [WET] * 13, "Big River at Upper"), site("2", "29001", [WET] * 13, "Elk Fork at Upper")])
        self.assertIn("neither of the county's 2 forecast gages is forecast in drought.", self.p["dcast_take"](upper))

    def test_last_weeks_without_a_forecast(self):
        """The title and the paragraph end where the forecast ends."""
        upper = self.p["COUNTIES"][0]
        self.load([site("1", "29001", [WET] * 11 + [None, None], "Big River at Upper", observed=WET)])
        self.assertEqual(self.p["dcast_place_title"](upper), "No drought is forecast at Big River at Upper through Mar 17")
        self.assertIn("stays out of drought through Mar 17.", self.p["dcast_take"](upper))
        self.assertEqual(self.p["dcast_hover"](upper), ["Big River: forecast out of drought through Mar 17"])

    def test_how_many_of_a_countys_streamgages(self):
        words = lambda *dry: self.p["dcast_how_many"]([site(str(i), "29001", [DRY if d else WET] * 13) for i, d in enumerate(dry)])
        self.assertEqual(words(1), "")
        self.assertEqual(words(1, 1, 1), "Over the next 13 weeks, all 3 of the county's forecast gages are forecast in drought for a week or more.")
        self.assertEqual(words(1, 1, 0), "Over the next 13 weeks, 2 of the county's 3 forecast gages are forecast in drought for a week or more.")
        self.assertEqual(words(1, 0), "Over the next 13 weeks, 1 of the county's 2 forecast gages is forecast in drought for a week or more.")
        self.assertEqual(words(0, 0, 0), "Over the next 13 weeks, none of the county's 3 forecast gages is forecast in drought.")

    def test_ties_in_the_list_of_severe_forecasts(self):
        self.load([site(f"{i}", "29001", [4.0] * weeks + [DRY] * (13 - weeks), f"River {i}") for i, weeks in enumerate([9, 8, 7, 6, 5, 3, 3, 3, 1])])
        card = self.p["dcast_state_numbers"]()
        self.assertIn("River 5", card)
        self.assertNotIn("River 6", card)
        self.assertIn("2 more gages have 3 of 13 too.", card)

    def test_values_keep_their_side_of_a_category_edge(self):
        """USGS calls 19.974 moderate drought; rounded to one decimal it would be 20.0, which is none."""
        self.assertEqual(self.p["dcast_class"](self.p["dcast_percentile"]("19.97436")), "moderate")
        self.assertEqual(self.p["dcast_class"](self.p["dcast_percentile"]("4.98213")), "extreme")
        self.assertEqual(self.p["dcast_class"](self.p["dcast_percentile"]("20")), "none")
        self.assertIsNone(self.p["dcast_percentile"]("999"))

    def test_firm_ranges_are_called_firm(self):
        s = site("1", "29001", [DRY] * 13)
        self.assertEqual(self.p["dcast_sure_words"](s), "It is not certain: in all 13 weeks forecast in drought, the range the USGS "
                         "is 90% sure of also covers flows above drought level.")
        two = site("1", "29001", [DRY] * 2 + [WET] * 11)
        self.assertIn("in both weeks forecast in drought", self.p["dcast_sure_words"](two))
        s["hi"] = [19.0] * 13
        self.assertIn("firm", self.p["dcast_sure_words"](s))
        s["hi"] = [None] * 13
        self.assertEqual(self.p["dcast_sure_words"](s), "")


@unittest.skipUnless(os.path.exists(os.path.join(DATA, "dock/dcast.json")), "the pipeline has not written the chart yet")
class Files(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        def load(name):
            with open(os.path.join(DATA, name), encoding="utf-8") as f:
                return json.load(f)
        cls.dock, cls.forecast = load("dock/dcast.json"), load("dcast/sites.json")
        cls.panels, cls.hover = load("panels.json"), load("hover.json")["dcast"]

    def setUp(self):
        if not self.forecast["sites"]:
            self.skipTest("no forecast in the last run")

    def test_every_streamgage_is_in_one_part_of_the_state(self):
        placed = [s for r in self.dock["regions"] for s in r["sites"]]
        self.assertEqual(sorted(placed), sorted(self.forecast["sites"]))

    def test_every_place_has_words(self):
        self.assertEqual(set(self.dock["places"]), set(self.panels))
        for fips, place in self.dock["places"].items():
            panel = self.panels[fips]["dcast"]
            words = [place["title"], panel["take_html"], panel["nums_html"]] + self.hover["fips"].get(fips, [])
            self.assertTrue(place["title"] and panel["take_html"] and panel["nums_html"], fips)
            self.assertFalse([w[:80] for w in words if BAD_TEXT.search(w)], fips)
            self.assertLessEqual(len(place["title"]), 95, place["title"])
            if place["site"]:
                self.assertEqual(self.forecast["sites"][place["site"]]["fips"], fips)
        self.assertEqual(set(self.hover["fips"]), set(self.dock["places"]) - {"29000"})


if __name__ == "__main__":
    unittest.main()
