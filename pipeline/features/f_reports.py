# ---------------------------------------------------------------- Condition reports (CMOR and CoCoRaHS), Drought tab
# People who live and work in Missouri describe what dry or wet weather is doing where they are: pastures, ponds,
# wells, crops, gardens, fire risk. Two public programs collect these reports on the same seven-step scale, from
# severely dry to severely wet:
#   CMOR, the National Drought Mitigation Center's Condition Monitoring Observer Reports (a public ArcGIS layer), and
#   CoCoRaHS, the volunteer rain observers' network, whose observers also file weekly condition monitoring reports.
# The map shows every report of the last 60 days, one point per report, colored by its condition.
#
# Privacy: the download asks only for the public fields shown here, so names (CMOR's display name) never reach the
# cache or the site. Points are rounded to 0.01 degree (about 1 km), because most observers report from home.
# Phone numbers, email addresses and web links are taken out of the observers' descriptions. No photo links: some
# observers' photo files carry the exact place they were taken.

CMOR_URL = ("https://services5.arcgis.com/0OTVzJS4K09zlixn/arcgis/rest/services/CMOR_2022_Public/FeatureServer/0/"
            "query")
COCORAHS_URL = "https://data.cocorahs.org/export/exportreports.aspx"
COCORAHS_REPORT_URL = ("https://www.cocorahs.org/ViewData/ViewConditionMonitoringReport.aspx?"
                       "ConditionMonitoringReportID={}")
# Names start with REPORT_ or report_ because every feature file shares one set of names with the notebook sections.
REPORT_DAYS = 60                         # the map shows reports dated today and the 59 days before
REPORT_DOWNLOAD_DAYS = REPORT_DAYS + 2   # a little more, so a day's delay in the run never drops a report at the edge
REPORT_TEXT_LIMIT = 400                  # characters of the observer's description kept for the pop-up
REPORT_SENTENCE_LIMIT = 70               # characters of the first sentence in the rail (two lines with the condition)
REPORT_PLACE_DIGITS = 2                  # 0.01 degree, about 1 km: near the place, not at a house

# The shared seven-step scale, dry to wet, on the design K dry-to-wet palette.
REPORT_CONDITIONS = [("Severely dry", "#6B3D08"), ("Moderately dry", "#A0652A"), ("Mildly dry", "#CFA15F"),
                     ("Near normal", "#D9D9D9"), ("Mildly wet", "#9FD39A"), ("Moderately wet", "#3E9A4F"),
                     ("Severely wet", "#1B6B34")]
REPORT_COLORS = dict(REPORT_CONDITIONS)
REPORT_DRY = ("Severely dry", "Moderately dry", "Mildly dry")
REPORT_NO_CONDITION_COLOR = "#FFFFFF"    # a CoCoRaHS report can say "NA" instead of a condition
REPORT_SHAPES = {"CMOR": "circle", "CoCoRaHS": "square"}
REPORT_SIZES = {"CMOR": 10, "CoCoRaHS": 9}   # as the streamgage circles and well squares (they look the same size)

# CMOR impact questions: field name -> the form's own name for the group (sentence case).
CMOR_IMPACTS = [("crops", "Crop production"), ("livestock", "Livestock production"),
                ("water_supply", "Municipal water supply"), ("hydropower", "Community hydropower"),
                ("health", "Public and community health"), ("household", "Household"),
                ("home_garden", "Home and garden"), ("shrub_tree_condition", "Shrubs and trees"),
                ("recreation", "Recreation or tourism"), ("business", "Business or industry"), ("fire", "Fire"),
                ("forestry", "Forestry"), ("wildlife", "Wildlife habitat"), ("freshwater_fish", "Freshwater fish"),
                ("spawning_fish", "Spawning fish")]
CMOR_RATINGS = [("rate_crops", "Crops"), ("rate_range", "Pasture")]
CMOR_FIELDS = (["objectid", "date_1", "state_1", "county_label", "dry_wet", "description", "rate_crops", "rate_range"]
               + [field for field, _ in CMOR_IMPACTS])
