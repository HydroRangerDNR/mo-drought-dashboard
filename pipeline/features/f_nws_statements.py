# ---------------------------------------------------------------- Feature: NWS drought statements (a line in the rail)
# When a National Weather Service office has a current drought statement, the counties it serves get one quiet line
# under the takeaway, for example "NWS St. Louis drought statement, Dec 4 ›", linked to the statement on weather.gov,
# and the statewide rail lists every office with a current statement.
#
# Six NWS offices serve Missouri counties (St. Louis, Kansas City, Springfield, Paducah, Memphis and Quad Cities). The
# statement itself is a PDF on each office's website (NWS Instruction 10-1201, Oct 1, 2024); not every office also
# sends the text notice that points to it, so the list comes from Drought.gov, which links each office's newest
# statement (checked Dec 22, 2026: it had Springfield's Dec 10 and Paducah's Nov 20 statements, which have no text
# notice). A statement covers its office's whole area: every statement since the current format began (Apr 1, 2024)
# listed all of the office's Missouri counties.

NIDIS_STATEMENTS = ("https://storage.googleapis.com/noaa-nidis-drought-gov-data/current-conditions/json/v1/us/dgt/"
                    "nws-dgt-pnts.geojson")
NWS_ZONES = "https://api.weather.gov/zones"
# A statement counts as current for 35 days: offices update a statement at least once a month while drought lasts,
# and a statement expires at most 35 days after it is issued (NWS Instruction 10-1201, sections 2.2.2 and 2.2.5).
STATEMENT_DAYS = 35
OFFICE_NAMES = {"LSX": "St. Louis", "EAX": "Kansas City", "SGF": "Springfield", "PAH": "Paducah", "MEG": "Memphis",
                "DVN": "Quad Cities"}
add_service_name("weather.gov", "National Weather Service")


def fetch_office_areas():
    """Which NWS office serves each Missouri county (its county warning area) -> {"office": {fips: office id}}."""
    j = http_get(NWS_ZONES, {"type": "county", "area": "MO", "include_geometry": "false"},
                 headers={"Accept": "application/geo+json"})
    office = {}
    for f in j.get("features", []):
        p = f["properties"]
        if p.get("cwa"):
            office["29" + p["id"][3:]] = p["cwa"][0]   # zone MOC019 -> FIPS 29019
    if len(office) < 100:
        raise RuntimeError(f"offices for only {len(office)} counties")
    return {"office": office}


def statement_link(p):
    """The statement's PDF when Drought.gov links one; otherwise the office's drought statement page, which shows
    its newest statement (Drought.gov links the text notice instead when it has no PDF)."""
    url = str(p.get("URL") or "")
    if url.lower().endswith(".pdf"):
        return url
    return f"https://www.weather.gov/{p['WFO'].lower()}/DroughtInformationStatement"


def has_statement(p):
    """Drought.gov marks an office with no statement by a link to an empty text notice and DGT "0"."""
    return str(p.get("URL") or "").lower().endswith(".pdf") or str(p.get("DGT")) == "1"


def fetch_statements():
    """The newest drought statement of every NWS office, as Drought.gov lists them (updated daily) ->
    {"date": list date, "offices": {office id: {"date": statement date, "link": url}}}."""
    j = http_get(NIDIS_STATEMENTS)
    if len(j.get("features", [])) < 100:
        raise RuntimeError(f"only {len(j.get('features', []))} offices listed")
    offices = {}
    for f in j["features"]:
        p = f["properties"]
        if has_statement(p):
            # "Dec 04, 2026, 6:00 a.m. EST": the date is the statement's; the time is a placeholder for PDFs
            issued = dt.datetime.strptime(p["DATE"][:12], "%b %d, %Y").date()
            offices[p["WFO"]] = {"date": issued.isoformat(), "link": statement_link(p)}
    return {"date": dt.datetime.strptime(str(j["date"]), "%Y%m%d").date().isoformat(), "offices": offices}


def current_statements(statements, office_of_county):
    """Statements of the offices serving Missouri issued in the last STATEMENT_DAYS days -> {office: statement}."""
    missouri_offices = set(office_of_county.values())
    return {o: s for o, s in statements.items()
            if o in missouri_offices and (TODAY - to_date(s["date"])).days <= STATEMENT_DAYS}


def office_name(office):
    return OFFICE_NAMES.get(office, office)


def link_html(url, text, keep_together=False):
    """A link that opens in a new tab; keep_together stops a narrow rail from breaking it across two lines."""
    nowrap = ";white-space:nowrap" if keep_together else ""
    return f'<a href="{esc(url)}" target="_blank" rel="noopener" style="color:{INK2}{nowrap}">{esc(text)}</a>'


def county_statement_line(office, statement):
    """'NWS St. Louis drought statement, Dec 4 ›', linked to the statement."""
    text = f"NWS {office_name(office)} drought statement, {day_text(statement['date'])} ›"
    return f'<div style="font-size:11.5px;color:{INK2};margin-top:6px">{link_html(statement["link"], text)}</div>'


def statewide_statement_line(current):
    """'NWS drought statements: Memphis, Dec 11 · Paducah, Nov 20 · ...', each office linked to its statement."""
    links = [link_html(s["link"], f"{office_name(o)}, {day_text(s['date'])}", keep_together=True)
             for o, s in sorted(current.items(), key=lambda item: office_name(item[0]))]
    return (f'<div style="font-size:11.5px;color:{INK2};margin-top:6px">NWS drought statements: '
            f'{" · ".join(links)}</div>')


run_source("nws_offices", "NWS office areas (NWS)", fetch_office_areas, keep_days=30)
run_source("nws_statements", "Drought statements (NWS via Drought.gov)", fetch_statements)
OFFICE_OF_COUNTY = result("nws_offices", "office", {})
CURRENT_STATEMENTS = current_statements(result("nws_statements", "offices", {}), OFFICE_OF_COUNTY)
STATEMENT_COUNTIES = sorted(f for f, o in OFFICE_OF_COUNTY.items() if o in CURRENT_STATEMENTS)
for _fips in STATEMENT_COUNTIES:
    _office = OFFICE_OF_COUNTY[_fips]
    add_rail_line(_fips, county_statement_line(_office, CURRENT_STATEMENTS[_office]))
if CURRENT_STATEMENTS:
    add_rail_line(STATE_FIPS, statewide_statement_line(CURRENT_STATEMENTS))


def statements_latest():
    listed = result("nws_statements", "date")
    if not listed:
        return None, 1, NA
    if not CURRENT_STATEMENTS:
        return listed, 1, "No current statement"
    newest = max(s["date"] for s in CURRENT_STATEMENTS.values())
    return listed, 1, f"Newest statement {day_text(newest)}"


add_source(("nws_statements", "nws_offices"), "Drought statements",
           "National Weather Service offices serving Missouri (St. Louis, Kansas City, Springfield, Paducah, Memphis, "
           "Quad Cities), listed on Drought.gov by the National Integrated Drought Information System", "As issued",
           statements_latest)
_offices_text = ", ".join(office_name(o) for o in sorted(CURRENT_STATEMENTS)) or "no current statement"
log(f"Prepared drought statement lines for {len(STATEMENT_COUNTIES)} counties ({_offices_text}).")
