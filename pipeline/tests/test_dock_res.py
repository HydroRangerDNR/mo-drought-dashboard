"""Checks on the Reservoirs view: what pipeline/features/g_res.py wrote (the chart's file dock/res.json, the paragraph and
the hover words of every place) against the lakes' own files, skipped before the pipeline has run; and the rules of
f_reservoirs.py and g_res.py on made-up lakes, for days that are rare in the data (a seasonal step tomorrow, a lake
without a normal pool or a recent reading, a low Wappapello in summer).

    python -m unittest pipeline.tests.test_dock_res -v
"""
import ast
import datetime as dt
import html
import json
import math
import os
import re
import unittest
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.environ.get("SITE_DATA_DIR") or os.path.join(ROOT, "site", "data")
# The counties the lakes lie in: Ralls, Monroe | Macon | Camden, Morgan, Benton, Miller | Taney, Ozark | Hickory, Polk |
# Wayne, Butler | Henry, St. Clair | Cedar, Dade | Stone, Barry | Reynolds | Clay, Clinton.
LAKE_COUNTIES = {"29173", "29137", "29121", "29029", "29141", "29015", "29131", "29213", "29153", "29085", "29167", "29223",
                 "29023", "29083", "29185", "29039", "29057", "29209", "29009", "29179", "29047", "29049"}
BAD_TEXT = re.compile(r"\bNone\b|\bnan\b|\bnull\b|\bundefined\b|—|Drought Monitor", re.I)