# CoCoRaHS report categories, as their form names them. "General Awareness" is left out: it marks a report that has
# no other category, so it is not an impact.
COCORAHS_IMPACTS = {"Agriculture": "Agriculture", "Energy": "Energy", "Fire": "Fire",
                    "Plants And Wildlife": "Plants and wildlife",
                    "Water Supply And Quality": "Water supply and quality",
                    "Society And Public Health": "Society and public health",
                    "Tourism And Recreation": "Tourism and recreation",
                    "Business And Industry": "Business and industry",
                    "Relief Response": "Relief, response and restrictions"}
# The two forms name the same things differently; the counts in the cards put them together: topic -> their names.
REPORT_TOPICS = {"Farming and livestock": {"Crop production", "Livestock production", "Agriculture", "Forestry"},
                 "Plants and wildlife": {"Plants and wildlife", "Shrubs and trees", "Wildlife habitat",
                                         "Freshwater fish", "Spawning fish"},
                 "Water supply": {"Municipal water supply", "Water supply and quality"},
                 "Fire": {"Fire"},
                 "Homes and gardens": {"Household", "Home and garden"},
                 "Energy": {"Community hydropower", "Energy"},
                 "Health and community": {"Public and community health", "Society and public health"},
                 "Recreation and tourism": {"Recreation or tourism", "Tourism and recreation"},
                 "Business and industry": {"Business or industry", "Business and industry"},
                 "Relief and restrictions": {"Relief, response and restrictions"}}


# ---------------------------------------------------------------- words shared by both sources
def report_condition_name(answer):
    """'SeverelyDry' (CMOR) or 'Severely Dry' (CoCoRaHS) -> 'Severely dry'; None when the answer is not on the scale."""
    if not answer:
        return None
    words = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", str(answer).strip()).lower()
    name = words[:1].upper() + words[1:]
    return name if name in REPORT_COLORS else None


def report_without_contacts(text):
    """The observer's words without email addresses, phone numbers or web links, on one line."""
    text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", " ", text or "")
    text = re.sub(r"\(?\b\d{3}\)?[-. ]?\d{3}[-. ]?\d{4}\b", " ", text)
    text = re.sub(r"(https?://|www\.)\S+", " ", text)
    return " ".join(text.split())


def report_trimmed(text, limit):
    """Text cut at a word boundary to about limit characters, with an ellipsis when it was cut."""
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return cut + "…"


def report_county(lon, lat):
    """The Missouri county at a point, or at a point 0.005 degree away: county shapes are simplified by 0.002
    degree, which leaves thin gaps along county lines where a report can fall."""
    for dx, dy in ((0, 0), (0.005, 0), (-0.005, 0), (0, 0.005), (0, -0.005)):
        fips = fips_at(lon + dx, lat + dy)
        if fips:
            return fips
    return None


def report_record(source, report_id, day, condition, impacts, ratings, text, lon, lat, fips, link):
    """One report in the shape both sources share (only public fields, place rounded to about 1 km)."""
    return {"id": report_id, "source": source, "date": day.isoformat(), "condition": condition, "impacts": impacts,
            "ratings": ratings, "text": report_trimmed(report_without_contacts(text), REPORT_TEXT_LIMIT),
            "lon": round(lon, REPORT_PLACE_DIGITS), "lat": round(lat, REPORT_PLACE_DIGITS), "fips": fips, "link": link}


def report_first_day():
    return TODAY - dt.timedelta(days=REPORT_DOWNLOAD_DAYS)


# ---------------------------------------------------------------- CMOR (National Drought Mitigation Center)
def cmor_pages(where, bbox):
    """Every CMOR report matching where inside the box, 1,000 per request (the layer's limit)."""
    features, offset = [], 0
    while True:
        j = http_get(CMOR_URL, {"where": where, "geometry": ",".join(str(v) for v in bbox),
                                "geometryType": "esriGeometryEnvelope", "inSR": 4326, "outSR": 4326,
                                "spatialRel": "esriSpatialRelIntersects", "outFields": ",".join(CMOR_FIELDS),
                                "orderByFields": "objectid", "resultOffset": offset, "resultRecordCount": 1000,
                                "f": "json"})
        features += j.get("features", [])
        if not j.get("exceededTransferLimit"):
            return features
        offset += len(j["features"])


