"""Checks on the "Condition reports" feature (pipeline/features/f_reports.py): CMOR and CoCoRaHS reports of the last
60 days on the Drought tab. Run after the pipeline; the checks on built files are skipped when the files are absent.

They test what the owner asked for: no person's name or contact details anywhere (files and the download cache),
places rounded to about 1 km, one point per report colored on the seven-step dry-to-wet scale, a "Full report" link
only where a public page exists, rail counts that agree with the map, and a Sources row for each source. The word
helpers are also tested on their own, with no download.

    python -m unittest pipeline.tests.test_feature_reports -v
"""
import ast
import datetime as dt
import json
import os
import re
import unittest
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.environ.get("SITE_DATA_DIR") or os.path.join(ROOT, "site", "data")
CACHE = os.environ.get("PIPELINE_CACHE") or os.path.join(ROOT, "pipeline", "cache")
FEATURE = os.path.join(ROOT, "pipeline", "features", "f_reports.py")
POINTS_FILE = os.path.join(DATA, "views", "reports.geojson")
STATEWIDE = "29000"
COLORS = {"#6B3D08", "#A0652A", "#CFA15F", "#D9D9D9", "#9FD39A", "#3E9A4F", "#1B6B34", "#FFFFFF"}
CONDITIONS = {"Severely dry", "Moderately dry", "Mildly dry", "Near normal", "Mildly wet", "Moderately wet",
              "Severely wet", "Not available"}
POINT_KEYS = {"id", "name", "color", "shape", "size", "hover_line", "kind_label", "lines", "fips", "date"}
LINK_KEYS = {"link", "link_text"}
# Contact details: email addresses, US phone numbers and web addresses (links are allowed only in "link").
CONTACT = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+|\(?\b\d{3}\)?[-. ]?\d{3}[-. ]?\d{4}\b|https?://|www\.")
# Fields of the two sources that name or locate a person: never in a file or the cache.
PERSONAL_FIELDS = ("display_name", "Creator", "Editor", "created_user", "last_edited_user", "stationName",
                   "stationNumber")


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def feature_helpers():
    """The feature's constants and word helpers, run on their own (no download): only the assignments and function
    definitions named here are taken from the feature file."""
    names = {"REPORT_DAYS", "REPORT_TEXT_LIMIT", "REPORT_SENTENCE_LIMIT", "REPORT_CONDITIONS", "REPORT_COLORS",
             "REPORT_FLAGGED_WORDS", "report_condition_name", "report_without_contacts", "report_trimmed",
             "report_rail_words", "report_first_sentence", "report_capitalized"}
    with open(FEATURE, encoding="utf-8") as f:
        tree = ast.parse(f.read())
    keep = [node for node in tree.body
            if (isinstance(node, ast.FunctionDef) and node.name in names)
            or (isinstance(node, ast.Assign) and any(getattr(t, "id", None) in names for t in node.targets))]
    namespace = {"re": re}
    exec(compile(ast.Module(body=keep, type_ignores=[]), FEATURE, "exec"), namespace)
    return namespace


