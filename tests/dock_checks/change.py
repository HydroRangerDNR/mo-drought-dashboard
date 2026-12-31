"""The Better or worse chart against an independent count from data/dm_weekly.json, for more than one start week."""
import datetime as dt
import json
import urllib.request

WORDS = ['abnormally dry', 'moderate drought', 'severe drought', 'extreme drought', 'exceptional drought']
# The page state as on the site, so the chart finds the start week in the address.
SET_START = '''async (week) => { const state = await import('./js/state.js');
  history.replaceState(null, '', '#topic=Drought&view=dm&change=' + week);
  const meta = await (await fetch('data/meta.json')).json();
  state.initState(meta, window.lab.counties); return state.extraParam('change'); }'''
BRACKET = '''const c = window.chartNow; return c.data.datasets[0].data.length;'''


def day(iso):
    d = dt.date.fromisoformat(iso)
    return f'{d:%b} {d.day}'


def moved(before, after):
    """(better, worse): how many counties are in a milder and in a more severe category."""
    return sum(a < b for b, a in zip(before, after)), sum(a > b for b, a in zip(before, after))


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
    count = lambda n: f'{n} {"county" if n == 1 else "counties"}'
    if way > 0:
        return f'The turn came after {day(weeks[turn])}: {count(better)} have improved and {worse or "none"} got worse'
    return f'The turn came after {day(weeks[turn])}: {count(worse)} got worse and {better or "none"} improved'


def check(c, lab, base):
    with urllib.request.urlopen(f'{base}data/dm_weekly.json') as answer:
        weekly = json.load(answer)
    weeks = weekly['weeks']
    fips = sorted(weekly['county_worst'])
    level = {f: [-1 if v is None else v for v in weekly['county_worst'][f]] for f in fips}
    maps = [[level[f][i] for f in fips] for i in range(len(weeks))]      # each week: every county's category

    facts = lab.build('change')
    want = [[weeks[i + 1], *moved(maps[i], maps[i + 1])] for i in range(len(weeks) - 1)]
    c.check(f'change: counties better and worse in each of {len(want)} weeks', facts['table']['rows'] == want,
            [pair for pair in zip(facts['table']['rows'], want) if pair[0] != pair[1]][:3])
    title = turn_title(maps, weeks)
    c.check('change: the statewide title names the turn and the counties since', facts['title'] == title if title
            else not facts['title'].startswith('The turn'), [facts['title'], title])

    wrong = []
    for f in fips:
        mine = lab.build('change', f)
        values = level[f]
        name = lambda k: f'D{k} {WORDS[k]}' if k >= 0 else 'No drought'
        rows_ok = [r[1].lower() for r in mine['table']['rows']] == [name(k).lower() for k in values]
        changes = [i for i in range(1, len(values)) if values[i] != values[i - 1]]
        if changes:
            i = changes[-1]
            title_ok = (f'got {"better" if values[i] < values[i - 1] else "worse"} on {day(weeks[i])}, from ' in mine['title']
                        and mine['title'].endswith('no drought' if values[i] < 0 else WORDS[values[i]]))
        else:
            title_ok = '12 months' in mine['title']
        if not rows_ok or not title_ok:
            wrong.append((f, mine['title'], rows_ok))
    c.check('change: every county has its own weekly categories and its last change in the title', not wrong, wrong[:3])

    for back in (4, 20, len(weeks) - 1):
        start = weeks[-1 - back]
        c.check(f'change: the start week {start} is read from the address', lab.page.evaluate(SET_START, start) == start)
        better, worse = moved(maps[-1 - back], maps[-1])
        facts = lab.build('change')
        c.check(f'change: from {start} the chart compares the same weeks as the map', facts['summary'].endswith(
            f'Since {day(start)}: {better} better, {worse} worse.') and day(start) in facts['key'][0]['text'], facts['summary'])
    # chart-scrub.js drags the look-back's week on any chart of the Drought Monitor view with one entry per week.
    for place in ('29000', '29027'):
        lab.draw('change', place)
        c.check(f'change {place}: the look-back cannot take the chart for its own', lab.js(BRACKET) != len(weeks))
