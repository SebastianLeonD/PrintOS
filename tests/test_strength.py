"""Layer strength against answers worked out by hand."""
import json
import math
import random
import unittest

import test_project
from core.strength import across, along, up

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
         2   1  0.0E+00  0.0E+00  9.9E+01  0.0E+00  0.0E+00  0.0E+00
"""
FAKE_CAD = """#!/bin/sh
if [ "$1" = step ]; then mkdir -p "$7"; cp "{d}/deck" "$7/ccx.inp"; exit 1; fi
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


class Command(test_project.Workbench):
    def setUp(self):
        super().setUp()
        (self.root / "deck").write_text(DECK)
        (self.root / "dat").write_text(DAT)
        cad = self.root / "bin/cad"
        cad.parent.mkdir()
        cad.write_text(FAKE_CAD.replace("{d}", str(self.root)))
        cad.chmod(0o755)
        self.path = f"{cad.parent}:/usr/bin:/bin"

    def ready_to_test(self, **changes):
        self.start(**changes)
        for name in ("clip.step", "load.json"):
            (self.p / "inputs" / name).write_text("{}")
        self.run_("slice", "--why", "x")

    def test_strength_of_each_pose(self):
        self.ready_to_test()
        said = self.run_("strength", "clip.step", "load.json", PATH=self.path)
        # 4 MPa: upright 16 / 4 between layers, lying down 37 / 4 in the plastic. The 99 sits on a held face.
        self.assertRegex(said, r"(?m)^0,0,0 +4\.0  between layers, 4\.0 MPa near \(2, 2, 2\)  <- now$")
        self.assertRegex(said, r"(?m)^90,0,0 +9\.2  in the plastic")
        self.assertIn("strength run-0001: 4.0 times what load.json needs", self.page())
        self.assertEqual(list(self.p.glob("runs/*/strength/ccx.*")), [])
        self.assertRegex(self.run_("strength", "clip.step", "load.json", "--limits=40,2", PATH=self.path), r"0,0,0 +0\.5  between")
        self.run_("status")

    def test_strength_refusals(self):
        self.ready_to_test()
        self.assertIn("needs text-to-cad", self.run_("strength", "clip.step", "load.json", ok=False, PATH=str(self.dest)))
        for args, said in ((["gone.step", "load.json"], "gone.step is not in"), (["../run.json", "load.json"], "run.json is not in"),
                           (["clip.step", "load.json", "--limits=5"], "two strengths"), (["clip.step", "load.json", "--limits=5,0"], "two strengths")):
            self.assertIn(said, self.run_("strength", *args, ok=False, PATH=self.path))
        (self.root / "bin/cad").write_text("#!/bin/sh\necho no such face\nexit 2\n")
        self.assertIn("no such face", self.run_("strength", "clip.step", "load.json", ok=False, PATH=self.path))
        (self.p / "inputs/load.json").write_text(json.dumps({"new": 1}))
        self.assertIn("Slice again", self.run_("strength", "clip.step", "load.json", ok=False, PATH=self.path))

    def test_other_plastics_need_their_own_numbers(self):
        self.ready_to_test(profile_changes={"filament": "Generic PETG @BBL A1"})
        self.assertIn("Only PLA", self.run_("strength", "clip.step", "load.json", ok=False, PATH=self.path))
        self.run_("strength", "clip.step", "load.json", "--limits=40,20", PATH=self.path)