class ReportWords(unittest.TestCase):
    """The word helpers, with no download."""

    @classmethod
    def setUpClass(cls):
        cls.h = feature_helpers()

    def test_both_scales_read_the_same(self):
        name = self.h["report_condition_name"]
        self.assertEqual(name("SeverelyDry"), "Severely dry")         # CMOR code
        self.assertEqual(name("Severely Dry"), "Severely dry")        # CoCoRaHS label
        self.assertEqual(name("NearNormal"), "Near normal")
        self.assertEqual(name("Moderately Wet"), "Moderately wet")
        self.assertIsNone(name("NA"))
        self.assertIsNone(name(""))
        self.assertIsNone(name(None))

    def test_contacts_are_removed(self):
        clean = self.h["report_without_contacts"]
        text = clean("Call me at 573-555-0100, (573) 555-0100, (573)555-0100 or 5735550100, write a.b@example.com, see "
                     "https://x.org/a and www.example.com.\r\nPonds are low.")
        self.assertIsNone(CONTACT.search(text), text)
        self.assertTrue(text.endswith("Ponds are low."))
        self.assertNotIn("\n", text)

    def test_trim_and_first_sentence(self):
        trim, first = self.h["report_trimmed"], self.h["report_first_sentence"]
        self.assertEqual(trim("short text", 400), "short text")
        cut = trim("word " * 200, 400)
        self.assertLessEqual(len(cut), 401)
        self.assertTrue(cut.endswith("…") and not cut.endswith(" …"))
        self.assertEqual(first("Ponds are dry. Hay is short."), "Ponds are dry.")
        self.assertEqual(first(""), "")

    def test_first_letter_capitalized_and_nothing_else(self):
        cap = self.h["report_capitalized"]
        self.assertEqual(cap("the native plant garden is as expected. it's dry"), "The native plant garden is as "
                                                                                   "expected. it's dry")
        self.assertEqual(cap(".28 in of rain"), ".28 in of rain")
        self.assertEqual(cap(""), "")

    def test_rail_words_never_look_like_code_faults(self):
        words = self.h["report_rail_words"]("None of the rain helped; nan, NaN, null and undefined.")
        self.assertIsNone(re.search(r"\bNone\b|\bNaN\b|\bnan\b|\bnull\b|\bundefined\b", words), words)
        self.assertTrue(words.startswith("none of the rain helped"))


