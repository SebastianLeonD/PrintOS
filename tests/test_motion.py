"""Moving parts against answers worked out by hand, without text-to-cad."""
import contextlib
import io
import json
import math
import os
import random
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import test_project
from core import __main__ as printos
from core import motion, stl
from core.motion import SLACK, judge, spans, sweep
from core.stl import bodies, closed, volume

FAKE_CAD = """#!/bin/sh
echo "$1 $4 $5" > "{d}/asked"
echo "warning: joint knob was left out"
echo "view: http://127.0.0.1/x?token=secret"
cp "$7" "{d}/printed"
[ -f "{d}/answer" ] && cp "{d}/answer" "$6"
exit ${CODE:-0}
"""


def pair(gap=0.3, lowest=0.2899, hits=(), close=(), shared=0.0):
    return dict(parts=["lid", "base"], gap=gap, at=45, place=[1, 2, 3], lowest=lowest, hits=list(hits), close=list(close),
                shared=shared, positions=97, step=0.9375)


def answer(*pairs, still=("peg",), match=None):
    return dict(match={"lid": 0.001, "base": 0.002} if match is None else match, movements=[dict(name="lift", unit="deg", start=0, stop=90, moves=["lid"], pairs=list(pairs))], still=list(still))


def past(where, radius, size):
    """A point circling at radius past a ball of that size sitting on the circle at where degrees."""
    return lambda value: max(0, 2 * radius * abs(math.sin(math.radians(value - where) / 2)) - size)


class Sweep(unittest.TestCase):
    def test_a_hit_between_two_checked_positions_is_found(self):
        # Radius 30: a 1 mm ball at 41 degrees is touched for 1.91 degrees each way, between the first marks at 37.5 and 41.25
        # and 45. A 0.1 mm ball is touched for 0.19 degrees, and at 39.4 no mark is within 1.8.
        for where, size, half in ((41, 1, 1.910), (39.4, 0.1, 0.191)):
            seen, lowest = sweep(past(where, 30, size), 0, 90, math.radians(30), 0.2)
            (first, last), = spans(seen, 1e-6)
            self.assertEqual(lowest, 0)
            self.assertAlmostEqual(first, where - half, delta=0.05)
            self.assertAlmostEqual(last, where + half, delta=0.05)

    def test_a_near_miss_between_two_positions(self):
        # Passes at 0.1 mm at 39.4 degrees. Under 0.2 mm while the arc is under 0.1: 0.191 degrees each way.
        seen, lowest = sweep(lambda v: 0.1 + past(39.4, 30, 0)(v), 0, 90, math.radians(30), 0.2)
        self.assertAlmostEqual(min(seen.values()), 0.1, delta=SLACK)
        self.assertLessEqual(lowest, 0.1)
        (first, last), = spans(seen, 0.2)
        self.assertAlmostEqual(first, 39.209, delta=0.05)
        self.assertAlmostEqual(last, 39.591, delta=0.05)

    def test_it_never_claims_more_than_is_true(self):
        rng = random.Random(3)
        for _ in range(300):
            where, radius, least = rng.uniform(0, 90), rng.uniform(1, 80), rng.choice((0, rng.uniform(0, 0.6)))
            seen, lowest = sweep(lambda v: least + past(where, radius, 0)(v), 0, 90, math.radians(radius), 0.2)
            self.assertLessEqual(lowest, least + 1e-9)
            self.assertGreaterEqual(lowest, min(0.2, *seen.values()) - SLACK)
            if least < 0.2 - SLACK:
                self.assertLess(min(seen.values()), 0.2)

    def test_a_steady_gap_needs_steps_fine_enough_for_it(self):
        # 0.3 everywhere, wanted 0.2, so a step may eat 0.24: at 1 mm per unit, 0.24 units.
        seen, lowest = sweep(lambda v: 0.3, 0, 90, 1, 0.2)
        values = sorted(seen)
        self.assertLessEqual(max(b - a for a, b in zip(values, values[1:])), 0.24)
        self.assertGreaterEqual(lowest, 0.18)
        self.assertEqual(spans(seen, 0.2), [])

    def test_two_separate_hits_stay_separate(self):
        self.assertEqual(spans({0: 0, 1: 0, 2: 5, 3: 0, 4: 5}, 1), [[0, 1], [3, 3]])

    def test_an_impossible_measurement_is_refused(self):
        with self.assertRaisesRegex(ValueError, "faster than the parts move"):
            sweep(lambda v: 9 if v < 45 else 1, 0, 90, 0.1, 0.2)
        for wrong in (math.nan, math.inf, -1):
            with self.assertRaisesRegex(ValueError, "came out as"):
                sweep(lambda v: wrong, 0, 90, 1, 0.2)


