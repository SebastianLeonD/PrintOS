"""Pointing at a part: what a place is and how far it is to the next, on shapes whose sizes are known."""
import base64
import json
import math
import shutil
import subprocess
import unittest
from pathlib import Path

from test_tries import block

PAGE = Path(__file__).resolve().parents[1] / "app/page"
# Taps the middle of each triangle in turn, through the real tool, and says what its panel shows. Two taps make a distance, so each one is also tapped alone.
CODE = """Promise.all(process.argv.slice(1, 3).map((m) => import(m))).then(async ([{ side, laid }, { Look }]) => {
  const bodies = JSON.parse((await import('node:fs')).readFileSync(0, 'utf8')).map((b) => ({ points: new Float32Array(b.points), at: b.at })), told = [];
  globalThis.document = { createElement: () => ({ getContext: () => new Proxy({}, { get: () => () => {}, set: () => true }), toBlob: (f) => f('picture') }) };
  const el = (tag, cls, text, ...more) => ({ tag, cls, text, more }), button = (cls, text, act) => ({ cls, text, act }); let hit = null, order = [];
  const view = { near: () => hit, draw: () => me.framed({ width: 100, clientWidth: 100, height: 100 }, [1, 1]), inset: { bottom: 0, more: 0 } };
  const start = Look({ view, el, button, side, laid, redraw: () => {}, leave: async () => { order.push('left'); }, tell: (...a) => { order.push('told'); told.push(a); } });
  let me; const middle = (b, n) => [0, 1, 2].map((a) => (bodies[b].points[n * 9 + a] + bodies[b].points[n * 9 + 3 + a] + bodies[b].points[n * 9 + 6 + a]) / 3), out = [];
  const tap = ([b, n]) => { hit = { body: { id: `point part ${b}` }, n, point: middle(b, n) }; me.tap(0, 0); }, title = () => me.build()[0].more[0].text;
  for (const pair of JSON.parse(process.argv[3])) { me = start({ name: 'one', run: 'run-0003', models: bodies.map((_, i) => `m${i}.stl`) }, 'point'); me.scene({ bodies, mid: [128, 128] }); tap(pair[0]); const first = title(); tap(pair[1]); out.push([first, title()]); }
  await me.build()[2].more[0].act(); console.log(JSON.stringify([out, told, order])); });"""


def tube(r, long, at, inward, n=32):
    """The wall of a round hole (seen from inside it) or of a pin, along Z."""
    rim, out = [(at[0] + r * math.cos(math.tau * k / n), at[1] + r * math.sin(math.tau * k / n)) for k in range(n)], []
    for k in range(n):
        (a, b), (c, d) = rim[k], rim[(k + 1) % n]
        for t in (((a, b, 0), (c, d, 0), (c, d, long)), ((a, b, 0), (c, d, long), (a, b, long))):
            out += t[::-1] if inward else t
    return out


