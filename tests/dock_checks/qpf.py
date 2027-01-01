"""The forecast chart against its file and the card: the ranges, the comparison with a normal week, the parts of the week not
contradicting the 7-day total, and the hours on its time line."""
import datetime as dt
import re

from dock_checks.r7 import cell, says_no_data

BANDS = [0.01, 0.1, 0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0, 4.0, 5.0, 7.0, 10.0, 15.0, 20.0]
# The height of the words above the week's total for every place the line of a normal week can have around it.
WORDS_CLEAR = '''async () => { const { wordsBase } = await import('./js/dock/qpf.js'); const bad = [];
  for (let line = 0; line <= 100; line += 0.5) { const base = wordsBase(50, line);
    if ((line > base - 11 && line < base) || base > 50 || base < 26) bad.push([line, base]); } return bad; }'''
# Dates under the columns that touch the next one.
DATES_CLEAR = '''async (extra) => { await lab.draw('qpf', '29027', extra); const { x } = chartNow.scales; const { ctx } = chartNow; ctx.save();
  ctx.font = Chart.helpers.toFont(x.options.ticks.font).string;
  const spans = x.ticks.filter((t) => t.label).map((t) => { const at = x.getPixelForValue(t.value);
    const half = ctx.measureText(t.label).width / 2; return [at - half, at + half, t.label]; }).sort((a, b) => a[0] - b[0]);
  ctx.restore(); return spans.filter((s, i) => i && s[0] < spans[i - 1][1] + 1).map((s) => s[2]); }'''


def check(c, lab, base):
    from ui_dock import fetch
    file, panels = fetch(base, 'dock/qpf.json'), fetch(base, 'panels.json')
    week, wrong, against = file['week'], [], []
    if not week:
        return says_no_data(c, lab, 'qpf')
    counties = [f for f in week['range'] if f != '29000']
    parts = [(dt.datetime.fromisoformat(p['start']), dt.datetime.fromisoformat(p['end'])) for p in file['parts']]
    holes = sum(1 for a, b in zip(parts, parts[1:]) if b[0] > a[1])
    for fips in week['range']:
        facts, (low, high, middle) = lab.build('qpf', fips), week['range'][fips]
        rows = facts['table']['rows']
        if rows[-1][2:] != ['forecast, all 7 days', low, high] or [r[3:] for r in rows if r[2] == 'forecast'] \
                != [p['range'][fips][:2] for p in file['parts']]:
            wrong.append((fips, 'the table differs from the file'))
        if sum(1 for r in rows if r[2] == 'no amount' and r[3] is None) < holes:
            wrong.append((fips, 'hours without an amount are not marked'))
        card = cell(panels[fips]['qpf'], 'Next 7 days, forecast') or ''
        numbers = [float(x) for x in re.findall(r'[\d.]+', card)]
        if fips == '29000':
            if card != ('under 0.05 in' if middle < 0.05 else f'about {middle + 1e-9:.1f} in'):
                wrong.append((fips, 'card', card, middle))
        elif low >= 0.01 and (numbers != [low, high] or high != BANDS[BANDS.index(low) + 1]):
            wrong.append((fips, 'card', card, low, high))
        normal = week['normal'].get(fips)
        words = ('Almost no rain' if middle < 0.01 else 'Rain is' if not normal else 'More rain than normal' if low > normal
                 else 'Less rain than normal' if high < normal else 'About normal rain')
        if not facts['title'].startswith(words):
            against.append((fips, facts['title'], low, high, normal))
    c.check("qpf: the ranges are the card's, and hours without an amount are marked", not wrong, wrong[:3])
    c.check('qpf: the title compares the range with a normal week', not against, against[:3])
    crossed = lab.page.evaluate(WORDS_CLEAR)
    c.check('qpf: the line of a normal week never crosses the amount of the total', not crossed, crossed[:3])
    size, crowded = lab.page.viewport_size, {}
    for width in (1440, 1280, 1180, 1024, 920, 720, 390):
        lab.page.set_viewport_size({'width': width, 'height': 760})
        on_paper = {'print': True, 'phone': False} if width == 720 else {}     # about the width of the printed chart
        crowded[width] = lab.page.evaluate(DATES_CLEAR, on_paper)
    lab.page.set_viewport_size(size)
    c.check('qpf: the dates are readable at every width', not any(crowded.values()), crowded)
    for i, name in enumerate(('low', 'high', 'middle')):
        mean = sum(week['range'][f][i] for f in counties) / len(counties)
        c.check(f'qpf: the statewide {name} is the mean of the counties', abs(mean - week['range']['29000'][i]) < 0.002, mean)
    if parts:
        c.check('qpf: the 7 days start with the first part of the forecast', dt.datetime.fromisoformat(week['start']) == parts[0][0],
                (week['start'], file['parts'][0]['start']))
        apart = [f for f in counties if sum(p['range'][f][1] for p in file['parts']) < week['range'][f][0]
                 or sum(p['range'][f][0] for p in file['parts']) > week['range'][f][1]]
        if not holes:
            c.check('qpf: the parts of the week fit its total (in 95% of counties)', len(apart) <= 6, apart[:5])
