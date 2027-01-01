"""Checks on what pipeline/features/g_palmer.py wrote for the Palmer index and How rare is this views: the facts of their
bottom charts (dock/pdsi.json, dock/rare.json), the Palmer view's numbers and hover words, and both paragraphs. The
numbers are counted here again from NOAA's monthly values (charts/rare_palmer.json). The drawn charts are checked by
tests/dock_checks/pdsi.py and rare.py. Skipped when the pipeline has not run or had no NOAA history. SpellRules tests the
rules on short made-up series, above all what happens when a month has no value, which today's data does not have.

    python -m unittest pipeline.tests.test_dock_palmer -v
"""
import ast
import html
import json
import math
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.environ.get("SITE_DATA_DIR") or os.path.join(ROOT, "site", "data")
STATEWIDE = "29000"
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November",
          "December"]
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


def pipeline_functions():
    """The functions and simple constants of g_palmer.py and the files it builds on, without running the pipeline."""
    names = {"math": math, "PALMER_MONTH": "2026-11", "PALMER_MONTH_NAME": "November"}
    for path in ("sections/s01_setup.py", "sections/s09_words.py", "features/f_rare.py", "features/g_palmer.py"):
        with open(os.path.join(ROOT, "pipeline", path), encoding="utf-8") as f:
            for node in ast.parse(f.read()).body:
                simple = isinstance(node, ast.Assign) and not any(isinstance(n, (ast.Name, ast.Call)) for n in ast.walk(node.value))
                if isinstance(node, ast.FunctionDef) or simple:
                    exec(compile(ast.Module([node], []), path, "exec"), names)
    return names


class SpellRules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.f = pipeline_functions()

    def now(self, values):
        first = self.f["month_after"]("2026-11", 1 - len(values))
        return self.f["palmer_now"]({"first": first, "values": values})

    def test_spells(self):
        spells = self.f["palmer_spells"]
        self.assertEqual(spells([0.5, -0.4, -1.2, -0.3, 0.2, 0.9, 1.0, -0.5]), [(1, 3), (4, 6)])     # the last never reached -1
        self.assertEqual(spells([-2, None, -2, 1]), [(0, 0), (2, 2), (3, 3)])
        self.assertEqual(spells([-2, None, -2, 1], over_gaps=True), [(0, 2), (3, 3)])
        self.assertEqual(spells([-0.5, None, -2, None, 2], over_gaps=True), [(0, 2), (4, 4)])

    def test_now(self):
        self.assertEqual(self.now([1, -0.5, -3.7, -2, -3.7]), {"side": "dry", "words": "very dry", "months": 4, "since": "2026-08",
                                                               "peak": -3.7, "peak_month": "2026-11"})
        self.assertEqual(self.now([-1, 0.5, 0.2])["side"], "near")
        self.assertNotIn("open", self.now([-1, 0.5, 0.2]))
        self.assertIsNone(self.now([1, 2, None]))

    def test_a_month_without_a_value(self):
        """The length of a spell after a gap is "at least" so many months; nothing says it began or turned then."""
        f = self.f
        dry, near, one = self.now([-2, None, -2, -3]), self.now([None, 0.5, 0.2]), self.now([-2, None, -3])
        self.assertTrue(dry["open"] and near["open"] and one["open"])
        self.assertEqual([f["count_months"](n) for n in (dry, near, one)], ["at least 2 months", "at least 2 months", "at least 1 month"])
        self.assertEqual([f["month_of_spell"](n) for n in (dry, near, one)],
                         ["At least 2 months on the dry side", "At least 2 months near normal", "At least 1 month on the dry side"])

    def test_change_sentence(self):
        def said(*values):
            return self.f["change_sentence"]("Boone County", {"first": self.f["month_after"]("2026-11", 1 - len(values)), "values": list(values)})
        self.assertEqual(said(-9, -2, *[-3] * 7, -3.1, -4, -4, -4.88), "Boone County has dried since December 2025, from -2.00 to -4.88.")
        self.assertEqual(said(-4, -3, -0.5), "Boone County has become less dry since September, from -4.00 to -0.50.")
        self.assertEqual(said(-4, 1.5), "Boone County has become wetter since October, from -4.00 to +1.50.")
        self.assertEqual(said(4, 1.5), "Boone County has become less wet since October, from +4.00 to +1.50.")
        self.assertEqual(said(1, None, 1.5), "Boone County has changed little since September.")
        self.assertEqual(said(None, 1.5), "")

    def test_no_minus_zero(self):
        self.assertEqual(self.f["palmer_value"](-0.0), "+0.00, near normal")
        self.assertEqual(self.f["palmer_value"](-0.004), "+0.00, near normal")