def block(x, y, z, size, inward=False):
    """Twelve triangles of a cube with its lowest corner there."""
    c = [(x + size * (n & 1), y + size * (n >> 1 & 1), z + size * (n >> 2)) for n in range(8)]
    quads = ((0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5))
    return [c[n] for a, b, d, e in quads for n in ((a, d, b, a, e, d) if inward else (a, b, d, a, d, e))]


class Bodies(unittest.TestCase):
    def test_an_stl_is_split_into_what_it_prints(self):
        # A 10 mm cube with a 2 mm hollow, a 6 mm cube within its box but not around the hollow, and a cube far away.
        big, hollow, far = block(0, 0, 0, 10), block(6, 6, 6, 2, inward=True), block(50, 0, 0, 3)
        found = sorted(round(volume(b), 6) for b in bodies(far[:18] + big + hollow + far[18:]))
        self.assertEqual(found, [27, 992])

    def test_a_hollow_belongs_to_the_smallest_body_around_it(self):
        shell = block(0, 0, 0, 30) + block(1, 1, 1, 28, inward=True)
        inner = block(5, 5, 5, 10) + block(7, 7, 7, 4, inward=True)
        self.assertEqual(sorted(round(volume(b)) for b in bodies(shell + inner)), [1000 - 64, 27000 - 21952])

    def test_an_opening_is_seen(self):
        cube = block(-1, -1, -1, 2)
        self.assertTrue(closed(cube))
        self.assertFalse(closed(cube[3:]))
        self.assertFalse(closed(cube[3:] + [cube[0], cube[2], cube[1]]))  # one triangle turned inside out


class Judge(unittest.TestCase):
    def test_nothing_moved_is_no_answer(self):
        for result, said in ((dict(movements=[], still=[]), "no joint"), (answer(), "nothing was checked")):
            with self.assertRaisesRegex(ValueError, said):
                judge(result, 0.2)

    def test_touching_and_overlapping_are_told_apart(self):
        for shared, said in ((0.0, "TOUCH at 45"), (31.416, "HIT, 31.42 mm3 inside each other at 45")):
            _, trouble = judge(answer(pair(0, 0, [[34.26, 45.74]], [[30, 50]], shared)), 0.2)
            self.assertIn(said, trouble[0])
            self.assertIn("from 34.26 to 45.74 deg", trouble[0])