@unittest.skipUnless(os.path.exists(POINTS_FILE), "views/reports.geojson not built yet (run the pipeline first)")
class ReportFiles(unittest.TestCase):
    """The files the pipeline built today."""

    @classmethod
    def setUpClass(cls):
        cls.meta = load(os.path.join(DATA, "meta.json"))
        cls.points = load(POINTS_FILE)["features"]
        cls.props = [f["properties"] for f in cls.points]
        cls.counties = {f["properties"]["fips"] for f in load(os.path.join(DATA, "counties.geojson"))["features"]}
        cls.panels = load(os.path.join(DATA, "panels.json"))
        cls.run_day = dt.datetime.fromisoformat(cls.meta["run_started"]).astimezone(ZoneInfo("America/Chicago")).date()

    def test_view_is_a_drought_points_button(self):
        self.assertEqual(self.meta["view_info"]["reports"], {"kind": "points", "file": "views/reports.geojson"})
        buttons = [(b["topic"], b["label"]) for b in self.meta["view_buttons"] if b["key"] == "reports"]
        self.assertEqual(buttons, [("Drought", "Condition reports")])

    def test_every_point_has_the_page_fields_and_nothing_else(self):
        ids = [p["id"] for p in self.props]
        self.assertEqual(len(ids), len(set(ids)), "report ids repeat")
        for p in self.props:
            self.assertTrue(POINT_KEYS <= set(p) <= POINT_KEYS | LINK_KEYS, f"{p['id']}: {sorted(p)}")
            self.assertTrue(all(v is not None for v in p.values()), f"{p['id']} has a missing value")
            self.assertIn(p["fips"], self.counties)
            self.assertIn(p["color"], COLORS)
            source = "CMOR" if p["id"].startswith("cmor-") else "CoCoRaHS"
            self.assertEqual(p["shape"], "circle" if source == "CMOR" else "square")
            self.assertRegex(p["hover_line"], rf"^{source} report, [A-Z][a-z]{{2}} \d{{1,2}} · ")
            self.assertIn(p["hover_line"].split(" · ", 1)[1], CONDITIONS)
            self.assertTrue(p["kind_label"].startswith(f"{source} report, "))
            self.assertTrue(p["lines"][0].startswith("Condition: ") and p["lines"][1].startswith("Impacts: "))
            self.assertFalse(p["lines"][-1][:1].islower(), f"{p['id']}: description starts with a small letter")

    def test_no_names_or_contact_details(self):
        for p in self.props:
            for key in PERSONAL_FIELDS:
                self.assertNotIn(key, p)
            for line in p["lines"] + [p["name"], p["hover_line"], p["kind_label"]]:
                self.assertIsNone(CONTACT.search(line), f"{p['id']}: {line[:80]}")
                self.assertLessEqual(len(line), 402, f"{p['id']}: pop-up text longer than about 400 characters")

    def test_no_personal_fields_in_the_download_cache(self):
        for key in ("cmor", "cocorahs"):
            path = os.path.join(CACHE, f"source_{key}.json")
            if not os.path.exists(path):
                continue
            with open(path, encoding="utf-8") as f:
                text = f.read()
            for field in PERSONAL_FIELDS:
                self.assertNotIn(f'"{field}"', text, f"{key} cache holds {field}")
            for report in json.loads(text)["reports"]:
                self.assertIsNone(CONTACT.search(report["text"]), f"{report['id']}: {report['text'][:80]}")
                self.assertEqual((round(report["lon"], 2), round(report["lat"], 2)), (report["lon"], report["lat"]))

    def test_places_rounded_inside_missouri(self):
        for f in self.points:
            lon, lat = f["geometry"]["coordinates"]
            self.assertEqual((round(lon, 2), round(lat, 2)), (lon, lat), f["properties"]["id"])
            self.assertTrue(-95.8 <= lon <= -89.05 and 35.95 <= lat <= 40.65, f["properties"]["id"])

    def test_last_60_days_newest_on_top(self):
        dates = [p["date"] for p in self.props]
        self.assertEqual(dates, sorted(dates, reverse=True),
                         "points must be newest first: the map draws the first of the points on one spot on top")
        first = self.run_day - dt.timedelta(days=59)
        for d in dates:
            self.assertTrue(first <= dt.date.fromisoformat(d) <= self.run_day, d)

    def test_full_report_link_only_for_cocorahs(self):
        for p in self.props:
            if p["id"].startswith("cocorahs-"):
                number = p["id"].split("-", 1)[1]
                self.assertEqual(p["link"], "https://www.cocorahs.org/ViewData/ViewConditionMonitoringReport.aspx?"
                                            f"ConditionMonitoringReportID={number}")
                self.assertEqual(p["link_text"], "Full report")
            else:
                self.assertNotIn("link", p)

    def test_rail_counts_match_the_map(self):
        by_fips = {}
        for p in self.props:
            by_fips[p["fips"]] = by_fips.get(p["fips"], 0) + 1
        for fips, views in self.panels.items():
            html = views["reports"]["nums_html"]
            expected = len(self.props) if fips == STATEWIDE else by_fips.get(fips, 0)
            found = re.search(r">(\d+) condition reports? in the last 60 days<", html)
            if expected:
                self.assertIsNotNone(found, f"{fips} shows no report count")
                self.assertEqual(int(found.group(1)), expected, fips)
            else:
                self.assertIn(">Condition reports, last 60 days<", html, fips)
                self.assertIn("No condition reports from", html, fips)

    def test_legend_and_sources(self):
        legend = load(os.path.join(DATA, "legend.json"))["reports"]
        for words in ("Condition reports, last 60 days", "Severely dry", "Near normal", "Severely wet", "CMOR",
                      "CoCoRaHS"):
            self.assertIn(words, legend)
        rows = {s["data"]: s for s in self.meta["sources"]}
        for name in ("Condition reports (CMOR)", "Condition reports (CoCoRaHS)"):
            self.assertIn(name, rows)
            self.assertEqual(rows[name]["cadence"], "When observers report")
            self.assertIn(rows[name]["status"], ("Up to date", "Not updated today", "Not available"))
            self.assertRegex(rows[name]["latest"], r"^(Newest Missouri report [A-Z][a-z]{2} \d{1,2}|No Missouri reports"
                                                   r" in 60 days)$")


if __name__ == "__main__":
    unittest.main()
