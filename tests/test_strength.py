"""Layer strength against answers worked out by hand."""
import base64
import json
import math
import random
import re
import sys
import tempfile
import unittest
from pathlib import Path

import test_project
from core import stl
from core.strength import across, along, compare, picture, up

DECK = """*NODE, NSET=NALL
1, 0, 0, 0
2, 8, 0, 0
3, 0, 8, 0
4, 0, 0, 8
5, 0, 0, 100
6, 8, 0, 100
7, 0, 8, 100
8, 0, 0, 108
*ELEMENT, TYPE=C3D10, ELSET=PART0
1, 1, 2, 3, 4, 9, 9, 9, 9, 9, 9
2, 5, 6, 7, 8, 9, 9, 9, 9, 9, 9
*NSET, NSET=NHELD
5, 6,
7
*STEP
"""
DAT = """
 displacements (vx,vy,vz) for set NALL and time  0.1000000E+01

         1  9.0E+09  9.0E+09  9.0E+09

 stresses (elem, integ.pnt.,sxx,syy,szz,sxy,sxz,syz) for set PART0 and time  0.1000000E+01

         1   1  0.0E+00  0.0E+00  4.0E+00  0.0E+00  0.0E+00  0.0E+00
         1   2  0.0E+00  0.0E+00  2.0E+00  0.0E+00  0.0E+00  0.0E+00
         1   3  0.0E+00  0.0E+00  2.0E+00  0.0E+00  0.0E+00  0.0E+00
         1   4  0.0E+00  0.0E+00  2.0E+00  0.0E+00  0.0E+00  0.0E+00
         2   1  0.0E+00  0.0E+00  9.9E+01  0.0E+00  0.0E+00  0.0E+00
         2   2  0.0E+00  0.0E+00  2.0E+00  0.0E+00  0.0E+00  0.0E+00
         2   3  0.0E+00  0.0E+00  2.0E+00  0.0E+00  0.0E+00  0.0E+00
         2   4  0.0E+00  0.0E+00  2.0E+00  0.0E+00  0.0E+00  0.0E+00

 total force (fx,fy,fz) for set NHELD and time  0.1000000E+01

         5  5.0E+00  5.0E+00  5.0E+00
"""
FAKE_CAD = """#!/bin/sh
if [ "$4" = --json ]; then cat "{d}/faces"; exit 0; fi
if [ "$1" = step ]; then echo "$5" > "{d}/study"; mkdir -p "$7"; cp "{d}/deck" "$7/ccx.inp"; cp "{d}/result" "$7/result.json"; exit ${CODE:-1}; fi
cp "{d}/dat" ccx.dat
"""


class Layers(unittest.TestCase):
    def test_a_pulled_bar(self):
        # 1 MPa along Z. Upright the layers take all of it, lying down none. Tilted by a: pull cos2(a), shear cos(a)sin(a).
        pulled = (0, 0, 1, 0, 0, 0)
        for degrees, expected in (((0, 0, 0), 1), ((180, 0, 0), 1), ((90, 0, 0), 0), ((0, 90, 0), 0), ((0, 0, 70), 1),
                                  ((45, 0, 0), math.sqrt(.25 + 3 * .25)), ((0, 30, 0), math.sqrt(.75 ** 2 + 3 * .75 * .25))):
            self.assertAlmostEqual(across(pulled, up(degrees)), expected, places=9, msg=degrees)
        self.assertEqual(along(pulled), 1)

    def test_pressing_layers_together_is_harmless_but_sliding_is_not(self):
        self.assertEqual(across((0, 0, -50, 0, 0, 0), (0, 0, 1)), 0)
        self.assertAlmostEqual(across((0, 0, -50, 0, 2, 0), (0, 0, 1)), 2 * math.sqrt(3))
        self.assertAlmostEqual(along((0, 0, 0, 2, 0, 0)), 2 * math.sqrt(3))
        self.assertEqual(along((7, 7, 7, 0, 0, 0)), 0)
        # Two shears at once: 3 * (1 + 4 + 9) = 42. Pull 1, 0, 0 along X with shears 2 and 3 on that plane: 1 + 3 * 13 = 40.
        self.assertAlmostEqual(along((0, 0, 0, 1, 2, 3)), math.sqrt(42))
        self.assertAlmostEqual(across((1, 0, 0, 2, 3, 99), (1, 0, 0)), math.sqrt(40))
        self.assertAlmostEqual(across((9, 1, 9, 2, 99, 3), (0, 1, 0)), math.sqrt(40))
        # Half way between Y and Z only the shear between them acts there as pure pull.
        self.assertAlmostEqual(across((0, 0, 0, 0, 0, 5), (0, math.sqrt(.5), math.sqrt(.5))), 5)

    def test_up_is_the_side_that_ends_on_top(self):
        # Turned 90 about X, the model's Y points up. Turned 90 about Y, its X points down.
        for degrees, expected in (((0, 0, 0), (0, 0, 1)), ((90, 0, 0), (0, 1, 0)), ((0, 90, 0), (-1, 0, 0)), ((90, 90, 0), (-1, 0, 0))):
            for got, want in zip(up(degrees), expected):
                self.assertAlmostEqual(got, want)

    def test_turning_the_part_over_changes_nothing(self):
        rng = random.Random(5)
        for _ in range(200):
            s, a = [rng.uniform(-9, 9) for _ in range(6)], rng.uniform(-180, 180)
            self.assertAlmostEqual(across(s, up((a, 0, 0))), across(s, up((a + 180, 0, 0))), places=6)