class Command(test_project.Workbench):
    def setUp(self):
        super().setUp()
        cad = self.root / "bin/cad"
        cad.parent.mkdir()
        cad.write_text(FAKE_CAD.replace("{d}", str(self.root)))
        cad.chmod(0o755)
        self.path = f"{cad.parent}:/usr/bin:/bin"
        self.start()
        (self.p / "inputs/hinge.py").write_text("x = 1\n")
        self.run_("slice", "--why", "x")

    def motion(self, *args, ok=True, result=None, **env):
        if result is not None:
            (self.root / "answer").write_text(json.dumps(result))
        return self.run_("motion", *(args or ("hinge.py", "hinge")), ok=ok, **{"PATH": self.path} | env)

    def test_clear_all_the_way(self):
        said = self.motion(result=answer(pair()))
        for text in ("lift from 0 to 90 deg, moving lid", "smallest gap measured 0.30 mm at 45 deg near (1.0, 2.0, 3.0), nowhere under 0.28 mm",
                     "97 positions, at most 0.938 deg apart", "No joint moves peg", "knows nothing of force", "knob was left out"):
            self.assertIn(text, said)
        self.assertNotIn("secret", said)
        self.assertIn("motion run-0001: hinge moves freely on paper: smallest gap measured 0.30 mm, wanted 0.2 mm", self.page())
        self.assertEqual((self.root / "asked").read_text(), "run hinge 0.2\n")
        self.motion("hinge.py", "hinge", "--gap", "0.4")
        self.assertEqual((self.root / "asked").read_text(), "run hinge 0.4\n")

    def test_trouble_fails_and_is_recorded(self):
        said = self.motion(ok=False, result=answer(pair(), pair(0.1, 0.08, close=[[0, 90]])))
        self.assertIn("TOO CLOSE, 0.10 mm at 45 deg", said)
        self.assertNotIn("0.30", said)
        self.assertIn("does not move freely", self.page())
        self.assertIn("HIT", self.motion(ok=False, result=answer(pair(0, 0, [[34, 46]], [[33, 47]], 31.4))))

    def test_a_failed_or_missing_answer_is_never_fine(self):
        self.motion(result=answer(pair()))
        self.assertIn("nothing is known", self.motion(ok=False, CODE="1"))
        (self.root / "answer").unlink()
        self.assertIn("nothing is known", self.motion(ok=False))  # the good answer before it must not be read again
        (self.root / "answer").write_text('{"movements": [')
        self.motion(ok=False)
        self.assertEqual(self.page().count("moves freely"), 1)

    def test_a_part_that_is_not_printed_so_is_never_fine(self):
        said = self.motion(ok=False, result=dict(match={"lid": None, "base": 0.001, "pin": None}))
        self.assertIn("Nothing in clip.stl has the shape of lid, pin.", said)
        self.assertNotIn("base", said)
        self.assertIn("was not checked", self.page())
        said = self.motion(ok=False, result=dict(match={"lid": 0.001, "ring": "too round"}))
        self.assertIn("could not be settled", said)
        self.assertIn("ring (too round)", said)
        self.assertNotIn("Nothing in", said)
        said = self.motion(ok=False, result=answer(pair(), match={"lid": None, "ring": "too round"}))
        self.assertIn("Nothing in", said)
        self.assertIn("could not be settled", said)
        self.assertIn("no solid part", self.motion(ok=False, result=answer(pair(), match={})))
        self.assertNotIn("moves freely", self.page())

    def test_what_the_app_needs_to_show_it_is_kept_apart(self):
        kept = self.p / "runs/run-0001"
        self.motion(result=answer(pair()) | dict(drawn=[dict(name="lid", mesh=[0] * 9)]))
        self.assertEqual({k: v for k, v in json.loads((kept / "moving.json").read_text()).items() if k != "movements"},
                         dict(limit=0.2, drawn=[dict(name="lid", mesh=[0] * 9)]))
        self.assertNotIn("drawn", json.loads((kept / "motion.json").read_text()))
        self.motion(ok=False, result=dict(match={"lid": None}))
        self.assertFalse((kept / "moving.json").exists())  # never the movement of an earlier answer

    def test_a_coarse_stl_is_mentioned(self):
        self.motion(result=answer(pair(), match={"lid": 0.0, "base": 0.025}))
        self.assertNotIn("coarse", self.page())
        self.motion(result=answer(pair(), match={"lid": 0.12, "base": 0.001}))
        self.assertIn("up to 0.12 mm off", self.page())

    def test_every_printed_file_is_compared(self):
        stl.write(self.p / "inputs/clip.stl", block(0, 0, 0, 5) + block(9, 0, 0, 2))
        stl.write(self.p / "inputs/peg.stl", block(0, 0, 0, 1))
        self.config(models=["clip.stl", "peg.stl"], sizes=[])
        self.run_("slice", "--why", "two files")
        self.motion(result=answer(pair()))
        self.assertEqual([round(volume(b)) for b in json.loads((self.root / "printed").read_text())], [125, 8, 1])

    def test_two_at_once_keep_their_own_answer(self):
        real, done = subprocess.run, []

        def slow_run(command, **more):
            ran = real(command, **more)
            if command[0] == "cad" and not done:
                done.append(1)
                self.motion("hinge.py", "loose", result=answer(pair()))  # a second command, before this one reads its answer
            return ran
        with mock.patch.object(motion.subprocess, "run", slow_run):
            said = self.motion("hinge.py", "tight", ok=False, result=answer(pair(0, 0, [[34, 46]], [[33, 47]], 31.4)))
        self.assertIn("tight does not move freely", said)
        self.assertIn("loose moves freely", self.page())

    def test_an_old_model_is_refused(self):
        (self.p / "inputs/hinge.py").write_text("x = 2\n")
        self.assertIn("Slice again", self.motion(ok=False, result=answer(pair())))
        self.assertFalse((self.root / "asked").exists())

    def test_motion_refusals(self):
        for args, said in ((("gone.py", "hinge"), "not a design script"), (("../run.json", "hinge"), "not a design script"),
                           (("clip.stl", "hinge"), "not a design script"), (("hinge.py", "hinge", "--gap", "0"), "--gap needs"),
                           (("hinge.py", "hinge", "--gap", "nan"), "--gap needs")):
            self.assertIn(said, self.motion(*args, ok=False, result=answer(pair())))
        self.assertIn("needs text-to-cad", self.motion(ok=False, PATH=str(self.dest)))


