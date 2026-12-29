"""Check a sliced Bambu Studio file: right settings, whole, and nothing printed over thin air."""
import hashlib
import json
import math
import re
import xml.etree.ElementTree as ET
from zipfile import BadZipFile, ZipFile

CELL = 0.4    # mm, about one line width
HOLD = 1.3    # mm: a line this close to plastic below, seen from above, is held up by it
BELOW = 0.65  # mm: supports stop a little under the part, so look this far down
# Longest line in mm that may be laid over nothing. A bridge is straight and held at both ends; a loose line is not.
# 5 is where bridges stop being clean (knowledge/orientation.md). 10 is a cautious choice, not a measured limit.
# A floating line touches nothing anywhere: the part starts in mid-air there, however small it is.
# Steep: how far a wall leans out sideways, layer upon layer, wherever it leans more than STEEP from upright.
LIMITS = {"loose": 5, "bridge": 10, "floating": 1, "steep": 5}
STEEP = 70  # degrees. Bambu gives 55 for PLA, others up to 75: past 55 it gets rough, so this blocks only the clearly bad
NEAR = 0.5  # mm: surface with no plastic within one to two of these, in each direction, was left out of the print
LOST = 2    # mm2 of such surface in one place that is let through: the very tip of a point is always thinner than a line
EDGE = 0.5  # mm: such a place that is narrower than this is the edge of a wedge, not a wall that is gone
TIMELAPSE = "not_support_traditional_timelapse"  # on every A1 slice, and says nothing about the part
NOT_PART = ("Brim", "Skirt", "Support", "Prime tower")


def same(found, wanted):
    if isinstance(found, list) and not isinstance(wanted, list):
        return bool(found) and all(same(f, wanted) for f in found)
    if isinstance(wanted, list):
        return isinstance(found, list) and len(found) == len(wanted) and all(map(same, found, wanted))
    wanted = str(int(wanted)) if isinstance(wanted, bool) else str(wanted)
    try:
        return float(found) == float(wanted)
    except (TypeError, ValueError):
        return str(found) == wanted


def path_points(x, y, nx, ny, word):
    """Points along a G1 line or a G2/G3 arc, one per cell, with the length between them."""
    if word["G"] == 1 or not ("I" in word or "J" in word):
        length = math.hypot(nx - x, ny - y)
        steps = max(1, math.ceil(length / CELL))
        return length / steps, [(x + (nx - x) * k / steps, y + (ny - y) * k / steps) for k in range(1, steps + 1)]
    cx, cy = x + word.get("I", 0), y + word.get("J", 0)
    start, end = math.atan2(y - cy, x - cx), math.atan2(ny - cy, nx - cx)
    sweep = (end - start) % math.tau or math.tau
    if word["G"] == 2:
        sweep = sweep - math.tau or -math.tau
    radius = math.hypot(x - cx, y - cy)
    steps = max(1, math.ceil(abs(sweep) * radius / CELL))
    return abs(sweep) * radius / steps, [(cx + radius * math.cos(start + sweep * k / steps),
                                          cy + radius * math.sin(start + sweep * k / steps))
                                         for k in range(1, steps + 1)]


def to_line(px, py, ax, ay, end):
    """How far a point is from the line between two others."""
    bx, by = end[0] - ax, end[1] - ay
    share = ((px - ax) * bx + (py - ay) * by) / (bx * bx + by * by or 1)
    share = min(1, max(0, share))
    return math.hypot(ax + share * bx - px, ay + share * by - py)


def spot(x, y, z):
    return round(x / NEAR), round(y / NEAR), round(z / NEAR)


