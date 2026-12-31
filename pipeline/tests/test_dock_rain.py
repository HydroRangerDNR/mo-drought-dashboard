"""Checks on what pipeline/features/g_rain.py wrote to site/data/ for the four Rain views: the chart files, the days they
cover, their agreement with the numbers of the cards, and the words. Skipped when the pipeline has not written them yet.
The reader of the NWS files is tested on a small file made here.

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


def functions(*names):
    """Functions of g_rain.py on their own: the file itself needs the whole pipeline around it."""
    import io
    import numpy as np
    from PIL import Image
    with open(FEATURE, encoding="utf-8") as f:
        tree = ast.parse(f.read())
    space = {"io": io, "np": np, "Image": Image, "math": math, "zlib": zlib}
    tree.body = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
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


@unittest.skipUnless(os.path.exists(os.path.join(DATA, "dock", "d120.json")), "the pipeline has not written the rain charts")
class RainCharts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.panels, cls.hover = load("panels.json"), load("hover.json")
        cls.places = set(cls.panels)
        cls.counties = sorted(cls.places - {STATE})
        cls.r7, cls.d120, cls.qpf = load("dock/r7.json"), load("dock/d120.json"), load("dock/qpf.json")

    def card(self, fips, view, label):
        found = re.search(rf"<td[^>]*>{label}[^<]*</td><td[^>]*>([^<]*)</td>", self.panels[fips][view]["nums_html"])
        return found.group(1) if found else None

    def test_every_place_and_day(self):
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

    def test_files_are_small(self):
        for name in ("r7", "d120", "qpf"):
            self.assertLess(os.path.getsize(os.path.join(DATA, "dock", f"{name}.json")), 300_000, name)

    def test_days_add_up_to_the_cards(self):
        """The charts and the cards have the same source, so the daily rain adds up to the card's totals. A few places may
        differ where the NWS corrected a day after the card's totals were made."""
        week, season = [], []
        for fips in self.places:
            week_card, season_card = self.card(fips, "r7", "Last 7 days"), self.card(fips, "d120", "Last 120 days vs normal")
            rain, normal = self.d120["rain"][fips], self.d120["normal"][fips]
            if None in rain or week_card == "Not available":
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
        for ranges in [week["range"]] + [p["range"] for p in self.qpf["parts"]]:
            self.assertTrue(all(0 <= low <= middle <= high for low, high, middle in ranges.values()))
        ends = [p["end"] for p in self.qpf["parts"]]
        self.assertEqual(ends, sorted(ends))
        for fips, verdict in week["against"].items():
            low, high, _ = week["range"][fips]
            normal = week["normal"][fips]
            self.assertEqual(verdict, "more" if low > normal else "less" if high < normal else "about", fips)

    def test_the_headlines_rows_are_there(self):
        """js/features/headline.js finds these rows by their labels."""
        labels = {"p30": "Last 30 days, % of normal", "r7": "Last 7 days", "d120": "Last 120 days vs normal",
                  "qpf": "Next 7 days, forecast issued "}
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
