"""Checks on the Outlook tab's feature (pipeline/features/g_outlook.py).

Two parts:
- how it reads the outlooks' areas from NOAA's shapes, with made-up shapes: every map cell of an area counts, up to its
  edge; a county in a hairline gap between two areas has the outlook of the nearest; no area means equal chances;
- what it wrote to site/data/: the data of the two bottom charts (dock/outlook.json and dock/haz.json) and the paragraph,
  numbers and hover words of the five views. Skipped when the pipeline has not run.

    python -m unittest pipeline.tests.test_dock_outlook -v
"""
import ast
import json
import os
import re
import unittest
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.environ.get("SITE_DATA_DIR") or os.path.join(ROOT, "site", "data")
STATEWIDE = "29000"
OUTLOOKS = {"c610p": "Precipitation", "c814p": "Precipitation", "c610t": "Temperature", "c814t": "Temperature"}
BAD_TEXT = re.compile(r"\bNaN\b|\bnan\b|\bundefined\b|\bnull\b|\bNone\b|\u2014")


SECTIONS = os.path.join(ROOT, "pipeline", "sections")
FEATURE = os.path.join(ROOT, "pipeline", "features", "g_outlook.py")
READS_SHAPES = {"cells_inside", "points_within", "cpc_at", "cpc_near", "fetch_cpc_areas", "fetch_hazard_areas"}
DAY = 86400000          # milliseconds, as the services write their dates
OPEN = "c610p"          # the outlook whose shapes a test makes up; the other three get one area over everything


def box(x0, y0, x1, y1, **attributes):
    return {"attributes": attributes, "geometry": {"rings": [[[x0, y0], [x0, y1], [x1, y1], [x1, y0], [x0, y0]]]}}


def shape_reader(areas):
    """The feature's functions that read NOAA's shapes, on their own, with the notebook's helpers they use. The service
    answers with `areas`, and Missouri is a rectangle of 4 x 2 degrees."""
    names = {"__file__": os.path.join(SECTIONS, "s01_setup.py")}
    for file, wanted in (("s01_setup.py", None), ("s04_rain.py", {"polygons_at"}),
                         ("s07_outlooks.py", {"cells_by_county", "cpc_k_class", "ms_date", "CPC_URLS", "CPC_PRODUCTS", "HAZARDS_URL"})):
        path = os.path.join(SECTIONS, file)
        with open(path, encoding="utf-8") as f:
            tree = ast.parse(f.read())
        if wanted:
            tree.body = [n for n in tree.body if getattr(n, "name", None) in wanted
                         or isinstance(n, ast.Assign) and getattr(n.targets[0], "id", None) in wanted]
        exec(compile(tree, path, "exec"), names)
    np = names["np"]
    lon, lat = np.meshgrid(names["GRID_LONS"], names["GRID_LATS"])
    names.update(IN_STATE=(lon > -94) & (lon < -90) & (lat > 37) & (lat < 39), CELL_LONS=lon.ravel(), CELL_LATS=lat.ravel(),
                 http_get=lambda *a, **k: {"features": [box(0, 0, 1, 1, start_date=DAY, end_date=5 * DAY, idp_filedate=DAY)]})
    everywhere = [box(-97, 35, -88, 41, prob=60.0, cat="Above", start_date=DAY, end_date=DAY, fcst_date=DAY)]
    period, layer = names["CPC_PRODUCTS"][OPEN]
    names["exact_areas"] = lambda url, sub: areas if (url, sub) in (
        (names["CPC_URLS"][period], layer), (names["HAZARDS_URL"], 7)) else everywhere
    with open(FEATURE, encoding="utf-8") as f:
        tree = ast.parse(f.read())
    tree.body = [n for n in tree.body if getattr(n, "name", None) in READS_SHAPES]
    exec(compile(tree, FEATURE, "exec"), names)
    return names


def county(fips, lon, lat):
    """A county of 0.4 x 0.4 degrees around a point."""
    x0, y0, x1, y1 = lon - 0.2, lat - 0.2, lon + 0.2, lat + 0.2
    return {"fips": fips, "cx": lon, "cy": lat, "bbox": [x0, y0, x1, y1], "rings": [[[x0, y0], [x0, y1], [x1, y1], [x1, y0], [x0, y0]]]}


