"""Check a sliced Bambu Studio file: right settings, whole, and nothing printed over thin air."""
import hashlib
import json
import math
import re
import xml.etree.ElementTree as ET
from zipfile import BadZipFile, ZipFile

CELL = 0.4    # mm, about one line width
REACH = 3     # cells: a line this close to plastic below is held up by it
BELOW = 0.65  # mm: supports stop a little under the part, so look this far down
# Longest line in mm that may be laid over nothing. A bridge is straight and held at both ends; a loose line is not.
# 5 is where bridges stop being clean (knowledge/orientation.md). 10 is a cautious choice, not a measured limit.
LIMITS = {"loose": 5, "bridge": 10}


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


def toolpath(lines):
    """Filament length by feature, and the longest loose line and the longest bridge as (mm, x, y, z, feature)."""
    x = y = z = run = 0.0
    kind, first, layers, below, here = "", None, {}, [], set()
    anchor = None  # where the line last touched something, if it did
    plastic = {}
    worst = {"loose": (0, 0, 0, 0, ""), "bridge": (0, 0, 0, 0, "")}

    def finish(end=None):
        nonlocal run
        if run:
            straight = anchor and end and math.dist(anchor, end) > 0.9 * run
            slot = "bridge" if straight else "loose"
            if run > worst[slot][0]:
                px, py = end or (x, y)
                worst[slot] = (round(run, 1), round(px), round(py), z, kind)
        run = 0.0

    for line in lines:
        if line.startswith("; FEATURE: "):
            kind = line[11:].strip()
        elif line.startswith("; Z_HEIGHT: "):
            finish()
            anchor = None
            z = float(line[12:])
            first = z if first is None else first
            here = layers.setdefault(z, set())
            layers = {h: cells for h, cells in layers.items() if h > z - BELOW or h == z}
            below = [cells for h, cells in layers.items() if h < z - 0.01]
        elif re.match(r"M82\b", line):
            raise ValueError("Absolute extrusion is not supported")
        elif re.match(r"G[123] ", line):
            word = {k: float(v) for k, v in re.findall(r"([GXYEIJ])(-?(?:\d+\.?\d*|\.\d+))", line.partition(";")[0])}
            nx, ny = word.get("X", x), word.get("Y", y)
            moves = (nx, ny) != (x, y) or "I" in word or "J" in word
            if word.get("E", 0) > 0 and moves and first is not None and kind and kind != "Custom":
                plastic[kind] = plastic.get(kind, 0) + word["E"]
                step, points = path_points(x, y, nx, ny, word)
                for px, py in points:
                    i, j = round(px / CELL), round(py / CELL)
                    here.add((i, j))
                    if z == first or any((i, j) in cells for cells in below) or any(
                            (i + a, j + b) in cells for cells in below
                            for a in range(-REACH, REACH + 1) for b in range(-REACH, REACH + 1)):
                        finish((px, py))
                        anchor = (px, py)
                    else:
                        run += step
            elif moves:
                finish()
                anchor = None
            x, y = nx, ny
    finish()
    return plastic, worst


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
            plastic, worst = toolpath(lines)
            support = sum(v for k, v in plastic.items() if k.startswith("Support"))
            total = sum(plastic.values())
            if not total > support:
                return problems + ["The sliced file prints nothing"], facts
            grams = float(meta["weight"])
            facts = dict(minutes=round(float(meta["prediction"]) / 60), grams=round(grams, 1),
                         support_grams=round(grams * support / total, 1),
                         loose_mm=worst["loose"][0], bridge_mm=worst["bridge"][0],
                         studio=next((h.get("value") for h in info.iter("header_item")
                                      if h.get("key") == "X-BBL-Client-Version"), "unknown"))
            for slot, how in (("loose", "sticks out over nothing"), ("bridge", "spans a gap")):
                length, px, py, height, kind = worst[slot]
                if length > LIMITS[slot]:
                    problems.append(
                        f"{length} mm of {kind.lower()} {how} at height {height} mm (x {px}, y {py}), limit "
                        f"{LIMITS[slot]}. Turn the part, turn supports on, or change that spot in the design")
    except (BadZipFile, OSError, KeyError, ValueError, TypeError, ET.ParseError) as exc:
        problems.append(f"Cannot read the sliced file: {exc!r}")
    return problems, facts
