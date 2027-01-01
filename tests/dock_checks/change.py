"""The Better or worse chart against an independent count from data/dm_weekly.json, for more than one start week, and on
changed copies of that file: weeks that cross New Year, and weeks with no value for a county or for every county."""
import copy
import datetime as dt
import json
import urllib.request

WORDS = ['abnormally dry', 'moderate drought', 'severe drought', 'extreme drought', 'exceptional drought']
# The page state as on the site, so the chart finds the start week in the address.
SET_START = '''async (week) => { const state = await import('./js/state.js');
  history.replaceState(null, '', '#topic=Drought&view=dm&change=' + week);
  const meta = await (await fetch('data/meta.json')).json();
  state.initState(meta, window.lab.counties); return state.extraParam('change'); }'''
POINTS = '''const c = window.chartNow; return c.data.datasets[0].data.length;'''
# Builds the chart from a given weekly file: its words, table, the tooltip titles, and the span of the time line in days.
BUILD = '''async ([fips, name, weekly]) => {
  const module = await import('./js/dock/change.js');
  const spec = module.build({ view: 'change', fips, statewide: fips === '29000', name, phone: false, print: false,
                              width: 1390, height: 135 }, [weekly]);
  if (!spec.config) return { title: spec.title, empty: spec.empty };
  const { data, options } = spec.config;
  const line = data.datasets[0].data;
  return { title: spec.title, key: spec.key[0].text, summary: spec.summary, rows: spec.table.rows,
           tips: line.filter((p) => p.y !== null).map((p) => options.plugins.tooltip.callbacks.title([{ raw: p }])),
           breaks: line.filter((p) => p.y === null).length, last: options.scales.x.max }; }'''
UNKNOWN = 'Not available'


def day(iso, latest=None):
    """'Dec 8', with its year when that is not the year of the latest map."""
    d = dt.date.fromisoformat(iso)
    return f'{d:%b} {d.day}' + (f', {d.year}' if latest and iso[:4] != latest[:4] else '')


def moved(before, after):
    """(better, worse): how many counties are in a milder and in a more severe category; a missing one is neither."""
    pairs = [(b, a) for b, a in zip(before, after) if b is not None and a is not None]
    return sum(a < b for b, a in pairs), sum(a > b for b, a in pairs)


def turn_title(maps, weeks):
    """The title when the latest weeks all went one way after a week that went the other way, else None."""
    signs = [(b > w) - (b < w) for b, w in (moved(maps[i], maps[i + 1]) for i in range(len(maps) - 1))]
    way = next((s for s in reversed(signs) if s), 0)
    if not way or -way not in signs:
        return None
    last_other = len(signs) - 1 - signs[::-1].index(-way)
    turn = next(i for i in range(last_other + 1, len(signs)) if signs[i])      # the week before the first of the run
    better, worse = moved(maps[turn], maps[-1])
    most, few = (better, worse) if way > 0 else (worse, better)
    if sum(1 for s in signs[turn:] if s) < 2 or most < 10 or most < 2 * few:
        return None
    return f'The turn came in the week to {day(weeks[turn + 1], weeks[-1])}: drought has {"eased" if way > 0 else "worsened"} since'


def named(category):
    return UNKNOWN if category is None else f'D{category} {WORDS[category]}' if category >= 0 else 'No drought'


def county_title_right(title, values, weeks):
    if values[-1] is None:
        return f"'s category for {day(weeks[-1], weeks[-1])} is not available yet" in title
    known = [i for i, v in enumerate(values) if v is not None]
    changes = [(a, b) for a, b in zip(known, known[1:]) if values[a] != values[b]]
    if not changes:
        return 'in the last' in title
    before, i = changes[-1]
    return (f'got {"better" if values[i] < values[before] else "worse"} by {day(weeks[i], weeks[-1])}, from ' in title
            and title.endswith('no drought' if values[i] < 0 else WORDS[values[i]]))