def cmor_impacts(a):
    """Names of the impact groups the observer checked."""
    return [name for field, name in CMOR_IMPACTS if (a.get(field) or "").strip()]


def cmor_ratings(a):
    """'Crops: poor · Pasture: very poor', from the two rating questions the observer answered."""
    parts = [f"{name}: {a[field].replace('_', ' ')}" for field, name in CMOR_RATINGS if a.get(field)]
    return " · ".join(parts)


def cmor_report(f):
    """One CMOR report, or None when its point is not in Missouri. A point outside every county counts when the
    observer chose Missouri (a point on a county line)."""
    a, g = f["attributes"], f.get("geometry") or {}
    if "x" not in g or not a.get("date_1"):
        return None
    fips = fips_at(g["x"], g["y"]) or (report_county(g["x"], g["y"]) if a.get("state_1") == "MO" else None)
    if fips is None:
        return None
    # The form stores the date as noon local time; the Central date is the day the observer chose.
    day = dt.datetime.fromtimestamp(a["date_1"] / 1000, dt.timezone.utc).astimezone(CENTRAL).date()
    return report_record("CMOR", f"cmor-{a['objectid']}", day, report_condition_name(a.get("dry_wet")), cmor_impacts(a),
                         cmor_ratings(a), a.get("description"), g["x"], g["y"], fips, None)


def fetch_cmor():
    where = f"date_1 >= DATE '{report_first_day().isoformat()}'"
    reports = [cmor_report(f) for f in cmor_pages(where, MO_BBOX)]
    return {"reports": [r for r in reports if r], "downloaded": TODAY.isoformat()}


# ---------------------------------------------------------------- CoCoRaHS condition monitoring reports
def cocorahs_features(start, end):
    """Missouri condition monitoring reports dated start to end. The export answers in GeoJSON, but writes line breaks
    inside descriptions as they are, so the text is read with strict=False (control characters allowed in strings)."""
    text = http_get(COCORAHS_URL, {"ReportType": "ConditionMonitoring", "Format": "JSON", "State": "MO",
                                   "ReportDateType": "reportdate", "dtf": 1, "StartDate": f"{start:%m/%d/%Y}",
                                   "EndDate": f"{end:%m/%d/%Y}"}, expect="text")
    try:
        return json.loads(text, strict=False).get("features", [])
    except ValueError as e:
        raise RuntimeError(f"CoCoRaHS export is not readable GeoJSON ({str(e)[:80]})")


def cocorahs_impacts(p):
    names = [c.strip() for c in (p.get("categories") or "").split(",")]
    return [COCORAHS_IMPACTS[n] for n in names if n in COCORAHS_IMPACTS]


def cocorahs_report(f):
    """One CoCoRaHS report (every station in the export is in Missouri; county from its point)."""
    p, g = f.get("properties") or {}, f.get("geometry") or {}
    if len(g.get("coordinates") or []) < 2 or not p.get("reportDate"):
        return None
    lon, lat = g["coordinates"][:2]
    fips = report_county(lon, lat)
    if fips is None:
        return None
    link = COCORAHS_REPORT_URL.format(p["id"]) if p.get("id") else None
    return report_record("CoCoRaHS", f"cocorahs-{p.get('id')}", dt.date.fromisoformat(p["reportDate"][:10]),
                         report_condition_name(p.get("scaleBar")), cocorahs_impacts(p), "", p.get("description"),
                         lon, lat, fips, link)


def fetch_cocorahs():
    reports = [cocorahs_report(f) for f in cocorahs_features(report_first_day(), TODAY)]
    return {"reports": [r for r in reports if r], "downloaded": TODAY.isoformat()}


