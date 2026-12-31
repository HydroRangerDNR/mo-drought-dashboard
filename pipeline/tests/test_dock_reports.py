"""Checks on what the Condition reports view says and on its chart's data (pipeline/features/g_reports.py and the numbers
in f_reports.py), against the map's own points. Run after the pipeline; skipped when its files are absent.

    python -m unittest pipeline.tests.test_dock_reports -v
"""
import datetime as dt
import html
import json
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.environ.get("SITE_DATA_DIR") or os.path.join(ROOT, "site", "data")
CHART_FILE = os.path.join(DATA, "dock", "reports.json")
STATEWIDE = "29000"
DRY = ("Severely dry", "Moderately dry", "Mildly dry")
FARMING = {"Crop production", "Livestock production", "Agriculture", "Forestry"}
NOT_ABOUT_REPORTS = re.compile(r"\bD[0-4]\b|Drought Monitor|abnormally dry|(moderate|severe|extreme|exceptional) drought", re.I)


def load(*path):
    with open(os.path.join(DATA, *path), encoding="utf-8") as f:
        return json.load(f)


def plain(text):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text))).strip()


@unittest.skipUnless(os.path.exists(CHART_FILE), "no site/data/dock/reports.json: run the pipeline first")
class ConditionReportsWords(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chart = load("dock", "reports.json")
        cls.panels = load("panels.json")
        cls.hover = load("hover.json")["reports"]
        cls.counties = {f["properties"]["fips"]: f["properties"] for f in load("counties.geojson")["features"]}
        cls.reports = []
        for f in load("views", "reports.geojson")["features"]:
            p = f["properties"]
            cls.reports.append({"fips": p["fips"], "date": p["date"], "condition": p["hover_line"].split(" · ")[1],
                                "impacts": set(p["lines"][1].removeprefix("Impacts: ").split(", "))})
        cls.dry = [r for r in cls.reports if r["condition"] in DRY]

    def of(self, fips_list):
        return [r for r in self.reports if r["fips"] in fips_list]

    def words(self, fips, part):
        return plain(self.panels[fips]["reports"][part])

    def test_chart_covers_the_60_days(self):
        first, last = (dt.date.fromisoformat(self.chart[k]) for k in ("first", "last"))
        self.assertEqual((last - first).days, 59)
        self.assertTrue(all(self.chart["first"] <= r["date"] <= self.chart["last"] for r in self.reports))

    def test_neighbors(self):
        near = self.chart["neighbors"]
        self.assertEqual(set(near), set(self.counties))
        for fips, others in near.items():
            self.assertNotIn(fips, others)
            self.assertTrue(1 <= len(others) <= 9, f"{fips} has {len(others)} neighbors")
            self.assertTrue(all(fips in near[o] for o in others), f"{fips} is not its neighbors' neighbor")
        names = {f: p["county"] for f, p in self.counties.items()}
        self.assertEqual({names[f] for f in near["29091"]}, {"Douglas", "Oregon", "Ozark", "Shannon", "Texas"})     # Howell
        self.assertEqual({names[f] for f in near["29510"]}, {"St. Louis"})                                          # St. Louis City
        self.assertEqual({names[f] for f in near["29155"]}, {"Dunklin", "New Madrid"})                              # Pemiscot

    def test_every_place_speaks_of_the_reports_only(self):
        for fips in self.panels:
            text = f"{self.words(fips, 'take_html')} {self.words(fips, 'nums_html')} {self.hover['fips'].get(fips, '')}"
            # An observer may write "extreme drought" in the quoted sentences, so only the page's own words are tested.
            own = re.sub(r"Most recent.*", "", text) if "Most recent" in text else text
            self.assertIsNone(NOT_ABOUT_REPORTS.search(own), f"{fips}: {own[:200]}")
            self.assertIsNone(re.search(r"\bNone\b|\bNaN\b|\bnull\b|—", self.words(fips, "take_html")), fips)
            self.assertLess(len(self.words(fips, "take_html")), 330, fips)

    def test_paragraph_counts_the_neighbors(self):
        for fips in self.counties:
            near = self.of(self.chart["neighbors"][fips])
            n, dry = len(near), sum(1 for r in near if r["condition"] in DRY)
            text = self.words(fips, "take_html")
            if n == 0:
                self.assertIn("No one in a neighboring county has sent one.", text)
            elif n == 1:
                self.assertIn("The one report from neighboring counties " + ("describes" if dry else "does not"), text)
            elif dry == n:
                self.assertIn(f"All {n} reports from neighboring counties describe", text)
            else:
                self.assertIn(f"Of the {n} reports from neighboring counties, {dry or 'none'} describe", text)
            self.assertEqual(not self.of([fips]), "none from here does not mean" in text, fips)

    def test_statewide_paragraph_adds_up(self):
        counts = re.findall(r"(?:Of the|All) (\d+) reports from [^,.]*Missouri(?:, (\d+|none))?", self.words(STATEWIDE, "take_html"))
        for total, dry in counts:
            self.assertLessEqual(int(total), len(self.reports))
            self.assertLessEqual(int(dry) if dry.isdigit() else 0, len(self.dry))
        self.assertLessEqual(sum(int(total) for total, _ in counts), len(self.reports))

    def test_statewide_numbers(self):
        text = self.words(STATEWIDE, "nums_html")
        for condition in {r["condition"] for r in self.reports} - {"Not available"}:
            self.assertIn(f"{condition}: {sum(r['condition'] == condition for r in self.reports)}", text)
        farming = sum(1 for r in self.dry if FARMING & r["impacts"])
        if "Farming and livestock" in text:
            self.assertIn(f"Farming and livestock {farming} of {len(self.dry)}", text)

    def test_county_without_reports_shows_its_neighbors(self):
        for fips in self.counties:
            if self.of([fips]):
                continue
            text = self.words(fips, "nums_html")
            self.assertEqual(bool(self.of(self.chart["neighbors"][fips])), "Most recent from neighboring counties" in text, fips)

    def test_hover(self):
        for fips in self.counties:
            lines, mine = self.hover["fips"][fips], self.of([fips])
            dry = sum(1 for r in mine if r["condition"] in DRY)
            if not mine:
                self.assertEqual(lines, ["No report from this county"])
            elif len(mine) == 1:
                self.assertRegex(lines[0], r"^1 report, [A-Z][a-z]{2} \d+: ")
            else:
                self.assertEqual(lines[0], f"{len(mine)} reports, {'all' if dry == len(mine) else dry or 'none'} dry")
        self.assertRegex(self.hover["what"], r"^Condition reports, last 60 days, to [A-Z][a-z]{2} \d+$")


if __name__ == "__main__":
    unittest.main()
