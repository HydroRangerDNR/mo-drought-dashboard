// The scale bar at the bottom left of the map, drawn like the Esri "line" scale bar: the longest round distance
// (1, 2, 3 or 5 times a power of ten) that fits in MAX_PX. Like the Esri bar, it measures the distance along its own
// row of the map (the map's scale changes with latitude, so a bar measured at the map's middle would be off).
const MAX_PX = 110;
const LEFT_PX = 16;

function roundDistance(meters) {
  const power = 10 ** Math.floor(Math.log10(meters));
  const step = [5, 3, 2, 1].find((m) => m * power <= meters) || 1;
  return step * power;
}

export function setupScaleBar(map, container) {
  const bar = document.createElement('div');
  bar.className = 'map-ui scale-bar';
  bar.setAttribute('aria-hidden', 'true');
  container.append(bar);

  const update = () => {
    const box = bar.getBoundingClientRect();
    const mapBox = map.getContainer().getBoundingClientRect();
    const y = box.top + box.height / 2 - mapBox.top;
    const left = map.unproject([LEFT_PX, y]);
    const right = map.unproject([LEFT_PX + MAX_PX, y]);
    const meters = left.distanceTo(right);
    const distance = roundDistance(meters);
    bar.style.width = `${Math.round((MAX_PX * distance) / meters)}px`;
    bar.textContent = distance >= 1000 ? `${distance / 1000} km` : `${distance} m`;
  };
  map.on('move', update);
  map.on('resize', update);
  update();
}
