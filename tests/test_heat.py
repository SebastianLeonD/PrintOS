"""Heat against answers worked out by hand, and against a separate step by step sum."""
import contextlib
import io
import math
import re
import unittest

from core import heat
from core.__main__ import main


def run(*args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        main(["heat", *args])
    return out.getvalue()


def rings(watts, radius, edge, wall, film, k, n=3000):
    """The same disc cut into rings, solved ring by ring. Returns (middle, heat leaving to the air)."""
    step = edge / n / 1000
    area = [math.pi * step * step * (2 * i + 1) for i in range(n)]
    hot = round(radius / edge * n)
    source = [watts * a / sum(area[:hot]) if i < hot else 0 for i, a in enumerate(area)]
    link = [2 * math.pi * (i + 1) * k * wall / 1000 for i in range(n - 1)] + [0]
    c, d = [], []
    for i in range(n):  # Thomas algorithm
        left = link[i - 1] if i else 0
        pivot = film * area[i] + link[i] + left - (left * c[-1] if i else 0)
        c.append(link[i] / pivot)
        d.append((source[i] + (left * d[-1] if i else 0)) / pivot)
    t = [d[-1]]
    for i in reversed(range(n - 1)):
        t.insert(0, d[i] + c[i] * t[0])
    return t[0], sum(film * a * v for a, v in zip(area, t))


class Formulas(unittest.TestCase):
    def test_flat_wall_with_air_on_the_far_side(self):
        # Heat over the whole 100 x 100 mm wall, no way sideways: 1 W / 0.01 m2 = 100 W/m2, through 10 W/m2K = 10 C,
        # and through 2 mm of 0.1 W/mK another 2 C.
        r = math.sqrt(100 * 100 / math.pi)
        self.assertAlmostEqual(heat.spot(1, r, r, 2, 10, .1), 10, places=6)
        plate = (100, 100)
        got = heat.hottest_at_spot(plate, 50, 2, 1, 20, 10, .1, False)
        area = math.pi * .05 ** 2
        self.assertAlmostEqual(got, 20 + 1 / area / 10 + 1 / area * .002 / .1, places=6)

    def test_heated_box_in_still_air(self):
        # 100 mm cube, 10 mm walls: outside 0.06 m2, inside 6 x 0.08^2 = 0.0384 m2, 0.048 between. 6 W, film 10, plastic 0.2.
        air, wall = heat.box(6, (100, 100, 100), 10, 10, .2, True)
        self.assertAlmostEqual(wall, 10 + 6 * .01 / (.2 * .048))
        self.assertAlmostEqual(air, wall + 6 / (10 * .0384))
        # One 0.01 m2 face blocked leaves 0.05 and 0.032 m2, 0.04 between.
        self.assertAlmostEqual(heat.box(6, (100, 100, 100), 10, 10, .2, False)[0], 12 + 7.5 + 18.75)
        # The largest face is the one blocked: 100 x 50 of a 100 x 50 x 20 box. 2(5000+2000+1000)-5000 = 11000 mm2.
        thin = heat.box(1.1, (20, 100, 50), 1e-9, 10, .2, False)[1]
        self.assertAlmostEqual(thin, 10, places=5)

    def test_published_cabinet_lies_inside_the_range(self):
        # 48 x 36 x 16 inch, 300 W, about 16.7 C above the room.
        size = (1219, 914, 406)
        kind = heat.hottest_in_box(size, 2, 300, 0, heat.FILM[1], heat.PLASTIC[1], True)
        cautious = heat.hottest_in_box(size, 2, 300, 0, heat.FILM[0], heat.PLASTIC[0], False)
        self.assertTrue(kind < 16.7 < cautious, (kind, cautious))

    def test_hot_spot_agrees_with_rings_and_heat_in_equals_heat_out(self):
        for case in ((.5, 10, 30, 2, 8, .15), (.5, 5, 30, 2, 40, .21), (1, 15, 20, 4, 5.9, .1), (.2, 2, 100, 1, 20, .2)):
            with self.subTest(case):
                middle, out = rings(*case)
                self.assertAlmostEqual(out, case[0], places=6)
                self.assertAlmostEqual(heat.spot(*case) / middle, 1, delta=.005)

    def test_real_calculix_runs_lie_inside_the_formula(self):
        # Steady heat solved once with CalculiX 2.23 on square plates of 1 mm bricks, four layers, heat balance exact.
        # (side, wall, plastic, film in all, watts, radius) and the hottest point above the air.
        for side, wall, k, film, watts, radius, solved in (
                (60, 2, .15, 8, .5, 10, 137.92), (60, 2, .15, 16, .5, 10, 82.65), (60, 2, .1, 5.9, .5, 5, 421.38),
                (60, 2, .21, 30, .5, 5, 126.13), (40, 4, .15, 8, .5, 10, 119.64), (30, 2, .15, 16, .5, 8, 112.57),
                (40, 10, .1, 5.9, .1, 3, 99.39), (40, 1, .21, 40, .1, 3, 46.93), (60, .8, .1, 5.9, .1, 10, 47.60)):
            with self.subTest(side=side, wall=wall, radius=radius):
                cautious = heat.hottest_at_spot((side, side), radius, wall, watts, 0, film, k, False)
                kind = heat.hottest_at_spot((side, side), radius, wall, watts, 0, film / 2, k, True)
                self.assertTrue(kind < solved < cautious, (kind, cautious))


class Command(unittest.TestCase):
    box = ("--wall", "2", "--box", "100,70,40")

    def test_three_answers(self):
        self.assertIn("Should stay stiff", run("PLA", "--watts", "0.2,0.5", "--room", "18,25", *self.box))
        self.assertIn("CANNOT TELL", run("PLA", "--watts", "2,4", "--room", "18,30", *self.box))
        self.assertIn("TOO HOT", run("PLA", "--watts", "0.1", "--room", "60", *self.box))
        self.assertIn("TOO HOT", run("PLA", "--watts", "0.5", "--room", "25", "--wall", "2", "--plate", "60,60", "--touch", "20"))

    def test_whole_command_by_hand(self):
        # 104 mm cube, 2 mm walls: outside 0.064896 m2, inside 0.06, between 0.0624, and 5/6 of each with a face blocked.
        # Best: 20 + 1/(20 x 0.064896) + 0.002/(0.21 x 0.0624) = 20.92, the wall and not the air inside (21.76).
        # Worst: 30 + 2/(5.9 x 0.05408) + 2 x 0.002/(0.1 x 0.052) + 2/(5.9 x 0.05) = 43.8, the air inside.
        said = run("PLA", "--watts", "1,2", "--room", "20,30", "--wall", "2", "--box", "104,104,104")
        self.assertIn("between 20 and 44 C", said)
        self.assertIn("vents", said)
        # The spot fills the plate: 1 W over 0.007854 m2 is 127.3 W/m2. Best: both sides, 20 + 127.3/40 = 23.2.
        # Worst: one side, 20 + 127.3/5.9 + 127.3 x 0.002/0.1 = 44.1.
        said = run("PLA", "--watts", "1", "--room", "20", "--wall", "2", "--plate", "100,100", "--touch", "100")
        self.assertIn("between 23 and 45 C", said)
        self.assertIn("not in the middle", said)

    def test_leaving_out_an_input_is_refused(self):
        whole = ["PLA", "--watts", "3", "--room", "20", *self.box]
        for i in (1, 3, 5, 7):
            with self.subTest(whole[i]), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                run(*whole[:i], *whole[i + 2:])

    def test_the_limit_itself_is_never_fine(self):
        # Almost no heat, so the plastic is as warm as the room.
        for room, words in (("52.5", "Should stay stiff"), ("53.5", "CANNOT TELL"), ("54", "TOO HOT"), ("50,54", "CANNOT TELL")):
            self.assertIn(words, run("PLA", "--watts", "0.001", "--room", room, *self.box), room)
        self.assertIn("Should stay stiff", run("petg", "--watts", "0.001", "--room", "60", *self.box))
        self.assertIn("TOO HOT", run("PETG", "--watts", "0.001", "--room", "65", *self.box))
        self.assertIn("TOO HOT", run("50", "--watts", "0.001", "--room", "51", *self.box))

    def test_always_a_range_with_its_weak_spots(self):
        said = run("PLA", "--watts", "3", "--room", "20,30", *self.box)
        low, high = map(int, re.search(r"between (\d+) and (\d+) C", said).groups())
        self.assertLess(low + 5, high)
        self.assertIn("matters most: how well air", said)
        self.assertIn("--watts was taken as exact", said)
        self.assertNotIn("--room was taken", said)
        self.assertIn("matters most: the heat in watts", run("PLA", "--watts", "0.1,9", "--room", "20", *self.box))
        self.assertIn("not looked up", run("90", "--watts", "3", "--room", "20", *self.box))

    def test_unknown_or_senseless_input_is_refused(self):
        good = {"--watts": "3", "--room": "20", "--wall": "2", "--box": "100,70,40"}
        for name, change, words in (
                ("TPU", {}, "Unknown when TPU softens"), ("nan", {}, "Unknown"), ("PLA", {"--watts": "unknown"}, "measure it"),
                ("PLA", {"--watts": "0"}, "--watts"), ("PLA", {"--watts": "nan"}, "--watts"), ("PLA", {"--watts": "1,2,3"}, "--watts"),
                ("PLA", {"--room": "inf"}, "--room"), ("PLA", {"--wall": "nan"}, "--wall"), ("PLA", {"--box": "100,70"}, "--box"),
                ("PLA", {"--box": "100,70,4"}, "fill the whole box"), ("PLA", {"--touch": "5"}, "goes with --plate"),
                ("PLA", {"--box": None, "--plate": "50,50"}, "needs --touch"),
                ("PLA", {"--box": None, "--plate": "50,20", "--touch": "21"}, "wider than the plate")):
            with self.subTest(name=name, change=change), self.assertRaisesRegex(ValueError, words):
                run(name, *[x for k, v in (good | change).items() if v for x in (k, v)])


if __name__ == "__main__":
    unittest.main()
