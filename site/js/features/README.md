# Feature modules

A feature module adds one feature to the page (a map button, a menu item, cards in the map pop-ups, or a map view
of its own) without changing any other file of the page. To add one:

1. Put the module in this folder, for example `reservoirs.js`.
2. Add its name, without `.js`, to the list in `index.js`: `'reservoirs',`

That is all. The page loads each module after it has started. A module that fails to load, or throws in a hook, is
skipped with a warning in the browser console; the rest of the page and the other modules keep working.

Same rules as the rest of the site: plain JavaScript modules (no build step), comments that say why, American
English, no em dashes, relative URLs only, and only the libraries in `site/vendor/` (Chart.js is `window.Chart`).
A new web address the module calls must be added to the Content-Security-Policy in `site/index.html`.

## Hooks

A module exports any of these functions. All are optional.

| Hook | When it runs | Returns |
|---|---|---|
| `setup(ctx)` | once, after the page and map are ready (may be `async`) | nothing |
| `onView(viewKey, ctx)` | when one of the module's map views is shown or hidden; `ctx.active` is `true` when shown | nothing |
| `popupCards(feature, ctx)` | each time a streamgage, well or point pop-up page opens (may be `async`) | an array of card descriptions, or `[]` |
| `menuItems(ctx)` | each time the header menu opens | an array of `{ label, onSelect() }` |
| `mapControls(ctx)` | once, right after `setup` | an array of `{ icon, label, onClick(event) }` |

"The module's map views" are the views whose `meta.view_info[key].module` is the module's name. The page draws
those views itself (kinds `polygons`, `points`, `counties`); `onView` is for anything extra the module shows with
them.

### `popupCards(feature, ctx)`

`feature` is `{ kind, view, properties, lngLat }`:

- `kind`: `'gage'`, `'well'` or `'point'` (a point of a "points" map view)
- `view`: the map view key (for a point, the points view it belongs to)
- `properties`: the feature's properties as in its data file (`site_no`, `site_name`, ... for sites; `id`, `name`,
  `lines`, ... for points)
- `lngLat`: `[longitude, latitude]`

Return `[]` when the module has nothing for this feature. Each card description is:

```js
{
  title: 'Lake level, last 30 days',
  subtitle: 'Feet above sea level',              // optional, the gray line under the title
  key: [{ mark: 'line', color: '#1F5FA8', text: 'Level' }],  // optional; mark: 'line', 'dash' or 'band'
  notes: ['Provisional data.'],                   // optional lines under the chart
  label: 'Lake level for the last 30 days.',      // optional, the chart's description for screen readers
  // One of these four:
  chart: async () => config,      // a Chart.js config, or a function (may be async) that returns one, or returns a
                                  // sentence to show instead, such as 'No readings for this lake yet.'
  render: async () => element,    // an element to show in place of a chart (a table, a list, ...)
  message: 'Text only.',          // a sentence in place of a chart
}
```

The cards look like the hydrograph cards. `chart` and `render` run only when the card is scrolled into view, so a
module can fetch its data there and the pop-up stays fast. If they throw, the card says "This chart could not be
drawn right now. Try again later."

On a point of the module's own view, the pop-up is made wide for the cards. On a streamgage or well, the cards go
under the hydrographs.

## `ctx`

Each module gets its own `ctx`, the same object in every hook:

