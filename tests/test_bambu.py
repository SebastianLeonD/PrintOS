import hashlib
import io
import json
from pathlib import Path
import unittest
import zipfile

from validators.bambu import check

PROFILE = json.loads((Path(__file__).resolve().parents[1] / "profiles/a1.json").read_text())


def example(outside="false", color="#FFFFFF", corrupt=False, **settings):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        z.writestr("Metadata/project_settings.config", json.dumps(PROFILE | settings))
        z.writestr("Metadata/slice_info.config", f"""<config><plate>
        <metadata key="index" value="1"/><metadata key="outside" value="{outside}"/>
        <metadata key="weight" value="2"/><metadata key="prediction" value="10"/>
        <metadata key="nozzle_diameters" value="0.4"/>
        <object skipped="false"/><filament type="PLA" color="{color}"/>
        </plate></config>""")
        code = b"; total layer number: 20\n"
        z.writestr("Metadata/plate_1.gcode", code + (b"changed" if corrupt else b""))
        z.writestr("Metadata/plate_1.gcode.md5", hashlib.md5(code, usedforsecurity=False).hexdigest())
    return data


class TestBambu(unittest.TestCase):
    def test_consistent(self):
        self.assertEqual(check(example(), PROFILE), [])

    def test_invalid(self):
        for changes in [dict(printer_model="Other"), dict(curr_bed_type="Smooth"),
                        dict(nozzle_diameter=["0.6"]), dict(outside="true"),
                        dict(color="#000000"), dict(corrupt=True)]:
            with self.subTest(**changes):
                self.assertTrue(check(example(**changes), PROFILE))
        self.assertTrue(check(io.BytesIO(b"bad"), PROFILE))
