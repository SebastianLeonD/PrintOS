"""Rules for a sliced file. Expected lengths are worked out by hand from the drawn paths."""
import math
import random
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from zipfile import ZipFile

from core.check import check, left_out, on_plate, same, spot, surface, to_line, toolpath
from fake_studio import BAR, GOOD, STAY, shapes, write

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
        self.assertEqual(above(ring, base="; Z_HEIGHT: 0.2\n; FEATURE: Outer wall\n" + under), dict.fromkeys(("loose", "bridge", "floating", "steep"), (0, 0, 0, 0, "")))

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

    def leaning(self, step, height=0.2, layers=10, kind="Outer wall", under=""):
        """A wall 10 mm long that moves over by step on every layer. Its lean in degrees is atan(step / height)."""
        code = ""
        for n in range(layers):
            code += f"; Z_HEIGHT: {height * (n + 1):.2f}\n; FEATURE: {kind}\nG1 X0 Y{n * step:.3f}\nG1 X10 Y{n * step:.3f} E1\n"
            if under:
                code += f"; FEATURE: {under}\nG1 X0 Y{(n + 1) * step:.3f}\nG1 X10 Y{(n + 1) * step:.3f} E1\n"
        return toolpath(code.splitlines())[1]["steep"]

    def test_a_wall_that_leans_out_too_far_is_added_up(self):
        for step, height, wanted in ((0.3, 0.2, 0), (0.54, 0.2, 0),   # 56 and 69.7 degrees
                                     (0.65, 0.2, 9 * 0.65), (1.1, 0.2, 9 * 1.1),   # 72.9 and 79.7
                                     (0.4, 0.1, 9 * 0.4), (0.8, 0.3, 0)):  # 76 and 69.4: the height of a layer counts
            with self.subTest(step=step, height=height):
                self.assertAlmostEqual(self.leaning(step, height)[0], wanted, delta=0.01)
        length, x, y, z, kind = self.leaning(0.8)
        self.assertEqual((y, z, kind), (7, 2.0, "Outer wall"))

    def test_distance_to_a_line(self):
        # From (1, 1) to (4, 5), 5 long: beside its middle, beyond either end, on it, and a line without length.
        for point, away in (((2.5 - 4, 3 + 3), 5), ((-2, -3), 5), ((7, 9), 5), ((2.5, 3), 0), ((1, 1), 0)):
            self.assertAlmostEqual(to_line(*point, 1, 1, (4, 5)), away)
            self.assertAlmostEqual(to_line(*point, 4, 5, (1, 1)), away)
        self.assertEqual(to_line(3, 4, 0, 0, (0, 0)), 5)

    def test_thin_layers_hide_no_lean(self):
        # Points on a line lie up to 0.4 mm apart; that must neither count as leaning nor excuse it.
        # A shifted line really sticks out at its end, once: at most the shift and one step.
        for step, height, wanted in ((0.29, 0.08, 9 * 0.29), (0.21, 0.08, 0), (0.36, 0.12, 9 * 0.36), (0.32, 0.12, 0)):  # 74.6, 69.1, 71.6, 69.4
            for shift in (0, 0.13, 0.2):
                code = "".join(f"; Z_HEIGHT: {height * (n + 1):.2f}\n; FEATURE: Outer wall\nG1 X{n % 2 * shift} Y{n * step:.3f}\n"
                               f"G1 X{10 + n % 2 * shift} Y{n * step:.3f} E1\n" for n in range(10))
                with self.subTest(step=step, shift=shift):
                    self.assertAlmostEqual(toolpath(code.splitlines())[1]["steep"][0], wanted, delta=0.4)

    def test_a_second_wall_beside_it_does_not_hide_the_lean(self):
        for beside in (0.38, 0.42, 0.45):  # closer together than a cell, and a little more
            code = "".join(f"; Z_HEIGHT: {0.2 * (n + 1):.2f}\n" + "".join(
                f"; FEATURE: {kind} wall\nG1 X10 Y{10 + 0.6 * n - off:.3f}\nG1 X20 Y{10 + 0.6 * n - off:.3f} E1\n"
                for kind, off in (("Outer", 0), ("Inner", beside))) for n in range(13))
            self.assertAlmostEqual(toolpath(code.splitlines())[1]["steep"][0], 12 * 0.6, delta=0.01)

    def test_leaning_starts_again_on_firm_ground(self):
        # 5 layers out, one straight up, 5 out: never more than 4 or 5 steps in a row.
        code, y = "", 0
        for n in range(11):
            code += f"; Z_HEIGHT: {0.2 * (n + 1):.1f}\n; FEATURE: Outer wall\nG1 X0 Y{y:.1f}\nG1 X10 Y{y:.1f} E1\n"
            y += 0 if n == 4 else 0.8
        self.assertAlmostEqual(toolpath(code.splitlines())[1]["steep"][0], 4, delta=0.01)

    def test_only_walls_lean_and_supports_hold_them(self):
        self.assertEqual(self.leaning(0.8, kind="Sparse infill")[0], 0)
        self.assertEqual(self.leaning(0.8, under="Support interface")[0], 0)

    def test_support_a_few_layers_down_still_holds(self):
        # Supports stop up to 0.65 mm under the part. A line 0.6 mm above plastic is held, one 0.7 mm above is not.
        for gap, held in ((0.6, True), (0.7, False)):
            code = BASE + f"; Z_HEIGHT: {0.2 + gap:.1f}\n; FEATURE: Outer wall\nG1 X0 Y0\nG1 X10 Y0 E1\n"
            self.assertEqual(toolpath(code.splitlines())[1]["floating"][0] == 0, held, gap)

    def test_travel_and_retraction_are_not_plastic(self):
        plastic, worst, _ = toolpath((BASE + "; Z_HEIGHT: 0.4\n; FEATURE: Outer wall\nG1 X0 Y0\nG1 X50 Y0 E-1\nG1 X90 Y0\n"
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

    def test_a_part_of_the_model_that_was_not_printed_is_named(self):
        # GOOD prints a bar of 40 x 0.4 x 0.4 mm. Each fin below is 0.3 mm thick, so its two faces hold nearly all of it.
        def fin(*box, said=None, area=None, gcode=GOOD, move=STAY):
            with self.subTest(box):
                found = self.verdict(gcode=gcode, parts=[("bar.stl", BAR, STAY), ("fin.stl", box, move)])
                if said is None:
                    return self.assertEqual(found, [])
                self.assertEqual(len(found), 1, found)
                self.assertRegex(found[0], r"^\d+ mm2 of the surface of fin.stl is missing")
                self.assertAlmostEqual(int(found[0].split()[0]), area, delta=area * 0.15)
        up = 2 * 10 * 10 + 0.3 * 10  # both faces and the end, less the bottom 0.6 mm or so that lies near the bar
        fin(5, 15, -0.15, 0.15, 0.4, 10.4, said=True, area=up)
        fin(5, 5.3, 0, 10, 0, 10, said=True, area=up)
        fin(5, 15, 0, 10, 0, 0.3, said=True, area=up)
        fin(5, 15, -0.15, 0.15, 0, 0.4)
        # The same lying bar turned a quarter and moved off, then with plastic there.
        turned = "0 1 0 -1 0 0 0 0 1 60 20 -5"
        fin(*BAR, said=True, area=4 * 0.4 * 40, move=turned)
        printed = "".join(f"; Z_HEIGHT: {h}\n; FEATURE: {{0}}\nG1 X0 Y0\nG1 X40 Y0 E2\nG1 X60 Y20\nG1 X60 Y60 E2\n" for h in (0.2, 0.4))
        fin(*BAR, gcode="M83\n" + printed.format("Outer wall"), move=turned)

    def test_a_surface_inside_another_body_is_not_missing(self):
        # A 10 mm block with only a line along its bottom printed, and a small one in it, on it, or beside it.
        big = (0, 40, -5, 5, 0, 10)
        for name, small, faces in (("sunk", (10, 14, -2, 2, 5, 9), 0), ("resting on top", (10, 14, -2, 2, 10, 14), 80), ("beside", (50, 54, -2, 2, 0, 4), 96)):
            with self.subTest(name), tempfile.TemporaryDirectory() as d, ZipFile(Path(d) / "a.zip", "w") as z:
                shapes(z, [("big", big, STAY), ("small", small, STAY)])
                lost = left_out(z, set())
                self.assertAlmostEqual(lost.get("small", [0])[0], faces, places=6)
                # The big one keeps all its own skin, but for the 16 mm2 that the small one stands on.
                self.assertAlmostEqual(lost["big"][0], 1800 - (16 if name == "resting on top" else 0), delta=5)

    def test_a_long_steep_wall_blocks_and_is_reported(self):
        code = "M83\n"
        for n in range(10):
            code += f"; Z_HEIGHT: {0.2 * (n + 1):.1f}\n; FEATURE: Overhang wall\nG1 X0 Y{n * 0.8:.1f}\nG1 X40 Y{n * 0.8:.1f} E1\n"
        said = " ".join(self.verdict(gcode=code))
        self.assertIn("7.2 mm of overhang wall in all leans out more than 70 degrees", said)
        with tempfile.TemporaryDirectory() as d:
            write(Path(d) / "a.3mf", {}, gcode=code)
            self.assertEqual(check(Path(d) / "a.3mf", {}, 1)[1]["steep_mm"], 7.2)

    def test_five_millimetres_of_leaning_pass_and_no_more(self):
        for step, passes in ((0.98, True), (1.02, False)):  # five steps: 4.9 and 5.1 mm
            code = "M83\n" + "".join(f"; Z_HEIGHT: {0.2 * (n + 1):.1f}\n; FEATURE: Outer wall\nG1 X0 Y{n * step:.2f}\nG1 X40 Y{n * step:.2f} E1\n" for n in range(6))
            self.assertEqual("leans out" not in " ".join(self.verdict(gcode=code)), passes, step)

    def test_brims_and_supports_do_not_stand_in_for_the_part(self):
        for kind in ("Brim", "Support", "Support interface", "Support transition", "Skirt", "Prime tower"):
            with self.subTest(kind):
                extra = f"; FEATURE: {kind}\nG1 X0 Y20\nG1 X40 Y20 E1\n"
                parts = [("bar.stl", BAR, STAY), ("other.stl", (0, 40, 19.8, 20.2, 0, 0.4), STAY)]
                self.assertIn("other.stl is missing", " ".join(self.verdict(gcode=GOOD + extra, parts=parts)))

    def test_a_missing_tip_is_let_through_and_a_file_without_models_is_not(self):
        # A needle 0.2 mm thick sticking out of the bar: about 1 mm of it is near the bar, the rest has 0.8 mm2 per mm.
        for reach, passes in ((2.5, True), (5.5, False)):
            needle = ("bar.stl", (20, 20.2, 0.2, 0.2 + reach, 0.1, 0.3), STAY)
            self.assertEqual(self.verdict(parts=[("bar.stl", BAR, STAY), needle]) == [], passes, reach)
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "a.3mf"
            write(path, {}, parts=[])
            self.assertIn("no model", " ".join(check(path, {}, 1)[0]))

    def test_two_square_millimetres_may_be_missing_and_no_more(self):
        for area, passes in ((2, True), (2.01, False)):
            with mock.patch("core.check.left_out", return_value={"bar.stl": [area, 1, 2, 3]}):
                self.assertEqual(self.verdict() == [], passes, area)

    def skin(self, *parts):
        with tempfile.TemporaryDirectory() as d, ZipFile(Path(d) / "a.zip", "w") as z:
            shapes(z, parts)
            return [(name, area, *at) for name, area, at, _ in surface(on_plate(z))], left_out(z, {spot(10, 20, 30)})

    def test_plastic_counts_for_one_step_in_every_direction(self):
        # Specks 0.02 mm wide around the only plastic, at (10, 20, 30). A step is 0.5 mm.
        for axis in range(3):
            for off, held in ((0, True), (0.5, True), (-0.5, True), (1, False), (-1, False)):
                at = [10, 20, 30]
                at[axis] += off
                box = [v for a in at for v in (a - 0.01, a + 0.01)]
                self.assertEqual(self.skin(("speck", box, STAY))[1] == {}, held, (axis, off))

    def test_the_skin_does_not_depend_on_the_order_of_corners(self):
        # A sliver 1 mm wide and 20 high, 10 mm2. Its upper half is a quarter of it.
        a, b, c = [0, 0, 0], [1, 0, 0], [0.5, 0, 20]
        for corners in ([a, b, c], [b, c, a], [c, a, b], [b, a, c]):
            pieces = list(surface([("sliver", corners)]))
            self.assertAlmostEqual(sum(p[1] for p in pieces), 10, places=6)
            self.assertAlmostEqual(sum(p[1] for p in pieces if p[2][2] > 10), 2.5, delta=0.5)  # rows are 1 mm apart

    def test_equal_sides_do_not_matter_either(self):
        # Astra's wedge: two sides of its small triangles are equal, so the order of corners used to decide.
        p = [(x, y, z) for y in (0, 7) for x, z in ((9.91, 0), (16.91, 0), (16.91, 1.4))]
        made = {(x, y, z) for x in range(22, 35) for y in range(15) for z in range(round(0.2 * (x - 20)) + 1)}
        found = []
        for r in range(3):
            mesh = [("w", [p[int(i)] for i in face[r:] + face[:r]]) for face in "012 543 034 041 145 152 253 230".split()]
            with mock.patch("core.check.on_plate", return_value=mesh):
                found.append(left_out(None, made))
        self.assertEqual(found[0], found[1])
        self.assertEqual(found[0], found[2])

    def test_harmless_edges_do_not_add_up_but_a_missing_wall_counts(self):
        # Nothing at all is printed here, so every face is bare.
        def lost(*boxes):
            with tempfile.TemporaryDirectory() as d, ZipFile(Path(d) / "a.zip", "w") as z:
                shapes(z, [("a", box, STAY) for box in boxes])
                return left_out(z, set()).get("a", [0])[0]
        self.assertAlmostEqual(lost(*((x, x + 0.5, 0, 0.5, 0, 0.5) for x in range(0, 50, 10))), 1.5, places=6)  # five specks, 1.5 each
        self.assertAlmostEqual(lost((0, 0.5, 0, 0.5, 0, 0.5), (10, 20, 0, 0.3, 0, 10)), 2 * (100 + 3 + 3), places=6)
        self.assertEqual(lost((0, 0.1, 0, 0.1, 0, 20)), 0)  # 8 mm2, but 0.4 wide all round: an edge
        self.assertAlmostEqual(lost((0, 0.2, 0, 0.2, 0, 20)), 16.08, places=6)

    def test_the_skin_is_the_whole_surface_and_nothing_beside_it(self):
        # 2 x (30 x 20 + 30 x 7 + 20 x 7) = 1900 mm2, looked at about every millimetre, moved 100 in x.
        pieces, _ = self.skin(("box", (0, 30, 0, 20, 0, 7), "1 0 0 0 1 0 0 0 1 100 0 -5"))
        self.assertAlmostEqual(sum(p[1] for p in pieces), 1900, places=6)
        self.assertGreater(len(pieces), 1700)
        for _, _, x, y, z in pieces:
            self.assertTrue(100 <= x <= 130 and 0 <= y <= 20 and 0 <= z <= 7)
            self.assertLess(min(x - 100, 130 - x, y, 20 - y, z, 7 - z), 1e-6)
        # A part without a place of its own stays where it is: only the 5 mm inside the file moves it.
        middle = [sum(p[1] * p[i] for p in self.skin(("box", (0, 2, 0, 4, 0, 6), ""))[0]) / 88 for i in (2, 3, 4)]
        for found, wanted in zip(middle, (1, 2, 8)):
            self.assertAlmostEqual(found, wanted, delta=0.1)  # samples are up to 1 mm apart, so their middle is a little off
        for _, _, *at in self.skin(("speck", (0, 0.3, 0, 0.3, 0, 0.3), STAY))[0]:
            self.assertTrue(all(-1e-9 <= v <= 0.3 + 1e-9 for v in at), at)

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
