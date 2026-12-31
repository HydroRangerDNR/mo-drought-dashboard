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
    way = 'drier' if values[-1] < 0 else 'wetter'
    if n > 1:
        return f"{who}: {way} than normal {n} months in a row, {'but ' if now == 'near normal' else ''}{now} in {month}"
    before = run_before(values, len(values) - 2)
    title = f'{who} turned {now} in {month}'
    if before and max(abs(v) for v in values[-1 - before:-1]) >= 1:
        way = 'drier' if values[-2] < 0 else 'wetter'
        title += f" after {before} month{'' if before == 1 else 's'} {way} than normal"
    return title


def check(c, lab, base):
    record = fetch(base, 'charts/rare_palmer.json')
    months = [w[:7] for w in record['weeks']]
    values = {f: p['Palmer index'] for f, p in record['places'].items() if f != STATEWIDE}
    names = {f['properties']['fips']: f['properties']['county_name'] for f in fetch(base, 'counties.geojson')['features']}
    names[STATEWIDE] = 'Missouri'
    values[STATEWIDE] = [sum(column) / len(column) for column in zip(*values.values())]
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

    panels = fetch(base, 'panels.json')
    for fips in (STATEWIDE, '29027', '29091'):
        row = re.search(r'Palmer index, \w+(?:, state average| \(monthly\))</td><td[^>]*>([-+]\d+\.\d\d)', panels[fips]['pdsi']['nums_html'])
        last = lab.build('pdsi', fips)['table']['rows'][-1][1]
        c.check(f'pdsi: the last column is the number in the right card ({fips})',
                row and abs(float(row.group(1)) - last) < 0.0051, (row and row.group(1), last))
    empty = lab.page.evaluate("async () => (await import('./js/dock/pdsi.js')).build({ fips: '29027', name: 'Callaway County' }, [null])")
    c.check('pdsi: without its file the chart says so in a sentence', bool(empty.get('empty')) and not empty.get('config'), empty)
