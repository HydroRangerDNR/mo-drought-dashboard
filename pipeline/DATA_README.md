# Data files (site/data/)

Written every morning by the data pipeline (`pipeline/run.py`); never edit them by hand. `29000` is the statewide
place; every other key is a county FIPS code. All shapes are GeoJSON in longitude and latitude.

| File | What it holds | Notebook source |
|---|---|---|
| `meta.json` | Title, "Data refreshed" line, topics, map view buttons, fixed page text, Sources window HTML and the status of every source, the map classes of each view (`view_classes`, used by the charts) and the list of chart files for offline use (`dock_files`) | sections 9 and 12 |
| `places.json` | Per place: the Drought Monitor headline HTML and colors, and the paragraph HTML of the Drought Monitor view (with the 12/8/4-weeks strip) | "Place summary" table |
| `panels.json` | Per place and map view: the numbers HTML (`nums_html`), the view's own paragraph (`take_html`, every view but the Drought Monitor), and the line above the chart and its note, which the page shows in the Drought Monitor view only | "View panels" table; paragraphs and most numbers from `pipeline/features/` |
| `hover.json` | What the map's hover box says about a county, per map view except the Drought Monitor: `what` (the dataset and its date) and `fips` (one to three lines per county). The page adds the map class under the pointer | GitHub version only (section 9d, `tailor_view`) |
| `legend.json` | Per map view: the legend HTML in the story card | "Legend" table |
| `chart.json` | Per chart topic: weeks, series and colors, and per place the weekly values (statewide = the sum of every chart row, a county = its own rows, as Dashboards summed them). The page draws only `Drought`, the Drought Monitor's chart, and reads the forecast weeks of `dcast` for the headline; the other views' charts read `dock/` | "Chart rows" table; `dcast` from `f_droughtcast.py` |
| `dm_weekly.json` | 52 weeks of each county's worst Drought Monitor category (-1 = no drought, null = no value) and the statewide share in drought, for the look-back, Better or worse and its chart, and the Drought Monitor card | Drought Monitor statistics |
| `counties.geojson` | County shapes with the pop-up fields (Drought Monitor category, color, date) | "Counties" layer |
| `outline.geojson` | Missouri outline | web map outline |
| `gages.geojson`, `wells.geojson` | Streamgages and wells with their pop-up lines and classes | "Streamgages" and "Wells" layers |
| `views/<key>.geojson` | The shapes of each polygon map view, with class, label and color. The outlooks (`c610p`, `c814p`, `c610t`, `c814t`, `haz`) are read from NOAA's exact shapes when that download works, else from its pictures as in the notebook | "Map views" layer; outlooks `g_outlook.py` |
| `hydro/<site_no>.json` | Per streamgage: a year of daily mean flow (`daily.values`, one per day from `daily.start`) with the 10th, 25th, 50th, 75th and 90th percentiles for each date (`p10`..`p90`, null when the gage has under 10 years), and `nws` (forecast point id, name and flood stages) when the gage is an NWS forecast point. Per well: a year of daily depth below land surface with the 25th-75th percentile and median of the same dates in the past 10 years, and `longterm`, the weekly mean depth for every year on file | GitHub version only (section 9c) |
| `views/dcast.geojson`, `dcast/sites.json` | USGS River DroughtCast for the Missouri streamgages it forecasts. The view's points carry each week's forecast percentile (not rounded to a whole number) and category (`pd_w1`..`pd_w13`, `cls_w1`..`cls_w13`: `extreme`, `severe`, `moderate`, `none` or null); `sites.json` has the issue date, the 13 week dates and, per streamgage, its county (`fips`), the observed percentile and category, the 13 forecasts with their 90% range (`lo`, `hi`) and the words of the pop-up card (`week_lines`) | GitHub version only (feature `f_droughtcast.py`) |
| `views/res.geojson` | Reservoirs view (Streams tab): one diamond per lake, colored by its pool level compared with its normal pool, with its hover line, pop-up lines and link | GitHub version only (feature `f_reservoirs.py`) |
| `reservoirs/<id>.json` | Per lake: 13 months of daily pool elevation (`daily.pool`, the last reading of each Central day from `daily.start`), the normal pool for each day (`daily.normal_pool`, seasonal at some lakes; empty where the lake is not `compared`), the top of the flood control pool (`flood_pool`), daily storage, the storage of the full conservation pool, and the percent of the conservation pool full and of the flood pool in use (`conservation_percent`, `flood_percent`) when the Corps reports storage, and today's numbers (`latest`) | GitHub version only (feature `f_reservoirs.py`) |
| `reservoirs/mo_river_system.json` | The six Missouri River mainstem dams together: 13 months of daily storage (million acre-feet) and the Corps' storage zones | GitHub version only (feature `f_reservoirs.py`) |
| `compare/index.json` | The past Drought Monitor weeks the Compare picker offers: `now` (this week's map date) and `groups` ("Recent", "Worst week of each drought year", "Pick a month"), each with `weeks` [{`date`, `label`, `note`, `file`}] | GitHub version only (`pipeline/features/f_compare.py`) |
| `compare/<date>.geojson` | One past week's Drought Monitor areas near Missouri, with the same fields and colors as `views/dm.geojson` (`cls`, `label`, `color`) | GitHub version only (`pipeline/features/f_compare.py`) |
| `views/plan.json` | Plan indices view (Drought tab): `classes` (the five phases of the 2023 Missouri Drought Mitigation and Response Plan), `fips` (the phase the county's primary indices point to: the middle of those with a value, the lower one when two are in the middle) and `hover` (one line per county, read by the headline and the tour) | GitHub version only (feature `f_scorecard.py`) |
| `views/rare.json`, `charts/rare_palmer.json` | How rare is this (Drought tab): `classes`, `fips` (rank class of the latest month's Palmer index among the same month since 1895) and `hover` (each county's rank in words); the chart file holds monthly Palmer values since 1895 for every place and the shaded spells when Missouri stayed at -3 or lower for 3 or more months, for the bottom chart and the history of one month | GitHub version only (feature `f_rare.py`) |
| `views/reports.geojson` | Condition reports (Drought tab): CMOR and CoCoRaHS reports from the last 60 days, newest first, with date, condition, impacts and the observer's description (no names or contact details; places rounded to about 1 km) | GitHub version only (feature `f_reports.py`) |
| `rail_lines.json` | Lines under the paragraph per place (`29000` = statewide), today the NWS drought statement links, shown in the Drought Monitor, Plan indices and Hazards views; `{}` when there are none | GitHub version only (feature `f_nws_statements.py`) |

The streamgages in `gages.geojson` also carry `nws_lid`, the NWS forecast point id (or null). The pop-up loads the last
7 days of 15-minute flow and gage height from the USGS Water Data API, and the NWS forecast from the National Water
Prediction Service, live in the browser.

## Data of the bottom charts (`dock/`)

The files the chart modules in `site/js/dock/` read (each module's `files` line names its own), one per county where the
county's chart needs a year of daily values. All are GitHub version only. Where a file has a value for Missouri, `29000`
is the average of the counties unless the row says otherwise.

| File | What it holds | Written by |
|---|---|---|
| `dock/soil.json` | The map's date and the 115 counties in the order of the chart: the share of each in its driest 10% for the date (`percent`, `driest10`), its `rank`, how many others tie with it, and its share in each map class (`shares`) | `g_soil.py` |
| `dock/eddi.json` | Evaporative demand over eight lengths of time (`windows`, past 12 months to past week) that all end on `date`: per place, the years in 100 that were less thirsty (`pct`; Missouri's is that of the counties' average index) and whether the past week is up, down or steady against the past 4 weeks (`turn`) | `g_soil.py` |
| `dock/pdsi.json` | 120 months of the Palmer index per place, from `first` to `month`; the runs of months on one side of normal (`spells`, pairs of positions in `values`; below 0 = it began before `first`) and the one going on `now` | `g_palmer.py` |
| `dock/rare.json` | Per place (Missouri = NOAA's statewide index): the latest Palmer value, the named `droughts` since 1895, the `spells` that got as far as now, and the years of record per such spell (`every`). The monthly values are in `charts/rare_palmer.json` | `g_palmer.py` |
| `dock/plan.json` | Plan indices chart and its "How does this work?" window: `phases` (color, text color, name), `indices` (names, what each measures, and the trigger values of Table E1 as text), `counties` (per county, one row per index: phase, value, words and period, or `why` it is skipped) and `statewide` (counties per phase for each index and under the highest, middle and lowest rule; `apart`: counties with indices two or more phases apart; `lower_of_two`: counties where the lower of two middle phases is used; `without_flow`: the counties per phase, and how many would come out higher, if no county had a streamflow value) | `g_plan.py` |
| `dock/reports.json` | First and last day of the 60-day period and each county's neighbors. The reports are in `views/reports.geojson` | `g_reports.py` |
| `dock/p30.json` | Rain of the 30 days before each of 52 weekly dates, percent of normal, per place, and the number of counties below 90% (`dry`) | `g_rain.py` |
| `dock/r7.json` | 30 days of daily rain (inches) per place; per day, the counties with any rain, those with 0.25 in or more, and the wettest county (`spread`); per place, the last day with 0.25 in or more and whether every day since is known (`good`) | `g_rain.py` |
| `dock/d120.json` | 120 days of daily rain and normal rain (inches) per place, and the gap from normal on the cards (`cards`) | `g_rain.py` |
| `dock/qpf.json` | The last 7 days of rain; the forecast by part (days 1, 2, 3, 4-5 and 6-7) as `[low, high, middle]` per place; and for the whole `week` the range, the normal amount, whether the forecast is more, less or about normal, and the wettest part | `g_rain.py` |
| `dock/flow.json` | Every streamgage: rank for the date (`pctl`, null = not ranked), latest flow, usual flow (the median for the date) and the lowest and highest percentile USGS gives (`known`) | `g_flow.py` |
| `dock/flow/<fips>.json` | One county: its streamgages, the year of daily flow of its lowest one (`featured`, `year`, from `hydro/`), or the nearest streamgages with their miles when it has none | `g_flow.py` |
| `dock/dcast.json` | The forecast streamgages of the north, center and south of the state, driest forecast first; per place, the chart's title, its part of the state and the streamgage its own chart shows. The forecasts are in `dcast/sites.json` | `g_dcast.py` |
| `dock/res.json` | The lakes, lowest first (level, normal pool, feet from normal, percent full, flood storage in use, storage), the six Missouri River dams together (`system`), 13 months of daily levels (`days`), and per county its own lakes or the nearest ones with the miles to the first (`counties`) | `g_res.py` |
| `dock/wlvl.json` | Every ranked well from farthest below its usual level for the date to farthest above (`ft`, with its map class), the middle well's feet, and how many wells are not ranked | `g_wells.py` |
| `dock/wtr.json` | For each week of about the past 11 months: how many wells were rising, steady and falling over the 30 days before, and the percent usually rising on that date (`usual_rising`) | `g_wells.py` |
| `dock/wells/<fips>.json` | One county: how many wells it has and its featured well, with a year of daily depths, the normal range for each date and its last three 30-day steps; or the nearest well | `g_wells.py` |
| `dock/outlook.json` | The four Climate Prediction Center outlooks: their days, each chance found in Missouri (`steps`), the step of each county and of most counties, and the normal rain or temperature for those days | `g_outlook.py` |
| `dock/haz.json` | The days of the hazards outlook and, per county, whether the drought risk area reaches it, the percent of the county in it, and its Drought Monitor category now (-1 = none) | `g_outlook.py` |

Rain days run from 6 AM to 6 AM Central standard time and are named after the day they start.
