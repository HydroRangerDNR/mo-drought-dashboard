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
