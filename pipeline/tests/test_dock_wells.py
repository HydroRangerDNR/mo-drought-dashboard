"""Checks on the groundwater views' own parts (pipeline/features/g_wells.py): the 30-day trend rule against the notebook's
theil_sen, the measured feet beside it, the files of the bottom charts, and the paragraphs, numbers and hover words of
both views.

    python -m unittest pipeline.tests.test_dock_wells -v
"""
import ast
import datetime as dt
import html
import json
import os
import re
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.environ.get("SITE_DATA_DIR") or os.path.join(ROOT, "site", "data")
VIEWS = ("wlvl", "wtr")
BAD_TEXT = re.compile(r"\bNone\b|\bNaN\b|\bnan\b|\bundefined\b|\bnull\b|—|  ")
ABOUT_DM = re.compile(r"\bD[0-4]\b|Drought Monitor|(moderate|severe|extreme|exceptional) drought|abnormally dry", re.I)


def load(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        return json.load(f)


def definitions(path, names):
    """Runs only the named functions and constants of a pipeline file (the files share one namespace when they run)."""
    with open(os.path.join(ROOT, "pipeline", path), encoding="utf-8") as f:
        tree = ast.parse(f.read())
    wanted = [n for n in tree.body if (isinstance(n, ast.FunctionDef) and n.name in names)
              or (isinstance(n, ast.Assign) and getattr(n.targets[0], "id", None) in names)]
    space = {"np": np, "dt": dt, "is_num": lambda v: isinstance(v, (int, float, np.floating))}
    exec(compile(ast.Module(wanted, []), path, "exec"), space)
    return space


def text_of(markup):
    return html.unescape(re.sub(r"<[^>]+>", " | ", markup))


class TrendRule(unittest.TestCase):
    """trend_changes works out many days at once; the notebook's rule, day by day, must give the same."""

    def setUp(self):
        self.ours = definitions("features/g_wells.py", {"TREND_DAYS", "TREND_MIN_VALUES", "trend_changes", "trend_class"})
        self.theil_sen = definitions("sections/s06_groundwater.py", {"theil_sen"})["theil_sen"]

    def by_the_notebook(self, days, end):
        known = [i for i in range(end + 1) if not np.isnan(days[i])]
        if not known or end - known[-1] > 30:
            return None
        window = [i for i in known if i > known[-1] - 30]
        return -self.theil_sen(window, days[window]) * 30 if len(window) >= 15 else None

    def test_same_as_the_notebook(self):
        rng = np.random.default_rng(7)
        days = 100 + np.cumsum(rng.normal(0, 0.2, 200))
        days[rng.random(200) < 0.25] = np.nan      # missing days
        days[90:125] = np.nan                      # an outage longer than 30 days
        ends = list(range(29, 200))
        for end, change in zip(ends, self.ours["trend_changes"](days, ends)):
            want = self.by_the_notebook(days, end)
            known = np.flatnonzero(~np.isnan(days[:end + 1]))
            if want is None or known[-1] < 29:
                self.assertTrue(np.isnan(change), end)
            else:
                self.assertAlmostEqual(change, want, places=6, msg=str(end))

    def test_direction_and_classes(self):
        deeper = np.arange(30) * 0.1               # the water goes 0.1 ft down a day: falling
        self.assertAlmostEqual(self.ours["trend_changes"](deeper, [29])[0], -3.0)
        name = self.ours["trend_class"]
        self.assertEqual([name(0.4, 0.4), name(-0.4, 0.4), name(0.39, 0.4), name(None, 0.4), name(float("nan"), 0.4)],
                         ["Rising", "Falling", "Steady", None, None])


class MeasuredFeet(unittest.TestCase):
    """thirty_days: the class is the trend's, the feet are measured, and it says when the two do not agree."""

    def setUp(self):
        self.ours = definitions("features/g_wells.py", {"TREND_DAYS", "TREND_MIN_VALUES", "END_DAYS", "trend_changes", "trend_class",
                                                        "thirty_days", "has_feet"})

    def step(self, depths, threshold=0.1):
        depths = np.asarray(depths, float)
        trend = self.ours["trend_class"](self.ours["trend_changes"](depths, [29])[0], threshold)
        return self.ours["thirty_days"](depths, dt.date(2026, 12, 1), 29, trend, threshold)

    def test_a_steady_climb(self):
        step = self.step(100 - 0.1 * np.arange(30))
        self.assertEqual((step["trend"], step["change"], step["mixed"], step["from"], step["to"]), ("Rising", 2.7, False, "2026-12-01", "2026-12-30"))
        self.assertTrue(self.ours["has_feet"](step))

    def test_a_jump_against_the_trend(self):
        step = self.step(np.r_[np.full(4, 110.0), 100 + 0.2 * np.arange(26)])       # 10 ft up at once, then slowly down
        self.assertEqual((step["trend"], step["change"], step["mixed"]), ("Falling", 5.2, True))
        self.assertFalse(self.ours["has_feet"](step))

    def test_no_levels_at_one_end(self):
        depths = 100 - 0.1 * np.arange(30)
        depths[:3] = np.nan
        step = self.step(depths)
        self.assertEqual((step["trend"], step["change"], step["mixed"]), ("Rising", None, False))


@unittest.skipUnless(os.path.exists(os.path.join(DATA, "dock", "wtr.json")), "the pipeline has not written the charts' files yet")
class ChartFiles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.wells = {f["properties"]["site_no"]: f["properties"] for f in load("wells.geojson")["features"]}
        cls.counties = [f["properties"]["fips"] for f in load("counties.geojson")["features"]]
        if not cls.wells:
            raise unittest.SkipTest("no wells today (USGS did not answer and nothing was kept)")

    def test_levels(self):
        levels = load("dock/wlvl.json")
        ranked = {n for n, w in self.wells.items() if w["ft"] is not None}
        self.assertEqual({w["site_no"] for w in levels["wells"]}, ranked)
        self.assertEqual(levels["unranked"], len(self.wells) - len(ranked))
        feet = [w["ft"] for w in levels["wells"]]
        self.assertEqual(feet, sorted(feet))
        self.assertLess(abs(levels["middle"] - np.median(feet)), 0.051)

    def test_trend_weeks(self):
        weeks = load("dock/wtr.json")
        if not weeks["weeks"]:
            self.skipTest("no daily levels today")
        for key in ("rising", "steady", "falling", "usual_rising"):
            self.assertEqual(len(weeks[key]), len(weeks["weeks"]), key)
        now = [w["trend_class"] for w in self.wells.values()]
        self.assertEqual([weeks[k][-1] for k in ("rising", "steady", "falling")], [now.count(k) for k in ("Rising", "Steady", "Falling")])
        for up, same, down in zip(weeks["rising"], weeks["steady"], weeks["falling"]):
            self.assertLessEqual(up + same + down, len(self.wells))
        self.assertTrue(all(u is None or 0 <= u <= 100 for u in weeks["usual_rising"]))

    def test_a_file_for_every_county(self):
        for fips in self.counties:
            own = load(f"dock/wells/{fips}.json")
            here = [w for w in self.wells.values() if w["fips"] == fips]
            self.assertEqual(own["wells"], len(here), fips)
            if own["well"]:
                w = self.wells[own["well"]["site_no"]]
                self.assertEqual((w["fips"], w["ft"], w["level_class"]), (fips, own["well"]["ft"], own["well"]["level"]))
                self.assertEqual(len({len(own[k]) for k in ("values", "p25", "p50", "p75")}), 1)
                self.assertLessEqual(len(own["well"]["steps"]), 3)
                now = [s["trend"] for s in own["well"]["steps"] if s["to"] == own["well"]["date"]]
                self.assertEqual(now or ["Not enough data"], [w["trend_class"]], fips)
            else:
                self.assertIn(own["nearest"], self.wells)


@unittest.skipUnless(os.path.exists(os.path.join(DATA, "dock", "wtr.json")), "the pipeline has not written the charts' files yet")
class Words(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.panels, cls.hover = load("panels.json"), load("hover.json")
        cls.wells = [f["properties"] for f in load("wells.geojson")["features"]]
        if not cls.wells:
            raise unittest.SkipTest("no wells today (USGS did not answer and nothing was kept)")

    def test_every_place_speaks_of_its_wells(self):
        for fips, views in self.panels.items():
            for view in VIEWS:
                row = views[view]
                for key in ("take_html", "nums_html"):
                    text = text_of(row[key])
                    self.assertTrue(text.strip(" |"), (fips, view, key))
                    self.assertFalse(BAD_TEXT.search(re.sub(r"[ |]*\|[ |]*", "|", text)), (fips, view, text))
                    self.assertFalse(ABOUT_DM.search(text), (fips, view, text))
                sentences = re.split(r"(?<!\bSt)(?<!\bSte)(?<!\bMt)\. ", text_of(row["take_html"]).strip(" |"))
                self.assertLessEqual(len(sentences), 3, (fips, view, sentences))

    def test_below_normal_only_when_the_class_is(self):
        """A county whose wells are all normal or above must not read "below normal" beside a headline that says none is."""
        for fips in self.hover["wlvl"]["fips"]:
            here = [w for w in self.wells if w["fips"] == fips]
            if here and not any(w["level_class"] in ("Below normal", "Much below normal") for w in here):
                for view in VIEWS:
                    words = [text_of(self.panels[fips][view][key]) for key in ("take_html", "nums_html")] + self.hover[view]["fips"][fips][-1:]
                    self.assertNotIn("below normal", " ".join(words).lower(), (fips, view))

    def test_rose_and_fell_most(self):
        """Every well in the two lists really ended higher (lower) than it was 30 days before."""
        numbers = text_of(self.panels["29000"]["wtr"]["nums_html"])
        for head, way in (("Rose most in 30 days", 1), ("Fell most in 30 days", -1)):
            text = numbers.split(head)[1].split("Fell most")[0] if head in numbers else ""
            listed = [w for w in self.wells if f"| {w['site_name']}, {w['county']} " in text]
            self.assertEqual(bool(listed), bool(text), head)
            for w in listed:
                depths = np.array(load(f"hydro/{w['site_no']}.json")["daily"]["values"], float)
                newest = np.flatnonzero(~np.isnan(depths))[-1]
                rose = np.nanmean(depths[newest - 29:newest - 26]) - np.nanmean(depths[newest - 2:newest + 1])
                self.assertGreater(way * rose, 0, w["site_name"])

    def test_hover_words(self):
        for view in VIEWS:
            self.assertRegex(self.hover[view]["what"], r"^Well level.*, to [A-Z][a-z]{2} \d+$")
            for fips, lines in self.hover[view]["fips"].items():
                self.assertIn(len(lines), (1, 2), fips)
                has = any(w["fips"] == fips for w in self.wells)
                self.assertEqual(has, not lines[0].startswith("No monitoring well in this "), fips)     # county, or city
            self.assertEqual(len(self.hover[view]["fips"]), 115)

    def test_statewide_numbers(self):
        levels, trends = (text_of(self.panels["29000"][v]["nums_html"]) for v in VIEWS)
        ranked = [w for w in self.wells if w["ft"] is not None]
        self.assertIn(f"{len(ranked)} of {len(self.wells)}", levels)
        for head, way in (("Farthest below usual", -1), ("Farthest above usual", 1)):
            farthest = max(way * w["ft"] for w in ranked)
            self.assertEqual(head in levels, farthest > 0, levels)      # in a wet spell no well may be below usual
            if farthest > 0:
                text = levels.split(head)[1].split("Farthest above")[0]
                self.assertTrue(any(w["site_name"] in text for w in ranked if way * w["ft"] == farthest), text)     # one of a tie
        self.assertIn(f"{sum(1 for w in ranked if w['ft'] <= -20)} well", levels)
        now = [w["trend_class"] for w in self.wells]
        self.assertIn(f"↑ {now.count('Rising')} of {len(now) - now.count('Not enough data')}", trends)
        self.assertIn(f"↓ {now.count('Falling')}", trends)


if __name__ == "__main__":
    unittest.main()
