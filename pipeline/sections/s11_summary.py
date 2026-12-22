# ---------------------------------------------------------------- section 14: run summary
# One PASS, WARN or FAIL line for every part, as in the notebook. WARN means a source did not update today and the site
# shows its last values; FAIL means something in this code should be looked at. On GitHub the lines also go to the run's
# summary page, and WARN or FAIL lines show as yellow or red notes on the Actions tab. The site is still published
# (yesterday's values for a failed source, with their dates), as the notebook kept its dashboard up.
MINIMUM_ROWS = {"places.json": 116, "panels.json": 116, "legend.json": 16, "counties.geojson": 115}


def file_count(name):
    with open(os.path.join(SITE_DATA_DIR, name), encoding="utf-8") as f:
        obj = json.load(f)
    return len(obj["features"]) if isinstance(obj, dict) and "features" in obj else len(obj)


def summary_lines():
    lines = []

    def add(ok, what, detail=""):
        lines.append(("PASS" if ok is True else "WARN" if ok is None else "FAIL", what, detail))
    for name, minimum in MINIMUM_ROWS.items():
        n = file_count(name)
        add(n >= minimum, f"Data file '{name}'", f"{n:,} rows (at least {minimum})")
    add(len(CHART_ROWS) >= 1000, "Chart rows", f"{len(CHART_ROWS):,} rows")
    add(len(VIEW_FEATURES) >= 1000 or None, "Map view shapes", f"{len(VIEW_FEATURES):,} shapes")
    # The notebook's check, plus Python's None leaking into text. "None" is real wording in one place: the flash
    # drought value ("None" = no signal, a table cell of its own), so that exact cell is allowed.
    leaks = [r["fips"] for r in PLACE_ROWS + VIEW_ROWS
             if re.search(r"\bnan\b|NaN|\bNone\b", json.dumps(r).replace(">None</td>", ">-</td>"))]
    add(not leaks, "No NaN or None in the panel text", f"{len(leaks)} rows" if leaks else "")
    hydro = sum(1 for name in WRITTEN_FILES if name.startswith("hydro/"))
    for key, what, detail in (("hydro", "Hydrographs for the site pop-ups", f"{hydro} of {len(GAGES) + len(WELLS)} site files"),
                              ("nws", "NWS river forecast points", f"{sum(1 for g in GAGES if g['site_no'] in NWS_BY_USGS)} streamgages are forecast points")):
        failed = FETCHED.get(key)     # GitHub version only (section 9c); same PASS/WARN/FAIL rule as the sources
        if not failed:
            add(True, what, detail)
        else:
            add(False if failed["kind"] == "error" else None, what,
                f"{detail}; not updated today ({failed['text']}); last good values kept")
    for keys, data, _, _ in SOURCE_TABLE:
        status, why, level = source_status(keys)
        add({"PASS": True, "WARN": None, "FAIL": False}[level], f"Source: {data}", f"{status}{': ' + why if why else ''}")
    return lines


SUMMARY = summary_lines()
log(f"Finished in {(time.time() - T0) / 60:.1f} minutes.")
print("\nRun summary:")
for _status, _what, _detail in SUMMARY:
    print(f"{_status}  {_what}" + (f": {_detail}" if _detail else ""))
    if os.environ.get("GITHUB_ACTIONS") and _status != "PASS":
        print(f"::{'warning' if _status == 'WARN' else 'error'} title={_what}::{_detail or _status}")
if os.environ.get("GITHUB_STEP_SUMMARY"):
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as _f:
        _f.write(f"## Missouri Drought Dashboard data, {RUN_TEXT}\n\n| Result | Part | Detail |\n|---|---|---|\n")
        for _status, _what, _detail in SUMMARY:
            _f.write(f"| {_status} | {_what} | {_detail.replace('|', '/')} |\n")
# A missing data file or county layer stops the publish; a late or failed source does not (it keeps its last values).
EXIT_CODE = 1 if any(s == "FAIL" and w.startswith("Data file") for s, w, _ in SUMMARY) else 0