def on_plate(z):
    """Every triangle of every model as it lies on the plate, as (name, corners)."""
    core = "{http://schemas.microsoft.com/3dmanufacturing/core/2015/02}"
    path = "{http://schemas.microsoft.com/3dmanufacturing/production/2015/06}path"
    trees, main = {}, "3D/3dmodel.model"
    names = {o.get("id"): next((m.get("value") for m in o.findall("metadata") if m.get("key") == "name"), "a part")
             for o in ET.fromstring(z.read("Metadata/model_settings.config")).findall("object")}

    def moved(points, by):
        m = [float(v) for v in (by or "1 0 0 0 1 0 0 0 1 0 0 0").split()]
        return [[a * m[i] + b * m[3 + i] + c * m[6 + i] + m[9 + i] for i in range(3)] for a, b, c in points]

    def triangles(file, number):
        if file not in trees:
            trees[file] = {o.get("id"): o for o in ET.fromstring(z.read(file)).iter(core + "object")}
        thing = trees[file][number]
        corners = [[float(v.get(k)) for k in "xyz"] for v in thing.iter(core + "vertex")]
        for t in thing.iter(core + "triangle"):
            yield [corners[int(t.get(k))] for k in ("v1", "v2", "v3")]
        for c in thing.iter(core + "component"):
            for t in triangles(c.get(path, "/" + file).lstrip("/"), c.get("objectid")):
                yield moved(t, c.get("transform"))

    for item in ET.fromstring(z.read(main)).iter(core + "item"):
        for t in triangles(main, item.get("objectid")):
            yield names.get(item.get("objectid"), "a part"), moved(t, item.get("transform"))


def surface(shapes):
    """The skin of the models, as (name, area, place, direction outwards) for each piece of about 1 mm."""
    for name, corners in shapes:
        a, b, c = min((corners[i:] + corners[:i] for i in range(3)), key=lambda t: (round(math.dist(t[0], t[1]), 6), sorted(t[:2])))  # shortest side first
        u, v = [q - p for p, q in zip(a, b)], [q - p for p, q in zip(a, c)]
        out = u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]
        twice = math.hypot(*out)
        if not twice:
            continue
        n, m = (max(1, math.ceil(math.hypot(*side))) for side in (u, v))
        for j in range(m):  # from the shortest side towards the corner opposite, where the strips get shorter
            g = (j + 0.5) / m
            for i in range(n):
                f = (i + 0.5) / n * (1 - g)
                yield (name, twice * (1 - g) / n / m, [p + f * q + g * r for p, q, r in zip(a, u, v)], [w / twice for w in out])


