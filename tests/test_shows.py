"""Seeing a part move and seeing its weak spots: what is offered, and that the page puts things where the joint does."""
import base64
import json
import shutil
import subprocess
import unittest
from pathlib import Path

import test_app
from app import shows

MOVES = Path(__file__).resolve().parents[1] / "app/page/moves.js"


class Offered(test_app.Served):
    ask = test_app.Page.ask

    def has(self, folder, moving=True, strain=("push",), old=()):
        (folder / "motion.json").write_text('{"match": {}, "movements": []}')
        if moving:
            (folder / "moving.json").write_text('{"limit": 0.2}')
        for study in (*strain, *old):
            (folder / "strength" / study).mkdir(parents=True)
            (folder / "strength" / study / "result.json").write_text("{}")
        for study in strain:
            (folder / "strength" / study / "strain.json").write_text(json.dumps(dict(holds=len(study))))

    def test_only_what_the_newest_version_has(self):
        nothing = dict(moving=False, strain=[], again=[])
        self.assertEqual(shows.offered("one"), nothing)
        self.has(self.run_of(self.one, 1), strain=("push", "a pull"))
        self.assertEqual(shows.offered("one"), dict(moving=True, strain=["a pull", "push"], again=[]))
        self.assertEqual(self.ask("GET", "/api/parts")[1]["parts"][0]["shows"]["strain"], ["a pull", "push"])
        self.assertEqual(self.ask("GET", "/api/shows?name=one&run=run-0001"), (200, dict(limit=0.2)))
        self.assertEqual(self.ask("GET", "/api/shows?name=one&run=run-0001&study=a%20pull"), (200, dict(holds=6)))
        self.run_of(self.one, 2)
        self.assertEqual(shows.offered("one"), nothing)
        self.assertEqual(self.ask("GET", "/api/shows?name=one&run=run-0001")[0], 400)

    def test_older_tests_have_to_run_again(self):
        self.has(self.run_of(self.one, 1), moving=False, strain=(), old=("push",))
        self.assertEqual(shows.offered("one"), dict(moving=False, strain=[], again=["motion", "strength"]))
        for text in ('{"match": {"lid": null}}', "{", "3"):  # refused or unreadable: it never moved, so nothing to promise
            (self.one / "runs/run-0001/motion.json").write_text(text)
            self.assertEqual(shows.offered("one")["again"], ["strength"])

    def test_no_name_from_outside_leads_anywhere_else(self):
        folder = self.run_of(self.one, 1)
        self.has(folder)
        (folder / "strain.json").write_text('{"secret": 1}')
        for q in ("name=one&run=run-0001&study=..", "name=one&run=run-0001&study=../strength/push", "name=one&run=run-0001&study=gone", "name=one&run=../runs/run-0001",
                  "name=../one&run=run-0001", "name=gone&run=run-0001", "name=one", ""):
            self.assertEqual(self.ask("GET", f"/api/shows?{q}")[0], 400, q)
        self.assertEqual(self.ask("GET", "/api/shows?name=one&run=run-0001", X_Key="x")[0], 403)