def load(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        return json.load(f)


@unittest.skipUnless(os.path.exists(os.path.join(DATA, "dock", "res.json")), "the pipeline has not written dock/res.json")
class ReservoirDock(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dock = load("dock/res.json")
        if not cls.dock["lakes"]:
            raise unittest.SkipTest("no lake has a recent reading: the Corps has not answered for days")
        cls.lakes = {lake["id"]: lake for lake in cls.dock["lakes"]}
        cls.points = {f["properties"]["id"]: f["properties"] for f in load("views/res.geojson")["features"]}
        cls.counties = [f["properties"] for f in load("counties.geojson")["features"]]

    def test_every_county_has_its_lakes_or_the_nearest_ones(self):
        self.assertEqual(set(self.dock["counties"]), {c["fips"] for c in self.counties})
        for fips, entry in self.dock["counties"].items():
            self.assertEqual("lakes" in entry, fips in LAKE_COUNTIES, fips)
            if "near" in entry:
                self.assertEqual(len(set(entry["near"])), 6, fips)
                self.assertGreater(entry["miles"], 0, fips)

    def test_a_dam_is_in_a_county_of_its_lake(self):
        for lake_id, p in self.points.items():
            if p["fips"]:
                self.assertIn(lake_id, self.dock["counties"][p["fips"]]["lakes"])

    def test_days_and_since_match_the_lake_files(self):
        for lake_id, days in self.dock["days"].items():
            record = load(f"reservoirs/{lake_id}.json")
            daily = record["daily"]
            self.assertEqual(self.dock["start"], daily["start"])
            self.assertEqual(days["pool"], daily["pool"], lake_id)
            self.assertEqual(days["normal"], daily["normal_pool"] if record["compared"] else None, lake_id)
            if record["compared"]:
                for pool, normal, feet in zip(days["pool"], days["normal"], days["feet"], strict=True):
                    self.assertEqual(feet is None, pool is None or normal is None, lake_id)
                    self.assertTrue(feet is None or abs(feet - (pool - normal)) < 0.061, (lake_id, pool, normal, feet))
                self.assertEqual(next((f for f in days["feet"][::-1] if f is not None), None), self.lakes[lake_id]["feet"], lake_id)
            since = self.lakes[lake_id]["since"]
            feet = self.lakes[lake_id]["feet"]
            self.assertEqual(since is not None, feet is not None and feet < 0, lake_id)
            if since:
                start = (dt.date.fromisoformat(since) - dt.date.fromisoformat(daily["start"])).days
                gaps = [p - n for p, n in zip(daily["pool"][start:], daily["normal_pool"][start:]) if p is not None]
                self.assertLess(max(gaps), -0.04, f"{lake_id} was not below normal pool all the time since {since}")

    def test_words_of_every_place(self):
        panels, hover = load("panels.json"), load("hover.json")["res"]
        self.assertTrue(hover["what"].startswith("Reservoir levels, "))
        for fips, by_view in panels.items():
            take = re.sub(r"<[^>]+>", "", by_view["res"]["take_html"])
            self.assertTrue(20 < len(take) < 420, f"{fips}: {take}")
            lines = [] if fips == "29000" else hover["fips"][fips]
            self.assertTrue(fips == "29000" or 1 <= len(lines) <= 2, fips)
            for text in [take, *lines]:
                self.assertIsNone(BAD_TEXT.search(text), f"{fips}: {text}")
            entry = self.dock["counties"].get(fips, {})
            for lake_id in entry.get("lakes") or entry.get("near", [])[:1]:
                about_dams = "near" in entry and "Six dams upstream" in take     # a county on the Missouri River
                self.assertTrue(about_dams or self.lakes[lake_id]["name"] in take, f"{fips}: {take}")
                self.assertIn(self.lakes[lake_id]["name"], " ".join(lines), fips)


TODAY = dt.date(2026, 8, 20)
FIRST = dt.date(2025, 7, 20)
CENTRAL = ZoneInfo("America/Chicago")
NORMAL = 600.0          # normal pool of the made-up lakes; Wappapello has its real ones
COUNTIES = [{"fips": f, "county": n, "county_name": f"{n} County", "cx": x, "cy": y} for f, n, x, y in (
    ("29013", "Bates", -94.34, 38.26), ("29037", "Cass", -94.35, 38.65), ("29215", "Texas", -91.96, 37.32),
    ("29027", "Callaway", -91.93, 38.84), ("29137", "Monroe", -92.0, 39.5), ("29209", "Stone", -93.46, 36.75))]


def every_day(value, last=TODAY):
    """{date: value} from FIRST to last."""
    return {(FIRST + dt.timedelta(days=i)).isoformat(): value for i in range((last - FIRST).days + 1)}


def a_lake(feet=1.0, last=TODAY):
    """A lake that stands `feet` above normal pool, with 100 acre-feet per foot over a lowest level 20 ft down."""
    tomorrow = TODAY + dt.timedelta(days=1)
    pool = NORMAL + feet
    return {"pool_days": every_day(pool, last), "storage_days": every_day(100 * (pool - 580), last),
            "normal_days": every_day(NORMAL, tomorrow), "conservation_days": every_day(2000.0, tomorrow),
            "latest_time": f"{last.isoformat()}T13:00:00+00:00", "latest_pool": pool, "pool_week_ago": pool,
            "flood": 620.0, "flood_storage": 4000.0, "conservation_bottom": 0.0}


def shared_helper(name):
    """One function of section 9d, as the pipeline runs it."""
    with open(os.path.join(ROOT, "pipeline", "sections", "s09d_extensions.py"), encoding="utf-8") as f:
        node = next(n for n in ast.parse(f.read()).body if isinstance(n, ast.FunctionDef) and n.name == name)
    names = {"math": math}
    exec(compile(ast.Module([node], []), name, "exec"), names)
    return names[name]


def build(first_day=FIRST.isoformat(), **changes):
    """Runs both files on 13 lakes, each 1 ft above normal pool except those in `changes` ({lake id: record}).
    Returns what they wrote: files, the paragraph, numbers and hover words of the counties above, and the names."""
    ids = ("truman", "stockton", "pomme_de_terre", "smithville", "long_branch", "rathbun", "table_rock", "bull_shoals",
           "norfork", "clearwater", "wappapello", "mark_twain")
    lakes = {**{i: a_lake() for i in ids}, "lake_of_the_ozarks": {**a_lake(), "normal_days": {}, "conservation_days": {}, "storage_days": {}},
             **changes}
    source = {"first_day": first_day, "lakes": lakes, "mainstem": {}}
    out = {"files": {}, "take": {}, "numbers": {}, "hover": {}}

    def words_of(fn):
        return {place["fips"] if place else "29000": fn(place) for place in [None, *COUNTIES]}

    def tailor(_view, take, hover, hover_what):
        out["take"] = words_of(take)
        out["hover"] = {c["fips"]: hover(c) for c in COUNTIES}

    nothing = lambda *a, **k: None      # noqa: E731
    joined = lambda *parts: " ".join(str(p) for p in parts)      # noqa: E731
    names = {"dt": dt, "math": math, "np": np, "pd": pd, "is_num": lambda v: isinstance(v, (int, float)) and not math.isnan(v),
             "esc": html.escape, "CENTRAL": CENTRAL, "TODAY": TODAY, "COUNTIES": COUNTIES, "NA": "Not available",
             "RUN_STARTED": dt.datetime(2026, 8, 20, 14, tzinfo=dt.timezone.utc), "INK": "", "INK2": "", "LINE": "", "NAVY": "",
             "result": lambda _key, name, default=None: source.get(name, default), "run_source": nothing, "add_service_name": nothing,
             "day_text": lambda d: f"{dt.date.fromisoformat(d) if isinstance(d, str) else d:%b %-d}",
             "time_text": lambda t: f"{t:%-I:%M %p}", "head_html": joined, "panel_html": joined, "empty_html": joined,
             "group_html": joined, "small_html": joined, "add_view": nothing, "add_legend": nothing, "add_source": nothing,
             "add_file": out["files"].__setitem__, "add_view_panels": lambda _view, numbers: out.update(numbers=words_of(numbers)),
             "tailor_view": tailor, "fips_at": nothing, "feature_collection": list,
             "point_feature": lambda _lon, _lat, properties: properties, "miles_between": shared_helper("miles_between")}
    for name in ("f_reservoirs.py", "g_res.py"):
        path = os.path.join(ROOT, "pipeline", "features", name)
        with open(path, encoding="utf-8") as f:
            exec(compile(f.read(), path, "exec"), names)
    out["lake"] = {lake["id"]: lake for lake in out["files"]["dock/res.json"]["lakes"]}
    out["point"] = {p["id"]: p for p in out["files"]["views/res.geojson"]}
    return out


class ReservoirRules(unittest.TestCase):
    def test_the_normal_pool_is_that_of_the_readings_day(self):
        """The levels come one day past today. A seasonal step tomorrow must not change today's numbers."""
        record = a_lake(-1.0)
        tomorrow = (TODAY + dt.timedelta(days=1)).isoformat()
        record["normal_days"][tomorrow] = NORMAL - 5
        record["conservation_days"][tomorrow] = 1500.0
        lake = build(table_rock=record)["lake"]["table_rock"]
        self.assertEqual((lake["feet"], lake["normal"], lake["full"], lake["full_storage"]), (-1.0, NORMAL, 95.0, 2000))

    def test_a_day_without_a_level_takes_the_one_before(self):
        record = a_lake(-1.0)
        del record["normal_days"][TODAY.isoformat()]
        self.assertEqual(build(table_rock=record)["lake"]["table_rock"]["feet"], -1.0)

    def test_a_lake_without_a_normal_pool(self):
        for lake_id, fips in (("table_rock", "29209"), ("mark_twain", "29137"), ("wappapello", None)):
            out = build(**{lake_id: {**a_lake(-6.0), "normal_days": {}, "conservation_days": {}}})
            lake = out["lake"][lake_id]
            self.assertEqual((lake["pool"], lake["feet"], lake["normal"], lake["full"], lake["class"]), (594.0, None, None, None, 5))
            self.assertIn("Normal pool not available", out["point"][lake_id]["lines"])
            if fips:
                self.assertIn("Its normal pool is not available today.", out["take"][fips])
                self.assertNotIn("above its normal pool", out["take"][fips])
                self.assertTrue(out["hover"][fips][0].endswith("594.0 ft, normal pool not available"), out["hover"][fips])

    def test_a_lake_without_a_recent_reading(self):
        out = build(mark_twain=a_lake(-6.0, last=TODAY - dt.timedelta(days=5)))
        lake = out["lake"]["mark_twain"]
        self.assertEqual((lake["pool"], lake["feet"], lake["full"]), (None, None, None))
        self.assertNotIn("mark_twain", out["files"]["dock/res.json"]["days"])
        self.assertEqual(out["take"]["29137"], "Mark Twain Lake has no recent reading.")
        self.assertEqual(out["hover"]["29137"], ["Mark Twain Lake: no recent reading"])
        self.assertIn("No reading since Aug 15", out["numbers"]["29137"])

    def test_an_older_reading_has_its_day(self):
        """The card's heading has the day of the newest reading of all lakes. On Jan 1, 2027 it said "Jan 1" over "11:00 PM"."""
        out = build(mark_twain=a_lake(-6.0, last=TODAY - dt.timedelta(days=1)))
        self.assertIn("Reservoir levels, Aug 20", out["numbers"]["29137"])
        self.assertIn("Lake level, Aug 19, 1:00 PM", out["numbers"]["29137"])
        self.assertIn("Lake level, 1:00 PM", out["numbers"]["29209"])

    def test_a_service_that_is_silent_for_days(self):
        """The last good copy: after 2 days the charts still end today; after 5 no lake has a recent reading, and the files the
        page reads are there all the same."""
        for days, shown in ((2, True), (5, False)):
            last = TODAY - dt.timedelta(days=days)
            ids = ("truman", "stockton", "pomme_de_terre", "smithville", "long_branch", "rathbun", "table_rock", "bull_shoals", "norfork",
                   "clearwater", "wappapello", "mark_twain")
            early = FIRST - dt.timedelta(days=days)
            silent = {**{i: a_lake(-1.0, last) for i in ids}, "lake_of_the_ozarks": {**a_lake(-1.0, last), "normal_days": {}, "storage_days": {}}}
            out = build(first_day=early.isoformat(), **silent)
            daily = out["files"]["reservoirs/truman.json"]["daily"]
            self.assertEqual((daily["start"], len(daily["pool"])), (FIRST.isoformat(), (TODAY - FIRST).days + 1))
            self.assertEqual(bool(out["files"]["dock/res.json"]["lakes"]), shown, days)
            self.assertEqual("not available" in out["take"]["29000"], not shown, days)

    def test_the_lowest_lakes_are_the_lowest(self):
        """Dec 26, 2026: Norfork was low too, but Stockton, in another part of the state, was lower."""
        low = {"bull_shoals": a_lake(-8.0), "table_rock": a_lake(-6.3), "stockton": a_lake(-5.2), "norfork": a_lake(-4.8)}
        first = build(**low)["take"]["29000"].split(". ")[0]
        self.assertEqual(first, "The lowest lakes are on the White River along the Arkansas line: Bull Shoals and Table Rock")
        tied = build(**{**low, "bull_shoals": a_lake(-5.0), "table_rock": a_lake(-5.2)})["take"]["29000"]
        self.assertTrue(tied.startswith("The lowest lakes are Stockton and Table Rock."), tied)
        self.assertTrue(build()["take"]["29000"].startswith("No lake is more than 2 ft below its normal pool."))

    def test_wappapello_in_summer_is_measured_to_its_summer_pool(self):
        """The published storage is the winter pool's. A lake 3.7 ft below its summer pool is not full."""
        record = a_lake()
        # A rise to 361 ft early in the 13 months, then 356 ft: the readings hold the storage at the summer pool.
        pools = {day: 361.0 - 5.0 * min(1, i / 100) for i, day in enumerate(record["pool_days"])}
        summer = {day: 354.74 if "2025-12" <= day < "2026-04" else 359.74 for day in record["normal_days"]}
        record.update(pool_days=pools, storage_days={d: 5000 * (p - 349) for d, p in pools.items()}, latest_pool=356.0,
                      normal_days=summer, conservation_days=every_day(27577.0, TODAY + dt.timedelta(days=1)), flood_storage=611312.0)
        out = build(wappapello=record)
        lake = out["lake"]["wappapello"]
        self.assertEqual((lake["feet"], lake["flood"]), (-3.7, 0.0))
        self.assertAlmostEqual(lake["full"], 100 * (356 - 349) / (359.74 - 349), delta=0.1)
        winter = (dt.date(2026, 1, 15) - FIRST).days
        self.assertEqual(out["files"]["reservoirs/wappapello.json"]["daily"]["conservation_top"][winter], 27577)

    def test_the_nearest_lake_is_measured_to_its_shore(self):
        """Truman Lake reaches to within 29 miles of the middle of Bates County; its dam is 52 miles off."""
        counties = build()["files"]["dock/res.json"]["counties"]
        self.assertEqual((counties["29013"]["near"][0], counties["29013"]["miles"]), ("truman", 29))
        self.assertEqual([counties[f]["near"][0] for f in ("29037", "29215", "29027")], ["truman", "norfork", "mark_twain"])


if __name__ == "__main__":
    unittest.main()
