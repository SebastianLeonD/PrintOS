"""What takes the time in a print. Expected values worked out by hand."""
import http.client
import json
import math
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

import test_app
from app import times
from app.__main__ import PAGE

JERK = (9, 9, 3, 3)
RIGHT, UP, LEFT = (1, 0, 0, 0), (0, 1, 0, 0), (-1, 0, 0, 0)
HEAD = "; model printing time: 1m 40s; total estimated time: 7m 0s\n"  # so the start takes 320 s and the lines share 100 s
# There and back over the same 100 mm at the same speed: the same time each.
BOTH = HEAD + "G1 X50 Y50 F600\n; Z_HEIGHT: 0.2\n; FEATURE: Outer wall\nM204 S500\nG1 X150 Y50 E3 F3000\nG1 X50 Y50\n"


class Times(unittest.TestCase):
    def shares(self, gcode):
        return {k: round(v, 3) for k, v in times.read(gcode).items()}

    def test_a_line_from_standstill_to_standstill(self):
        # 100 mm at 50 mm/s is 2 s, and speeding up and braking at 500 mm/s2 each lose half of 50 / 500 s.
        self.assertAlmostEqual(times.seconds([(100, 50, 500, RIGHT, RIGHT)], JERK)[0], 2.1)
        # 1 mm at 400 mm/s2 only gets to 20 mm/s: 0.05 s up and 0.05 s down, whatever speed was asked for.
        self.assertAlmostEqual(times.seconds([(1, 100, 400, RIGHT, RIGHT)], JERK)[0], 0.1)

    def test_a_line_in_two_pieces_takes_as_long_as_in_one(self):
        found = times.seconds([(50, 50, 500, RIGHT, RIGHT)] * 2, JERK)
        self.assertAlmostEqual(found[0], 1.05)
        self.assertAlmostEqual(sum(found), 2.1)

    def test_a_curve_of_short_pieces_speeds_up_and_brakes_over_all_of_them(self):
        # 10 mm at 400 mm/s2 never gets to 100 mm/s: 5 mm up takes sqrt(2 x 5 / 400) = 0.158114 s, and as long down.
        found = times.seconds([(1, 100, 400, RIGHT, RIGHT)] * 10, JERK)
        self.assertAlmostEqual(sum(found), 0.316228, places=6)
        self.assertAlmostEqual(found[0], math.sqrt(2 / 400))  # the first millimetre, from standstill
        self.assertAlmostEqual(found[0], found[9])

    def test_it_slows_down_for_a_corner(self):
        # Round a square corner at 9 mm/s: 0.1 s up over 2.5 mm, 0.082 s down over (2500 - 81) / 1000 mm, the rest at 50 mm/s.
        one = 0.1 + 0.082 + (100 - 2.5 - 2.419) / 50
        self.assertAlmostEqual(sum(times.seconds([(100, 50, 500, RIGHT, RIGHT), (100, 50, 500, UP, UP)], JERK)), 2 * one)
        # Straight back: each axis jumps by twice its speed, so half of that.
        back = 0.1 + 45.5 / 500 + (100 - 2.5 - (2500 - 4.5 ** 2) / 1000) / 50
        self.assertAlmostEqual(sum(times.seconds([(100, 50, 500, RIGHT, RIGHT), (100, 50, 500, LEFT, LEFT)], JERK)), 2 * back)

    def test_arcs(self):
        for g, end, length, begins, ends in ((3, (-10, 10, 0), math.pi * 5, UP, LEFT), (2, (-10, 10, 0), math.pi * 15, (0, -1, 0, 0), RIGHT),
                                             (3, (0, 0, 0), math.pi * 20, UP, UP)):
            found = times.move((0, 0, 0), end, dict(G=g, I=-10, J=0, E=1))  # around -10, 0 from 0, 0
            self.assertAlmostEqual(found[0], length)
            for a, b in zip(found[1] + found[2], begins + ends):
                self.assertAlmostEqual(a, b)

        found = times.move((5, 5, 0), (15, 15, 0), dict(G=3, I=0, J=10))  # around 5, 15: a quarter, off to the right and up at the end
        self.assertAlmostEqual(found[0], math.pi * 5)
        for a, b in zip(found[1] + found[2], RIGHT + UP):
            self.assertAlmostEqual(a, b)

    def test_the_filament_can_be_what_holds_a_line_back(self):
        self.assertEqual(times.move((0, 0, 0), (10, 0, 0), dict(G=1, E=5))[3], (1, 0, 0, 0.5))
        # 100 mm there with as much filament, which gets 10 mm/s and 100 mm/s2: 10.1 s. Back without: 2 s and 50 / 1000.
        found = times.read(HEAD + "; machine_max_speed_e = 10,10\n; machine_max_acceleration_e = 100,100\n; machine_max_jerk_x = 0.0001,1\n"
                           "; Z_HEIGHT: 0.2\n; FEATURE: Outer wall\nM204 S1000\nG1 X100 E100 F3000\nG1 X0\n")
        self.assertAlmostEqual(found["outer"] / found["move"], 10.1 / 2.05, places=3)

    def test_the_slicers_total_is_shared_out(self):
        self.assertEqual(self.shares(BOTH), dict(start=320, outer=50, move=50))
        self.assertEqual(self.shares(BOTH.replace("1m 40s", "1d 1h 0m 0s").replace("7m 0s", "1d 2h 0m 0s")), dict(start=3600, outer=45000, move=45000))

    def test_only_the_print_itself_counts(self):
        before = BOTH.replace("; Z_HEIGHT", "G1 X0 Y0\nG4 S50\nG1 X50 Y50\n; Z_HEIGHT", 1)
        self.assertEqual(self.shares(before), dict(start=320, outer=50, move=50))
        self.assertEqual(self.shares(BOTH + "; MACHINE_END_GCODE_START\nG1 X0 Y0 F60\nM400 S50\n"), dict(start=320, outer=50, move=50))

    def test_waiting_and_the_time_lapse(self):
        # Two lines of 1.9905 s or so and as much waiting: the lines get half of the 100 s.
        both = 2 * (0.1 + 45.5 / 500 + (100 - 2.5 - 2.47975) / 50)
        found = self.shares(BOTH.replace("; FEATURE", f"; SKIPTYPE: timelapse\nM400 P{round(both * 1000)}\n; SKIPPABLE_END\n; FEATURE"))
        for sort, seconds in dict(start=320, outer=25, move=25, film=50).items():
            self.assertAlmostEqual(found[sort], seconds, delta=0.02)

    def test_sorts(self):
        for feature, sort in {"Outer wall": "outer", "Overhang wall": "outer", "Inner wall": "inner", "Floating vertical shell": "inner", "Sparse infill": "fill", "Gap infill": "fill",
                              "Internal solid infill": "fill", "Top surface": "face", "Bottom surface": "face", "Bridge": "bridge", "Internal Bridge": "bridge", "Support": "support",
                              "Support interface": "support", "Support transition": "support", "Brim": "brim", "Skirt": "brim", "Prime tower": "brim"}.items():
            self.assertEqual(times.sort_of(feature), sort, feature)

    def test_pulling_filament_back_is_not_laying_it(self):
        found = self.shares(HEAD + "; Z_HEIGHT: 0.2\n; FEATURE: Outer wall\nG1 E-.8 F1800\nG1 E.8 F1800\n")
        self.assertEqual(found, dict(start=320, move=100))

    def test_what_it_can_not_read(self):
        for text in ("", BOTH.replace("model printing", "x"), HEAD, HEAD + "; Z_HEIGHT: 0.2\n", BOTH + "M82\n"):
            with self.assertRaises(ValueError):
                times.read(text)


