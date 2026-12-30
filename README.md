# Missouri Drought Dashboard (GitHub version)

> **AI disclosure:** This repository was written with the help of AI (Justinian, a State-approved tool) and is
> reviewed by MoDNR staff before use.

The Missouri Drought Dashboard shows drought, rain, streamflow, groundwater and outlook conditions for Missouri and
each of its 115 counties. It is the website version of the ArcGIS Dashboard built by the notebook
`reference/Missouri_Drought_Dashboard_K.ipynb` (design K, approved Dec 8, 2026). It looks and behaves the same, and
adds a few things ArcGIS Dashboards could not do (see "What is new" below).

**Status: private.** The repository is private and the website is not published. Each daily run keeps the finished
website as a download (see "See the website"). To publish it, follow "Going public".

## How it works

```
federal data services ──> pipeline/ (the notebook's own code) ──> site/data/*.json ──> site/ (the web page)
         every morning at 7 AM Central, on GitHub's computers (.github/workflows/refresh.yml)
```

1. **`pipeline/`** downloads every source and writes every word and number the page shows. Its files in
   `pipeline/sections/` are the notebook's cells, copied word for word except for three small edits that the test
   `pipeline/tests/test_matches_notebook.py` lists and checks. So the website says exactly what the ArcGIS dashboard
   said. `pipeline/run.py` runs the sections in order, like "Run all" in a notebook. The ArcGIS Online parts of the
   notebook (hosted layer, web map, dashboard item, sharing, task) are replaced by one section,
   `s10_export.py`, which writes the same rows as JSON files (described in `pipeline/DATA_README.md`).
2. **`site/`** is a plain static web page (HTML, CSS and JavaScript modules, no build step). It draws the map with
   MapLibre GL JS and the chart with Chart.js, both kept in `site/vendor/`, and uses the same Esri Light Gray Canvas,
   hydro and transportation map tiles as the ArcGIS web map.
3. **`.github/workflows/refresh.yml`** runs every morning: pipeline, data checks, a browser test that clicks through
   the whole page, then keeps the site as a download (and publishes it, once public).
   **`.github/workflows/checks.yml`** runs quick checks on every change.

A source that fails keeps its last good values (saved in GitHub's cache between runs). The page shows those values
with their dates, and the Sources window marks the source "Not updated today" or "Late", as the notebook did.

## See the website

- **From a daily run:** open the repository's **Actions** tab, pick the latest "Daily data refresh" run, download
  **site** under Artifacts, unzip it, and in that folder run `python -m http.server 8000`; then open
  <http://localhost:8000/>. (Opening `index.html` by double-click does not work: browsers block a page from reading
  its data files that way.)
- **On your own computer from the code:** see "Run it yourself".

## Going public

When MoDNR is ready to publish:

1. **Settings > General > Danger Zone > Change visibility > Public.**
2. **Settings > Pages > Build and deployment > Source: GitHub Actions.**
3. **Settings > Secrets and variables > Actions > Variables > New repository variable:** `PUBLISH_PAGES` = `true`.
4. **Actions > Daily data refresh > Run workflow.** The site appears at
   <https://hydrorangerdnr.github.io/mo-drought-dashboard/> when the run finishes.

To take it down again, set `PUBLISH_PAGES` to `false` and unpublish under Settings > Pages.

## Run it yourself

```bash
pip install -r pipeline/requirements.txt
export USGS_API_KEY=...            # free key from https://api.waterdata.usgs.gov/signup/ (strongly recommended)
python -m pipeline.run             # about 15 minutes the first time; writes site/data/
python -m unittest discover -s pipeline/tests -t . -v
python -m http.server 8765 --directory site     # then open http://127.0.0.1:8765/
pip install playwright==1.62.0 && python -m playwright install chromium
python tests/ui_smoke.py --base http://127.0.0.1:8765/ --out ui-shots
```

## Pre-push audit

