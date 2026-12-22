// Shared behavior of the page's windows (<dialog> elements): Tab and Shift+Tab cycle through the window's controls and
// never leave it while it is open.
export function trapTab(dialog) {
  dialog.addEventListener('keydown', (event) => {
    if (event.key !== 'Tab') {
      return;
    }
    const stops = [...dialog.querySelectorAll('a[href], button, [tabindex="0"]')]
      .filter((el) => !el.hidden && el.offsetParent !== null);
    if (!stops.length) {
      return;
    }
    const first = stops[0];
    const last = stops[stops.length - 1];
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  });
}
