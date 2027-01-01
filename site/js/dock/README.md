# The bottom chart of each map view

Every map view has a chart in the bottom dock made for its data. One module per view in this folder draws it; `index.js`
says which module belongs to which view. A chart answers one question about its dataset that the map and the cards do not
already answer, in a form that suits the data, and its title says the answer. No two views get the same chart of the
same shape by default, and a chart that says nothing for a place says so in a sentence instead of drawing an empty plot.

(The Drought Monitor, `dm`, is the exception: `js/chart-panel.js` draws it from `data/chart.json`, because its chart is
also the look-back's slider.)

A new map view needs a module here. Without one its dock has no chart, only the sentence "No history to chart for this
place and topic."

## A module

```js
// What question the chart answers, why this form, and where the values come from.
import { chartConfig, timeScale, refLine } from './tools.js';

// Files under data/ the chart reads: a list, or a function (place) => list when they depend on the place.
export const files = ['dock/soil.json'];

// data: one entry per file, null when it could not be loaded. Never throws for a place with little data.
export function build(place, [soil]) {
  return { title, note, key, summary, table, config, placeOf, elementsOf };   // or { title, empty: 'A sentence.' }
}
```

`place`: `view`, `fips` (`'29000'` statewide), `statewide`, `name` ("Missouri", "Callaway County"), `county` (its
properties from `counties.geojson`, or null statewide), `counties` (Map of fips to those properties; only `fips`, `county`
and `county_name` when that file could not be loaded), `meta` (`meta.json`; the map's
own class colors are `meta.view_classes[view]`, `[[color, label], ...]`, and `meta.site_classes`, `meta.trend_classes`),
`phone` (true at 900 px and less), `print` (true when drawn for the printed page: no pointing, black-and-white safe),
`width` and `height` of the chart in px (about 1390 x 135 on a desktop, 360 x 104 on a phone).

| Part of the answer | What it is |
|---|---|
| `title` | One plain sentence with the finding for this place, about 70 characters or fewer: "Callaway County was drier than normal in 24 of the last 52 weeks" |
| `note` | Optional: how to read the chart, a source or date, about 90 characters or fewer (left out on narrow screens, so nothing essential) |
| `key` | Optional color key: `[{ color, text, mark }]`, `mark` `'box'` (default), `'dot'`, `'line'`, `'dash'` or `'band'` |
| `summary` | One or two sentences for screen readers: what is drawn, the range, the lowest, highest and latest values |
| `table` | `{ columns, rows }`: every number drawn, for the CSV download in the Sources window |
| `config` | A Chart.js config, made with `chartConfig` of `tools.js` |
| `placeOf(element)` | Optional: the place on the map a bar or dot stands for: `{ fips }`, `{ gage: site_no }`, `{ well: site_no }` or `{ point: id }`. `element` is `{ datasetIndex, index }`. Pointing at it then lights it up on the map; a click does what a click on the map would |
| `elementsOf(place)` | Optional, the other way round: the `[{ datasetIndex, index }]` that stand for a place the pointer is on in the map |

`width` and `height` are the chart's exact room, measured after its title and key are up, so `build()` may be called
twice. For the printed page `print` is true, `phone` is false and the room is 739 x 180; leave words about clicking out of
`note` then. On a phone the note shows only when there is no `key`, so a chart whose marks need explaining there says it in
its key. On a touch screen the first tap on a bar with `placeOf` shows its tooltip and lights the place up; a second tap
within 24 px opens it. A `build()` that throws or returns nothing shows "The chart could not be drawn", never another chart.

Rules: the numbers must agree with the cards and the map (say so in `note` when a source differs); colors are the map's own
classes; wording is plain American English with no em dashes; text drawn on a color passes WCAG AA contrast; color is never
the only sign (position, a label or the tooltip says the same); no animation. `tools.js` has the shared scale, bands,
reference lines, pins and words.

## Looking at a chart

`python3 tests/dock_lab.py --views soil --places 29000,29027 --sizes desktop,phone --hover 0.4 --out /tmp/lab` draws it
without the map in about a second. `tests/ui_dock.py` builds every view's chart for every county and checks the parts
above; a view's own checks (its numbers against an independent calculation) go in `tests/dock_checks/<view>.py`.