`tools/audit.sh` checks the code before it leaves your computer: every JavaScript file parses, every Python file
compiles, `site/sw.js` is current, the pipeline matches the notebook, the page loads nothing from other websites, no
keys or tokens (and no `site/data` or `pipeline/cache` files) are in the files or the commits being pushed, no
`console.log`, `debugger` or `breakpoint()` is left in, every `tests/ui_*.py` suite is in the `refresh.yml` browser-test
list, and no merge-conflict markers remain. It lists every problem and exits non-zero if there is one.

```bash
bash tools/install-hooks.sh   # once per clone: every git push runs the audit first and stops if it fails
bash tools/audit.sh           # run it by hand at any time
```

`checks.yml` runs the same audit on GitHub, so `git push --no-verify` skips it only on your computer.

## What is new compared with ArcGIS Dashboards

Map and page:
- Clicking a county or site never moves the map; the county is outlined in cyan and the rest fades slightly. The
  pop-up's "Zoom to" button zooms when you ask it to.
- Hovering a county, streamgage, well, reservoir or report shows its name and status.
- Links keep the topic, map view, county and feature settings (for example `#topic=Streams&view=dcast&week=4`), and
  Back and Forward work.
- Keyboard: 1 to 5 pick a topic, Left and Right arrows step through map views, `/` searches for a county, streamgage or
  well, Esc closes a pop-up or window, then returns to statewide.
- The page works on tablets and phones, can be installed as an app from the browser menu ("Install app"), and opens
  offline with the last data it downloaded.
- The header menu has "Print this view" (one US Letter page, or Save as PDF) and "Copy link to this view".

Data and views added on GitHub (Dec 2026):
- **Every hydrograph in the site pop-ups:** the last 7 days of 15-minute flow and gage height, a year of daily flow
  against the normal range for each date, and the NWS river forecast with flood stages; for wells, a year of levels
  against normal and the weekly record since 2015.
- **Drought tab:** "How rare is this" (this month's Palmer index ranked against every year since 1895, with the
  history chart), "Plan indices" (where the 2023 Missouri Drought Mitigation and Response Plan's trigger indices point
  for each county), and "Condition reports" (CMOR and CoCoRaHS observers' reports from the last 60 days).
- **Streams tab:** "Drought forecast" (USGS River DroughtCast, 1 to 13 weeks ahead, with a week slider, also in each
  forecast gage's pop-up) and "Reservoirs" (lake levels against normal pool with pool hydrographs, and the Missouri
  River mainstem reservoir system).
- **Compare:** in the Drought Monitor view, a swipe between today's map and a past week (1 or 2 years ago, past
  drought years, or any month since 2000).
- **NWS drought statements:** one line under the takeaway when a current statement covers the place.
- The Drought Monitor playback replays the last 12 months week by week.

## Folders

| Folder | What it holds |
|---|---|
| `pipeline/sections/` | The notebook's code, one file per notebook section (see the table in `pipeline/run.py`), plus the GitHub sections 9c, 9d and 10-11 |
| `pipeline/features/` | One file per feature added on GitHub; see its README for the hooks they use |
| `pipeline/tests/` | Checks that the code matches the notebook, and checks on the data files |
| `site/` | The web page; `site/data/` is written by the pipeline and never saved in the repository |
| `tests/ui_smoke.py`, `tests/ui_feature_*.py` | The browser tests (the whole page, and one per feature) |
| `site/js/features/` | The page module of each feature; see its README for the hooks |
| `tools/stamp_sw.py` | Rewrites the offline app's file list after any change to the site's code |
| `tools/audit.sh`, `tools/hooks/` | The pre-push audit (see "Pre-push audit") |
| `reference/` | The ArcGIS notebook this site came from (its USGS key removed) |
| `DECISIONS.md` | Why things are the way they are |

## Keys and settings

- **`USGS_API_KEY`** (repository secret, Settings > Secrets and variables > Actions): the USGS Water Data API key. It
  is never written in the repository; `checks.yml` fails if it ever appears in a file.
- **`PUBLISH_PAGES`** (repository variable): `true` publishes the site on GitHub Pages after each daily run.
- **Schedule:** the `cron` line in `.github/workflows/refresh.yml` (in UTC).

Data sources and their credits are listed in the page's Sources window. For awareness only; data are provisional.
