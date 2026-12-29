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


def write(path, points):
    with path.open("wb") as f:
        f.write(bytes(80) + struct.pack("<I", len(points) // 3))
        for i in range(0, len(points), 3):
            # A zero normal tells readers to work it out from the corner order.
            f.write(struct.pack("<12fH", 0, 0, 0, *(v for p in points[i:i + 3] for v in p), 0))
