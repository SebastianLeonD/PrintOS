"""Two parts together, sizes read off a mesh, and the four pictures, on shapes whose answers are worked out by hand."""
import contextlib
import io
import math
import random
import struct
import time
import unittest
import zlib
from pathlib import Path
from unittest import mock

from core import __main__ as printos
from core import look, stl
from test_add import CUBE, ITEM, packed
from test_project import Workbench, box


def tetra(*corners):
    a, b, c, d = corners
    points = [a, c, b, a, b, d, a, d, c, b, c, d]
    return points if stl.volume(points) > 0 else [p for i in range(0, 12, 3) for p in reversed(points[i:i + 3])]


def exact(a, b, axis, way):
    """How far solid a can go before it touches b, both convex: a corner on a side, or an edge on an edge."""
    def sides(t):
        for i in range(0, len(t), 3):
            p, q = [y - x for x, y in zip(t[i], t[i + 1])], [y - x for x, y in zip(t[i], t[i + 2])]
            n = [p[k - 2] * q[k - 1] - p[k - 1] * q[k - 2] for k in range(3)]
            yield n, math.sumprod(n, t[i])

    def reach(corner, solid, way):
        near, far = 0, math.inf
        for n, d in sides(solid):
            room, slope = d - math.sumprod(n, corner), n[axis] * way
            if slope > 0:
                far = min(far, room / slope)
            elif slope < 0:
                near = max(near, room / slope)
            elif room < 0:
                return math.inf
        return near if near <= far else math.inf
    u, v = (axis + 1) % 3, (axis + 2) % 3
    found = [reach(p, b, way) for p in set(a)] + [reach(p, a, -way) for p in set(b)]
    ends = [{tuple(sorted((t[i + j], t[i + (j + 1) % 3]))) for i in range(0, len(t), 3) for j in range(3)} for t in (a, b)]
    for p, q in ends[0]:
        for r, s in ends[1]:
            if d := (q[u] - p[u]) * (s[v] - r[v]) - (q[v] - p[v]) * (s[u] - r[u]):
                f = ((r[u] - p[u]) * (s[v] - r[v]) - (r[v] - p[v]) * (s[u] - r[u])) / d
                g = ((r[u] - p[u]) * (q[v] - p[v]) - (r[v] - p[v]) * (q[u] - p[u])) / d
                gap = (r[axis] + g * (s[axis] - r[axis]) - p[axis] - f * (q[axis] - p[axis])) * way
                if 0 <= f <= 1 and 0 <= g <= 1 and gap >= 0:
                    found.append(gap)
    return min(found) if min(found) < math.inf else None


def frame(hole, outer, height):
    """A plate with a square hole, made of four blocks that touch: their shared faces are no gap."""
    return (box((-outer, -hole), (-outer, outer), height) + box((hole, outer), (-outer, outer), height)
            + box((-hole, hole), (-outer, -hole), height) + box((-hole, hole), (hole, outer), height))


def pixels(path):
    data = path.read_bytes()
    wide, high = struct.unpack(">II", data[16:24])
    at = data.index(b"IDAT")
    raw = zlib.decompress(data[at + 4:at + 4 + struct.unpack(">I", data[at - 4:at])[0]])
    row = 3 * wide + 1
    assert len(raw) == row * high
    return [[tuple(raw[y * row + 1 + 3 * x:y * row + 4 + 3 * x]) for x in range(wide)] for y in range(high)]


