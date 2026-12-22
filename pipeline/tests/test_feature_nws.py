"""Checks on the NWS drought statement lines (pipeline/features/f_nws_statements.py) in site/data/: each county line
reads "NWS <office> drought statement, <date> ›" and links to weather.gov, a county has at most one, the statements
are current (35 days or newer), the statewide line names every office with a county line, and the Sources window has
the "Drought statements" row. Skipped when the pipeline has not written the files.

    python -m unittest pipeline.tests.test_feature_nws -v
"""
import datetime as dt
import json
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.environ.get("SITE_DATA_DIR") or os.path.join(ROOT, "site", "data")
STATEWIDE = "29000"
OFFICES = "St\\. Louis|Kansas City|Springfield|Paducah|Memphis|Quad Cities"
COUNTY_LINE = re.compile(r'^<div style="[^"]+"><a href="(https://www\.weather\.gov/[^"]+)" target="_blank" '
                         r'rel="noopener" style="[^"]+">NWS (' + OFFICES + r') drought statement, '
                         r'([A-Z][a-z]{2} \d{1,2}) ›</a></div>$')
STATEWIDE_LINE = re.compile(r'^<div style="[^"]+">NWS drought statements: (.+)</div>$')
STATEWIDE_LINK = re.compile(r'<a href="(https://www\.weather\.gov/[^"]+)" target="_blank" rel="noopener" '
                            r'style="[^"]+">(' + OFFICES + r'), ([A-Z][a-z]{2} \d{1,2})</a>')


def load(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        return json.load(f)


def statement_day(text, run_day):
    """'Dec 4' -> the latest such date on or before the run day."""
    d = dt.datetime.strptime(f"{text} {run_day.year}", "%b %d %Y").date()
    return d if d <= run_day else d.replace(year=d.year - 1)


@unittest.skipUnless(os.path.exists(os.path.join(DATA, "meta.json")), "the pipeline has not written site/data")
class StatementLines(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.meta = load("meta.json")
        cls.run_day = dt.datetime.fromisoformat(cls.meta["run_started"]).date()
        rail = load("rail_lines.json") if os.path.exists(os.path.join(DATA, "rail_lines.json")) else {}
        cls.county_lines = {fips: [l for l in lines if "drought statement," in l]
                            for fips, lines in rail.items() if fips != STATEWIDE}
        cls.statewide_lines = [l for l in rail.get(STATEWIDE, []) if "NWS drought statements:" in l]
        cls.counties = {f["properties"]["fips"] for f in load("counties.geojson")["features"]}

    def test_sources_row(self):
        rows = [r for r in self.meta["sources"] if r["data"] == "Drought statements"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["cadence"], "As issued")
        self.assertTrue(rows[0]["source"].startswith("National Weather Service"))

    def test_county_lines(self):
        offices = {}
        for fips, lines in self.county_lines.items():
            self.assertIn(fips, self.counties)
            self.assertLessEqual(len(lines), 1, f"{fips} has two statement lines")
            for line in lines:
                m = COUNTY_LINE.match(line)
                self.assertTrue(m, line)
                url, office, day = m.groups()
                self.assertLessEqual((self.run_day - statement_day(day, self.run_day)).days, 35, line)
                offices.setdefault(office, set()).add((url, day))
        for office, statements in offices.items():
            self.assertEqual(len(statements), 1, f"{office} counties show different statements")

    def test_statewide_line_names_every_office(self):
        county_offices = {COUNTY_LINE.match(l).group(2) for lines in self.county_lines.values() for l in lines}
        if not county_offices:
            self.assertEqual(self.statewide_lines, [])
            return
        self.assertEqual(len(self.statewide_lines), 1)
        m = STATEWIDE_LINE.match(self.statewide_lines[0])
        self.assertTrue(m, self.statewide_lines[0])
        named = {office for _, office, _ in STATEWIDE_LINK.findall(m.group(1))}
        self.assertEqual(named, county_offices)


if __name__ == "__main__":
    unittest.main()
