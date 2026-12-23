# Data files (site/data/)

Written every morning by the data pipeline (`pipeline/run.py`); never edit them by hand. `29000` is the statewide
place; every other key is a county FIPS code. All shapes are GeoJSON in longitude and latitude.

| File | What it holds | Notebook source |
|---|---|---|
| `meta.json` | Title, "Data refreshed" line, topics, map view buttons, fixed page text, Sources window HTML and the status of every source | sections 9 and 12 |
| `places.json` | Per place: headline HTML and colors, takeaway HTML (with the 12/8/4-weeks strip) | "Place summary" table |
| `panels.json` | Per place and map view: the numbers HTML, the line above the chart and the note under it | "View panels" table |
| `legend.json` | Per map view: the legend row HTML under the map | "Legend" table |
| `chart.json` | Per chart topic: weeks, series and colors, and per place the weekly values (statewide = the sum of every chart row, a county = its own rows, as Dashboards summed them) | "Chart rows" table |
| `dm_weekly.json` | 52 weeks of each county's worst Drought Monitor category and the statewide share in drought (for the playback) | Drought Monitor statistics |
| `counties.geojson` | County shapes with the pop-up fields (Drought Monitor category, color, date) | "Counties" layer |
| `outline.geojson` | Missouri outline | web map outline |
| `gages.geojson`, `wells.geojson` | Streamgages and wells with their pop-up lines and classes | "Streamgages" and "Wells" layers |
| `views/<key>.geojson` | The shapes of each polygon map view, with class, label and color | "Map views" layer |
| `hydro/<site_no>.json` | Per streamgage: a year of daily mean flow (`daily.values`, one per day from `daily.start`) with the 10th, 25th, 50th, 75th and 90th percentiles for each date (`p10`..`p90`, null when the gage has under 10 years), and `nws` (forecast point id, name and flood stages) when the gage is an NWS forecast point. Per well: a year of daily depth below land surface with the 25th-75th percentile and median of the same dates in the past 10 years, and `longterm`, the weekly mean depth for every year on file | GitHub version only (section 9c) |
| `views/dcast.geojson`, `dcast/sites.json` | USGS River DroughtCast for the Missouri streamgages it forecasts. The view's points carry each week's forecast percentile and category (`pd_w1`..`pd_w13`, `cls_w1`..`cls_w13`: `extreme`, `severe`, `moderate`, `none` or null); `sites.json` has the issue date, the 13 week dates and, per streamgage, the observed category, the 13 forecasts with their 90% range (`lo`, `hi`) and the words of the pop-up card (`week_lines`) | GitHub version only (feature `f_droughtcast.py`) |
| `views/res.geojson` | Reservoirs view (Streams tab): one diamond per lake, colored by its pool level compared with its normal pool, with its hover line, pop-up lines and link | GitHub version only (feature `f_reservoirs.py`) |
| `reservoirs/<id>.json` | Per lake: 13 months of daily pool elevation (`daily.pool`, the last reading of each Central day from `daily.start`), the normal pool for each day (`daily.normal_pool`, seasonal at some lakes; empty where the lake is not `compared`), the top of the flood control pool (`flood_pool`), daily storage, the storage of the full conservation pool, and the percent of the conservation pool full and of the flood pool in use (`conservation_percent`, `flood_percent`) when the Corps reports storage, and today's numbers (`latest`) | GitHub version only (feature `f_reservoirs.py`) |
| `reservoirs/mo_river_system.json` | The six Missouri River mainstem dams together: 13 months of daily storage (million acre-feet) and the Corps' storage zones | GitHub version only (feature `f_reservoirs.py`) |
| `compare/index.json` | The past Drought Monitor weeks the Compare picker offers: `now` (this week's map date) and `groups` ("Recent", "Worst week of each drought year", "Pick a month"), each with `weeks` [{`date`, `label`, `note`, `file`}] | GitHub version only (`pipeline/features/f_compare.py`) |
| `compare/<date>.geojson` | One past week's Drought Monitor areas near Missouri, with the same fields and colors as `views/dm.geojson` (`cls`, `label`, `color`) | GitHub version only (`pipeline/features/f_compare.py`) |
| `views/plan.json` | Plan indices view (Drought tab): `classes` (the five phases of the 2023 Missouri Drought Mitigation and Response Plan), `fips` (the phase the county's primary indices point to: the middle of those with a value, ties lower) and `hover` (one tooltip line per county) | GitHub version only (feature `f_scorecard.py`) |
| `views/rare.json`, `charts/rare_palmer.json` | How rare is this (Drought tab): `classes`, `fips` (rank class of the latest month's Palmer index among the same month since 1895) and `hover`; the chart file holds monthly Palmer values since 1895 for every place and the shaded spells when Missouri stayed at -3 or lower for 3 or more months, loaded only when the view opens | GitHub version only (feature `f_rare.py`) |
| `views/reports.geojson` | Condition reports (Drought tab): CMOR and CoCoRaHS reports from the last 60 days, newest first, with date, condition, impacts and the observer's description (no names or contact details; places rounded to about 1 km) | GitHub version only (feature `f_reports.py`) |
| `rail_lines.json` | Lines under the takeaway per place (`29000` = statewide), today the NWS drought statement links; `{}` when there are none | GitHub version only (feature `f_nws_statements.py`) |

The streamgages in `gages.geojson` also carry `nws_lid`, the NWS forecast point id (or null). The pop-up loads the last
7 days of 15-minute flow and gage height from the USGS Water Data API, and the NWS forecast from the National Water
Prediction Service, live in the browser.