class Together(unittest.TestCase):
    def test_play_in_a_hole(self):
        # An 8 mm square pin, moved 0.1 off centre in an 8.4 mm hole, its head resting on the plate.
        pin = [(x + 0.1, y, z) for x, y, z in box((-4, 4), (-4, 4), (-9, 6)) + box((-7, 7), (-7, 7), (6, 9))]
        told = look.together(pin, frame(4.2, 12, (0, 6)))
        self.assertIsNone(told["deepest"])
        far = {way: found and round(found[0], 3) for way, found in told["free"].items()}
        self.assertEqual(far, {(0, 1): 0.1, (0, -1): 0.3, (1, 1): 0.2, (1, -1): 0.2, (2, 1): None, (2, -1): 0})
        at = told["free"][0, 1][1]
        self.assertAlmostEqual(at[0], 4.1)
        self.assertTrue(-4 < at[1] < 4 and 0 < at[2] < 6)

    def test_into_each_other(self):
        told = look.together(box((0, 10), (0, 10), (0, 10)), box((9, 20), (-5, 5), (2, 7)))  # 1 x 5 x 5
        deep, at, axis = told["deepest"]
        self.assertEqual((round(deep, 6), axis), (1, 0))
        self.assertAlmostEqual(told["shared"], 25, delta=0.5)
        for value, low, high in zip(at, (9, 0, 2), (10, 5, 7)):
            self.assertTrue(low < value < high)

    def test_a_thin_overlap_has_the_right_volume(self):
        told = look.together(box((0, 10), (0, 10), (0, 10)), box((9.96, 20), (0, 10), (0, 10)))
        self.assertAlmostEqual(told["shared"], 4, delta=0.1)

    def test_a_slope(self):
        # A point 0.5 above a slope of 45 degrees: 0.5 down, and 0.5 sideways towards it.
        slope = [(x, y, z) for x, y, z in tetra((0, -20, 0), (0, 20, 0), (-20, 0, 0), (0, 0, 20))]
        self.assertGreater(stl.volume(slope), 0)
        block = box((0.5, 10), (-0.5, 0.5), (3, 4))
        told = look.together(block, slope)
        self.assertAlmostEqual(told["free"][0, -1][0], 0.5, delta=0.01)
        self.assertIsNone(told["free"][0, 1])

    def test_random_blocks_agree_with_arithmetic(self):
        dice = random.Random(7)
        for _ in range(25):
            a, b = ([tuple(sorted((c := dice.uniform(-6, 6), c + dice.uniform(2, 9)))) for _ in range(3)] for _ in range(2))
            shared = [min(p[1], q[1]) - max(p[0], q[0]) for p, q in zip(a, b)]
            told = look.together(box(*a), box(*b))
            if min(shared) > 0.3:
                self.assertAlmostEqual(told["deepest"][0], min(shared), delta=1e-6)
                self.assertAlmostEqual(told["shared"] / math.prod(shared), 1, delta=0.25)
            elif sum(s < -0.01 for s in shared) == 1 and sum(s > 0.3 for s in shared) == 2:
                axis = next(i for i, s in enumerate(shared) if s < -0.01)
                way = 1 if a[axis][0] < b[axis][0] else -1
                self.assertIsNone(told["deepest"])
                self.assertAlmostEqual(told["free"][axis, way][0], -shared[axis], delta=1e-6)
                self.assertIsNone(told["free"][axis, -way])

    def test_every_ray_through_a_closed_shape_comes_out_again(self):
        dice = random.Random(3)
        for _ in range(20):
            shape = tetra(*(tuple(float(dice.randint(0, 12)) for _ in range(3)) for _ in range(4)))
            if stl.volume(shape) < 20:
                continue
            low, high = look.box(shape)
            for axis in range(3):
                # On whole numbers, where rays run exactly through corners and edges.
                u, v = (axis + 1) % 3, (axis + 2) % 3
                grid = low[u], low[v], 0.25, 60, 60
                found, bad = look.plastic(shape, axis, grid)
                self.assertEqual(bad, 0)
                self.assertAlmostEqual(sum(b - a for runs in found.values() for a, b in runs) / 16 / stl.volume(shape), 1, delta=0.12)

    def test_beside_a_slope_the_play_is_not_overstated(self):
        # A wall whose near face is at x = 1.2 + 10 y: at the corner of the block 0.2 is left, and rays only see more.
        block, wall = box((0, 1), (0, 1), (0, 1)), [(x + 10 * y, y, z) for x, y, z in box((1.2, 2), (0, 1), (0, 1))]
        self.assertAlmostEqual(look.together(block, wall)["free"][0, 1][0], 0.2, delta=0.01)
        self.assertAlmostEqual(look.together(wall, block)["free"][0, -1][0], 0.2, delta=0.01)

    def test_where_two_edges_cross(self):
        # Two roofs, ridges crossing at (0, 0) with 1 mm between them: no corner is near, and rays miss both ridges.
        low = tetra((-9, 0, 0), (9, 0, 0), (0, -4, -20), (0, 4, -20))
        high = tetra((0, -9, 1), (0, 9, 1), (-4, 0, 21), (4, 0, 21))
        told = look.together(high, low)
        self.assertAlmostEqual(told["free"][2, -1][0], 1, delta=0.01)
        self.assertIsNone(told["free"][2, 1])
        for value in told["free"][2, -1][1][:2]:
            self.assertAlmostEqual(value, 0, delta=0.01)

    def test_random_solids_never_get_more_play_than_they_have(self):
        dice, compared = random.Random(4), 0
        while compared < 40:
            a, b = (tetra(*(tuple(dice.uniform(low, low + 8) for _ in range(3)) for _ in range(4))) for low in (0, 4))
            if min(stl.volume(a), stl.volume(b)) < 4 or (told := look.together(a, b))["deepest"]:
                continue
            for (axis, way), got in told["free"].items():
                wanted = exact(a, b, axis, way)
                self.assertEqual(got is None, wanted is None)
                if got:
                    self.assertAlmostEqual(got[0], wanted, delta=0.05)
                    compared += 1

    def test_resting_and_sliding_edges_are_no_obstacle(self):
        slide = [[(x, y + x / 32, z) for x, y, z in b] for b in (box((0, 8), (-2, 0), (0, 4)), box((1, 7), (0, 2), (4, 8)))]
        self.assertIsNone(look.together(*slide)["free"][2, 1])
        rest = tetra((-5, 0, 0), (5, 0, 0), (0, 5, 0), (0, 5, 5)), tetra((0, -5, 0), (0, 5, 0), (5, 0, 0), (5, 0, -5))
        self.assertIsNone(look.together(*rest)["free"][2, 1])
        self.assertAlmostEqual(look.together(*rest)["free"][2, -1][0], 0, delta=0.01)

    def test_a_ramp_that_hardly_leans(self):
        a = [(x, y + x / 125, z) for x, y, z in box((0, 2), (0, 2), (0, 4))]
        b = [(x, y + (x - 0.2) / 125, z) for x, y, z in box((0, 4.5), (-2, 0), (-1, 5))] + box((10, 11), (-2, 2), (-1, 5))
        self.assertLess(look.together(a, b)["free"][0, 1][0], 0.7)  # 0.2, plus what 0.002 of pull is worth on 1 in 125

    def test_the_way_in(self):
        # A bar with a 1 mm bump under it slides along X over a floor that has a 0.6 mm step from 20 to 22.
        bar = box((0, 10), (0, 5), (1, 3)) + box((0, 2), (0, 5), (0, 1))
        floor = box((-20, 40), (-1, 6), (-3, 0)) + box((20, 22), (-1, 6), (0, 0.6))
        [(start, end, worst)] = look.way_in(bar, floor, 0, 30)
        self.assertAlmostEqual(start, 22, delta=0.02)  # the bump reaches from 0 to 2: it leaves the step at 22 - 0
        self.assertAlmostEqual(end, 18, delta=0.02)  # and meets it at 20 - 2
        self.assertTrue(18 < worst < 22)
        self.assertEqual(look.way_in(bar, floor, 0, 15), [])
        self.assertEqual(look.way_in(bar, floor, 0, -15), [])
        self.assertEqual(look.way_in(bar, floor, 2, 30), [])
        [(start, end, _)] = look.way_in([(x - 30, y, z) for x, y, z in floor], bar, 0, 30)
        self.assertAlmostEqual(start, 12, delta=0.02)
        self.assertAlmostEqual(end, 8, delta=0.02)

    def test_sides_that_slide_along_each_other_are_no_obstacle(self):
        told = look.together(box((-4, 4), (-4, 4), (0, 6)), frame(4, 12, (0, 6)))
        self.assertEqual([told["free"][2, way] for way in (1, -1)], [None, None])
        self.assertEqual([round(told["free"][0, way][0], 3) for way in (1, -1)], [0, 0])

    def test_inside_out_is_refused(self):
        solid = box((0, 2), (0, 2), (0, 2))
        for other in (box((0.5, 1.5), (0.5, 1.5), (0.5, 1.5)), box((3, 5), (0, 2), (0, 2))):
            with self.assertRaisesRegex(ValueError, "inside out"):
                look.together(solid[::-1], other)

    def test_blocks_that_overlap_or_touch_are_one_lump(self):
        for start, lumps in ((2, 1), (3, 1), (3.1, 2)):
            shape = box((0, 3), (0, 3), (0, 3)) + box((start, 6), (0, 3), (0, 3))
            self.assertEqual(len(look.largest_first(shape)), lumps, start)
        with mock.patch.object(look, "TILE", 40):  # and cut open there is no wall inside
            cut = look.draw([box((0, 3), (0, 3), (0, 3)) + box((2, 5), (0, 3), (0, 3))], (0, 0), ([0.2, 0.2], 2.6), (0, 2.5, 1))
        self.assertEqual({tuple(cut[i:i + 3]) for i in range(0, len(cut), 3)}, {look.CUT[0]})

    def test_flat_faces(self):
        self.assertEqual([look.levels(box((0, 40), (0, 20), (3, 13)), axis)[0] for axis in range(3)],
                         [[(0, 200, False), (40, 200, True)], [(0, 400, False), (20, 400, True)], [(3, 800, False), (13, 800, True)]])

    def test_the_eye_turns_things_without_bending_or_mirroring_them(self):
        near = lambda *eye: look.seen_from([(1, 0, 0), (0, 1, 0), (0, 0, 1)], *eye)
        for got, wanted in ((near(0, 0), [(1, 0, 0), (0, 1, 0), (0, 0, 1)]), (near(-90, 0), [(0, 1, 0), (-1, 0, 0), (0, 0, 1)]),  # from +X: Y to the right. From -Y: X to the right
                            (near(-90, 90), [(0, 1, 0), (0, 0, 1), (1, 0, 0)])):  # from above: X to the right, Y up
            for a, b in zip(got, wanted):
                for value, right in zip(a, b):
                    self.assertAlmostEqual(value, right)
        dice = random.Random(5)
        for _ in range(20):
            x, y, z = near(dice.uniform(-180, 180), dice.uniform(-90, 90))
            cross = [x[k - 2] * y[k - 1] - x[k - 1] * y[k - 2] for k in range(3)]
            for value, right in zip(cross, z):
                self.assertAlmostEqual(value, right)
            self.assertAlmostEqual(math.hypot(*x), 1)

    def test_what_is_in_front_is_drawn_in_front(self):
        dice, seen = random.Random(9), set()
        for _ in range(3):
            shapes = [tetra(*([dice.uniform(0, 10) for _ in range(3)] for _ in range(4))) for _ in range(2)]
            with mock.patch.object(look, "TILE", 60):
                picture = look.draw(shapes, (-90, 90), ([0, 0], 10))
                step = 10 / 60
                tops = [look.plastic(shape, 2, (0.3717 * step, 0.4331 * step, step, 60, 60))[0] for shape in shapes]
            for ray in range(3600):
                heights = [top.get(ray, [(0, -1)])[-1][1] if top.get(ray) else -1 for top in tops]
                j, i = divmod(ray, 60)
                red, _, blue = picture[3 * ((59 - j) * 60 + i):][:3]
                if max(heights) < 0:
                    self.assertIn((red, blue), ((255, 255), (look.INK[0], look.INK[2])))
                elif abs(heights[0] - heights[1]) > 0.01 and red != look.INK[0]:
                    self.assertEqual(red < blue, heights[1] > heights[0])  # the second model is blue
                    seen.add(heights[1] > heights[0])
        self.assertEqual(seen, {True, False})

    def test_an_open_model_is_refused(self):
        with self.assertRaisesRegex(ValueError, "not closed"):
            look.together(box((0, 10), (0, 10), (0, 10))[6:], box((2, 4), (2, 4), (2, 4)))


