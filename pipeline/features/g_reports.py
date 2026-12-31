# ---------------------------------------------------------------- Condition reports: the words about them, and the chart
# The Condition reports view (f_reports.py) shows what people wrote. This file gives it a paragraph and hover words about
# those reports only, and the file its chart (site/js/dock/reports.js) reads beside the map's own points.

REPORT_REGION_LEAST = 3                  # reports a part of the state needs before the paragraph speaks of it
REPORT_MOST, REPORT_FEW = 0.8, 0.2       # share of dry reports that makes a part of the state "dry" or "not dry"
REPORT_BANDS = {"southern": ("southwest", "south-central", "southeast"),
                "northern": ("northwest", "north-central", "northeast")}


def report_list(words):
    """'fire', 'fire and water supply', 'farming, fire, and water supply'."""
    if len(words) < 3:
        return " and ".join(words)
    return ", ".join(words[:-1]) + f", and {words[-1]}"


def report_dry_count(reports, where):
    """'All 8 reports from <where> describe dry conditions.', 'Of the 7 reports from <where>, 5 describe ...'. (Never
    'None' with a capital: the run summary takes that word for a missing value.)"""
    n, dry = len(reports), sum(1 for r in reports if report_is_dry(r))
    if n == 1:
        return f"The one report from {where} {'describes' if dry else 'does not describe'} dry conditions."
    if dry == n:
        return f"All {n} reports from {where} describe dry conditions."
    return f"Of the {n} reports from {where}, {dry or 'none'} {'describe' if dry > 1 else 'describes'} dry conditions."


def report_region_words(names):
    """'southern and east-central Missouri': three parts side by side are named by their band."""
    for band, parts in REPORT_BANDS.items():
        if all(p in names for p in parts):
            names = [band] + [n for n in names if n not in parts]
    return f"{report_list(names)} Missouri"


def report_region_sentences():
    """Where in the state the dry reports come from, and where the others do."""
    regions = {}
    for r in REPORTS:
        regions.setdefault(region_name([r["fips"]]).replace(" Missouri", ""), []).append(r)
    share = {name: sum(1 for r in reports if report_is_dry(r)) / len(reports)
             for name, reports in regions.items() if len(reports) >= REPORT_REGION_LEAST}
    sentences = []
    for names in ([n for n in share if share[n] >= REPORT_MOST], [n for n in share if share[n] <= REPORT_FEW]):
        if names:
            names.sort(key=lambda n: -len(regions[n]))
            sentences.append(report_dry_count([r for n in names for r in regions[n]], report_region_words(names)))
    return sentences or [f"The reports come from {len(REPORTS_BY_FIPS)} of Missouri's {len(COUNTIES)} counties."]


def report_topic_sentence(reports, who):
    """'The dry ones are most often about fire, water supply, and plants and wildlife.' ('' when they name no topic)."""
    topics = [name.lower() for name, _ in report_topics(reports)[:3]]
    return f"{who} about {report_list(topics)}." if topics else ""


def report_take(place):
    choose = "Observers send reports when they choose to, so"
    if place is None:
        if not REPORTS:
            return f"{choose} none in {REPORT_DAYS} days does not mean conditions are normal."
        dry = [r for r in REPORTS if report_is_dry(r)]
        return " ".join(report_region_sentences() + [report_topic_sentence(dry, "The dry ones are most often")]).strip()
    own, around = REPORTS_BY_FIPS.get(place["fips"], []), reports_around(place)
    dry = [r for r in own if report_is_dry(r)]
    if own:
        first = report_topic_sentence(dry, "The report is" if len(own) == 1 else "The dry one is" if len(dry) == 1
                                      else "The dry ones are most often")
    else:
        first = f"{choose} none from here does not mean conditions are normal."
    second = report_dry_count(around, "neighboring counties") if around else "No one in a neighboring county has sent one."
    return f"{first} {second}".strip()


def report_hover(place):
    reports = REPORTS_BY_FIPS.get(place["fips"], [])      # newest first
    if not reports:
        return ["No report from this county"]
    says = [(r["condition"] or "Condition not given").lower() for r in reports]
    if len(reports) == 1:
        return [f"1 report, {day_text(reports[0]['date'])}: {says[0]}"]
    dry = sum(1 for r in reports if report_is_dry(r))
    how_many = "all" if dry == len(reports) else dry or "none"
    return [f"{len(reports)} reports, {how_many} dry", f"Newest, {day_text(reports[0]['date'])}: {says[0]}"]


tailor_view("reports", take=report_take, hover=report_hover,
            hover_what=f"Condition reports, last {REPORT_DAYS} days, to {day_text(TODAY)}")
add_file("dock/reports.json", {"first": (TODAY - dt.timedelta(days=REPORT_DAYS - 1)).isoformat(),
                               "last": TODAY.isoformat(), "neighbors": NEIGHBORS})
