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
LIMITS = {"loose": 5, "bridge": 10, "floating": 1}
NEAR = 0.5  # mm: surface with no plastic within one to two of these, in each direction, was left out of the print
LOST = 2    # mm2 of such surface that is let through: the very tip of a point is always thinner than a line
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


def spot(x, y, z):
    return round(x / NEAR), round(y / NEAR), round(z / NEAR)


def surface(z):
    """The skin of every model as it lies on the plate, as (name, area, x, y, z) for each piece of about 1 mm."""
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
            a, b, c = moved(t, item.get("transform"))
            u, v = [q - p for p, q in zip(a, b)], [q - p for p, q in zip(a, c)]
            area = math.hypot(u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]) / 2
            n, m = (max(1, math.ceil(math.hypot(*side))) for side in (u, v))
            inside = [((i + 0.5) / n, (j + 0.5) / m) for i in range(n) for j in range(m)]
            inside = [(f, g) for f, g in inside if f + g <= 1]
            for f, g in inside:
                yield names.get(item.get("objectid"), "a part"), area / len(inside), *(
                    p + f * q + g * r for p, q, r in zip(a, u, v))


def left_out(z, made):
    """Surface of each model with no plastic near it, as name: [mm2, x, y, z of one such place]."""
    lost, near = {}, [(a, b, c) for a in (0, -1, 1) for b in (0, -1, 1) for c in (0, -1, 1)]
    skin = list(surface(z))
    if not skin:
        raise ValueError("no model in the file to compare the print with")
    for name, area, *at in skin:
        i, j, k = spot(*at)
        if not any((i + a, j + b, k + c) in made for a, b, c in near):
            lost.setdefault(name, [0, *at])[0] += area
    return lost


def toolpath(lines):
    """Filament length by feature, the longest line of each kind in LIMITS as (mm, x, y, z, feature), and where the part is."""
    x = y = z = run = 0.0
    kind, first, layers, below, here = "", None, {}, [], {}
    anchor = None  # where the line last touched something, if it did
    plastic, made = {}, set()
    worst = dict.fromkeys(LIMITS, (0, 0, 0, 0, ""))
    near = [(a, b) for a in range(-4, 5) for b in range(-4, 5)]

    def held(px, py):
        i, j = round(px / CELL), round(py / CELL)
        if z == first or any((i, j) in cells for cells in below):
            return True
        return any((i + a, j + b) in cells and math.dist(cells[i + a, j + b], (px, py)) <= HOLD
                   for cells in below for a, b in near)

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
            below = [cells for h, cells in layers.items() if h < z - 0.01]
        elif re.match(r"M82\b", line):
            raise ValueError("Absolute extrusion is not supported")
        elif re.match(r"G[123] ", line):
            word = {k: float(v) for k, v in re.findall(r"([GXYEIJ])(-?(?:\d+\.?\d*|\.\d+))", line.partition(";")[0])}
            nx, ny = word.get("X", x), word.get("Y", y)
            moves = (nx, ny) != (x, y) or "I" in word or "J" in word
            if word.get("E", 0) > 0 and moves and first is not None and kind not in ("", "Custom"):
                plastic[kind] = plastic.get(kind, 0) + word["E"]
                step, points = path_points(x, y, nx, ny, word)
                for px, py in points:
                    here[round(px / CELL), round(py / CELL)] = px, py
                    if not kind.startswith(NOT_PART):
                        made.add(spot(px, py, z))
                    # The slicer steps out by itself between a support and its denser top.
                    if kind == "Support transition" or held(px, py):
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
                         studio=next((h.get("value") for h in info.iter("header_item")
                                      if h.get("key") == "X-BBL-Client-Version"), "unknown"))
            for slot, how, fix in (
                    ("floating", "starts in mid-air", "Turn the part or turn supports on"),
                    ("loose", "sticks out over nothing", "Turn the part, turn supports on, or change that spot in the design"),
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
                        f"(x {px:.0f}, y {py:.0f}). It is probably thinner than one line of plastic. Make it at least 0.8 mm thick")
    except (BadZipFile, OSError, KeyError, ValueError, TypeError, ET.ParseError) as exc:
        problems.append(f"Cannot read the sliced file: {exc!r}")
    return problems, facts
