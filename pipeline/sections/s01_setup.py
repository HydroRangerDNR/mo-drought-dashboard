import base64
import datetime as dt
import html
import io
import json
import math
import os
import re
import struct
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import requests
from matplotlib.path import Path as MplPath
from PIL import Image

CENTRAL = ZoneInfo("America/Chicago")
RUN_STARTED = dt.datetime.now(dt.timezone.utc)
RUN_ID = RUN_STARTED.strftime("%Y%m%d%H%M%S")
TODAY = RUN_STARTED.astimezone(CENTRAL).date()
# GitHub version: the cache folder is pipeline/cache (kept between runs by GitHub Actions cache), or PIPELINE_CACHE.
CACHE_DIR = os.environ.get("PIPELINE_CACHE") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cache")
os.makedirs(CACHE_DIR, exist_ok=True)
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "MoDNR-Missouri-Drought-Dashboard/K (GitHub site; https://github.com/HydroRangerDNR/mo-drought-dashboard)"})
MO_BBOX = (-95.80, 35.95, -89.05, 40.65)   # lon/lat box around Missouri
NOAA_TIMEOUT = 30                          # seconds per NOAA map-service request; healthy answers take under 5
NA = "Not available"                       # shown wherever a value is missing, never "None" or "NaN"


def log(*parts):
    print(time.strftime("%H:%M:%S"), *parts, flush=True)


# ---------------------------------------------------------------- web requests
# Which agency runs each web host, so an outage can be named in plain words in the run summary.
SERVICE_NAMES = {"noaa.gov": "NOAA", "unl.edu": "U.S. Drought Monitor", "usgs.gov": "USGS", "rcc-acis.org": "RCC-ACIS",
                 "census.gov": "Census Bureau", "googleapis.com": "Drought.gov"}


class ServiceUnavailable(RuntimeError):
    """A federal service did not answer (server error, rate limit, timeout or no connection): an outage upstream, not
    a fault in this notebook. The run summary reports it as a WARN and the next run tries again."""

    def __init__(self, url, detail):
        host = urlparse(url).netloc
        self.service = next((name for end, name in SERVICE_NAMES.items() if host.endswith(end)), host)
        super().__init__(f"{url} failed: {detail}")


def http_get(url, params=None, headers=None, expect="json", tries=3, timeout=90):
    """GET with retries, because federal services often drop a single request. ArcGIS services report some errors
    as {"error": ...} with HTTP 200; those are retried too. A request the service refuses (HTTP 400-499 other than
    429) is a fault in the request and is raised at once as ValueError."""
    last = None
    for attempt in range(tries):
        try:
            r = SESSION.get(url, params=params, headers=headers, timeout=timeout)
            if r.status_code == 200 and expect == "json":
                data = r.json()
                if not (isinstance(data, dict) and "error" in data):
                    return data
                last = f"service error: {str(data['error'])[:150]}"
            elif r.status_code == 200:
                return r.text if expect == "text" else r.content
            else:
                last = f"HTTP {r.status_code}: " + " ".join(re.sub(r"<[^>]+>", " ", r.text).split())[:150]
                if r.status_code not in (429, 500, 502, 503, 504):
                    raise ValueError(f"{url} refused the request: {last}")
        except (requests.RequestException, json.JSONDecodeError) as e:
            last = str(e)[:200]
        time.sleep(5 * (attempt + 1))
    raise ServiceUnavailable(url, last)


def http_post_json(url, body, tries=3, timeout=180):
    """POST a JSON body with retries."""
    last = None
    for attempt in range(tries):
        try:
            r = SESSION.post(url, json=body, timeout=timeout)
            if r.status_code == 200:
                return r.json()
            last = f"HTTP {r.status_code}: " + " ".join(re.sub(r"<[^>]+>", " ", r.text).split())[:150]
        except (requests.RequestException, json.JSONDecodeError) as e:
            last = str(e)[:200]
        time.sleep(5 * (attempt + 1))
    raise ServiceUnavailable(url, last)


def parallel(fn, items, workers=8):
    """Run fn on every item at once; returns [(item, result or the exception)] so one bad request never stops the rest."""
    def safe(x):
        try:
            return x, fn(x)
        except Exception as e:
            return x, e
    with ThreadPoolExecutor(max_workers=workers) as ex:
        return list(ex.map(safe, items))


