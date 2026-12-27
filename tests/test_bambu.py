import hashlib
import io
import json
from pathlib import Path
import unittest
import zipfile

from validators.bambu import check

PROFILE = json.loads((Path(__file__).resolve().parents[1] / "profiles/a1.json").read_text())


HEADER = b"; total layer number: 1\n"
MOTION = b"M83\n; CHANGE_LAYER\n; FEATURE: Outer wall\nG1 X25.2 Y33.4 E.12\n"


def example(motion=MOTION, extra="", outside="false", color="#FFFFFF", corrupt=False, **settings):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        z.writestr("Metadata/project_settings.config", json.dumps(PROFILE | settings))
        z.writestr("Metadata/slice_info.config", f"""<config><plate>
        <metadata key="index" value="1"/><metadata key="outside" value="{outside}"/>
        <metadata key="weight" value="2"/><metadata key="prediction" value="10"/>
        <metadata key="nozzle_diameters" value="0.4"/>
        <object skipped="false"/>{extra}<filament type="PLA" color="{color}"/>
        </plate></config>""")
        code = HEADER + motion
        z.writestr("Metadata/plate_1.gcode", code + (b"changed" if corrupt else b""))
        z.writestr("Metadata/plate_1.gcode.md5", hashlib.md5(code, usedforsecurity=False).hexdigest())
    return data


class TestBambu(unittest.TestCase):
    def test_consistent(self):
        self.assertEqual(check(example(), PROFILE), [])

    def test_missing_extrusion(self):
        for line in (b"", b"G1 E1", b"G1 X2 E0", b"G1 X2 E-2", b"G1 X3 ; E1"):
            with self.subTest(line=line):
                self.assertTrue(check(example(motion=MOTION.split(b"G1")[0] + line), PROFILE))
        self.assertTrue(check(example(motion=b""), PROFILE))

    def test_partial_plate(self):
        self.assertTrue(check(example(extra='<object skipped="true"/>'), PROFILE))

    def test_invalid(self):
        for changes in [dict(printer_model="Other"), dict(curr_bed_type="Smooth"),
                        dict(nozzle_diameter=["0.6"]), dict(outside="true"),
                        dict(color="#000000"), dict(corrupt=True)]:
            with self.subTest(**changes):
                self.assertTrue(check(example(**changes), PROFILE))
        self.assertTrue(check(io.BytesIO(b"bad"), PROFILE))
