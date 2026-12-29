"""A version as a USDZ file, which an iPhone shows standing in the room at its true size."""
import math
import struct
import threading
from io import BytesIO
from zipfile import ZipFile, ZipInfo

from app import parts

MOST = 100_000  # triangles. As text that is about 15 MB, which a phone still opens
GAP = 8  # mm between the models of a part, as in shape() of app.js
one = threading.Lock()  # a million triangles take much memory
USDA = """#usda 1.0
(
    defaultPrim = "Part"
    metersPerUnit = 1
    upAxis = "Y"
)
def Xform "Part" (
    kind = "component"
)
{
    def Mesh "Shape" (
        prepend apiSchemas = ["MaterialBindingAPI"]
    )
    {
        uniform bool doubleSided = 1
        float3[] extent = [%s]
        int[] faceVertexCounts = [%s]
        int[] faceVertexIndices = [%s]
        normal3f[] normals = [%s] (
            interpolation = "vertex"
        )
        point3f[] points = [%s]
        uniform token subdivisionScheme = "none"
        rel material:binding = </Part/White>
    }
    def Material "White"
    {
        token outputs:surface.connect = </Part/White/Surface.outputs:surface>
        def Shader "Surface"
        {
            uniform token info:id = "UsdPreviewSurface"
            color3f inputs:diffuseColor = (0.85, 0.85, 0.82)
            float inputs:metallic = 0
            float inputs:roughness = 0.8
            token outputs:surface
        }
    }
}
"""


def corners(name, run):
    """The models of a version side by side, around the middle, in mm: the corners, and three numbers of them for each triangle."""
    parts.model(name, run, 0)  # refuses a name or version that is not there
    project = parts.folder_of(name)
    numbers, sides, x = {}, [], 0
    for n in range(len(parts.chosen(project, project / "runs" / run)["models"])):
        data = parts.model(name, run, n)
        points = [p for t in struct.iter_unpack("<12fH", memoryview(data)[84:]) for p in (t[3:6], t[6:9], t[9:12])]
        low, high = ([f(p[i] for p in points) for i in range(3)] for f in (min, max))
        by = x - low[0], -(low[1] + high[1]) / 2, -low[2]
        sides += [numbers.setdefault((a + by[0], b + by[1], c + by[2]), len(numbers)) for a, b, c in points]
        x += high[0] - low[0] + GAP
    middle = (x - GAP) / 2
    return [(a - middle, b, c) for a, b, c in numbers], sides


def coarser(points, sides, most):
    """At most so many triangles: corners in one cell of a grid become one, in their middle. The outer sizes stay exact."""
    low, high = ([f(p[i] for p in points) for i in range(3)] for f in (min, max))
    long, cells, found = max(h - w for w, h in zip(low, high)), 512, sides
    while len(found) > 3 * most:
        last = [max(1, round((h - w) / long * cells)) for w, h in zip(low, high)]
        spots, sums, place = {}, [], []
        for p in points:
            spot = tuple(round((v - w) / (h - w) * k) if h > w else 0 for v, w, h, k in zip(p, low, high, last))
            n = spots.setdefault(spot, len(spots))
            if n == len(sums):
                sums.append([0, 0, 0, 0])
            s = sums[n]
            s[0] += p[0]
            s[1] += p[1]
            s[2] += p[2]
            s[3] += 1
            place.append(n)
        kept = {}
        for i in range(0, len(sides), 3):
            t = place[sides[i]], place[sides[i + 1]], place[sides[i + 2]]
            if len(set(t)) == 3:
                kept.setdefault(tuple(sorted(t)), t)
        found = [n for t in kept.values() for n in t]
        cells *= min(0.9, math.sqrt(3 * most / max(1, len(found))))
    if found is sides:
        return points, sides
    return [tuple(w if at == 0 else h if at == k else v / s[3] for v, w, h, at, k in zip(s, low, high, spot, last)) for spot, s in zip(spots, sums)], found


def usda(points, sides):
    """The text of the scene: metres with Y up, from mm with Z up. A corner is shared only by triangles that lie the same way, so edges stay sharp."""
    def three(p, digits):
        return f"({p[0]:.{digits}f}, {p[2]:.{digits}f}, {-p[1]:.{digits}f})"
    shared, order = {}, []
    for i in range(0, len(sides), 3):
        a, b, c = (points[n] for n in sides[i:i + 3])
        u, v = [q - p for p, q in zip(a, b)], [q - p for p, q in zip(a, c)]
        way = u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]
        size = math.hypot(*way)
        if size:  # without a surface it has no side to light
            way = three([w / size for w in way], 2)
            order += [shared.setdefault((n, way), len(shared)) for n in sides[i:i + 3]]
    metres = [three([v / 1000 for v in p], 6) for p in points]
    box = [f([p[i] for p in points]) / 1000 for f in (min, max) for i in range(3)]
    extent = three((box[0], box[4], box[2]), 6), three((box[3], box[1], box[5]), 6)  # Y turns round, so its ends change places
    return USDA % (", ".join(extent), ", ".join(["3"] * (len(order) // 3)), ", ".join(map(str, order)), ", ".join(w for _, w in shared), ", ".join(metres[n] for n, _ in shared))


def usdz(text):
    """A zip without packing, whose file begins at a multiple of 64 bytes, as the format asks."""
    out, info = BytesIO(), ZipInfo("part.usda")
    pad = -(30 + len(info.filename) + 4) % 64
    info.extra = struct.pack("<HH", 0x1986, pad) + bytes(pad)
    with ZipFile(out, "w") as z:
        z.writestr(info, text)
    return out.getvalue()


def file(name, run):
    with one:
        return usdz(usda(*coarser(*corners(name, run), MOST)))
