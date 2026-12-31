"""Make a part out of a model file from elsewhere. Only its shapes are taken: no settings, no print instructions."""
import math
import re
import shutil
import struct
import threading
import unicodedata
from array import array
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.parsers import expat
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

from app import parts
from core import __main__ as printos
from core import stl

LARGEST = 100_000_000  # bytes of the file
TRIANGLES, MODELS, PIECES, UNPACKED = 1_000_000, 50, 2000, 500_000_000  # a million takes core a minute and 2.6 GB
PLATE = 256  # mm, each way
SETTINGS = dict(wall_loops=2, sparse_infill_density="15%", enable_support=True)
CORE, PRODUCTION = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02 ", "http://schemas.microsoft.com/3dmanufacturing/production/2015/06 "
UNITS = dict(micron=0.001, millimeter=1, centimeter=10, inch=25.4, foot=304.8, meter=1000)
STAY = (1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0)
HELPERS = "{} has helper shapes that are not meant as plastic. Open it in its slicer, export the model as STL, and add that"
CURA = {f"cura:{kind}_mesh" for kind in ("support", "cutting", "infill", "anti_overhang")}
one = threading.Lock()  # a large file takes much memory to read


class Refused(ValueError):
    """Said to the owner as it is."""


def then(a, b):
    """One move after the other, each as the 12 numbers of a 3MF file."""
    return tuple(sum(a[3 * i + k] * b[3 * k + j] for k in range(3)) + (b[9 + j] if i == 3 else 0) for i in range(4) for j in range(3))


def move(text):
    m = tuple(map(float, text.split())) if text else STAY
    if len(m) != 12:
        raise ValueError("not a transform")
    return m


def few(count, title):
    if count > TRIANGLES:
        raise Refused(f"{title} is too detailed: more than a million triangles. Export it again with a coarser mesh")


