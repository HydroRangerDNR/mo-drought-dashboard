"""Checks on what the Outlook tab's feature (pipeline/features/g_outlook.py) wrote to site/data/: the data of the two
bottom charts (dock/outlook.json and dock/haz.json) and the paragraph, numbers and hover words of the five views.
Skipped when the pipeline has not run.

    python -m unittest pipeline.tests.test_dock_outlook -v
"""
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


def load(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        return json.load(f)


def plain(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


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

    def test_every_county_has_a_step_and_the_state_the_most_common(self):
        if not self.outlook["counties"]:
            self.skipTest("the outlooks could not be downloaded")
        self.assertEqual(set(self.outlook["counties"]), set(self.counties))
        for view in OUTLOOKS:
            at = [c[view] for c in self.outlook["counties"].values()]
            self.assertEqual(at.count(self.outlook["most"][view]), max(at.count(i) for i in set(at)))

    def test_periods_and_normals(self):
        for view, period in self.outlook["periods"].items():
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
            start = "Drought risk area" if fips in inside else "Not in a drought risk area"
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
