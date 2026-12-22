// The header menu (the button with three lines at the top right): "Sources and data status", "Copy link to this view",
// "Install app" (only when the browser offers to install the site as an app) and the items of feature modules.
// Keyboard: Enter, Space or Down Arrow opens it on the first item (Up Arrow on the last); Up and Down Arrow, Home and
// End move between items; Esc closes it and puts the focus back on the button; Tab closes it and moves on.

let button = null;
let menu = null;
let toast = null;
let toastTimer = 0;
let builtIn = [];
let moduleItems = () => [];
let installPrompt = null; // the browser's install offer (beforeinstallprompt), kept until used

function items() {
  return [...menu.querySelectorAll('[role="menuitem"]')];
}

function isOpen() {
  return !menu.hidden;
}

function menuItem(label, onSelect) {
  const item = document.createElement('button');
  item.type = 'button';
  item.className = 'menu-item';
  item.setAttribute('role', 'menuitem');
  item.tabIndex = -1;
  item.textContent = label;
  item.addEventListener('click', () => {
    // Close first and give the focus back to the menu button, so a window opened by the item returns the focus there.
    closeMenu(true);
    onSelect();
  });
  return item;
}

// Builds the items each time the menu opens: "Install app" comes and goes with the browser's offer, and a module may
// change its items (for example "Print" only when there is something to print).
function fill() {
  const list = builtIn
    .filter((item) => !item.when || item.when())
    .concat(moduleItems())
    .map((item) => menuItem(item.label, item.onSelect));
  menu.replaceChildren(...list);
}

function openMenu(focusLast = false) {
  fill();
  // Just under the button, right-aligned with it (the header wraps on a phone, so this is measured, not fixed).
  menu.style.top = `${button.offsetTop + button.offsetHeight}px`;
  menu.hidden = false;
  button.setAttribute('aria-expanded', 'true');
  const all = items();
  if (all.length) {
    all[focusLast ? all.length - 1 : 0].focus();
  }
}

// Closes the menu; true when it was open. refocus: put the focus back on the menu button.
export function closeMenu(refocus = false) {
  if (!menu || !isOpen()) {
    return false;
  }
  menu.hidden = true;
  button.setAttribute('aria-expanded', 'false');
  if (refocus) {
    button.focus();
  }
  return true;
}

function onMenuKey(event) {
  const all = items();
  const at = all.indexOf(document.activeElement);
  const go = (index) => {
    event.preventDefault();
    all[(index + all.length) % all.length].focus();
  };
  if (event.key === 'ArrowDown') {
    go(at + 1);
  } else if (event.key === 'ArrowUp') {
    go(at - 1);
  } else if (event.key === 'Home') {
    go(0);
  } else if (event.key === 'End') {
    go(all.length - 1);
  } else if (event.key === 'Escape') {
    // Only the menu closes; the page's own Esc (close the pop-up, return to statewide) does not run.
    event.preventDefault();
    event.stopPropagation();
    closeMenu(true);
  } else if (event.key === 'Tab') {
    closeMenu(false);
  }
}

// A short note under the menu button ("Link copied"), read out by screen readers.
export function showToast(text) {
  clearTimeout(toastTimer);
  toast.textContent = text;
  toast.style.top = `${button.offsetTop + button.offsetHeight + 4}px`;
  toast.hidden = false;
  toastTimer = setTimeout(() => {
    toast.hidden = true;
  }, 2500);
}

// ------------------------------------------------------------------ the built-in items
// Copies the address of the page as it is now (topic, map view and county are in it), for pasting into an email.
async function copyLink() {
  const link = window.location.href;
  try {
    await navigator.clipboard.writeText(link);
    showToast('Link copied');
  } catch (error) {
    // Some browsers allow the clipboard only on secure pages: copy from a hidden text box instead.
    const box = document.createElement('textarea');
    box.value = link;
    box.setAttribute('readonly', '');
    box.style.position = 'fixed';
    box.style.opacity = '0';
    document.body.append(box);
    box.select();
    const copied = document.execCommand('copy');
    box.remove();
    button.focus();
    showToast(copied ? 'Link copied' : 'Copy the link from the address bar');
  }
}

async function install() {
  const offer = installPrompt;
  installPrompt = null;
  if (offer) {
    await offer.prompt();
  }
}

// openSources: opens the Sources window. featureItems(): the items of the feature modules (features.js).
export function setupMenu(openSources, featureItems) {
  button = document.getElementById('menu-btn');
  menu = document.getElementById('header-menu');
  toast = document.getElementById('menu-toast');
  moduleItems = featureItems;
  builtIn = [
    { label: 'Sources and data status', onSelect: openSources },
    { label: 'Copy link to this view', onSelect: copyLink },
    { label: 'Install app', onSelect: install, when: () => Boolean(installPrompt) },
  ];
  button.addEventListener('click', () => (isOpen() ? closeMenu(true) : openMenu()));
  button.addEventListener('keydown', (event) => {
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault();
      openMenu(event.key === 'ArrowUp');
    }
  });
  menu.addEventListener('keydown', onMenuKey);
  // A click anywhere else closes the menu.
  document.addEventListener('pointerdown', (event) => {
    if (isOpen() && !menu.contains(event.target) && !button.contains(event.target)) {
      closeMenu(false);
    }
  });
  window.addEventListener('resize', () => closeMenu(false));
}

// The browser offers to install the site as an app (Chrome and Edge fire this once the site qualifies). Keep the offer
// for the "Install app" item instead of letting the browser show its own banner at a moment the reader did not pick.
window.addEventListener('beforeinstallprompt', (event) => {
  event.preventDefault();
  installPrompt = event;
});
window.addEventListener('appinstalled', () => {
  installPrompt = null;
});
