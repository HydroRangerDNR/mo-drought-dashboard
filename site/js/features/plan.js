// Plan indices: while the "Plan indices" map view is shown, the county tooltip says which phase of the 2023 Missouri
// Drought Mitigation and Response Plan the county's primary indices point to ("Indices point to Phase 2 (Alert) · 3 of
// 4 primary indices") in place of its Drought Monitor category, so the words match the colors on the map. The lines
// come from views/plan.json, written each morning by pipeline/features/f_scorecard.py; the page draws the view itself.

let hoverLines = {};

export async function setup(ctx) {
  // The same file the page loads to color the counties (loaded once per visit, shared).
  const view = await ctx.data.optional('views/plan.json');
  hoverLines = (view && view.hover) || {};
}

// The tooltip for a county while the view is shown; anything else keeps its usual tooltip.
function countyTooltip({ kind, properties }) {
  if (kind !== 'county' || !properties || !hoverLines[properties.fips]) {
    return null;
  }
  return { title: properties.county_name, line: hoverLines[properties.fips] };
}

export function onView(viewKey, ctx) {
  ctx.setHoverText(ctx.active ? countyTooltip : null);
}