# ---------------------------------------------------------------- cache files
def cache_path(name):
    return os.path.join(CACHE_DIR, name)


def load_cache(name, max_age_days=None):
    """A cached JSON file, or None if it is missing, unreadable or older than max_age_days."""
    p = cache_path(name)
    if not os.path.exists(p):
        return None
    if max_age_days is not None and (time.time() - os.path.getmtime(p)) / 86400 > max_age_days:
        return None
    try:
        with open(p) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def save_cache(name, obj):
    with open(cache_path(name), "w") as f:
        json.dump(obj, f)


# ---------------------------------------------------------------- wording for dates and numbers
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]


def to_date(v):
    """ISO text, date or datetime -> date."""
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    return dt.date.fromisoformat(str(v)[:10])


def day_text(d):
    """'Dec 8'."""
    d = to_date(d)
    return f"{d:%b} {d.day}"


def time_text(t):
    """'7:12 AM' in Central time."""
    t = t.astimezone(CENTRAL)
    return f"{t.hour % 12 or 12}:{t.minute:02d} {'AM' if t.hour < 12 else 'PM'}"


def range_text(d1, d2):
    """'Dec 13-17', or 'Nov 29-Dec 3' across months."""
    d1, d2 = to_date(d1), to_date(d2)
    return f"{day_text(d1)}-{d2.day}" if d1.month == d2.month else f"{day_text(d1)}-{day_text(d2)}"


def part_of_month(d):
    """'early September', 'mid-November', 'late October'."""
    d = to_date(d)
    part = "early " if d.day <= 10 else "mid-" if d.day <= 20 else "late "
    return part + MONTHS[d.month - 1]


def ordinal(n):
    n = int(round(n))
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and not math.isnan(v)


def inches(v):
    return f"{v:.2f} in" if is_num(v) else NA


def flow_text(q):
    """Streamflow with sensible digits: 1.29, 47.5, 1,240."""
    return f"{q:.2f}" if q < 10 else f"{q:.1f}" if q < 100 else f"{round(q):,}"


def esc(s):
    return html.escape(str(s), quote=True)


