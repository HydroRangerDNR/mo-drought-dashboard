"""Checks on what pipeline/features/g_rain.py wrote to site/data/ for the four Rain views: the chart files, the days they
cover, their agreement with the numbers of the cards, and the words. Skipped when the pipeline has not written them yet.
The reader of the NWS files, and what happens on days without data, are tested on small examples made here.

    python -m unittest pipeline.tests.test_dock_rain -v
"""
import ast
import datetime as dt
import json
import math
import os
import re
import struct
import unittest
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.environ.get("SITE_DATA_DIR") or os.path.join(ROOT, "site", "data")
FEATURE = os.path.join(ROOT, "pipeline", "features", "g_rain.py")
VIEWS = ("p30", "r7", "d120", "qpf")
STATE = "29000"
BAD_TEXT = re.compile(r"\bNone\b|\bNaN\b|\bnan\b|\bundefined\b|\bnull\b|—")
ABOUT_DROUGHT_MONITOR = re.compile(r"drought monitor|\bD[0-4]\b|abnormally dry|in drought", re.I)


def load(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        return json.load(f)


def text_of(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


def functions(*names, **around):
    """Functions of g_rain.py on their own, with the file's constants: the file itself needs the whole pipeline around it.
    around: the pipeline's names they use."""
    import io
    import numpy as np
    from PIL import Image
    with open(FEATURE, encoding="utf-8") as f:
        tree = ast.parse(f.read())
    space = {"io": io, "np": np, "Image": Image, "math": math, "zlib": zlib, "dt": dt, "NA": "Not available",
             "is_num": lambda v: isinstance(v, (int, float)), "day_text": lambda d: f"{d:%b} {d.day}", "STATE_FIPS": STATE, **around}
    first = next(i for i, n in enumerate(tree.body) if isinstance(n, ast.FunctionDef))
    tree.body = [n for i, n in enumerate(tree.body) if (i < first and isinstance(n, ast.Assign))
                 or (isinstance(n, ast.FunctionDef) and n.name in names and n.name not in around)]
    exec(compile(tree, FEATURE, "exec"), space)
    return [space[n] for n in names]


def small_tif(bands, size=4):
    """A GeoTIFF laid out as the NWS files are: 32-bit numbers, one compressed tile per band, differences along rows."""
    import numpy as np
    tiles = []
    for band in bands:
        whole = np.array(band, dtype="<f4").view("<u4")
        steps = whole.copy()
        steps[:, 1:] = whole[:, 1:] - whole[:, :-1]
        tiles.append(zlib.compress(steps.tobytes()))
    n = len(bands)
    tags = [(256, 4, [size]), (257, 4, [size]), (258, 3, [32] * n), (259, 3, [8]), (262, 3, [1]), (277, 3, [n]), (284, 3, [2]),
            (317, 3, [2]), (322, 4, [size]), (323, 4, [size]), (324, 4, [0] * n), (325, 4, [len(t) for t in tiles]),
            (338, 3, [0] * (n - 1)), (339, 3, [3] * n)]
    base = 8 + 2 + 12 * len(tags) + 4
    sizes = {3: ("H", 2), 4: ("I", 4)}
    extra_size = sum(len(v) * sizes[k][1] for _, k, v in tags if len(v) * sizes[k][1] > 4)
    at = base + extra_size
    offsets = []
    for t in tiles:
        offsets.append(at)
        at += len(t)
    head, extra = struct.pack("<2sHI", b"II", 42, 8) + struct.pack("<H", len(tags)), b""
    for tag, kind, values in tags:
        code, width = sizes[kind]
        packed = struct.pack(f"<{len(values)}{code}", *(offsets if tag == 324 else values))
        if len(packed) > 4:
            head += struct.pack("<HHII", tag, kind, len(values), base + len(extra))
            extra += packed
        else:
            head += struct.pack("<HHI", tag, kind, len(values)) + packed.ljust(4, b"\0")
    return head + struct.pack("<I", 0) + extra + b"".join(tiles)


class DailyRainFiles(unittest.TestCase):
    def test_reads_each_band(self):
        read, = functions("geotiff_values")
        rain = [[0, 0.5, 1.25, 2], [3, 0.01, 0, 0], [0, 0, 0, 9.5], [1, 1, 1, 1]]
        normal = [[0.1] * 4, [0.2] * 4, [0.3] * 4, [0.4] * 4]
        got = read(small_tif([rain, normal, rain, normal]), (0, 1), [(0, 2), (1, 0), (2, 3)])
        for values, expected in zip(got, ([1.25, 3, 9.5], [0.1, 0.2, 0.3])):
            for a, b in zip(values, expected):
                self.assertAlmostEqual(a, b, places=6)

    def test_refuses_another_layout(self):
        read, = functions("geotiff_values")
        with self.assertRaises(RuntimeError):
            read(small_tif([[[0] * 4] * 4] * 3), (0,), [(0, 0)])


class DaysWithoutData(unittest.TestCase):
    """The services are late, down or skip a day now and then; the charts must live with it."""
    today = dt.date(2026, 12, 31)

    def download(self, missing=(), kept=None, saved=None):
        """fetch_rain_daily with files made here, all but the missing days; also the days it asked for. kept: the source's
        last good copy. saved: a dict that takes what the download saves for the next run."""
        asked = []

        def http_get(url, **_):
            day = dt.datetime.strptime(re.search(r"1day_(\d{8})_", url).group(1), "%Y%m%d").date()
            asked.append(day)
            if day in missing:
                raise ValueError("HTTP 404")
            return b""

        def parallel(fn, items, workers):
            out = []
            for item in items:
                try:
                    out.append((item, fn(item)))
                except ValueError as e:
                    out.append((item, e))
            return out
        import time
        fetch, = functions("fetch_rain_daily", TODAY=self.today, http_get=http_get, parallel=parallel, NOAA_TIMEOUT=1, time=time,
                           load_cache=lambda name: kept if name == "source_rain_daily.json" else saved,
                           save_cache=lambda name, obj: saved is not None and saved.update(obj), DAILY_PART="rain_daily_part.json",
                           log=lambda text: None, rain_cell=lambda lon, lat: (0, 0),
                           geotiff_values=lambda data, bands, cells: [[0.2] * len(cells), [0.1] * len(cells)])
        return fetch([{"fips": "29001", "samples": [(-92, 40)]}])["days"], asked

    def test_a_day_never_published(self):
        hole = self.today - dt.timedelta(40)
        days, _ = self.download(missing=[hole])
        self.assertNotIn(hole.isoformat(), days)
        self.assertEqual(len(days), 389)
        self.assertEqual(days["2026-12-30"], {"rain": {"29001": 0.2}, "normal": {"29001": 0.1}})

    def test_many_days_missing_keeps_the_saved_copy(self):
        with self.assertRaises(RuntimeError):
            self.download(missing=[self.today - dt.timedelta(n) for n in range(20, 31)])

    def test_a_first_run_that_runs_out_of_time_goes_on_the_next_day(self):
        saved = {}
        with self.assertRaises(RuntimeError):
            self.download(missing=[self.today - dt.timedelta(n) for n in range(61, 400)], saved=saved)
        self.assertEqual(len(saved["days"]), 61)
        days, asked = self.download(saved=saved)
        self.assertEqual((len(days), len(asked)), (390, 390 - 61 + 10))           # only the newest 10 are asked for again

    def test_yesterday_not_published_yet(self):
        yesterday = self.today - dt.timedelta(1)
        days, _ = self.download(missing=[yesterday])
        self.assertEqual(max(d for d in days if d < self.today.isoformat()), "2026-12-29")

    def test_saved_days_are_kept_and_new_ones_asked_again(self):
        kept = {"days": {(self.today - dt.timedelta(n)).isoformat(): "saved" for n in range(1, 395)}}
        failed = self.today - dt.timedelta(5)
        days, asked = self.download(missing=[failed], kept=kept)
        self.assertEqual(len(asked), 10)                                 # the NWS writes a file again for 8 days
        self.assertEqual(days[failed.isoformat()], "saved")
        self.assertEqual(len(days), 390)

    def test_last_good_rain(self):
        mornings = [self.today - dt.timedelta(n) for n in range(59, -1, -1)]
        rain = {"dry": [0.3] + [0.0] * 59, "unknown": [0.0] * 40 + [0.5] + [0.0] * 17 + [None, None], "never": [0.1] * 60,
                "nothing": [None] * 60}
        text, = functions("last_good_rain", "good_rain_text", MORNINGS=mornings, SHOWN=rain)[1:]
        self.assertEqual(text("dry"), "Nov 1")
        self.assertEqual(text("unknown"), "Dec 11 (last known)")
        for place in ("never", "nothing", "not in the files"):
            self.assertEqual(text(place), "Not available")

    def test_counties_with_the_same_rain_share_a_rank(self):
        """After a month without any rain every county has 0% of normal: none of them is 'the 14th driest'."""
        def words(values, county):
            rain = {f"{i}": {"pn_30d": v} for i, v in enumerate(values)}
            rank, sentence = functions("standing", "rain_rank", "rank_sentence", RAIN=rain, NORMAL_IS={"pn_30d": 100}, ordinal=lambda n: f"{n}th",
                                       ranked=lambda key: sorted((r[key], f) for f, r in rain.items()))[1:]
            return rank("pn_30d", county), sentence("pn_30d", county)
        self.assertEqual(words([0.0] * 9, "3"), ("Tied for driest", "Compared with normal, all 9 counties are equal."))
        self.assertEqual(words([0.0, 0.0, *range(50, 57)], "1"),
                         ("Tied for driest", "Compared with normal, the county is tied for driest of the 9 counties."))
        self.assertEqual(words([*range(50, 58), 120.0], "8"),
                         ("Wettest", "Compared with normal, the county is the wettest of the 9 counties."))

    def test_percent_steps_over_a_day(self):
        mornings = [self.today - dt.timedelta(n) for n in range(29, -1, -1)]
        percent, = functions("percent_to", MORNINGS=mornings, DAILY={"a": [None] + [0.2] * 29, "b": [None] * 4 + [0.2] * 26},
                             DAILY_NORMAL={"a": [0.1] * 30, "b": [0.1] * 30})
        self.assertAlmostEqual(percent("a", self.today), 200)
        self.assertIsNone(percent("b", self.today))
        self.assertIsNone(percent("a", self.today - dt.timedelta(1)))

    def test_forecast_parts_join_up(self):
        join, = functions("join_up")
        self.assertTrue(join([{"start": 0, "end": 24}, {"start": 24, "end": 72}]))
        self.assertFalse(join([{"start": 0, "end": 24}, {"start": 36, "end": 84}]))
        self.assertTrue(join([]))

    def test_forecast_parts_never_share_a_day(self):
        """The service renews the parts one by one, each 12 hours later than before. Only a gap before the newest can be drawn."""
        def parts(newer):
            hours = [(0, 24), (24, 48), (48, 72), (72, 120), (120, 168)]
            return [{"start": f"{a + 12 * (i in newer):03d}", "end": f"{b + 12 * (i in newer):03d}"} for i, (a, b) in enumerate(hours)]
        apart, = functions("parts_apart")
        for newer, total, drawn in (((), "000", 5), ((4,), "000", 5), ((2, 3, 4), "000", 5), ((0, 1, 2, 3, 4), "012", 5),
                                    ((1,), "000", 0), ((3,), "000", 0), ((0, 1), "012", 0), ((0, 1, 2, 3, 4), "000", 0), ((), "012", 0)):
            self.assertEqual(len(apart({"start": total, "parts": parts(newer)})), drawn, (newer, total))
        self.assertEqual(apart(None), [])


@unittest.skipUnless(os.path.exists(os.path.join(DATA, "dock", "d120.json")), "the pipeline has not written the rain charts")
class RainCharts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.panels, cls.hover = load("panels.json"), load("hover.json")
        cls.places = set(cls.panels)
        cls.counties = sorted(cls.places - {STATE})
        cls.p30, cls.r7, cls.d120, cls.qpf = (load(f"dock/{view}.json") for view in VIEWS)

    def card(self, fips, view, label):
        found = re.search(rf"<td[^>]*>{label}[^<]*</td><td[^>]*>([^<]*)</td>", self.panels[fips][view]["nums_html"])
        return found.group(1) if found else None

    def need(self, *files):
        """Skips a test when a source sent nothing and there is no saved copy: the charts then show a sentence."""
        if not all(file and (file.get("days") or file.get("weeks")) for file in files):
            self.skipTest("a source is down and has no saved copy")

    def same_morning(self):
        """The cards' totals and the daily files end on the same morning. They do not when one of the two services is late,
        and then their numbers cannot be compared: the pipeline gives the charts no numbers of the cards."""
        return bool(self.d120["cards"])

    def assert_a_service_is_late(self):
        """The cards' date is another one, or their 7-day totals are those of an earlier morning."""
        found = re.search(r"Last 7 days, to \d+ AM (\w+ \d+)<", self.panels[STATE]["r7"]["nums_html"])
        last = dt.date.fromisoformat(self.d120["days"][-1]) + dt.timedelta(1)
        if not found or found.group(1) != f"{last:%b} {last.day}":
            return

        def misfit(late):
            off = []
            for fips in self.counties:
                said, days = self.card(fips, "r7", "Last 7 days"), self.d120["rain"][fips][113 - late:120 - late]
                if said != "Not available" and None not in days:
                    off.append(abs(float(said.split()[0]) - sum(days)))
            return sum(off) / max(len(off), 1)
        self.assertGreater(misfit(0), misfit(1), "the charts should end on the cards' numbers")

    def test_every_place_and_day(self):
        self.need(self.r7, self.d120)
        for name, file, count in (("r7", self.r7, 30), ("d120", self.d120, 120), ("qpf", self.qpf, 7)):
            self.assertEqual(set(file["rain"]), self.places, name)
            first = dt.date.fromisoformat(file["days"][0])
            self.assertEqual(file["days"], [(first + dt.timedelta(n)).isoformat() for n in range(count)], name)
            for fips, values in file["rain"].items():
                self.assertEqual(len(values), count)
                self.assertTrue(all(v is None or 0 <= v < 25 for v in values), (name, fips))
        self.assertEqual(self.r7["days"], self.d120["days"][-30:])
        for fips in self.places:
            self.assertEqual(self.qpf["rain"][fips], self.r7["rain"][fips][-7:], fips)
            for shown, exact in zip(self.r7["rain"][fips], self.d120["rain"][fips][-30:]):
                self.assertTrue(shown is exact or abs(shown - exact) < 0.0056, (fips, shown, exact))

    def test_a_year_of_percents(self):
        self.need(self.p30, self.d120)
        self.assertEqual(set(self.p30["percent"]), self.places)
        first = dt.date.fromisoformat(self.p30["weeks"][0])
        self.assertEqual(self.p30["weeks"], [(first + dt.timedelta(7 * n)).isoformat() for n in range(52)])
        for fips, values in self.p30["percent"].items():
            self.assertEqual(len(values), 52)
            self.assertTrue(all(v is None or isinstance(v, int) and v >= 0 for v in values), fips)
        for i, dry in enumerate(self.p30["dry"]):
            self.assertEqual(dry, sum(1 for f in self.counties if (self.p30["percent"][f][i] or 100) < 90 or self.p30["percent"][f][i] == 0))
        for fips in self.places:
            said = self.card(fips, "p30", "Last 30 days, % of normal")
            if self.same_morning() and said != "Not available":
                self.assertEqual(said, f"{self.p30['percent'][fips][-1]}%", fips)

    def test_four_weeks_ago_is_the_same_source(self):
        """The paragraph and the hover box compare the card with the bar of four weeks earlier, never with another source."""
        self.need(self.p30)
        if not self.same_morning():
            self.skipTest("the cards and the daily files end on different mornings")
        for fips in self.places:
            before = self.p30["percent"][fips][-5]
            said = re.search(r"four weeks ago, (\d+)%|from (\d+)% four weeks ago", text_of(self.panels[fips]["p30"]["take_html"]))
            if said:
                self.assertEqual(int(said.group(1) or said.group(2)), before, fips)
            for line in self.hover["p30"]["fips"].get(fips, []):
                if line.startswith("Four weeks ago"):
                    self.assertEqual(line, f"Four weeks ago: {before}%", fips)

    def test_files_are_small(self):
        for name in VIEWS:
            self.assertLess(os.path.getsize(os.path.join(DATA, "dock", f"{name}.json")), 300_000, name)

    def test_days_add_up_to_the_cards(self):
        """The charts and the cards have the same source, so the daily rain adds up to the card's totals. A few places may
        differ where the NWS corrected a day after the card's totals were made."""
        self.need(self.d120)
        if not self.same_morning():
            self.assert_a_service_is_late()
            self.skipTest("the cards and the daily files end on different mornings")
        week, season = [], []
        for fips in self.places:
            week_card, season_card = self.card(fips, "r7", "Last 7 days"), self.card(fips, "d120", "Last 120 days vs normal")
            rain, normal = self.d120["rain"][fips], self.d120["normal"][fips]
            if None in rain or "Not available" in (week_card, season_card):
                continue
            week.append(abs(sum(rain[-7:]) - float(week_card.split()[0])))
            gap = re.match(r"([\d.]+) in (below|above)", season_card)
            value = float(gap.group(1)) * (-1 if gap.group(2) == "below" else 1) if gap else 0
            season.append(abs(sum(rain) - sum(normal) - value))
        if week:
            self.assertLess(sorted(week)[int(0.95 * len(week))], 0.15)
            self.assertLess(sorted(season)[int(0.95 * len(season))], 0.5)

    def test_the_spread_of_a_day(self):
        for i, spread in enumerate(self.r7["spread"]):
            values = [self.r7["rain"][f][i] for f in self.counties if self.r7["rain"][f][i] is not None]
            if spread:
                wet, good, _, most = spread
                self.assertEqual((good, most), (sum(1 for v in values if v >= 0.25), round(max(values), 2)))
                self.assertAlmostEqual(wet, sum(1 for v in values if v >= 0.01), delta=0)

    def test_forecast_ranges(self):
        week = self.qpf["week"]
        if not week:
            self.skipTest("the forecast service is down and has no saved copy")
        self.assertEqual(dt.datetime.fromisoformat(week["end"]) - dt.datetime.fromisoformat(week["start"]), dt.timedelta(7))
        if self.qpf["parts"]:
            self.assertEqual(week["start"], self.qpf["parts"][0]["start"])
        for ranges in [week["range"]] + [p["range"] for p in self.qpf["parts"]]:
            self.assertTrue(all(0 <= low <= middle <= high for low, high, middle in ranges.values()))
        for before, part in zip(self.qpf["parts"], self.qpf["parts"][1:]):
            self.assertLessEqual(before["end"], part["start"], "two parts of the forecast share a day")
        for fips, verdict in week["against"].items():
            low, high, _ = week["range"][fips]
            normal = week["normal"][fips]
            self.assertEqual(verdict, "more" if low > normal else "less" if high < normal else "about", fips)

    def test_the_headlines_rows_are_there(self):
        """js/features/headline.js finds these rows by their labels."""
        labels = {"p30": "Last 30 days, % of normal", "r7": "Last 7 days", "d120": "Last 120 days vs normal",
                  "qpf": "Next 7 days, forecast"}
        for fips in self.places:
            for view, label in labels.items():
                self.assertTrue(self.card(fips, view, label), (fips, view))

    def test_words(self):
        for fips in self.places:
            for view in VIEWS:
                panel = self.panels[fips][view]
                for text in [text_of(panel["take_html"]), text_of(panel["nums_html"])] + self.hover[view]["fips"].get(fips, []):
                    self.assertIsNone(BAD_TEXT.search(text), (fips, view, text))
                    self.assertIsNone(ABOUT_DROUGHT_MONITOR.search(text), (fips, view, text))
                self.assertTrue(text_of(panel["take_html"]), (fips, view))
        for view in VIEWS:
            self.assertEqual(set(self.hover[view]["fips"]), set(self.counties), view)
            self.assertTrue(all(1 <= len(lines) <= 2 for lines in self.hover[view]["fips"].values()), view)


if __name__ == "__main__":
    unittest.main()
