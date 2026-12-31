"""Checks on the drought plan trigger scorecard ("Plan indices", pipeline/features/f_scorecard.py).

Two parts:
- the trigger table itself, read from the feature file: every boundary of Table E1 of the 2023 Missouri Drought
  Mitigation and Response Plan and the middle-phase rule (no data files needed);
- the files the pipeline wrote: the counties file, the rail panels, the legend and the Sources rows, and that each
  county's map color is the middle phase of the phases its own panel shows. Skipped when views/plan.json is absent
  (the pipeline has not run).

    python -m unittest pipeline.tests.test_feature_scorecard -v
"""
import ast
import json
import math
import os
import re
import unittest
from html import escape as html_text

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.environ.get("SITE_DATA_DIR") or os.path.join(ROOT, "site", "data")
FEATURE = os.path.join(ROOT, "pipeline", "features", "f_scorecard.py")
VIEW_FILE = os.path.join(DATA, "views", "plan.json")
PHASES = ["Phase 0 Advisory", "Phase 1 Incipient", "Phase 2 Alert", "Phase 3 Conservation", "Phase 4 Emergency"]
PRIMARY = ["U.S. Drought Monitor", "Precipitation (SPI)", "Palmer index (PDSI)", "Crop Moisture Index",
           "Streamflow (28-day)"]
PURE = ["PLAN_PHASES", "PLAN_SPI_EDGES", "PLAN_PDSI_EDGES", "PLAN_CMI_EDGES", "PLAN_EDDI_EDGES", "PLAN_EDDI_LOW",
        "phase_at_or_below", "usdm_phase", "flow_phase", "eddi_percentile", "eddi_phase", "eddi_words",
        "middle_phase", "middle_name"]


