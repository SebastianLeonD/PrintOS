"""Push on it, heat it: held against sums done by hand, and what may be asked for. The real sums run where Netgen and CalculiX are."""
import base64
import gzip
import json
import math
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import test_app
from app import parts, tries
from core import __main__ as printos
from core import push, stl

TRY = Path(__file__).resolve().parents[1] / "app/page/try.js"


def block(x, y, z, at=(0, 0, 0)):
    v = [(a + at[0], b + at[1], c + at[2]) for a in (0, x) for b in (0, y) for c in (0, z)]
    return [tuple(v[i]) for a, b, c, d in ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)) for i in (a, b, c, a, c, d)]


def side(body, axis, value):
    return [i for i in range(len(body) // 3) if all(abs(p[axis] - value) < 1e-6 for p in body[3 * i:3 * i + 3])]


def there():
    try:
        return bool(push.tools())
    except ValueError:
        return False


@unittest.skipUnless(there(), "needs Studio or text-to-cad with its calculation programs")
class ByHand(unittest.TestCase):
    def test_a_bar_bends_and_breaks_as_the_book_says(self):
        # 10 x 10 x 100 mm held at one end, 100 N at 95 mm. Bend F a3 / 3 E I = 100 * 857375 / (3 * 2160 * 833.33) = 15.9 mm, and 1 % more from shear.
        # Stress 2 mm from the hold: 6 * 100 * 93 / 1000 = 55.8 MPa. Lying it takes 31 (0.56 times), standing 14 between its layers (0.25 times).
        for body, axis, top, spot, times, kind, where in (
                (block(100, 10, 10), 0, (2, 10), [95, 5, 10], .556, .556, "in the plastic"), (block(10, 10, 100), 2, (0, 10), [10, 5, 95], .251, .502, "between layers")):
            with self.subTest(where):
                got = push.solve(body, side(body, axis, 0), [side(body, *top)[0], spot], (31, 14), (31, 28))
                self.assertAlmostEqual(got["moves"], 16.05, delta=.4)
                for way in ("push", "pull"):
                    self.assertEqual(got["ways"][way]["where"].partition(",")[0], where)
                    self.assertTrue(times * .93 < got["ways"][way]["holds"] < times * 1.13, got["ways"][way]["holds"])
                    self.assertTrue(kind < got["ways"][way]["most"] < kind * 1.13, got["ways"][way]["most"])

    def test_a_short_tab_breaks_at_its_root(self):
        # 10 wide, 3 thick, 100 N 2 mm from the end: at the root 6 * 100 * (L - 2) / 90 MPa, against 31. With the tenth that is taken off it may be 5 % too kind, no more.
        for long, holds in ((5, 1.55), (8, .775), (20, .258)):
            body = block(long, 10, 3)
            got = push.solve(body, side(body, 0, 0), [side(body, 2, 3)[0], [long - 2, 5, 3]], (31, 14), (31, 28))["ways"]["push"]
            self.assertTrue(holds * .7 < got["holds"] * tries.SKIN < holds * 1.05, (long, got["holds"]))
            self.assertIn("right beside where it is held", got["where"])
            self.assertLess(got["weakest"]["place"][0], 3)

    def test_pressing_layers_together_does_not_part_them_but_pulling_does(self):
        # A standing post pushed on its top: 100 N over 100 mm2 is 1 MPa. Pressed, only the plastic counts (31 times); pulled, the layers (14 times).
        body = block(10, 10, 40)
        got = push.solve(body, side(body, 2, 0), [side(body, 2, 40)[0], [5, 5, 40]], (31, 14), (31, 28))
        self.assertGreater(got["ways"]["push"]["holds"], got["ways"]["pull"]["holds"] * 1.5)
        self.assertIn("between layers", got["ways"]["pull"]["where"])

    def test_heat_fades_along_a_bar_as_the_book_says(self):
        body = block(10, 10, 100)
        got, waves = push.solve(body, side(body, 2, 0), None, None, None), []
        # The exact answer for a long square bar losing heat all round: waves u tan(5 u) = h / k across it, each fading along it.
        for n in range(12):
            low, high = n * math.pi, (n + .5) * math.pi - 1e-9
            for _ in range(60):
                mid = (low + high) / 2
                low, high = (low, mid) if mid * math.tan(mid) > 5 * push.AIR / push.CONDUCTS else (mid, high)
            waves.append((low / 5, 4 * math.sin(low) / (2 * low + math.sin(2 * low))))

        def warm(x, y, z):
            return sum(a * b * math.cos(u * (x - 5)) * math.cos(v * (y - 5)) * math.exp(-math.hypot(u, v) * z) for u, a in waves for v, b in waves)
        for z in (10, 20, 50):
            n = min(range(len(got["points"])), key=lambda i: abs(got["points"][i][2] - z))
            self.assertAlmostEqual(got["warm"][n], warm(*got["points"][n]), delta=.01)

    def test_it_says_what_is_wrong(self):
        body = block(10, 10, 10)
        for held, spot, said in (([], [0, [0, 0, 0]], "Tap where"), ([0], [0, [0, 0, 0]], "held right where"), ([], None, "Tap what"), ([99], None, "Tap what")):
            with self.assertRaisesRegex(ValueError, said):
                push.solve(body, held, spot, (31, 14), (31, 28))


class Hangs(unittest.TestCase):
    def test_what_takes_too_long_is_stopped_with_all_it_started(self):
        with tempfile.TemporaryDirectory() as d:
            began = time.monotonic()
            with self.assertRaisesRegex(ValueError, "too long"):
                push.run(["sh", "-c", "(sleep 3; touch late) & sleep 30"], d, 1)
            self.assertLess(time.monotonic() - began, 2.5)
            time.sleep(3)
            self.assertEqual(list(Path(d).iterdir()), [])

    def test_when_the_app_ends_nothing_runs_on(self):
        with tempfile.TemporaryDirectory() as home:
            folder = Path(home) / "x"
            folder.mkdir()
            code = f"import sys, threading, time, os; sys.path.insert(0, {str(push.Path(push.__file__).parents[1])!r}); from core import push; from pathlib import Path\n" \
                   f"threading.Thread(target=push.run, args=(['sh', '-c', 'sleep 2; touch ../late'], Path({str(folder)!r}), 30), daemon=True).start(); time.sleep(.5); push.stop(); os._exit(0)"
            subprocess.run([sys.executable, "-B", "-c", code], check=True, timeout=20)
            self.assertFalse(folder.exists())
            time.sleep(2)
            self.assertFalse((Path(home) / "late").exists())

    def test_a_part_that_cannot_be_prepared_says_so(self):
        body = block(10, 10, 10)
        with mock.patch.object(push, "tools", lambda: (["false"], ["false"])), self.assertRaisesRegex(ValueError, "could not be prepared"):
            push.solve(body, [0], None, None, None)


class Asked(test_app.Served):
    ask = test_app.Page.ask

    def setUp(self):
        super().setUp()
        run = self.run_of(self.one, 1, facts=dict(minutes=9, grams=2.0, support_grams=.76, loose_mm=0, bridge_mm=0), sizes={}, inputs=dict(choices=printos.load(self.one), profile=dict(printer="A1", filament="PLA", colour="White", plate="PEI")))
        self.body = block(10, 10, 10)  # 1000 mm3, so 1.24 g if solid. Two of them: 2.48 g, and 2 - 0.76 = 1.24 g was used: half full
        stl.write(run / "source/a.stl", self.body + block(10, 10, 10, (30, 0, 0)))
        self.solved = []

        def solve(*given):
            self.solved.append(given)
            return dict(kind="push", newton=100, ways=dict(push=dict(holds=2, most=5, where="between layers"), pull=dict(holds=1, most=1, where="in the plastic")))
        for patch in (mock.patch.object(push, "solve", solve), mock.patch.object(tries, "is_pla", lambda profile: True)):
            patch.start()
            self.addCleanup(patch.stop)

    def trying(self, code=200, **more):
        got = self.ask("POST", "/api/try", dict(name="one", run="run-0001", n=0, held=[0, 1], spot=[2, [10, 5, 5]]) | more)
        self.assertEqual(got[0], code, got[1])
        return got[1]

    def answer(self, key):
        return json.loads(gzip.decompress((parts.DATA / "tries" / f"{key}.gz").read_bytes()))

    def test_the_weight_allows_for_what_is_hollow(self):
        self.trying()
        got = self.trying()
        # Two pieces, and it is not known which is the hollow one. If the other took 1.24 g, this one has only its infill, 15 %: 100 N x 2, a tenth off for the skin, x .15 = 27 N.
        # The kind end is 100 N x 5, solid.
        self.assertEqual((got["full"], got["ways"]["push"]["breaks"], got["ways"]["push"]["most"], got["ways"]["pull"]["breaks"]), (.15, 27, 500, 13.5))
        self.assertEqual(len(self.solved), 1)  # asked again it is not worked out again

    def test_a_part_of_one_piece_is_as_full_as_it_weighs(self):
        stl.write(self.one / "runs/run-0001/source/a.stl", block(10, 10, 20))  # 2.48 g if solid
        got = self.trying(spot=[2, [10, 5, 5]], held=[0, 1])
        self.assertEqual((got["full"], got["ways"]["push"]["breaks"]), (.5, 90))

    def test_an_open_piece_is_refused_at_once(self):
        stl.write(self.one / "runs/run-0001/source/a.stl", self.body[:-3])
        self.assertIn("not closed", self.trying(400)["error"])
        self.assertEqual(self.solved, [])

    def test_a_new_version_with_the_same_shape_gets_its_own_answer(self):
        first = self.trying()
        shutil.copytree(self.one / "runs/run-0001", self.one / "runs/run-0002")
        second = self.trying(run="run-0002")
        self.assertEqual((first["run"], second["run"], first["id"] == second["id"]), ("run-0001", "run-0002", False))

    def test_only_the_piece_that_was_tapped(self):
        self.trying(held=[13, 12], spot=[14, [40, 5, 5]])
        thing, held, spot, *_ = self.solved[0]
        self.assertEqual((len(thing), held, spot[0]), (36, [0, 1], 2))
        self.assertEqual(min(p[0] for p in thing), 30)
        self.assertIn("separate pieces", self.trying(400, spot=[14, [40, 5, 5]])["error"])

    def test_nonsense_is_refused_before_anything_runs(self):
        for more in (dict(name="../one"), dict(name="none"), dict(run="../run-0001"), dict(run=None), dict(run="run-0002"), dict(n=1), dict(n=-1), dict(n=True), dict(n="0"), dict(held=[]),
                     dict(held=None), dict(held=[24]), dict(held=[-1]), dict(held=["0"]), dict(held=[True]), dict(spot=[2]), dict(spot=[99, [0, 0, 0]]), dict(spot=[2, [0, 0]]),
                     dict(spot=[2, ["a", 0, 0]]), dict(spot=[2, [math.inf, 0, 0]]), dict(spot=[2, [1e200, 0, 0]]), dict(spot=[2, [10 ** 400, 0, 0]])):
            self.trying(400, **more)
        self.assertEqual(self.solved, [])
        self.assertEqual(self.ask("POST", "/api/try", dict(name="one"), X_Key="x")[0], 403)

    def test_what_was_never_sliced_has_no_answer_to_a_push(self):
        run = self.one / "runs/run-0001/run.json"
        printos.save(run, printos.read(run) | dict(facts={}))
        self.assertIn("never sliced", self.trying(400)["error"])

    def test_two_at_once_wait_for_each_other_and_say_so(self):
        with mock.patch.object(tries, "busy", mock.Mock(acquire=lambda timeout: False)):
            self.assertIn("still running", self.trying(400)["error"])
        self.assertEqual(self.solved, [])

    def test_the_buttons_are_only_there_when_it_can_work(self):
        with mock.patch.object(push, "tools", lambda: ([], [])):
            self.assertTrue(tries.can("one"))
            with mock.patch.object(tries, "is_pla", lambda project: False):
                self.assertFalse(tries.can("one"))
        with mock.patch.object(push, "tools", mock.Mock(side_effect=ValueError("none"))):
            self.assertFalse(tries.can("one"))

    def test_other_plastic_is_refused(self):
        with mock.patch.object(tries, "is_pla", lambda project: False):
            self.assertIn("Only PLA", self.trying(400)["error"])

    def test_it_is_written_down_in_our_own_words(self):
        self.trying()
        key = next((parts.DATA / "tries").iterdir()).stem
        self.assertEqual(self.ask("POST", "/api/keep", dict(name="one", id=key, way="push", text="anything"))[0], 200)
        said = printos.history(self.one)[-1]
        self.assertEqual((said["kind"], said["run"]), ("strength", "run-0001"))
        self.assertIn("pushed at (10, 5, 5) as it lies on the plate. It gives way between 6.0 and 112.4 lb (27 and 500 N), between layers", said["text"])  # 27 / 4.448 = 6.07, rounded down
        self.part("two")
        for more in (dict(name="two"), dict(way="x"), dict(way=[]), dict(way={}), dict(id="0" * 64), dict(id="../../x"), dict(id=None)):
            self.assertEqual(self.ask("POST", "/api/keep", dict(name="one", id=key, way="push") | more)[0], 400, more)
        self.assertEqual(len(printos.history(self.one)), 1)


@unittest.skipUnless(shutil.which("node"), "needs Node")
class Sides(unittest.TestCase):
    def of(self, body, seed):
        code = "import(process.argv[1]).then(({ side }) => console.log(JSON.stringify([...side(new Float32Array(JSON.parse(process.argv[2])), +process.argv[3])].sort((a, b) => a - b))))"
        module = "data:text/javascript;base64," + base64.b64encode(TRY.read_bytes()).decode()
        ran = subprocess.run(["node", "-e", code, module, json.dumps([v for p in body for v in p]), str(seed)], capture_output=True, text=True, timeout=30)
        self.assertEqual(ran.returncode, 0, ran.stderr[-400:])
        return json.loads(ran.stdout)

    def test_a_flat_side_stops_at_its_edges(self):
        body = block(10, 20, 30)
        for seed in range(12):
            self.assertEqual(self.of(body, seed), [seed // 2 * 2, seed // 2 * 2 + 1])

    def test_a_round_side_goes_all_round_and_not_onto_the_ends(self):
        n, rim = 24, [(5 * math.cos(math.tau * k / 24), 5 * math.sin(math.tau * k / 24)) for k in range(24)]
        body = []
        for k in range(n):
            (a, b), (c, d) = rim[k], rim[(k + 1) % n]
            body += [(a, b, 0), (c, d, 0), (c, d, 8), (a, b, 0), (c, d, 8), (a, b, 8), (0, 0, 8), (a, b, 8), (c, d, 8), (0, 0, 0), (c, d, 0), (a, b, 0)]
        self.assertEqual(self.of(body, 4), [t for t in range(4 * n) if t % 4 < 2])
        self.assertEqual(self.of(body, 2), [t for t in range(4 * n) if t % 4 == 2])


if __name__ == "__main__":
    unittest.main()
