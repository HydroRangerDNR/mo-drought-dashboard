"""Draws the app icons of the site (site/icons/): the outline of Missouri in white on navy, with a small drought-yellow
sun in the empty corner north of St. Louis.

    python3 tools/make_icons.py [path to an outline GeoJSON]

The outline comes from the state outline the pipeline writes (site/data/outline.geojson, the default). It is
simplified and written into the source drawings, icons/icon.svg (rounded square, also the browser tab icon) and
icons/maskable.svg (full square, with the drawing inside the safe zone that Android may crop to a circle), and the
PNG sizes are drawn from the same shapes with Pillow:
    icon-192.png, icon-512.png   rounded square (manifest "any")
    maskable-512.png             full square (manifest "maskable")
    apple-touch-icon.png         180 x 180 full square (iOS rounds the corners itself)
Run it again only to change the drawing; the files it writes are kept in the repository.
"""
import json
import math
import os
import sys

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(HERE, '..', 'site')
OUT = os.path.join(SITE, 'icons')

NAVY = '#1E3A62'
WHITE = '#FFFFFF'
YELLOW = '#FFD84A'
LAT0 = 38.4  # middle of Missouri, for an equal-looking east-west scale


def outline_rings(path):
    """The outer rings of the outline's polygons, as (longitude, latitude) lists."""
    with open(path, encoding='utf-8') as f:
        data = json.load(f)
    rings = []
    for feature in data['features']:
        geometry = feature['geometry']
        polygons = [geometry['coordinates']] if geometry['type'] == 'Polygon' else geometry['coordinates']
        rings.extend(polygon[0] for polygon in polygons)
    return rings


def simplify(points, tolerance):
    """Douglas-Peucker line simplification."""
    if len(points) < 3:
        return points
    (x1, y1), (x2, y2) = points[0], points[-1]
    length = math.hypot(x2 - x1, y2 - y1) or 1e-12
    far, index = 0.0, 0
    for i in range(1, len(points) - 1):
        x, y = points[i]
        d = abs((x2 - x1) * (y1 - y) - (x1 - x) * (y2 - y1)) / length
        if d > far:
            far, index = d, i
    if far <= tolerance:
        return [points[0], points[-1]]
    return simplify(points[:index + 1], tolerance)[:-1] + simplify(points[index:], tolerance)


def simplify_ring(ring, tolerance):
    """A closed ring starts and ends on the same point, which the line test above cannot use: split it at the point
    farthest from the start and simplify the two halves."""
    x0, y0 = ring[0]
    far = max(range(len(ring)), key=lambda i: math.hypot(ring[i][0] - x0, ring[i][1] - y0))
    return simplify(ring[:far + 1], tolerance)[:-1] + simplify(ring[far:], tolerance)


def shapes(rings):
    """The rings projected to a 0..1 box (y down), keeping the state's proportions, simplified."""
    k = math.cos(math.radians(LAT0))
    projected = [[(lon * k, -lat) for lon, lat in ring] for ring in rings]
    xs = [x for ring in projected for x, _ in ring]
    ys = [y for ring in projected for _, y in ring]
    x0, y0 = min(xs), min(ys)
    size = max(max(xs) - x0, max(ys) - y0)
    boxed = [[((x - x0) / size, (y - y0) / size) for x, y in ring] for ring in projected]
    # Keep only rings big enough to see at icon size (drops tiny river islands).
    big = [ring for ring in boxed if (max(p[0] for p in ring) - min(p[0] for p in ring)) > 0.02]
    return [simplify_ring(ring, 0.0025) for ring in big], (max(xs) - x0) / size, (max(ys) - y0) / size


def layout(canvas, inset, rings, width, height):
    """Places the state in a canvas: `inset` is the margin on each side, as a share of the canvas."""
    room = canvas * (1 - 2 * inset)
    scale = room / max(width, height)
    left = (canvas - width * scale) / 2
    top = (canvas - height * scale) / 2 + canvas * 0.02
    placed = [[(left + x * scale, top + y * scale) for x, y in ring] for ring in rings]
    # The sun: in the empty corner north of St. Louis, east of the state's northeast corner.
    sun = (left + width * scale * 0.94, top + height * scale * 0.09, canvas * 0.07)
    return placed, sun


def svg(canvas, rounded, inset, rings, width, height):
    placed, (sx, sy, sr) = layout(canvas, inset, rings, width, height)
    path = ' '.join('M' + ' L'.join(f'{x:.1f} {y:.1f}' for x, y in ring) + ' Z' for ring in placed)
    corner = f' rx="{canvas * 0.2:.0f}"' if rounded else ''
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {canvas} {canvas}" width="{canvas}" height="{canvas}">'
            f'<rect width="{canvas}" height="{canvas}"{corner} fill="{NAVY}"/>'
            f'<circle cx="{sx:.1f}" cy="{sy:.1f}" r="{sr:.1f}" fill="{YELLOW}"/>'
            f'<path d="{path}" fill="{WHITE}"/></svg>\n')


def png(size, rounded, inset, rings, width, height, name):
    """Draws at four times the size and scales down, for smooth edges."""
    big = size * 4
    image = Image.new('RGBA', (big, big), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    if rounded:
        draw.rounded_rectangle([0, 0, big - 1, big - 1], radius=round(big * 0.2), fill=NAVY)
    else:
        draw.rectangle([0, 0, big, big], fill=NAVY)
    placed, (sx, sy, sr) = layout(big, inset, rings, width, height)
    draw.ellipse([sx - sr, sy - sr, sx + sr, sy + sr], fill=YELLOW)
    for ring in placed:
        draw.polygon(ring, fill=WHITE)
    image = image.resize((size, size), Image.LANCZOS)
    if not rounded:
        image = image.convert('RGB')
    image.save(os.path.join(OUT, name), optimize=True)


def main():
    source = sys.argv[1] if len(sys.argv) > 1 else os.path.join(SITE, 'data', 'outline.geojson')
    rings, width, height = shapes(outline_rings(source))
    os.makedirs(OUT, exist_ok=True)
    # "any" icons: the drawing fills most of the rounded square. Maskable: inside the central 80% safe zone.
    with open(os.path.join(OUT, 'icon.svg'), 'w', encoding='utf-8') as f:
        f.write(svg(512, True, 0.14, rings, width, height))
    with open(os.path.join(OUT, 'maskable.svg'), 'w', encoding='utf-8') as f:
        f.write(svg(512, False, 0.22, rings, width, height))
    png(192, True, 0.14, rings, width, height, 'icon-192.png')
    png(512, True, 0.14, rings, width, height, 'icon-512.png')
    png(512, False, 0.22, rings, width, height, 'maskable-512.png')
    png(180, False, 0.16, rings, width, height, 'apple-touch-icon.png')
    print(f'wrote icon.svg, maskable.svg and 4 PNG files to {os.path.normpath(OUT)}')


if __name__ == '__main__':
    main()
