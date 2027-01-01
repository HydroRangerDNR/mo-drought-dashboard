"""Build the website's data files.

The notebook's sections run in order and share one set of names, exactly as "Run all" does in a notebook, so each
file in pipeline/sections/ can be compared line by line with the notebook cell it came from (see README.md).

    python -m pipeline.run            # downloads every source and writes site/data/
"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FEATURES = "features"   # stands for the feature files, which run between the hooks section and the export
SECTIONS = [
    "s00_settings.py",                # notebook: Settings (GitHub version)
    "s01_setup.py",                   # notebook section 1: setup and helpers
    "s01b_time_limits.py",            # GitHub version only: no download can hold up the run
    "s02_counties.py",                # section 2: counties and the state outline
    "s03_drought_monitor.py",         # section 3: Drought Monitor and Palmer
    "s04_rain.py",                    # section 4: rain
    "s05_streams.py",                 # section 5: streams
    "s06_groundwater.py",             # section 6: groundwater
    "s07_outlooks.py",                # section 7: outlooks, soil moisture and evaporative demand
    "s08_download.py",                # section 8: download every source
    "s09_words.py",                   # section 9: words and numbers (headline, takeaway, panels, legend)
    "s09b_chart_and_sources.py",      # section 9, second cell: chart rows, map shapes, Sources window
    "s09c_hydrographs.py",            # GitHub version only: a year of daily values per site for the pop-up hydrographs
    "s09d_extensions.py",             # GitHub version only: helpers the features in pipeline/features/ use
    FEATURES,                         # GitHub version only: every pipeline/features/*.py, in name order
    "s10_export.py",                  # GitHub version of sections 10-12: write site/data/ instead of ArcGIS items
    "s11_summary.py",                 # section 14: run summary (PASS, WARN or FAIL per part)
]


def section_paths():
    """The section files in run order, with the feature files (pipeline/features/*.py, name order) in place of FEATURES."""
    paths = []
    for name in SECTIONS:
        if name == FEATURES:
            folder = os.path.join(HERE, "features")
            paths += [os.path.join(folder, f) for f in sorted(os.listdir(folder)) if f.endswith(".py")]
        else:
            paths.append(os.path.join(HERE, "sections", name))
    return paths


def main():
    namespace = {"__name__": "__main__"}
    started = time.time()
    for path in section_paths():
        namespace["__file__"] = path
        with open(path, encoding="utf-8") as f:
            code = compile(f.read(), path, "exec")
        print(f"--- {os.path.relpath(path, HERE)}", flush=True)
        exec(code, namespace)   # one shared namespace, like a notebook kernel
    print(f"Pipeline finished in {(time.time() - started) / 60:.1f} minutes.", flush=True)
    return namespace.get("EXIT_CODE", 0)


if __name__ == "__main__":
    sys.exit(main())
