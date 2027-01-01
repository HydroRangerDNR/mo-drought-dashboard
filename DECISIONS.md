# Decisions (GitHub version)

The notebook's own decision log (Nov 25 to Dec 9, 2026) is the first cell of
`reference/Missouri_Drought_Dashboard_K.ipynb`. Its data and wording rules all still apply, because the pipeline runs
the same code. The decisions below are about moving the dashboard to GitHub. Format: date: decision, because reason.

* Dec 21 2026: the pipeline is the notebook's sections 1 to 9 copied word for word into `pipeline/sections/`, run in
  one shared namespace like "Run all", because Zack asked for the site to be "exactly the same" and copying is the only
  way every sentence, number and color stays identical. A test (`pipeline/tests/test_matches_notebook.py`) fails if a
  section drifts from its notebook cell except for the three edits it lists (cache folder, the user-agent line, and
  "The notebook refreshes" -> "The site refreshes" in the Sources window).
* Dec 21 2026: the hosted feature layer, web map and Dashboards item are replaced by JSON files with the same rows
  (`site/data/`, written by `s10_export.py`), because a static website reads files, not ArcGIS services. Shapes are
  GeoJSON in lon/lat. Rings are grouped into polygons and holes by the even-odd rule the notebook's own point tests
  use.
* Dec 21 2026: the chart keeps the notebook's chart rows and sums them the way Dashboards did (statewide = every row,
  including the statewide offset rows; a county = its own rows), because that is what the dashboard showed.
* Dec 21 2026: `site/data/` is built by every run and never saved in the repository, because it is about 6.5 MB a day
  and history of it is not needed. Last good downloads and slow look-up tables live in GitHub's cache
  (`pipeline/cache/`), as the notebook kept them in `/arcgis/home`.
* Dec 21 2026: new data files are written to `site/data.new` and swapped in only when all are written, because a
  half-written set would mix days (the notebook's "add, then delete" rule).
* Dec 21 2026: the run summary allows "None" only as the flash drought value's own table cell, because that is the
  notebook's wording ("None" = no signal); any other "None", NaN or null in the panel text is a FAIL.
* Dec 21 2026: the daily run is at 13:07 UTC (7:07 AM CST, 8:07 AM CDT), the notebook's 7 AM, on an odd minute because
  GitHub delays scheduled jobs at the top of the hour.
* Dec 21 2026: the repository is private and GitHub Pages is off until the repository variable `PUBLISH_PAGES` is
  `true`, because Zack asked to "make the website private for now". GitHub Pages sites are public even when the
  repository is private (private Pages needs GitHub Enterprise Cloud), so publishing stays off.
* Dec 21 2026: the map uses the same Esri tiles as the ArcGIS web map (Light Gray Canvas base and reference, Esri Hydro
  Reference Overlay, World Transportation), with Esri's attribution, because the look must match. They need no key and
  allow use from other websites (CORS checked Dec 21).
* Dec 21 2026: MapLibre GL JS and Chart.js are vendored in `site/vendor/` (no CDN at run time), because government
  networks often filter CDNs and a pinned copy cannot change under the site.
* Dec 21 2026: the font is Avenir Next where installed, else Nunito Sans (self-hosted, SIL Open Font License), because
  Avenir Next is licensed to Esri and cannot be served from this site.
* Dec 21 2026: improvements Dashboards could not do were added without changing the desktop layout (fly to the county
  and fade the rest, re-click to return, hover names, shareable links, keyboard keys, fuller county search, 12-month
  Drought Monitor playback, use my location, CSV download, phone layout), because Zack asked to "do cool things also"
  and make it smooth.
* Dec 21 2026: the daily run opens the page in a real browser and clicks through it (`tests/ui_smoke.py`), and an
  independent checker tested the site against the Dec 9 screenshots of the ArcGIS dashboard before release, because
  the site must "work on the first try".
* Dec 21 2026: the USGS key is the repository secret `USGS_API_KEY`, never a file; `checks.yml` fails if the key's
  value appears in any file, and the reference notebook copy has the key removed.
* Dec 22 2026: the site was made public (repository public, GitHub Pages on, `PUBLISH_PAGES` = `true`), because Zack
  asked to "make it public again" to check it out.
* Dec 22 2026: clicking a county no longer moves the map (no fly or zoom); the map stays where the user left it and the
  selection is shown by the cyan highlight and a light fade outside the county, because Zack did not like "how it snaps
  the frame to center the county". The pop-up's own "Zoom to" button still zooms.
* Dec 22 2026: the streamgage and well pop-ups show every hydrograph ("I want to see all hydrographs in the pop up box"):
  the last 7 days of 15-minute flow and gage height and the NWS river forecast with flood stages, loaded live in the
  browser (USGS Water Data API and NWS National Water Prediction Service, both open to browsers with no key), and a year
  of daily values against the normal range for each date, built daily by section 9c (`s09c_hydrographs.py`). The
  year-long charts are built in the daily job, not live, because the USGS API limits keyless requests per network
  address and a whole office can share one address.
* Dec 22 2026: section 9c reuses the notebook's own downloads and caches (USGS day-of-year flow percentiles; the 10 years
  of well levels) and the notebook's normal-range rules (10 or more years for a gage; 5 or more years within 7 days of
  the date for a well), so the hydrographs agree with the percentiles and "feet above or below normal" in the panels.
