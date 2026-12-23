# Vendored libraries

The site loads no code from other servers. These libraries were installed with npm into a temporary folder on
Dec 21, 2026, and their distribution files were copied here with their licenses. The only change: the last line of
each `.js`/`.mjs` file, a `//# sourceMappingURL=...` comment, was removed, because the source maps were not copied
(they are only used by browser developer tools, which would otherwise report them missing).

| Folder | Library | Version | License | Files copied (from the npm package) |
|---|---|---|---|---|
| `maplibre-gl/` | MapLibre GL JS | 6.23.1 | BSD 3-Clause (`maplibre-gl/LICENSE.txt`) | `dist/maplibre-gl.mjs`, `dist/maplibre-gl-worker.mjs`, `dist/maplibre-gl.css`, `LICENSE.txt` |
| `chart.js/` | Chart.js | 4.6.3 | MIT (`chart.js/LICENSE.md`) | `dist/chart.umd.min.js`, `LICENSE.md` |

The font in `../fonts/` is Nunito Sans from the npm package `@fontsource/nunito-sans` 5.3.1 (files
`nunito-sans-latin-400-normal.woff2`, `-500-`, `-700-`; weight 600 uses the 700 file, see `css/fonts.css`), SIL Open
Font License 1.1 (`../fonts/OFL.txt`).

To update a library: `npm install maplibre-gl@<version> chart.js@<version>` in an empty temporary folder, copy the
files listed above over these, remove the `//# sourceMappingURL=` line at the end of each `.js`/`.mjs` file
(`sed -i '/^\/\/# sourceMappingURL=/d' <file>`), update this table, and check the site with `tests/ui_smoke.py`.
