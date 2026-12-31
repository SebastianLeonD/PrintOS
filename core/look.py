"""Look at models and put two of them together: straight rays through the triangles, read as plastic and air."""
import math
import operator
import re
import struct
import zlib
from array import array
from pathlib import Path

from core import stl

CELLS = 120_000  # rays for each direction or picture
FINEST = 0.1  # mm between rays
TOUCH = 0.01  # mm. Less than this into each other is how round sides are cut into flats, not a hit
TILE = 480  # pixels
WAYS = [(axis, way) for axis in range(3) for way in (1, -1)]
COLOURS = [(236, 236, 230), (120, 178, 214), (178, 206, 128), (214, 170, 206)]
BOTH = (214, 30, 60)  # cut plastic that belongs to two models at once
CUT = [(232, 126, 48), (28, 92, 148), (86, 122, 30), (140, 60, 130)]
PULL = 0.002  # mm. Corners are taken this much inside their own face, so that sides that slide along each other are no obstacle
PAPER, INK = (255, 255, 255), (52, 60, 58)


def rows(points, axis, grid, backs=True):
    """Each triangle as the rows of rays it meets: (triangle, row, first, end, height at first, rise for each ray, side).
    Side is 1 where a ray going up the axis leaves plastic, -1 where it enters. Triangles that share an edge
    work it out from the same two corners, so a ray through that edge meets exactly one of them.
    Without `backs` the triangles that face down the axis are left out."""
    u0, v0, step, nu, nv = grid
    au, av = (axis + 1) % 3, (axis + 2) % 3
    flat = [((p[au] - u0) / step, (p[av] - v0) / step, p[axis]) for p in points]
    ceil = math.ceil
    for t, (a, b, c) in enumerate(zip(flat[::3], flat[1::3], flat[2::3])):
        a1, b1, c1 = ceil(a[1]), ceil(b[1]), ceil(c[1])
        if a1 == b1 == c1:
            continue  # small, and between two rows
        a0, b0, c0 = ceil(a[0]), ceil(b[0]), ceil(c[0])
        if a0 == b0 == c0:
            continue
        first, end = max(0, min(a1, b1, c1)), min(nv, max(a1, b1, c1))
        area = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
        if not area or area < 0 and not backs:
            continue  # seen edge on, or from behind
        du = ((b[2] - a[2]) * (c[1] - a[1]) - (c[2] - a[2]) * (b[1] - a[1])) / area
        dv = ((b[0] - a[0]) * (c[2] - a[2]) - (c[0] - a[0]) * (b[2] - a[2])) / area
        edges = [(p, q) if p < q else (q, p) for p, q in ((a, b), (b, c), (c, a))]
        for j in range(first, end):
            met = [p[0] + (j - p[1]) * (q[0] - p[0]) / (q[1] - p[1]) for p, q in edges if (p[1] <= j) != (q[1] <= j)]
            if len(met) == 2:
                i, stop = max(0, math.ceil(min(met))), min(nu, math.ceil(max(met)))
                if i < stop:
                    yield 3 * t, j, i, stop, a[2] + (i - a[0]) * du + (j - a[1]) * dv, du, 1 if area > 0 else -1


def grid_over(low, high, cells=CELLS):
    """Rays over a rectangle. They start a crooked bit inside, so none runs along a flat side at a round number."""
    wide, tall = high[0] - low[0], high[1] - low[1]
    step = max(FINEST, math.sqrt(wide * tall / cells))
    return low[0] + 0.3717 * step, low[1] + 0.4331 * step, step, math.ceil(wide / step), math.ceil(tall / step)


def plastic(points, axis, grid):
    """For each ray the stretches of plastic, as {ray: [(from, to), ...]}, and how many rays found the model open."""
    met, nu = {}, grid[3]
    corners = [p[axis] for p in points]
    for t, j, i, stop, h, rise, side in rows(points, axis, grid):
        least, most = min(corners[t:t + 3]), max(corners[t:t + 3])
        for k in range(i, stop):  # a side seen nearly edge on would overshoot its own corners
            met.setdefault(j * nu + k, []).append((min(most, max(least, h + (k - i) * rise)), side))
    open_rays = 0
    for ray, hits in met.items():
        hits.sort()
        depth, least, start, found = 0, 0, None, []
        for height, side in hits:
            before, depth = depth, depth - side
            if height > hits[0][0] + 1e-4:
                least = min(least, before)
            if before <= 0 < depth:
                if found and height - found[-1][1] < 1e-4:
                    start = found.pop()[0]  # bodies that touch
                else:
                    start = height
            elif depth <= 0 < before:
                found.append((start, height))
        if depth or least < 0:  # below nothing: the skin is inside out
            open_rays, found = open_rays + 1, []
        met[ray] = found
    return met, open_rays


