"""Build assets/odysseus/coast.json for the Odysseus page.

Takes Natural Earth 1:10m land (via the world-atlas TopoJSON), crops it to the
Troy-to-Sicily region, nudges Sicily (and the Egadi islands) west/south so the
Strait of Messina is wide enough to sail through, thins the points to about
one map pixel, and writes plain [lon, lat] rings.

Usage:
    curl -sSL -o land-10m.json https://cdn.jsdelivr.net/npm/world-atlas@2/land-10m.json
    python3 _scripts/odysseus_map.py land-10m.json assets/odysseus/coast.json
"""
import json
import sys

# keep in sync with odysseus.html
LON0, LON1, LAT0, LAT1 = 11.5, 28.5, 34.3, 42.6
# the Sicily group moves by this much (degrees) to widen the Strait of Messina
SICILY_SHIFT = (-0.42, -0.07)
SICILY_BOX = (11.9, 15.7, 36.5, 38.35)   # rings entirely inside this box move
MIN_STEP = 0.004                          # ~1 px at the page's map scale


def decode(topo, name):
    sx, sy = topo["transform"]["scale"]
    tx, ty = topo["transform"]["translate"]
    arcs = []
    for a in topo["arcs"]:
        x = y = 0
        pts = []
        for dx, dy in a:
            x += dx
            y += dy
            pts.append((x * sx + tx, y * sy + ty))
        arcs.append(pts)

    def arc(i):
        return arcs[i] if i >= 0 else arcs[~i][::-1]

    rings = []

    def walk(g):
        if g["type"] == "Polygon":
            for r in g["arcs"]:
                rings.append([p for i in r for p in arc(i)])
        elif g["type"] == "MultiPolygon":
            for poly in g["arcs"]:
                for r in poly:
                    rings.append([p for i in r for p in arc(i)])
        elif g["type"] == "GeometryCollection":
            for c in g["geometries"]:
                walk(c)

    walk(topo["objects"][name])
    return rings


def clip(ring, lo, hi, axis, keep_above):
    """One Sutherland-Hodgman pass against a vertical/horizontal line."""
    edge = lo if keep_above else hi

    def inside(p):
        return p[axis] >= edge if keep_above else p[axis] <= edge

    def cross(a, b):
        t = (edge - a[axis]) / (b[axis] - a[axis])
        q = [a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])]
        q[axis] = edge
        return tuple(q)

    out = []
    for i, cur in enumerate(ring):
        prev = ring[i - 1]
        if inside(cur):
            if not inside(prev):
                out.append(cross(prev, cur))
            out.append(cur)
        elif inside(prev):
            out.append(cross(prev, cur))
    return out


def clip_box(ring):
    m = 0.05  # small margin so clipped edges sit just off-screen
    for axis, lo, hi in ((0, LON0 - m, LON1 + m), (1, LAT0 - m, LAT1 + m)):
        ring = clip(ring, lo, hi, axis, True)
        if not ring:
            return []
        ring = clip(ring, lo, hi, axis, False)
        if not ring:
            return []
    return ring


def main(src, dst):
    rings = decode(json.load(open(src)), "land")
    out = []
    for r in rings:
        xs = [p[0] for p in r]
        ys = [p[1] for p in r]
        if max(xs) < LON0 - 1 or min(xs) > LON1 + 1 or max(ys) < LAT0 - 1 or min(ys) > LAT1 + 1:
            continue
        r = clip_box(r)
        if len(r) < 3:
            continue
        a0, a1, b0, b1 = SICILY_BOX
        if all(a0 <= x <= a1 and b0 <= y <= b1 for x, y in r):
            r = [(x + SICILY_SHIFT[0], y + SICILY_SHIFT[1]) for x, y in r]
        thin = [r[0]]
        for p in r[1:]:
            if abs(p[0] - thin[-1][0]) + abs(p[1] - thin[-1][1]) >= MIN_STEP:
                thin.append(p)
        if len(thin) >= 3:
            out.append([[round(x, 3), round(y, 3)] for x, y in thin])
    json.dump(out, open(dst, "w"), separators=(",", ":"))
    print(f"{len(out)} rings, {sum(map(len, out))} points -> {dst}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
