"""The forecast chart against its file and the card: the ranges, the comparison with a normal week, and the parts of the
week not contradicting the 7-day total."""
import re

from dock_checks.r7 import cell

BANDS = [0.01, 0.1, 0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0, 4.0, 5.0, 7.0, 10.0, 15.0, 20.0]


def check(c, lab, base):
    from ui_dock import fetch
    file, panels = fetch(base, 'dock/qpf.json'), fetch(base, 'panels.json')
    week, wrong, against = file['week'], [], []
    counties = [f for f in week['range'] if f != '29000']
    for fips in week['range']:
        facts, (low, high, middle) = lab.build('qpf', fips), week['range'][fips]
        total = facts['table']['rows'][-1]
        if total[2:] != ['forecast, all 7 days', low, high] or [r[3:] for r in facts['table']['rows'] if r[2] == 'forecast'] \
                != [p['range'][fips][:2] for p in file['parts']]:
            wrong.append((fips, 'the table differs from the file'))
        card = cell(panels[fips]['qpf'], 'Next 7 days, forecast') or ''
        numbers = [float(x) for x in re.findall(r'[\d.]+', card)]
        if fips == '29000':
            if numbers != [round(middle + 1e-9, 1)]:
                wrong.append((fips, 'card', card, middle))
        elif low >= 0.01 and (numbers != [low, high] or high != BANDS[BANDS.index(low) + 1]):
            wrong.append((fips, 'card', card, low, high))
        normal = week['normal'][fips]
        words = 'Almost no rain' if middle < 0.01 else 'More rain than' if low > normal else 'Less rain than' if high < normal else 'About a normal week'
        if not facts['title'].startswith(words):
            against.append((fips, facts['title'], low, high, normal))
    c.check("qpf: the ranges are the card's", not wrong, wrong[:3])
    c.check('qpf: the title compares the range with a normal week', not against, against[:3])
    for i, name in enumerate(('low', 'high', 'middle')):
        mean = sum(week['range'][f][i] for f in counties) / len(counties)
        c.check(f'qpf: the statewide {name} is the mean of the counties', abs(mean - week['range']['29000'][i]) < 0.002, mean)
    if file['parts']:
        apart = [f for f in counties if sum(p['range'][f][1] for p in file['parts']) < week['range'][f][0]
                 or sum(p['range'][f][0] for p in file['parts']) > week['range'][f][1]]
        c.check('qpf: the parts of the week fit its total (in 95% of counties)', len(apart) <= 6, apart[:5])