def box(points):
    return [min(v) for v in zip(*points)], [max(v) for v in zip(*points)]


def facing(points, axis, side, low, high):
    """The triangles that face up the axis (side 1) or down it, inside a rectangle across it: ((right, up, height) for each corner)."""
    u, v, found = (axis + 1) % 3, (axis + 2) % 3, []
    for p, q, r in zip(points[::3], points[1::3], points[2::3]):
        if (max(p[u], q[u], r[u]) < low[0] or min(p[u], q[u], r[u]) > high[0] or max(p[v], q[v], r[v]) < low[1] or min(p[v], q[v], r[v]) > high[1]):
            continue
        a, b = [y - x for x, y in zip(p, q)], [y - x for x, y in zip(p, r)]
        n = [a[k - 2] * b[k - 1] - a[k - 1] * b[k - 2] for k in range(3)]
        if n[axis] * side > 0.002 * math.hypot(*n):  # less is a side wall, which only slides past
            found.append(tuple((c[u], c[v], c[axis]) for c in (p, q, r)))
    return found


class Faces:
    """The triangles that face one way, found by where they lie across the axis."""

    def __init__(self, triangles, way):
        self.way, self.cells = way, {}
        self.low = [min((c[k] for t in triangles for c in t), default=0) for k in (0, 1)]
        high = [max((c[k] for t in triangles for c in t), default=0) for k in (0, 1)]
        many = max(4, min(96, math.isqrt(len(triangles))))
        self.wide = [max(high[k] - self.low[k], 1e-6) / many for k in (0, 1)]
        for p, q, r in triangles:
            area = (q[0] - p[0]) * (r[1] - p[1]) - (r[0] - p[0]) * (q[1] - p[1])
            first = min(c[2] * way for c in (p, q, r))
            (i0, j0), (i1, j1) = (self.cell(f(p[0], q[0], r[0]), f(p[1], q[1], r[1])) for f in (min, max))
            for i in range(i0, i1 + 1):
                for j in range(j0, j1 + 1):
                    self.cells.setdefault((i, j), []).append((first, p, q, r, area))
        for near in self.cells.values():
            near.sort(key=lambda t: t[0])

    def cell(self, x, y):
        return int((x - self.low[0]) // self.wide[0]), int((y - self.low[1]) // self.wide[1])

    def over(self, x, y, until=math.inf):
        """The heights of the faces over a place. Those that begin at `until` or further along the way are not looked at."""
        for first, p, q, r, area in self.cells.get(self.cell(x, y), ()):
            if first >= until:
                break
            s = ((x - p[0]) * (r[1] - p[1]) - (r[0] - p[0]) * (y - p[1])) / area
            t = ((q[0] - p[0]) * (y - p[1]) - (x - p[0]) * (q[1] - p[1])) / area
            if s >= 0 and t >= 0 and s + t <= 1:
                yield p[2] + s * (q[2] - p[2]) + t * (r[2] - p[2])


def corners_meet(movers, standing, best):
    """Rays leave room between them, and beside a slope that room is worth more play than there is. So the corners of one
    are held against the faces of the other: the first that is nearer than `best`, as (play, right, up, height), or None."""
    found, way = None, standing.way
    for corners in movers:
        middle = [sum(c[k] for c in corners) / 3 for k in range(3)]
        for c in corners:
            far = math.dist(c, middle)
            x, y, h = (a + (b - a) * min(1, PULL / far) for a, b in zip(c, middle)) if far else c
            for height in standing.over(x, y, math.inf if best is None else h * way + best):
                gap = (height - h) * way
                if gap >= -TOUCH and (best is None or gap < best):
                    best = max(0.0, gap)
                    found = best, x, y, h
    return found


def sharp_edges(points, low, high, u, v, axis):
    """The edges where two sides meet at more than 8 degrees, taken a little short at both ends. On rounder shapes the corners say enough.
    Returns those that can be met from above, and those from below: with a side that faces up the axis, or down it."""
    seen = {}
    for i in range(0, len(points), 3):
        t = points[i:i + 3]
        if max(p[u] for p in t) < low[0] or min(p[u] for p in t) > high[0] or max(p[v] for p in t) < low[1] or min(p[v] for p in t) > high[1]:
            continue
        a, b = [y - x for x, y in zip(t[0], t[1])], [y - x for x, y in zip(t[0], t[2])]
        n = [a[k - 2] * b[k - 1] - a[k - 1] * b[k - 2] for k in range(3)]
        if long := math.hypot(*n):
            keys = stl.corner_keys(t)
            for p, q in ((0, 1), (1, 2), (2, 0)):
                p, q = (p, q) if keys[p] < keys[q] else (q, p)
                seen.setdefault((keys[p], keys[q]), (t[p], t[q], []))[2].append([k / long for k in n])
    found = {1: [], -1: []}
    for p, q, sides in seen.values():
        if len(sides) != 2 or sum(map(operator.mul, *sides)) < 0.99:
            long = math.hypot(p[u] - q[u], p[v] - q[v])
            if long > 4 * PULL:  # else it stands along the axis
                f = PULL / long
                edge = tuple(tuple(x + (y - x) * f for x, y in zip(*((s[u], s[v], s[axis]) for s in ends))) for ends in ((p, q), (q, p)))
                for side in (1, -1):
                    if any(n[axis] * side > 0.002 for n in sides):
                        found[side].append(edge)
    return found


def edges_meet(mine, other, way, best, ends, starts):
    """Where an edge of the one crosses over an edge of the other, neither has a corner. As corners_meet. Edges also cross
    where parts only rest or slide on each other, so right beside the crossing the one must end and the other begin."""
    if not mine or not other:
        return None
    low = [min(p[k] for e in other for p in e) for k in (0, 1)]
    wide = [max(max(p[k] for e in other for p in e) - low[k], 1e-6) / 48 for k in (0, 1)]

    def cells(p, q):
        """The cells an edge runs through, column by column."""
        if p[0] > q[0]:
            p, q = q, p
        for i in range(max(0, int((p[0] - low[0]) // wide[0])), min(48, int((q[0] - low[0]) // wide[0])) + 1):
            ends = []
            for x in (low[0] + i * wide[0], low[0] + (i + 1) * wide[0]):
                f = min(1, max(0, (x - p[0]) / (q[0] - p[0]))) if q[0] > p[0] else len(ends)
                ends.append(int((p[1] + f * (q[1] - p[1]) - low[1]) // wide[1]))
            for j in range(max(0, min(ends)), min(48, max(ends)) + 1):
                yield i, j
    def real(p, q, r, s, at, gap):
        (a, b), (c, d) = ([(y - x) / math.hypot(e[0] - f[0], e[1] - f[1]) for x, y in zip(e[:2], f[:2])] for e, f in ((p, q), (r, s)))
        for dx, dy in ((a + c, b + d), (a - c, b - d), (c - a, d - b), (-a - c, -b - d)):  # into each of the four corners the crossing makes
            if long := math.hypot(dx, dy):
                x, y = at[0] + dx / long * PULL, at[1] + dy / long * PULL
                if any(abs(h - at[2]) < 1 and any(abs(g - at[2] - gap * way) < 1 and (g - h) * way > -1e-4 for g in starts.over(x, y)) for h in ends.over(x, y)):
                    return True
        return False
    table, found = {}, None
    for r, s in other:
        for cell in cells(r, s):
            table.setdefault(cell, []).append((min(r[2] * way, s[2] * way), r, s))
    for near in table.values():
        near.sort(key=lambda e: e[0])
    for p, q in mine:
        most = max(p[2] * way, q[2] * way)
        for cell in cells(p, q):
            for first, r, s in table.get(cell, ()):
                if best is not None and first - most >= best:
                    break
                d = (q[0] - p[0]) * (s[1] - r[1]) - (q[1] - p[1]) * (s[0] - r[0])
                if d:
                    f = ((r[0] - p[0]) * (s[1] - r[1]) - (r[1] - p[1]) * (s[0] - r[0])) / d
                    g = ((r[0] - p[0]) * (q[1] - p[1]) - (r[1] - p[1]) * (q[0] - p[0])) / d
                    if 0 <= f <= 1 and 0 <= g <= 1:
                        at = [x + f * (y - x) for x, y in zip(p, q)]
                        gap = (r[2] + g * (s[2] - r[2]) - at[2]) * way
                        if gap >= -TOUCH and (best is None or gap < best) and real(p, q, r, s, at, gap):
                            best = max(0.0, gap)
                            found = best, *at
    return found


def way_in(a, b, axis, far):
    """The first model comes straight along an axis, from `far` mm away to its place. Returns the stretches of that way on which
    it runs through the second, as (from, to, where most of it does), in mm still to go."""
    u, v = (axis + 1) % 3, (axis + 2) % 3
    (alow, ahigh), (blow, bhigh) = box(a), box(b)
    low, high = [max(alow[k], blow[k]) for k in (u, v)], [min(ahigh[k], bhigh[k]) for k in (u, v)]
    if low[0] >= high[0] or low[1] >= high[1]:
        return []
    grid, hits = grid_over(low, high), []
    (mine, bad), (other, worse) = plastic(a, axis, grid), plastic(b, axis, grid)
    if bad + worse > (len(mine) + len(other)) / 1000:
        raise ValueError("A model is not closed or is inside out, so its way in can't be followed")
    for ray in mine.keys() & other.keys():
        for a0, a1 in mine[ray]:
            for b0, b1 in other[ray]:
                start, end = sorted((x if far > 0 else -x) for x in (b0 - a1, b1 - a0))
                start, end = max(0, start + TOUCH), min(abs(far), end - TOUCH)
                if start < end:
                    hits.append((start, end))
    hits.sort()
    stretches = []
    for start, end in hits:
        if stretches and start <= stretches[-1][1] + TOUCH:
            stretches[-1][1] = max(stretches[-1][1], end)
            stretches[-1][2].append((start, end))
        else:
            stretches.append([start, end, [(start, end)]])
    told = []
    for start, end, parts in stretches:
        count, now, most, worst = sorted([(s, 1) for s, _ in parts] + [(e, -1) for _, e in parts]), 0, 0, start
        for i, (at, step) in enumerate(count):
            now += step
            if now > most:
                most, worst = now, (at + count[i + 1][0]) / 2
        told.append((end, start, worst))
    return told[::-1]


def together(a, b):
    """How two models sit: what they share, and for each of six ways how far the first can go before it touches."""
    (alow, ahigh), (blow, bhigh) = box(a), box(b)
    told = dict(shared=0.0, deepest=None, free={}, step=0.0)
    for axis in range(3):
        u, v = (axis + 1) % 3, (axis + 2) % 3
        low, high = [max(alow[k], blow[k]) for k in (u, v)], [min(ahigh[k], bhigh[k]) for k in (u, v)]
        nearest = {1: [], -1: []}
        if low[0] < high[0] and low[1] < high[1]:
            grid = grid_over(low, high)
            told["step"] = max(told["step"], grid[2])
            (mine, bad), (other, worse) = plastic(a, axis, grid), plastic(b, axis, grid)
            if bad + worse > (len(mine) + len(other)) / 1000:
                raise ValueError("A model is not closed or is inside out, so plastic and air can't be told apart. Export it again as one closed solid")

            def place(ray, height):
                at = [0.0] * 3
                at[axis], at[u], at[v] = height, grid[0] + ray % grid[3] * grid[2], grid[1] + ray // grid[3] * grid[2]
                return at
            shared, deepest = 0.0, None
            for ray in mine.keys() & other.keys():
                for a0, a1 in mine[ray]:
                    for b0, b1 in other[ray]:
                        both = min(a1, b1) - max(a0, b0)
                        if both > TOUCH:
                            shared += both
                            if not deepest or both > deepest[0]:
                                deepest = both, place(ray, max(a0, b0) + both / 2)
                        else:
                            way, gap, face = (1, b0 - a1, a1) if a0 + a1 < b0 + b1 else (-1, a0 - b1, a0)
                            nearest[way].append((max(0.0, gap), ray, face))
            if deepest and (not told["deepest"] or deepest[0] < told["deepest"][0]):  # the shortest way through is how deep it is
                told["deepest"], told["shared"] = (*deepest, axis), shared * grid[2] ** 2  # and there most rays go through
        edges = [sharp_edges(m, low, high, u, v, axis) if low[0] < high[0] and low[1] < high[1] else {1: [], -1: []} for m in (a, b)]
        for way in (1, -1):
            least = min(nearest[way], default=(0,))[0]
            alike = sorted((ray, face) for gap, ray, face in nearest[way] if gap < least + 0.005)  # one flat side meets many rays at once
            told["free"][axis, way] = (least, place(*alike[len(alike) // 2])) if alike else None
            if low[0] < high[0] and low[1] < high[1]:
                mine, other = facing(a, axis, way, low, high), facing(b, axis, -way, low, high)
                ends, starts = Faces(mine, -way), Faces(other, way)
                for movers, standing in ((mine, starts), (other, ends)):
                    best = told["free"][axis, way]
                    if met := corners_meet(movers, standing, best and best[0] - 0.005):
                        at = [0.0] * 3
                        at[u], at[v], at[axis] = met[1:]
                        told["free"][axis, way] = met[0], at
                best = told["free"][axis, way]
                if met := edges_meet(edges[0][way], edges[1][-way], way, best and best[0] - 0.005, ends, starts):
                    at = [0.0] * 3
                    at[u], at[v], at[axis] = met[1:]
                    told["free"][axis, way] = met[0], at
    return told


def lines(a, axis, at):
    """The plastic along one line through a point."""
    u, v = (axis + 1) % 3, (axis + 2) % 3
    found, bad = plastic(a, axis, (at[u] + 1.37e-5, at[v] + 2.11e-5, 1.0, 1, 1))
    if bad:
        raise ValueError(f"The model is not closed, or is inside out, along {'XYZ'[axis]} there, so it can't be measured")
    return found.get(0, [])


def levels(points, axis, most=8):
    """The flat faces square to an axis: (height, mm2, whether it faces up the axis), largest first, then by height."""
    areas = {}
    for i in range(0, len(points), 3):
        a, b, c = points[i:i + 3]
        if max(a[axis], b[axis], c[axis]) - min(a[axis], b[axis], c[axis]) < 1e-3:
            u, v = (axis + 1) % 3, (axis + 2) % 3
            area = ((b[u] - a[u]) * (c[v] - a[v]) - (c[u] - a[u]) * (b[v] - a[v])) / 2
            key = round(a[axis], 2) + 0.0, area > 0
            areas[key] = areas.get(key, 0) + abs(area)
    large = sorted(areas.items(), key=lambda f: -f[1])[:most]
    return sorted((height, area, up) for (height, up), area in large if area >= 1), len(areas)


def seen_from(points, turned, tilted):
    """Turn the model so that the eye looks down on it: from `turned` degrees round the plate and `tilted` above it.
    The result is (nearness, right, up), so that a ray along the first axis is a line of sight."""
    t, e = math.radians(turned), math.radians(tilted)
    ct, st, ce, se = math.cos(t), math.sin(t), math.cos(e), math.sin(e)
    return [((x * ct + y * st) * ce + z * se, y * ct - x * st, z * ce - (x * ct + y * st) * se) for x, y, z in points]


def draw(models, eye, window, cut=None, enough=lambda: False):
    """One square picture. `cut` is (axis, height, side) in the models' own mm: what lies on that side is left out."""
    turned, tilted = eye
    (left, low), wide = window
    step = wide / TILE
    grid = left + 0.3717 * step, low + 0.4331 * step, step, TILE, TILE
    near, colour, normals = array("d", [-math.inf]) * TILE ** 2, [PAPER] * TILE ** 2, [None] * TILE ** 2
    light = seen_from([(0.35, -0.5, 0.79)], 0, 0)[0]
    for m, points in enumerate(models):
        inside = bytearray(TILE ** 2)  # how much plastic the knife is in, for each pixel
        views = seen_from(points, turned, tilted)
        wall = math.inf
        if cut:  # looking square at the cut, it is one nearness for the whole picture
            axis, height, side = cut
            wall = height * side
        shades = {}
        for t, j, i, stop, h, rise, side in rows(views, 0, grid, backs=bool(cut)):
            if t not in shades:
                if enough():
                    raise TimeoutError("drawing took too long")
                a, b, c = points[t:t + 3]
                p, q = [y - x for x, y in zip(a, b)], [y - x for x, y in zip(a, c)]
                n = [p[k - 2] * q[k - 1] - p[k - 1] * q[k - 2] for k in range(3)]
                long = math.hypot(*n) or 1
                n = [k / long for k in n]
                bright = 0.62 + 0.38 * sum(x * y for x, y in zip(n, light))
                shades[t] = tuple(round(k * bright) for k in COLOURS[m % 4]), tuple(n)
            shade, normal = shades[t]
            for k in range(i, stop):
                away = h + (k - i) * rise
                pixel = j * TILE + k
                if away > wall:
                    inside[pixel] = (inside[pixel] + side) % 256
                elif near[pixel] < away and side > 0:
                    near[pixel], colour[pixel], normals[pixel] = away, shade, normal
        for pixel, depth in enumerate(inside):
            if depth:
                twice = near[pixel] == wall and isinstance(normals[pixel], int)
                near[pixel], colour[pixel], normals[pixel] = wall, BOTH if twice else CUT[m % 4], -1 if twice else m
    jump, out = max(0.6, 3 * step), bytearray()
    for j in reversed(range(TILE)):
        for i in range(TILE):
            pixel, ink = j * TILE + i, False
            for beside in ((pixel + 1) if i + 1 < TILE else pixel, (pixel + TILE) if j + 1 < TILE else pixel):
                f, g = normals[pixel], normals[beside]
                if f is not g and f != g:
                    ink = ink or not (isinstance(f, tuple) and isinstance(g, tuple) and sum(x * y for x, y in zip(f, g)) > 0.9)
                if isinstance(f, tuple) and isinstance(g, tuple) and near[pixel] - near[beside] > jump * 4:
                    ink = True
            out += bytes(INK if ink else colour[pixel])
    return out


def png(tiles, path):
    """Four pictures as one, two by two, with a line between them."""
    raw, row = bytearray(), TILE * 3
    for one, two in (tiles[:2], tiles[2:]):
        for y in range(TILE):
            raw += b"\0" + one[y * row:(y + 1) * row] + b"\x99" * 6 + two[y * row:(y + 1) * row]
        raw += (b"\0" + b"\x99" * (2 * row + 6)) * 2
    raw = raw[:-2 * (2 * row + 7)]

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 2 * TILE + 2, 2 * TILE + 2, 8, 2, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b""))


def middle(models):
    """Where to cut if nobody said: across X and across Y, through the middle of the largest body."""
    low, high = max((box(body) for points in models for body in stl.pieces(points)), key=lambda b: math.dist(*b))
    return [(low[k] + high[k]) / 2 for k in (0, 1)]


def square(models, eye, near=None):
    """The window that holds all of it, or 24 mm around one place."""
    seen = seen_from([near] if near else [p for m in models for p in m], *eye)
    wide = 24 if near else 1.08 * max(max(p[k] for p in seen) - min(p[k] for p in seen) for k in (1, 2))
    return [(max(p[k] for p in seen) + min(p[k] for p in seen)) / 2 - wide / 2 for k in (1, 2)], wide


# The half nearer to the eye goes: from the right at a cut across X, from the front across Y, from above across Z.
EYES = {0: (0, 0), 1: (-90, 0), 2: (-90, 90)}
SIDE = {0: 1, 1: -1, 2: 1}


def sheet(models, path, cuts=None, near=None, enough=lambda: False):
    """Four pictures: from above, from below and behind, and two cuts, close by if a place is given. Returns what each shows."""
    cuts = cuts or list(enumerate(middle(models)))
    views = [((-60, 30), None, "from the front right, above"), ((120, -30), None, "from behind, below")]
    for axis, height in cuts[:2]:
        views.append((EYES[axis], (axis, height, SIDE[axis]), f"cut at {'XYZ'[axis]} {height:.1f}, seen from {('+X', '-Y', '+Z')[axis]}"))
    tiles, said = [], []
    for where, (eye, cut, words) in zip(("top left", "top right", "bottom left", "bottom right"), views):
        window = square(models, eye, near if cut else None)
        tiles.append(draw(models, eye, window, cut, enough))
        said.append(f"{where}: {words}, {window[1]:.0f} mm wide")
    png(tiles, path)
    return said


def load(text):
    """The triangles of an STL or 3MF. FILE#2 is its second body, the largest first."""
    name, chosen, number = text.partition("#")
    path = Path(name).expanduser().resolve()
    if not path.is_file():
        raise ValueError(f"There is no {path}")
    if path.suffix.lower() not in (".stl", ".3mf"):
        raise ValueError(f"{path} is not an STL or 3MF file")
    if path.suffix.lower() == ".3mf":
        from app import add  # its reader takes the shapes of a strange file and nothing else
        points = [p for model in add.read(path, path.name, places=True)[0] for p in model]
    else:
        points = stl.read(path)
    if not all(stl.size(points)):
        raise ValueError(f"{path.name} is flat, so there is nothing to look at")
    if chosen:
        found = largest_first(points)
        if not re.fullmatch(r"[1-9]\d*", number) or int(number) > len(found):
            raise ValueError(f"{path.name} has {len(found)} separate bodies, so there is no #{number}")
        points = found[int(number) - 1]
    return path, points


def largest_first(points):
    """The separate lumps of plastic. Bodies that touch or overlap print as one, so they count as one."""
    lumps = []
    for body in stl.bodies(points):
        own, apart = box(body), []
        for lump in lumps:
            other = box(lump)
            beside = all(a <= d + 1e-4 and c <= b + 1e-4 for a, b, c, d in zip(*own, *other))
            if beside and (told := together(body, lump)) and (told["deepest"] or any(w and w[0] < 1e-4 for w in told["free"].values())):
                body = body + lump
                own = box(body)
            else:
                apart.append(lump)
        lumps = apart + [body]
    return sorted(lumps, key=lambda b: -abs(stl.volume(b)))


def warn(path, points):
    if not stl.closed(points):
        print(f"WARNING: {path.name} has openings between its triangles. Plastic and air can be told apart wrongly, so do not trust these numbers for a fit. "
              "Export it again as one closed solid")


def three(text, name):
    try:
        found = [float(v) for v in text.split(",")]
    except ValueError:
        found = []
    if len(found) != 3 or not all(math.isfinite(v) and abs(v) < 1e6 for v in found):
        raise ValueError(f"{name} needs three numbers, such as {name}=0,-12.5,3")
    return found


def cuts_of(texts):
    cuts = []
    for text in texts:
        found = re.fullmatch(r"([XYZ])=(-?\d+(?:\.\d+)?)", text.upper())
        if not found:
            raise ValueError("--cut needs an axis and a place on it, such as --cut Y=12.5")
        cuts.append(("XYZ".index(found[1]), float(found[2])))
    if len(cuts) > 2:
        raise ValueError("One picture holds two cuts")
    return cuts


def keep(path, name):
    """Where a picture goes: the view/ of the project the file belongs to, never inputs/ and never PrintOS itself."""
    home = next((p / "view" for p in reversed(path.parents) if (p / "project.json").is_file()), Path.home() / ".printos/drawings")
    if home.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError("Keep designs outside the PrintOS folder, which is public")
    home.mkdir(parents=True, exist_ok=True)
    return home / f"{name}.png"


def spot(at):
    return "(" + ", ".join(f"{v + 0.0:.1f}" for v in at) + ")"


def answer_look(args):
    loaded = [load(f) for f in args.files]
    models = [points for _, points in loaded]
    cuts = cuts_of(args.cut)
    low, high = box([p for m in models for p in m])
    for axis, height in cuts:
        if not low[axis] < height < high[axis]:
            raise ValueError(f"The cut misses: along {'XYZ'[axis]} this goes from {low[axis]:.1f} to {high[axis]:.1f}")
    if len(cuts) == 1:
        other = 1 if cuts[0][0] == 0 else 0
        cuts.append((other, middle(models)[other]))
    path = keep(loaded[0][0], "look " + " ".join(p.stem for p, _ in loaded)[:60])
    print("\n".join(sheet(models, path, cuts, args.near and three(args.near, "--near"))))
    print(f"Cut plastic is in a strong colour{', each model in its own' if len(models) > 1 else ''}. Open {path}")


def answer_measure(args):
    path, points = load(args.file)
    low, high = box(points)
    print(f"{path.name}: " + ", ".join(f"{n} {a:.2f} to {b:.2f} ({b - a:.2f} mm)" for n, a, b in zip("XYZ", low, high)))
    warn(path, points)
    found = largest_first(points)
    if len(found) > 1:
        print(f"{len(found)} separate bodies, largest first:")
        for i, body in enumerate(found[:12]):
            a, b = box(body)
            print(f"  #{i + 1}: {' x '.join(f'{q - p:.2f}' for p, q in zip(a, b))} mm, from {spot(a)} to {spot(b)}")
        if len(found) > 12:
            print(f"  and {len(found) - 12} smaller")
    if args.at:
        for text in args.at:
            at = three(text, "--at")
            print(f"Lines through {spot(at)}:")
            for axis in range(3):
                runs = lines(points, axis, at)
                inside = any(a <= at[axis] <= b for a, b in runs)
                shown = [f"plastic {a:.2f} to {b:.2f} ({b - a:.2f})" + (f", gap {runs[i + 1][0] - b:.2f}" if i + 1 < len(runs) else "") for i, (a, b) in enumerate(runs[:12])]
                print(f"  {'XYZ'[axis]}: " + ("the point is in plastic. " if inside else "the point is in air. ") + ("; ".join(shown) or "no plastic on this line")
                      + (f"; and {len(runs) - 12} more" if len(runs) > 12 else ""))
        return
    for axis in range(3):
        faces, count = levels(points, axis)
        if faces:
            print(f"Largest flat faces square to {'XYZ'[axis]}: " + ", ".join(f"{h:.2f} ({'+' if up else '-'}, {area:.0f} mm2)" for h, area, up in faces)
                  + (f", and {count - len(faces)} smaller" if count > len(faces) else ""))
    print("Walls and gaps along the three lines through a point: --at=X,Y,Z")


def answer_fits(args):
    (path, a), (other, b) = load(args.first), load(args.second)
    if args.turn is not None:
        a = stl.rotate(a, three(args.turn, "--turn"))
    if args.move is not None:
        a = [tuple(p + d for p, d in zip(point, three(args.move, "--move"))) for point in a]
    one, two = path.name + args.first.partition("#")[1] + args.first.partition("#")[2], other.name + "".join(args.second.partition("#")[1:])
    warn(path, a)
    warn(other, b)
    told = together(a, b)
    if not told["step"]:
        raise ValueError(f"{one} and {two} do not come beside each other anywhere. Export them in the places they have when put together, or use --move and --turn")
    ways = {f"{'+' if way > 0 else '-'}{'XYZ'[axis]}": told["free"][axis, way] for axis, way in WAYS}
    if told["deepest"]:
        deep, at, axis = told["deepest"]
        print(f"INTO EACH OTHER: about {told['shared']:.2f} mm3, {deep:.2f} mm deep along {'XYZ'[axis]}, near {spot(at)}")
    else:
        # Where it rests there is nothing to see, so the smallest real gap is shown.
        at = min((w for w in ways.values() if w), default=(0, None), key=lambda w: (w[0] <= TOUCH, w[0]))[1]
        print("No plastic in the same place, as far as the rays saw")
    print(f"How far {one} can go straight each way before it touches {two}:")
    for name, found in ways.items():
        print(f"  {name}: " + (("nothing else met" if told["deepest"] else "nothing met") if not found else f"{found[0]:.2f} mm, then near {spot(found[1])}"))
    if all(ways.values()):
        print("Held on all six sides. Right for a part that clicks in or is locked, and then something has to bend or turn on the way: see --from")
    print(f"Rays up to {told['step']:.2f} mm apart: a touch narrower than {1.5 * told['step']:.2f} mm can be missed, and less than {TOUCH} mm into each other counts as touching. These are the drawn shapes: "
          "how much larger or smaller they print, is not in here. Compare the play with what `search` says for this kind of joint.")
    if args.way:
        come = three(args.way, "--from")
        if sum(map(bool, come)) != 1:
            raise ValueError("--from is one straight way along X, Y or Z, such as --from=0,60,0. For a bent way run fits once for each straight piece")
        axis = next(i for i in range(3) if come[i])
        said = way_in(a, b, axis, come[axis])
        print(f"Coming straight from {'+' if come[axis] > 0 else '-'}{'XYZ'[axis]}, {abs(come[axis]):g} mm away: " + ("nothing in the way that rays along it see" if not said else "it runs through the other part"))
        for i, (start, end, worst) in enumerate(said):
            tried = []
            for still in {worst, start + (end - start) / 3, end + (start - end) / 3} if i < 6 else ():  # where most rays hit need not be where it is deepest
                moved = [tuple(p + (still * math.copysign(1, come[axis]) if k == axis else 0) for k, p in enumerate(point)) for point in a]
                tried.append(together(moved, b)["deepest"])
            deep = max(filter(None, tried), default=None, key=lambda d: d[0])
            print(f"  from {start:.2f} to {end:.2f} mm before its place" + (f": about {deep[0]:.2f} mm deep along {'XYZ'[deep[2]]}, near {spot(deep[1])}" if deep else ""))
        # Rays along the way hardly see a rail that is a little too tight, so some places in between are looked at from all sides.
        for still in (abs(come[axis]) * k / 6 for k in range(1, 6)):
            if not any(end <= still <= start for start, end, _ in said):
                moved = [tuple(p + (still * math.copysign(1, come[axis]) if k == axis else 0) for k, p in enumerate(point)) for point in a]
                if deep := together(moved, b)["deepest"]:
                    print(f"  at {still:.2f} mm before its place it is too tight: {deep[0]:.2f} mm deep along {'XYZ'[deep[2]]}, near {spot(deep[1])}")
        if said:
            print("Fine only where something is meant to bend that far, such as a hook: then that depth is the --overlap for clip")
    if args.near is not None:
        at = three(args.near, "--near")
    if at:
        picture = keep(path, f"fits {path.stem} {other.stem}"[:60])
        print("\n".join(sheet([a, b], picture, list(enumerate(at[:2])), at)))
        print(f"{one} is white, cut orange. {two} is blue{", red is both at once" if told["deepest"] else ""}. Open {picture}")
    if told["deepest"]:
        raise ValueError(f"{one} and {two} run into each other. Fine only where one is meant to be squeezed")
