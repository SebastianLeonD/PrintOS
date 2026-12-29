"""The printed lines the app shows: in the right place, of the right kind, up to the right height. Expected values worked out by hand."""
import gzip
import http.client
import os
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from zipfile import ZipFile

import test_app
from app import lines, parts
from app.__main__ import PAGE

CORE = 'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02"'
# The model is 10 x 20 x 31 with its lowest corner at 0, 0. The slicer turned it a quarter to the left and put that corner at 100, 50:
# a point x, y of the model lies on the plate at 100 - y, 50 + x.
TURNED = "0 1 0 -1 0 0 0 0 1 100 50 0"
GCODE = """M73 P0 R60
; FEATURE: Custom
G1 X9 Y9 E5
; CHANGE_LAYER
; Z_HEIGHT: 0.2
; LAYER_HEIGHT: 0.2
M73 P1 R58
; OBJECT_ID: 7
; FEATURE: Sparse infill
; LINE_WIDTH: 0.45
G1 X100 Y52 F9000
G1 X90 Y52 E.3
; FEATURE: Outer wall
; LINE_WIDTH: 0.42
G1 X100 Y50
G1 X100 Y60 E.3
G1 X80 Y60 E-.1
M73 P9 R50
; CHANGE_LAYER
; Z_HEIGHT: 0.4
; LAYER_HEIGHT: 0.2
; FEATURE: Support interface
G1 X95 Y50 E.2
"""


def unpack(data):
    n = struct.unpack_from("<I", data)[0]
    return [struct.unpack_from("<ffII", data, 4 + 16 * i) for i in range(n)], list(struct.iter_unpack("<4hH4B", data[4 + 16 * n:]))


class Lines(test_app.Served):
    def sliced(self, gcode=GCODE, item=TURNED, number=1):
        run = self.run_of(self.one, number)
        with ZipFile(run / "slice.3mf", "w") as z:
            z.writestr("Metadata/model_settings.config", '<config><object id="2"><metadata key="name" value="1-a.stl"/></object><plate><model_instance>'
                       '<metadata key="object_id" value="2"/><metadata key="identify_id" value="7"/></model_instance></plate></config>')
            z.writestr("3D/3dmodel.model", f'<model {CORE}><resources><object id="2"><mesh><vertices><vertex x="0" y="0" z="1"/><vertex x="10" y="0" z="1"/><vertex x="0" y="20" z="31"/>'
                       f'</vertices><triangles><triangle v1="0" v2="1" v3="2"/></triangles></mesh></object></resources><build><item objectid="2" transform="{item}"/></build></model>')
            z.writestr("Metadata/plate_1.gcode", gcode)
        return run

    def get(self, query, **headers):
        c = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=30)
        self.addCleanup(c.close)
        c.request("GET", f"/api/lines?{query}", headers={"X-Key": self.app.key} | headers)
        r = c.getresponse()
        return r.status, r.read(), r.headers

    def test_every_line_lies_where_the_model_was_drawn(self):
        self.sliced()
        code, data, headers = self.get("name=one&run=run-0001")
        self.assertEqual((code, headers["Content-Encoding"]), (200, "gzip"))
        layers, found = unpack(gzip.decompress(data))
        # height, minutes gone when it is done, lines so far, those of its own that are seen from outside
        self.assertEqual([[round(v, 4) for v in layer] for layer in layers], [[0.2, 10, 2, 1], [0.4, 10, 3, 1]])
        self.assertEqual(found, [(0, 0, 1000, 0, 20, 42, 20, lines.WALL, 0), (200, 0, 200, 1000, 20, 45, 20, lines.FILL, 0),
                                 (1000, 2000, 0, 500, 40, 42, 20, lines.SUPPORT, 0)])

    def test_an_arc_stays_on_its_circle_and_ends_where_it_should(self):
        self.sliced("; Z_HEIGHT: 0.2\n; OBJECT_ID: 7\n; FEATURE: Outer wall\nG1 X100 Y55\nG3 X90 Y55 I-5 J0 E1\n")
        _, found = unpack(gzip.decompress(self.get("name=one&run=run-0001")[1]))
        # Around 95, 55 on the plate, which is 5, 5 on the model; half a circle from 5, 0 to 5, 10 through 10, 5.
        self.assertEqual((found[0][:2], found[-1][2:4]), ((500, 0), (500, 1000)))
        self.assertGreater(len(found), 8)
        self.assertGreater(max(f[2] for f in found), 990)
        for a, b in zip(found, found[1:]):
            self.assertEqual(a[2:4], b[:2])
        for f in found:
            for x, y in ((f[0], f[1]), (f[2], f[3]), ((f[0] + f[2]) / 2, (f[1] + f[3]) / 2)):
                self.assertAlmostEqual(((x - 500) ** 2 + (y - 500) ** 2) ** 0.5, 500, delta=3)

    def test_kinds(self):
        for feature, kind in (("Support transition", 4), ("Support", 4), ("Internal Bridge", 3), ("Bridge", 3), ("Top surface", 2), ("Bottom surface", 2), ("Overhang wall", 0),
                              ("Inner wall", 0), ("Gap infill", 1), ("Internal solid infill", 1), ("Skirt", 5), ("Brim", 5)):
            self.assertEqual(lines.kind_of(feature), kind, feature)

    def test_parts_printed_one_after_the_other_give_heights_but_no_time(self):
        self.sliced(GCODE + "; Z_HEIGHT: 0.2\n; FEATURE: Outer wall\nG1 X100 Y60 E1\n")
        layers, _ = unpack(gzip.decompress(self.get("name=one&run=run-0001")[1]))
        self.assertEqual([[round(v, 4) for v in layer] for layer in layers], [[0.2, -1, 3, 2], [0.4, -1, 4, 1]])

    def test_it_refuses(self):
        self.sliced()
        self.run_of(self.one, 2)
        for query in ("name=one&run=run-0002", "name=one&run=run-0009", "name=one&run=../runs/run-0001", "name=../one&run=run-0001", "name=one", ""):
            self.assertEqual(self.get(query)[0], 400, query)
        self.assertEqual(self.get("name=one&run=run-0001", **{"X-Key": "x"})[0], 403)
        self.assertFalse((parts.DATA / "lines").exists())
        with mock.patch.object(lines, "MOST", 2):
            code, said, _ = self.get("name=one&run=run-0001")
        self.assertEqual(code, 400)
        self.assertIn(b"too large", said)

    def test_a_slice_of_another_shape_is_not_shown(self):
        for n, item in ((1, "2 0 0 0 2 0 0 0 1 0 0 0"), (2, "1 0 0 0 1 0 0 0 2 0 0 0")):
            self.sliced(item=item, number=n)
            code, said, _ = self.get(f"name=one&run=run-000{n}")
            self.assertEqual(code, 400)
            self.assertIn(b"another shape", said)
        (self.one / "runs/run-0001/slice.3mf").write_bytes(b"no zip")
        self.assertEqual(self.get("name=one&run=run-0001")[0], 400)

    def test_it_is_read_once_and_the_store_stays_small(self):
        self.sliced()
        store = parts.DATA / "lines"
        store.mkdir(parents=True)
        for i in range(lines.KEEP):
            (store / f"{i}.gz").write_bytes(b"")
            os.utime(store / f"{i}.gz", (i, i))
        first = self.get("name=one&run=run-0001")[1]
        self.assertEqual(len(list(store.iterdir())), lines.KEEP)
        self.assertFalse((store / "0.gz").exists())
        with mock.patch.object(lines, "read", side_effect=AssertionError):
            self.assertEqual(self.get("name=one&run=run-0001")[1], first)

    def test_versions_say_what_can_be_seen_of_them(self):
        self.sliced()
        self.run_of(self.one, 2, stl=None, state="failed")
        self.assertEqual([(v["run"], v["models"], v["lines"]) for v in parts.show("one")["versions"]], [("run-0002", [], False), ("run-0001", ["a.stl"], True)])


