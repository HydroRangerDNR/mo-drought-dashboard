// One thing at a time may take over the map: the Drought Monitor playback, or a feature module such as a side-by-side
// comparison. Whoever claims the map while another holds it ends the other first (its stop function is called), so
// two takeovers never fight over the map's colors.
let holder = null; // { name, stop }

// name: who takes the map; stop(): ends that takeover when something else claims the map.
export function claimMap(name, stop) {
  if (holder && holder.name !== name) {
    const previous = holder;
    holder = null;
    previous.stop();
  }
  holder = { name, stop };
}

// Gives the map back (only the holder can).
export function releaseMap(name) {
  if (holder && holder.name === name) {
    holder = null;
  }
}

// The name of whoever holds the map now, or null.
export function mapHolder() {
  return holder ? holder.name : null;
}

// Ends whoever holds the map, as Esc does once no pop-up, menu or search box is left to close; true when something
// was ended (so Esc does not also return the page to statewide).
export function endTakeover() {
  if (!holder) {
    return false;
  }
  const previous = holder;
  holder = null;
  previous.stop();
  return true;
}
