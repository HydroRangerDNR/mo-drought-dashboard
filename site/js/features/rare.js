// How rare is this (feature F5): while its map view is on screen, the county tooltip says where the county's Palmer
// index for the latest month ranks among the same month of every year since 1895 ("3rd driest November since 1895").
// The lines come with the view's own file (views/rare.json, "hover"), written by pipeline/features/f_rare.py; the page
// draws the view, its legend, rail and chart itself.

let hoverLines = null; // fips -> tooltip line, once the view's file is in

function countyText({ kind, properties }) {
  const line = kind === 'county' && hoverLines ? hoverLines[properties.fips] : null;
  return line ? { title: properties.county_name, line } : null;
}

export async function onView(viewKey, ctx) {
  if (!ctx.active) {
    ctx.setHoverText(null);
    return;
  }
  if (!hoverLines) {
    // The same file the map view loads, so this is no second download.
    const file = await ctx.data.optional(ctx.meta.view_info[viewKey].file);
    hoverLines = (file && file.hover) || {};
  }
  // The reader may have left the view while the file loaded.
  if (ctx.currentView() === viewKey) {
    ctx.setHoverText(countyText);
  }
}