* Dec 22 2026: bug fix in the notebook's Palmer download (section 3, listed in the parity test): NOAA's Climate at a
  Glance answers 404 for a year range that ends in a year with no data yet, so every January until early February all
  115 county requests failed and the dashboard kept November's values. The download now falls back to the two years
  before. The same bug is in the ArcGIS notebook. (Found by the "How rare is this" feature agent; checked by
  simulating Jan 15, 2027.)
* Dec 22 2026: features added after design K live in `pipeline/features/` and use only the hooks in section 9d
  (`s09d_extensions.py`): new map views (polygons, points or county colors), rail panels, legends, Sources rows, files,
  charts (large ones in their own files, loaded only when their view opens), agency names for outage messages, and
  lines under the takeaway. The notebook-derived sections stay word for word.
* Dec 22 2026: River DroughtCast (Zack: "Droughtcast yes"): the Streams view "Drought forecast" (week slider 1 to 13) and
  a forecast card in the streamgage pop-ups use the files USGS's own River DroughtCast page reads (its map values and
  each gage's 90% range), built by the daily job, which shows the forecast USGS issued the day before (USGS publishes
  about noon Central). Categories are USGS's (flow below the 20th, 10th or 5th percentile for the date: moderate,
  severe, extreme streamflow drought) in the design K browns of the soil moisture view. All 58 Missouri forecast
  gages are shown, including highly regulated and non-perennial ones, as USGS's own map does. A forecast is shown as a
  category, never as a percentile number, because USGS trained its model on low flows only. No accuracy note was added.
* Dec 22 2026: the Drought Monitor view gets a Compare swipe (a past week on the left of a divider, this week on the
  right), because Zack said "swipe map yes". The past weeks are the Drought Monitor's weekly GeoJSON archive, clipped
  with the notebook's own clip_ring and simplify (the result for this week matches views/dm.geojson exactly), and
  only the weeks the picker offers are kept (1 and 2 years ago, the worst week of each year with 25% or more of
  Missouri in severe drought or worse, the first map of each month; 337 weeks, 2.8 MB). The archive does not
  change, so each week is cached for good. A run starts no new download after 8 minutes and the next runs fill in
  the rest, because the first run needs about 3.3 GB from one university server. The current year's worst week
  joins once the year has ended.
