RESULTS = {}    # source key -> its result (today's, or the last good one)
FETCHED = {}    # source key -> None if downloaded today, else {"kind": "outage" | "data" | "error", "text": ...}


def run_source(key, label, fn, keep_days=0):
    """Run one data source; on failure fall back to its last good result. A service that did not answer is an
    "outage" and a service that answered with too little is "data" (both upstream: WARN, retried at the next run);
    any other error is a fault in this notebook ("error": FAIL)."""
    name = f"source_{key}.json"
    if keep_days:
        kept = load_cache(name, max_age_days=keep_days)
        if kept is not None:
            RESULTS[key], FETCHED[key] = kept, None
            log(f"OK    {label}: reused (less than {keep_days} days old)")
            return kept
    t0 = time.time()
    try:
        RESULTS[key] = fn()
        save_cache(name, RESULTS[key])
        FETCHED[key] = None
        log(f"OK    {label} ({time.time() - t0:.0f} s)")
    except ServiceUnavailable as e:
        FETCHED[key] = {"kind": "outage", "text": f"{e.service} service unavailable", "detail": str(e)[:200]}
    except RuntimeError as e:
        FETCHED[key] = {"kind": "data", "text": f"the source sent incomplete data ({str(e)[:120]})", "detail": str(e)[:200]}
    except Exception as e:
        FETCHED[key] = {"kind": "error", "text": f"notebook error {type(e).__name__}: {str(e)[:160]}", "detail": str(e)[:200]}
    if FETCHED[key]:
        RESULTS[key] = load_cache(name)
        kept = "kept the last good values" if RESULTS[key] is not None else "no earlier values to keep"
        log(f"WARN  {label}: {FETCHED[key]['text']} ({FETCHED[key]['detail'][:140]}); {kept}")
    return RESULTS[key]


T0 = time.time()
GEO = run_source("counties", "County boundaries (Census)", fetch_counties, keep_days=3650)
if GEO is None:
    raise RuntimeError("County boundaries are needed for everything else and could not be downloaded. Run again later.")
COUNTIES, OUTLINE = GEO["counties"], GEO["outline"]
run_source("dm_counties", "Drought Monitor, counties", fetch_dm_counties)
run_source("dm_state", "Drought Monitor, statewide", fetch_dm_state)
run_source("dm_map", "Drought Monitor map areas", fetch_dm_map)
run_source("palmer", "Palmer index (NOAA NCEI)", lambda: fetch_palmer(COUNTIES))
run_source("palmer_map", "Palmer index map (gridMET via Drought.gov)", lambda: fetch_palmer_map(OUTLINE))

# Rain (one cell per group of sources keeps each cell short when a service is slow)
run_source("rain", "Observed rain (NWS)", lambda: fetch_observed_rain(COUNTIES))
run_source("rain_maps", "Observed rain maps (NWS)", lambda: fetch_rain_maps(OUTLINE))
run_source("normals", "Rain normals 1991-2020 (NOAA NCEI)", lambda: fetch_rain_normals(COUNTIES), keep_days=180)
run_source("history", "Rain history (PRISM via RCC-ACIS)",
           lambda: fetch_rain_history(COUNTIES, (RESULTS.get("normals") or {}).get("normals")))
run_source("forecast", "Rain forecast (WPC)", lambda: fetch_rain_forecast(COUNTIES, OUTLINE))

# Streams and groundwater
run_source("flow", "Streamflow (USGS)", lambda: fetch_streamflow(COUNTIES))
run_source("gw", "Groundwater (USGS)", lambda: fetch_groundwater(COUNTIES))

# Soil moisture, evaporative demand and outlooks
run_source("soil", "Soil moisture (NASA SPoRT)", lambda: fetch_soil(COUNTIES, OUTLINE))
run_source("eddi", "Evaporative demand (NOAA)", lambda: fetch_eddi(COUNTIES, OUTLINE))
run_source("cpc", "6-10 and 8-14 day outlooks (CPC)", lambda: fetch_cpc_outlooks(COUNTIES, OUTLINE))
run_source("hazards", "Hazards outlook (CPC)", lambda: fetch_hazards(COUNTIES, OUTLINE))
log(f"Downloads finished in {(time.time() - T0) / 60:.1f} minutes.")