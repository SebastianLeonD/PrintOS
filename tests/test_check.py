"""Rules for a sliced file. Expected lengths are worked out by hand from the drawn paths."""
import math
import random
import tempfile
import unittest
from pathlib import Path

from core.check import check, same, toolpath
from fake_studio import GOOD, write

BASE = "; Z_HEIGHT: 0.2\n; FEATURE: Outer wall\nG1 X0 Y0\nG1 X10 Y0 E1\n"


def above(moves, feature="Outer wall", base=BASE):
    return toolpath((base + f"; Z_HEIGHT: 0.4\n; FEATURE: {feature}\n{moves}").splitlines())[1]


class Toolpath(unittest.TestCase):
    def test_a_line_on_the_layer_below_is_held(self):
        worst = above("G1 X0 Y0\nG1 X10 Y0 E1\n")
        self.assertEqual((worst["loose"][0], worst["bridge"][0]), (0, 0))

    def test_a_line_running_off_the_edge_is_loose(self):
        # Plastic below ends at x=10 and holds up lines about 1.2 mm further. 30 - 11.2 = 18.8.
        worst = above("G1 X0 Y0\nG1 X30 Y0 E1\n")
        self.assertAlmostEqual(worst["loose"][0], 18.8, delta=0.5)
        self.assertEqual(worst["bridge"][0], 0)
        self.assertEqual(worst["loose"][3:], (0.4, "Outer wall"))

    def test_splitting_a_line_does_not_hide_it(self):
        self.assertAlmostEqual(above("G1 X0 Y0\n" + "".join(f"G1 X{x} Y0 E1\n" for x in range(1, 31)))["loose"][0],
                               18.8, delta=0.5)

    def test_a_straight_line_between_two_walls_is_a_bridge(self):
        # Walls below at x=0..10 and x=30..40. The gap of 20 loses about 1.2 at each side: 17.6.
        base = BASE + "G1 X30 Y0\nG1 X40 Y0 E1\n"
        worst = above("G1 X0 Y0\nG1 X40 Y0 E1\n", base=base)
        self.assertAlmostEqual(worst["bridge"][0], 17.6, delta=0.8)
        self.assertEqual(worst["loose"][0], 0)

    def test_going_out_and_back_is_loose_even_if_both_ends_are_held(self):
        # Out 20, across 5, back 20, minus 1.2 held at each end: 42.6. Named a bridge by the slicer all the same.
        base = BASE + "G1 X0 Y5\nG1 X10 Y5 E1\n"
        worst = above("G1 X10 Y0\nG1 X30 Y0 E1\nG1 X30 Y5 E1\nG1 X10 Y5 E1\n", "Bridge", base)
        self.assertAlmostEqual(worst["loose"][0], 42.6, delta=1)

    def test_plastic_too_far_below_does_not_hold(self):
        self.assertEqual(above("G1 X0 Y0\nG1 X10 Y0 E1\n")["loose"][0], 0)
        far = toolpath((BASE + "; Z_HEIGHT: 1\n; FEATURE: Outer wall\nG1 X0 Y0\nG1 X10 Y0 E1\n").splitlines())[1]
        self.assertAlmostEqual(far["floating"][0], 10, delta=0.1)

    def test_curves_are_followed_not_cut_across(self):
        # A ring of radius 10 printed as two half circles, twice. A straight shortcut would cross the empty middle.
        ring = "G1 X10 Y0\nG3 X-10 Y0 I-10 J0 E1\nG3 X10 Y0 I10 J0 E1\n"
        worst = above(ring, base="; Z_HEIGHT: 0.2\n; FEATURE: Outer wall\n" + ring)
        self.assertEqual(worst["loose"][0], 0)
        across = above("G1 X10 Y0\nG1 X-10 Y0 E1\n", base="; Z_HEIGHT: 0.2\n; FEATURE: Outer wall\n" + ring)
        self.assertGreater(across["bridge"][0], 15)

    def test_curve_direction_and_full_circles(self):
        # Quarter circle of radius 10 from (10,0). Counter-clockwise to (0,10) is 15.7; clockwise there is 47.1.
        for move, length in (("G3 X0 Y10 I-10 J0 E1", 5 * math.pi), ("G2 X0 Y10 I-10 J0 E1", 15 * math.pi),
                             ("G2 I-10 J0 E1", 20 * math.pi), ("G3 I-10 J0 E1", 20 * math.pi)):
            far_base = "; Z_HEIGHT: 0.2\n; FEATURE: Outer wall\nG1 X90 Y90\nG1 X91 Y90 E1\n"
            with self.subTest(move):
                self.assertAlmostEqual(above("G1 X10 Y0\n" + move, base=far_base)["floating"][0], length, delta=0.2)

    def test_a_curve_far_from_the_middle(self):
        # Circle of radius 5 about (50, 60): left end (45, 60) to the top (50, 65) clockwise is a quarter, 7.85.
        ring = "G1 X45 Y60\nG2 X50 Y65 I5 J0 E1\n"
        worst = above(ring)["floating"]
        self.assertAlmostEqual(worst[0], 2.5 * math.pi, delta=0.01)
        self.assertEqual(worst[1:3], (50, 65))
        self.assertEqual(above(ring, base="; Z_HEIGHT: 0.2\n; FEATURE: Outer wall\n" + ring)["floating"][0], 0)
        # The same curve is held by straight plastic drawn along it, so its points lie where they should.
        under = "G1 X45 Y60\n" + "".join(f"G1 X{50 - 5 * math.cos(a / 20)} Y{60 + 5 * math.sin(a / 20)} E1\n" for a in range(1, 32))
        self.assertEqual(above(ring, base="; Z_HEIGHT: 0.2\n; FEATURE: Outer wall\n" + under), dict.fromkeys(("loose", "bridge", "floating"), (0, 0, 0, 0, "")))

    def test_a_line_that_touches_nothing_is_floating(self):
        worst = above("G1 X30 Y30\nG1 X32 Y30 E1\n")
        self.assertAlmostEqual(worst["floating"][0], 2, places=6)
        self.assertEqual(worst["loose"][0], 0)
        self.assertEqual(above("G1 X30 Y30\nG1 X32 Y30 E1\n", "Support transition")["floating"][0], 0)

    def test_where_the_part_sits_on_the_plate_does_not_matter(self):
        for shift in range(9):
            for gap, held in ((1.2, True), (1.36, False)):
                y = 20 + shift / 10
                worst = above(f"G1 X10 Y{y + gap}\nG1 X60 Y{y + gap} E1\n",
                              base=f"; Z_HEIGHT: 0.2\n; FEATURE: Outer wall\nG1 X10 Y{y}\nG1 X60 Y{y} E1\n")
                self.assertEqual(worst["floating"][0] == 0, held, (y, gap))

    def test_travel_and_retraction_are_not_plastic(self):
        plastic, worst = toolpath((BASE + "; Z_HEIGHT: 0.4\n; FEATURE: Outer wall\nG1 X0 Y0\nG1 X50 Y0 E-1\nG1 X90 Y0\n"
                                   "; FEATURE: Custom\nG1 X20 Y50 E5\n").splitlines())
        self.assertEqual((plastic, worst["loose"][0]), ({"Outer wall": 1}, 0))

    def test_any_block_printed_straight_up_is_held(self):
        seed = random.randrange(10**6)
        rng = random.Random(seed)
        for _ in range(25):
            corners = [(rng.randint(0, 60), rng.randint(0, 60)) for _ in range(rng.randint(2, 6))]
            moves = f"G1 X{corners[0][0]} Y{corners[0][1]}\n" + "".join(f"G1 X{x} Y{y} E1\n" for x, y in corners[1:])
            code = "".join(f"; Z_HEIGHT: {n / 5}\n; FEATURE: Outer wall\n{moves}" for n in range(1, 5))
            worst = toolpath(code.splitlines())[1]
            self.assertEqual(max(w[0] for w in worst.values()), 0, f"seed {seed} {corners}")


