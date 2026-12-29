"""Read an STL, turn it, stand it on the plate, write it back."""
import math
import re
import struct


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


def turn(points, degrees):
    """Rotate about X, then Y, then Z, and drop the lowest point to the plate."""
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
    low = min(p[2] for p in points)
    return [(x, y, z - low) for x, y, z in points]


def size(points):
    return [round(max(p[i] for p in points) - min(p[i] for p in points), 2) for i in range(3)]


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
