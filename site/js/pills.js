// Pill buttons that work as one radio group (the Topic buttons in the header and the Map view buttons in the sidebar).
// Keyboard: Tab reaches the selected pill; the arrow keys move to the next or previous pill and pick it, as screen
// reader users expect from a radio group.

// Wires a radio group once. container: the element with role="radiogroup"; onPick(key) runs when the user picks a pill.
export function setupPills(container, onPick) {
  container.addEventListener('click', (event) => {
    const pill = event.target.closest('.pill');
    if (pill && container.contains(pill)) {
      onPick(pill.dataset.key);
    }
  });
  container.addEventListener('keydown', (event) => moveWithArrows(event, container, onPick));
}

// Draws the pills. items: [{key, label}].
export function renderPills(container, items, selectedKey) {
  container.replaceChildren(...items.map((item) => pillButton(item, item.key === selectedKey)));
}

function pillButton(item, selected) {
  const button = document.createElement('button');
  button.type = 'button';
  button.className = 'pill';
  button.dataset.key = item.key;
  button.setAttribute('role', 'radio');
  button.setAttribute('aria-checked', String(selected));
  button.tabIndex = selected ? 0 : -1;
  const dot = document.createElement('span');
  dot.className = 'pill-dot';
  dot.setAttribute('aria-hidden', 'true');
  const label = document.createElement('span');
  label.textContent = item.label;
  button.append(dot, label);
  return button;
}

function moveWithArrows(event, container, onPick) {
  const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[event.key];
  if (!step) {
    return;
  }
  event.preventDefault();
  // Stop here so the page-wide Left/Right shortcut (next map view) does not also run.
  event.stopPropagation();
  const pills = [...container.querySelectorAll('.pill')];
  const current = pills.indexOf(document.activeElement);
  const next = pills[(current + step + pills.length) % pills.length];
  onPick(next.dataset.key);
  // onPick redrew the group; put the focus on the newly selected pill.
  const selected = container.querySelector(`.pill[data-key="${CSS.escape(next.dataset.key)}"]`);
  if (selected) {
    selected.focus();
  }
}