class BesideHeldFaces(unittest.TestCase):
    def test_two_millimetres_are_left_out_and_reported(self):
        # Element 1 has its middle at (2, 2, 2). A held point 1.9 mm away hides it, one 2.1 mm away does not.
        for gap, first, beside in ((1.9, 99, 4), (2.1, 4, 0)):
            with self.subTest(gap), tempfile.TemporaryDirectory() as d:
                held = DECK.split("*NSET")[0].replace("*ELEMENT", f"9, 2, 2, {2 - gap}\n*ELEMENT") + "*NSET, NSET=NHELD\n9\n"
                (Path(d) / "ccx.inp").write_text(held)
                (Path(d) / "ccx.dat").write_text(DAT.replace("9.9E+01", "3.0E+00") if gap > 2 else DAT)
                results, left_out = compare(Path(d), [(0, 0, 0)], (37, 16))
                self.assertEqual((results[0][3], left_out), (first, beside))


class Picture(unittest.TestCase):
    def drawn(self, pose, deck=DECK, dat=DAT):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "ccx.inp").write_text(deck)
            (Path(d) / "ccx.dat").write_text(dat.replace("         1  9.0E+09  9.0E+09  9.0E+09", "".join(f"         {n}  0.0E+00  0.0E+00  {n}.0E-01\n" for n in range(1, 10))))
            return picture(Path(d), pose, (31, 14))

    def test_each_place_says_how_many_times_stronger_it_is(self):
        # 4 MPa along Z. Standing: 14 / 4 between layers. On its side: 31 / 4 in the plastic. The upper body is held: unknown.
        for pose, times, tip, middle in (((0, 0, 0), 3.5, [0, 0, 8], [2, 2, 2]), ((90, 0, 0), 7.75, [0, -8, 0], [2, -2, 2])):
            with self.subTest(pose):
                got = self.drawn(pose)
                by_place = dict(zip(map(tuple, got["points"]), got["times"]))
                self.assertEqual(len(by_place), 8)
                self.assertEqual((by_place[tuple(tip)], list(by_place.values()).count(times), list(by_place.values()).count(None)), (times, 4, 4))
                self.assertEqual(got["weakest"]["place"], middle)
                n = got["points"].index(tip)  # node 4 moves 0.4 mm along the model's Z, so along -Y once it lies on its side
                self.assertEqual(got["bends"][n], [0, 0, .4] if pose == (0, 0, 0) else [0, -.4, 0])

    def test_plastic_without_any_stress_is_the_strongest(self):
        got = self.drawn((0, 0, 0), dat=DAT.replace("4.0E+00", "0.0E+00").replace("2.0E+00", "0.0E+00"))
        self.assertEqual(max(filter(None, got["times"])), 99)

    def test_only_the_outside_and_the_right_way_round(self):
        more = DECK.replace("*ELEMENT", "9, 8, 8, 8\n*ELEMENT").replace("*NSET", "3, 2, 3, 4, 9, 9, 9, 9, 9, 9, 9\n*NSET")
        dat = DAT.replace("\n total", "".join(f"         3   {i}  0.0E+00  0.0E+00  7.0E+00  0.0E+00  0.0E+00  0.0E+00\n" for i in range(1, 5)) + "\n total")
        got = self.drawn((0, 0, 0), more, dat)
        self.assertEqual(len(got["faces"]), 10)  # three bodies of four sides, less the shared wall counted twice
        # 8 x 8 x 8 / 6 for each corner body, and a third of the cube for the one between: 85.33 + 85.33 + 170.67
        self.assertAlmostEqual(stl.volume([got["points"][n] for three in got["faces"] for n in three]), 1024 / 3, places=3)
        self.assertEqual(sorted(filter(None, got["times"])), [2, 2, 2, 2, 3.5])  # a point is as weak as the weaker side of it