MATCHED = {"as drawn", "turned 90 degrees and moved", "askew", "second of two bodies", "in another file", "pin", "ball", "ring as drawn",
           "cube", "hollow", "free form", "gear", "coarse gear", "hole with straight sides", "rounded corners", "rounded corners askew"}
# Matched, and said to be off by some.
COARSE = {"coarse", "rounded corners, coarse", "coarse pin", "large free form", "pin with a shallow flat printed"}
UNSETTLED = {"ring moved": "too round", "ball 0.02 smaller": "too round", "opening in the STL": "opening"}


ARM = """
import build123d as bd
from cad import model

def pin():
    return bd.Pos(0, 0, 5) * bd.Cylinder(4, 20)

def arm(hole=8.6):
    return bd.Pos(20, 0, 2) * bd.Box(50, 14, 4) + bd.Pos(30, -3, 5) * bd.Box(5, 5, 4) - bd.Cylinder(hole / 2, 40)

def turning(hole, spare):
    post, part = pin(), arm(hole)
    post.label, part.label, spare.label = "pin", "arm", "pin"
    bd.RevoluteJoint("turn", post, axis=bd.Axis.Z, angular_range=(0, 90))
    bd.RigidJoint("turn", part, bd.Location())
    post.joints["turn"].connect_to(part.joints["turn"], angle=0)
    return bd.Compound(children=[post, part, spare], label="arm on a pin")

@model
def same():
    return turning(8.6, bd.Pos(0, 60, 0) * pin())

@model
def wider():
    return turning(8.7, bd.Pos(0, 60, 0) * pin())

@model
def plate():
    return bd.Compound(children=[bd.Pos(90, 5, 3) * bd.Rot(0, 90, 0) * arm(), bd.Pos(-30, 0, 9) * bd.Rot(90, 0, 0) * pin()])

if __name__ == "__main__":
    plate().export("plate.stl", tolerance=0.01, angle=3)
"""


@unittest.skipUnless(os.environ.get("PRINTOS_CAD") and shutil.which("cad"), "a minute or more with text-to-cad: PRINTOS_CAD=1")
class RealShapes(unittest.TestCase):
    def test_the_whole_command(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ), contextlib.redirect_stdout(io.StringIO()):
            printos.choose_cad()
            (Path(d) / "source").mkdir()
            (Path(d) / "source/arm.py").write_text(ARM)
            subprocess.run(["cad", "run", "arm.py"], cwd=Path(d) / "source", check=True, capture_output=True, timeout=600)
            said, clear = motion.test(Path(d), "arm.py", "same", 0.2, ["plate.stl"])  # two pins from the one in the STL
            self.assertTrue(clear)
            self.assertIn("smallest gap measured 0.30 mm", said)
            kept = json.loads((Path(d) / "moving.json").read_text())
            self.assertEqual([p["name"] for p in kept["drawn"]], ["pin #1", "arm", "pin #2"])
            pin, arm, _ = kept["movements"][0]["motions"]
            self.assertEqual((pin["turn"], pin["slide"], arm["slide"]), (0, 0, 0))
            self.assertAlmostEqual(arm["turn"] * arm["along"][2], math.pi / 180, places=9)  # one degree to a degree, about Z
            self.assertAlmostEqual(max(kept["drawn"][1]["mesh"][::3]), 45, places=2)  # a 50 mm bar around x = 20
            said, clear = motion.test(Path(d), "arm.py", "wider", 0.2, ["plate.stl"])
            self.assertFalse(clear)
            self.assertIn("Nothing in plate.stl has the shape of arm.", said)
            self.assertFalse((Path(d) / "moving.json").exists())

    def test_a_drawn_part_is_found_only_in_a_mesh_of_its_own_shape(self):
        here = Path(__file__).resolve()
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ):
            printos.choose_cad()
            ran = subprocess.run(["cad", "run", here.with_name("real_shapes.py"), here.parents[1] / "core", d],
                                 capture_output=True, text=True, timeout=600)
            self.assertEqual(ran.returncode, 0, ran.stderr[-900:])
            answers = json.loads((Path(d) / "answers.json").read_text())
        self.assertLess(MATCHED | COARSE | set(UNSETTLED), set(answers))
        for name, found in answers.items():
            with self.subTest(name):
                self.assertEqual(len(found), 1)
                if name in MATCHED:
                    self.assertLess(found[0], 0.02)
                elif name in COARSE:
                    self.assertTrue(0.025 < found[0] <= 0.2, found)
                elif name in UNSETTLED:
                    self.assertIn(UNSETTLED[name], found[0])
                else:
                    self.assertIsNone(found[0])