def load(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        return json.load(f)


def trigger_functions():
    """The feature's trigger-table constants and functions, run on their own (they need only is_num and math)."""
    with open(FEATURE, encoding="utf-8") as f:
        source = f.read()
    names = {"is_num": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and not math.isnan(v),
             "math": math}
    for node in ast.parse(source).body:
        if node_name(node) in PURE:
            exec(compile(ast.Module([node], []), FEATURE, "exec"), names)
    return names


def node_name(node):
    """The name a top-level function or a simple `NAME = ...` assignment defines, else None."""
    if isinstance(node, ast.FunctionDef):
        return node.name
    if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
        return node.targets[0].id
    return None


class TriggerTable(unittest.TestCase):
    """Table E1, with the Phase 4 column read as -2.00, -4.00 and -3.00 (the published table drops the minus sign)."""

    @classmethod
    def setUpClass(cls):
        cls.f = trigger_functions()

    def check(self, fn, cases):
        for value, phase in cases:
            self.assertEqual(fn(value), phase, f"value {value}")

    def test_spi(self):
        self.check(lambda v: self.f["phase_at_or_below"](v, self.f["PLAN_SPI_EDGES"]),
                   [(0.4, 0), (-0.49, 0), (-0.50, 1), (-0.99, 1), (-1.00, 2), (-1.49, 2), (-1.50, 3), (-1.99, 3),
                    (-2.00, 4), (-3.1, 4), (None, None)])

    def test_pdsi(self):
        self.check(lambda v: self.f["phase_at_or_below"](v, self.f["PLAN_PDSI_EDGES"]),
                   [(1.2, 0), (-0.49, 0), (-0.50, 1), (-1.49, 1), (-1.50, 2), (-2.99, 2), (-3.00, 3), (-3.99, 3),
                    (-4.00, 4), (-6.0, 4)])

    def test_cmi(self):
        self.check(lambda v: self.f["phase_at_or_below"](v, self.f["PLAN_CMI_EDGES"]),
                   [(0.01, 0), (0.00, 1), (-0.99, 1), (-1.00, 2), (-1.99, 2), (-2.00, 3), (-2.99, 3), (-3.00, 4)])

    def test_streamflow_percentile(self):
        self.check(self.f["flow_phase"], [(80, 0), (26, 0), (25.4, 1), (25, 1), (10, 1), (9.6, 1), (9.4, 2), (9, 2),
                                          (6, 2), (5, 3), (2, 3), (1.4, 4), (0, 4), (None, None)])

    def test_drought_monitor(self):
        self.check(self.f["usdm_phase"], [(-1, 0), (0, 1), (1, 2), (2, 3), (3, 4), (4, 4), (None, None)])

    def test_eddi(self):
        self.check(self.f["eddi_phase"], [(10, 0), (69, 0), (70, 1), (79, 1), (80, 2), (89, 2), (90, 3), (94, 3),
                                          (95, 4), (99, 4)])
        # The z-scores where ED0 to ED4 and EW0 to EW4 begin (EDDI User Guide), and the phase and words of each.
        for z, phase, words in ((0.0, 0, "near normal"), (0.5245, 1, "higher than usual"), (0.8417, 2, "higher than usual"),
                                (1.2817, 3, "higher than usual"), (1.6450, 4, "higher than usual"),
                                (2.0538, 4, "higher than usual"), (-0.5245, 0, "lower than usual"),
                                (-1.2816, 0, "lower than usual"), (-2.0538, 0, "lower than usual")):
            pct = math.floor(self.f["eddi_percentile"](z))
            self.assertEqual((self.f["eddi_phase"](pct), self.f["eddi_words"](pct)), (phase, words), f"z {z}")

    def test_middle_phase_ties_go_lower(self):
        for phases, middle, name in (([0, 1, 1, 1, 2], 1, "Middle"), ([0, 0, 2, 4], 0, "Lower middle"),
                                     ([2, 2, 3, 3], 2, "Lower middle"), ([0, 1, 1, 4], 1, "Middle"),
                                     ([3, None, 0, None, None], 0, "Lower middle"), ([None] * 5, None, "Middle")):
            self.assertEqual((self.f["middle_phase"](phases), self.f["middle_name"](phases)), (middle, name), phases)


@unittest.skipUnless(os.path.exists(VIEW_FILE), "views/plan.json not written yet (run the pipeline first)")
class PlanFiles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.meta = load("meta.json")
        cls.view = load("views/plan.json")
        cls.panels = load("panels.json")
        cls.counties = {f["properties"]["fips"]: f["properties"]["county_name"] for f in load("counties.geojson")["features"]}

    def test_button_and_view_info(self):
        drought = [b["key"] for b in self.meta["view_buttons"] if b["topic"] == "Drought"]
        self.assertIn("plan", drought)
        self.assertEqual(next(b["label"] for b in self.meta["view_buttons"] if b["key"] == "plan"), "Plan indices")
        self.assertEqual(self.meta["view_info"]["plan"], {"kind": "counties", "file": "views/plan.json", "module": "plan",
                                                      "rail": "tall"})

    def test_counties_file(self):
        self.assertEqual([label for _, label in self.view["classes"]], PHASES)
        self.assertEqual([color for color, _ in self.view["classes"]],
                         ["#FFFFFF", "#FBE4D5", "#F4B083", "#C55A11", "#FF0000"])
        self.assertEqual(sorted(self.view["fips"]), sorted(self.counties))
        colored = [p for p in self.view["fips"].values() if p is not None]
        self.assertTrue(all(0 <= p <= 4 for p in colored))
        self.assertGreaterEqual(len(colored), 100, "the Drought Monitor alone gives every county a phase")

    def test_hover_lines(self):
        """The line about each county that the headline and the tour read names the same phase as the map color."""
        self.assertEqual(sorted(self.view["hover"]), sorted(self.counties))
        for fips, phase in self.view["fips"].items():
            line = self.view["hover"][fips]
            if phase is None:
                self.assertEqual(line, "No primary index has a value yet")
            else:
                self.assertRegex(line, rf"^Indices point to {PHASES[phase][:7]} \({PHASES[phase][8:]}\) · \d of \d "
                                       r"primary indices$")

    def test_legend(self):
        html = load("legend.json")["plan"]
        self.assertIn("Drought plan phases", html)
        self.assertIn(html_text("Dashboard's reading, not a declaration"), html)
        self.assertEqual(html.count('<td class="plan-phase-0" '), 1)
        for label in ["Phase 0 Advisory (no drought)"] + PHASES[1:]:
            self.assertIn(f"{label}</span>", html)

    def phases_in_primary_table(self, html):
        primary = html.split("Also watched, not counted")[0]
        return [int(p) for p in re.findall(r">Phase (\d)<br>", primary)]

    def test_county_panels_match_the_map(self):
        for fips, name in self.counties.items():
            html = self.panels[fips]["plan"]["nums_html"]
            self.assertIn(f"Drought plan indices, {name}", html)
            for index in PRIMARY:
                self.assertIn(index, html, f"{fips} has no {index} row")
            phases = sorted(self.phases_in_primary_table(html))
            middle = phases[(len(phases) - 1) // 2] if phases else None
            self.assertEqual(self.view["fips"][fips], middle, f"{fips} map color and panel disagree")
            if phases:
                name = "Middle" if phases[len(phases) // 2] == middle else "Lower middle"
                summary = f">{name} of {len(phases)} indices: Phase {middle} " if len(phases) > 1 else \
                    f"The one index with a value points to Phase {middle} "
                self.assertIn(summary, html, f"{fips} has no summary line")

    def test_uncounted_rows_have_no_phase_color(self):
        """A Phase 4 block of an index that does not count would outshine the county's own phase."""
        for fips in self.counties:
            counted, uncounted = self.panels[fips]["plan"]["nums_html"].split("Also watched, not counted")
            self.assertNotIn("background:", uncounted, fips)
            self.assertNotIn("not counted", counted, fips)
            self.assertEqual(len(re.findall(r">Phase \d<br>not counted</td>", uncounted)), uncounted.count(">Phase "), fips)

    def test_statewide_panel_names_counties(self):
        html = self.panels["29000"]["plan"]["nums_html"]
        colored = [p for p in self.view["fips"].values() if p is not None]
        top = [self.counties[f] for f, p in self.view["fips"].items() if p == max(colored)]
        self.assertRegex(html, rf"In [^<]+, the primary indices point to Phase {max(colored)} \(|In every county")
        if max(colored) and len(top) <= 3:             # few enough to be named
            self.assertTrue(all(html_text(name) in html for name in top), top)
        for phase in (max(colored), max(colored) - 1):   # the two highest phases, unless the summary line names them all
            mine = [self.counties[f] for f, p in self.view["fips"].items() if p == phase]
            if phase < 1 or not mine or (phase == max(colored) and len(mine) <= 3):
                continue
            head = f"{PHASES[phase][:7]} ({PHASES[phase][8:]}): {len(mine)} {'county' if len(mine) == 1 else 'counties'}</div>"
            self.assertIn(head, html)
            if len(mine) <= 40:
                listed = re.sub(r"<[^>]+>", "|", html.split(head)[1]).strip("|").split("|")[0].split(", ")
                self.assertEqual(sorted(listed), sorted(html_text(name.removesuffix(" County")) for name in mine))
        self.assertNotIn("statewide values", html, "the plan works county by county")

    def test_wording(self):
        for fips, by_view in self.panels.items():
            html = by_view["plan"]["nums_html"]
            self.assertNotRegex(html, r"\bis in Phase\b", "phases are declared, indices only point to them")
            self.assertNotRegex(html, r"\bNone\b|\bnan\b|NaN|\bnull\b|undefined")

    def test_crop_moisture_index_note_or_source(self):
        """The Crop Moisture Index row explains NOAA's discontinued tables, or (when values come back) has a Sources row."""
        note = "Not available: NOAA stopped publishing it"
        explained = all(note in self.panels[fips]["plan"]["nums_html"] for fips in self.counties)
        has_source = any(s["data"] == "Crop Moisture Index" for s in self.meta["sources"])
        self.assertTrue(explained != has_source, "either every county's panel explains, or there are values and a Sources row")

    def test_sources_rows(self):
        data = {s["data"]: s for s in self.meta["sources"]}
        for name in ("Precipitation index (SPI), for the plan indices",
                     "Evaporative demand, 1 and 4 weeks", "Streamflow, 28-day average percentile"):
            self.assertIn(name, data)
            self.assertTrue(data[name]["latest"])


if __name__ == "__main__":
    unittest.main()
