"""A model file from elsewhere becomes a part: only its shapes, as the file places them, or nothing at all."""
import socket
import struct
import unittest
import zipfile
from io import BytesIO
from unittest import mock
from urllib.parse import quote

from app import add, parts
from core import __main__ as printos
from core import stl
from fake_studio import block
import test_app

SIDES = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
XML = ('<model unit="{unit}" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" '
       'xmlns:p="http://schemas.microsoft.com/3dmanufacturing/production/2015/06"><resources>{objects}</resources><build>{items}</build></model>')


def corners(x, y, z):
    c = [(a, b, d) for a in (0, x) for b in (0, y) for d in (0, z)]
    return [c[i] for a, b, d, e in SIDES for i in (a, b, d, a, d, e)]


def binary(points):
    return bytes(80) + struct.pack("<I", len(points) // 3) + b"".join(
        struct.pack("<12fH", 0, 0, 0, *points[i], *points[i + 1], *points[i + 2], 0) for i in range(0, len(points), 3))


def written(points):
    return ("solid x\n" + "".join("facet normal 0 0 0\nouter loop\n" + "".join("vertex {} {} {}\n".format(*p) for p in points[i:i + 3]) + "endloop\nendfacet\n"
                                  for i in range(0, len(points), 3)) + "endsolid x\n").encode()


def packed(objects="", items="", unit="millimeter", how=zipfile.ZIP_DEFLATED, start="", **more):
    out = BytesIO()
    with zipfile.ZipFile(out, "w", how) as z:
        z.writestr("3D/3dmodel.model", start + XML.format(unit=unit, objects=objects, items=items))
        for name, text in more.items():
            z.writestr({"config": "Metadata/model_settings.config", "inner": "3D/Objects/a.model", "prusa": "Metadata/Slic3r_PE_model.config", "gcode": "Metadata/plate_1.gcode",
                        "settings": "Metadata/project_settings.config", "outside": "../../outside.stl", "rels": "_rels/.rels", "other": "3D/other.model"}[name], text)
    return out.getvalue()


def thing(number, *size, more=""):
    return f'<object id="{number}" {more}>{block(0, size[0], 0, size[1], 0, size[2])}</object>'


CUBE, ITEM = thing(1, 10, 10, 10), '<item objectid="1"/>'


