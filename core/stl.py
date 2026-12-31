"""Read an STL, turn it, stand it on the plate, write it back."""
import math
import re
import struct
from collections import Counter


def read(path):
    data = path.read_bytes()
    if len(data) >= 84 and len(data) == 84 + 50 * struct.unpack_from("<I", data, 80)[0]:
        points = [p for t in struct.iter_unpack("<12fH", data[84:]) for p in (t[3:6], t[6:9], t[9:12])]
    else:
        number = rb"\s+([-+.\deE]+)"
        points = [tuple(map(float, m)) for m in re.findall(rb"vertex" + number * 3, data)]
    if not points or len(points) % 3 or not all(math.isfinite(v) for p in points for v in p):
        raise ValueError(f"{path.name} is not a readable STL")
    return points


def rotate(points, degrees):
    """Rotate about X, then Y, then Z, through the origin."""
    for axis, angle in enumerate(degrees):
        if angle:
            c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
            a, b = (axis + 1) % 3, (axis + 2) % 3
            turned = []
            for p in points:
                q = list(p)
                q[a], q[b] = c * p[a] - s * p[b], s * p[a] + c * p[b]
                turned.append(q)
            points = turned
    return points


def turn(points, degrees):
    """Rotate, and drop the lowest point to the plate."""
    points = rotate(points, degrees)
    low = min(p[2] for p in points)
    return [(x, y, z - low) for x, y, z in points]


def size(points):
    return [round(max(p[i] for p in points) - min(p[i] for p in points), 2) for i in range(3)]


def corner_keys(points):
    return [tuple(round(v, 4) + 0.0 for v in p) for p in points]  # the 0.0 turns -0.0 into 0.0


def closed(points):
    """Whether the triangles leave no opening: every edge is walked as often one way as the other."""
    keys, walked = corner_keys(points), Counter()
    for i in range(0, len(keys), 3):
        for a, b in ((0, 1), (1, 2), (2, 0)):
            a, b = keys[i + a], keys[i + b]
            walked[min(a, b), max(a, b)] += (a < b) - (b < a)
    return not any(walked.values())


def volume(points):
    """Below zero for the wall of a hollow."""
    return sum(a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0]) + a[2] * (b[0] * c[1] - b[1] * c[0])
               for a, b, c in zip(points[::3], points[1::3], points[2::3])) / 6


def pieces(points):
    """The triangles that hang together, by their corners: each skin apart, also that of a hollow."""
    parent, keys = {}, corner_keys(points)

    def top(key):
        while parent.setdefault(key, key) != key:
            parent[key] = key = parent[parent[key]]
        return key
    for i in range(0, len(keys), 3):
        for key in keys[i + 1:i + 3]:
            parent[top(key)] = top(keys[i])
    groups = {}
    for i in range(0, len(keys), 3):
        groups.setdefault(top(keys[i]), []).extend(points[i:i + 3])
    return list(groups.values())


def bodies(points):
    """The separate things an STL prints, each as its triangles. A closed hollow stays with the body around it."""
    groups = pieces(points)

    def box(group):
        return [(min(v), max(v)) for v in zip(*group)]
    solid = [(math.prod(b - a for a, b in box(g)), box(g), g) for g in groups if volume(g) > 0]
    for hollow in [g for g in groups if volume(g) <= 0]:
        inner = box(hollow)
        around = [s for s in solid if all(a <= c and d <= b for (a, b), (c, d) in zip(s[1], inner))]
        if around:
            min(around, key=lambda s: s[0])[2].extend(hollow)
    return [g for _, _, g in solid]


def across(points, axis, at):
    """Follow a line along the axis through a point, both ways, to where plastic begins or ends.
    Return the distance between those places, and whether there is plastic or a gap in between."""
    u, v = (axis + 1) % 3, (axis + 2) % 3
    # A hair to the side, so the line never runs exactly through an edge that two triangles share.
    pu, pv = at[u] + 1.37e-5, at[v] + 2.11e-5
    met = []  # (distance, +1 where the line leaves a body going up, -1 where it enters one)
    for i in range(0, len(points), 3):
        a, b, c = points[i:i + 3]
        area = (b[u] - a[u]) * (c[v] - a[v]) - (c[u] - a[u]) * (b[v] - a[v])
        if abs(area) < 1e-12:
            continue  # seen edge on
        s = ((pu - a[u]) * (c[v] - a[v]) - (c[u] - a[u]) * (pv - a[v])) / area
        t = ((b[u] - a[u]) * (pv - a[v]) - (pu - a[u]) * (b[v] - a[v])) / area
        if min(s, t, 1 - s - t) >= 0:
            met.append((a[axis] + s * (b[axis] - a[axis]) + t * (c[axis] - a[axis]) - at[axis], 1 if area > 0 else -1))
    if any(abs(away) < 1e-4 for away, _ in met):
        raise ValueError("the point lies on a surface. Move it into the hole or into the plastic")
    # How many bodies hold the point, counted from above and from below. Bodies may touch or overlap without being fused.
    depth = sum(side for away, side in met if away > 0)
    if depth < 0 or depth != -sum(side for away, side in met if away < 0):
        raise ValueError("the model is not closed here, so it cannot be measured")

    def end(way):
        count, ahead = depth, sorted((away * way, side * way) for away, side in met if away * way > 0)
        for k, (away, side) in enumerate(ahead):
            count -= side
            if (count > 0) != (depth > 0) and (k + 1 == len(ahead) or ahead[k + 1][0] - away > 1e-4):
                return away
        raise ValueError("no surface on both sides of the point")
    return end(1) + end(-1), "plastic" if depth else "gap"


def write(path, points):
    with path.open("wb") as f:
        f.write(bytes(80) + struct.pack("<I", len(points) // 3))
        for i in range(0, len(points), 3):
            # A zero normal tells readers to work it out from the corner order.
            f.write(struct.pack("<12fH", 0, 0, 0, *(v for p in points[i:i + 3] for v in p), 0))