@unittest.skipUnless(shutil.which("node"), "needs Node")
class OnThePage(unittest.TestCase):
    def test_what_is_drawn_and_how_two_versions_are_laid_on_each_other(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ("print", "view"):
                Path(d, f"{name}.mjs").write_text((PAGE / f"{name}.js").read_text().replace("'/view.js'", "'./view.mjs'"))
            Path(d, "try.mjs").write_text("""
import assert from 'node:assert/strict'; import { fit, runs, unpack } from './print.mjs';
const layers = [{ from: 0, to: 10, seen: 4 }, { from: 10, to: 20, seen: 5 }, { from: 20, to: 30, seen: 6 }];
assert.deepEqual(runs(layers, 0), []); assert.deepEqual(runs(layers, 2), [[0, 20]]);
assert.deepEqual(runs(layers, 3, 20), [[0, 4], [10, 20]]); // the lowest layer shows only its outside
assert.deepEqual(runs(layers, 3, 5), [[0, 4], [10, 5], [20, 10]]); // the top layer is always whole
const a = [0, 0, 0, 10, 0, 0, 0, 5, 2], moved = (x, y) => a.map((v, i) => v + [x, y, 0][i % 3]);
assert.deepEqual(fit(a, a), [0, 0, 0]);
assert.deepEqual(fit(a, moved(3, 4)), [-3, -4, 0]);
assert.deepEqual(fit(a, [0, 0, 0, 14, 0, 0, 0, 5, 2]), [0, 0, 0]); // 4 mm longer: it grew on one side, it did not move
const b = new ArrayBuffer(4 + 16 + 14), v = new DataView(b); v.setUint32(0, 1, true); v.setFloat32(4, .5, true); v.setFloat32(8, -1, true); v.setUint32(12, 1, true); v.setUint32(16, 1, true); v.setUint8(32, 4); v.setUint8(33, 2);
const u = unpack(b); assert.deepEqual([u.layers, u.kinds, u.models, u.lines.length], [[{ z: .5, minutes: -1, from: 0, to: 1, seen: 1 }], [4], 3, 14]);
""")
            done = subprocess.run(["node", Path(d, "try.mjs")], capture_output=True, text=True, timeout=30)
            self.assertEqual(done.returncode, 0, done.stderr)


if __name__ == "__main__":
    unittest.main()