class Adding(test_app.Served):
    ask = test_app.Page.ask

    def setUp(self):
        super().setUp()
        self.sliced = []
        patch = mock.patch.object(parts, "slice_again", lambda name, why, done: self.sliced.append(name))
        patch.start()
        self.addCleanup(patch.stop)

    def add(self, title, data, **headers):
        return self.ask("POST", f"/api/add?file={quote(title)}", data, **headers)

    def took(self, title, data):
        code, said = self.add(title, data)
        self.assertEqual(code, 200, said)
        project = parts.PROJECTS / said["name"]
        config = printos.load(project)
        return said["name"], config, [stl.read(project / "inputs" / m) for m in config["models"]], printos.history(project)[-1]["text"]

    def refused(self, title, data, word):
        code, said = self.add(title, data)
        self.assertEqual(code, 400, title)
        self.assertIn(word, said["error"])
        self.assertEqual([p.name for p in parts.PROJECTS.iterdir()], ["one"], word)
        self.assertEqual(self.sliced, [])

    def test_an_stl_of_either_kind_becomes_a_part(self):
        for name, data in (("cable-clip-v2", binary(corners(30, 20, 5))), ("cable-clip-v2 2", written(corners(30, 20, 5))), ("cable-clip-v2 3", written(corners(30, 20, 5)))):
            got, config, models, note = self.took("Cable_Clip (v2).STL", data)
            self.assertEqual((got, config["request"], config["build"], config["models"], config["sizes"], config["rotate"]),
                             (name, "Added from the file Cable_Clip (v2).STL", [], ["cable-clip-v2.stl"], [], [0, 0, 0]))
            self.assertEqual(config["settings"], dict(wall_loops=2, sparse_infill_density="15%", enable_support=True))
            self.assertEqual((parts.PROJECTS / name / "inputs/cable-clip-v2.stl").read_bytes(), data)
            self.assertIn("It measures 30 x 20 x 5 mm. Chosen here", note)
        self.assertEqual(self.sliced, ["cable-clip-v2", "cable-clip-v2 2", "cable-clip-v2 3"])
        self.assertEqual([p.name for p in parts.PROJECTS.glob(".*")], [])

    def test_a_name_leads_nowhere_else(self):
        for title, name in (("../../evil.stl", "evil"), ("..\\..\\C:evil;x.stl", "c-evil-x"), (".hidden.stl", "hidden"), ("...stl", "model"), ("Gro\u0308ße\n.stl", "größe"), ("a" * 300 + ".stl", "a" * 60)):
            self.assertEqual(self.took(title, binary(corners(5, 5, 5)))[0], name)
        self.assertEqual(sorted(p.name for p in self.home.iterdir()), ["Projects", "claude"])

    def test_a_3mf_is_moved_turned_and_measured_as_it_says(self):
        # 1 x 2 x 3 cm, turned a quarter about Z: 2 x 1 x 3. Then twice as wide: 4 x 1 x 3 cm.
        whole = '<object id="7"><components><component p:path="/3D/Objects/a.model" objectid="1" transform="0 1 0 -1 0 0 0 0 1 9 9 9"/></components></object>'
        _, _, [model], note = self.took("a.3mf", packed(whole, '<item objectid="7" transform="2 0 0 0 1 0 0 0 1 100 100 0"/>', "centimeter", inner=XML.format(unit="centimeter", objects=thing(1, 1, 2, 3), items="")))
        self.assertEqual(stl.size(model), [40, 10, 30])
        self.assertAlmostEqual(stl.volume(model), 12000, places=1)
        self.assertEqual([min(p[i] for p in model) for i in range(3)], [0, 0, 0])
        self.assertIn("Its settings were not taken", note)
        # Two 10 mm cubes 25 mm apart in one object are one model, 35 mm long. The mirrored one is not inside out.
        pair = CUBE + '<object id="2"><components><component objectid="1"/><component objectid="1" transform="-1 0 0 0 1 0 0 0 1 35 0 0"/></components></object>'
        _, _, [model], _ = self.took("b.3mf", packed(pair, '<item objectid="2"/>'))
        self.assertEqual((stl.size(model), len(stl.bodies(model))), ([35, 10, 10], 2))
        for turned in ("1 0 0 0 1 0 0 0 1", "1 0 0 0 0 1 0 1 0", "0 1 0 1 0 0 0 0 1", "0 1 0 0 0 1 1 0 0", "0 0 1 1 0 0 0 1 0", "0 0 1 0 1 0 1 0 0", "1 2 3 0 1 4 5 6 0", "1 2 3 0 1 4 -5 -6 0", "2 1 1 1 1 0 1 1 1"):  # half of these mirror
            self.assertAlmostEqual(stl.volume(self.took("t.3mf", packed(CUBE, f'<item objectid="1" transform="{turned} 5 5 5"/>'))[2][0]), 1000, places=2, msg=turned)
        self.took("p.3mf", packed(CUBE, ITEM, prusa='<config><metadata key="volume_type" value="ModelPart"/><metadata key="modifier" value="0"/></config>'))
        self.assertEqual(stl.size(self.took("c.3mf", packed(thing(1, 1, 2, 3), ITEM, "inch"))[2][0]), [25.4, 50.8, 76.2])

    def test_the_file_says_which_model_is_the_main_one(self):
        rels = '<Relationships><Relationship Target="/3D/other.model" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/><Relationship Target="/x.png" Type="x/thumbnail"/></Relationships>'
        data = packed(CUBE, ITEM, rels=rels, other=XML.format(unit="millimeter", objects=thing(1, 3, 4, 5), items=ITEM))
        self.assertEqual(stl.size(self.took("a.3mf", data)[2][0]), [3, 4, 5])

    def test_each_thing_is_a_model_and_nothing_else_is_taken(self):
        config = '<config><plate/><plate/><object id="3"><part id="1" subtype="normal_part"/><part id="2" subtype="modifier_part"/></object></config>'
        objects = CUBE + thing(2, 90, 90, 90) + '<object id="3"><components><component objectid="1"/><component objectid="2"/></components></object>' + thing(4, 5, 6, 7) + thing(5, 80, 80, 80, more='type="support"')
        items = '<item objectid="3"/><item objectid="4" transform="1 0 0 0 1 0 0 0 1 400 0 9"/><item objectid="2" printable="0"/><item objectid="5"/>'
        name, chosen, models, note = self.took("set.3mf", packed(objects, items, config=config, gcode="G28 SECRET", settings="SECRET", outside="SECRET"))
        self.assertEqual((chosen["models"], [stl.size(m) for m in models]), (["set-1.stl", "set-2.stl"], [[10, 10, 10], [5, 6, 7]]))
        for said in ("The largest of its 2 models measures 10 x 10 x 10 mm", "The file had 2 plates. All 2 models are together here", "1 marked not to print was left out", "Helper shapes"):
            self.assertIn(said, note)
        kept = b"".join(p.read_bytes() for p in (parts.PROJECTS / name).rglob("*") if p.is_file())
        self.assertNotIn(b"SECRET", kept)

    def test_holes_are_told_and_not_refused(self):
        cube = corners(10, 10, 10)
        for title, data in (("a.stl", binary(cube[3:])), ("a.stl", written(cube[6:]))):  # one triangle missing, then a whole side
            note = self.took(title, data)[3]
            self.assertIn("Its surface has holes", note)
            self.assertIn("ask in the chat to repair it", note)
        self.assertNotIn("holes", self.took("a.stl", binary(cube))[3])

    def test_sizes(self):
        self.refused("m.stl", binary(corners(0.06, 0.04, 0.02)), "metres or inches")
        self.refused("m.stl", binary(corners(0.99, 0.5, 0.5)), "metres or inches")
        self.refused("m.stl", binary(corners(1001, 5, 5)), "over a metre")
        self.refused("m.stl", binary(corners(10, 10, 0)), "flat")
        self.assertNotIn("more than", self.took("fits.stl", binary(corners(256, 5, 5)))[3])
        self.assertIn("That is more than the 256 mm of the printer", self.took("long.stl", binary(corners(1000, 5, 1)))[3])
        self.took("small.stl", binary(corners(1, 1, 1)))

    def test_broken_and_hostile_files_leave_nothing_behind(self):
        cube, text = binary(corners(9, 9, 9)), written(corners(9, 9, 9))
        for data in (b"", b"hello", cube[:-1], bytes(84), text[:-100], text.replace(b"vertex 9 9 9", b"vertex nan 9 9"), text.replace(b"vertex 9 9 9", b"vertex 1e999 9 9"), b"PK"):
            self.refused("x.stl", data, "is broken")
        entity = '<!DOCTYPE a [<!ENTITY b "' + "c" * 99 + '">]>'
        around = '<object id="1"><components><component objectid="1"/></components></object>'
        for data in (b"", b"hello", packed(CUBE, ITEM)[:-30], packed(CUBE, ITEM, start=entity), packed(around, ITEM), packed(CUBE, '<item objectid="5"/>'), packed(CUBE, ITEM, how=zipfile.ZIP_LZMA),
                     packed(CUBE, ITEM, "mile"), packed(CUBE.replace('x="10"', 'x="nan"'), ITEM), packed(CUBE.replace('v1="4"', 'v1="-1"'), ITEM), packed(CUBE.replace('v1="4"', 'v1="8"'), ITEM),
                     packed(CUBE, '<item objectid="1" transform="1 0 0 0 1 0 0 0 1 0 0 0 7"/>'), packed(CUBE, '<item objectid="1" transform="inf 0 0 0 1 0 0 0 1 0 0 0"/>'), packed(CUBE + "<", ITEM)):
            self.refused("x.3mf", data, "is broken")
        self.refused("x.3mf", packed(CUBE + '<b:beamlattice xmlns:b="x"/>', ITEM), "can't be read here")
        with mock.patch(f"{__name__}.XML", XML.removesuffix("</model>")):
            self.refused("x.3mf", packed(CUBE, ITEM), "is broken")
        self.refused("x.gcode.3mf", packed(gcode="G28"), "no shape to print")
        self.refused("x.3mf", packed(CUBE, ITEM, config='<config><object id="1"><part id="1" subtype="negative_part"/></object></config>'), "cut out only while slicing")
        self.refused("x.3mf", packed(CUBE, ITEM, prusa='<config><metadata key="volume_type" value="ParameterModifier"/></config>'), "helper shapes")
        self.refused("x.3mf", packed(CUBE, ITEM, prusa='<config><metadata key="modifier" value="1"/></config>'), "helper shapes")
        self.refused("x.3mf", packed(CUBE, ITEM * 51), "more than 50 separate models")
        # 40 levels of twice the one before: 2 to the power 40 cubes from 4 KB
        two = '<component objectid="{0}"/><component objectid="{0}"/>'
        doubled = CUBE + "".join(f'<object id="{n}"><components>{two.format(n - 1)}</components></object>' for n in range(2, 42))
        self.refused("x.3mf", packed(doubled, '<item objectid="41"/>'), "too detailed")
        with mock.patch.object(add, "UNPACKED", 100_000):
            self.refused("x.3mf", packed(CUBE + " " * 100_000, ITEM), "too large once unpacked")
        with mock.patch.object(add, "TRIANGLES", 11):
            for title, data in (("x.stl", cube), ("x.stl", text), ("x.3mf", packed(CUBE, ITEM))):
                self.refused(title, data, "too detailed")
        for title in ("x.step", "x", "", "x.stl.zip"):
            self.refused(title, cube, "STL or 3MF")

    def test_a_small_file_cannot_ask_for_endless_work(self):
        dots = '<object id="1"><mesh><vertices>' + '<vertex x="0" y="0" z="0"/>' * 5000 + '</vertices><triangles/></mesh></object>'
        many = dots + '<object id="2"><components>' + '<component objectid="1"/>' * 700 + "</components></object>"  # 700 x 5000 corners to move, without one triangle
        self.refused("x.3mf", packed(many, '<item objectid="2"/>'), "too detailed")
        self.refused("x.3mf", packed(CUBE + '<object id="2"><components>' + '<component objectid="1"/>' * 10_001 + "</components></object>", ITEM), "too detailed")
        with mock.patch.object(add, "TRIANGLES", 1000):
            self.refused("x.3mf", packed(dots + thing(2, 9, 9, 9), '<item objectid="2"/>'), "too detailed")
        loose = [(x + a, b, c) for x in range(0, 60, 3) for a, b, c in corners(2, 2, 2)]
        with mock.patch.object(add, "PIECES", 19):
            self.refused("x.stl", binary(loose), "loose pieces")
        with mock.patch.object(add, "PIECES", 20):
            self.took("x.stl", binary(loose))

    def test_units_and_helper_shapes_inside_other_files(self):
        main = '<object id="7"><components><component p:path="/3D/Objects/a.model" objectid="1"/><component p:path="/3D/other.model" objectid="1"/></components></object>'
        inner = lambda unit, number, more="": XML.format(unit=unit, objects=thing(1, *number, more=more), items="")
        item = '<item objectid="7"/>'
        self.refused("x.3mf", packed(main, item, inner=inner("inch", (1, 1, 1)), other=inner("millimeter", (9, 9, 9))), "mixes units")
        self.refused("x.3mf", packed(CUBE.replace('<object id="1" >', '<object id="1"><metadatagroup><metadata name="cura:support_mesh">True</metadata></metadatagroup>'), ITEM), "helper shapes")
        # The helper has the same number as the real one in the other file
        _, _, [model], note = self.took("x.3mf", packed(main, item, inner=inner("millimeter", (50, 50, 50), 'type="support"'), other=inner("millimeter", (9, 8, 7))))
        self.assertEqual(stl.size(model), [9, 8, 7])
        self.assertIn("Helper shapes", note)

    def test_only_with_the_key_and_only_so_large(self):
        cube = binary(corners(9, 9, 9))
        self.app.phone = dict(login="me@x", host="mac.ts.net:8871")
        mine = dict(Host="mac.ts.net:8871", Tailscale_User_Login="me@x", X_Key="")
        self.assertEqual(self.add("x.stl", b"", **mine)[0], 403)  # no Origin: it could come from another site
        self.assertEqual(self.add("x.stl", cube, Origin="https://mac.ts.net:8871", **mine)[0], 200)

        def raw(size, body=b"", key=self.app.key, host=f"127.0.0.1:{self.server.server_port}", path="/api/add?file=y.stl"):
            with socket.create_connection(("127.0.0.1", self.server.server_port), timeout=10) as s:
                s.sendall(f"POST {path} HTTP/1.1\r\nHost: {host}\r\nX-Key: {key}\r\nContent-Length: {size}\r\n\r\n".encode() + body)
                s.shutdown(socket.SHUT_WR)
                return s.makefile("rb").read()
        self.assertIn(b"403", raw(50_000_000, key="x").split(b"\r\n")[0])  # answered without waiting for the file
        self.assertIn(b"403", raw(50_000_000, host="evil.example").split(b"\r\n")[0])
        self.assertIn(b"100 MB is the most", raw(100_000_001))
        self.assertIn(b"too large", raw(-1))
        self.assertIn(b"did not arrive whole", raw(len(cube), cube[:-1]))
        self.assertEqual(parts.names(), ["one", "x"])
        self.assertIn(b"400", raw(1_000_001, path="/api/send").split(b"\r\n")[0])  # everything else keeps its own limit

    def test_the_first_chat_does_not_take_it_for_its_own(self):
        first = self.app.chat("")
        first.busy, first.known = True, set(parts.names())
        name = self.took("x.stl", binary(corners(9, 9, 9)))[0]
        self.assertFalse(self.app.made(name))
        self.part("its-own")
        self.assertTrue(self.app.made("its-own"))

    def test_what_a_stopped_app_left_is_cleared(self):
        (parts.PROJECTS / ".adding-x/part").mkdir(parents=True)
        self.assertEqual(parts.names(), ["one"])
        add.tidy()
        self.assertEqual([p.name for p in parts.PROJECTS.iterdir()], ["one"])


if __name__ == "__main__":
    unittest.main()