| Part | What it is |
|---|---|
| `ctx.name` | the module's name |
| `ctx.map` | the MapLibre map (`null` when the map could not be drawn) |
| `ctx.meta` | `data/meta.json` |
| `ctx.reducedMotion` | `true` when the reader asked for less motion (skip animations) |
| `ctx.active` | in `onView`: `true` while the module's view is shown |
| `ctx.state.topic`, `.view`, `.county` | the page state now; `county` is a FIPS code, or `ctx.state.statewideCode` (`'29000'`) for statewide |
| `ctx.state.statewide` | `true` when no county is selected |
| `ctx.state.set({ topic, view, county })` | changes the page state (any of the three), as a click on a button would |
| `ctx.state.param(name)`, `ctx.state.setParam(name, value)` | the module's own part of the page link, such as `compare=2012-08-21`: `param` reads it (on the first look, from the link the page was opened with; `null` when absent), `setParam` sets it (`null` removes it) without a history entry; it is kept through every change of topic, view and county |
| `ctx.state.subscribe(fn)` | calls `fn(state, changed)` after every change; `changed` is `{ topic, view, county }` (true or false each) |
| `ctx.data.load(path)` | fetches `data/<path>` as JSON, once per page visit (shared with the page); rejects when missing |
| `ctx.data.optional(path)` | the same, but resolves to `null` when the file cannot be loaded |
| `ctx.popup.open(page)` | opens the map pop-up with `{ title, content, cards, lngLat }`; `content` is an element or text, `cards` card descriptions as above, `lngLat` optional (the place is ringed and the pop-up docks clear of it). The map never moves. |
| `ctx.popup.close()` | closes the pop-up |
| `ctx.charts.timeSeriesChart(spec)` | a Chart.js config for a line chart over time in the hydrograph style; see `js/hydro-charts.js` |
| `ctx.charts.COLORS`, `ctx.charts.valueText(v)` | the hydrograph colors, and numbers with about three significant digits |
| `ctx.charts.time` | `calendarText(ms)` "Mar 5, 2026", `monthYearText(ms)` "Mar 2026", `momentText(ms)` "Dec 18, 3:15 PM", `dayText(ms)` "Dec 18" |
| `ctx.charts.Card`, `ctx.charts.CardGroup`, `ctx.charts.addCards(parent, cards, group)` | the card classes, for a module that builds cards in its own window |
| `ctx.addMapControl({ icon, label, onClick })` | adds a button to the map's top-right tool group and returns it |
| `ctx.loadJSON(path)`, `ctx.currentView()` | short forms of `ctx.data.load(path)` and `ctx.state.view` |
| `ctx.setPointColors(viewKey, { id: color })` | recolors points of a "points" view in place (no reload of its file); points not named keep their color. Works before the view is loaded too. |
| `ctx.setHoverText(fn)` | supplies the map tooltip: `fn({ kind, properties })` returns `{ title, line }`, or nothing to keep the usual text; `kind` is `'county'`, `'gage'`, `'well'` or `'point'`. `ctx.setHoverText(null)` gives the tooltip back. |
| `ctx.buildMapStyle()` | the page map's style (basemap, overlays, counties, labels, site layers) as a new object |
| `ctx.createMap(container, options)` | a second MapLibre map in `container` with that style and the page's symbol images, at the page map's camera; resolves when ready. `options` are MapLibre map options. |
| `ctx.exclusive.claim(stop)`, `.release()`, `.holder()` | taking over the map: `claim` first ends whoever holds it (the Drought Monitor playback, another module) and later calls the module's `stop()` when something else claims the map; `release` gives it back; `holder` names who holds it. Esc, once no pop-up, menu or search box is left to close, ends the takeover (calls `stop()`) |

`icon` is the name of an icon in `js/icons.js` (such as `'expand'`) or the path data of a 16 x 16 outline icon
(`'M2 8h12M8 2v12'`). `label` is the button's accessible name and tooltip.

## A minimal module

`site/js/features/hello.js`:

```js
// Hello: a menu item that names the county on screen, and a card in every streamgage pop-up.

export function menuItems(ctx) {
  return [{
    label: 'Say hello',
    onSelect: () => ctx.popup.open({ title: 'Hello', content: `County code ${ctx.state.county}` }),
  }];
}

export function popupCards(feature, ctx) {
  if (feature.kind !== 'gage') {
    return [];
  }
  return [{
    title: 'Flow over the last year',
    chart: async () => {
      const record = await ctx.data.optional(`hydro/${feature.properties.site_no}.json`);
      if (!record || !record.daily) {
        return 'No daily record for this site yet.';
      }
      const day = Date.parse(`${record.daily.start}T00:00:00Z`);
      const points = record.daily.values.map((v, i) => [day + i * 86400000, v]);
      return ctx.charts.timeSeriesChart({ series: [{ label: 'Daily flow', points }], unit: 'cubic feet per second' });
    },
  }];
}
```

and in `index.js`:

```js
export const FEATURE_MODULES = [
  'hello',
];
```

## The installable app

The site works offline as an installed app: `site/sw.js` stores every file of the site (outside `data/`) under a
version made from their contents. After adding or changing any site file, run `python3 tools/stamp_sw.py` and commit
the updated `site/sw.js` with the change; `tests/ui_smoke.py` fails while it is out of date. A module's data files
under `data/` need nothing: they are stored as the page loads them.

## Testing

`tests/ui_smoke.py` serves a probe module in place of `index.js` (see `tests/ui_v2.py`) and checks every hook. A new
module should add its own checks to `tests/ui_v2.py` and keep `python3 tests/ui_smoke.py` passing.