def from_stl(path, title):
    with path.open("rb") as f:
        head = f.read(84)
    count = struct.unpack_from("<I", head, 80)[0] if len(head) == 84 else 0
    binary = path.stat().st_size == 84 + 50 * count
    if binary:
        few(count, title)
    points = stl.read(path)
    if not binary:  # a corner that is no number, or a missing end, would go unnoticed
        text = path.read_bytes()
        if len(re.findall(rb"(?m)^[ \t]*vertex\b", text)) != len(points) or b"endsolid" not in text[-4096:]:
            raise ValueError("not whole")
    few(len(points) // 3, title)
    return points


def from_3mf(path, title, places=False):
    """Each thing on its plates as triangles in mm, moved as the file says, and what has to be told about it."""
    left, files, items, helpers, told = UNPACKED, {}, [], set(), []
    main, unit, plates, triangles, steps, points, laid = "3D/3dmodel.model", None, 0, 0, 0, 0, 0

    def parse(name, start):
        nonlocal left
        if z.getinfo(name).compress_type not in (ZIP_STORED, ZIP_DEFLATED):  # others can't be unpacked bit by bit
            raise ValueError("packed in another way")

        def no_doctype(*_):  # 3MF forbids it, and only with it can a text grow without end
            raise ValueError("a DOCTYPE")
        p = expat.ParserCreate(namespace_separator=" ")
        p.StartElementHandler, p.StartDoctypeDeclHandler = start, no_doctype
        with z.open(name) as f:
            while chunk := f.read(1 << 20):
                left -= len(chunk)  # counted here, because the file can lie about its size
                if left < 0:
                    raise Refused(f"{title} is too large once unpacked")
                p.Parse(chunk)
        p.Parse(b"", True)

    def root(_, a):
        nonlocal main
        if a.get("Type", "").endswith("/3dmodel"):
            main = a["Target"].lstrip("/")

    def bambu(tag, a):
        nonlocal plates, thing
        plates += tag == "plate"
        if tag == "object":
            thing = a.get("id")
        elif tag == "part" and a.get("subtype", "normal_part") != "normal_part":
            if a["subtype"] == "negative_part":
                raise Refused(f"{title} has a shape that is cut out only while slicing. Open it in Bambu Studio, export it as one STL, and add that")
            helpers.add((thing, a.get("id")))

    def prusa(_, a):
        if a.get("key") == "volume_type" and a.get("value") != "ModelPart" or a.get("key") == "modifier" and a.get("value") == "1":
            raise Refused(HELPERS.format(title))

    def objects(file):
        if file in files:
            return files[file]
        found, corners, sides, inner = {}, [], array("I"), []

        def start(tag, a):
            nonlocal corners, sides, inner, unit, triangles, steps, points
            kind = tag.removeprefix(CORE)
            if kind == "vertex":
                points += 1
                few(points / 3, title)
                corners.append((float(a["x"]), float(a["y"]), float(a["z"])))
            elif kind == "triangle":
                sides.extend((int(a["v1"]), int(a["v2"]), int(a["v3"])))
                triangles += 1
                few(triangles, title)
            elif kind == "object":
                corners, sides, inner = [], array("I"), []
                found[a["id"]] = a.get("type", "model"), corners, sides, inner
            elif kind == "component":
                steps += 1
                few(math.inf if steps > 10_000 else 0, title)
                inner.append((a.get(PRODUCTION + "path", file).lstrip("/"), a["objectid"], move(a.get("transform"))))
            elif kind == "model":
                mine = UNITS[a.get("unit", "millimeter")]
                if mine != (unit := unit or mine):
                    raise Refused(f"{title} mixes units, so its size can't be known. Open it in its slicer, export the model as STL, and add that")
            elif kind == "item" and file == main:
                if len(items) == MODELS:
                    raise Refused(f"{title} holds more than {MODELS} separate models, the most for one part. Add fewer at a time")
                items.append((a.get(PRODUCTION + "path", file).lstrip("/"), a["objectid"], move(a.get("transform")), a.get("printable") != "0"))
            elif kind == "metadata" and a.get("name") in CURA:
                raise Refused(HELPERS.format(title))
            elif tag.rpartition(" ")[2] in ("beamlattice", "booleanshape", "displacementmesh"):
                raise Refused(f"{title} describes its shape in a way that can't be read here. Export it as STL, and add that")
        parse(file, start)
        files[file] = found
        return found

    def collect(file, number, by, out, top):
        nonlocal steps, laid, others
        steps += 1
        kind, corners, sides, inner = objects(file)[number]
        laid += len(corners)  # also those of a shape without sides
        if max(steps, laid / 300) > 10_000 or len(out) + len(sides) > 3 * TRIANGLES:  # a few parts of parts of parts can stand for billions
            few(math.inf, title)
        if kind != "model":
            others = True  # by its number alone it could be taken for one in another file
            return
        if by[0] * (by[4] * by[8] - by[5] * by[7]) - by[1] * (by[3] * by[8] - by[5] * by[6]) + by[2] * (by[3] * by[7] - by[4] * by[6]) < 0:
            sides = sides[::-1]  # a mirrored shape would be inside out
        moved = [tuple(x * by[i] + y * by[3 + i] + z * by[6 + i] + by[9 + i] for i in range(3)) for x, y, z in corners]
        out += [moved[i] for i in sides]
        for path, child, own in inner:
            if (top, child) not in helpers:
                collect(path, child, then(own, by), out, top)

    thing, others = None, False
    with ZipFile(path) as z:
        names = set(z.namelist())
        for name, start in (("_rels/.rels", root), ("Metadata/model_settings.config", bambu), ("Metadata/Slic3r_PE_model.config", prusa)):
            if name in names:
                parse(name, start)
        if main in names:
            objects(main)
        models = []
        for file, number, by, printable in items:
            if printable:
                out = []
                collect(file, number, by, out, number)
                few((sum(map(len, models)) + len(out)) // 3, title)
                if out:
                    low = (0, 0, 0) if places else [min(p[i] for p in out) for i in range(3)]  # its place on the old plate means nothing here
                    models.append([tuple((v - w) * unit for v, w in zip(p, low)) for p in out])
    if not models:
        raise Refused(f"{title} holds no shape to print. A file with only print instructions can't be used: get the model itself")
    if plates > 1:
        told.append(f"The file had {plates} plates. All {len(models)} models are together here." if len(models) > 1 else f"The file had {plates} plates, with one model in all.")
    if skipped := sum(not i[3] for i in items):
        told.append(f"{skipped} marked not to print {'was' if skipped == 1 else 'were'} left out.")
    if helpers or others:
        told.append("Helper shapes for its slicer were left out.")
    told.append("Its settings were not taken.")
    return models, told


def read(path, title, places=False):
    """The models in a file, each standing at the origin, or with `places` where the file has them."""
    try:
        models, told = from_3mf(path, title, places) if title.lower().endswith(".3mf") else ([from_stl(path, title)], [])
        if not all(math.isfinite(v) for m in models for p in m for v in p):
            raise ValueError("not a number")
    except Refused:
        raise
    except Exception:  # a strange file can fail in a hundred ways, and all mean the same to the owner
        raise Refused(f"{title} is broken, or not what its name says. Download or export it again") from None
    sizes = [stl.size(m) for m in models]
    size = max(sizes, key=max)
    text = " x ".join(f"{v:g}" for v in size) + " mm"
    if not 1 <= max(size) <= 1000:
        raise Refused(f"{title} would be {text}. " + ("It was probably drawn in metres or inches" if max(size) < 1 else "That is over a metre, so its unit is probably wrong")
                      + ". Export it again in millimetres, then add that")
    if not all(all(s) for s in sizes):
        raise Refused(f"{title} is flat, so there is nothing to print")
    if max(len(stl.pieces(m)) for m in models) > PIECES:
        raise Refused(f"{title} is in more than {PIECES} loose pieces. That is usually a damaged model. Get another copy of it")
    told.insert(0, f"{'It' if len(models) == 1 else f'The largest of its {len(models)} models'} measures {text}.")
    if max(size) > PLATE:
        told.insert(1, f"That is more than the {PLATE} mm of the printer. Only something narrow can still fit, diagonally. Otherwise cut it or make it smaller.")
    if not all(map(stl.closed, models)):  # Bambu Studio's own "Fix model" exists only on Windows
        told.append("Its surface has holes, which the slicer may close wrongly and so change the shape: look at “See it print” before you print, or ask in the chat to repair it.")
    return models, told


def add(app, title, source, size):
    """Take in the file, all or nothing, and give back the name of the new part, which is being sliced by then."""
    title = "".join(c for c in unicodedata.normalize("NFC", re.split(r"[/\\]", title)[-1]) if c.isprintable()).strip()[-100:]
    if not title.lower().endswith((".stl", ".3mf")):
        raise ValueError("Only a model can become a part: an STL or 3MF file")
    if not re.fullmatch(r"\d{1,12}", size or "") or int(size) > LARGEST:
        raise ValueError(f"{title} is too large. {LARGEST // 1_000_000} MB is the most")
    left, plain = int(size), re.sub(r"[\W_]+", "-", title[:-4].lower()).strip("-")[:60].strip("-") or "model"
    parts.PROJECTS.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=parts.PROJECTS, prefix=".adding-") as d:  # beside the others, so that one step puts it in its place
        file, project = Path(d) / "file", Path(d) / "part"
        with file.open("xb") as f:
            while left and (chunk := source.read(min(left, 1 << 20))):
                f.write(chunk)
                left -= len(chunk)
        if left:
            raise ValueError(f"{title} did not arrive whole. Try again")
        with one:
            models, told = read(file, title)
            printos.begin(project, f"Added from the file {title}")
            names = [f"{plain}.stl"] if len(models) == 1 else [f"{plain}-{i + 1}.stl" for i in range(len(models))]
            if title.lower().endswith(".stl"):
                file.replace(project / "inputs" / names[0])
            else:
                for name, points in zip(names, models):
                    stl.write(project / "inputs" / name, points)
        printos.save(project / "project.json", printos.read(project / "project.json") | dict(models=names, settings=SETTINGS))
        printos.log(project, kind="added", run=None, text=" ".join([f"From the file {title}.", *told, "Chosen here: 2 walls, 15% infill, supports where needed."]))
        first = app.chat("")
        with first.lock:  # or a chat at work there would take this part for the one it is making
            name, n = plain, 1
            while (parts.PROJECTS / name).exists():
                n += 1
                name = f"{plain} {n}"
            first.known.add(name)
            project.rename(parts.PROJECTS / name)
    parts.slice_again(name, f"As it came, from {title}", app.changed)
    app.changed()
    return dict(name=name)


def tidy():
    """What an app that was stopped in the middle left behind."""
    for d in parts.PROJECTS.glob(".adding-*"):
        shutil.rmtree(d, ignore_errors=True)
