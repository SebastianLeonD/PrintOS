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


def bessel(n, x):
    """K0 and K1 come from one integral, I0 and I1 from another. Returns (I, K)."""
    k = sum(math.exp(-x * math.cosh(u / 100)) * math.cosh(n * u / 100) for u in range(1, 1500)) / 100 + math.exp(-x) / 200
    return sum(math.exp(x * math.cos(a)) * math.cos(n * a) for a in ((i + .5) * math.pi / 400 for i in range(400))) / 400, k


def textbook(watts, radius, edge, wall, film, k):
    """Exact middle of a heated disc on a thin round plate, with one film everywhere."""
    fade = math.sqrt(film / (k * wall / 1000)) / 1000
    (i, inner), (e, outer) = bessel(1, fade * radius), bessel(1, fade * edge)
    return watts / (math.pi * radius ** 2 / 1e6) / film * (1 - fade * radius * (inner - i * outer / e))


def rises(size, watts, room=20, wall=2):
    """Best and worst, above the room."""
    return [heat.hottest_in_box(size, wall, watts, room, kind, heat.PLASTIC[kind], kind, kind) - room for kind in (True, False)]


class Formulas(unittest.TestCase):
    def test_film_by_hand(self):
        # 16 C above 27 C, 1 m: still air 1.42 x 2 = 2.84. Glow 0.9 x 5.67e-8 x (316^4 - 300^4) / 16 = 5.967.
        self.assertAlmostEqual(heat.film(16, 27, 1.42, 1, .9, 1000), 2.84 + 5.967, places=2)
        # Half the view halves the glow. 62.5 mm is a sixteenth of a metre, which doubles the air part.
        self.assertAlmostEqual(heat.film(16, 27, 1.42, .5, .9, 62.5), 5.68 + 2.983, places=2)

    def test_flat_wall_with_air_on_the_far_side(self):
        # Heat over the whole wall, no way sideways: 1 W / 0.01 m2 = 100 W/m2, through 10 W/m2K = 10 C.
        r = math.sqrt(100 * 100 / math.pi)
        self.assertAlmostEqual(heat.spot(1, r, r, 2, .1, lambda rise: 10), 10, places=4)

    def test_heated_box_in_still_air_gives_off_what_goes_in(self):
        # 100 mm cube, 10 mm walls, 6 W, 20 C room. All free: 0.06 m2 outside, 0.0384 inside, 0.048 between.
        inside, wall = heat.box(6, 20, (100, 100, 100), 10, True, .2, True)
        skin = wall - 6 * .01 / (.2 * .048)

        def glow(rise, cold):
            return 5.67e-8 * ((cold + rise + 273) ** 4 - (cold + 273) ** 4)
        self.assertAlmostEqual(.06 * (1.42 * skin ** 1.25 / .1 ** .25 + .97 * glow(skin, 20)), 6, places=6)
        gap = inside - wall
        self.assertAlmostEqual(.0384 * (1.42 * gap ** 1.25 / .08 ** .25 + .97 * glow(gap, 20 + wall)), 6, places=6)

    def test_blocked_box_gives_off_what_goes_in(self):
        # 200 x 100 x 50, a 200 x 100 face blocked: 0.02 m2 looks down, 0.03 m2 of sides see half the room.
        for size in ((200, 100, 50), (50, 200, 100)):
            _, wall = heat.box(5, 20, size, 1e-6, False, .2, False)
            glow = .9 * 5.67e-8 * ((wall + 293) ** 4 - 293 ** 4)
            still = wall ** 1.25 / .2 ** .25
            self.assertAlmostEqual(.02 * (.59 * still + glow) + .03 * (1.42 * still + glow / 2), 5 / .95, places=4)

    def test_published_boxes_lie_inside_the_range(self):
        # Degrees above the room of the air inside: a 48 x 36 x 16 inch cabinet, and AutomationDirect's rule
        # 4.08 x W/ft2 + 1.1 F for its two examples, taken as cubes. 1 ft2 = 92903 mm2.
        cubes = [((ft2 * 92903 / 6) ** .5,) * 3 for ft2 in (55.6, 85.6)]
        for size, watts, published in (((1219, 914, 406), 300, 16.7), (cubes[0], 1200, 49.5), (cubes[1], 1200, 32.4)):
            best, worst = rises(size, watts)
            self.assertTrue(best < published < worst, (best, published, worst))
            self.assertLess(worst, 2.5 * published)
        # Plastic adapter boxes on a desk, simulated: watts that bring the outside 35 C above a 40 C room.
        for inches, watts in (((10, 1, 1), 9.2), ((3.2, 3.2, 1), 6.5), ((2.2, 2.2, 2.2), 5.8)):
            size = [25.4 * i for i in inches]
            outside = [heat.box(watts, 40, size, 1e-6, kind, .2, kind)[1] for kind in (True, False)]
            self.assertTrue(outside[0] < 35 < outside[1] < 53, outside)
        # A real one, 6.1 W, had a spot at 94 C above its transformer.
        self.assertGreater(rises([25.4 * i for i in (3.8, 2.4, 1)], 6.1, 40)[1], 94 - 40)

    def test_hot_spot_agrees_with_the_textbook(self):
        for watts, radius, edge, wall, film, k in ((.5, 10, 30, 2, 8, .15), (.5, 5, 30, 2, 40, .21), (1, 15, 20, 4, 5.9, .1),
                                                   (.2, 2, 100, 1, 20, .2)):
            with self.subTest(radius=radius, edge=edge):
                got = heat.spot(watts, radius, edge, wall, k, lambda rise: film)
                self.assertAlmostEqual(got / textbook(watts, radius, edge, wall, film, k), 1, delta=.005)

    def test_real_calculix_runs_lie_inside_the_formula(self):
        # Steady heat solved with CalculiX 2.23 on square plates of 1 mm bricks, four layers, 25 C room, with the same
        # film worked out again for every brick until it settled. Heat out equalled heat in to four decimals.
        # (side, wall, plastic, watts, radius), then the hottest point above the room with the worst film on one side
        # and with the best on both.
        for side, wall, k, watts, radius, worst, best in (
                (60, 2, .15, .5, 10, 116.06, 47.93), (60, 2, .21, .5, 10, 101.76, 44.94), (60, 2, .1, .5, 5, 304.36, 130.89),
                (60, 2, .21, .5, 5, 200.75, 103.81), (40, 4, .15, .5, 10, 108.05, 47.07), (30, 2, .15, .5, 8, 146.45, 63.81),
                (40, 10, .1, .1, 3, 96.88, 54.64), (40, 1, .21, .1, 3, 89.49, 48.06), (60, .8, .1, .1, 10, 35.57, 12.50)):
            with self.subTest(side=side, wall=wall, radius=radius):
                low, high = (heat.hottest_at_spot((side, side), radius, wall, watts, 25, kind, k, kind) - 25 for kind in (True, False))
                self.assertLess(worst, high)
                self.assertGreater(best, low)

    def test_edges_and_sides_of_an_oblong_plate(self):
        # Best: the spot covers a plate of the same area, so both sides carry it evenly: watts = 2 x film x area x rise.
        area = math.pi * .01 ** 2
        rise = heat.hottest_at_spot((math.pi * 5, 20), 10, 2, .1, 25, True, .2, True) - 25
        self.assertAlmostEqual(2 * heat.film(rise, 25, 1.42, 1, .97, 20) * area * rise, .1, places=5)
        # Worst: the spot reaches the nearest edge of 100 x 20, so one side carries it, after 2 mm of plastic.
        rise = heat.hottest_at_spot((100, 20), 10, 2, .1, 25, False, .2, False) - 25 - .1 / area * .002 / .2
        film = min(heat.film(rise, 25, .59, 1, .9, 100), heat.film(rise, 25, 1.42, .5, .9, 100))
        self.assertAlmostEqual(.95 * film * area * rise, .1, places=5)

    def test_extreme_input_still_settles(self):
        for watts in (.001, 1000):
            for kind in (True, False):
                self.assertGreater(heat.hottest_at_spot((500, 500), .5, .4, watts, -40, kind, .1, kind), -40)


