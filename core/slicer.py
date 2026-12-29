"""Slice with Bambu Studio from its own presets plus the project's settings. Never talks to a printer."""
import json
import os
import subprocess
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

APP = Path("/Applications/BambuStudio.app/Contents")
STUDIO = Path(os.environ.get("BAMBU_STUDIO", APP / "MacOS/BambuStudio"))
PRESETS = Path(os.environ.get("BAMBU_PRESETS", APP / "Resources/profiles/BBL"))


def preset(kind, name):
    """A preset holds only what differs from its parent, then its includes, then its own values."""
    path = PRESETS / kind / f"{name}.json"
    if not path.is_file():
        raise ValueError(f"Bambu Studio has no {kind} preset called {name!r}")
    own = json.loads(path.read_text(encoding="utf8"))
    merged = preset(kind, own["inherits"]) if own.get("inherits") else {}
    for include in own.get("include", []):
        merged |= preset(kind, include)
    merged |= own
    for key in ("inherits", "include"):
        merged.pop(key, None)
    return merged


def text(value):
    return str(int(value)) if isinstance(value, bool) else str(value)


def configure(profile, settings):
    """Return the three preset files to load, and every value the sliced file must then contain."""
    machine, process, filament = (preset(k, profile[n]) for k, n in
                                  (("machine", "printer"), ("process", "process"), ("filament", "filament")))
    fits = filament.get("compatible_printers")
    if fits and profile["printer"] not in fits:
        raise ValueError(f"{profile['filament']} is made for {', '.join(fits[:3])}, not for {profile['printer']}. Pick the preset that ends in this printer's name")
    machine["printer_settings_id"] = profile["printer"]
    process |= {"print_settings_id": profile["process"], "curr_bed_type": profile["plate"]}
    filament |= {"filament_settings_id": [profile["filament"]], "filament_colour": [profile["colour"]]}
    want = {"printer_settings_id": profile["printer"], "print_settings_id": profile["process"],
            "filament_settings_id": profile["filament"], "curr_bed_type": profile["plate"],
            "filament_colour": profile["colour"], "printer_model": machine["printer_model"],
            "nozzle_diameter": machine["nozzle_diameter"], "filament_type": filament["filament_type"]}
    changed = {"process": [], "filament": []}
    for key, value in settings.items():
        if key in want or key in machine:
            raise ValueError(f"{key} belongs to the printer profile. Use profile_changes, or for a filament "
                             f"value its own name, such as filament_{key.removeprefix('filament_')}")
        target = filament if key in filament else process
        changed["filament" if target is filament else "process"].append(key)
        target[key] = [text(value)] if isinstance(target.get(key), list) else text(value)
        want[key] = value
    # Without this list the Bambu Studio window goes back to the preset's own values when it opens the file.
    want["different_settings_to_system"] = [";".join(changed["process"]), ";".join(changed["filament"]), ""]
    return {"machine": machine, "process": process, "filament": filament}, want


def list_changes(plate, changed):
    """The command line leaves the list of changed settings empty, so write it into the finished file."""
    name = "Metadata/project_settings.config"
    fixed = plate.with_suffix(".tmp")
    with ZipFile(plate) as old, ZipFile(fixed, "w", ZIP_DEFLATED) as new:
        for item in old.infolist():
            data = old.read(item)
            if item.filename == name:
                data = json.dumps(json.loads(data) | {"different_settings_to_system": changed}, indent=4)
            new.writestr(item, data)
    fixed.replace(plate)


def run(folder, models, presets, changed):
    """Slice the models into folder/slice.3mf."""
    files = {}
    for kind, values in presets.items():
        files[kind] = folder / f"{kind}.json"
        files[kind].write_text(json.dumps(values), encoding="utf8")
    # Names, not full paths: Bambu Studio splits this list at every semicolon.
    command = [STUDIO, "--load-settings", "machine.json;process.json", "--load-filaments", "filament.json", "--arrange", "1", "--slice", "0",
               "--outputdir", folder, "--export-3mf", "slice.3mf", *(m.name for m in models)]
    log = folder / "studio.log"
    with log.open("wb") as out:
        code = subprocess.run(list(map(str, command)), cwd=folder, stdout=out,
                              stderr=subprocess.STDOUT, timeout=900).returncode
    for path in (*files.values(), folder / "plate_1.gcode", folder / "result.json"):
        path.unlink(missing_ok=True)  # repeated inside slice.3mf
    if code or not (folder / "slice.3mf").is_file():
        tail = log.read_text(errors="replace").strip()[-600:]
        raise ValueError(f"Bambu Studio could not slice this (exit {code}). {tail}")
    list_changes(folder / "slice.3mf", changed)
    return folder / "slice.3mf"
