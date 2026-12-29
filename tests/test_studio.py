"""Hand edits, written by Studio's own editing engine, must reach the printed model and live beside edits made in the script."""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import __main__ as printos
from core import stl

PYTHON = Path("/Applications/Studio.app/Contents/Resources/studio/python/bin/python3")
PLATE = '''import build123d as bd
from cad import model
from cad.sketch import Sketch

WIDTH = 40.0
THICK = 5.0


@model
def plate():
    outline = Sketch("Outline", plane="Top")
    outline.rectangle((0, 0), (WIDTH, 30))
    part = bd.extrude(outline.face(), amount=THICK)
    return part


if __name__ == "__main__":
    plate().export("plate.stl")
'''


@unittest.skipUnless(os.environ.get("PRINTOS_CAD") and PYTHON.exists(), "needs Studio: PRINTOS_CAD=1")
class HandEdits(unittest.TestCase):
    def studio(self, **change):
        """What Studio's window sends when a person changes something."""
        request = dict(script=str(self.script), root=str(self.folder), mesh=False, units="mm")

        def send(more):
            ran = subprocess.run([PYTHON, "-P", "-m", "cad.edit.tracer", json.dumps(request | more)], capture_output=True, text=True, timeout=300)
            reply = json.loads(ran.stdout)
            self.assertTrue(reply["ok"], reply.get("error"))
            return reply
        read = send({})
        return send(dict(op="edit", files=read["files"], **change(read) if callable(change := change["change"]) else change))

    def built(self):
        subprocess.run(["cad", "run", "plate.py"], cwd=self.folder, check=True, capture_output=True, timeout=600)
        return stl.read(self.folder / "plate.stl")

    def test_hand_and_script_take_turns(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, UV_OFFLINE="1"):
            printos.choose_cad()
            self.folder = Path(d).resolve()
            self.script = self.folder / "plate.py"
            self.script.write_text(PLATE)
            self.studio(change=lambda read: dict(literal=next(p["id"] for p in read["params"] if p["name"] == "WIDTH"), text="50"))
            self.script.write_text(self.script.read_text().replace("THICK = 5.0", "THICK = 8.0"))  # the AI's turn
            self.studio(change=dict(sketch=dict(op=dict(kind="new", plane="Top"))))
            row = dict(file="plate.py", line=next(n for n, line in enumerate(self.script.read_text().splitlines(), 1) if '"Sketch1"' in line))
            self.studio(change=dict(sketch=row | dict(op=dict(kind="draw", entity="circle", center=dict(at=[15, 10]), radius=6))))
            self.studio(change=dict(command=dict(command="cut", selection=[], sketch=row | dict(name="Sketch1", regions=1),
                                                 inputs=dict(end="blind", depth="8"))))
            points = self.built()
        self.assertEqual(stl.size(points), [50, 30, 8])
        found, kind = stl.across(points, 0, (15, 10, 4))
        self.assertEqual(kind, "gap")
        self.assertAlmostEqual(found, 12, delta=0.05)


if __name__ == "__main__":
    unittest.main()