def stable_id(name):
    """The same id on every run, so the dashboard keeps its element ids (and links into it keep working)."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "mo-drought-dashboard-k/" + name))


# ---------------------------------------------------------------- map geometry (lon/lat in, Web Mercator out)
def to_merc(lon, lat):
    x = lon * 20037508.34 / 180.0
    y = math.log(math.tan((90 + max(min(lat, 89.9), -89.9)) * math.pi / 360.0)) / (math.pi / 180.0) * 20037508.34 / 180.0
    return x, y


def rings_to_merc(rings):
    return {"rings": [[list(to_merc(x, y)) for x, y in r] for r in rings], "spatialReference": {"wkid": 102100}}


def ring_area(ring):
    return sum(ring[i][0] * ring[i + 1][1] - ring[i + 1][0] * ring[i][1] for i in range(len(ring) - 1)) / 2.0


def ring_centroid(ring):
    a = ring_area(ring)
    if abs(a) < 1e-12:
        return sum(p[0] for p in ring) / len(ring), sum(p[1] for p in ring) / len(ring)
    cx = cy = 0.0
    for i in range(len(ring) - 1):
        f = ring[i][0] * ring[i + 1][1] - ring[i + 1][0] * ring[i][1]
        cx += (ring[i][0] + ring[i + 1][0]) * f
        cy += (ring[i][1] + ring[i + 1][1]) * f
    return cx / (6 * a), cy / (6 * a)


def points_in_rings(rings, xs, ys):
    """Even-odd point-in-polygon test for many points at once."""
    pts = np.column_stack([np.asarray(xs, float), np.asarray(ys, float)])
    inside = np.zeros(len(pts), dtype=bool)
    for ring in rings:
        if len(ring) >= 4:
            inside ^= MplPath(np.asarray(ring)[:, :2]).contains_points(pts)
    return inside


def simplify(ring, tol):
    """Douglas-Peucker simplification of one closed ring, to keep hosted shapes small."""
    pts = ring[:-1] if ring[0] == ring[-1] else ring[:]
    if len(pts) < 8:
        return ring

    def dp(seg):
        if len(seg) < 3:
            return seg
        (x1, y1), (x2, y2) = seg[0][:2], seg[-1][:2]
        norm = math.hypot(x2 - x1, y2 - y1) or 1e-12
        dists = [abs((y2 - y1) * p[0] - (x2 - x1) * p[1] + x2 * y1 - y2 * x1) / norm for p in seg[1:-1]]
        i = int(np.argmax(dists)) + 1
        if dists[i - 1] > tol:
            return dp(seg[:i + 1])[:-1] + dp(seg[i:])
        return [seg[0], seg[-1]]

    half = len(pts) // 2
    out = dp(pts[:half + 1])[:-1] + dp(pts[half:] + [pts[0]])
    return out + [out[0]] if len(out) >= 3 else ring


def clip_ring(ring, box):
    """Clip one ring to a lon/lat rectangle (Sutherland-Hodgman); good enough for display."""
    x0, y0, x1, y1 = box

    def clip(pts, inside, cross):
        out = []
        for i in range(len(pts)):
            cur, prev = pts[i], pts[i - 1]
            if inside(cur):
                if not inside(prev):
                    out.append(cross(prev, cur))
                out.append(cur)
            elif inside(prev):
                out.append(cross(prev, cur))
        return out

    def at_x(a, b, x):
        t = (x - a[0]) / ((b[0] - a[0]) or 1e-12)
        return [x, a[1] + t * (b[1] - a[1])]

    def at_y(a, b, y):
        t = (y - a[1]) / ((b[1] - a[1]) or 1e-12)
        return [a[0] + t * (b[0] - a[0]), y]

    pts = [list(p[:2]) for p in (ring[:-1] if ring[0] == ring[-1] else ring)]
    for inside, cross in ((lambda p: p[0] >= x0, lambda a, b: at_x(a, b, x0)),
                          (lambda p: p[0] <= x1, lambda a, b: at_x(a, b, x1)),
                          (lambda p: p[1] >= y0, lambda a, b: at_y(a, b, y0)),
                          (lambda p: p[1] <= y1, lambda a, b: at_y(a, b, y1))):
        if not pts:
            return None
        pts = clip(pts, inside, cross)
    return pts + [pts[0]] if len(pts) >= 3 else None


# ---------------------------------------------------------------- the 0.05-degree map grid
# Gridded sources (soil moisture, evaporative demand) and NOAA's picture-only map services are read onto one grid of
# 0.05-degree cells (about 5 km). Each row of equal cells becomes one rectangle in the hosted "Map views" layer.
GRID_STEP = 0.05
GRID_BOX = (MO_BBOX[0] - 0.3, MO_BBOX[1] - 0.3, MO_BBOX[2] + 0.3, MO_BBOX[3] + 0.3)
GRID_LONS = np.arange(GRID_BOX[0] + GRID_STEP / 2, GRID_BOX[2], GRID_STEP)
GRID_LATS = np.arange(GRID_BOX[3] - GRID_STEP / 2, GRID_BOX[1], -GRID_STEP)


def grid_to_rects(grid):
    """[[class index or -1]] -> [(class, ring)]: equal neighbors in a row merge into one rectangle."""
    rects = []
    for r, row in enumerate(grid):
        top = float(GRID_LATS[r] + GRID_STEP / 2)
        bot = top - GRID_STEP
        c = 0
        while c < len(row):
            c2 = c
            while c2 + 1 < len(row) and row[c2 + 1] == row[c]:
                c2 += 1
            if row[c] >= 0:
                left, right = float(GRID_LONS[c] - GRID_STEP / 2), float(GRID_LONS[c2] + GRID_STEP / 2)
                rects.append((int(row[c]), [[left, top], [right, top], [right, bot], [left, bot], [left, top]]))
            c = c2 + 1
    return rects


def noaa_legend(url, sub):
    """[(label, '#RRGGBB')] for one sublayer of a NOAA map service, read from the swatch pictures in its legend."""
    layers = http_get(url + "/legend", {"f": "json"}, timeout=NOAA_TIMEOUT, tries=2).get("layers")
    if not layers:
        raise RuntimeError(f"{url}/legend returned no layers")
    out = []
    for x in next((l["legend"] for l in layers if l["layerId"] == sub), []):
        if not x.get("imageData") or "missing" in (x.get("label") or "").lower():
            continue
        im = Image.open(io.BytesIO(base64.b64decode(x["imageData"]))).convert("RGBA")
        r, g, b, a = im.getpixel((im.width // 2, im.height // 2))
        if a >= 100:   # transparent classes (for example "Less than 0.01") draw nothing
            out.append((x.get("label") or "", f"#{r:02X}{g:02X}{b:02X}"))
    return out


def noaa_picture_classes(url, sub, legend):
    """Download the service's own picture of one sublayer at one pixel per grid cell and match every pixel to the
    nearest legend color. Returns a grid of legend indexes (-1 = transparent or unmatched). Only `show:<sub>` is
    requested, because listing the parent groups would also draw their other children."""
    box = (GRID_LONS[0] - GRID_STEP / 2, GRID_LATS[-1] - GRID_STEP / 2, GRID_LONS[-1] + GRID_STEP / 2,
           GRID_LATS[0] + GRID_STEP / 2)
    png = http_get(url + "/export", {"bbox": ",".join(f"{v:.4f}" for v in box), "bboxSR": 4326, "imageSR": 4326,
                                     "size": f"{len(GRID_LONS)},{len(GRID_LATS)}", "layers": f"show:{sub}",
                                     "format": "png32", "transparent": "true", "dpi": 96, "f": "image"},
                   expect="bytes", timeout=NOAA_TIMEOUT, tries=2)
    im = np.asarray(Image.open(io.BytesIO(png)).convert("RGBA")).astype(float)
    if im.shape[:2] != (len(GRID_LATS), len(GRID_LONS)):
        raise RuntimeError(f"picture is {im.shape[1]}x{im.shape[0]}, expected {len(GRID_LONS)}x{len(GRID_LATS)}")
    pal = np.array([[int(c[i:i + 2], 16) for i in (1, 3, 5)] for _, c in legend], dtype=float)
    d = ((im[:, :, None, :3] - pal[None, None, :, :]) ** 2).sum(axis=3)
    cls = d.argmin(axis=2)
    cls[d.min(axis=2) > 40 ** 2] = -1      # drawn, but no legend color is close (blurred class edges)
    cls[im[:, :, 3] < 128] = -2            # nothing drawn here
    return cls


def shifted(g, dy, dx):
    """The grid moved by (dy, dx) cells, with -1 where nothing moved in."""
    out = np.full_like(g, -1)
    h, w = g.shape
    out[max(dy, 0):h + min(dy, 0), max(dx, 0):w + min(dx, 0)] = g[max(-dy, 0):h - max(dy, 0), max(-dx, 0):w - max(dx, 0)]
    return out


def fill_seams(grid, inside):
    """Fill thin unmatched seams inside Missouri: a cell with no class whose neighbors 1 or 2 cells away on both
    opposite sides (left-right, above-below or either diagonal) have classes takes the class of the first of them.
    Picture edges blur colors between classes, which would otherwise draw as white stair-step gaps; outer edges and
    blank areas (such as "equal chances") do not grow, because they have no class on one side."""
    g = np.array(grid)
    for d in (1, 2):
        for dy, dx in ((0, 1), (1, 0), (1, 1), (1, -1)):
            a, b = shifted(g, dy * d, dx * d), shifted(g, -dy * d, -dx * d)
            g = np.where((g == -1) & inside & (a >= 0) & (b >= 0), a, g)
    return g


def tile_classes(base, colors, z=7):
    """Drought.gov map tiles (zoom 7) read at every grid cell: the index of the nearest legend color, -1 if none is
    close or nothing is drawn."""
    n = 2 ** z
    tx0, ty0 = int((GRID_BOX[0] + 180) / 360 * n), int((1 - math.asinh(math.tan(math.radians(GRID_BOX[3]))) / math.pi) / 2 * n)
    tx1, ty1 = int((GRID_BOX[2] + 180) / 360 * n), int((1 - math.asinh(math.tan(math.radians(GRID_BOX[1]))) / math.pi) / 2 * n)
    mosaic = np.zeros((256 * (ty1 - ty0 + 1), 256 * (tx1 - tx0 + 1), 4), dtype=np.uint8)
    for i, x in enumerate(range(tx0, tx1 + 1)):
        for j, y in enumerate(range(ty0, ty1 + 1)):
            png = http_get(f"{base}/{z}/{x}/{y}.png", expect="bytes", timeout=60)
            mosaic[j * 256:(j + 1) * 256, i * 256:(i + 1) * 256] = np.asarray(Image.open(io.BytesIO(png)).convert("RGBA"))
    lon, lat = np.meshgrid(GRID_LONS, GRID_LATS)
    px = (((lon + 180) / 360 * n - tx0) * 256).astype(int)
    py = (((1 - np.arcsinh(np.tan(np.radians(lat))) / np.pi) / 2 * n - ty0) * 256).astype(int)
    rgba = mosaic[py, px].astype(float)
    pal = np.array([[int(c[i:i + 2], 16) for i in (1, 3, 5)] for c in colors], dtype=float)
    d = ((rgba[:, :, None, :3] - pal[None, None, :, :]) ** 2).sum(axis=3)
    return np.where((d.min(axis=2) < 45 ** 2) & (rgba[:, :, 3] > 200), d.argmin(axis=2), -1)


def label_range(label):
    """NOAA legend label -> (low, high): 'Greater than or equal to 10' -> (10, inf); '0.5 to 0.75' -> (0.5, 0.75);
    'Less than -16' -> (-inf, -16); a bare number such as '0.25' (WPC) -> (0.25, None)."""
    s = label.replace("(inches)", "").strip()
    nums = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", s)]
    if not nums:
        return None
    if s.lower().startswith("greater"):
        return nums[0], math.inf
    if s.lower().startswith("less"):
        return -math.inf, nums[0]
    return (nums[0], nums[1]) if len(nums) >= 2 else (nums[0], None)


# ---------------------------------------------------------------- design K: topics, map views, colors, labels
TOPICS = ["Drought", "Rain", "Streams", "Groundwater", "Outlook"]
# (topic, view key, button label), in button order. A topic opens on its first view.
VIEW_BUTTONS = [
    ("Drought", "dm", "Drought Monitor"), ("Drought", "soil", "Soil moisture"), ("Drought", "pdsi", "Palmer index"),
    ("Drought", "eddi", "Evaporative demand"),
    ("Rain", "p30", "30 days, % of normal"), ("Rain", "r7", "Last 7 days"), ("Rain", "d120", "120 days vs normal"),
    ("Rain", "qpf", "Next 7 days forecast"),
    ("Streams", "flow", "Streamflow vs normal"),
    ("Groundwater", "wlvl", "Level vs normal"), ("Groundwater", "wtr", "30-day trend"),
    ("Outlook", "c610p", "Precipitation, 6-10 days"), ("Outlook", "c814p", "Precipitation, 8-14 days"),
    ("Outlook", "c610t", "Temperature, 6-10 days"), ("Outlook", "c814t", "Temperature, 8-14 days"),
    ("Outlook", "haz", "Hazards, 3-7 days")]
VIEW_TOPIC = {key: topic for topic, key, _ in VIEW_BUTTONS}

DM_COLORS = ["#FFFF00", "#FCD37F", "#FFAA00", "#E60000", "#730000"]
DM_NAMES = ["D0 Abnormally dry", "D1 Moderate drought", "D2 Severe drought", "D3 Extreme drought", "D4 Exceptional drought"]
DM_WORDS = ["Abnormally dry", "Moderate drought", "Severe drought", "Extreme drought", "Exceptional drought"]
OUTLOOK_PRECIP = [("#A0652A", "Likely drier (50%+)"), ("#EAD8AE", "Leans drier (33-50%)"),
                  ("#D9D9D9", "Near normal or equal chances"), ("#9FD39A", "Leans wetter (33-50%)"),
                  ("#3E9A4F", "Likely wetter (50%+)")]
OUTLOOK_TEMP = [("#2C6AA8", "Likely colder (50%+)"), ("#A9C8E4", "Leans colder (33-50%)"),
                ("#D9D9D9", "Near normal or equal chances"), ("#E6B9CB", "Leans warmer (33-50%)"),
                ("#B8668A", "Likely warmer (50%+)")]
# Legend classes of every polygon map view: [(color, label)], 5 to 7 per view (design K, finding F31).
VIEW_CLASSES = {
    "dm": list(zip(DM_COLORS, DM_NAMES)),
    "soil": [("#6B3D08", "Driest 5%"), ("#A0652A", "5th-10th"), ("#CFA15F", "10th-20th"), ("#EAD8AE", "20th-30th"),
             ("#D9D9D9", "30th-70th (near normal)"), ("#9FD39A", "Wetter than 70th")],
    "pdsi": [("#6B3D08", "-4 or lower: extremely dry"), ("#A0652A", "-4 to -3: very dry"), ("#CFA15F", "-3 to -2: dry"),
             ("#EAD8AE", "-2 to -1: slightly dry"), ("#D9D9D9", "-1 to +1: near normal"),
             ("#9FD39A", "+1 to +2: slightly wet"), ("#3E9A4F", "+2 or higher: wet")],
    "eddi": [("#6B3D08", "Top 2% (extreme)"), ("#A0652A", "95th-98th"), ("#CFA15F", "90th-95th"),
             ("#EAD8AE", "80th-90th"), ("#D9D9D9", "Near normal"), ("#9FD39A", "Lower than normal")],
    "p30": [("#6B3D08", "Under 25%"), ("#A0652A", "25-50%"), ("#CFA15F", "50-75%"), ("#EAD8AE", "75-90%"),
            ("#D9D9D9", "90-110% (near normal)"), ("#9FD39A", "110-150%"), ("#3E9A4F", "Over 150%")],
    "r7": [("#EFEDE8", "None"), ("#D2E5F3", "0.01-0.25 in"), ("#A3C9E6", "0.25-0.5 in"), ("#5E9FD0", "0.5-1 in"),
           ("#2F73B3", "1-2 in"), ("#164E8A", "2 in or more")],
    "d120": [("#6B3D08", "4+ in below"), ("#A0652A", "2-4 in below"), ("#EAD8AE", "1-2 in below"),
             ("#D9D9D9", "Within 1 in"), ("#9FD39A", "1-2 in above"), ("#3E9A4F", "2-4 in above"),
             ("#1B6B34", "4+ in above")],
    "qpf": [("#EFEDE8", "Under 0.1 in"), ("#D2E5F3", "0.1-0.25 in"), ("#A3C9E6", "0.25-0.5 in"), ("#5E9FD0", "0.5-1 in"),
            ("#2F73B3", "1-2 in"), ("#164E8A", "2 in or more")],
    "c610p": OUTLOOK_PRECIP, "c814p": OUTLOOK_PRECIP, "c610t": OUTLOOK_TEMP, "c814t": OUTLOOK_TEMP,
    "haz": [("#8E7CC3", "Drought risk area (forecast; not a Drought Monitor category)")]}
SITE_CLASSES = [("#8C510A", "Much below normal"), ("#D8B365", "Below normal"), ("#41A35A", "Normal"),
                ("#6FB7E0", "Above normal"), ("#1F5FA8", "Much above normal"), ("#FFFFFF", "Not ranked")]
TREND_CLASSES = [("#1F5FA8", "Rising"), ("#BDBDBD", "Steady"), ("#8C510A", "Falling"), ("#FFFFFF", "Not enough data")]
NAVY, INK, INK2, LINE, RED = "#1E3A62", "#1F2F45", "#4C5868", "#EDF0F3", "#A91E23"
RED_RULE = "Red: driest 10% for the date, or half of normal rain or less."


def percentile_class(p):
    """USGS-style class for a percentile for the date; None = not ranked."""
    if not is_num(p):
        return "Not ranked"
    return ("Much below normal" if p < 10 else "Below normal" if p < 25 else "Normal" if p <= 75 else
            "Above normal" if p <= 90 else "Much above normal")