"""The 30-day rain chart against the weekly history in chart.json: the weeks drier than normal, the longest run of them."""
import re

NAME = '30-day rain, % of normal'


def check(c, lab, base):
    from ui_dock import fetch
    rain = fetch(base, 'chart.json')['Rain']
    wrong = []
    for fips, place in rain['places'].items():
        values = place[NAME]
        facts = lab.build('p30', fips)
        dry = ['d' if v is not None and v < 90 else ' ' for v in values]
        longest = max(len(run) for run in ''.join(dry).split(' '))
        weeks = [v for v in values if v is not None]
        if not facts['title'].endswith((f'{dry.count("d")} of the last {len(weeks)} weeks', 'in a row')) \
                or f' {dry.count("d")} of the last {len(weeks)} weeks' not in facts['title']:
            wrong.append((fips, facts['title'], dry.count('d')))
        told = re.search(r', (?:the last )?(\d+|all)(?: of them)? in a row$', facts['title'])
        if bool(told) != (longest >= 4) or (told and told.group(1) not in ('all', str(longest))):
            wrong.append((fips, facts['title'], longest))
        if facts['table']['rows'] != [[w, v] for w, v in zip(rain['weeks'], values)]:
            wrong.append((fips, 'the table differs from chart.json'))
    c.check('p30: dry weeks and the longest dry run match the weekly history', not wrong, wrong[:3])