add_service_name("services5.arcgis.com", "CMOR (National Drought Mitigation Center)")
add_service_name("cocorahs.org", "CoCoRaHS")
run_source("cmor", "Condition reports (CMOR, National Drought Mitigation Center)", fetch_cmor)
run_source("cocorahs", "Condition reports (CoCoRaHS)", fetch_cocorahs)


# ---------------------------------------------------------------- the last 60 days, both sources
def report_recent():
    """Reports dated in the last 60 days, newest first: of several points on one spot (a station that reports every
    week), the map draws the first one in the file on top (checked in the browser on Dec 22, 2026), and its hover
    names it. The window is counted from today, so a source that failed today (its last good reports kept) still
    drops reports as they age out."""
    start = TODAY - dt.timedelta(days=REPORT_DAYS - 1)
    reports = result("cmor", "reports", []) + result("cocorahs", "reports", [])
    recent = [r for r in reports if start <= to_date(r["date"]) <= TODAY]
    return sorted(recent, key=lambda r: (r["date"], r["id"]), reverse=True)


REPORTS = report_recent()
REPORTS_BY_FIPS = {}
for _r in REPORTS:
    REPORTS_BY_FIPS.setdefault(_r["fips"], []).append(_r)


def report_condition_text(r):
    return r["condition"] or NA


# Many reports come from few people: a CoCoRaHS station or a rancher who writes every week. Reports of one program at
# one point (rounded to about 1 km) are from one place, and what such a place says over time is the fairest measure of
# change, because the number of reports only says how many people chose to write.
REPORT_OFTEN = 4                         # reports with a condition in the 60 days that make a place report often


def report_places(reports):
    """[[report, ...], ...]: the reports of each place, oldest first."""
    places = {}
    for r in sorted(reports, key=lambda r: (r["date"], r["id"])):
        places.setdefault((r["source"], r["lon"], r["lat"]), []).append(r)
    return list(places.values())


def report_rated(reports):
    return [r for r in reports if r["condition"]]


def report_frequent_places(reports):
    """The places that report often: each place's reports, oldest first."""
    return [place for place in report_places(reports) if len(report_rated(place)) >= REPORT_OFTEN]


def report_color(r):
    return REPORT_COLORS.get(r["condition"], REPORT_NO_CONDITION_COLOR)


def report_is_dry(r):
    return r["condition"] in REPORT_DRY


def report_topics(reports):
    """[(topic, how many of the reports are about it)], most first; a report can be about several."""
    counts = [(name, sum(1 for r in reports if forms & set(r["impacts"]))) for name, forms in REPORT_TOPICS.items()]
    return sorted([c for c in counts if c[1]], key=lambda c: -c[1])


# ---------------------------------------------------------------- neighboring counties
# Most counties send no report in 60 days, so the page then says what its neighbors report.
# The settings give the same list as the Census Bureau's county adjacency file (294 pairs, checked on Dec 31, 2026).
NEIGHBOR_STEP = 0.005      # degrees between the points tested along a county line
NEIGHBOR_REACH = 0.006     # degrees: county shapes are simplified by 0.002, so two copies of a line differ a little
NEIGHBOR_POINTS = 3        # points in reach that make a shared line, also a short one (Macon and Monroe)


def county_outline(place):
    """(points along the county line about NEIGHBOR_STEP apart, segment starts, segment ends), longitudes scaled so a
    degree is the same length both ways at Missouri's latitude."""
    scale = np.array([math.cos(math.radians(38.5)), 1.0])
    points, starts, ends = [], [], []
    for ring in place["rings"]:
        xy = np.asarray(ring, float) * scale
        a, b = xy[:-1], xy[1:]
        starts.append(a)
        ends.append(b)
        for p, q in zip(a, b):
            n = max(1, int(np.hypot(*(q - p)) / NEIGHBOR_STEP))
            points.append(p + (q - p) * (np.arange(n)[:, None] / n))
    return np.concatenate(points), np.concatenate(starts), np.concatenate(ends)


def distance_to_line(points, starts, ends):
    """Each point's distance to the nearest of the segments."""
    along = ends - starts
    length2 = np.maximum((along ** 2).sum(axis=1), 1e-12)
    t = np.clip(((points[:, None, :] - starts) * along).sum(axis=2) / length2, 0, 1)
    nearest = starts + t[:, :, None] * along
    return np.hypot(*np.moveaxis(points[:, None, :] - nearest, 2, 0)).min(axis=1)