def bodies_around(shapes):
    """A function that says how many bodies hold a point: surfaces above it that close a body, less those that open one."""
    size, columns = 2, {}
    for _, t in shapes:
        (x0, x1), (y0, y1) = ((math.floor(min(p[i] for p in t) / size), math.floor(max(p[i] for p in t) / size)) for i in (0, 1))
        for i in range(x0, x1 + 1):
            for j in range(y0, y1 + 1):
                columns.setdefault((i, j), []).append(t)

    def count(x, y, height):
        x, y, depth = x + 1.37e-5, y + 2.11e-5, 0  # a hair aside, so as not to look exactly along an edge
        for a, b, c in columns.get((math.floor(x / size), math.floor(y / size)), ()):
            area = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
            if abs(area) > 1e-12:
                s = ((x - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (y - a[1])) / area
                t = ((b[0] - a[0]) * (y - a[1]) - (x - a[0]) * (b[1] - a[1])) / area
                if min(s, t, 1 - s - t) >= 0 and a[2] + s * (b[2] - a[2]) + t * (c[2] - a[2]) > height:
                    depth += 1 if area > 0 else -1
        return depth
    return count


def left_out(z, made):
    """The largest place on each model with no plastic near it, as name: [mm2, x, y, z of one spot there]."""
    near = [(a, b, c) for a in (0, -1, 1) for b in (0, -1, 1) for c in (0, -1, 1)]
    shapes = list(on_plate(z))
    if not shapes:
        raise ValueError("no model in the file to compare the print with")
    bare = []
    for name, area, at, out in surface(shapes):
        i, j, k = spot(*at)
        if not any((i + a, j + b, k + c) in made for a, b, c in near):
            bare.append((name, area, at, out))
    lost, around = {}, bodies_around(shapes) if bare else None
    for name, area, at, out in bare:
        # A surface that runs inside another body is no surface of the print: there is only infill.
        if around(*(p + 0.01 * w for p, w in zip(at, out))) <= 0:
            lost.setdefault(name, {}).setdefault(tuple(math.floor(p / 1.5) for p in at), []).append((area, at))
    worst = {}
    for name, cells in lost.items():
        while cells:
            place, todo = [], [next(iter(cells))]
            while todo:
                cell = todo.pop()
                if cell in cells:
                    place += cells.pop(cell)
                    todo += [tuple(p + q for p, q in zip(cell, step)) for step in near]
            area = sum(a for a, _ in place)
            long = math.hypot(*(max(v) - min(v) for v in zip(*(at for _, at in place))))
            if (area <= LOST or area > EDGE * long) and area > worst.get(name, [0])[0]:
                worst[name] = [area, *place[0][1]]
    return worst


def toolpath(lines):
    """Filament length by feature, the longest line of each kind in LIMITS as (mm, x, y, z, feature), and where the part is."""
    x = y = z = run = 0.0
    kind, first, layers, below, here = "", None, {}, [], {}
    anchor = None  # where the line last touched something, if it did
    plastic, made = {}, set()
    worst = dict.fromkeys(LIMITS, (0, 0, 0, 0, ""))
    # Nearest cells first, each with the least distance that two points in cells so far apart can have.
    near = sorted(((math.hypot(a, b) - math.sqrt(2)) * CELL, a, b) for a in range(-4, 5) for b in range(-4, 5))
    allowed = 0

    def held(px, py):
        """None if nothing below holds this point up, else how far the wall under it has leaned out too steeply so far."""
        if z == first:
            return 0
        i, j = round(px / CELL), round(py / CELL)
        lean = None
        for cells in below:  # the layer right under this one first: only that one says how far the wall has come
            nearest = math.inf
            for least, a, b in near:
                if least > nearest + CELL:  # the line from a point can come a cell nearer than the point
                    break
                for qx, qy, before, *ends in cells.get((i + a, j + b), ()):
                    away = math.hypot(qx - px, qy - py)
                    if away <= HOLD + CELL and away > allowed:  # points lie up to a cell apart, so look along the line between them too
                        away = min([away, *(to_line(px, py, qx, qy, end) for end in ends if end)])
                    if away <= HOLD and before is None or away <= allowed + 1e-6 and lean is None:
                        return 0  # on a support, or on plastic that is right below
                    if away <= HOLD and away < nearest:
                        nearest, found = away, before
            if nearest < math.inf and lean is None:
                lean = found + nearest
        return lean

    def finish(end=None):
        nonlocal run
        if run:
            straight = anchor and end and math.dist(anchor, end) > 0.9 * run
            slot = "bridge" if straight else "loose" if anchor or end else "floating"
            if run > worst[slot][0]:
                px, py = end or (x, y)
                worst[slot] = (run, round(px), round(py), z, kind)
        run = 0.0

    for line in lines:
        if line.startswith("; FEATURE: "):
            kind = line[11:].strip()
        elif line.startswith("; Z_HEIGHT: "):
            finish()
            anchor = None
            z = float(line[12:])
            first = z if first is None else first
            here = layers.setdefault(z, {})
            layers = {h: cells for h, cells in layers.items() if h > z - BELOW or h == z}
            below = [cells for h, cells in sorted(layers.items(), key=lambda layer: -layer[0]) if h < z - 0.01]
            under = max((h for h in layers if h < z - 0.01), default=z)
            allowed = (z - under) * math.tan(math.radians(STEEP))
        elif re.match(r"M82\b", line):
            raise ValueError("Absolute extrusion is not supported")
        elif re.match(r"G[123] ", line):
            word = {k: float(v) for k, v in re.findall(r"([GXYEIJ])(-?(?:\d+\.?\d*|\.\d+))", line.partition(";")[0])}
            nx, ny = word.get("X", x), word.get("Y", y)
            moves = (nx, ny) != (x, y) or "I" in word or "J" in word
            if word.get("E", 0) > 0 and moves and first is not None and kind not in ("", "Custom"):
                plastic[kind] = plastic.get(kind, 0) + word["E"]
                step, points = path_points(x, y, nx, ny, word)
                last = None  # what was kept of the point before this one on the same line
                for px, py in points:
                    part = not kind.startswith(NOT_PART)
                    lean = held(px, py)
                    kept = [px, py, lean if lean and "wall" in kind else 0 if part else None, last[:2] if last else (x, y), None]
                    if last:
                        last[4] = px, py
                    here.setdefault((round(px / CELL), round(py / CELL)), []).append(kept)  # all of them: walls lie closer than a cell
                    last = kept
                    if part:
                        made.add(spot(px, py, z))
                        if lean and "wall" in kind and lean > worst["steep"][0]:
                            worst["steep"] = lean, round(px), round(py), z, kind
                    # The slicer steps out by itself between a support and its denser top.
                    if kind == "Support transition" or lean is not None:
                        finish((px, py))
                        anchor = (px, py)
                    else:
                        run += step
            elif moves:
                finish()
                anchor = None
            x, y = nx, ny
    finish()
    return plastic, worst, made


def check(path, want, objects):
    """Return (problems, facts). An empty list of problems means every check here passed."""
    problems, facts = [], {}
    try:
        with ZipFile(path) as z:
            names = z.namelist()
            if len(set(names)) != len(names):
                return ["The file has duplicate entries"], facts
            settings = json.loads(z.read("Metadata/project_settings.config"))
            for key, value in want.items():
                if key not in settings:
                    problems.append(f"{key} is not a Bambu Studio setting")
                elif not same(settings[key], value):
                    problems.append(f"{key} should be {value} but the sliced file has {settings[key]}")
            info = ET.fromstring(z.read("Metadata/slice_info.config"))
            plates = info.findall("plate")
            code = "Metadata/plate_1.gcode"
            if len(plates) != 1 or [n for n in names if n.endswith(".gcode")] != [code]:
                return problems + ["Everything must fit on one plate. Split the project or scale it down"], facts
            meta = {m.get("key"): m.get("value") for m in plates[0].findall("metadata")}
            if meta.get("outside") != "false":
                problems.append("Something is outside the plate")
            found = plates[0].findall("object")
            if len(found) != objects or any(o.get("skipped") != "false" for o in found):
                problems.append(f"Expected {objects} parts on the plate, all printed. Found {len(found)}")
            gcode = z.read(code)
            if hashlib.md5(gcode, usedforsecurity=False).hexdigest().encode() != z.read(code + ".md5").strip().lower():
                problems.append("The print instructions do not match their checksum. Slice again")
            lines = gcode.decode(errors="replace").splitlines()
            plastic, worst, made = toolpath(lines)
            support = sum(v for k, v in plastic.items() if k.startswith("Support"))
            total = sum(plastic.values())
            if not total > support:
                return problems + ["The sliced file prints nothing"], facts
            grams = float(meta["weight"])
            facts = dict(minutes=round(float(meta["prediction"]) / 60), grams=round(grams, 1),
                         support_grams=round(grams * support / total, 1),
                         loose_mm=round(max(worst["loose"][0], worst["floating"][0]), 1),
                         bridge_mm=round(worst["bridge"][0], 1),
                         steep_mm=round(worst["steep"][0], 1),
                         studio=next((h.get("value") for h in info.iter("header_item")
                                      if h.get("key") == "X-BBL-Client-Version"), "unknown"),
                         warnings=sorted({w.get("msg") or "unnamed" for w in plates[0].findall("warning")} - {TIMELAPSE}))
            for slot, how, fix in (
                    ("floating", "starts in mid-air", "Turn the part or turn supports on"),
                    ("loose", "sticks out over nothing", "Turn the part, turn supports on, or change that spot in the design"),
                    ("steep", f"in all leans out more than {STEEP} degrees from upright", "Its underside will droop. Make it steeper, turn the part or turn supports on"),
                    ("bridge", "spans a gap", "Turn the part or turn supports on. If it is hidden inside the part, use denser infill")):
                length, px, py, height, kind = worst[slot]
                if length > LIMITS[slot]:
                    problems.append(
                        f"{length:.1f} mm of {kind.lower()} {how} at height {height} mm (x {px}, y {py}), "
                        f"limit {LIMITS[slot]}. {fix}")
            for name, (area, px, py, height) in left_out(z, made).items():
                if area > LOST:
                    problems.append(
                        f"{area:.0f} mm2 of the surface of {re.sub(r'^[0-9]+-', '', name)} is missing from the print, for example at height {height:.1f} mm "
                        f"(x {px:.0f}, y {py:.0f}). It is probably thinner than one line of plastic: "
                        "make it at least 0.8 mm thick. If it is a sharp edge, cut it off blunt")
    except (BadZipFile, OSError, KeyError, ValueError, TypeError, ET.ParseError) as exc:
        problems.append(f"Cannot read the sliced file: {exc!r}")
    return problems, facts