class Asked(test_app.Served):
    def get(self, query, **headers):
        c = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=30)
        self.addCleanup(c.close)
        c.request("GET", f"/api/times?{query}", headers={"X-Key": self.app.key} | headers)
        r = c.getresponse()
        return r.status, r.read()

    def test_the_server_answers_for_a_version_and_refuses_the_rest(self):
        with ZipFile(self.run_of(self.one, 1) / "slice.3mf", "w") as z:
            z.writestr("Metadata/plate_1.gcode", BOTH)
        self.run_of(self.one, 2)
        (self.run_of(self.one, 3) / "slice.3mf").write_bytes(b"no zip")
        code, said = self.get("name=one&run=run-0001")
        self.assertEqual(code, 200)
        self.assertEqual({k: round(v) for k, v in json.loads(said).items()}, dict(start=320, outer=50, move=50))
        for query in ("name=one&run=run-0002", "name=one&run=run-0003", "name=one&run=run-0009", "name=one&run=../runs/run-0001", "name=../one&run=run-0001", "name=one", ""):
            self.assertEqual(self.get(query)[0], 400, query)
        self.assertEqual(self.get("name=one&run=run-0001", **{"X-Key": "x"})[0], 403)


@unittest.skipUnless(shutil.which("node"), "needs Node")
class OnThePage(unittest.TestCase):
    def test_what_is_shown_and_what_is_said(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "times.mjs").write_text((PAGE / "times.js").read_text().replace("'/print.js'", "'./print.mjs'"))
            Path(d, "print.mjs").write_text("export const COLOURS = [['Walls', 'w'], ['Filling', 'f'], ['Top', 't'], ['Bridges', 'b'], ['Supports', 's'], ['Brim', 'r']];")
            Path(d, "try.mjs").write_text("""
import assert from 'node:assert/strict'; import { rows, tip } from './times.mjs';
assert.deepEqual(rows({ start: 30, support: 600, outer: 341, bridge: 29, later: 0 }), [ // of 1000 s: 3 % is shown, 2.9 % is not
  { name: 'Supports', colour: 's', minutes: 10, share: .6 }, { name: 'Outer walls', colour: 'w', minutes: 341 / 60, share: .341 }, { name: 'Warming up and measuring', colour: 'var(--line)', minutes: .5, share: .03 }]);
assert.match(tip({ support: 25, start: 40, outer: 35 }), /^Supports/); assert.equal(tip({ support: 24, outer: 76 }), '');
assert.match(tip({ start: 30, outer: 70 }), /^Warming/); assert.match(tip({ fill: 35, outer: 65 }), /^Filling/); assert.match(tip({ film: 10, outer: 90 }), /time-lapse/);
assert.equal(tip({ start: 29, fill: 34, film: 9, outer: 28 }), '');
""")
            done = subprocess.run(["node", Path(d, "try.mjs")], capture_output=True, text=True, timeout=30)
            self.assertEqual(done.returncode, 0, done.stderr)


if __name__ == "__main__":
    unittest.main()
