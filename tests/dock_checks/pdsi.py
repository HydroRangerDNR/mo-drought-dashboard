"""The Palmer index chart (site/js/dock/pdsi.js) against NOAA's monthly values since 1895 (data/charts/rare_palmer.json):
the months and values drawn, the length of the spell in the title, and the average of the counties statewide, which must
be the number in the view's right card (the headline's). Everything is counted here again, not read from
data/dock/pdsi.json."""
import json
import re
import urllib.request

STATEWIDE = '29000'
SHOWN, LEAD_IN = 60, 6
MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November',
          'December']


def fetch(base, path):
    with urllib.request.urlopen(f'{base}data/{path}') as answer:
        return json.load(answer)


def words(v):
    for limit, text in ((-4, 'extremely dry'), (-3, 'very dry'), (-2, 'dry'), (-1, 'slightly dry')):
        if v <= limit:
            return text
    return 'near normal' if v < 1 else 'slightly wet' if v < 2 else 'wet'


def run_before(values, end):
    """How many months in a row up to index end lie on the same side of 0 as it does."""
    side = values[end] < 0
    n = 0
    while n <= end and values[end - n] != 0 and (values[end - n] < 0) == side:
        n += 1
    return n


def expected_title(who, values, month):
    n = run_before(values, len(values) - 1)
    run = values[len(values) - n:]
    now = words(values[-1])
    if n == 0 or max(abs(v) for v in run) < 1:       # never as far as -1 or +1: near normal
        near = next((i for i, v in enumerate(reversed(values)) if abs(v) >= 1), len(values))
        return f'{who} has been near normal for {near} months in a row' if near > 1 else f'{who} came back to near normal in {month}'
    way = 'dry' if values[-1] < 0 else 'wet'
    if n > 1:
        return f"{who}: {n} months on the {way} side of normal, {'but ' if now == 'near normal' else ''}{now} in {month}"
    before = run_before(values, len(values) - 2)
    title = f'{who} turned {now} in {month}'
    if before and max(abs(v) for v in values[-1 - before:-1]) >= 1:
        way = 'dry' if values[-2] < 0 else 'wet'
        title += f" after {before} month{'' if before == 1 else 's'} on the {way} side of normal"
    return title


def tooltip_lines(values, i):
    """What the tooltip of the column of month i says: its value and class, and its place in a spell when it is in one."""
    lines = [f'{values[i]:+.2f}, {words(values[i])}']
    n = run_before(values, i)
    after = next((k for k in range(i, len(values)) if values[k] * values[i] <= 0), len(values))    # the first month past its run
    if n and max(abs(v) for v in values[i - n + 1:after]) >= 1:
        lines.append(f"Month {n} in a row on the {'dry' if values[i] < 0 else 'wet'} side")
    return lines


# What build() says of Howell County when a dry history has a month without a value, and the words of a column's tooltip.
GAP = '''async ([fips, side, open]) => {
  const { build } = await import('./js/dock/pdsi.js');
  const data = await (await fetch('data/dock/pdsi.json')).json();
  const own = data.places[fips]; const n = own.values.length;
  own.values.splice(n - 5, 5, null, -4.1, -4.2, -4.3, -4.4);
  own.spells = own.spells.filter(([, b]) => b < n - 5).concat([[n - 4, n - 1, 1]]);
  own.now = { side, open, months: 4, since: data.first, words: 'extremely dry' };
  const meta = await (await fetch('data/meta.json')).json();
  const spec = build({ fips, name: 'Howell County', meta }, [data]);
  const last = spec.table.rows.length - 1;
  return [spec.title, ...spec.config.options.plugins.tooltip.callbacks.label({ raw: { i: last } })]; }'''
TIP = '''async ([fips, back]) => { await window.lab.draw('pdsi', fips); const c = window.chartNow;
  const { data, hoverBackgroundColor, backgroundColor } = c.data.datasets[0];
  return { lines: c.options.plugins.tooltip.callbacks.label({ raw: data[data.length - 1 - back] }),
           same: hoverBackgroundColor.join() === backgroundColor.join() }; }'''


def check(c, lab, base):
    record = fetch(base, 'charts/rare_palmer.json')
    months = [w[:7] for w in record['weeks']]
    if not months or months[-1] != fetch(base, 'dock/pdsi.json')['month']:
        # Two downloads of one service. When only one of them has the new month, there is nothing to compare with.
        c.check('pdsi: the long record is not of this month, and the chart still has a title', bool(lab.build('pdsi')['title']))
        return check_without_data(c, lab)
    values = {f: p['Palmer index'] for f, p in record['places'].items() if f != STATEWIDE}    # NOAA may leave out a county
    names = {f['properties']['fips']: f['properties']['county_name'] for f in fetch(base, 'counties.geojson')['features']}
    names[STATEWIDE] = 'Missouri'
    # The state's latest value is the card's, which counts only the counties NOAA answered for today.
    panels = fetch(base, 'panels.json')
    in_card = {f: re.search(r'Palmer index, \w+(?:, state average| \(monthly\))</td><td[^>]*>([-+]\d+\.\d\d)', panels[f]['pdsi']['nums_html'])
               for f in panels}
    values[STATEWIDE] = [round(sum(column) / len(column), 2) for column in zip(*values.values())][:-1] + [float(in_card[STATEWIDE][1])]
    month = MONTHS[int(months[-1][5:7]) - 1]
    wrong_rows, wrong_titles = [], []
    for fips, own in values.items():
        facts = lab.build('pdsi', fips)
        rows = facts['table']['rows']
        n = run_before(own, len(own) - 1)
        spell = n if n and max(abs(v) for v in own[-n:]) >= 1 else 0
        shown = min(120, max(SHOWN, spell + LEAD_IN))
        if [r[0] for r in rows] != months[-shown:] or any(abs(r[1] - v) > 0.00501 for r, v in zip(rows, own[-shown:])):
            wrong_rows.append((fips, len(rows), shown))
        want = expected_title(names[fips], own, month)
        if facts['title'] != want:
            wrong_titles.append((facts['title'], want))
    c.check(f'pdsi: every month drawn is NOAA\'s value, for {len(values)} places', not wrong_rows, wrong_rows[:4])
    c.check('pdsi: the title counts the months in a row and names the latest class', not wrong_titles, wrong_titles[:4])

    some = [f for f in ('29091', '29027', *values) if f in values and in_card[f]][:2]
    for fips in (STATEWIDE, *some):
        last = lab.build('pdsi', fips)['table']['rows'][-1][1]
        c.check(f'pdsi: the last column is the number in the right card ({fips})', abs(float(in_card[fips][1]) - last) < 0.0051,
                (in_card[fips][1], last))
    tip = lab.page.evaluate(TIP, [some[0], 2])
    want = tooltip_lines(values[some[0]], len(months) - 3)
    c.check('pdsi: a column\'s tooltip gives its value, class and month of the spell, and pointing keeps its class color',
            tip['lines'] == want and tip['same'], (tip, want))
    said = lab.page.evaluate(GAP, [some[0], 'dry', True])
    c.check('pdsi: after a month without a value the spell is "at least" so long, and no column claims its place in it',
            said[0] == f'Howell County: at least 4 months on the dry side of normal, extremely dry in {month}'
            and said[2] == 'On the dry side of normal', said)
    check_without_data(c, lab)


def check_without_data(c, lab):
    empty = lab.page.evaluate("async () => (await import('./js/dock/pdsi.js')).build({ fips: '29027', name: 'Callaway County' }, [null])")
    c.check('pdsi: without its file the chart says so in a sentence', bool(empty.get('empty')) and not empty.get('config'), empty)
