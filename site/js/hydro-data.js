// Data for the hydrographs in a site's pop-up. Three sources:
//  - live 15-minute readings from the U.S. Geological Survey (streamflow and gage height, last 7 days), one request per
//    site for both;
//  - the site's daily record with normal ranges, written each morning by the data pipeline (data/hydro/<site_no>.json);
//  - the National Weather Service river forecast for gages that have one.
// Each answer is kept for the rest of the visit, so reopening a pop-up does not ask again. A failure is not kept, so
// the next try asks again. Failures come back as a HydroError whose `message` is the sentence to show.
import { loadJSON } from './data.js';
import { isOffline, NEEDS_CONNECTION } from './connection.js';

const USGS = 'https://api.waterdata.usgs.gov/ogcapi/v1/collections/continuous/items';
const NWPS = 'https://api.water.noaa.gov/nwps/v1/gauges';
const FLOW = '00060';
const STAGE = '00065';

export class HydroError extends Error {}

// Without a connection (the installed app, offline) the live charts say so instead of trying.
export const OFFLINE = NEEDS_CONNECTION;

// What to say when a service cannot answer, per service.
const SAY = {
  usgs: {
    limited: 'USGS is limiting requests from this network right now. Try again in a few minutes.',
    failed: 'The latest readings could not be loaded from USGS right now. Try again later.',
  },
  nws: {
    limited: 'The National Weather Service is limiting requests right now. Try again in a few minutes.',
    failed: 'The National Weather Service forecast could not be loaded right now. Try again later.',
  },
};
const cache = new Map();
// A live service that has not answered by then counts as failed, so its card says so instead of turning forever; opening
// the site again asks again.
const LIVE_TIMEOUT_MS = 20000;

function remember(key, load) {
  if (!cache.has(key)) {
    const request = load();
    request.catch(() => cache.delete(key));
    cache.set(key, request);
  }
  return cache.get(key);
}

// say: the sentences of the service (SAY.usgs or SAY.nws).
async function getJSON(url, say) {
  if (isOffline()) {
    throw new HydroError(OFFLINE);
  }
  let response;
  try {
    response = await fetch(url, { signal: AbortSignal.timeout(LIVE_TIMEOUT_MS) });
  } catch (error) {
    throw new HydroError(isOffline() ? OFFLINE : say.failed);
  }
  if (response.status === 429) {
    throw new HydroError(say.limited);
  }
  if (!response.ok) {
    throw new HydroError(say.failed);
  }
  try {
    return await response.json();
  } catch (error) {
    throw new HydroError(say.failed);
  }
}

// [[time in ms, value], ...] in time order, skipping readings that are not numbers.
function points(features, code) {
  return features
    .map((f) => f.properties || {})
    .filter((p) => p.parameter_code === code)
    .map((p) => [Date.parse(p.time), Number.parseFloat(p.value)])
    .filter(([t, v]) => Number.isFinite(t) && Number.isFinite(v))
    .sort((a, b) => a[0] - b[0]);
}

// Streamflow and gage height for the last 7 days: { flow: points, stage: points } (either may be empty).
export function loadLive(siteNo) {
  return remember(`usgs:${siteNo}`, async () => {
    const query = new URLSearchParams({
      f: 'json',
      monitoring_location_id: `USGS-${siteNo}`,
      parameter_code: `${FLOW},${STAGE}`,
      time: 'P7D',
      limit: '10000',
      skipGeometry: 'true',
      properties: 'time,value,parameter_code',
    });
    const answer = await getJSON(`${USGS}?${query}`, SAY.usgs);
    const features = Array.isArray(answer.features) ? answer.features : [];
    return { flow: points(features, FLOW), stage: points(features, STAGE) };
  });
}

// The site's daily record and normal ranges (the pipeline's data/hydro/<site_no>.json).
export function loadDaily(siteNo) {
  return remember(`daily:${siteNo}`, async () => {
    try {
      return await loadJSON(`hydro/${siteNo}.json`);
    } catch (error) {
      const missing = /: 404$/.test(error.message);
      if (missing) {
        throw new HydroError('No daily record is available for this site yet.');
      }
      // Offline, a record that was never opened online is not stored on this device.
      throw new HydroError(isOffline() ? OFFLINE
        : 'The daily record could not be loaded right now. Try again later.');
    }
  });
}

// [[time in ms, stage], ...] of one NWS series, without missing values (-999) and in time order.
function stagePoints(series) {
  return ((series && series.data) || [])
    .map((d) => [Date.parse(d.validTime), Number(d.primary)])
    .filter(([t, v]) => Number.isFinite(t) && Number.isFinite(v) && v > -999)
    .sort((a, b) => a[0] - b[0]);
}

// The NWS river stages (feet): { observed, forecast, issued (ms or null) }.
export function loadForecast(lid) {
  return remember(`nwps:${lid}`, async () => {
    const answer = await getJSON(`${NWPS}/${encodeURIComponent(lid)}/stageflow`, SAY.nws);
    const forecast = answer.forecast || {};
    return {
      observed: stagePoints(answer.observed),
      forecast: stagePoints(forecast),
      issued: Date.parse(forecast.issuedTime) || null,
    };
  });
}