def neighbor_counties():
    """fips -> [fips of the counties it shares a line with], by name."""
    lines = {c["fips"]: county_outline(c) for c in COUNTIES}
    found = {c["fips"]: [] for c in COUNTIES}
    for i, a in enumerate(COUNTIES):
        for b in COUNTIES[i + 1:]:
            (ax0, ay0, ax1, ay1), (bx0, by0, bx1, by1) = a["bbox"], b["bbox"]
            gap = 2 * NEIGHBOR_REACH
            if ax0 - gap > bx1 or bx0 - gap > ax1 or ay0 - gap > by1 or by0 - gap > ay1:
                continue
            near = distance_to_line(lines[a["fips"]][0], *lines[b["fips"]][1:]) <= NEIGHBOR_REACH
            if near.sum() >= NEIGHBOR_POINTS:
                found[a["fips"]].append(b["fips"])
                found[b["fips"]].append(a["fips"])
    return found


NEIGHBORS = neighbor_counties()


def reports_around(place):
    """The reports of a county's neighbors, newest first."""
    around = set(NEIGHBORS[place["fips"]])
    return [r for r in REPORTS if r["fips"] in around]


# ---------------------------------------------------------------- the map points
def report_capitalized(text):
    """The observer's words with the first letter capitalized ("the garden" -> "The garden"); nothing else changes."""
    return text[:1].upper() + text[1:]


def report_popup_lines(r):
    lines = [f"Condition: {report_condition_text(r)}",
             f"Impacts: {', '.join(r['impacts'])}" if r["impacts"] else "Impacts: none listed"]
    if r["ratings"]:
        lines.append(r["ratings"])
    if r["text"]:
        lines.append(report_capitalized(r["text"]))
    return lines


def report_point(r):
    """One map point. "date" (ISO) is extra to the page contract, for a page module that wants to sort or filter."""
    when = f"{r['source']} report, {day_text(r['date'])}"
    props = {"id": r["id"], "name": BY_FIPS[r["fips"]]["county_name"], "color": report_color(r),
             "shape": REPORT_SHAPES[r["source"]], "size": REPORT_SIZES[r["source"]],
             "hover_line": f"{when} · {report_condition_text(r)}", "kind_label": when,
             "lines": report_popup_lines(r), "fips": r["fips"], "date": r["date"]}
    if r["link"]:      # CoCoRaHS has a public page for each report; CMOR does not
        props.update({"link": r["link"], "link_text": "Full report"})
    return point_feature(r["lon"], r["lat"], props)


# ---------------------------------------------------------------- the right rail
REPORT_FLAGGED_WORDS = {"None": "none", "NaN": "Nan", "nan": "Nan", "null": "Null", "undefined": "Undefined"}


def report_rail_words(text):
    """Observer text for the rail. The run summary and the data file tests treat the words None, NaN, null and
    undefined in panel text as a code fault, so those words are written in another case here (the pop-up keeps the
    observer's own spelling)."""
    return re.sub(r"\b(None|NaN|nan|null|undefined)\b", lambda m: REPORT_FLAGGED_WORDS[m.group(1)], text)


def report_first_sentence(text):
    sentence = re.split(r"(?<=[.!?])\s+", text, maxsplit=1)[0] if text else ""
    return report_trimmed(sentence, REPORT_SENTENCE_LIMIT)


