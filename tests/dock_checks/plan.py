"""The Plan indices chart against an independent reading of the plan. The values are taken from the scorecards the reader
sees in the right card (panels.json); Table E1 of the 2023 Missouri Drought Mitigation and Response Plan is applied to
them here again, and the middle phase, the counts per index and the map's colors (views/plan.json) must agree with what
the chart draws, for Missouri and all 115 counties."""
import json
import re
import urllib.request

STATEWIDE = '29000'
INDICES = {'U.S. Drought Monitor': 'U.S. Drought Monitor', 'Precipitation (SPI)': 'Precipitation index, 3 months',
           'Palmer index (PDSI)': 'Palmer index', 'Crop Moisture Index': 'Crop Moisture Index',
           'Streamflow (28-day)': 'Streamflow percentile, 28 days'}      # name in the card -> name in the chart
# Table E1: the values where Phases 1, 2, 3 and 4 begin.
BEGINS = {'Precipitation (SPI)': (-0.5, -1, -1.5, -2), 'Palmer index (PDSI)': (-0.5, -1.5, -3, -4),
          'Crop Moisture Index': (0, -1, -2, -3), 'Streamflow (28-day)': (25, 9, 5, 1)}
MONITOR = {'No drought': 0, 'D0': 1, 'D1': 2, 'D2': 3, 'D3': 4, 'D4': 4}
CARD_ROW = re.compile(r'<tr><td[^>]*>([^<]+)(?:<div[^>]*>[^<]*</div>)?</td><td[^>]*>(?:<b[^>]*>([^<]+)</b>)?')


def phase_of(index, value):
    if index == 'U.S. Drought Monitor':
        return MONITOR[value]
    number = float(re.match(r'[-+]?\d+(\.\d+)?', value).group(0))
    return sum(number <= limit for limit in BEGINS[index])


def card_values(html):
    """{index: value or None} of the card's "Primary indices" table."""
    primary = html.split('Also watched, not counted')[0]
    return {name: value or None for name, value in CARD_ROW.findall(primary) if name in INDICES}


def check(c, lab, base):
    def load(path):
        return json.load(urllib.request.urlopen(f'{base}data/{path}'))
    panels, view = load('panels.json'), load('views/plan.json')
    phases, wrong = {}, []
    for fips, color in view['fips'].items():
        values = card_values(panels[fips]['plan']['nums_html'])
        phases[fips] = {i: phase_of(i, v) if v else None for i, v in values.items()}
        have = sorted(p for p in phases[fips].values() if p is not None)
        middle = have[(len(have) - 1) // 2] if have else None
        facts = lab.build('plan', fips)
        drawn = {row[0]: row for row in (facts.get('table') or {'rows': []})['rows']}
        for index, name in INDICES.items():
            row = drawn.get(name, [name, '', '', '', ''])
            expected = '' if phases[fips][index] is None else phases[fips][index]
            if row[1] != (values[index] or '') or row[3] != expected:
                wrong.append((fips, index, row, values[index], expected))
        chosen = [row[3] for row in drawn.values() if row[4] == 'yes']
        if middle != color or chosen != ([] if middle is None else [middle]):
            wrong.append((fips, 'middle', middle, color, chosen))
        if middle is not None and len(have) > 1 and have[0] != have[-1] \
                and not facts['title'].endswith(f'Phases {have[0]} to {have[-1]}; the middle one is Phase {middle}'):
            wrong.append((fips, facts['title']))
    c.check('plan: every county\'s indices, phases and middle agree with the card, Table E1 and the map color',
            len(phases) == 115 and not wrong, wrong[:4])

    rows = {row[0]: row[1:] for row in lab.build('plan', STATEWIDE)['table']['rows']}
    colors = list(view['fips'].values())
    expected = {'The map: the middle index': [colors.count(p) for p in range(5)] + [colors.count(None), '', '']}
    for index, name in INDICES.items():
        pairs = [(phases[f][index], view['fips'][f]) for f in phases]
        have = [(p, m) for p, m in pairs if p is not None]
        if have:
            expected[name] = [sum(p == k for p, _ in have) for k in range(5)] + [len(pairs) - len(have),
                              sum(p > m for p, m in have), sum(p < m for p, m in have)]
    c.check('plan: statewide, the counties each index puts in each phase, above and below the map', rows == expected,
            {k: (rows.get(k), expected.get(k)) for k in {*rows, *expected} if rows.get(k) != expected.get(k)})