class ShapesOfTheOutlooks(unittest.TestCase):
    def test_every_cell_of_the_hazards_area_counts(self):
        names = shape_reader([box(-94, 37, -93, 39, label="Severe Drought"), box(-91, 37, -90, 39, label="Critical Wildfire Risk")])
        counties = [county("all", -93.5, 38), county("part", -92.9, 38), county("touched", -92.801, 38), county("out", -92.5, 38), county("fire", -90.5, 38)]
        names["COUNTY_CELLS"] = names["cells_by_county"](counties)
        got = names["fetch_hazard_areas"](counties)
        inside = names["np"].asarray(got["grid"])[names["IN_STATE"]] >= 0
        self.assertAlmostEqual(inside.mean(), 0.25, places=9)       # one of four degrees, to the cell
        self.assertEqual(got["county"], {"all": True, "part": True, "touched": False, "out": False, "fire": False})
        self.assertEqual((got["share"]["all"], got["share"]["touched"], got["share"]["out"]), (100, 0, 0))
        self.assertAlmostEqual(got["share"]["part"], 25, delta=1.3)       # a quarter, to one of 40 columns of points
        self.assertEqual((got["start"], got["end"]), ("1970-01-02", "1970-01-06"))

    def test_the_line_between_two_outlook_areas_is_no_class(self):
        dates = {"start_date": DAY, "end_date": 5 * DAY, "fcst_date": DAY}
        names = shape_reader([box(-94, 37, -92.004, 39, prob=33.0, cat="Above", **dates), box(-91.996, 37, -91, 39, prob=40.0, cat="Above", **dates)])
        got = names["fetch_cpc_areas"]([county("1", -93, 38), county("gap", -92, 38), county("3", -91.5, 38), county("none", -90.5, 38)])
        self.assertEqual({f: c[OPEN] for f, c in got["county"].items()},
                         {"1": ["Above", 33.0], "gap": ["Above", 40.0], "3": ["Above", 40.0], "none": ["EC", None]})
        self.assertEqual({c["c814t"][1] for c in got["county"].values()}, {60.0})
        cells = names["np"].asarray(got["grids"][OPEN])[names["IN_STATE"]].tolist()
        self.assertEqual({k: cells.count(k) / len(cells) for k in set(cells)}, {3: 0.75, 2: 0.25})     # leans wetter; no area


class TheStateOfManyCounties(unittest.TestCase):
    """Which outlook speaks for Missouri when its counties have different ones."""

    def words(self, **counties):
        wanted = {"step_key", "step_text", "step_groups", "kind_of", "kind_counts", "main_step", "is_split", "step_at", "row_text", "WAYS"}
        with open(FEATURE, encoding="utf-8") as f:
            tree = ast.parse(f.read())
        tree.body = [n for n in tree.body if getattr(n, "name", None) in wanted
                     or isinstance(n, ast.Assign) and getattr(n.targets[0], "id", None) in wanted]
        step = lambda side, lo, words, cls: {"side": side, "lo": lo, "words": words, "chance": f"from {lo}%" if lo else "", "cls": cls}      # noqa: E731
        steps = {"wet33": step(1, 33, "Leans wetter", 3), "wet40": step(1, 40, "Leans wetter", 3), "dry": step(-1, 33, "Leans drier", 1),
                 "normal": step(0, 36, "Near normal", 2), "even": step(0, None, "Equal chances", 2)}
        names = {"STEPS": {"c610p": {f"{k}{i}": steps[k] for k, n in counties.items() for i in range(n)}}, "NA": "Not available"}
        exec(compile(tree, FEATURE, "exec"), names)
        return names["row_text"](None, "c610p")

    def test_two_chances_of_one_kind_count_together(self):
        self.assertEqual(self.words(normal=45, wet33=40, wet40=30), "Leans wetter (from 33%)")
        self.assertEqual(self.words(normal=58, wet33=57), "Near normal (from 36%)")

    def test_a_split_state_says_how_many_lean_each_way(self):
        self.assertEqual(self.words(wet33=38, dry=38, normal=18, even=21), "Split (38 counties wetter, 38 drier, 39 with no lean)")
        self.assertEqual(self.words(wet33=40, dry=40, even=35), "Split (40 counties wetter, 40 drier, 35 equal chances)")

    def test_no_data(self):
        self.assertEqual(self.words(), "Not available")


