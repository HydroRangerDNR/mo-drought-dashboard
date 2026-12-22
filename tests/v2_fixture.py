"""A small made-up data set for the v2 page framework, used until the pipeline writes the real files.

It adds two map views to the Drought topic of the real data: "fx_points" (a points view: twelve test points of every
shape, one of them outside Missouri with no county, and three reports stacked at one spot) and "fx_counties" (a
counties view: three classes and some counties with no class), each with a legend and a chart of its own: a monthly
line since 1895 with fifteen shaded drought spells (1,583 values, in a chart file of its own, meta.chart_files) and
yearly stacked bars since 1950. It also adds rail_lines.json lines for statewide and Boone County.
Every name says "Test" so a screenshot can never be taken for real data.

ui_smoke.py serves these in place of (or on top of) the real files with Playwright's request routing. To look at them
by hand, write them into a folder that a dev server lays over the site:
    python3 tests/v2_fixture.py <site/data folder> <output data folder>
"""
import json
import math
import os
import sys

POINTS_KEY = 'fx_points'
COUNTIES_KEY = 'fx_counties'

# name, longitude, latitude, county FIPS (None: outside Missouri), shape, color, size (pt)
_POINTS = [
    ('Test point Columbia', -92.33, 38.95, '29019', 'circle', '#E60000', 12),
    ('Test point Kansas City', -94.55, 39.05, '29095', 'square', '#FFAA00', 10),
    ('Test point Springfield', -93.29, 37.21, '29077', 'diamond', '#FCD37F', 12),
    ('Test point St. Louis', -90.24, 38.63, '29510', 'triangle-up', '#2F73B3', 11),
    ('Test point Cape Girardeau', -89.55, 37.31, '29031', 'triangle-down', '#730000', 11),
    ('Test point St. Joseph', -94.85, 39.77, '29021', 'circle', '#FFFF00', 9),
    ('Test point Kirksville', -92.58, 40.19, '29001', 'square', '#E60000', 9),
    ('Test point West Plains', -91.86, 36.73, '29091', 'diamond', '#FFAA00', 10),
    ('Test point Sedalia', -93.23, 38.70, '29159', 'circle', '#2F73B3', 10),
    ('Test point Rolla', -91.77, 37.95, '29161', 'triangle-up', '#FCD37F', 13),
    ('Test point Joplin', -94.51, 37.08, '29097', 'circle', '#730000', 10),
    ('Test point Bull Shoals (Arkansas)', -92.57, 36.36, None, 'square', '#FFFF00', 10),
]

CLASSES = [['#F2E6C2', 'Test low'], ['#E0A960', 'Test moderate'], ['#A9561E', 'Test high']]

# Fifteen shaded spells, as the "How rare is this" chart will have: some too close for both labels (one is left out),
# one month long (drawn 2 px wide), and spells with no label that continue the labeled spell before them.
MARKS = [
    {'from': '1901-06', 'to': '1901-09', 'label': '1901'},
    {'from': '1910-01', 'to': '1911-01', 'label': '1910'},
    {'from': '1913-07', 'to': '1913-07', 'label': '1913'},
    {'from': '1930-05', 'to': '1931-12', 'label': '1930s'},
    {'from': '1933-06', 'to': '1934-10', 'label': ''},
    {'from': '1936-04', 'to': '1936-12', 'label': ''},
    {'from': '1939-07', 'to': '1940-03', 'label': '1939'},
    {'from': '1953-06', 'to': '1957-03', 'label': '1954'},
    {'from': '1963-06', 'to': '1964-02', 'label': '1963'},
    {'from': '1976-06', 'to': '1977-03', 'label': '1976'},
    {'from': '1980-06', 'to': '1981-02', 'label': '1980'},
    {'from': '1988-05', 'to': '1989-04', 'label': '1988'},
    {'from': '2002-06', 'to': '2003-03', 'label': '2002'},
    {'from': '2012-05', 'to': '2013-01', 'label': '2012'},
    {'from': '2022-07', 'to': '2023-03', 'label': '2022'},
]

# Three reports from one station, at one spot (they page newest first in the pop-up).
STACKED = [('Test station Hartsburg, week 1', '2026-12-01'), ('Test station Hartsburg, week 3', '2026-12-15'),
           ('Test station Hartsburg, week 2', '2026-12-08')]
HARTSBURG = [-92.31, 38.70]

# The monthly chart comes from a file of its own (meta.chart_files), as long charts will.
LONG_CHART_FILE = 'charts/fx_long.json'


def points():
    features = []
    for i, (name, lon, lat, fips, shape, color, size) in enumerate(_POINTS):
        props = {
            'id': f'fx-{i + 1}',
            'name': name,
            'color': color,
            'shape': shape,
            'size': size,
            'hover_line': f'Test report · {shape.replace("-", " ")}',
            'kind_label': 'Test report',
            'lines': [f'Reported Dec {10 + i}, 2026', 'Conditions: test text only', 'Second line of test text'],
            'link': 'https://www.usgs.gov/',
            'link_text': 'Test link to usgs.gov',
        }
        if fips:
            props['fips'] = fips
        features.append({'type': 'Feature', 'geometry': {'type': 'Point', 'coordinates': [lon, lat]},
                         'properties': props})
    for i, (name, date) in enumerate(STACKED):
        features.append({'type': 'Feature', 'geometry': {'type': 'Point', 'coordinates': HARTSBURG}, 'properties': {
            'id': f'fx-station-{i + 1}', 'name': name, 'date': date, 'color': '#2F73B3', 'size': 10,
            'hover_line': f'Test report · {date}', 'kind_label': 'Test station report', 'lines': [f'Reported {date}'],
            'fips': '29019',
        }})
    return {'type': 'FeatureCollection', 'features': features}