@unittest.skipUnless(shutil.which("node"), "needs Node")
class Pointing(unittest.TestCase):
    def tapped(self, pairs, *bodies, at=((0, 0, 0), (0, 0, 0))):
        """pairs of places, each (model, triangle): what the first is, and what is said of the two."""
        modules = ["data:text/javascript;base64," + base64.b64encode((PAGE / f).read_bytes()).decode() for f in ("try.js", "look.js")]
        given = json.dumps([dict(points=[v for p in b for v in p], at=o) for b, o in zip(bodies, at)])
        ran = subprocess.run(["node", "-e", CODE, *modules, json.dumps(pairs)], input=given, capture_output=True, text=True, timeout=30)
        self.assertEqual(ran.returncode, 0, ran.stderr[-600:])
        return json.loads(ran.stdout)

    def what(self, body, n):
        return self.tapped([[[0, n], [0, n]]], body)[0][0][0]

    def far(self, body, a, b):
        return self.tapped([[[0, a], [0, b]]], body)[0][0][1]

    def test_the_sides_of_a_block(self):
        # Two triangles for each side of 80 x 12 x 6: x=0, x=80, y=0, y=12, z=0, z=6
        body = block(80, 12, 6)
        self.assertEqual([self.what(body, n) for n in (0, 4, 8)], ["A flat side, 12 x 6 mm", "A flat side, 80 x 6 mm", "A flat side, 80 x 12 mm"])
        for a, b, said in ((0, 3, "80 mm (3.15 in)"), (4, 7, "12 mm (0.472 in)"), (9, 10, "6 mm (0.236 in)")):  # not opposite each other: the distance between the sides all the same
            self.assertEqual(self.far(body, a, b), f"{said} between these two sides")
        self.assertRegex(self.far(body, 0, 4), "^About .* where you tapped$")  # sides that meet have no distance

    def test_a_turned_side_keeps_its_size(self):
        c, s = math.cos(.5), math.sin(.5)
        body = [(c * x - s * y, s * x + c * y, z) for x, y, z in block(80, 12, 6)]
        self.assertEqual((self.what(body, 8), self.far(body, 4, 7)), ("A flat side, 80 x 12 mm", "12 mm (0.472 in) between these two sides"))

    def test_holes_and_pins(self):
        # A 5 mm hole at (10, 10), another 30 along X and 40 along Y further: 50 apart. A 12 mm pin round the first one. A side at x = 100: 90 from the first hole.
        wall = tube(2.5, 8, (10, 10), True)
        body, n = wall + tube(2.5, 8, (40, 50), True) + tube(6, 8, (10, 10), False) + block(5, 5, 5, (100, 0, 0)), len(wall) // 3
        self.assertEqual([self.what(body, i) for i in (0, n, 2 * n)], ["A round hole, 5 mm (0.197 in) across"] * 2 + ["A round side, 12 mm (0.472 in) across"])
        self.assertEqual([self.far(body, 0, i) for i in (n, 2 * n, 3 * n)], ["50 mm (1.97 in) from centre to centre", "They have the same centre", "90 mm (3.54 in) from the centre to that side"])

    def test_what_leans_has_no_exact_distance(self):
        def leaning(body, degrees):
            c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
            return [(c * x + s * z, y, c * z - s * x) for x, y, z in body]
        hole = tube(2.5, 8, (10, 10), True)
        for other in (leaning(tube(2.5, 8, (40, 10), True), 2), leaning(block(5, 5, 5, (100, 0, 0)), 1)):
            self.assertRegex(self.far(hole + other, 0, len(hole) // 3), "^About")
        self.assertRegex(self.far(block(40, 40, 6) + leaning(block(40, 40, 1, (0, 0, 20)), 1.5), 8, 12 + 10), "^About")

    def test_only_what_is_round_is_called_round(self):
        quarter = tube(4, 10, (0, 0), False)[:3 * 2 * 8]
        self.assertEqual(self.what(quarter, 6), "A rounded outside edge, radius 4 mm")
        self.assertEqual(self.what(tube(4, 10, (0, 0), True)[:3 * 2 * 8], 6), "A rounded inside edge, radius 4 mm")
        cone = [q for k in range(32) for q in ((8 * math.cos(math.tau * k / 32), 8 * math.sin(math.tau * k / 32), 0), (8 * math.cos(math.tau * (k + 1) / 32), 8 * math.sin(math.tau * (k + 1) / 32), 0), (0, 0, 9))]
        oval = [(x * 1.015, y, z) for x, y, z in tube(50, 8, (0, 0), True, 64)]
        self.assertEqual([self.what(cone, 3), self.what(oval, 3)], ["A curved side"] * 2)

    def test_two_flats_with_a_bend_are_flat(self):
        def strip(a, b):  # 10 mm wide along Y
            (x, z), (u, w) = a, b
            return [(x, 0, z), (u, 0, w), (u, 10, w), (x, 0, z), (u, 10, w), (x, 10, z)]
        c, s = math.cos(math.radians(20)), math.sin(math.radians(20))
        body = strip((0, 0), (40, 0)) + strip((40, 0), (40 + 40 * c, 40 * s))
        self.assertEqual([self.what(body, 0), self.what(body, 3)], ["A flat side, 40 x 10 mm"] * 2)

    def test_the_round_end_of_a_pin_has_its_own_size(self):
        n = 24
        rim = [(35 + 10 * math.cos(math.tau * k / n), 10 * math.sin(math.tau * k / n) - 20, 0) for k in range(n)]
        self.assertEqual(self.what([q for k in range(1, n - 1) for q in (rim[0], rim[k], rim[k + 1])], 5), "A round flat side, 20 mm (0.787 in) across")
        self.assertEqual(self.what(block(20, 20, 5), 8), "A flat side, 20 x 20 mm")

    def test_two_models_only_lie_side_by_side(self):
        self.assertIn("no distance", self.tapped([[[0, 2], [1, 0]]], block(9, 9, 9), block(9, 9, 9), at=((0, 0, 0), (17, 0, 0)))[0][0][1])

    def test_what_the_chat_gets(self):
        _, told, order = self.tapped([[[0, 8], [1, 10]]], block(9, 9, 9), block(20, 20, 6))
        # The middle of the first triangle on the side at z = 6: corners (0, 0), (20, 0) or (0, 20), and (20, 20)
        self.assertRegex(told[0][1], r"^This place on version 3, model m1.stl: a flat side, 20 x 20 mm, at x [\d.]+, y [\d.]+, z 6.0 mm as it lies on the plate.\n$")
        self.assertEqual((told[0][0], told[0][2], order), ("one", "picture", ["left", "told"]))

    def test_looking_inside_cuts_at_the_depth_it_says(self):
        # 80 x 12 x 6 on the plate from (100, 50). A quarter in: from the front at y = 53, the side at x = 120, the top at z = 4.5. What lies beyond the plane goes.
        code = """import(process.argv[1]).then(async ({ Look }) => { const el = (tag, cls, text, ...more) => ({ tag, more, setAttribute() {} }), button = (cls, text, act) => ({ text, act, setAttribute() {} });
          const box = (p) => ({ lo: [0, 0, 0], hi: [80, 12, 6] }), start = Look({ view: { draw() {} }, box, el, button, redraw() {}, leave() {} }), me = start({ name: 'one', run: 'run-0001' }, 'inside'), out = [];
          const [body] = me.scene({ bodies: [{ points: [], at: [-40, -6, 0] }], mid: [140, 56] });
          for (const i of [0, 1, 2]) { me.build()[2].more[i].act(); const [, row] = me.build(), [track, depth] = row.more, slide = track.more[0]; await null; slide.value = .25; slide.oninput(); out.push([depth.textContent, body.knife().map((v) => v + 0)]); }
          console.log(JSON.stringify(out)); });"""
        ran = subprocess.run(["node", "-e", code, "data:text/javascript;base64," + base64.b64encode((PAGE / "look.js").read_bytes()).decode()], capture_output=True, text=True, timeout=30)
        self.assertEqual(ran.returncode, 0, ran.stderr[-600:])
        self.assertEqual(json.loads(ran.stdout), [["3 mm", [0, -1, 0, -53]], ["20 mm", [-1, 0, 0, -120]], ["1.5 mm", [0, 0, 1, 4.5]]])

    def test_a_very_fine_round_side(self):
        self.assertEqual(self.what(tube(20, 8, (0, 0), False, 2000), 3), "A round side, 40 mm (1.57 in) across")


if __name__ == "__main__":
    unittest.main()