class Commands(Workbench):
    def say(self, *words, ok=True):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            try:
                printos.main([str(w) for w in words])
                error = ""
            except ValueError as exc:
                error = str(exc)
        self.assertEqual(not error, ok, error or out.getvalue())
        return out.getvalue() + error

    def put(self, name, points):
        path = self.p / "inputs" / name
        stl.write(path, points)
        return path

    def setUp(self):
        super().setUp()
        self.start()

    def test_fits(self):
        lid, tub = self.put("lid.stl", box((-4, 4), (-4, 4), (0, 6))), self.put("tub.stl", frame(4.2, 12, (0, 6)))
        said = self.say("fits", lid, tub)
        for line in ("No plastic in the same place", "+X: 0.20 mm", "-Y: 0.20 mm", "+Z: nothing met", "can be missed"):
            self.assertIn(line, said)
        self.assertNotIn("all six", said)
        self.assertIn("Coming straight from +Z, 9 mm away: nothing in the way", self.say("fits", lid, tub, "--from=0,0,9"))
        wide = self.put("wide.stl", box((-4, 4), (-4, 4), (0, 6)) + box((4, 5), (-1, 1), (7, 8)) + box((3, 4), (-1, 1), (6, 8)))
        said = self.say("fits", wide, tub, "--from=0,0,-20")  # 1 mm of the nose is over the edge, from 1 above to 8 below
        self.assertIn("from 8.0", said.replace("7.99", "8.0"))
        self.assertIn("about 0.80 mm deep along X", said)
        ribs = self.put("ribs.stl", [p for i in range(3, 24, 3) for p in box((i, i + 1), (0, 1), (0, 1))])
        self.assertEqual(self.say("fits", self.put("one.stl", box((0, 1), (0, 1), (0, 1))), ribs, "--from=24,0,0").count("mm before its place"), 7)
        rail, shoe = self.put("rail.stl", box((10, 30), (0, 4), (0, 4))), self.put("shoe.stl", box((0, 5), (3.95, 6), (0, 4)))
        self.assertIn("0.05 mm deep along Y", self.say("fits", shoe, rail, "--from=36,0,0"))  # less than there is between two rays
        for way in ("0,0,0", "1,1,0", "x"):
            self.assertIn("--from", self.say("fits", lid, tub, f"--from={way}", ok=False))
        self.assertIn("cut at X 1.0", self.say("fits", lid, tub, "--near=1,2,3"))
        self.assertTrue((self.p / "view/fits lid tub.png").is_file())
        self.assertIn("INTO EACH OTHER: about 9.", self.say("fits", lid, tub, "--move=0.4,0,0", ok=False))  # 0.2 x 8 x 6 = 9.6
        self.assertIn("+X: 0.20 mm", self.say("fits", lid, tub, "--turn=0,0,90"))
        self.assertIn("do not come beside", self.say("fits", lid, tub, "--move=50,50,50", ok=False))
        self.assertIn("three numbers", self.say("fits", lid, tub, "--move=1,2", ok=False))
        self.assertIn("three numbers", self.say("fits", lid, tub, "--move=1,2,nan", ok=False))
        self.assertIn("three numbers", self.say("fits", lid, tub, "--move=", ok=False))

    def test_locked_in(self):
        ball, shell = self.put("ball.stl", box((1, 4), (1, 4), (1, 4))), self.put("shell.stl", box((-3, 8), (-3, 8), (-3, 8)) + box((0, 5), (0, 5), (0, 5), inside_out=True))
        self.assertIn("all six sides", self.say("fits", ball, shell))

    def test_measure(self):
        both = self.put("both.stl", box((50, 53), (0, 3), (0, 3)) + frame(4, 12, (0, 6)))
        said = self.say("measure", both)
        self.assertIn("X -12.00 to 53.00 (65.00 mm)", said)
        self.assertIn("square to Z: 0.00 (-, ", said)
        said = self.say("measure", both, "--at=0,0,3")
        self.assertIn("X: the point is in air. plastic -12.00 to -4.00 (8.00), gap 8.00; plastic 4.00 to 12.00 (8.00)", said)
        self.assertIn("Z: the point is in air. no plastic", said)
        self.assertIn("Z: the point is in plastic. plastic 0.00 to 6.00 (6.00)", self.say("measure", both, "--at=8,0,3"))
        self.assertIn("X 50.00 to 53.00", self.say("measure", f"{both}#{len(stl.bodies(stl.read(both)))}"))
        many = self.put("many.stl", [p for i in range(14) for p in box((5 * i, 5 * i + 2), (0, 2), (0, 2))])
        self.assertIn("and 2 smaller", self.say("measure", many))
        self.assertIn("and 2 more", self.say("measure", many, "--at=1,1,1"))
        self.assertNotIn("smaller", self.say("measure", self.put("one.stl", box((0, 2), (0, 2), (0, 2)))))
        for wrong in ("#0", "#x", "#99", "#"):
            self.assertIn("separate bodies", self.say("measure", f"{both}{wrong}", ok=False))
        self.assertIn("There is no", self.say("measure", self.p / "gone.stl", ok=False))
        self.assertIn("not an STL", self.say("measure", self.p / "project.json", ok=False))

    def test_openings_are_told(self):
        solid, other = box((0, 2), (0, 2), (0, 2)), self.put("other.stl", box((3, 5), (0, 2), (0, 2)))
        tube = self.put("tube.stl", solid[12:])  # both ends are missing, so rays along it meet nothing at all
        self.assertIn("WARNING: tube.stl has openings", self.say("measure", tube))
        self.assertIn("WARNING: tube.stl has openings", self.say("fits", tube, other))
        self.assertNotIn("WARNING", self.say("measure", other))

    def test_a_3mf_keeps_its_things_where_they_are(self):
        item = '<item objectid="1" transform="1 0 0 0 1 0 0 0 1 20 0 0"/>'
        (self.root / "two.3mf").write_bytes(packed(CUBE, ITEM + item))
        said = self.say("measure", self.root / "two.3mf", "--at=5,5,5")
        self.assertIn("plastic 0.00 to 10.00 (10.00), gap 10.00; plastic 20.00 to 30.00 (10.00)", said)
        self.assertIn("2 separate bodies", said)

    def test_pictures(self):
        hollow = self.put("hollow.stl", box((0, 40), (0, 20), (0, 20)) + box((5, 35), (5, 15), (5, 15), inside_out=True))
        said = self.say("look", hollow, "--cut", "Y=10", "--cut", "x=20")
        self.assertIn("bottom left: cut at Y 10.0, seen from -Y, 43 mm wide", said)
        seen = pixels(self.p / "view/look hollow.png")
        half = look.TILE + 2
        cut = [px for row in seen[half:] for px in row[:look.TILE]]
        scale = (look.TILE / 43.2) ** 2
        self.assertAlmostEqual(cut.count(look.CUT[0]) / scale, 40 * 20 - 30 * 10, delta=15)  # what the knife touches
        self.assertNotIn(look.CUT[0], [px for row in seen[:look.TILE] for px in row])  # nothing is open from outside
        near = self.say("look", hollow, "--near=20,10,10")
        self.assertEqual((near.count("24 mm wide"), near.count("top left: from the front right, above, 24")), (2, 0))
        above, below = ({px[0] for px in seen[row][150:330] if px[0] != look.INK[0]} for row in (150, 0))  # a lit top, one shade for one side
        self.assertEqual(max(above), round(look.COLOURS[0][0] * (0.62 + 0.38 * 0.79)))
        self.assertIn("misses", self.say("look", hollow, "--cut", "Y=30", ok=False))
        self.assertIn("--cut needs", self.say("look", hollow, "--cut", "30", ok=False))
        self.assertIn("two cuts", self.say("look", hollow, *["--cut", "X=1"] * 3, ok=False))

    def test_the_cut_leaves_the_far_half(self):
        # A peg only on the +Y half. Looking from -Y at the cut it is there, looking from +X as well.
        peg = self.put("peg.stl", box((0, 20), (0, 20), (0, 4)) + box((14, 18), (14, 18), (4, 16)))
        for cut, there in (("Y=10", True), ("Y=19", False), ("X=10", False), ("X=19", True)):
            self.say("look", peg, "--cut", cut)
            tile = [row[:look.TILE] for row in pixels(self.p / "view/look peg.png")[look.TILE + 2:]]
            self.assertEqual(any(px != look.PAPER for row in tile[:look.TILE // 2] for px in row), there, cut)

    def test_a_picture_never_lands_in_inputs_or_in_printos(self):
        self.put("a.stl", box((0, 9), (0, 9), (0, 9)))
        self.run_("slice", "--why", "x")
        self.say("look", self.p / "inputs/a.stl")
        self.assertFalse(list((self.p / "inputs").glob("*.png")))
        (self.p / "inputs/project.json").write_text("{}")  # someone else's, that came with a download
        self.run_("slice", "--why", "x")
        self.say("look", self.p / "inputs/a.stl")
        self.assertFalse((self.p / "inputs/view").exists())
        self.run_("status")  # still current
        stl.write(self.root / "loose.stl", box((0, 9), (0, 9), (0, 9)))
        self.say("look", self.root / "loose.stl")
        self.assertTrue((self.root / ".printos/drawings/look loose.png").is_file())

    def test_every_slice_has_its_pictures(self):
        self.put("clip.stl", box((0, 10), (0, 20), (0, 30)))
        self.assertIn("look.png", self.run_("slice", "--why", "x"))
        self.assertTrue((self.p / "runs/run-0001/look.png").read_bytes().startswith(b"\x89PNG"))
        with mock.patch.object(look, "sheet", side_effect=RuntimeError("no")):
            said = self.run_("slice", "--why", "x")
        self.assertIn("No look.png: no. The slice", said)
        self.assertIn("preview.png", said)
        self.run_("ready", self.target)
        with mock.patch.object(printos.time, "monotonic", side_effect=iter(range(0, 10**9, 20)).__next__):
            self.assertIn("No look.png: drawing took too long", self.run_("slice", "--why", "x"))
        self.run_("ready", self.target)

    def test_a_slicer_that_fails_waits_for_no_picture(self):
        began = []

        def forever(models, path, enough):
            began.append(time.monotonic())
            while not enough():
                time.sleep(0.01)
            raise TimeoutError

        def fails(*_):
            time.sleep(0.2)
            raise ValueError("the slicer broke")
        with mock.patch.object(look, "sheet", side_effect=forever), mock.patch.object(printos.slicer, "run", side_effect=fails):
            self.assertIn("the slicer broke", self.run_("slice", "--why", "x", ok=False))
        self.assertLess(time.monotonic() - began[0], 10)

    def test_a_slice_that_failed_never_borrows_the_success_of_another(self):
        whole = printos.slice_run

        def overtaken(project, config, why):
            with mock.patch.object(printos.slicer, "run", side_effect=ValueError("the slicer broke")):
                mine = whole(project, config, why)
            whole(project, config, "the other")
            return mine
        with mock.patch.object(printos, "slice_run", overtaken):
            self.assertIn("the slicer broke", self.run_("slice", "--why", "x", ok=False))

    def test_saying_where_a_size_comes_from_needs_no_new_slice(self):
        size = dict(what="length", mm=10, along="X")
        self.config(sizes=[size])
        self.run_("slice", "--why", "x")
        self.config(sizes=[size | {"from": "photo"}])
        self.assertIn("NOT MEASURED, read off a photo: length (10 mm)", self.run_("status"))
        self.config(sizes=[size | {"from": "owner"}])
        self.assertNotIn("NOT MEASURED", self.run_("ready", self.target))
        self.config(sizes=[size | {"from": "owner", "mm": 10.05}])
        self.run_("status", ok=False)

    def test_awkward_files(self):
        long = self.put("x" * 200 + ".stl", box((0, 9), (0, 9), (0, 9)))
        self.assertIn(".png", self.say("look", long))
        self.assertIn(".png", self.say("fits", long, long, ok=False))
        self.assertTrue(all(f.suffix == ".png" for f in (self.p / "view").iterdir()))
        self.assertIn("is flat", self.say("look", self.put("dot.stl", [(1, 1, 1)] * 3), ok=False))

    def test_sizes_nobody_measured_are_told(self):
        size = dict(what="neck", mm=10, along="X")
        self.config(sizes=[size])
        self.assertIn("1 of 1 sizes do not say where they come from", self.run_("slice", "--why", "x"))
        for kind, words in printos.SOURCES.items():
            self.config(sizes=[size | {"from": kind}])
            said, unsure = self.run_("slice", "--why", "x"), kind in ("photo", "guess")
            self.assertNotIn("do not say", said)
            self.assertEqual(f"NOT MEASURED, {words}: neck (10 mm)" in said, unsure)
            self.assertEqual("NOT MEASURED" in self.page(), unsure)
            self.assertEqual("ask for a ruler" in self.run_("ready", self.target), unsure)
        self.config(sizes=[size | {"from": "photo", "mm": 12}])
        self.run_("slice", "--why", "a size that is wrong", ok=False)
        self.assertIn("NOT MEASURED, read off a photo: neck (12 mm)", self.page())
        for wrong in ("Owner", "", None, ["guess"], 3):
            self.config(sizes=[size | {"from": wrong}])
            self.assertIn("sizes in project.json must be", self.run_("status", ok=False))


if __name__ == "__main__":
    unittest.main()
