# Missouri Drought Dashboard (GitHub version)

> **AI disclosure:** This repository was written with the help of AI (Justinian, a State-approved tool) and is
> reviewed by MoDNR staff before use.

The Missouri Drought Dashboard shows drought, rain, streamflow, groundwater and outlook conditions for Missouri and
each of its 115 counties. It is the website version of the ArcGIS Dashboard built by the notebook
`reference/Missouri_Drought_Dashboard_K.ipynb` (design K, approved Dec 8, 2026). It runs the notebook's own data code,
has had its own layout since Dec 30, 2026 (the map fills the page, with cards and a chart on top), and adds things
ArcGIS Dashboards could not do (see "What is new" below).

**Status: public** since Dec 22, 2026, at <https://hydrorangerdnr.github.io/mo-drought-dashboard/>. Each daily run
publishes the site only when the data checks and every browser test pass.

## How it works

```
federal data services ──> pipeline/ (the notebook's own code) ──> site/data/*.json ──> site/ (the web page)
         every morning at 7 AM Central, on GitHub's computers (.github/workflows/refresh.yml)
```

1. **`pipeline/`** downloads every source and writes the numbers, paragraphs and hover words the page shows. Its files
   `s01` to `s09b` in `pipeline/sections/` are the notebook's cells, copied word for word except for the edits that the
   test `pipeline/tests/test_matches_notebook.py` lists and checks (two settings, one phrase and three bug fixes). The
   files in `pipeline/features/` add map views (`f_*.py`) and give every view but the Drought Monitor words and chart
   data about its own dataset (`g_*.py`). `pipeline/run.py` runs them all in order, like "Run all" in a notebook. The
   ArcGIS Online parts of the notebook (hosted layer, web map, dashboard item, sharing, task) are replaced by one
   section, `s10_export.py`, which writes JSON files (described in `pipeline/DATA_README.md`).
2. **`site/`** is a plain static web page (HTML, CSS and JavaScript modules, no build step). It draws the map with
   MapLibre GL JS and the chart with Chart.js, both kept in `site/vendor/`, and uses the same Esri Light Gray Canvas,
   hydro and transportation map tiles as the ArcGIS web map.
3. **`.github/workflows/refresh.yml`** runs every morning: pipeline, data checks, 14 sets of browser tests, then
   publishes the site. It also keeps the site as a download.
   **`.github/workflows/checks.yml`** runs quick checks on every change.

A source that fails keeps its last good values (saved in GitHub's cache between runs). The page shows those values
with their dates, and the Sources window marks the source "Not updated today" or "Late", as the notebook did.

## See the website

- **On the web:** <https://hydrorangerdnr.github.io/mo-drought-dashboard/>.
- **From a daily run:** open the repository's **Actions** tab, pick the latest "Daily data refresh" run, download
  **site** under Artifacts, unzip it, and in that folder run `python -m http.server 8000`; then open
  <http://localhost:8000/>. (Opening `index.html` by double-click does not work: browsers block a page from reading
  its data files that way.)
- **On your own computer from the code:** see "Run it yourself".

## Going public

Done on Dec 22, 2026. These are the steps to publish again, or to publish a copy of this repository:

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

### See or change a bottom chart

`tests/dock_lab.py` draws the bottom charts without the map, so a picture takes about a second. It needs the data in
`site/data/` and serves the site itself.

```bash
python tests/dock_lab.py --views soil,flow --places 29000,29027 --sizes desktop,phone --hover 0.4 --out /tmp/lab
python tests/ui_dock.py --base http://127.0.0.1:8765/ --only soil --part charts --out /tmp/shots
```

The first command saves one picture per view (the keys are in the table under "What is new"), place (29000 is Missouri,
29027 Callaway County) and size, with the tooltip open 40% of the way across. The second runs the tests of one view's
chart for every county, also without the map. How a chart is written is in `site/js/dock/README.md`; what is in its data
file is in `pipeline/DATA_README.md`.
After any change to the site's code, run `python tools/stamp_sw.py` and commit `site/sw.js`.

## Pre-push audit

`tools/audit.sh` checks the code before it leaves your computer: the JavaScript files in `site/js/` and
`site/js/features/` parse, every Python file compiles, `site/sw.js` is current, the pipeline matches the notebook, the
page loads nothing from other websites, no keys or tokens (and no `site/data` or `pipeline/cache` files) are in the
files or the commits being pushed, no `console.log`, `debugger` or `breakpoint()` is left in, every `tests/ui_*.py`
suite is in the `refresh.yml` browser-test list, and no merge-conflict markers remain. It lists every problem and exits
non-zero if there is one.

```bash
bash tools/install-hooks.sh   # once per clone: every git push runs the audit first and stops if it fails
bash tools/audit.sh           # run it by hand at any time
```

`checks.yml` runs the same audit on GitHub, so `git push --no-verify` skips it only on your computer.

## What is new compared with ArcGIS Dashboards