def report_condition_bar(reports):
    """A stacked bar of the reports by condition (only conditions that have reports), dry to wet, with their counts."""
    counts = [(color, name, sum(1 for r in reports if r["condition"] == name)) for name, color in REPORT_CONDITIONS]
    counts.append((REPORT_NO_CONDITION_COLOR, "Condition not given", sum(1 for r in reports if r["condition"] is None)))
    counts = [c for c in counts if c[2]]
    bar = "".join(f'<td style="width:{100 * n / len(reports):.1f}%;height:12px;padding:0;background:{color}"></td>'
                  for color, _, n in counts)
    keys = [f'<td style="width:50%;padding:1px 0;vertical-align:middle"><span style="display:inline-block;width:11px;'
            f'height:11px;border:1px solid rgba(0,0,0,.35);background:{color};margin-right:5px;vertical-align:middle">'
            f'</span>{esc(name)}: {n}</td>' for color, name, n in counts]
    rows = "".join(f'<tr>{"".join(keys[i:i + 2])}</tr>' for i in range(0, len(keys), 2))
    return (f'<table style="width:100%;border-collapse:collapse;table-layout:fixed;border:1px solid #C9D1D8;'
            f'margin:1px 0 3px"><tr>{bar}</tr></table><table style="width:100%;border-collapse:collapse;'
            f'font-size:11.5px;line-height:1.25;margin-bottom:2px;color:{INK}">{rows}</table>')


def report_count_text(reports):
    """'7 (5 CMOR, 2 CoCoRaHS)', or '3 (CMOR)' when all come from one source."""
    counts = [(s, sum(1 for r in reports if r["source"] == s)) for s in REPORT_SHAPES]
    counts = [(s, n) for s, n in counts if n]
    if len(counts) == 1:
        return f"{len(reports)} ({counts[0][0]})"
    return f"{len(reports)} ({', '.join(f'{n} {s}' for s, n in counts)})"


def report_recent_rows(reports, n=3, named=False):
    """The newest reports: date on the left; the county (when named), condition and first sentence on the right."""
    rows = []
    for r in reports[:n]:      # reports are newest first
        # Capitalized first, so a sentence that starts "None of..." still loses the word the run summary flags.
        sentence = report_rail_words(report_capitalized(report_first_sentence(r["text"])))
        says = report_condition_text(r)
        if named:
            says = f'{BY_FIPS[r["fips"]]["county_name"]}: {says[:1].lower() + says[1:]}'
        rows.append((day_text(r["date"]), says + (f". {sentence}" if sentence else "")))
    return outlook_rows_html(rows)


def report_change_words(first, now):
    """'Still severely dry', 'Severely to moderately dry', 'Mildly dry to near normal'."""
    if first == now:
        return f"Still {now.lower()}"
    same_side = first.split()[-1] == now.split()[-1]      # both dry, or both wet: that word is said once
    return f"{first.split()[0] if same_side else first} to {now.lower()}"


def report_frequent_rows(n=8):
    """The places that report often, by county, with their first and newest condition, the driest now first."""
    order = [name for name, _ in REPORT_CONDITIONS]
    ends = [(p[0]["condition"], p[-1]["condition"], BY_FIPS[p[-1]["fips"]]["county_name"])
            for p in map(report_rated, report_frequent_places(REPORTS))]
    ends.sort(key=lambda e: (order.index(e[1]), e[2]))
    return rows_html([(name, report_change_words(first, now), False) for first, now, name in ends[:n]])


def report_topic_rows(dry, n=4):
    """What the dry reports are about: "19 of 51"."""
    return rows_html([(name, f"{count} of {len(dry)}", False) for name, count in report_topics(dry)[:n]])


REPORT_SENT_TO = "sent to CMOR (National Drought Mitigation Center) or CoCoRaHS (rain observers)."
REPORT_QUOTED = f"Observers' own words, {REPORT_SENT_TO}"        # under a list that quotes them
REPORT_COUNTED = f"Reports that observers {REPORT_SENT_TO}"      # under counts only


def report_head(reports):
    """'117 condition reports in the last 60 days' (the bar under it gives the count of each condition)."""
    count = f"{len(reports)} condition report{'' if len(reports) == 1 else 's'}"
    return head_html(f"{count} in the last {REPORT_DAYS} days")


def report_statewide_groups():
    """What the dry reports are about, and what the places that report often said first and say now ([] when neither)."""
    parts = []
    dry = [r for r in REPORTS if report_is_dry(r)]
    if report_topics(dry):
        parts += [group_html("What the dry reports are about"), report_topic_rows(dry)]
    if report_frequent_places(REPORTS):
        parts += [group_html(f"Places with {REPORT_OFTEN} or more reports, first and newest"), report_frequent_rows()]
    return parts