class Command(unittest.TestCase):
    box = ("--wall", "2", "--box", "100,70,40")

    def test_three_answers(self):
        self.assertIn("Should stay stiff", run("PLA", "--watts", "0.2,0.5", "--room", "18,25", *self.box))
        self.assertIn("CANNOT TELL", run("PLA", "--watts", "2,4", "--room", "18,30", *self.box))
        self.assertIn("TOO HOT", run("PLA", "--watts", "0.1", "--room", "60", *self.box))
        self.assertIn("TOO HOT", run("PLA", "--watts", "0.5", "--room", "25", "--wall", "2", "--plate", "60,60", "--touch", "20"))

    def test_whole_command_takes_the_right_ends(self):
        size = (100, 70, 40)
        best = 18 + heat.box(2, 18, size, 2, True, .21, True)[1]  # the wall, not the air inside
        worst = 30 + heat.box(4, 30, size, 2, False, .1, False)[0]
        said = run("PLA", "--watts", "2,4", "--room", "18,30", *self.box)
        self.assertIn(f"between {math.floor(best)} and {math.ceil(worst)} C", said)
        self.assertIn("vents", said)
        # The spot fills the plate, one side cools: 127.3 W/m2 leaves by the worse of the two films, and crosses 2 mm.
        said = run("PLA", "--watts", "1", "--room", "20", "--wall", "2", "--plate", "100,100", "--touch", "100")
        high = int(re.search(r"and (\d+) C", said)[1])
        rise = high - 20 - 127.3 * .002 / .1
        still, glow = (rise / .1) ** .25, .9 * 5.67e-8 * ((293 + rise) ** 4 - 293 ** 4) / rise
        self.assertAlmostEqual(rise * min(.59 * still + glow, 1.42 * still + glow / 2) * .95 / 127.3, 1, delta=.02)
        self.assertIn("not in the middle", said)

    def test_leaving_out_an_input_is_refused(self):
        whole = ["PLA", "--watts", "3", "--room", "20", *self.box]
        for i in (1, 3, 5, 7):
            with self.subTest(whole[i]), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                run(*whole[:i], *whole[i + 2:])

    def test_each_guess_is_blamed_alone(self):
        self.assertIn("matters most: the room temperature", run("PLA", "--watts", "0.1", "--room", "0,50", *self.box))
        self.assertIn("matters most: how much hotter the wall gets", run("PLA", "--watts", "9", "--room", "20", *self.box))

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
        self.assertIn("matters most: ", said)
        self.assertIn("--watts was taken as exact", said)
        self.assertNotIn("--room was taken", said)
        self.assertIn("matters most: the heat in watts", run("PLA", "--watts", "0.1,9", "--room", "20", *self.box))
        self.assertIn("not looked up", run("90", "--watts", "3", "--room", "20", *self.box))

    def test_unknown_or_senseless_input_is_refused(self):
        good = {"--watts": "3", "--room": "20", "--wall": "2", "--box": "100,70,40"}
        for name, change, words in (
                ("TPU", {}, "Unknown when TPU softens"), ("220", {}, "not the nozzle temperature"), ("nan", {}, "Unknown"), ("PLA", {"--watts": "unknown"}, "measure it"),
                ("PLA", {"--watts": "0"}, "--watts"), ("PLA", {"--watts": "nan"}, "--watts"), ("PLA", {"--watts": "1,2,3"}, "--watts"),
                ("PLA", {"--room": "inf"}, "--room"), ("PLA", {"--wall": "nan"}, "--wall"), ("PLA", {"--box": "100,70"}, "--box"),
                ("PLA", {"--box": "100,70,4"}, "fill the whole box"), ("PLA", {"--touch": "5"}, "goes with --plate"),
                ("PLA", {"--box": None, "--plate": "50,50"}, "needs --touch"),
                ("PLA", {"--box": None, "--plate": "50,20", "--touch": "21"}, "wider than the plate")):
            with self.subTest(name=name, change=change), self.assertRaisesRegex(ValueError, words):
                run(name, *[x for k, v in (good | change).items() if v for x in (k, v)])


if __name__ == "__main__":
    unittest.main()
