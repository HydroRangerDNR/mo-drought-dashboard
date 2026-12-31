"""Checks on what pipeline/features/g_palmer.py wrote for the Palmer index and How rare is this views: the facts of their
bottom charts (dock/pdsi.json, dock/rare.json), the Palmer view's numbers and hover words, and both paragraphs. The
numbers are counted here again from NOAA's monthly values (charts/rare_palmer.json). The drawn charts are checked by
tests/dock_checks/pdsi.py and rare.py. Skipped when the pipeline has not run or had no NOAA history.

    python -m unittest pipeline.tests.test_dock_palmer -v
"""
import html
import json
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.environ.get("SITE_DATA_DIR") or os.path.join(ROOT, "site", "data")
STATEWIDE = "29000"
BAD_TEXT = re.compile(r"\b(?:NaN|nan|undefined|null|None)\b|\u2014")
NOT_ABOUT_DM = re.compile(r"\bD[0-4]\b|drought monitor|abnormally dry|(?:moderate|severe|extreme|exceptional) drought", re.I)


def load(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        return json.load(f)


def plain(text):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text))).strip()


def rows_of(panel):
    """{label: value} of a numbers panel's rows."""
    return {plain(a): plain(b) for a, b in re.findall(r"<tr><td[^>]*>([^<]*)</td><td[^>]*>([^<]*)</td></tr>", panel)}


def side(v):
    """-1 below normal, 1 above, 0 at normal."""
    return (v > 0) - (v < 0)


