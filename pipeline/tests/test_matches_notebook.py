"""The pipeline's sections must be the notebook's cells, word for word, except for the few edits listed here.

This is what lets a reviewer trust that the website says exactly what the ArcGIS dashboard said: every sentence and
number is made by the same code. If you change a section on purpose, add the edit to EDITS with a reason.

    python -m unittest pipeline.tests.test_matches_notebook -v
"""
import json
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
NOTEBOOK = os.path.join(ROOT, "reference", "Missouri_Drought_Dashboard_K.ipynb")
SECTIONS = os.path.join(ROOT, "pipeline", "sections")

# section file -> the notebook code cells it was copied from (cell numbers count from 0, markdown included)
SOURCES = {
    "s01_setup.py": [4], "s02_counties.py": [6], "s03_drought_monitor.py": [8], "s04_rain.py": [10],
    "s05_streams.py": [12], "s06_groundwater.py": [14], "s07_outlooks.py": [16],
    "s08_download.py": [18, 19, 20, 21], "s09_words.py": [23], "s09b_chart_and_sources.py": [24],
}

# The only deliberate edits: (section file, notebook text, GitHub text, reason).
EDITS = [
    ("s01_setup.py",
     'CACHE_DIR = "/arcgis/home/mo_drought_cache" if os.path.isdir("/arcgis/home") else os.path.abspath("mo_drought_cache")',
     '# GitHub version: the cache folder is pipeline/cache (kept between runs by GitHub Actions cache), or PIPELINE_CACHE.\n'
     'CACHE_DIR = os.environ.get("PIPELINE_CACHE") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cache")',
     "the cache folder lives in the repository's pipeline/ folder, not in ArcGIS Online's /arcgis/home"),
    ("s01_setup.py",
     'SESSION.headers.update({"User-Agent": "MoDNR-Missouri-Drought-Dashboard/K (ArcGIS Notebook)"})',
     'SESSION.headers.update({"User-Agent": "MoDNR-Missouri-Drought-Dashboard/K (GitHub site; '
     'https://github.com/HydroRangerDNR/mo-drought-dashboard)"})',
     "federal services see where the requests come from"),
    ("s09b_chart_and_sources.py",
     "The notebook refreshes every '\n            f'source daily at 7 AM Central",
     "The site refreshes every '\n            f'source daily at 7 AM Central",
     "the GitHub workflow, not the notebook, refreshes the data"),
    ("s03_drought_monitor.py",
     '    def one(c):\n        j = http_get(f"{CAG}/MO-{c[\'fips\'][2:]}/pdsi/1/0/{TODAY.year - 1}-{TODAY.year}/data.json", timeout=60)',
     '    def one(c):\n        url = f"{CAG}/MO-{c[\'fips\'][2:]}/pdsi/1/0/{{}}/data.json"\n        try:\n            j = http_get(url.format(f"{TODAY.year - 1}-{TODAY.year}"), timeout=60)\n        except ValueError:\n            # The service answers 404 while the newest year has no data yet (January until early February); then ask\n            # for the two years before it.\n            j = http_get(url.format(f"{TODAY.year - 2}-{TODAY.year - 1}"), timeout=60)',
     "bug fix (found Dec 22, 2026): NOAA answers 404 for a year range ending in a year with no data yet, so "
     "every January the notebook's Palmer download failed until early February"),
    ("s04_rain.py",
     "    results = parallel(identify, points, workers=10)\n",
     "    results = parallel(identify, points, workers=10)\n"
     "    # GitHub version: a point whose request failed is asked once more, more slowly, so a few busy-server errors do\n"
     "    # not leave counties blank (15 were blank on Dec 29, 2026). The time budget still applies.\n"
     "    failed = [p for p, r in results if isinstance(r, Exception)]\n"
     "    if failed and time.time() < deadline:\n"
     "        retried = dict(parallel(identify, failed, workers=3))\n"
     "        results = [(p, retried.get(p, r)) if isinstance(r, Exception) else (p, r) for p, r in results]\n",
     "bug fix (found Dec 29, 2026): counties whose rain requests failed were silently left blank"),
    ("s05_streams.py",
     '    need = [s for s in site_ids if (TODAY - to_date(cache.get(s, {}).get("fetched", "2000-01-01"))).days >= 30]\n',
     '    # GitHub version: "all" marks gages asked for with every statistic (see below); the others are asked again once.\n'
     '    need = [s for s in site_ids if (TODAY - to_date(cache.get(s, {}).get("fetched", "2000-01-01"))).days >= 30\n'
     '            or not cache.get(s, {}).get("all")]\n',
     "bug fix (found Dec 31, 2026): USGS's statistics service leaves the 90th percentile blank unless every statistic is asked for, so flows above normal were ranked from the 75th to the 95th percentile and some were in the wrong class; gages saved without it are asked for once more"),
    ("s05_streams.py",
     '                                               "statTypeCd": "P05,P10,P25,P50,P75,P90,P95", "parameterCd": "00060"},\n',
     '                                               # asked for by name, the 90th percentile comes back blank for every gage\n'
     '                                               "statTypeCd": "all", "parameterCd": "00060"},\n',
     'same fix'),
    ("s05_streams.py",
     '        header = lines[0].split("\\t") if lines else []\n'
     '        for line in lines[2:]:\n'
     '            r = dict(zip(header, line.split("\\t")))\n'
     '            rec = cache.setdefault("USGS-" + r["site_no"], {"doy": {}, "years": 0})\n',
     '        header = lines[0].split("\\t") if lines else []\n'
     '        fresh = {}      # GitHub version: a new answer replaces the saved one (setdefault below kept the old values)\n'
     '        for line in lines[2:]:\n'
     '            r = dict(zip(header, line.split("\\t")))\n'
     '            rec = fresh.setdefault("USGS-" + r["site_no"], {"doy": {}, "years": 0, "all": True})\n',
     'same fix'),
    ("s05_streams.py",
     '            rec["years"] = max(rec["years"], int(r.get("count_nu") or 0))\n',
     '            rec["years"] = max(rec["years"], int(r.get("count_nu") or 0))\n'
     '        cache.update(fresh)\n',
     'same fix'),
    ("s05_streams.py",
     '            cache[sid] = r\n',
     '            cache[sid] = {**r, "all": True}\n',
     'same fix'),
    ("s05_streams.py",
     '                     w[:1].upper() + w[1:].lower() if (w.isupper() or w.islower()) else w)\n'
     '    return " ".join(words)\n',
     '                     w[:1].upper() + w[1:].lower() if (w.isupper() or w.islower()) else w)\n'
     '    # GitHub version: the department\'s own name, and "above", which the USGS shortens to "AB"\n'
     '    return re.sub(r"(?<=\\w) Ab\\b", " above", " ".join(words)).replace("Modnr", "MoDNR")\n',
     "MoDNR's own name was written Modnr in six well names, and USGS's short AB for above was kept"),
]


def notebook_text(cells):
    with open(NOTEBOOK, encoding="utf-8") as f:
        nb = json.load(f)
    parts = []
    for i in cells:
        assert nb["cells"][i]["cell_type"] == "code", f"cell {i} is not a code cell"
        parts.append("".join(nb["cells"][i]["source"]))
    return "\n\n".join(parts)


class MatchesNotebook(unittest.TestCase):
    def test_each_section_is_its_notebook_cells(self):
        for name, cells in SOURCES.items():
            expected = notebook_text(cells)
            for section, old, new, _reason in EDITS:
                if section == name:
                    self.assertEqual(expected.count(old), 1, f"{name}: notebook text of an edit not found once")
                    expected = expected.replace(old, new)
            with open(os.path.join(SECTIONS, name), encoding="utf-8") as f:
                actual = f.read()
            self.assertEqual(actual.strip(), expected.strip(), f"{name} differs from notebook cells {cells}")

    def test_no_usgs_key_in_reference_notebook(self):
        with open(NOTEBOOK, encoding="utf-8") as f:
            self.assertIn('USGS_API_KEY = \\"\\"', f.read(), "the reference notebook must keep an empty USGS key")


if __name__ == "__main__":
    unittest.main()
