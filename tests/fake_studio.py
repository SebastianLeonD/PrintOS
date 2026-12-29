"""Stands in for Bambu Studio in tests: writes a sliced file from the settings and models it is given."""
import hashlib
import json
import os
import sys
import zipfile
from pathlib import Path

GOOD = """; HEADER
M83
; Z_HEIGHT: 0.2
; FEATURE: Outer wall
G1 X0 Y0
G1 X40 Y0 E2
; Z_HEIGHT: 0.4
; FEATURE: Outer wall
G1 X0 Y0
G1 X40 Y0 E2
"""


def write(path, settings, objects=1, gcode=GOOD, outside="false", skipped="false", md5=None, plates=1):
    parts = f'<object skipped="{skipped}"/>' * objects
    plate = (f'<plate><metadata key="outside" value="{outside}"/><metadata key="prediction" value="600"/>'
             f'<metadata key="weight" value="10"/>{parts}</plate>')
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("Metadata/project_settings.config", json.dumps(settings))
        z.writestr("Metadata/slice_info.config", f"<config>{plate * plates}</config>")
        z.writestr("Metadata/plate_1.gcode", gcode)
        z.writestr("Metadata/plate_1.gcode.md5", md5 or hashlib.md5(gcode.encode()).hexdigest())
        z.writestr("Metadata/plate_1.png", b"picture")


if __name__ == "__main__":
    args = sys.argv[1:]
    if os.environ.get("FAKE_FAIL"):
        sys.exit("fake slicer failure")
    settings = {}
    for option in {"--load-settings", "--load-filaments"} & set(args):
        for name in args[args.index(option) + 1].split(";"):
            settings |= json.loads(Path(name).read_text())
    settings |= json.loads(os.environ.get("FAKE_SETTINGS", "{}"))
    models = [a for a in args if a.endswith(".stl")]
    write(args[args.index("--export-3mf") + 1], settings, len(models), os.environ.get("FAKE_GCODE", GOOD))