@unittest.skipUnless(shutil.which("node"), "needs node")
class Placing(unittest.TestCase):
    def js(self, code):
        ran = subprocess.run(["node", "--input-type=module", "-e", f"const m = await import('data:text/javascript;base64,' + (await import('node:fs')).readFileSync({json.dumps(str(MOVES))}, 'base64')); console.log(JSON.stringify({code}))"],
                             capture_output=True, text=True, timeout=30)
        self.assertEqual(ran.returncode, 0, ran.stderr[-600:])
        return json.loads(ran.stdout)

    def at(self, motion, amount, point):
        m = self.js(f"m.placed({json.dumps(motion)}, {amount})")
        return [round(sum(m[c * 4 + r] * p for c, p in enumerate((*point, 1))), 6) + 0 for r in range(3)]

    def test_a_turn_a_slide_and_a_part_that_starts_elsewhere(self):
        as_drawn, quarter = [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0]], 1.5707963267948966
        # About the upright line through (10, 0): (12, 0, 5) is 2 to its right, and a quarter turn later 2 behind it.
        turn = dict(first=as_drawn, along=[0, 0, 1], point=[10, 0, 0], turn=quarter, slide=0)
        self.assertEqual(self.at(turn, 0, (12, 0, 5)), [12, 0, 5])
        self.assertEqual(self.at(turn, 1, (12, 0, 5)), [10, 2, 5])
        self.assertEqual(self.at(turn, 2, (12, 0, 5)), [8, 0, 5])
        self.assertEqual(self.at(turn | dict(slide=3), 1, (12, 0, 5)), [10, 2, 8])  # a screw
        self.assertEqual(self.at(turn | dict(turn=0, slide=1, along=[0, 1, 0]), 4, (1, 1, 1)), [1, 5, 1])
        # Drawn at (0, 0, 0) but starting 12 along X: only then the turn.
        self.assertEqual(self.at(turn | dict(first=[[1, 0, 0, 12], [0, 1, 0, 0], [0, 0, 1, 0]]), 1, (0, 0, 0)), [10, 2, 0])
        # First laid over from X to Y, then a quarter about Z at the origin: Y goes to -X.
        self.assertEqual(self.at(dict(first=[[0, -1, 0, 0], [1, 0, 0, 0], [0, 0, 1, 0]], along=[0, 0, 1], point=[0, 0, 0], turn=quarter, slide=0), 1, (1, 0, 0)), [-1, 0, 0])

    def test_one_plain_sentence(self):
        def said(*pairs, unit="deg"):
            full = [dict(parts=["lid", "box"], gap=0, at=0, shared=0, hits=[], close=[]) | p for p in pairs]
            return self.js(f"m.verdict({json.dumps(dict(unit=unit, pairs=full))}, 0.2)")
        clear, close = dict(gap=.3, at=179), dict(gap=.15, at=40, close=[[38, 42]])
        self.assertEqual(said(dict(gap=.5, at=3), clear), "Moves freely. Smallest gap 0.30 mm at 179 degrees.")
        self.assertEqual(said(clear, close), "Too close at 40 degrees: 0.15 mm between lid and box, 0.20 wanted.")
        self.assertEqual(said(dict(hits=[[120, 120.04]], close=[[119, 121]])), "Hits at 120 degrees: lid and box.")
        self.assertEqual(said(close, dict(hits=[[-14, 0]], close=[[-15, 0]]), unit="mm"),
                         "Hits from -14 to 0 mm: lid and box. Too close at 40 mm: 0.15 mm between lid and box, 0.20 wanted.")
        for holds, start in ((2.96, "Holds 2.9 times this load, aim for 3. It gives"), (3, "Holds 3.0 times this load. It gives"), (99, "Holds over 99 times this load. It"), (.97, "Breaks: it holds only 0.9 times this load. It")):
            self.assertTrue(self.js(f"m.strength({json.dumps(dict(holds=holds, where='between layers'))})").startswith(start), holds)


@unittest.skipUnless(shutil.which("node"), "needs Node")
class Ring(unittest.TestCase):
    def test_it_glides_between_known_spots_and_jumps_only_where_the_contact_does(self):
        # Known at 0, 10 and 20. From the first to the second it moves 4 mm along X, to the third 50 mm.
        code = """import(process.argv[1]).then(({ followed }) => console.log(JSON.stringify([-1, 0, 2.5, 10, 14, 16, 20, 99].map((v) => followed([[0, 0, 5, 1], [10, 4, 5, 1], [20, 54, 5, 1]], v)[0]))))"""
        module = "data:text/javascript;base64," + base64.b64encode((Path(__file__).parents[1] / "app/page/moves.js").read_bytes()).decode()
        said = subprocess.run(["node", "-e", code, module], capture_output=True, text=True, timeout=30)
        self.assertEqual(said.stdout.strip(), "[0,0,1,4,4,54,54,54]", said.stderr[-500:])


if __name__ == "__main__":
    unittest.main()