def all_fips():
    """Every Missouri county FIPS code (odd numbers 001 to 229) and St. Louis City; an unused code matches nothing."""
    return [f'29{n:03d}' for n in range(1, 230, 2)] + ['29510']


def counties():
    fips = {}
    for code in all_fips():
        n = int(code[2:])
        fips[code] = None if n % 7 == 0 else (n * 7) % 3
    return {'classes': CLASSES, 'fips': fips}


def _monthly_series(seed):
    starts, values = [], []
    for year in range(1895, 2027):
        for month in range(1, 13):
            if (year, month) > (2026, 11):
                break
            t = (year - 1895) * 12 + month
            v = 2.4 * math.sin(t / 37.0 + seed) + 1.1 * math.sin(t / 5.3 + 2 * seed) + 0.4 * math.cos(t * 1.7)
            if 1953 <= year <= 1956 or year == 1980 or year == 2012:
                v -= 2.6
            starts.append(f'{year}-{month:02d}-01')
            values.append(round(v, 2))
    return starts, values


def charts():
    starts, statewide = _monthly_series(0.0)
    _, boone = _monthly_series(1.3)
    long_chart = {
        'type': 'line', 'x': 'month', 'marks': MARKS, 'weeks': starts,
        'series': [{'name': 'Test index', 'color': '#2F73B3'}],
        'places': {'29000': {'Test index': statewide}, '29019': {'Test index': boone}},
    }
    years = [f'{y}-01-01' for y in range(1950, 2026)]
    yearly = {
        'type': 'bar', 'x': 'year', 'weeks': years,
        'series': [{'name': 'Test moderate', 'color': '#E0A960'}, {'name': 'Test high', 'color': '#A9561E'}],
        'places': {
            '29000': {
                'Test moderate': [round(20 + 15 * math.sin(i / 4.0), 1) for i in range(len(years))],
                'Test high': [round(max(0.0, 12 * math.sin(i / 6.0 + 1)), 1) for i in range(len(years))],
            },
        },
    }
    return {'fx_long': long_chart, 'fx_years': yearly}


def _legend(title, rows):
    cells = ''.join(
        '<td style="padding:0 8px 0 0;white-space:nowrap;font-size:11.5px;line-height:1.15;vertical-align:middle">'
        f'<span style="display:inline-block;width:14px;height:14px;vertical-align:middle;'
        f'border:1px solid rgba(0,0,0,.28);background:{color}"></span>'
        f'<span style="margin-left:5px;vertical-align:middle">{label}</span></td>' for color, label in rows)
    return ('<div style="color:#1F2F45;line-height:1.2;white-space:nowrap;overflow:hidden">'
            f'<span style="font-size:13px;font-weight:600">{title}</span></div>'
            f'<table style="border-collapse:collapse;margin-top:4px;color:#1F2F45"><tr>{cells}</tr></table>')


def patch_meta(meta):
    meta = json.loads(json.dumps(meta))
    meta['view_buttons'] = meta['view_buttons'] + [
        {'topic': 'Drought', 'key': POINTS_KEY, 'label': 'Test points'},
        {'topic': 'Drought', 'key': COUNTIES_KEY, 'label': 'Test counties'},
    ]
    meta.setdefault('view_info', {}).update({
        # "probe": the test feature module (tests/fixtures/v2/probe.js), when the test serves it.
        POINTS_KEY: {'kind': 'points', 'file': f'views/{POINTS_KEY}.geojson', 'module': 'probe'},
        COUNTIES_KEY: {'kind': 'counties', 'file': f'views/{COUNTIES_KEY}.json'},
    })
    meta.setdefault('chart_view_data', {}).update({POINTS_KEY: 'fx_long', COUNTIES_KEY: 'fx_years'})
    meta.setdefault('chart_files', {}).update({'fx_long': LONG_CHART_FILE})
    return meta


def patch_legend(legend):
    legend = dict(legend)
    legend[POINTS_KEY] = _legend('Test points (fixture)', [(c, f'Test {s}') for _, _, _, _, s, c, _ in _POINTS[:5]])
    legend[COUNTIES_KEY] = _legend('Test counties (fixture)', CLASSES)
    return legend


def patch_chart(chart):
    """chart.json with the yearly fixture chart (the monthly one is in its own file, long_chart())."""
    chart = dict(chart)
    chart['fx_years'] = charts()['fx_years']
    return chart


def long_chart():
    return charts()['fx_long']


def rail_lines():
    return {
        '29000': ['Test rail line one for Missouri.', 'Test rail line two, with <b>bold</b> text.'],
        '29019': ['Test rail line for Boone County.'],
    }


def files(real_data):
    """All fixture files by their path under data/, from the real meta, legend and chart."""
    return {
        'meta.json': patch_meta(real_data['meta.json']),
        'legend.json': patch_legend(real_data['legend.json']),
        'chart.json': patch_chart(real_data['chart.json']),
        'rail_lines.json': rail_lines(),
        f'views/{POINTS_KEY}.geojson': points(),
        f'views/{COUNTIES_KEY}.json': counties(),
        LONG_CHART_FILE: long_chart(),
    }


if __name__ == '__main__':
    source, target = sys.argv[1], sys.argv[2]
    real = {name: json.load(open(os.path.join(source, name))) for name in ('meta.json', 'legend.json', 'chart.json')}
    for path, content in files(real).items():
        out = os.path.join(target, path)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, 'w') as f:
            json.dump(content, f)
    print(f'wrote {len(files(real))} files to {target}')