Map and page:
- On a computer, clicking a county or site never moves the map. On a phone, the map moves just enough to keep what you
  picked clear of the cards. The county is outlined in navy and the rest fades slightly. The pop-up's "Zoom to" button
  zooms when you ask it to.
- Pointing at a county says what the open map view shows there, with the dataset and its date: rain in a rain view,
  soil in the soil view. Streamgages, wells, reservoirs and reports show their name and status.
- Links keep the topic, map view, county and feature settings (for example `#topic=Streams&view=dcast&week=4`), and
  Back and Forward work.
- Keyboard: 1 to 5 pick a topic, Left and Right arrows step through map views, `/` searches for a county, streamgage or
  well, Esc closes a pop-up or window, then returns to statewide.
- The page works on tablets and phones, can be installed as an app from the browser menu ("Install app"), and opens
  offline with the last data it downloaded.
- The header menu has "Print this view" (one US Letter page, or Save as PDF), "Copy link to this view" and "Walk me
  through it" (a six-step tour).

A bottom chart for every dataset (Dec 31, 2026). Each map view has a chart made for its data, for Missouri and for each
county, and its title says the answer. The paragraph and the numbers in the cards are about the same dataset.

| Map view | Its key | The question its chart answers |
|---|---|---|
| Drought Monitor | `dm` | How has drought grown and shrunk in the past year? |
| Better or worse | `change` | When did counties get better or worse? |
| Soil moisture | `soil` | Which counties are driest for the date, and how dry? |
| Palmer index | `pdsi` | How long has this been building? |
| Evaporative demand | `eddi` | Is the air getting thirstier (an early sign of fast drought)? |
| How rare is this | `rare` | How does this compare with every month since 1895? |
| Plan indices | `plan` | Which index points to which phase, and which one sets the color? |
| Condition reports | `reports` | When did people report, and what did they see? |
| Rain, 30 days | `p30` | Is rain keeping up with normal? |
| Rain, 7 days | `r7` | On which days did it rain, and how long has it been dry? |
| Rain, 120 days | `d120` | How did the shortfall (or surplus) build? |
| Rain forecast | `qpf` | How much, on which day, and is it enough? |
| Streamflow | `flow` | Where does every river stand? |
| Drought forecast | `dcast` | When does low flow come, where, and when does it go? |
| Reservoirs | `res` | How full is each lake? |
| Well levels | `wlvl` | How far is each well from its usual level? |
| Well trends | `wtr` | Is groundwater turning around? |
| Precipitation and temperature outlooks | `c610p`, `c814p`, `c610t`, `c814t` | Which days, which way does it lean, and how sure is it? |
| Hazards outlook | `haz` | Which counties are in the drought risk area, and what is the drought there now? |

- **Map and chart are linked.** Where a bar or dot stands for a county, streamgage, well, lake or report, pointing at
  it lights that place up on the map, and pointing at the map marks it in the chart. A click on the bar or dot opens
  the place. On a touch screen the first tap points and the second opens.
- "Download CSV" in the Sources window gives the numbers of the chart on screen.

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
- **Better or worse:** in the Drought Monitor view, a map of the counties whose category changed since a week you pick.
- **County at a glance:** one county in six topics, each line a button that opens its map.
- **Compare:** in the Drought Monitor view, a swipe between today's map and a past week (1 or 2 years ago, past
  drought years, or any month since 2000).
- **NWS drought statements:** in the Drought Monitor, Plan indices and Hazards views, one line under the paragraph when
  a current statement covers the place.
- The Drought Monitor look-back shows any week of the last 12 months, or plays them in order. Drag along the chart.

## Folders

| Folder | What it holds |
|---|---|
| `pipeline/sections/` | The notebook's code, one file per notebook section (see the table in `pipeline/run.py`), plus the GitHub sections 9c, 9d and 10-11 |
| `pipeline/features/` | `f_*.py`: one file per feature added on GitHub. `g_*.py`: the paragraph, numbers, hover words and chart data of each group of views. Its README lists the helpers they use |
| `pipeline/tests/` | Checks that the code matches the notebook, that no feature file redefines a name that another file uses (`test_shared_names.py`), and checks on the data files (`test_dock_*.py`: the bottom charts' data) |
| `site/` | The web page; `site/data/` is written by the pipeline and never saved in the repository |
| `site/js/dock/` | The bottom chart of each map view but the Drought Monitor, whose chart is in `site/js/chart-panel.js`; its README says how to write one |
| `site/js/features/` | The page module of each feature; see its README for the hooks |
| `tests/ui_smoke.py`, `tests/ui_feature_*.py` | The browser tests of the whole page and of each feature |
| `tests/ui_dock.py` | The browser test of the bottom charts and of the hover box, for every view |
| `tests/dock_checks/` | One file per view with a chart in `site/js/dock/`: compares its chart's numbers with an independent calculation from the data files (run by `ui_dock.py`) |
| `tests/dock_lab.py` | Draws a bottom chart without the map, to look at it (see "See or change a bottom chart") |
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