def report_numbers(place):
    name = "Missouri" if place is None else place["county_name"]
    reports = REPORTS if place is None else REPORTS_BY_FIPS.get(place["fips"], [])
    if not reports:
        around = [] if place is None else reports_around(place)
        near = [group_html("Most recent from neighboring counties"), report_recent_rows(around, named=True)]
        return panel_html(head_html(f"Condition reports, last {REPORT_DAYS} days"),
                          empty_html(f"No condition reports from {name} in the last {REPORT_DAYS} days."),
                          *(near if around else []), small_html(REPORT_QUOTED if around else REPORT_COUNTED))
    more, about = report_statewide_groups() if place is None else [], REPORT_COUNTED
    if not more:
        more, about = [group_html("Most recent"), report_recent_rows(reports, named=place is None)], REPORT_QUOTED
    return panel_html(report_head(reports), report_condition_bar(reports), *more, small_html(about))


# ---------------------------------------------------------------- legend and Sources rows
def report_legend_html():
    """The legend in two columns on every screen (the page's own is one class per line on a desktop), so its nine lines
    leave room for the paragraph under it. The two programs' shapes, at the size of the colors, start a line of their
    own. No date (the headline would repeat it, js/features/headline.js legendHead): 60 days of reports have no one
    date, and the headline says when the place's newest report is from."""
    items = [(color, name, "3px") for name, color in REPORT_CONDITIONS]
    if any(r["condition"] is None for r in REPORTS):
        items.append((REPORT_NO_CONDITION_COLOR, NA, "3px"))
    items += [(INK2, "CMOR", "50%"), (INK2, "CoCoRaHS", "0")]           # a circle and a square, as on the map
    cells = "".join(
        f'<td style="padding:0;{"grid-column:1;" if name == "CMOR" else ""}"><span style="flex:none;display:inline-block;'
        f'width:14px;height:14px;box-sizing:border-box;border:1px solid rgba(0,0,0,.35);border-radius:{corner};'
        f'background:{color}"></span><span style="margin-left:6px;font-size:13px">{esc(name)}</span></td>'
        for color, name, corner in items)
    return (f'<div style="color:{INK};line-height:1.2"><span style="font-size:13px;font-weight:600">Condition reports, '
            f'last {REPORT_DAYS} days</span></div><table style="border-collapse:collapse;margin-top:4px;color:{INK}">'
            f'<tr style="display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:0 6px">{cells}</tr></table>')


def report_newest(source):
    """For the Sources window: (None, None, text). No usual age is given, because the newest report depends on when
    observers write, not on the service; the row shows Not updated today only when the download failed."""
    dates = [r["date"] for r in result(source, "reports", []) or []]
    return None, None, f"Newest Missouri report {day_text(max(dates))}" if dates else "No Missouri reports in 60 days"


add_view("Drought", "reports", "Condition reports", "points", after="rare",
         classes=[(color, name) for name, color in REPORT_CONDITIONS])
add_file("views/reports.geojson", feature_collection(report_point(r) for r in REPORTS))
add_view_panels("reports", report_numbers)
add_legend("reports", report_legend_html())
add_source(("cmor",), "Condition reports (CMOR)", "National Drought Mitigation Center, University of Nebraska-Lincoln: "
           "Condition Monitoring Observer Reports, with the National Integrated Drought Information System and the "
           "U.S. Department of Agriculture Climate Hubs", "When observers report",
           lambda: report_newest("cmor"))
add_source(("cocorahs",), "Condition reports (CoCoRaHS)", "Community Collaborative Rain, Hail and Snow Network "
           "(CoCoRaHS), Colorado Climate Center: condition monitoring reports", "When observers report",
           lambda: report_newest("cocorahs"))
log(f"Condition reports: {report_count_text(REPORTS) if REPORTS else 0} in the last {REPORT_DAYS} days.")
