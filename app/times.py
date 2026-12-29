"""What a print spends its time on, worked out from the sliced file. The slicer writes only the total there, so the split is close, not exact."""
import math
import re
from functools import lru_cache
from zipfile import BadZipFile, ZipFile

from app import lines, parts
from core import __main__ as printos

NAMES = {lines.FILL: "fill", lines.FACE: "face", lines.BRIDGE: "bridge", lines.SUPPORT: "support", lines.BRIM: "brim"}
WORD = re.compile(r"([GXYZEFIJ])(-?(?:\d+\.?\d*|\.\d+))")
LIMIT = re.compile(r"; machine_max_(speed|acceleration|jerk)_([xyze]) = ([\d.]+)")
LIMITS = dict(speed=(500, 500, 30, 30), acceleration=(6000, 6000, 1500, 5000), jerk=(9, 9, 3, 3))  # the A1's, for a file that names none


def sort_of(feature):
    if feature.startswith(("Outer wall", "Overhang wall")):
        return "outer"
    return NAMES.get(lines.kind_of(feature), "inner")


def seconds(moves, jerk):
    """How long each move takes, one after the other: a printer speeds up, slows down for a corner, and on short lines never gets to full speed.
    A move is (mm, top speed, acceleration, direction at its start, direction at its end)."""
    corner = [0.0]  # the speed at each place where two moves meet
    for a, b in zip(moves, moves[1:]):
        corner.append(min([a[1], b[1]] + [most / abs(p - q) for most, p, q in zip(jerk, a[4], b[3]) if abs(p - q) > 1e-9]))
    corner.append(0.0)
    for i in range(len(moves) - 1, -1, -1):  # it must be able to brake in time
        corner[i] = min(corner[i], math.sqrt(corner[i + 1] ** 2 + 2 * moves[i][2] * moves[i][0]))
    out = []
    for i, (length, speed, gain, *_) in enumerate(moves):
        begin = corner[i]
        end = corner[i + 1] = min(corner[i + 1], math.sqrt(begin ** 2 + 2 * gain * length))
        top = max(begin, end, min(speed, math.sqrt(gain * length + (begin ** 2 + end ** 2) / 2)))
        steady = max(0, length - (2 * top ** 2 - begin ** 2 - end ** 2) / (2 * gain))
        out.append((2 * top - begin - end) / gain + steady / top)
    return out


def move(at, to, word):
    """Length, directions at both ends, and how much of the movement each of x, y, z and the filament can have."""
    dx, dy, dz = (b - a for a, b in zip(at, to))
    pushed = abs(word.get("E", 0))
    if "I" in word or "J" in word:
        i, j = word.get("I", 0), word.get("J", 0)
        radius, way = math.hypot(i, j), -1 if word["G"] == 2 else 1
        sweep = way * (math.atan2(dy - j, dx - i) - math.atan2(-j, -i)) % math.tau or math.tau
        length = math.hypot(radius * sweep, dz)
        if not radius:
            return None
        flat, up = radius * sweep / length, dz / length
        ends = [(-way * y / radius * flat, way * x / radius * flat, up, 0) for x, y in ((-i, -j), (dx - i, dy - j))]
        return length, *ends, (flat, flat, abs(up), pushed / length)
    length = math.hypot(dx, dy, dz)
    if length:
        way = dx / length, dy / length, dz / length, 0
        return length, way, way, (*map(abs, way[:3]), pushed / length)
    way = 0, 0, 0, math.copysign(1, word.get("E", 0))  # only the filament moves
    return (pushed, way, way, (0, 0, 0, 1)) if pushed else None


def read(text):
    """Seconds by sort, the slicer's own total shared out. Before the first layer nothing depends on the part: that is "start"."""
    said = re.search(r"model printing time: ([^;\n]+); total estimated time: ([^;\n]+)", text)
    if not said:
        raise ValueError("The sliced file does not say how long the print takes")
    model, total = (sum(int(n) * dict(d=86400, h=3600, m=60, s=1)[unit] for n, unit in re.findall(r"(\d+)([dhms])", t)) for t in said.groups())
    limits = {k: list(v) for k, v in LIMITS.items()}
    at, speed, gain, feature, film, printing = (0.0, 0.0, 0.0), 25.0, 6000.0, "", False, False
    spent, moves, sorts = {}, [], []

    def layer_done():
        for sort, s in zip(sorts, seconds(moves, limits["jerk"])):
            spent[sort] = spent.get(sort, 0) + s
        moves.clear()
        sorts.clear()
    for line in text.splitlines():
        if line.startswith(("G0 ", "G1 ", "G2 ", "G3 ")):
            word = {k: float(v) for k, v in WORD.findall(line.partition(";")[0])}
            speed = word["F"] / 60 if word.get("F") else speed
            to = tuple(word.get(k, old) for k, old in zip("XYZ", at))
            if printing and (found := move(at, to, word)):
                length, begins, ends, share = found
                top, most = (min([wish, *(m / s for m, s in zip(limits[k], share) if s)]) for wish, k in ((speed, "speed"), (gain, "acceleration")))
                moves.append((length, top, most, begins, ends))
                lays = word.get("E", 0) > 0 and share[:3] != (0, 0, 0)
                sorts.append("film" if film else sort_of(feature) if lays else "move")
            at = to
        elif line.startswith("; FEATURE: "):
            feature = line[11:].strip()
        elif line.startswith("; Z_HEIGHT: "):
            printing = True
            layer_done()  # it hardly moves between two layers, and this keeps a long print out of memory
        elif line.startswith("; SKIPTYPE: timelapse"):
            film = True
        elif line.startswith("; SKIPPABLE_END"):
            film = False
        elif line.startswith("; MACHINE_END_GCODE_START"):
            break
        elif found := re.match(r"M204 S(\d+)", line):
            gain = float(found[1]) or gain
        elif printing and (found := re.match(r"(?:M400|G4) ([PS])(\d+)", line)):  # it waits
            sort = "film" if film else "move"
            spent[sort] = spent.get(sort, 0) + int(found[2]) / (1000 if found[1] == "P" else 1)
        elif found := LIMIT.match(line):
            limits[found[1]]["xyze".index(found[2])] = float(found[3]) or math.inf
        elif re.match(r"M82\b", line):
            raise ValueError("Absolute extrusion is not supported")
    layer_done()
    if not sum(spent.values()):
        raise ValueError("The sliced file holds no print")
    scale = model / sum(spent.values())
    return {"start": total - model} | {sort: s * scale for sort, s in spent.items()}


@lru_cache(64)
def kept(plate, _changed):
    try:
        with ZipFile(plate) as z:
            return read(z.read("Metadata/plate_1.gcode").decode(errors="replace"))
    except (BadZipFile, KeyError) as exc:
        raise ValueError(f"The times in the sliced file can't be read: {exc!r}")


def of(name, run):
    project = parts.folder_of(name)
    if run not in [f.name for f in printos.runs(project)]:
        raise ValueError("That version is not there")
    plate = project / "runs" / run / "slice.3mf"
    if not plate.is_file():
        raise ValueError("This version was never sliced")
    return kept(plate, plate.stat().st_mtime_ns)
