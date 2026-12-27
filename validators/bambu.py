"""Inspect a local single-plate Bambu Studio project without controlling a printer."""
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from zipfile import BadZipFile, ZipFile


def has_extrusion(stream):
    """Look for positive relative extrusion on a Bambu model path, excluding purge."""
    relative = layer = model = False
    for raw in stream:
        if raw.startswith(b"; CHANGE_LAYER"):
            layer, model = True, False
        elif raw.startswith(b"; FEATURE:"):
            model = layer and raw.strip().endswith(
                (b"wall", b"surface", b"infill", b"Bridge", b"shell"))
        fields = raw.partition(b";")[0].split()
        if not fields:
            continue
        if fields[0] in (b"M82", b"M83"):
            relative = fields[0] == b"M83"
        if relative and model and fields[0] in (b"G1", b"G2", b"G3"):
            if (any(re.fullmatch(rb"[XY]-?(?:[0-9]+|[0-9]*[.][0-9]+)", f)
                    for f in fields[1:])
                    and any(re.fullmatch(rb"E(?:[0-9]+|[0-9]*[.][0-9]+)", f)
                            and float(f[1:]) > 0 for f in fields[1:])):
                return True
    return False


def check(path, profile):
    errors = []
    try:
        with ZipFile(path) as z:
            if len(set(z.namelist())) != len(z.namelist()):
                return ["Duplicate archive entries"]
            settings = json.loads(z.read("Metadata/project_settings.config"))
            if not isinstance(settings, dict):
                return ["Invalid project settings"]
            for key, expected in profile.items():
                if settings.get(key) != expected:
                    errors.append(f"Unexpected {key}: {settings.get(key)!r}")
            plates = ET.fromstring(z.read("Metadata/slice_info.config")).findall("plate")
            name = "Metadata/plate_1.gcode"
            if len(plates) != 1 or [n for n in z.namelist() if n.endswith(".gcode")] != [name]:
                return errors + ["Expected one sliced plate"]
            plate = plates[0]
            meta = {m.get("key"): m.get("value") for m in plate.findall("metadata")}
            if meta.get("index") != "1" or meta.get("outside") != "false":
                errors.append("Plate index or bounds invalid")
            objects = plate.findall("object")
            if any(o.get("skipped") != "false" for o in objects):
                errors.append("Skipped or unconfirmed object on plate")
            if not objects:
                errors.append("No printable object")
            for key in ("prediction", "weight"):
                if not float(meta.get(key, 0)) > 0:
                    errors.append(f"Missing or invalid {key}")
            if meta.get("nozzle_diameters") != profile["nozzle_diameter"][0]:
                errors.append("Plate nozzle mismatch")
            materials = [(m.get("type"), m.get("color")) for m in plate.findall("filament")]
            if materials != list(zip(profile["filament_type"], profile["filament_colour"])):
                errors.append("Plate filament mismatch")
            with z.open(name) as stream:
                if not has_extrusion(stream):
                    errors.append("No model path with positive relative extrusion")
            with z.open(name) as stream:
                header = stream.read(4096)
                if not re.search(rb"; total layer number: [1-9]\d*", header):
                    errors.append("Missing printed layers")
                digest = hashlib.md5(header, usedforsecurity=False)
                for chunk in iter(lambda: stream.read(1048576), b""):
                    digest.update(chunk)
            if digest.hexdigest().encode() != z.read(name + ".md5").strip().lower():
                errors.append("G-code checksum mismatch")
    except (BadZipFile, OSError, KeyError, ValueError, TypeError, ET.ParseError,
            RuntimeError, IndexError, EOFError) as exc:
        errors.append(f"Cannot verify project: {exc}")
    return errors