@unittest.skipUnless(os.path.exists(os.path.join(DATA, "charts", "rare_palmer.json")), "no Palmer history: run the pipeline first")
class PalmerViews(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        record = load("charts/rare_palmer.json")
        if not record["weeks"]:
            raise unittest.SkipTest("no long record: NOAA did not answer and nothing was saved")
        cls.months = [w[:7] for w in record["weeks"]]
        cls.record = {f: p["Palmer index"] for f, p in record["places"].items()}
        cls.chart, cls.rare = load("dock/pdsi.json"), load("dock/rare.json")
        if cls.chart["month"] != cls.months[-1]:
            raise unittest.SkipTest("the latest county values and the long record end in different months")
        cls.counties = {f: v for f, v in cls.record.items() if f != STATEWIDE}
        cls.panels = load("panels.json")
        # Each county's number in the Palmer view's card. A county NOAA has not answered for has none.
        found = {f: re.search(r"Palmer index, \w+ \(monthly\)</td><td[^>]*>([-+]\d+\.\d\d)", p["pdsi"]["nums_html"])
                 for f, p in cls.panels.items() if f != STATEWIDE}
        cls.latest = {f: float(number[1]) for f, number in found.items() if number}
        cls.classes = load("views/rare.json")["fips"]
        cls.hover = load("hover.json")["pdsi"]

    def test_chart_values_are_noaas(self):
        self.assertEqual(sorted(self.chart["places"]), sorted(self.record))
        n = len(self.chart["places"][STATEWIDE]["values"])
        self.assertEqual(self.chart["first"], self.months[-n])
        for fips, own in self.counties.items():
            self.assertEqual(self.chart["places"][fips]["values"], own[-n:], fips)
        average = [sum(column) / len(column) for column in zip(*(v[-n:] for v in self.counties.values()))]
        average[-1] = sum(self.latest.values()) / len(self.latest)
        for drawn, value in zip(self.chart["places"][STATEWIDE]["values"], average):
            self.assertAlmostEqual(drawn, value, delta=0.00501)

    def test_spells(self):
        """Each spell stays on one side of 0, reaches -1 or +1, and could not be longer."""
        for fips, place in self.chart["places"].items():
            values = place["values"]
            for a, b, *cut_short in place["spells"]:
                self.assertEqual(bool(cut_short), None in values[max(a - 1, 0):max(b + 2, 0)], f"{fips} {a}-{b}")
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
                self.assertEqual(place["spells"][-1][:2], [len(values) - now["months"], len(values) - 1], fips)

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
            self.assertTrue(rows[next(k for k in rows if k.startswith("State average, "))].startswith(f"{average:+.2f}, "), fips)

    def test_legend_is_about_the_palmer_index(self):
        text = plain(load("legend.json")["pdsi"])
        self.assertTrue(text.startswith("Palmer index"), text)
        self.assertIsNone(NOT_ABOUT_DM.search(text), text)

    def test_paragraph_and_newer_map(self):
        """A county whose map is mostly on another side than its monthly value says so; the others say how they changed."""
        for fips, value in self.latest.items():
            take, numbers = plain(self.panels[fips]["pdsi"]["take_html"]), self.panels[fips]["pdsi"]["nums_html"]
            shares = {plain(label): int(n) for label, n in re.findall(r"</span>([^<]*: [a-z ]+) (\d+)%</td>", numbers)}
            dry = sum(n for label, n in shares.items() if label.endswith("dry"))
            wet = sum(n for label, n in shares.items() if label.endswith("wet"))
            if wet > 50 and value < 1 or dry > 50 and value > -1:
                self.assertIn(f"on the {'wet' if wet > 50 else 'dry'} side.", take, fips)
            elif max(wet, dry) < 49:
                self.assertNotIn("the map shows", take, fips)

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
            # the map's "30th-70th (near normal)", worked out here because the map's file has no class for the whole state
            same_month = [v for v in values[::-12] if v is not None]
            in_the_middle = 30 < 100 * (1 + sum(v < values[-1] for v in same_month)) / len(same_month) <= 70
            if fips != STATEWIDE:
                self.assertEqual(in_the_middle, self.classes[fips] == 4, fips)
            self.assertEqual(facts["side"] == "near", in_the_middle or abs(values[-1]) < 1, fips)
            if facts["side"] == "near":
                self.assertFalse([k for k in rows if "any month" in k], fips)
                continue
            sign = -1 if facts["side"] == "dry" else 1
            inside = {i for a, b in facts["spells"] for i in range(a, b + 1)}
            as_far = {i for i, v in enumerate(values) if v * sign >= values[-1] * sign}
            self.assertLessEqual(as_far, inside, f"{fips}: a month this far lies outside every spell")
            self.assertTrue(all(as_far & set(range(a, b + 1)) for a, b in facts["spells"]), f"{fips}: a spell never went as far")
            self.assertEqual(facts["spells"][-1][1], len(values) - 1, f"{fips}: the spell going on now is the last")
            self.assertEqual(rows[f"Spells this {facts['side']}, any month"], f"{len(facts['spells'])}, with this one", fips)
            before = [m for i, m in enumerate(self.months) if i in as_far and i < facts["spells"][-1][0]]
            take = plain(self.panels[fips]["rare"]["take_html"])
            if len(facts["spells"]) > 5:
                self.assertIn(f"the last month this {facts['side']}", take, fips)
                self.assertIn(f"{MONTHS[int(before[-1][5:7]) - 1]} {before[-1][:4]}.", take, fips)
            elif before:
                self.assertRegex(take, f"Earlier months this {facts['side']}( in Missouri)? came only in ", fips)
            else:
                self.assertRegex(take, "no month since 1895 was this|is the deepest since 1895", fips)

    def test_words(self):
        for fips, views in self.panels.items():
            for view in ("pdsi", "rare"):
                take, numbers = plain(views[view]["take_html"]), plain(views[view]["nums_html"])
                self.assertTrue(20 < len(take) <= 260, f"{fips} {view}: {take}")
                for text in (take, numbers):
                    self.assertIsNone(BAD_TEXT.search(text), f"{fips} {view}: {text}")
                    self.assertIsNone(NOT_ABOUT_DM.search(text), f"{fips} {view}: {text}")
        self.assertEqual(sorted(self.hover["fips"]), sorted(set(self.latest) | set(self.counties)))
        for fips, lines in load("hover.json")["rare"]["fips"].items():
            if fips not in self.rare["places"]:      # NOAA did not send this county's long record
                self.assertRegex(lines[0], r"^NOAA has no .* yet\.$", fips)
                continue
            self.assertRegex(lines[0], r"(?:driest|wettest) [A-Z][a-z]+ since 1895$", fips)
            self.assertTrue(lines[1].startswith(f"Palmer index {self.latest[fips]:+.2f}, "), f"{fips}: {lines}")
        for fips, lines in self.hover["fips"].items():
            if fips in self.latest:
                self.assertIn(f"{self.latest[fips]:+.2f}", lines[0])
            self.assertIsNone(BAD_TEXT.search(" ".join(lines)), fips)


if __name__ == "__main__":
    unittest.main()