def check(c, lab, base):
    with urllib.request.urlopen(f'{base}data/dm_weekly.json') as answer:
        weekly = json.load(answer)
    weeks = weekly['weeks']
    fips = sorted(weekly['county_worst'])
    level = weekly['county_worst']           # -1: no drought; null: no value
    late = [w for i, w in enumerate(weeks) if all(level[f][i] is None for f in fips)]
    if late:                                 # the chart leaves out weeks without any county
        weekly = without(weekly, late)
        weeks, level = weekly['weeks'], weekly['county_worst']
    if len(weeks) < 2:                       # no county statistics, and none saved
        c.check('change: without county statistics the chart says so', bool(lab.build('change')['empty']))
        return
    maps = [[level[f][i] for f in fips] for i in range(len(weeks))]      # each week: every county's category

    facts = lab.build('change')
    want = [[weeks[i + 1], *moved(maps[i], maps[i + 1])] for i in range(len(weeks) - 1)]
    c.check(f'change: counties better and worse in each of {len(want)} weeks', facts['table']['rows'] == want,
            [pair for pair in zip(facts['table']['rows'], want) if pair[0] != pair[1]][:3])
    title = turn_title(maps, weeks)
    c.check('change: the statewide title names the turn', facts['title'] == title if title
            else not facts['title'].startswith('The turn'), [facts['title'], title])

    wrong = []
    for f in fips:
        mine = lab.build('change', f)
        if all(v is None for v in level[f]):       # the Drought Monitor sent nothing for this county
            wrong += [] if mine['empty'] else [(f, mine['title'], 'no sentence')]
            continue
        rows_ok = [r[1].lower() for r in mine['table']['rows']] == [named(k).lower() for k in level[f]]
        if not rows_ok or not county_title_right(mine['title'], level[f], weeks):
            wrong.append((f, mine['title'], rows_ok))
    c.check('change: every county has its own weekly categories and its last change in the title', not wrong, wrong[:3])

    for back in (4, 20, len(weeks) - 1):
        start = weeks[-1 - back]
        c.check(f'change: the start week {start} is read from the address', lab.page.evaluate(SET_START, start) == start)
        better, worse = moved(maps[-1 - back], maps[-1])
        facts = lab.build('change')
        c.check(f'change: from {start} the chart compares the same weeks as the map', facts['summary'].endswith(
            f'Since {day(start, weeks[-1])}: {better} better, {worse} worse.') and day(start) in facts['key'][0]['text'], facts['summary'])
    # chart-scrub.js drags the look-back's week on any chart of the Drought Monitor view with one entry per week.
    some = next(f for f in ('29027', *fips) if level[f][-1] is not None)      # the Drought Monitor can leave out a county
    for place in ('29000', some):
        lab.draw('change', place)
        c.check(f'change {place}: the look-back cannot take the chart for its own', lab.js(POINTS) != len(weeks))
    check_missing(c, lab, weekly, some)
    check_new_year(c, lab, weekly, some)


def without(weekly, gone):
    keep = [i for i, w in enumerate(weekly['weeks']) if w not in gone]
    return {**weekly, 'weeks': [weekly['weeks'][i] for i in keep],
            'county_worst': {f: [v[i] for i in keep] for f, v in weekly['county_worst'].items()}}


def check_missing(c, lab, weekly, county):
    """A missing value is "Not available", never "No drought". county: one with a value this week."""
    weeks = weekly['weeks']
    build = lambda fips, name, file: lab.page.evaluate(BUILD, [fips, name, file])
    lab.page.evaluate(SET_START, '')
    late = copy.deepcopy(weekly)             # the county statistics of the newest week are not in yet
    for values in late['county_worst'].values():
        values[-1] = None
    a, b = build('29000', 'Missouri', late), build('29000', 'Missouri', without(weekly, weeks[-1:]))
    c.check('change: a newest week with no county values is left out', a == b and weeks[-1] not in [r[0] for r in a['rows']],
            [a['title'], b['title']])
    here = build(county, 'The county', late)
    c.check('change: that week turns no county into "no drought"', here == build(county, 'The county', without(weekly, weeks[-1:])),
            here['title'])

    one = copy.deepcopy(weekly)              # one county has no value in one week
    values = one['county_worst'][county]
    holes = sum(v is None for v in values[:-12] + values[-11:])
    values[-12] = None
    here = build(county, 'The county', one)
    c.check('change: a week with no value is a gap in the staircase and "Not available" in the table', here['breaks'] == holes + 1
            and here['rows'][-12][1] == UNKNOWN and county_title_right(here['title'], values, weeks), here['title'])
    values[-1] = None
    here = build(county, 'The county', one)
    c.check('change: a county with no value in the newest week says so', county_title_right(here['title'], values, weeks)
            and here['summary'].endswith(f'Latest: {UNKNOWN}.'), [here['title'], here['summary']])


def check_new_year(c, lab, weekly, county):
    """Weeks that cross New Year: a date of the earlier year has its year. county: one with a value this week."""
    moved_on = copy.deepcopy(weekly)
    newest = dt.date.fromisoformat(weekly['weeks'][-1])
    days = (dt.date(newest.year + 1, 1, 12) - newest).days // 7 * 7        # the newest map lands early in the next January
    weeks = moved_on['weeks'] = [(dt.date.fromisoformat(w) + dt.timedelta(days=days)).isoformat() for w in weekly['weeks']]
    lab.page.evaluate(SET_START, weeks[0])
    for fips, name in (('29000', 'Missouri'), (county, 'The county')):
        facts = lab.page.evaluate(BUILD, [fips, name, moved_on])
        full = [f'{day(w)}, {w[:4]}' for w in (weeks[0], weeks[-1])]
        c.check(f'change {fips}: across New Year the key and the description have the years',
                facts['key'] == f'The map compares {full[0]} with {full[1]}' and f'{full[0]} to {full[1]}' in facts['summary'], facts['key'])
        c.check(f'change {fips}: and so do the tooltips', facts['tips'][0].endswith(f', {weeks[0][:4]}'), facts['tips'][0])
        c.check(f'change {fips}: the time line ends at the latest map', facts['last'] == (dt.date.fromisoformat(weeks[-1]) - dt.date(1970, 1, 1)).days,
                facts['last'])
    c.check(f'change {county}: and the title', county_title_right(facts['title'], moved_on['county_worst'][county], weeks), facts['title'])
