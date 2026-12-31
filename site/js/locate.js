// "Use my location": a row of the map's tool card that selects the county you are in. It shows only when the
// browser offers location (a secure page with the Geolocation API); the browser asks the user first, and nothing is
// stored or sent anywhere.
import { labeledButton } from './map-controls.js';
import { countyAt } from './geo.js';

let message = null;
let messageTimer = null;

function say(text) {
  clearTimeout(messageTimer);
  message.textContent = text;
  message.hidden = false;
  messageTimer = setTimeout(() => { message.hidden = true; }, 5000);
}

export function setupLocate(container, counties, selectCounty) {
  if (!('geolocation' in navigator) || !window.isSecureContext) {
    return;
  }
  // A row of the map's tool card: "My location" (its accessible name says it in full).
  const button = labeledButton('locate', 'My location', 'Use my location');
  message = document.createElement('div');
  message.className = 'locate-msg shadow';
  message.setAttribute('role', 'status');
  message.hidden = true;
  button.addEventListener('click', () => {
    button.disabled = true;
    navigator.geolocation.getCurrentPosition(
      (position) => {
        button.disabled = false;
        const county = countyAt(counties, position.coords.longitude, position.coords.latitude);
        if (county) {
          message.hidden = true;
          selectCounty(county.properties.fips, button);
        } else {
          say('Your location is outside Missouri.');
        }
      },
      () => {
        button.disabled = false;
        say('Your location is not available.');
      },
      { enableHighAccuracy: false, timeout: 10000, maximumAge: 300000 },
    );
  });
  container.append(button, message);
}