* Dec 22 2026: NWS drought statements show as one line under the takeaway ("NWS St. Louis drought statement,
  Dec 4 ›") for the counties of an office with a current statement, because Zack asked where they could go
  "without being clunky". The list comes from Drought.gov, not the NWS text notices, because Springfield and
  Paducah post statement PDFs without a text notice (checked Dec 22, 2026). A statement is current for 35 days
  (NWS Instruction 10-1201: updates at least monthly, expiration at most 35 days after issue) and covers its
  office's whole Missouri area, as every statement since Apr 2024 listed.
* Dec 23 2026 (v2): on phones (maps under 600 px wide) and when no side of the map has room, the pop-up opens as a
  bottom sheet, and if the tapped place would sit under it the map pans up just enough to keep it clear. This is the
  one exception to "a click never moves the map", because otherwise the sheet would hide what was tapped (Zack's
  rule that pop-ups never cover the clicked thing); it is a short upward pan, never a zoom, and instant with reduced
  motion.
* Dec 23 2026 (v2): views with long numbers (Plan indices, Reservoirs) give the numbers panel the chart's space
  (`rail = "tall"`), and any rail panel that still overflows shows a scrollbar, a fade and a keyboard stop; rail text
  wraps rather than running past the rail's width (checked for all 21 views at 1280 and 390 px).
* Dec 23 2026 (v2): GitHub runs the data build, then the whole-page browser test and one browser test per feature on
  separate computers at the same time; the site is published only from the main branch and only when all of them
  pass. Test runs on other branches never publish.
* Dec 23 2026 (v2): the plan scorecard's Crop Moisture Index row reads "Not available: NOAA discontinued the weekly
  Crop Moisture Index; a replacement is in progress", as CPC's drought monitoring page states ("DISCONTINUED -
  replacement product in progress", checked Dec 23, 2026). It fills in by itself if values return.
* Dec 30 2026: the page uses layout "1A floating cards" (mockup v4, approved by Zack): the map runs edge to edge; a
  thin white top bar holds the title, "Data refreshed", search and the topic tabs; one centered row of map view
  buttons; a story card on the left (headline, takeaway, legend), a data card on the right (the view's numbers) and the
  chart dock at the bottom float over the map. The opening map fits Missouri into the area the cards leave open. On a
  phone the cards stack over the map, the numbers open from a "Numbers" button, and the map pop-up is still the bottom
  sheet. The font is Figtree (self-hosted, SIL Open Font License), the mockup's font; Nunito Sans stays as the
  fallback. Feature modules mount into the slots #story-actions, #data-extra, #dock-modes, #topbar-actions, because
  the owner asked to "run the changes onto the site".
* Dec 31 2026: every map view, and Better or worse, has a bottom chart made for its own data (`site/js/dock/`),
  because Zack said of the old one: "It's just the same blue bars ... it's not personalized to every dataset". This
  replaces the Dec 21 entry on the chart rows for every view but the Drought Monitor, whose chart is also the
  look-back's slider. A chart that cannot be drawn says so in a sentence; another dataset's chart never takes its
  place.
* Dec 31 2026: the paragraph, numbers, hover box, "About this map", CSV download and printed chart of a view are about
  its own dataset only, because Zack said "Nothing should exist that does not serve a purpose when I'm looking at some
  dataset". So the Drought Monitor's paragraph and its four then-and-now numbers show only in its own view, County at
  a glance is folded everywhere else, and How rare is this no longer counts Drought Monitor weeks. The NWS drought
  statement line (Dec 22) now shows only in the Drought Monitor, Plan indices and Hazards views.
* Dec 31 2026: the chart dock shows on Plan indices and Reservoirs too, because both now have a chart of their own.
  This replaces the Dec 23 entry that gave its space to the numbers; a long numbers card scrolls.
* Dec 31 2026: Plan indices says first that its phase is this dashboard's judgment, not a State declaration: the "How
  does this work?" window opens with what the plan says, why the middle phase is used, what the highest or lowest
  would give, and what a missing streamgage can do. The reason is that the plan gives trigger values for each index
  and says they are "generally intended to be used in concert with each other", but gives no formula. Phase 0 is
  labeled "no drought" in the chart, because the plan says it "represents the lack of drought conditions".
* Dec 31 2026: the Plan indices card for Missouri names the counties at the highest phases and shows no statewide
  index values, because the chart now has the count of every phase and the map goes by county; NOAA's statewide SPI
  and Palmer files are no longer downloaded for it. The Crop Moisture Index row now reads "Not available: NOAA stopped
  publishing it" (shorter than the Dec 23 wording), and QuickDRI has no row.
* Dec 31 2026: the rain charts use the National Weather Service's daily files, not PRISM, because the map and the
  cards show NWS rain and the daily files add up to the same 7-, 30- and 120-day numbers (`test_dock_rain.py`).
  PRISM's weekly history, which no view draws now, can be more than 50 percentage points off the map in a county. A
  rain day is named after the day it starts (6 AM to 6 AM Central standard time), because most of its hours fall on
  that date.
* Dec 31 2026: the four CPC outlooks and the hazards outlook are read from NOAA's exact shapes, not from its map
  pictures as in the notebook, because the picture reader took the outlines for another class: it lost cells along the
  edge of the risk area and drew a line of "near normal" between two wetter areas. If the shapes cannot be downloaded,
  the notebook's reading stays. The hazards area is now called "Drought risk area (D2 or worse)", because that is the
  rule forecasters draw it by; it does not say that drought will spread.
* Dec 31 2026: bug fix in the notebook's streamflow statistics (section 5, listed in the parity test): all statistics
  are asked for, because the USGS service leaves the 90th percentile blank when it is asked for by name. Flows above
  the 75th percentile were ranked without it, and on Dec 31 data 7 of 226 streamgages changed class. The 10th-90th
  percentile band of the year-long hydrographs was missing for the same reason. The ArcGIS notebook has the same bug.
* Dec 31 2026: the Drought forecast gives its categories as "lowest 5%", "lowest 10%" and "lowest 20%" for the date,
  not as percentiles, because few readers know what a percentile is. The breaks are the same as in the Dec 22 entry.
  The forecasts now come from the USGS file of each streamgage, which is not rounded, because the map's file turned
  19.97 (moderate drought) into 20 (no drought).
* Dec 31 2026: a lake counts for every county its water lies in, not only the county of its dam, because the dam can
  be in the next county (Table Rock Lake is mostly in Stone County, its dam is in Taney County).
* Dec 31 2026: a feature file may not define a name that another pipeline file already defines
  (`pipeline/tests/test_shared_names.py`), because all files run in one shared namespace, where a second definition
  changes the functions of the first file without an error. The test lists the few names replaced on purpose; names
  that start with `_` are for passing values and may repeat.
* Dec 31 2026: on a desktop a click never moves the map (Dec 22 entry, unchanged). On a phone, a picked county that
  the cards now cover is moved just clear of them, in one short pan without a zoom, because otherwise the reader
  cannot see what was picked. This is a second exception beside the Dec 23 one for the pop-up sheet.
* Dec 31 2026: on a touch screen, the first tap on a chart's bar or dot shows its tooltip and lights its place on the
  map, and a second tap there opens it, because a finger cannot point first and a county's column can be 3 px wide. A
  mouse click still opens it at once.
* Dec 31 2026: the Drought Monitor card counts "better" and "worse" counties as Better or worse does (a county moved
  when its category did), because the notebook's finer score gave 80 better where the other view said 72 for the same
  four weeks, which reads as a mistake. The page rewrites that one row; the notebook's code is unchanged.
* Jan 1 2027: no download can hold up the daily run: no request starts later than 75 minutes into it, and a whole answer may
  take at most four times its timeout (`s01b_time_limits.py`), because GitHub stops the job after 120 minutes and a drill
  showed one hanging NOAA server alone could take 123. A source that meets a limit keeps its last good values.
* Jan 1 2027: the pop-ups' live river readings stop waiting after 20 seconds and say so, because a slow USGS service left the
  card turning forever, and stopped a publish at 1 AM.
* Jan 1 2027: when the first part of the rain forecast by day starts later than the 7-day total, the chart shows the total
  alone, because the weather service renews its parts one by one and the days cannot be told apart then.