def load(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        return json.load(f)


def plain(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


class StatewideWords(unittest.TestCase):
    """The state's paragraph on days when the counties do not agree, with made-up outlooks."""
    def words(self, *groups, normal="Normal.", meaning="Meaning."):
        """groups: (counties, side, lo, hi, where they are)."""
        steps, areas = {}, {}
        for n, side, lo, hi, where in groups:
            for _ in range(n):
                fips = str(len(steps))
                steps[fips], areas[fips] = {"side": side, "lo": lo, "hi": hi, "words": f"{side} {lo}", "cls": side}, where
        names = {"STEPS": {"c610t": steps}, "EQUAL_CHANCES": 33, "area_name": lambda there: areas[there[0]], "passed": lambda day: False,
                 "CPC_DATES": {}, "normal_sentence": lambda *a: normal, "meaning_sentence": lambda *a: meaning}
        wanted = {"TILT", "TAKE_LETTERS", "step_key", "step_groups", "kind_of", "kind_counts", "main_step", "is_split", "step_at",
                  "strength", "odds", "tilt_sentence", "outlook_take"}
        with open(FEATURE, encoding="utf-8") as f:
            tree = ast.parse(f.read())
        tree.body = [n for n in tree.body if getattr(n, "name", None) in wanted
                     or isinstance(n, ast.Assign) and getattr(n.targets[0], "id", None) in wanted]
        exec(compile(tree, FEATURE, "exec"), names)
        return names["outlook_take"](None, "c610t")

    def test_two_strengths_in_one_part_of_the_state(self):
        west = "western Missouri"
        self.assertEqual(self.words((60, 1, 60, 70, west), (55, 1, 50, 60, west)),
                         "The tilt toward warmth is strong in western Missouri (50-70%). Normal. Meaning.")
        self.assertIn("is clear to strong in western Missouri (40-60%).", self.words((60, 1, 50, 60, west), (55, 1, 40, 50, west)))
        self.assertIn("is strong in western Missouri (60-70%) and less so in eastern Missouri (50-60%).",
                      self.words((60, 1, 60, 70, west), (55, 1, 50, 60, "eastern Missouri")))

    def test_a_long_paragraph_ends_before_its_last_sentence(self):
        north, south = "north-central Missouri", "south-central Missouri"
        said = self.words((35, 1, 70, 80, north), (30, 1, 60, 70, south), (30, -1, 33, 40, south), (20, 0, None, None, north),
                          normal="Normal for those 7 days is about 0.35 in of rain and melted snow.", meaning="M" * 60 + ".")
        self.assertIn("lean neither way. Normal for those 7 days", said)
        self.assertNotIn("M" * 60, said)
        self.assertLess(len(said), 330)


@unittest.skipUnless(os.path.exists(os.path.join(DATA, "dock", "outlook.json")), "no site/data: run the pipeline first")
class OutlookTab(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.outlook, cls.hazard = load("dock/outlook.json"), load("dock/haz.json")
        cls.panels, cls.hover = load("panels.json"), load("hover.json")
        cls.counties = {f["properties"]["fips"]: f["properties"] for f in load("counties.geojson")["features"]}

    def test_steps_are_what_cpc_gives(self):
        for view in OUTLOOKS:
            for step in self.outlook["steps"][view]:
                self.assertIn(step["side"], (-1, 0, 1))
                self.assertIn(step["cls"], range(5))
                if step["side"]:
                    self.assertTrue(33 <= step["lo"] < step["hi"] <= 100, step)
                    # the map's class: 0 and 1 below normal, 3 and 4 above; the outer ones from 50%
                    self.assertEqual(step["cls"], {(1, True): 4, (1, False): 3, (-1, False): 1, (-1, True): 0}[(step["side"], step["lo"] >= 50)])
                else:
                    self.assertEqual(step["cls"], 2)

    def test_every_county_has_a_step_and_the_state_that_of_most(self):
        """The state's step is of the kind most counties have (wetter, drier, near normal, equal chances), and of that kind the
        most common one."""
        if not self.outlook["counties"]:
            self.skipTest("the outlooks could not be downloaded")
        self.assertEqual(set(self.outlook["counties"]), set(self.counties))
        for view in OUTLOOKS:
            steps = self.outlook["steps"][view]
            kinds = [s["side"] or s["words"] for s in steps]
            at = [c[view] for c in self.outlook["counties"].values()]
            most, by_kind = self.outlook["most"][view], [kinds[i] for i in at]
            self.assertEqual(by_kind.count(kinds[most]), max(by_kind.count(k) for k in kinds), view)
            self.assertEqual(at.count(most), max(at.count(i) for i in set(at) if kinds[i] == kinds[most]), view)
            cells = re.findall(r"<td[^>]*>(.*?)</td>", self.panels[STATEWIDE][view]["nums_html"].split("(most counties)")[1])
            self.assertEqual(cells[1].startswith("Split ("), by_kind.count(kinds[most]) * 2 <= len(at), cells[:2])

    def test_periods_and_normals(self):
        for view, period in self.outlook["periods"].items():
            if not period["start"] or not period["end"]:
                continue            # the service gave no dates: the chart shows a sentence
            days = (date.fromisoformat(period["end"]) - date.fromisoformat(period["start"])).days + 1
            self.assertEqual(days, 5 if "610" in view else 7, view)
        for fips, normal in self.outlook["normal"].items():
            for view, value in normal.items():
                if view.endswith("p"):
                    self.assertTrue(0 <= value[0] < 5, (fips, value))       # inches in 5 or 7 days
                    self.assertIn(value[1], plain(self.panels[fips][view]["nums_html"]))
                else:
                    self.assertTrue(-10 < value[1] < value[0] < 110, (fips, value))     # low, then high, degrees F

    def test_hazard_counties(self):
        for fips, county in self.hazard["counties"].items():
            self.assertEqual(county["now"], self.counties[fips]["dm_k"])
            if not county["in"]:
                self.assertFalse(county["share"], fips)         # the map draws nothing in a county that is not in it

    def test_the_words_are_about_the_view(self):
        for fips, by_view in self.panels.items():
            for view, kind in OUTLOOKS.items():
                take, numbers = plain(by_view[view]["take_html"]), plain(by_view[view]["nums_html"])
                self.assertIn(f"{kind} outlook for", numbers)
                self.assertNotRegex(numbers, r"% chance(?! of)")        # "36% chance" alone reads as the chance of rain
                other = "Temperature" if kind == "Precipitation" else "Precipitation"
                self.assertNotIn(other, numbers)
                self.assertNotIn("Drought Monitor", take + numbers)
                self.assertFalse(BAD_TEXT.search(take + " " + numbers), (fips, view, take))
                self.assertLess(len(take), 330, take)
            take, numbers = plain(by_view["haz"]["take_html"]), plain(by_view["haz"]["nums_html"])
            self.assertFalse(BAD_TEXT.search(take + " " + numbers), (fips, take))
            if self.hazard["counties"]:
                self.assertIn("severe drought (D2) or worse", take)     # what the area means, in the outlook's own rule

    def test_the_headline_finds_its_sentence(self):
        """site/js/features/headline.js reads how many counties are in the area, or if the county is, from the card."""
        if not self.hazard["counties"]:
            self.skipTest("the hazards outlook could not be downloaded")
        inside = [f for f, c in self.hazard["counties"].items() if c["in"]]
        lines = lambda fips: re.findall(r">([^<>]+)</div>", self.panels[fips]["haz"]["nums_html"])      # noqa: E731
        said = next((t for t in lines(STATEWIDE) if re.match(r"(\d+|No) count(y|ies)\b", t)), "")
        self.assertTrue(said.startswith(f"{len(inside) or 'No'} count"), said)
        for fips in self.counties:
            share = self.hazard["counties"][fips]["share"]
            start = ("Not in a drought risk area" if fips not in inside else "Drought risk area at the edge of the county" if share is not None and share < 1
                     else "Drought risk area in part of the county" if share is None or share < 99.5 else "Drought risk area for")
            self.assertTrue(any(t.startswith(start) for t in lines(fips)), fips)

    def test_hover_words(self):
        for view in (*OUTLOOKS, "haz"):
            words = self.hover[view]
            self.assertIn("outlook", words["what"])
            for fips, lines in words["fips"].items():
                self.assertTrue(1 <= len(lines) <= 2, (view, fips))
                self.assertFalse(BAD_TEXT.search(" ".join(lines)), (view, fips, lines))


if __name__ == "__main__":
    unittest.main()
