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
CODE = """Promise.all(process.argv.slice(1, 3).map((m) => import(m))).then(([{ side }, { known, apart }]) => {
  const p = new Float32Array(JSON.parse(process.argv[3])), all = JSON.parse(process.argv[4]).map((n) => ({ ...known(p, side(p, n)), point: [0, 1, 2].map((a) => (p[n * 9 + a] + p[n * 9 + 3 + a] + p[n * 9 + 6 + a]) / 3) }));
  console.log(JSON.stringify([all.map((f) => f.text), all.slice(1).map((f, i) => apart(all[i], f))])); });"""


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
    def at(self, body, *places):
        modules = ["data:text/javascript;base64," + base64.b64encode((PAGE / f).read_bytes()).decode() for f in ("try.js", "look.js")]
        ran = subprocess.run(["node", "-e", CODE, *modules, json.dumps([v for p in body for v in p]), json.dumps(places)], capture_output=True, text=True, timeout=30)
        self.assertEqual(ran.returncode, 0, ran.stderr[-400:])
        return json.loads(ran.stdout)

    def test_the_sides_of_a_block(self):
        # Two triangles for each side of 80 x 12 x 6: x=0, x=80, y=0, y=12, z=0, z=6
        said, far = self.at(block(80, 12, 6), 0, 2, 4, 6, 8, 10)
        self.assertEqual(said, ["A flat side, 12 x 6 mm"] * 2 + ["A flat side, 80 x 6 mm"] * 2 + ["A flat side, 80 x 12 mm"] * 2)
        self.assertEqual([far[0], far[2], far[4]], [f"{t} between these two sides" for t in ("80 mm (3.15 in)", "12 mm (0.472 in)", "6 mm (0.236 in)")])
        self.assertIn("where you tapped", far[1])  # sides that meet have no distance

    def test_a_turned_side_keeps_its_size(self):
        c, s = math.cos(.5), math.sin(.5)
        self.assertEqual(self.at([(c * x - s * y, s * x + c * y, z) for x, y, z in block(80, 12, 6)], 8)[0], ["A flat side, 80 x 12 mm"])

    def test_holes_and_pins(self):
        # A 5 mm hole at (10, 10), another 30 along X and 40 along Y further: 50 apart. A 12 mm pin round the first one. A side at x = 100: 90 from the first hole.
        wall = tube(2.5, 8, (10, 10), True)
        body = wall + tube(2.5, 8, (40, 50), True) + tube(6, 8, (10, 10), False) + block(5, 5, 5, (100, 0, 0))
        n = len(wall) // 3
        said, far = self.at(body, n, 0, 2 * n, 0, 3 * n)
        self.assertEqual(said, ["A round hole, 5 mm (0.197 in) across"] * 2 + ["A round side, 12 mm (0.472 in) across", "A round hole, 5 mm (0.197 in) across", "A flat side, 5 x 5 mm"])
        self.assertEqual(far, ["50 mm (1.97 in) from centre to centre", "They have the same centre", "They have the same centre", "90 mm (3.54 in) from the centre to that side"])

    def test_a_quarter_round_is_an_edge_and_a_cone_is_neither(self):
        quarter = tube(4, 10, (0, 0), False)[:3 * 2 * 8]
        self.assertEqual(self.at(quarter, 6)[0], ["A rounded outside edge, radius 4 mm"])
        self.assertEqual(self.at(tube(4, 10, (0, 0), True)[:3 * 2 * 8], 6)[0], ["A rounded inside edge, radius 4 mm"])
        cone = [q for k in range(32) for q in ((8 * math.cos(math.tau * k / 32), 8 * math.sin(math.tau * k / 32), 0), (8 * math.cos(math.tau * (k + 1) / 32), 8 * math.sin(math.tau * (k + 1) / 32), 0), (0, 0, 9))]
        self.assertEqual(self.at(cone, 3)[0], ["A curved side"])


if __name__ == "__main__":
    unittest.main()
