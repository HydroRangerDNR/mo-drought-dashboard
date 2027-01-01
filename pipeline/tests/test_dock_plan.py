"""Checks on the data of the Plan indices chart and of its "How does this work?" window (pipeline/features/g_plan.py),
on the files the pipeline wrote:
- every value lies in the range of Table E1 that is printed for its phase, and the phases are those of the scorecard;
- the counts (per index, per rule, counties whose indices are far apart, ties) match a count made here from the counties;
- the paragraph and the hover lines name the right phases, and never say that a county "is in" a phase.

    python -m unittest pipeline.tests.test_dock_plan -v
"""
import json
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.environ.get("SITE_DATA_DIR") or os.path.join(ROOT, "site", "data")
FILE = os.path.join(DATA, "dock", "plan.json")


def load(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        return json.load(f)


def number(text):
    return float(re.match(r"[-+]?\d+(\.\d+)?", text).group(0))


def in_range(value, printed):
    """True when a value ("D3", "-4.88", "17th percentile") lies in a range as Table E1 prints it."""
    if value == "No drought":
        return printed == value
    if value.startswith("D"):
        return value in printed.split(" or ")
    v = number(value)
    if printed.startswith("Above "):
        return v > number(printed[6:])
    if printed.startswith("Below "):
        return v < number(printed[6:])
    if printed.endswith(" or lower"):
        return v <= number(printed)
    low, high = sorted(number(part) for part in printed.split(" to "))
    return low <= v <= high


@unittest.skipUnless(os.path.exists(FILE), "dock/plan.json not written yet (run the pipeline first)")
class DockPlan(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = load("dock/plan.json")
        cls.view = load("views/plan.json")
        cls.panels = load("panels.json")
        cls.phases = {f: sorted(r["phase"] for r in rows if r["phase"] is not None)
                      for f, rows in cls.plan["counties"].items()}
        cls.middle = {f: p[(len(p) - 1) // 2] if p else None for f, p in cls.phases.items()}
        cls.split = {f for f, p in cls.phases.items() if len(p) % 2 == 0 and p and p[len(p) // 2 - 1] != p[len(p) // 2]}

    def counts(self, phases):
        phases = list(phases)
        return [phases.count(p) for p in range(5)]

    def test_phases_and_colors_are_the_maps(self):
        self.assertEqual([[p["color"], f"Phase {i} {p['name']}"] for i, p in enumerate(self.plan["phases"])],
                         self.view["classes"])

    def test_every_value_is_in_the_printed_range_of_its_phase(self):
        self.assertEqual(len(self.plan["counties"]), 115)
        for fips, rows in self.plan["counties"].items():
            self.assertEqual(len(rows), len(self.plan["indices"]))
            for index, row in zip(self.plan["indices"], rows):
                if row["phase"] is None:
                    self.assertTrue(row["why"], f"{fips} {index['key']} is skipped without a reason")
                    continue
                matches = [i for i, printed in enumerate(index["triggers"]) if in_range(row["value"], printed)]
                self.assertEqual(matches, [row["phase"]], f"{fips} {index['name']} {row['value']}")

    def test_middle_is_the_map_color(self):
        self.assertEqual(self.middle, self.view["fips"])

    def test_a_phase_needs_more_than_half_of_the_indices(self):
        """What the window says of the middle: more than half of a county's indices point to its phase or higher."""
        for fips, phases in self.phases.items():
            if phases:
                self.assertGreater(2 * sum(p >= self.middle[fips] for p in phases), len(phases), fips)

    def test_what_the_choice_changes(self):
        seen = [p for p in self.phases.values() if p]
        state = self.plan["statewide"]
        self.assertEqual(state["rules"], {"highest": self.counts(p[-1] for p in seen),
                                          "middle": self.counts(p for p in self.middle.values() if p is not None),
                                          "lowest": self.counts(p[0] for p in seen)})
        self.assertEqual(state["no_value"], 115 - len(seen))
        self.assertEqual(state["apart"], sum(p[-1] - p[0] > 1 for p in seen))
        self.assertEqual(state["lower_of_two"], len(self.split))

    def test_what_a_missing_streamgage_can_do(self):
        """The window says how many counties would come out higher had none a streamflow value."""
        flow = [i["key"] for i in self.plan["indices"]].index("flow")
        without = {}
        for fips, rows in self.plan["counties"].items():
            have = sorted(r["phase"] for i, r in enumerate(rows) if i != flow and r["phase"] is not None)
            without[fips] = have[(len(have) - 1) // 2] if have else None
        self.assertEqual(self.plan["statewide"]["without_flow"],
                         {"counts": self.counts(p for p in without.values() if p is not None),
                          "raised": sum(p is not None and self.middle[f] is not None and p > self.middle[f]
                                        for f, p in without.items())})

    def test_skipped_streamflow_says_the_true_reason(self):
        """No streamgage, too few recent days, or too short a record: checked against the gages of the map and, when
        the saved download is here, against each gage's years of record."""
        gages = {f["properties"]["fips"] for f in load("gages.geojson")["features"]}
        saved = os.path.join(ROOT, "pipeline", "cache", "source_plan_flow28.json")
        records = {}
        if os.path.exists(saved):
            with open(saved, encoding="utf-8") as f:
                kept = json.load(f)
            for gage in (kept.get("data") or kept)["gages"]:
                records.setdefault(gage["fips"], []).append(gage)
        flow = [i["key"] for i in self.plan["indices"]].index("flow")
        source_down = all(rows[flow]["phase"] is None for rows in self.plan["counties"].values())
        for fips, rows in self.plan["counties"].items():
            row = rows[flow]
            if row["phase"] is not None:
                continue
            self.assertEqual(row["why"] == "no streamgage in the county", fips not in gages, (fips, row["why"]))
            years = [g["years"] for g in records.get(fips, [])]
            if fips in gages and source_down:
                self.assertEqual(row["why"], "no value now", fips)
            elif fips in gages and years:
                self.assertEqual(row["why"], "too few recent days of flow data" if max(years) >= 10 else
                                 "less than 10 years of flow data", fips)

    def test_counts_per_index(self):
        for i, row in enumerate(self.plan["statewide"]["indices"]):
            mine = {f: rows[i]["phase"] for f, rows in self.plan["counties"].items() if rows[i]["phase"] is not None}
            self.assertEqual(row, {"counts": self.counts(mine.values()), "missing": 115 - len(mine),
                                   "higher": sum(p > self.middle[f] for f, p in mine.items()),
                                   "lower": sum(p < self.middle[f] for f, p in mine.items())},
                             self.plan["indices"][i]["name"])

    def test_paragraphs(self):
        for fips, by_view in self.panels.items():
            text = re.sub(r"<[^>]+>", "", by_view["plan"]["take_html"])
            self.assertNotRegex(text, r"\bis in Phase\b|\bNone\b|\bnan\b|—", fips)
            self.assertNotIn("Drought covers", text, "the Drought Monitor's paragraph is for its own view")
            phases = self.phases.get(fips)
            if not phases:
                continue
            mine = self.middle[fips]
            self.assertEqual("In the plan, Phase 0 means no drought conditions." in text, mine == 0, fips)
            above, below = phases[-1] - mine, mine - phases[0]
            if above != below:
                far = phases[-1] if above > below else phases[0]
                self.assertRegex(text, rf" (is|are) farthest from the middle, at Phase {far}\.", fips)
            elif above:
                self.assertRegex(text, rf"points? highest \(Phase {phases[-1]}\); .+ points? lowest \(Phase {phases[0]}\)\.")
            higher = sum(p is not None and p > mine for p in self.middle.values())
            self.assertRegex(text, rf"{higher or 'No'} (county|counties) points? to a higher phase\.$", fips)
        apart = self.plan["statewide"]["apart"]
        self.assertIn(f"In {apart} of 115 counties, the indices are two or more phases apart" if apart else
                      "In no county are the indices two or more phases apart", self.panels["29000"]["plan"]["take_html"])

    def test_where_the_phases_are_highest(self):
        """A band from the west to the east of the state is named by its end counties, never as a single region."""
        counties = {f["properties"]["fips"]: f["properties"] for f in load("counties.geojson")["features"]}
        text = re.sub(r"<[^>]+>", "", self.panels["29000"]["plan"]["take_html"])
        top = max(p for p in self.middle.values() if p is not None)
        high = sorted((f for f, p in self.middle.items() if p is not None and p >= min(top, 3)), key=lambda f: counties[f]["cx"])
        if top and len(set(self.middle.values())) == 1:
            self.assertTrue(text.startswith(f"The middle index points to Phase {top} in every county."), text)
        elif top and counties[high[0]]["cx"] < -93.6 and counties[high[-1]]["cx"] > -91.5:
            first, last = (counties[f]["county_name"] for f in (high[0], high[-1]))
            self.assertIn(f"from {first.removesuffix(' County')} to {last}.", text)
        elif top:
            self.assertRegex(text, r"^The phases are highest in [a-z-]+ Missouri\.")

    def test_hover(self):
        hover = load("hover.json")["plan"]
        self.assertRegex(hover["what"], r"^Plan indices, [A-Z][a-z]{2} to [A-Z][a-z]{2} \d{1,2}\. Not a declaration\.$",
                         "the values are of different ages: the oldest month and the newest day")
        for fips, phases in self.phases.items():
            if len(phases) > 1:
                n = phases.count(self.middle[fips])
                name = "Lower middle" if fips in self.split else "Middle"
                self.assertTrue(hover["fips"][fips][0].startswith(f"{name} of {len(phases)} indices; {n} point"), fips)


if __name__ == "__main__":
    unittest.main()