@unittest.skipUnless(os.path.exists(os.path.join(DATA, "charts", "rare_palmer.json")), "no Palmer history: run the pipeline first")
class PalmerViews(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        record = load("charts/rare_palmer.json")
        cls.months = [w[:7] for w in record["weeks"]]
        cls.record = {f: p["Palmer index"] for f, p in record["places"].items()}
        cls.chart, cls.rare = load("dock/pdsi.json"), load("dock/rare.json")
        if cls.chart["month"] != cls.months[-1]:
            raise unittest.SkipTest("the latest county values and the long record end in different months")
        cls.counties = {f: v for f, v in cls.record.items() if f != STATEWIDE}
        cls.latest = {f: v[-1] for f, v in cls.counties.items()}
        cls.panels = load("panels.json")
        cls.hover = load("hover.json")["pdsi"]

    def test_chart_values_are_noaas(self):
        self.assertEqual(sorted(self.chart["places"]), sorted(self.record))
        n = len(self.chart["places"][STATEWIDE]["values"])
        self.assertEqual(self.chart["first"], self.months[-n])
        for fips, own in self.counties.items():
            self.assertEqual(self.chart["places"][fips]["values"], own[-n:], fips)
        average = [sum(column) / len(column) for column in zip(*(v[-n:] for v in self.counties.values()))]
        for drawn, value in zip(self.chart["places"][STATEWIDE]["values"], average):
            self.assertAlmostEqual(drawn, value, delta=0.00501)

    def test_spells(self):
        """Each spell stays on one side of 0, reaches -1 or +1, and could not be longer."""
        for fips, place in self.chart["places"].items():
            values = place["values"]
            for a, b in place["spells"]:
                part = values[max(a, 0):b + 1]
                self.assertEqual(len({side(v) for v in part}), 1, f"{fips} {a}-{b}")
                if a > 0:
                    self.assertGreaterEqual(max(abs(v) for v in part), 1 - 0.005, f"{fips} {a}-{b}")
                    self.assertNotEqual(side(values[a - 1]), side(values[a]), f"{fips}: the spell began before {a}")
                if b + 1 < len(values):
                    self.assertNotEqual(side(values[b]), side(values[b + 1]), f"{fips}: the spell went on after {b}")
            now = place["now"]
            if now["side"] == "near":
                self.assertLess(max(abs(v) for v in values[-now["months"]:]), 1, fips)
            else:
                self.assertEqual(place["spells"][-1], [len(values) - now["months"], len(values) - 1], fips)

    def test_palmer_numbers(self):
        rows = rows_of(self.panels[STATEWIDE]["pdsi"]["nums_html"])
        average = sum(self.latest.values()) / len(self.latest)
        self.assertTrue(rows[next(k for k in rows if re.match(r"Palmer index, \w+, state average$", k))]
                        .startswith(f"{average:+.2f}, "), "the row headline.js reads")
        self.assertEqual(rows["Counties at -3 or lower"],
                         f"{sum(v <= -3 for v in self.latest.values())} of {len(self.latest)}")
        driest = sorted(self.latest.values())
        named = [float(v) for k, v in rows.items() if k.endswith(("County", "City"))]
        self.assertEqual(named, driest[:3] + driest[::-1][:3])
        for fips, value in self.latest.items():
            rows = rows_of(self.panels[fips]["pdsi"]["nums_html"])
            label = next(k for k in rows if re.match(r"Palmer index, \w+ \(monthly\)$", k))
            self.assertTrue(rows[label].startswith(f"{value:+.2f}, "), f"{fips}: the row headline.js reads")
            rank = 1 + sum((v < value if value < 0 else v > value) for v in self.latest.values())
            said = rows["County rank"]
            self.assertEqual(int((re.match(r"\d+", said) or ["1"])[0]), rank, f"{fips}: {said}")
            self.assertIn("driest" if value < 0 else "wettest", said, fips)

    def test_class_shares_add_up(self):
        for fips in self.panels:
            shares = [int(n) for n in re.findall(r"(\d+)%</td>", self.panels[fips]["pdsi"]["nums_html"])]
            if shares:
                self.assertAlmostEqual(sum(shares), 100, delta=4, msg=fips)     # each is rounded

    def test_rare_facts(self):
        for fips, facts in self.rare["places"].items():
            values = self.record[fips]
            self.assertEqual(facts["value"], values[-1], fips)
            rows = rows_of(self.panels[fips]["rare"]["nums_html"])
            if facts["side"] == "near":
                self.assertLess(abs(values[-1]), 1, fips)
                self.assertFalse([k for k in rows if k.startswith("Spells this")], fips)
                continue
            sign = -1 if facts["side"] == "dry" else 1
            inside = {i for a, b in facts["spells"] for i in range(a, b + 1)}
            as_far = {i for i, v in enumerate(values) if v * sign >= values[-1] * sign}
            self.assertLessEqual(as_far, inside, f"{fips}: a month this far lies outside every spell")
            self.assertTrue(all(as_far & set(range(a, b + 1)) for a, b in facts["spells"]), f"{fips}: a spell never went as far")
            self.assertEqual(facts["spells"][-1][1], len(values) - 1, f"{fips}: the spell going on now is the last")
            self.assertEqual(rows[f"Spells this {facts['side']} since 1895"], f"{len(facts['spells'])}, this one included", fips)
            before = [m for i, m in enumerate(self.months) if i in as_far and i < facts["spells"][-1][0]]
            said = rows[f"Last this {facts['side']} before"]
            self.assertEqual(said[-4:], before[-1][:4] if before else "ever", f"{fips}: {said}")

    def test_words(self):
        for fips, views in self.panels.items():
            for view in ("pdsi", "rare"):
                take, numbers = plain(views[view]["take_html"]), plain(views[view]["nums_html"])
                self.assertTrue(20 < len(take) <= 260, f"{fips} {view}: {take}")
                for text in (take, numbers):
                    self.assertIsNone(BAD_TEXT.search(text), f"{fips} {view}: {text}")
                    self.assertIsNone(NOT_ABOUT_DM.search(text), f"{fips} {view}: {text}")
        self.assertEqual(sorted(self.hover["fips"]), sorted(self.latest))
        for fips, lines in self.hover["fips"].items():
            self.assertIn(f"{self.latest[fips]:+.2f}", lines[0])
            self.assertIsNone(BAD_TEXT.search(" ".join(lines)), fips)


if __name__ == "__main__":
    unittest.main()
