"""Checks on what the streamflow view says (pipeline/features/g_flow.py): the chart's files under site/data/dock/, the
story card's paragraph, the numbers and the hover lines, against the files the map and the pop-ups read. Skipped when
the pipeline has not written them yet.

    python -m unittest pipeline.tests.test_dock_flow -v
"""
import datetime as dt
import html
import json
import math
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.environ.get("SITE_DATA_DIR") or os.path.join(ROOT, "site", "data")
STATE = "29000"
STATS = os.path.join(ROOT, "pipeline", "cache", "flow_stats.json")      # USGS percentiles by date, kept by section 5
BAD_TEXT = re.compile(r"\bNone\b|\bNaN\b|\bnan\b|\bundefined\b|\bnull\b|—|Drought Monitor")


def load(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        return json.load(f)


def words(markup):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", markup))).strip()


def miles(a, b):
    (lon1, lat1), (lon2, lat2) = [[math.radians(v) for v in point] for point in (a, b)]
    return 3958.8 * math.acos(min(1, math.sin(lat1) * math.sin(lat2) + math.cos(lat1) * math.cos(lat2) * math.cos(lon1 - lon2)))


def region(county):
    """The part of the state a county lies in, as the notebook's region_name says it."""
    ns = "north" if county["cy"] > 39.3 else "south" if county["cy"] < 37.9 else ""
    ew = "west" if county["cx"] < -93.6 else "east" if county["cx"] > -91.5 else ""
    return f"{ns}{ew}" if ns and ew else f"{ns or ew}-central" if ns or ew else "central"


@unittest.skipUnless(os.path.exists(os.path.join(DATA, "dock", "flow.json")), "the pipeline has not written the chart's data yet")
class StreamflowView(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gages = [f["properties"] for f in load("gages.geojson")["features"]]
        cls.counties = {f["properties"]["fips"]: f["properties"] for f in load("counties.geojson")["features"]}
        cls.panels = {fips: views["flow"] for fips, views in load("panels.json").items()}
        cls.hover = load("hover.json").get("flow", {"what": "", "fips": {}})
        cls.chart = load("dock/flow.json")
        cls.fresh = next(r for r in load("meta.json")["sources"] if r["data"] == "Streamflow")["status"] == "Up to date"

    def setUp(self):
        if not self.gages:
            self.skipTest("no streamflow today")

    def test_the_chart_has_every_streamgage_of_the_map(self):
        self.assertEqual({g["site_no"]: g["pctl"] for g in self.chart["gages"]}, {g["site_no"]: g["pctl"] for g in self.gages})
        for g in self.chart["gages"]:
            self.assertTrue(g["usual"] is None or g["usual"] >= 0, g)
            if g["pctl"] is None:
                self.assertIsNone(g["usual"], g)

    @unittest.skipUnless(os.path.exists(STATS), "no saved USGS statistics")
    def test_ranks_say_how_far_the_percentiles_go(self):
        try:
            with open(STATS, encoding="utf-8") as f:
                stats = json.load(f)
        except ValueError:
            self.skipTest("half a file, from a run that was stopped; the next run downloads the statistics again")
        times = {g["site_no"]: g["line1"].split(", ")[-2] for g in self.gages}
        for g in self.chart["gages"]:
            if g["pctl"] is None:
                self.assertIsNone(g["known"], g)
                continue
            day = dt.datetime.strptime(f"2024 {times[g['site_no']]}", "%Y %b %d").strftime("%m-%d")
            past = ((stats.get(f"USGS-{g['site_no']}") or {}).get("doy") or {}).get(day) or []
            known = {p: v for p, v in zip((5, 10, 25, 50, 75, 90, 95), past) if v is not None}
            self.assertEqual(g["known"], [min(known), max(known)] if known else None, g)
            self.assertEqual(g["usual"] is None, known.get(50) is None, g)
            # Ranks kept from an earlier day, when today's flows failed, can be by statistics that are replaced since.
            if g["pctl"] < 5 and known and self.fresh:
                self.assertLess(g["flow"], known[min(known)], g)

    def test_words_of_beyond_match_what_is_known(self):
        known = {g["name"]: g for g in self.chart["gages"] if g["pctl"] is not None}
        for fips, panel in self.panels.items():
            numbers = words(panel["nums_html"])
            for name, g in known.items():
                if g["fips"] == fips and g["flow"] > 0 and (g["pctl"] < 5 or g["pctl"] > 95):
                    low = g["pctl"] < 5
                    said = (f"Among the {'lowest' if low else 'highest'} for the date" if not g["known"]
                            else f"Lower than in more than {100 - g['known'][0]} of 100" if low
                            else f"Higher than in more than {g['known'][1]} of 100")
                    self.assertIn(said, numbers[numbers.index(name):], (fips, name))

    def test_every_county_has_a_file(self):
        for fips in self.counties:
            file = load(f"dock/flow/{fips}.json")
            mine = {g["site_no"]: g["pctl"] for g in self.gages if g["fips"] == fips}
            self.assertEqual({g["site_no"] for g in file["gages"]}, set(mine), fips)
            if file["featured"]:
                self.assertEqual(file["year"], load(f"hydro/{file['featured']}.json")["daily"], fips)
                self.assertFalse(file["nearest"], fips)
            elif mine:
                self.assertFalse(file["nearest"], fips)      # it has streamgages, only no daily flow for them
            else:
                ranks = {g["site_no"]: g["pctl"] for g in self.gages}
                self.assertEqual(sum(ranks[n["site_no"]] is not None for n in file["nearest"]), 3, fips)
                self.assertEqual([n["miles"] for n in file["nearest"]], sorted(n["miles"] for n in file["nearest"]), fips)

    def test_the_statewide_paragraph(self):
        take = words(self.panels[STATE]["take_html"])
        ranked = [g for g in self.gages if g["pctl"] is not None]
        # Each sentence is found by its pattern whenever its words are there, so new wording cannot switch a check off.
        found = re.search(r"lowest in ([\w-]+) Missouri \((\d+) of (\d+) gages low\)", take)
        self.assertEqual("lowest in" in take, bool(found), take)
        if found:
            there = [g for g in ranked if region(self.counties[g["fips"]]) == found[1]]
            self.assertEqual((int(found[2]), int(found[3])), (sum(g["pctl"] < 25 for g in there), len(there)), take)
        found = re.search(r"highest in ([\w-]+) Missouri \((\d+) of (\d+) high\)", take)
        self.assertEqual("highest in" in take, bool(found), take)
        if found:
            there = [g for g in ranked if region(self.counties[g["fips"]]) == found[1]]
            self.assertEqual((int(found[2]), int(found[3])), (sum(g["pctl"] > 75 for g in there), len(there)), take)
        shares = self.daily_shares()
        found = re.search(r"Four weeks ago (\d+)% were low", take)
        self.assertEqual("Four weeks ago" in take, bool(found), take)
        if found:
            then = dt.date.fromisoformat(self.chart["time"][:10]) - dt.timedelta(weeks=4)
            self.assertEqual(int(found[1]), round(shares[(then - dt.date.fromisoformat(self.start)).days]), take)
        found = re.search(r"peak was (\d+)%, in (early |mid-|late )(\w+)", take)
        self.assertEqual("peak was" in take, bool(found), take)
        if found:
            most = max(s for s in shares if s is not None)
            last = dt.date.fromisoformat(self.start) + dt.timedelta(days=shares.index(most))
            self.assertEqual((int(found[1]), found[3]), (round(most), last.strftime("%B")), take)

    def daily_shares(self):
        # a streamgage that is back after some silent days has no file while the last good hydrographs are kept
        years = [load(f"hydro/{g['site_no']}.json")["daily"] for g in self.gages
                 if g["pctl"] is not None and os.path.exists(os.path.join(DATA, "hydro", f"{g['site_no']}.json"))]
        self.start = years[0]["start"] if years else None
        shares = []
        for i in range(len(years[0]["values"]) if years else 0):
            low = [y["values"][i] < y["p25"][i] for y in years if y["values"][i] is not None and y["p25"][i] is not None]
            shares.append(100 * sum(low) / len(low) if len(low) >= 50 else None)
        return shares

    def test_a_county_paragraph_dates_its_low_flow(self):
        for fips in self.counties:
            file = load(f"dock/flow/{fips}.json")
            take = words(self.panels[fips]["take_html"])
            if not file["featured"]:
                continue
            featured = next(g for g in file["gages"] if g["site_no"] == file["featured"])
            self.assertIn(featured["name"], take)
            ranked = [g["pctl"] for g in file["gages"] if g["pctl"] is not None]
            if "Compared with its own past" in take:      # "lowest" is said only of the lowest, and only of a low one
                self.assertEqual(featured["pctl"], min(ranked), take)
                self.assertLess(featured["pctl"], 25, take)
                self.assertEqual("among the lowest" in take, ranked.count(featured["pctl"]) > 1, take)
            self.assertEqual("at normal or above" in take, len(ranked) > 1 and min(ranked) >= 25, take)
            year = file["year"]
            low = [None if v is None or q is None else v < q for v, q in zip(year["values"], year["p25"])]
            day = lambda i: (dt.date.fromisoformat(year["start"]) + dt.timedelta(days=i)).strftime("%b %-d")
            since = re.search(r"(?:below normal|Every reading) since (\w+ \d+)", take)
            last = re.search(r"last below normal on (\w+ \d+)\.", take)
            newest = max(i for i, v in enumerate(low) if v is not None)
            if since:
                normal = max(i for i, v in enumerate(low) if v is False)
                start = min(i for i, v in enumerate(low) if v is not None and i > normal)
                self.assertEqual(since[1], day(start), take)
                self.assertEqual("Every reading" in take, None in low[start:newest], take)
                self.assertLess(featured["pctl"], 25, take)
            if last:
                self.assertEqual(last[1], day(max(i for i, v in enumerate(low) if v)), take)
                self.assertGreaterEqual(featured["pctl"], 25, take)

    def test_a_county_without_a_streamgage_counts_those_around_it(self):
        places = {f["properties"]["site_no"]: f["geometry"]["coordinates"] for f in load("gages.geojson")["features"]}
        for fips, county in self.counties.items():
            if any(g["fips"] == fips for g in self.gages):
                continue
            take = words(self.panels[fips]["take_html"])
            found = re.match(r"Within (\d+) miles of the center of the county, (all|none of the|\d+ of the) (\d+) streamgages", take)
            self.assertTrue(found, take)
            near = [g for g in self.gages if g["pctl"] is not None
                    and miles((county["cx"], county["cy"]), places[g["site_no"]]) <= int(found[1])]
            low = sum(g["pctl"] < 25 for g in near)
            said = {"all": len(near), "none": 0}.get(found[2].split()[0]) if not found[2][0].isdigit() else int(found[2].split()[0])
            self.assertEqual((said, int(found[3])), (low, len(near)), take)

    def test_numbers_and_hover_lines(self):
        for fips, county in self.counties.items():
            numbers = words(self.panels[fips]["nums_html"])
            mine = [g for g in self.gages if g["fips"] == fips]
            lines = self.hover["fips"][fips]
            self.assertTrue(1 <= len(lines) <= 2, (fips, lines))
            for g in mine:
                self.assertIn(g["site_name"], numbers)
            if not mine:
                self.assertIn(f"nearest to {county['county_name']}", numbers)
                self.assertIn("from the county's center", numbers)
                self.assertTrue(lines[0].startswith("No streamgage"), lines)
            elif len(mine) > 1 and any(g["pctl"] is not None for g in mine):
                below = sum(g["pctl"] is not None and g["pctl"] < 25 for g in mine)
                self.assertEqual(lines[0], f"{below} of {len(mine)} streamgages below normal")
                self.assertEqual(len(lines) == 2, below > 0, lines)      # no "Lowest" where none is low

    def test_the_largest_low_rivers_are_low(self):
        by_name = {}
        for g in self.gages:
            by_name.setdefault(g["site_name"], []).append(g)
        numbers = self.panels[STATE]["nums_html"]
        rivers = re.findall(r"line-height:1.3\">([^<]+)</td><td[^>]*>([\d.,]+) \(usual", numbers)
        self.assertEqual(len(rivers), numbers.count("(usual"))
        for name, flow in rivers:
            match = [g for g in by_name[html.unescape(name)] if g["line1"].startswith(f"{flow} cubic feet")]
            self.assertTrue(match and match[0]["pctl"] < 25, (name, flow))

    def test_no_bad_text(self):
        for fips, panel in self.panels.items():
            for text in (words(panel["take_html"]), words(panel["nums_html"]), " ".join(self.hover["fips"].get(fips, []))):
                self.assertIsNone(BAD_TEXT.search(text), (fips, text[:300]))
        self.assertTrue(self.hover["what"].startswith("Streamflow vs normal"))


if __name__ == "__main__":
    unittest.main()