class Command(test_project.Workbench):
    def setUp(self):
        super().setUp()
        (self.root / "deck").write_text(DECK)
        (self.root / "dat").write_text(DAT)
        (self.root / "faces").write_text(json.dumps({"faces": [
            {"ref": "clip/face 1", "center_mm": [0, 0, 0], "hint": "plane, normal -Z", "area_mm2": 9},
            {"ref": "clip/face 2", "center_mm": [0, 0, 9], "hint": "plane, normal +Z", "area_mm2": 9}]}))
        (self.root / "result").write_text(json.dumps({"measurements": {"a": 1}, "findings": [
            {"code": "large_displacement", "message": "It moves a lot"}, {"code": "yields", "message": "hidden"}]}))
        cad = self.root / "bin/cad"
        cad.parent.mkdir()
        cad.write_text(FAKE_CAD.replace("{d}", str(self.root)))
        cad.chmod(0o755)
        self.path = f"{cad.parent}:/usr/bin:/bin"

    def ready_to_test(self, **changes):
        self.start(**changes)
        # the design script writes both files, as a real one does
        (self.p / "inputs/make.py").write_text(
            "import base64\nopen('clip.step', 'w').write('x')\n"
            f"open('clip.stl', 'wb').write(base64.b64decode({base64.b64encode((self.p / 'inputs/clip.stl').read_bytes())!r}))\n")
        self.config(build=[sys.executable, "make.py"])
        (self.p / "inputs/load.json").write_text(json.dumps({"fixtures": [{"faces": ["at 0,0.5,0"]}], "loads": [{"faces": ["at 0,0,8", "kept"]}]}))
        self.run_("slice", "--why", "x")

    def test_strength_of_each_pose(self):
        self.ready_to_test()
        said = self.run_("strength", "clip.step", "load.json", PATH=self.path)
        # 4 MPa: upright 14 / 4 between layers, lying down 31 / 4 in the plastic. The 99 sits on a held face.
        self.assertRegex(said, r"(?m)^0,0,0 +3\.5  between layers, 4\.0 MPa near \(2, 2, 2\)  <- now$")
        self.assertRegex(said, r"(?m)^90,0,0 +7\.7  in the plastic")
        self.assertEqual(json.loads((self.root / "study").read_text()),
                         {"fixtures": [{"faces": ["clip/face 1"]}], "loads": [{"faces": ["clip/face 2", "kept"]}]})
        self.assertIn("at 0,0,8: plane, normal +Z, 9 mm2", said)
        self.assertIn("reads up to 99.0 MPa", said)
        self.assertIn("It moves a lot", said)
        self.assertNotIn("hidden", said)
        self.assertIn("strength run-0001: 3.5 times what load.json needs", self.page())
        self.assertEqual(list(self.p.glob("runs/*/strength/load/ccx.*")), [])
        self.assertTrue(list(self.p.glob("runs/*/strength/load/result.json")))
        self.assertRegex(self.run_("strength", "clip.step", "load.json", "--limits=40,2", PATH=self.path), r"0,0,0 +0\.5  between")
        self.run_("status")

    def test_the_app_gets_the_same_answer(self):
        (self.root / "dat").write_text(DAT.replace("         1  9.0E+09  9.0E+09  9.0E+09", "\n".join(f"  {n}  0.0  0.0  0.0" for n in range(1, 9))))
        self.ready_to_test()
        self.run_("strength", "clip.step", "load.json", PATH=self.path)
        kept = json.loads((self.p / "runs/run-0001/strength/load/strain.json").read_text())
        self.assertEqual((kept["holds"], kept["where"], min(filter(None, kept["times"]))), (3.5, "between layers", 3.5))

    def test_the_answer_stands_when_the_picture_can_not_be_made(self):
        self.ready_to_test()  # this solver file has the bend of one point only
        self.assertIn("cannot show this in colours", self.run_("strength", "clip.step", "load.json", PATH=self.path))
        self.assertIn("3.5 times what load.json needs", self.page())

    def test_just_under_three_does_not_read_as_three(self):
        (self.root / "dat").write_text(DAT.replace("4.0E+00", "4.7E+00"))  # 14 / 4.7 = 2.979
        self.ready_to_test()
        self.assertRegex(self.run_("strength", "clip.step", "load.json", PATH=self.path), r"(?m)^0,0,0 +2\.9 ")
        self.assertIn("2.9 times", self.page())

    def test_a_partial_answer_is_no_answer(self):
        self.ready_to_test()
        rows = DAT.splitlines(keepends=True)
        cut = next(i for i, r in enumerate(rows) if r.startswith("         1   2"))
        for name, dat, said in (("stopped early", "".join(rows[:cut]), "incomplete"), ("not a number", DAT.replace("9.9E+01", "NaN"), "incomplete"),
                                ("no stress", re.sub(r"[249]\.[09]E\+0[01]", "0.0E+00", DAT), "no stress")):
            with self.subTest(name):
                (self.root / "dat").write_text(dat)
                self.assertIn(said, self.run_("strength", "clip.step", "load.json", ok=False, PATH=self.path))
        (self.root / "dat").write_text(DAT)
        self.assertIn("could not solve", self.run_("strength", "clip.step", "load.json", ok=False, PATH=self.path, CODE="2"))
        (self.root / "result").write_text("{}")
        self.assertIn("could not solve", self.run_("strength", "clip.step", "load.json", ok=False, PATH=self.path))
        self.assertNotIn("times what", self.page())

    def test_an_old_step_file_cannot_stand_in(self):
        self.ready_to_test()
        (self.p / "inputs/clip.step").write_text("old")
        self.run_("slice", "--why", "x")
        self.assertIn("old one could be tested", self.run_("strength", "clip.step", "load.json", ok=False, PATH=self.path))

    def test_a_face_that_moved_far_is_not_guessed(self):
        self.ready_to_test()
        for place, said in (("at 0,0,13", "No face has its centre"), ("at 0,0", "three numbers")):
            (self.p / "inputs/load.json").write_text(json.dumps({"loads": [{"faces": [place]}]}))
            self.run_("slice", "--why", "x")
            self.assertIn(said, self.run_("strength", "clip.step", "load.json", ok=False, PATH=self.path))

    def test_ready_says_which_tests_this_version_never_had(self):
        self.ready_to_test()
        self.run_("strength", "clip.step", "load.json", PATH=self.path)
        self.assertIn("Never run on this version: motion.", self.run_("ready", self.target))
        self.run_("slice", "--why", "a newer one")
        self.assertIn("Never run on this version: strength, motion.", self.run_("ready", self.target))

    def test_strength_refusals(self):
        self.ready_to_test()
        self.assertIn("needs text-to-cad", self.run_("strength", "clip.step", "load.json", ok=False, PATH=str(self.dest)))
        for args, said in ((["gone.step", "load.json"], "gone.step is not in"), (["../run.json", "load.json"], "run.json is not in"),
                           (["clip.step", "load.json", "--limits=5"], "two strengths"), (["clip.step", "load.json", "--limits=5,0"], "two strengths")):
            self.assertIn(said, self.run_("strength", *args, ok=False, PATH=self.path))
        (self.root / "bin/cad").write_text("#!/bin/sh\necho no such part\nexit 2\n")
        self.assertIn("no such part", self.run_("strength", "clip.step", "load.json", ok=False, PATH=self.path))
        (self.p / "inputs/load.json").write_text(json.dumps({"new": 1}))
        self.assertIn("Slice again", self.run_("strength", "clip.step", "load.json", ok=False, PATH=self.path))

    def test_other_plastics_need_their_own_numbers(self):
        self.ready_to_test(profile_changes={"filament": "Generic PETG @BBL A1"})
        self.assertIn("Only PLA", self.run_("strength", "clip.step", "load.json", ok=False, PATH=self.path))
        self.run_("strength", "clip.step", "load.json", "--limits=40,20", PATH=self.path)
