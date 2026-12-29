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

BAR = (0, 40, -0.2, 0.2, 0, 0.4)  # the part that GOOD prints: x from, to, y from, to, z from, to


def block(x0, x1, y0, y1, z0, z1):
    """Six sides as (corners, triangles), the way a 3MF file writes them."""
    corners = [(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
    sides = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    points = "".join(f'<vertex x="{x}" y="{y}" z="{z}"/>' for x, y, z in corners)
    faces = "".join(f'<triangle v1="{a}" v2="{b}" v3="{c}"/><triangle v1="{a}" v2="{c}" v3="{d}"/>' for a, b, c, d in sides)
    return f"<mesh><vertices>{points}</vertices><triangles>{faces}</triangles></mesh>"


def shapes(z, parts):
    """Each part is (name, box, transform), stored like Bambu Studio does: the mesh in its own file, moved into place twice."""
    xml = ('<model xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" '
           'xmlns:p="http://schemas.microsoft.com/3dmanufacturing/production/2015/06"><resources>{}</resources>{}</model>')
    objects = items = names = ""
    for i, (name, box, transform) in enumerate(parts, 1):
        z.writestr(f"3D/Objects/object_{i}.model", xml.format(f'<object id="1">{block(*box)}</object>', ""))
        objects += (f'<object id="{i + 1}"><components><component p:path="/3D/Objects/object_{i}.model" objectid="1" '
                    'transform="1 0 0 0 1 0 0 0 1 0 0 5"/></components></object>')
        items += f'<item objectid="{i + 1}" transform="{transform}"/>'
        names += f'<object id="{i + 1}"><metadata key="name" value="{name}"/></object>'
    z.writestr("3D/3dmodel.model", xml.format(objects, f"<build>{items}</build>"))
    z.writestr("Metadata/model_settings.config", f"<config>{names}</config>")


STAY = "1 0 0 0 1 0 0 0 1 0 0 -5"


def write(path, settings, objects=1, gcode=GOOD, outside="false", skipped="false", md5=None, plates=1,
          parts=(("bar.stl", BAR, STAY),), warnings=("not_support_traditional_timelapse",)):
    version = '<header_item key="X-BBL-Client-Type" value="slicer"/><header_item key="X-BBL-Client-Version" value="02.09.02.65"/>'
    listed = f'<object skipped="{skipped}"/>' * objects
    plate = (f'<plate><metadata key="outside" value="{outside}"/><metadata key="prediction" value="600"/>'
             f'<metadata key="weight" value="10"/>{listed}'
             + "".join(f'<warning msg="{w}" level="2"/>' for w in warnings) + "</plate>")
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("Metadata/project_settings.config", json.dumps(settings))
        z.writestr("Metadata/slice_info.config", f"<config><header>{version}</header>{plate * plates}</config>")
        z.writestr("Metadata/plate_1.gcode", gcode)
        z.writestr("Metadata/plate_1.gcode.md5", md5 or hashlib.md5(gcode.encode()).hexdigest())
        z.writestr("Metadata/plate_1.png", b"picture")
        shapes(z, parts)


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