class File(unittest.TestCase):
    def verdict(self, want=None, objects=1, **changes):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "a.3mf"
            settings = {"wall_loops": "6", "enable_support": "1", "filament_type": ["PLA"]}
            write(path, settings | changes.pop("settings", {}), **changes)
            return check(path, want or {"wall_loops": 6, "enable_support": True, "filament_type": ["PLA"]}, objects)[0]

    def test_a_good_file_passes(self):
        self.assertEqual(self.verdict(), [])

    def test_each_wrong_thing_is_named(self):
        off_edge = GOOD.replace("; Z_HEIGHT: 0.4\n; FEATURE: Outer wall\nG1 X0 Y0\nG1 X40",
                                "; Z_HEIGHT: 0.4\n; FEATURE: Outer wall\nG1 X0 Y0\nG1 X{}")
        gap = GOOD.replace("G1 X40 Y0 E2\n; Z", "G1 X10 Y0 E2\nG1 X{}\nG1 X60 E2\n; Z").replace("G1 X40", "G1 X60")
        for said, changes in {
            "wall_loops should be 6": dict(settings={"wall_loops": "2"}),
            "enable_support should be True": dict(settings={"enable_support": "0"}),
            "filament_type should be": dict(settings={"filament_type": ["PLA", "PETG"]}),
            "infil is not a Bambu Studio setting": dict(want={"infil": 3}),
            "one plate": dict(plates=2), "outside the plate": dict(outside="true"),
            "Expected 1 parts": dict(objects=1) | {"skipped": "true"},
            "checksum": dict(md5="0"), "prints nothing": dict(gcode="M83\n"),
            "Absolute extrusion": dict(gcode="M82\n" + GOOD),
            "sticks out over nothing": dict(gcode=off_edge.format(47)),
            "spans a gap": dict(gcode=gap.format(24)),
            "starts in mid-air": dict(gcode=GOOD + "G1 X90 Y90\nG1 X91.1 Y90 E1\n"),
        }.items():
            with self.subTest(said):
                self.assertIn(said, " ".join(self.verdict(**changes)))
        # Just inside each limit, about 1.2 mm being held at every end.
        self.assertEqual(self.verdict(gcode=off_edge.format(45)), [])
        self.assertEqual(self.verdict(gcode=gap.format(21)), [])
        self.assertEqual(self.verdict(gcode=GOOD + "G1 X90 Y90\nG1 X90.9 Y90 E1\n"), [])

    def test_limits_are_not_rounded_away(self):
        self.assertIn("starts in mid-air", " ".join(self.verdict(gcode=GOOD + "G1 X90 Y90\nG1 X91.04 Y90 E1\n")))

    def test_numbers_for_the_owner(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "a.3mf"
            write(path, {}, gcode=GOOD + "; FEATURE: Support\nG1 X0 Y0\nG1 X40 Y0 E1\n")
            facts = check(path, {}, 1)[1]
        # 600 seconds, 10 grams, and 1 of the 5 mm of filament is support.
        self.assertEqual((facts["minutes"], facts["grams"], facts["support_grams"]), (10, 10, 2))

    def test_a_missing_part_and_a_broken_file(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "a.3mf"
            write(path, {}, objects=1)
            self.assertIn("Expected 2 parts", check(path, {}, 2)[0][0])
            path.write_bytes(b"junk")
            self.assertIn("Cannot read", check(path, {}, 1)[0][0])

    def test_same(self):
        for found, wanted, equal in (("1", True, 1), ("0", True, 0), ("0.2", 0.20, 1), ("50%", "50%", 1), ("50%", 50, 0),
                                     (["245"], 245, 1), (["245", "220"], 245, 0), ([], 245, 0), (["a"], ["a"], 1),
                                     (["a"], ["a", "b"], 0)):
            self.assertEqual(same(found, wanted), bool(equal), (found, wanted))
