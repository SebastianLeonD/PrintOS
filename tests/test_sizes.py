"""Changing a design by hand. The rules: only the numbers asked for change, a copy is kept first, and any doubt means nothing is written."""
import json
from unittest import mock

import test_app
from app import parts, sizes
from core import __main__ as printos

SCRIPT = '''"""A block"""
from math import pi
WALL = 2.4  # side wall
R, AXIS, LONG = 4.0, 3.6, 24.0   # hinge: barrel radius, axis height, length
GAPS = [0.1, 0.2]
LOW = -10.5
COUNT = 3
UNUSED = 5
HALF = WALL / 2
TWICE = 1
TWICE = 2
ON = True
ONE = TWO = 6
NAME = "x"
def draw():
    WALL2 = 9
    return WALL + R + AXIS + LONG + GAPS[0] + LOW + HALF + TWICE + ON + ONE + TWO + sum(range(COUNT))
open("a.stl", "w").write("solid")
'''


REAL = parts.slice_again


class Hand(test_app.Served):
    ask = test_app.Page.ask

    def setUp(self):
        super().setUp()
        self.script = self.one / "inputs/make.py"
        self.script.write_bytes(SCRIPT.encode())
        patch = mock.patch.object(parts, "slice_again", self.sliced)
        patch.start()
        self.addCleanup(patch.stop)
        self.why = []

    def sliced(self, name, why, done, first=None):
        first()
        self.why.append(why)

    def hand(self):
        return next(p for p in self.ask("GET", "/api/parts")[1]["parts"] if p["name"] == "one").get("hand")

    def press(self, **body):
        return self.ask("POST", "/api/change", dict(name="one", seen=self.hand()["seen"]) | body)

    def refused(self, says, **body):
        before = {p: p.read_bytes() for p in self.one.rglob("*") if p.is_file()}
        code, said = self.press(**body)
        self.assertEqual(code, 400, body)
        self.assertIn(says, said["error"])
        self.assertEqual({p: p.read_bytes() for p in self.one.rglob("*") if p.is_file()} | {self.one / ".log.lock": b""}, before | {self.one / ".log.lock": b""})
        self.assertEqual(self.why, [])

    def config(self, **more):
        printos.save(self.one / "project.json", printos.read(self.one / "project.json") | more)

    def test_which_numbers_are_listed(self):
        found = {f["id"][8:]: (f["label"], f["value"], f["unit"]) for f in self.hand()["fields"]}
        self.assertEqual(found, {"WALL": ("Wall", 2.4, "mm"), "R": ("Barrel radius", 4.0, "mm"), "AXIS": ("Axis", 3.6, "mm"), "LONG": ("Long", 24.0, "mm"),
                                 "GAPS:0": ("Gaps 1", 0.1, "mm"), "GAPS:1": ("Gaps 2", 0.2, "mm"), "LOW": ("Low", -10.5, "mm"), "COUNT": ("Count", 3, "")})

    def test_the_sizes_asked_for_come_first_and_six_at_most(self):
        self.config(sizes=[dict(what="axis height", mm=3.6, along="Z")])
        self.assertEqual([f["id"] for f in self.hand()["fields"] if f["first"]], ["make.py:AXIS"])
        self.config(sizes=[])
        self.assertEqual(sum(f["first"] for f in self.hand()["fields"]), 6)

    def test_a_change_cut_off_halfway_is_put_back_at_the_next_start(self):
        self.config(sizes=[])
        (self.one / "inputs/b.py").write_text("OLD = 1\n")
        old = {p.name: p.read_bytes() for p in (self.one / "inputs").iterdir()}
        config = (self.one / "project.json").read_bytes()
        new, real, count = {"make.py": b"NEW = 1\n", "b.py": b"NEW = 2\n", "c.py": b"NEW = 3\n"}, sizes.place, []

        def cut(path, data):  # as when the app is ended: the tidying up fails as well
            if path.parent == self.one / "inputs":
                count.append(path)
                if len(count) >= 2:
                    raise Ended
            real(path, data)

        class Ended(BaseException):
            pass

        def crash():
            count.clear()
            with mock.patch.object(sizes, "place", cut), self.assertRaises(Ended):
                sizes.change(self.one, sizes.state(self.one), new, printos.read(self.one / "project.json"), "x")
        crash()
        self.assertNotEqual({p.name: p.read_bytes() for p in (self.one / "inputs").iterdir() if p.suffix == ".py"}, old)
        sizes.mend("one")
        self.assertEqual({p.name: p.read_bytes() for p in (self.one / "inputs").iterdir() if p.suffix == ".py"}, old)
        self.assertEqual((self.one / "project.json").read_bytes(), config)
        self.assertIn("cut off halfway", printos.history(self.one)[-1]["text"])
        crash()
        (self.one / "inputs/b.py").write_text("MINE = 9\n")  # someone went on with it before the app came back
        sizes.mend("one")
        self.assertEqual((self.one / "inputs/b.py").read_text(), "MINE = 9\n")
        sizes.mend("one")  # said once
        self.assertEqual(sum("cut off" in e["text"] for e in printos.history(self.one)), 2)

    def test_nothing_goes_below_zero_unasked(self):
        self.script.write_text("SHIFT = 0\nprint(SHIFT)\n")
        self.refused("it is 0 now", do="sizes", sizes={"make.py:SHIFT": "-5"})

    def test_a_refused_change_leaves_no_trace_of_a_slice(self):
        with mock.patch.object(parts, "jobs", {}):
            with self.assertRaises(ValueError):
                REAL(self.one.name, "x", print, mock.Mock(side_effect=ValueError))
            self.assertEqual(parts.jobs, {})

    def test_only_the_numbers_change(self):
        self.script.chmod(0o755)
        self.assertEqual(self.press(do="sizes", sizes={"make.py:WALL": "3", "make.py:AXIS": "3,75", "make.py:GAPS:1": "0.25", "make.py:LOW": "-9", "make.py:COUNT": "12"})[0], 200)
        want = SCRIPT.replace("WALL = 2.4", "WALL = 3.0").replace("4.0, 3.6,", "4.0, 3.75,").replace("0.1, 0.2", "0.1, 0.25").replace("-10.5", "-9.0").replace("COUNT = 3", "COUNT = 12")
        self.assertEqual(self.script.read_text(), want)
        self.assertEqual(self.script.stat().st_mode & 0o777, 0o755)
        self.assertEqual(self.why, ["Wall 2.4 to 3, Axis 3.6 to 3.75, Gaps 2 0.2 to 0.25, Low -10.5 to -9, Count 3 to 12"])
        kept = [p.read_text() for p in self.one.glob("replaced/* inputs/inputs/make.py")]
        self.assertEqual(kept, [SCRIPT])

    def test_odd_layouts_keep_every_other_byte(self):
        for text, name, new, want in (
                ("é, Ω = 'ü', 2.5; WALL = 1.5 # ü\r\nx = WALL\r\n", "WALL", 2.0, "é, Ω = 'ü', 2.5; WALL = 2.0 # ü\r\nx = WALL\r\n"),
                ("A = 'é\u2028\f'\nWÄLL, B = (\n  1_0.5,  # é\n  - 3)\n", "B", -4, "A = 'é\u2028\f'\nWÄLL, B = (\n  1_0.5,  # é\n  - 4)\n"),
                ("WALL: float = 1e1", "WALL", 0.0001, "WALL: float = 0.0001"),
                ("WALL = 2\rB = 1", "B", 2.5, "WALL = 2\rB = 2.5")):
            self.assertEqual(sizes.rewritten(text.encode(), {(name, None): new}).decode(), want)

    def test_silly_numbers_are_refused_with_help(self):
        for field, value, says in (("WALL", "thick", "plain number"), ("WALL", "", "plain number"), ("WALL", "nan", "plain number"), ("WALL", "1e2", "plain number"), ("WALL", "2; import os", "plain number"),
                                   ("WALL", "0", "above zero"), ("WALL", "-2", "above zero"), ("LOW", "3", "below zero"), ("WALL", "24", "ten times"), ("COUNT", "2.5", "whole number"),
                                   ("WALL", "2.40", "No size was changed"), ("HALF", "2", "meanwhile"), ("NOPE", "2", "meanwhile")):
            self.refused(says, do="sizes", sizes={f"make.py:{field}": value})
        self.refused("meanwhile", do="sizes", sizes={"../x.py:WALL": "3"})
        self.refused("No size", do="sizes", sizes={})

    def test_what_was_asked_for_changes_only_when_agreed(self):
        self.config(sizes=[dict(what="side wall", mm=2.4, along="X"), dict(what="height", mm=2.4, along="Z")])
        field = next(f for f in self.hand()["fields"] if f["id"] == "make.py:WALL")
        self.assertEqual([(a["what"], a["near"]) for a in field["asked"]], [("side wall", True), ("height", False)])
        for wrong in ([["make.py:WALL", 2]], [["make.py:R", 0]], [0], "x", [["make.py:WALL", True]]):
            self.refused("meanwhile", do="sizes", sizes={"make.py:WALL": "3"}, asked=wrong)
        self.assertEqual(self.press(do="sizes", sizes={"make.py:WALL": "3"}, asked=[["make.py:WALL", 0]])[0], 200)
        self.assertEqual([s["mm"] for s in printos.load(self.one)["sizes"]], [3.0, 2.4])

    def test_two_sizes_can_not_both_set_what_was_asked_for(self):
        self.script.write_text("A = 2.0\nB = 2.0\nx = A + B\n")
        self.config(sizes=[dict(what="top", mm=2, along="Z")])
        both = [["make.py:A", 0], ["make.py:B", 0]]
        self.refused("one of them only", do="sizes", sizes={"make.py:A": "3", "make.py:B": "4"}, asked=both)
        self.assertEqual(self.press(do="sizes", sizes={"make.py:A": "3", "make.py:B": "3"}, asked=both)[0], 200)

    def test_nothing_can_be_agreed_to_unasked(self):
        self.refused("no size to agree to", do="asked")
        self.config(sizes=[dict(what="inside", mm=76, along="X")])  # a failure that did not come from a change by hand
        self.version(1, "x", state="failed", problems=["The model is not the size that was asked for, so nothing was sliced.\ninside: asked 76 mm, measured 74.80 mm along X (gap)"])
        self.refused("no size to agree to", do="asked")

    def test_a_comment_that_does_not_name_each_number_belongs_to_all(self):
        self.script.write_text("AB, CD, EF = 1, 2, 3  # thin, but strong\nG, H = 4, 5  # tall, wide\nx = AB + CD + EF + G + H\n")
        self.assertEqual([(f["label"], f["hint"]) for f in self.hand()["fields"]], [("Ab", "thin, but strong"), ("Cd", "thin, but strong"), ("Ef", "thin, but strong"), ("G", "tall, wide"), ("H", "tall, wide")])

    def test_a_design_that_changed_is_never_written_over(self):
        for name in ("inputs/make.py", "inputs/other.txt", "project.json"):
            seen = self.hand()["seen"]
            path = self.one / name
            path.write_text((path.read_text() if path.exists() else "") + "\n")
            self.refused("meanwhile", do="sizes", sizes={"make.py:WALL": "3"}, seen=seen)
        real, project = sizes.place, self.one

        def slow(path, data):  # an editor saves while the copy is being made
            real(path, data)
            if path.name == "project.json" and "replaced" in str(path):
                self.script.write_text("WALL = 7\n")
        with mock.patch.object(sizes, "place", slow):
            self.assertEqual(self.press(do="sizes", sizes={"make.py:WALL": "3"})[0], 400)
        self.assertEqual(self.script.read_text(), "WALL = 7\n")
        self.assertEqual(list(project.glob("replaced/*")), [])

    def test_a_write_that_fails_half_way_is_taken_back(self):
        self.config(sizes=[dict(what="side wall", mm=2.4, along="X")])
        choices = (self.one / "project.json").read_bytes()
        with mock.patch.object(printos, "save", side_effect=OSError("Disk full")):
            self.assertEqual(self.press(do="sizes", sizes={"make.py:WALL": "3"}, asked=[["make.py:WALL", 0]])[1], dict(error="Disk full"))
        self.assertEqual((self.script.read_text(), (self.one / "project.json").read_bytes()), (SCRIPT, choices))

    def test_links_are_left_alone(self):
        seen, real = self.hand()["seen"], self.home / "real.py"
        real.write_text(SCRIPT)
        self.script.unlink()
        self.script.symlink_to(real)
        self.assertIsNone(self.hand())
        self.assertEqual(self.ask("POST", "/api/change", dict(name="one", seen=seen, do="sizes", sizes={"make.py:WALL": "3"}))[0], 400)
        self.assertEqual((real.read_text(), self.script.is_symlink()), (SCRIPT, True))

    def test_not_while_claude_works_or_a_slice_runs(self):
        self.app.chat("one").busy = True
        self.refused("Claude is working", do="sizes", sizes={"make.py:WALL": "3"})
        self.app.chat("one").busy = False
        parts.jobs["one"] = dict(busy=True, text="")
        self.refused("being sliced", do="sizes", sizes={"make.py:WALL": "3"})

    def test_only_with_the_key_and_a_known_part(self):
        body = dict(name="one", seen=self.hand()["seen"], do="sizes", sizes={"make.py:WALL": "3"})
        self.assertEqual(self.ask("POST", "/api/change", body, X_Key="x")[0], 403)
        self.assertEqual(self.ask("POST", "/api/change", body | dict(name="../one"))[0], 400)
        self.assertEqual(self.ask("POST", "/api/change", body | dict(do="else"))[0], 404)
        self.assertEqual(self.script.read_text(), SCRIPT)

    # ---- versions
    def version(self, number, text, state="done", **more):
        """A finished version of a design that says `text`."""
        folder = self.run_of(self.one, number, state=state, **more)
        (folder / "source/make.py").write_text(text)
        run = printos.read(folder / "run.json")
        choices = {k: v for k, v in run["inputs"]["choices"].items() if k != "request"} | dict(rotate=[0, 0, number])
        run["inputs"] = dict(choices=choices, profile={}, files={"make.py": printos.digest(folder / "source/make.py")})
        printos.save(folder / "run.json", run)
        return folder

    def test_going_back_brings_files_and_choices_and_keeps_today(self):
        self.version(1, "WALL = 1\n")
        self.version(2, "WALL = 2\n", state="failed")
        self.version(3, "WALL = 3\n")
        (self.one / "inputs/new.txt").write_text("not sliced yet")
        (self.one / "inputs/.mine").write_text("hidden")
        self.config(request="Asked today")
        runs = {p: p.read_bytes() for p in (self.one / "runs").rglob("*") if p.is_file()}
        self.assertEqual(self.hand()["back"], ["run-0001"])
        for run in ("run-0002", "run-0003", "run-0009", "../../two", None, 1):
            self.refused("can't be brought back", do="version", run=run)
        self.assertEqual(self.press(do="version", run="run-0001")[0], 200)
        self.assertEqual(self.why, ["Back to version 1"])
        self.assertEqual({p.name: p.read_text() for p in (self.one / "inputs").iterdir()}, {"make.py": "WALL = 1\n", ".mine": "hidden"})
        config = printos.load(self.one)
        self.assertEqual((config["request"], config["rotate"]), ("Asked today", [0, 0, 1]))
        kept = next(self.one.glob("replaced/* inputs"))
        self.assertEqual((kept / "inputs/new.txt").read_text(), "not sliced yet")
        self.assertEqual((kept / "inputs/make.py").read_text(), SCRIPT)
        self.assertEqual({p: p.read_bytes() for p in (self.one / "runs").rglob("*") if p.is_file()}, runs)
        self.assertEqual(self.hand()["back"], [])  # it is that version already

    def test_a_version_whose_source_is_not_whole_is_not_offered(self):
        folder = self.version(1, "WALL = 1\n")
        self.version(2, "WALL = 2\n")
        self.assertEqual(self.hand()["back"], ["run-0001"])
        (folder / "source/make.py").write_text("WALL = 100\n")
        self.assertEqual(self.hand()["back"], [])
        run = printos.read(folder / "run.json")
        (self.home / "x").write_text("x")
        run["inputs"]["files"] = {"../../../../../x": printos.digest(self.home / "x")}
        printos.save(folder / "run.json", run)
        self.assertEqual(self.hand()["back"], [])

    def test_put_it_back_and_agreeing_to_what_was_measured(self):
        self.config(sizes=[dict(what="inside", mm=76, along="X"), dict(what="top", mm=5, along="Z")])
        choices = (self.one / "project.json").read_text()
        self.assertEqual(self.press(do="sizes", sizes={"make.py:WALL": "3"})[0], 200)
        said = "The model is not the size that was asked for, so nothing was sliced.\ninside: asked 76 mm, measured 74.80 mm along X (gap)"
        self.version(1, "x", state="failed", problems=[said])
        self.assertEqual(self.hand()["undo"], dict(why="Wall 2.4 to 3", sizes=[dict(what="inside", asked=76, got=74.8)]))
        self.assertEqual(self.press(do="asked")[0], 200)
        self.assertEqual([s["mm"] for s in printos.load(self.one)["sizes"]], [74.8, 5])
        self.assertEqual(self.press(do="undo")[0], 200)  # the agreement, then the change itself
        self.assertEqual(self.press(do="undo")[0], 200)
        self.assertEqual((self.script.read_text(), json.loads((self.one / "project.json").read_text())), (SCRIPT, json.loads(choices)))
        self.assertIsNone(self.hand()["undo"])
        self.assertEqual(self.press(do="undo")[0], 400)

    def test_nothing_is_offered_back_after_someone_else_changed_it(self):
        self.press(do="sizes", sizes={"make.py:WALL": "3"})
        self.assertIsNotNone(self.hand()["undo"])
        self.script.write_text(self.script.read_text() + "# mine\n")
        self.assertIsNone(self.hand()["undo"])

    def test_a_size_of_the_wrong_kind_can_not_be_agreed_to(self):
        self.config(sizes=[dict(what="inside", mm=76, along="X", at=[0, 0, 0])])
        for tail in (". Expected gap", '. Say what is there: "in": "gap" or "in": "plastic"'):
            self.version(1, "x", state="failed", problems=[f"The model is not the size that was asked for, so nothing was sliced.\ninside: asked 76 mm, measured 2.00 mm along X (plastic){tail}"])
            self.assertEqual(sizes.differing(self.one, printos.load(self.one)), [])
            printos.shutil.rmtree(self.one / "runs")


class Claim(test_app.Folder):
    def test_a_refused_change_leaves_no_slice_behind(self):
        def refuse():
            raise ValueError("no")
        with self.assertRaises(ValueError):
            parts.slice_again("one", "x", lambda: None, refuse)
        self.assertFalse((parts.jobs.get("one") or {}).get("busy"))
