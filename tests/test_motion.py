"""Moving parts against answers worked out by hand, without text-to-cad."""
import json
import math
import random
import unittest

import test_project
from core.motion import SLACK, judge, spans, sweep

FAKE_CAD = """#!/bin/sh
echo "$1 $4 $5" > "{d}/asked"
echo "warning: joint knob was left out"
echo "view: http://127.0.0.1/x?token=secret"
[ -f "{d}/answer" ] && cp "{d}/answer" "$6"
exit ${CODE:-0}
"""


def pair(gap=0.3, lowest=0.2899, hits=(), close=(), shared=0.0):
    return dict(parts=["lid", "base"], gap=gap, at=45, place=[1, 2, 3], lowest=lowest, hits=list(hits), close=list(close),
                shared=shared, positions=97, step=0.9375)


def answer(*pairs, still=("peg",)):
    return dict(movements=[dict(name="lift", unit="deg", start=0, stop=90, moves=["lid"], pairs=list(pairs))], still=list(still))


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
