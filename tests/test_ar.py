"""A version as an iPhone shows it on a desk: true to size, standing as it prints, and only for whom may see it."""
import math
import re
import shutil
import struct
import subprocess
import tempfile
import unittest
import zipfile
from io import BytesIO
from pathlib import Path
from unittest import mock

from app import ar
from core import __main__ as printos
from test_add import binary, corners
import test_app


def lists(text):
    """The numbers of the scene: points, normals, corner numbers, and the outer box."""
    def threes(name):
        return [tuple(map(float, t.split(", "))) for t in re.findall(r"\(([^()]+)\)", re.search(rf"{re.escape(name)} = \[(.*?)\]", text)[1])]
    return threes("point3f[] points"), threes("normal3f[] normals"), [int(n) for n in re.search(r"faceVertexIndices = \[(.*?)\]", text)[1].split(", ")], threes("float3[] extent")


class OnTheDesk(test_app.Served):
    ask = test_app.Page.ask

    def scene(self, models, rotate=(0, 0, 0)):
        names = [f"{i}.stl" for i in range(len(models))]
        printos.save(self.one / "project.json", printos.read(self.one / "project.json") | dict(models=names, rotate=list(rotate)))
        folder = self.run_of(self.one, 1, stl=None)
        for name, points in zip(names, models):
            (folder / "source" / name).write_bytes(binary(points))
        code, data = self.ask("GET", "/api/ar?name=one&run=run-0001")
        self.assertEqual(code, 200, data)
        return data, zipfile.ZipFile(BytesIO(data)).read("part.usda").decode()

    def test_the_file_is_laid_out_as_apple_wants_it(self):
        data, text = self.scene([corners(10, 20, 30)])
        self.assertEqual(data[:4], b"PK\x03\x04")
        flags, packing = struct.unpack_from("<HH", data, 6)
        name, extra = struct.unpack_from("<HH", data, 26)
        self.assertEqual((flags, packing, data[30:30 + name]), (0, 0, b"part.usda"))
        self.assertEqual((30 + name + extra) % 64, 0)
        self.assertEqual(data[30 + name + extra:][:9], b"#usda 1.0")
        self.assertEqual(zipfile.ZipFile(BytesIO(data)).namelist(), ["part.usda"])
        self.assertIn("metersPerUnit = 1\n", text)
        self.assertIn('upAxis = "Y"', text)

    def test_metres_standing_on_the_desk_with_the_front_to_you(self):
        # 10 wide, 20 deep, 30 high in mm: half of the width and depth to each side of the middle, and up from 0
        points, normals, sides, box = lists(self.scene([corners(10, 20, 30)])[1])
        self.assertEqual(set(points), {(x, y, z) for x in (-0.005, 0.005) for y in (0, 0.03) for z in (-0.01, 0.01)})
        self.assertEqual(box, [(-0.005, 0, -0.01), (0.005, 0.03, 0.01)])
        self.assertEqual((len(sides), len(points)), (36, 24))  # each corner once for each of its three sides
        for i in range(0, 36, 3):
            a, b, c = (points[n] for n in sides[i:i + 3])
            u, v = [q - p for p, q in zip(a, b)], [q - p for p, q in zip(a, c)]
            way = u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]
            size = math.hypot(*way)
            for got, want in zip(normals[sides[i]], way):
                self.assertAlmostEqual(got, want / size)  # turned, not mirrored: the light falls on the outside

    def test_one_corner_goes_where_it_should(self):
        # a wedge whose only high corner is at the front left: x 0, y 0, z 30 of 10 x 20
        a, b, c, d = (0, 0, 0), (10, 0, 0), (0, 20, 0), (0, 0, 30)
        points = lists(self.scene([[a, c, b, a, b, d, b, c, d, c, a, d]])[1])[0]
        self.assertEqual({p for p in points if p[1]}, {(-0.005, 0.03, 0.01)})  # the front is towards you: plus Z

    def test_it_stands_as_it_prints(self):
        self.assertEqual(lists(self.scene([corners(10, 20, 30)], rotate=(90, 0, 0))[1])[3], [(-0.005, 0, -0.015), (0.005, 0.02, 0.015)])

    def test_models_stand_side_by_side(self):
        # 10 and 20 wide with 8 between: 38 in all, so from -19 to -9 and from -1 to 19
        points, _, _, box = lists(self.scene([corners(10, 10, 10), corners(20, 40, 5)])[1])
        self.assertEqual({(p[0], abs(p[2])) for p in points}, {(-0.019, 0.005), (-0.009, 0.005), (-0.001, 0.02), (0.019, 0.02)})
        self.assertEqual(box, [(-0.019, 0, -0.02), (0.019, 0.01, 0.02)])

    def test_too_fine_a_model_gets_coarser_but_not_smaller(self):
        ball, n = [], 40
        at = [[(25 * math.sin(math.pi * i / n) * math.cos(math.tau * j / n), 25 * math.sin(math.pi * i / n) * math.sin(math.tau * j / n), 25 * math.cos(math.pi * i / n)) for j in range(n)] for i in range(n + 1)]
        for i in range(n):
            for j in range(n):
                k = (j + 1) % n
                ball += [at[i][j], at[i + 1][j], at[i + 1][k], at[i][j], at[i + 1][k], at[i][k]]
        with mock.patch.object(ar, "MOST", 500):
            points, _, sides, box = lists(self.scene([ball])[1])
        self.assertLessEqual(len(sides), 1500)
        self.assertGreater(len(sides), 500)
        self.assertEqual(box, [(-0.025, 0, -0.025), (0.025, 0.05, 0.025)])
        self.assertTrue(all(0.02 < math.dist(p, (0, 0.025, 0)) < 0.03 for p in points))

    def test_only_for_the_owner_and_only_a_version_that_is_there(self):
        self.scene([corners(1, 1, 1)])
        self.assertEqual(self.ask("GET", "/api/ar?name=one&run=run-0001", X_Key="x")[0], 403)
        self.assertEqual(self.ask("GET", "/api/ar?name=one&run=run-0001", Host="evil.example")[0], 403)
        for q in ("name=../one&run=run-0001", "name=..&run=run-0001", "name=&run=run-0001", "name=two&run=run-0001", "name=one&run=../run-0001", "name=one&run=run-0002", "name=one", ""):
            self.assertIn(self.ask("GET", f"/api/ar?{q}")[0], (400, 404), q)

    @unittest.skipUnless(shutil.which("usdchecker"), "needs Apple's USD tools")
    def test_apples_own_checker_accepts_it(self):
        with tempfile.TemporaryDirectory() as d:
            file = Path(d) / "part.usdz"
            file.write_bytes(self.scene([corners(10, 20, 30)])[0])
            said = subprocess.run(["usdchecker", "--arkit", file], capture_output=True, text=True, timeout=60)
            self.assertEqual(said.returncode, 0, said.stdout + said.stderr)


if __name__ == "__main__":
    unittest.main()
