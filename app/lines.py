"""The lines the printer will lay down, read from a sliced file and packed small for the page."""
import gzip
import hashlib
import math
import re
import struct
import xml.etree.ElementTree as ET
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import BadZipFile, ZipFile

from app import parts
from core import __main__ as printos
from core import check, stl

WALL, FILL, FACE, BRIDGE, SUPPORT, BRIM = range(6)  # the page has a colour and a name for each
KINDS = (("Support", SUPPORT), ("Brim", BRIM), ("Skirt", BRIM), ("Prime tower", BRIM), ("Bridge", BRIDGE), ("Internal Bridge", BRIDGE), ("Top surface", FACE),
         ("Bottom surface", FACE), ("Outer wall", WALL), ("Overhang wall", WALL), ("Inner wall", WALL), ("Floating vertical shell", WALL))
HIDDEN = ("Inner wall", "Floating vertical shell")  # with the infill: what a finished layer covers
MOST = 3_000_000  # lines. Ten times a print of ten hours; more than this a phone can't hold
KEEP = 40  # files in the store, about 1 MB each
CODE = hashlib.sha256(Path(__file__).read_bytes() + Path(check.__file__).read_bytes()).hexdigest()


def kind_of(feature):
    return next((k for name, k in KINDS if feature.startswith(name)), FILL)


def places(z, models):
    """For each object number in the print instructions: its model, and how to bring a point on the plate back to where that model was drawn,
    counted from the model's own lowest corner. The slicer moves the models and also turns some."""
    config = ET.fromstring(z.read("Metadata/model_settings.config"))
    said = lambda e: {m.get("key"): m.get("value") for m in e.findall("metadata")}
    names = {o.get("id"): said(o).get("name", "") for o in config.findall("object")}
    numbers = {i["object_id"]: int(i["identify_id"]) for i in map(said, config.iter("model_instance"))}
    turns = {i.get("objectid"): [float(v) for v in (i.get("transform") or "1 0 0 0 1 0 0 0 1 0 0 0").split()]
             for i in ET.fromstring(z.read("3D/3dmodel.model")).iter("{http://schemas.microsoft.com/3dmanufacturing/core/2015/02}item")}
    corners = {}
    for name, triangle in check.on_plate(z):
        corners.setdefault(name, set()).update(map(tuple, triangle))
    found = {}
    for thing, m in turns.items():
        c, s, name = m[0], m[1], names[thing]
        index = int(name.partition("-")[0]) - 1  # PrintOS numbers the models as it hands them to the slicer
        back = [(x * c + y * s, y * c - x * s, h) for x, y, h in corners[name]]
        if abs(c * c + s * s - 1) > 1e-4 or index not in range(len(models)) or any(abs(a - b) > 0.1 for a, b in zip(stl.size(back), models[index])):
            raise ValueError("The sliced file holds another shape than this version")
        found[numbers[thing]] = index, c, s, min(p[0] for p in back), min(p[1] for p in back)
    return found


def read(lines, where):
    """Layers from the plate up, as {height: [thickness, minutes, lines anyone can see, lines inside]}."""
    x = y = z = 0.0
    layers, total, left, width, thick, feature, place = {}, None, None, 0.42, 0.2, "", next(iter(where.values()))
    here, count, again = None, 0, False
    for line in lines:
        if line.startswith(("G1 ", "G2 ", "G3 ")):
            word = {k: float(v) for k, v in re.findall(r"([GXYEIJ])(-?(?:\d+\.?\d*|\.\d+))", line.partition(";")[0])}
            nx, ny = word.get("X", x), word.get("Y", y)
            if word.get("E", 0) > 0 and here and feature not in ("", "Custom") and ((nx, ny) != (x, y) or "I" in word or "J" in word):
                points = [(nx, ny)]
                if "I" in word or "J" in word:
                    points = check.path_points(x, y, nx, ny, word)[1]
                    # A straight piece may leave the arc by 0.02 mm, which nobody sees.
                    step = max(1, int(math.sqrt(0.16 * math.hypot(word.get("I", 0), word.get("J", 0))) / check.CELL))
                    points = points[step - 1:-1:step] + points[-1:]
                index, c, s, low, deep = place
                kind = kind_of(feature)
                into = here[3] if kind == FILL or feature in HIDDEN else here[2]
                ends = [(round((a * c + b * s - low) * 100), round((b * c - a * s - deep) * 100)) for a, b in [(x, y), *points]]
                if kind != BRIM or feature == "Brim" or len(where) == 1:  # what goes around all models belongs to none of them
                    for a, b in zip(ends, ends[1:]):
                        into.append(struct.pack("<4hH4B", *a, *b, round(z * 100), min(255, round(width * 100)), min(255, round(thick * 100)), kind, index))
                    count += len(points)
                    if count > MOST:
                        raise ValueError("This print is too large to show line by line")
            x, y = nx, ny
        elif line.startswith("; FEATURE: "):
            feature = line[11:].strip()
        elif line.startswith("; LINE_WIDTH: "):
            width = float(line[14:])
        elif line.startswith("; Z_HEIGHT: "):
            z = round(float(line[12:]), 2)
            again |= z < max(layers, default=z)
            here = layers.setdefault(z, [thick, None, [], []])
        elif line.startswith("; LAYER_HEIGHT: "):
            thick = float(line[16:])
        elif line.startswith("; OBJECT_ID: "):
            place = where.get(int(line[13:]), place)
        elif found := re.match(r"M73 P\d+ R(\d+)", line):
            left = int(found[1])
            total = left if total is None else total
        elif re.match(r"M82\b", line):
            raise ValueError("Absolute extrusion is not supported")
        if here and total is not None:
            here[1] = total - left
    if again:  # one part after the other: a height then says nothing about the time
        for layer in layers.values():
            layer[1] = None
    return dict(sorted(layers.items()))


def pack(layers):
    """Numbers of 4 bytes: how many layers, then for each its height, minutes (-1 unknown), lines so far and how many of its own can be seen from outside.
    Then 14 bytes a line: x, y, x, y in 0.01 mm, height, width, thickness, kind and model."""
    head, body, count = [struct.pack("<I", len(layers))], [], 0
    for z, (_, minutes, seen, inside) in layers.items():
        count += len(seen) + len(inside)
        head.append(struct.pack("<ffII", z, -1 if minutes is None else minutes, count, len(seen)))
        body += seen + inside
    return b"".join(head + body)


def packed(name, run):
    """The lines of a version, as gzip. Reading them takes seconds and gives the same for the same file, so each is done once."""
    project = parts.folder_of(name)
    if run not in [f.name for f in printos.runs(project)]:
        raise ValueError("That version is not there")
    folder = project / "runs" / run
    plate = folder / "slice.3mf"
    if not plate.is_file():
        raise ValueError("This version was never sliced")
    models = parts.chosen(project, folder)["models"]
    path = parts.DATA / "lines" / f"{hashlib.sha256(f'{printos.digest(plate)} {CODE}'.encode()).hexdigest()}.gz"
    if path.exists():
        path.touch()
        return path.read_bytes()
    sizes = []
    for n in range(len(models)):
        data = parts.model(name, run, n)
        sizes.append(stl.size([p for t in struct.iter_unpack("<12fH", data[84:]) for p in (t[3:6], t[6:9], t[9:12])]))
    try:
        with ZipFile(plate) as z:
            data = gzip.compress(pack(read(z.read("Metadata/plate_1.gcode").decode(errors="replace").splitlines(), places(z, sizes))), 5)
    except (BadZipFile, KeyError, IndexError, StopIteration, ET.ParseError, struct.error) as exc:
        raise ValueError(f"The lines in the sliced file can't be read: {exc!r}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data)
    Path(f.name).replace(path)
    for old in sorted(path.parent.glob("*.gz"), key=lambda p: p.stat().st_mtime)[:-KEEP]:
        old.unlink(missing_ok=True)
    return data
