"""The owner's rules, run through the real commands with a stand-in slicer."""
import contextlib
import io
import json
import math
import os
import shutil
import struct
import sys
import tempfile
import unittest
import threading
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

from core import __main__ as printos
from core import slicer, stl
import fake_studio
from fake_studio import GOOD

TRIANGLE = [(0, 0, 0), (10, 0, 0), (0, 20, 30)]
LOOSE = GOOD.replace("; Z_HEIGHT: 0.4\n; FEATURE: Outer wall\nG1 X0 Y0\nG1 X40", "; Z_HEIGHT: 0.4\n; FEATURE: Outer wall\nG1 X0 Y0\nG1 X90")


class Workbench(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name).resolve()
        home = mock.patch.dict(os.environ, HOME=str(self.root), USERPROFILE=str(self.root))  # never this computer's own Studio
        home.start()
        self.addCleanup(home.stop)
        os.environ.pop("CAD_LAUNCHER_DIR", None)
        studio = self.root / "studio"
        studio.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{Path(__file__).with_name("fake_studio.py")}" "$@"\n')
        studio.chmod(0o755)
        presets = {"machine/Bambu Lab A1 0.4 nozzle": {"inherits": "base", "include": ["start"]},
                   "machine/base": {"printer_model": "Bambu Lab A1", "nozzle_diameter": ["0.4"], "bed": "1"},
                   "machine/start": {"start_gcode": "G28"},
                   "process/0.20mm Standard @BBL A1": {"wall_loops": "2", "enable_support": "0"},
                   "filament/Generic PLA @BBL A1": {"filament_type": ["PLA"], "nozzle_temperature": ["220"]},
                   "filament/Generic PETG @BBL A1": {"filament_type": ["PETG"], "nozzle_temperature": ["250"]}}
        for name, values in presets.items():
            path = self.root / f"presets/{name}.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(values))
        for name, value in (("STUDIO", studio), ("PRESETS", self.root / "presets")):
            patch = mock.patch.object(slicer, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.p = self.root / "clip"
        self.dest = self.root / "to print"
        self.dest.mkdir()
        self.target = self.dest / "01 Clip.3mf"

    def run_(self, command, *args, ok=True, project=None, **env):
        out = io.StringIO()
        with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(out):
            try:
                printos.main([command, str(project or self.p), *map(str, args)])
                error = None
            except (ValueError, OSError) as exc:
                error = str(exc)
        self.assertEqual(error is None, ok, error or out.getvalue())
        return error or out.getvalue()

    def config(self, **changes):
        path = self.p / "project.json"
        path.write_text(json.dumps(json.loads(path.read_text()) | changes))

    def start(self, **changes):
        self.run_("new", "Make a clip")
        stl.write(self.p / "inputs/clip.stl", TRIANGLE)
        self.config(**{"models": ["clip.stl"], "settings": {
            "wall_loops": 6, "sparse_infill_density": "50%", "enable_support": True},
            "sizes": [dict(what="length", mm=10, along="X")]} | changes)

    def page(self):
        return (self.p / "PROJECT.md").read_text()


class Project(Workbench):
    def test_slice_then_ready(self):
        self.start()
        self.assertIn("Checks passed", self.run_("slice", "--why", "first try"))
        said = self.run_("ready", self.target)
        for text in ("Nothing was sent to the printer", "Never run on this version: strength, motion"):
            self.assertIn(text, said)
        self.assertNotIn("Nobody has recorded", said)
        self.assertIn("Nobody has recorded how run-0001 printed", self.run_("status"))
        self.assertEqual(self.target.read_bytes(), (self.p / "runs/run-0001/slice.3mf").read_bytes())
        for text in ("Make a clip", "Checks passed", "first try", "10 min, 10.0 g", "wall_loops 6", "preview.png", "01 Clip.3mf"):
            self.assertIn(text, self.page())

    def test_undecided_settings_are_refused(self):
        for key in printos.DECIDE:
            with self.subTest(key):
                self.p = self.root / key
                self.start()
                settings = json.loads((self.p / "project.json").read_text())["settings"]
                self.config(settings=settings | {key: None})
                self.assertIn(f"Decide {key}", self.run_("slice", "--why", "x", ok=False))
                self.config(settings=settings | {"enable_support": False})
                self.run_("slice", "--why", "false is a decision")

    def test_mistakes_in_project_json_are_explained(self):
        self.start()
        self.run_("slice", "--why", "x")
        path = self.p / "project.json"
        good = path.read_text()
        wrong = {"models": (None, [1], "clip.stl"), "rotate": (None, "abc", [1], ["a", 0, 0], [True, 0, 0]), "build": (5, [None], "make"),
                 "profile_changes": (None, [], {"colour": 1}), "settings": (None, []), "profile": (None, "../a1", 1), "request": (None,)}
        for key, values in wrong.items():
            for value in values:
                path.write_text(json.dumps(json.loads(good) | {key: value}))
                for command in (["slice", "--why", "x"], ["ready", self.target], ["status"], ["orient"]):
                    self.assertIn(f"{key} in project.json must be", self.run_(*command, ok=False))
        for key, values in {"wall_loops": ("", "abc", -1, 2.5, {}), "sparse_infill_density": ("", 15, "15", "-5%"),
                            "enable_support": ("", "yes", 2), "brim_width": (None, "", " ", [1])}.items():
            for value in values:
                path.write_text(good)
                self.config(settings=json.loads(good)["settings"] | {key: value})
                self.assertIn(f"{key} under settings must be", self.run_("slice", "--why", "x", ok=False))
        for text in ("[]", "null", "3", "{", "", "{}"):
            path.write_text(text)
            self.run_("status", ok=False)
        path.write_text(good)
        self.run_("status")

    def test_awkward_folder_names(self):
        self.p = self.root / "it's a; \"clip\" é"
        self.start()
        self.run_("slice", "--why", "x")
        self.run_("ready", self.target)

    def test_settings_the_slicer_ignored_block_the_print(self):
        self.start()
        said = self.run_("slice", "--why", "x", ok=False, FAKE_SETTINGS='{"wall_loops": "2"}')
        self.assertIn("wall_loops should be 6 but the sliced file has 2", said)
        self.assertIn("Blocked", self.run_("ready", self.target, ok=False))
        self.assertFalse(self.target.exists())
        self.assertIn("NOT ready to print", self.page())

    def test_changes_after_slicing_need_a_new_slice(self):
        def edit():
            stl.write(self.p / "inputs/clip.stl", [(0, 0, 0), (10, 0, 0), (0, 20, 31)])
        changes = {"model": edit, "new file": lambda: (self.p / "inputs/make.py").write_text("x"),
                   "rotation": lambda: self.config(rotate=[90, 0, 0]),
                   "filament": lambda: self.config(profile_changes={"filament": "Generic PETG @BBL A1"}),
                   "sliced file": lambda: next(self.p.glob("runs/*/slice.3mf")).write_bytes(b"other")}
        for name, change in changes.items():
            with self.subTest(name):
                self.p = self.root / name
                self.start()
                self.run_("slice", "--why", "x")
                change()
                said = self.run_("status", ok=False)
                self.assertIn("Slice again", said)
                self.assertEqual({"model": "(clip.stl)", "new file": "(make.py)"}.get(name, "after this slice. ") in said, name != "sliced file", said)
                self.assertIn("Slice again", self.run_("ready", self.target, "--override", "please", ok=False))
                self.run_("slice", "--why", "again")

    def test_harmless_changes_do_not(self):
        self.start()
        self.run_("slice", "--why", "x")
        (self.p / "inputs/.DS_Store").write_text("finder")
        (self.p / "inputs/__pycache__").mkdir()
        (self.p / "inputs/__pycache__/a.pyc").write_text("x")
        self.run_("note", "chose the wide clip")
        self.config(request="Make a clip, please")
        self.run_("status")
        self.assertIn("chose the wide clip", self.page())

    def test_the_model_must_come_from_the_design_script(self):
        make = "import shutil, os; assert not os.path.exists('clip.stl'); shutil.copy('new.stl', 'clip.stl')"
        self.start(build=[sys.executable, "-c", make], sizes=[dict(what="length", mm=77, along="X")])
        stl.write(self.p / "inputs/new.stl", [(0, 0, 0), (77, 0, 0), (0, 20, 30)])
        self.assertIn("77.0 x 20.0 x 30.0", self.run_("slice", "--why", "x"))
        for script, said in (("raise SystemExit('hole is 4, wanted 5')", "hole is 4, wanted 5"), ("pass", "No clip.stl")):
            self.config(build=[sys.executable, "-c", script])
            self.assertIn(said, self.run_("slice", "--why", "x", ok=False))
            self.assertIn(said, self.run_("ready", self.target, "--override", "x", ok=False))
        self.assertTrue((self.p / "inputs/clip.stl").exists())

    def test_a_failed_slice_hides_the_older_good_one(self):
        self.start()
        self.run_("slice", "--why", "good")
        self.run_("slice", "--why", "bad", ok=False, FAKE_FAIL="1")
        self.assertIn("fake slicer failure", self.run_("ready", self.target, ok=False))
        self.assertRegex(self.page(), r"run-0002 \S+ \S+ failed: bad\n- run-0001 \S+ \S+ passed: 10 min, 10.0 g. good")
        self.run_("slice", "--why", "problem", ok=False, FAKE_GCODE=LOOSE)
        self.assertRegex(self.page(), r"run-0003 \S+ \S+ problems found:")
        self.run_("slice", "--why", "recovered")
        self.run_("ready", self.target)

    def test_an_interrupted_slice_is_not_a_pass(self):
        self.start()
        self.run_("slice", "--why", "good")
        seen = []

        def killed(*_):
            seen.append(self.page())  # what is on the page if the computer stops right now
            raise KeyboardInterrupt
        with mock.patch.object(slicer, "run", side_effect=killed), self.assertRaises(KeyboardInterrupt):
            self.run_("slice", "--why", "x")
        self.assertNotIn("**Checks passed**", seen[0])
        self.assertIn("run-0002 is still running or was stopped", seen[0])
        self.assertIn("was stopped", self.run_("status", ok=False))
        (self.p / "runs/run-0003").mkdir()  # the computer stopped before anything was written
        self.assertIn("was stopped", self.run_("status", ok=False))
        self.run_("slice", "--why", "again")

    def test_only_the_owner_can_accept_a_failed_check(self):
        self.start()
        self.run_("slice", "--why", "x", ok=False, FAKE_GCODE=LOOSE)
        self.assertIn("ask the owner", self.run_("ready", self.target, ok=False))
        with mock.patch.object(printos, "owner_accepts", return_value=False) as asked:
            self.assertIn("Still blocked", self.run_("ready", self.target, "--override", "test piece", ok=False))
        self.assertIn("sticks out over nothing", asked.call_args.args[0][0])
        self.assertFalse(self.target.exists())
        with mock.patch.object(printos, "owner_accepts", return_value=True):
            self.run_("ready", self.target, "--override", "test piece")
        self.assertTrue(self.target.exists())
        self.assertIn("override run-0001: test piece | ", self.page())
        self.assertIn("NOT ready to print", self.page())

    def test_a_change_while_the_owner_decides_cancels_the_yes(self):
        self.start()
        self.run_("slice", "--why", "x", ok=False, FAKE_GCODE=LOOSE)

        def yes_but_edited(*_):
            (self.p / "inputs/new.txt").write_text("x")
            return True
        with mock.patch.object(printos, "owner_accepts", side_effect=yes_but_edited):
            self.assertIn("Something changed", self.run_("ready", self.target, "--override", "x", ok=False))
        self.assertFalse(self.target.exists())

    def test_deleting_old_runs_is_safe(self):
        self.start()
        for _ in range(4):
            self.run_("slice", "--why", "x")
        for n in (1, 2, 3):
            shutil.rmtree(self.p / f"runs/run-000{n}")
        self.run_("slice", "--why", "x", ok=False, FAKE_FAIL="1")
        self.assertIn("fake slicer failure", self.run_("ready", self.target, ok=False))
        self.assertTrue((self.p / "runs/run-0005").exists())

    def test_the_page_follows_every_command(self):
        self.start()
        self.run_("slice", "--why", "x")
        (self.p / "inputs/new.txt").write_text("x")
        self.run_("ready", self.target, ok=False)
        self.assertNotIn("**Checks passed**", self.page())
        self.config(profile_changes={"layer_height": "0.2"})
        self.run_("note", "kept even with a mistake in project.json")
        self.assertIn("kept even with a mistake", self.page())
        self.assertIn("layer_height", self.page())

    def test_a_bambu_studio_update_needs_a_new_slice(self):
        self.start(settings={"wall_loops": 6, "sparse_infill_density": "50%", "enable_support": True, "nozzle_temperature": 215})
        self.run_("slice", "--why", "x")
        preset = self.root / "presets/filament/Generic PLA @BBL A1.json"
        preset.write_text(preset.read_text().replace('"PLA"]', '"PLA"], "fan": ["80"]'))
        self.assertIn("Slice again", self.run_("status", ok=False))

    def test_the_question_needs_a_real_yes(self):
        for said, accepted in (("button returned:Use it anyway, gave up:false", True), ("button returned:Keep blocked, gave up:false", False),
                               ("button returned:, gave up:true", False), ("", False)):
            with mock.patch.object(printos.sys, "platform", "darwin"), \
                    mock.patch.object(printos.subprocess, "run", return_value=mock.Mock(stdout=said)):
                self.assertEqual(printos.owner_accepts(["bad"], "why"), accepted, said)
        for person, typed, accepted in ((True, "yes", True), (True, "", False), (False, "yes", False)):
            with mock.patch.object(printos.sys, "platform", "linux"), mock.patch("builtins.input", return_value=typed), \
                    mock.patch.object(printos.sys, "stdin", mock.Mock(isatty=lambda: person)):
                self.assertEqual(printos.owner_accepts(["bad"], "why"), accepted)

    def test_the_replaced_file_is_kept(self):
        self.start()
        self.target.write_bytes(b"older print")
        self.run_("slice", "--why", "x")
        self.run_("ready", self.target)
        kept, = (self.p / "replaced").iterdir()
        self.assertEqual(kept.read_bytes(), b"older print")
        self.run_("ready", self.target)
        self.assertEqual(len(list((self.p / "replaced").iterdir())), 1)
        self.assertEqual([f.name for f in self.dest.iterdir()], [self.target.name])
        self.target.write_bytes(b"another print")
        self.run_("ready", self.target)
        self.assertEqual(sorted(f.read_bytes() for f in (self.p / "replaced").iterdir()), [b"another print", b"older print"])

    def test_a_damaged_copy_is_not_handed_over(self):
        self.start()
        self.target.write_bytes(b"older print")
        self.run_("slice", "--why", "x")
        with mock.patch.object(printos.shutil, "copyfile", lambda _, copy: copy.write_bytes(b"half")):
            self.assertIn("came out different", self.run_("ready", self.target, ok=False))
        self.assertEqual([(f.name, f.read_bytes()) for f in self.dest.iterdir()], [(self.target.name, b"older print")])

    def test_a_change_during_the_copy_stops_the_handover(self):
        self.start()
        self.run_("slice", "--why", "x")
        copy = shutil.copyfile

        def slow_copy(a, b):
            copy(a, b)
            (self.p / "inputs/new.txt").write_text("x")
        with mock.patch.object(printos.shutil, "copyfile", slow_copy):
            self.assertIn("Something changed", self.run_("ready", self.target, ok=False))
        self.assertEqual(list(self.dest.iterdir()), [])

    def test_nothing_is_handed_over_into_the_public_folder(self):
        self.start()
        self.run_("slice", "--why", "x")
        inside = printos.ROOT / "knowledge/Secret design.3mf"
        self.addCleanup(lambda: inside.unlink(missing_ok=True))
        self.assertIn("which is public", self.run_("ready", inside, ok=False))
        self.assertFalse(inside.exists())

    def test_a_stopped_handover_leaves_nothing_behind(self):
        self.start()
        self.run_("slice", "--why", "x")
        def slow_copy(a, b):
            Path(b).write_bytes(Path(a).read_bytes())
            (self.p / "project.json").write_text("{")
        with mock.patch.object(printos.shutil, "copyfile", slow_copy), self.assertRaises(ValueError):
            printos.main(["ready", str(self.p), str(self.target)])
        self.assertEqual(list(self.dest.iterdir()), [])

    def test_a_record_that_cannot_be_written_leaves_nothing_behind(self):
        (self.root / "taken").mkdir()
        before = sorted(self.root.iterdir())
        with self.assertRaises(OSError):
            printos.save(self.root / "taken", "text")
        self.assertEqual(sorted(self.root.iterdir()), before)

    def test_a_new_slice_waits_until_a_handover_is_finished(self):
        self.start()
        self.run_("slice", "--why", "x")
        real, order, calls = printos.status, [], []
        other = threading.Thread(target=lambda: (printos.slice_run(self.p, printos.load(self.p), "second"), order.append("sliced")))

        def slow_status(*args):
            calls.append(1)
            found = real(*args)
            if len(calls) == 2:  # the last look before the file is put in place
                other.start()
                other.join(1.5)
                order.append(len(printos.runs(self.p)))
            return found
        with mock.patch.object(printos, "status", slow_status):
            printos.ready(self.p, printos.load(self.p), self.target, None)
            other.join()
        self.assertEqual(order, [1, "sliced"])

    def test_notes_written_at_the_same_moment_are_all_kept(self):
        self.start()
        read_all, together = printos.history, threading.Barrier(2, timeout=0.3)

        def slowly(project):
            events = read_all(project)
            with contextlib.suppress(threading.BrokenBarrierError):
                together.wait()  # both have read before either writes, unless one has to wait for the other
            return events
        with mock.patch.object(printos, "history", slowly), ThreadPoolExecutor(2) as pool:
            list(pool.map(lambda text: printos.log(self.p, kind="note", run=None, text=text), ("one", "two")))
        self.assertEqual(sorted(e["text"] for e in read_all(self.p)), ["one", "two"])

    def test_new_never_empties_a_project(self):
        self.start()
        before = (self.p / "project.json").read_text()
        shutil.rmtree(self.p / "inputs")
        self.assertIn("exists already", self.run_("new", "again", ok=False))
        self.assertEqual((self.p / "project.json").read_text(), before)

    def test_a_linked_folder_is_refused(self):
        self.start()
        (self.root / "shared").mkdir()
        (self.p / "inputs/shared").symlink_to(self.root / "shared")
        self.assertIn("link to another folder", self.run_("slice", "--why", "x", ok=False))

    def test_a_filament_for_another_printer_is_refused(self):
        preset = self.root / "presets/filament/Generic PETG @BBL A1.json"
        for printers, ok in ((["Bambu Lab X1 0.4 nozzle"], False), (["Bambu Lab X1 0.4 nozzle", "Bambu Lab A1 0.4 nozzle"], True), ([], True)):
            shutil.rmtree(self.p, ignore_errors=True)
            preset.write_text(json.dumps({"filament_type": ["PETG"], "compatible_printers": printers}))
            self.start(profile_changes={"filament": "Generic PETG @BBL A1"})
            said = self.run_("slice", "--why", "x", ok=ok)
            self.assertEqual("is made for Bambu Lab X1" in said, not ok, printers)

    def test_it_keeps_asking_how_the_print_came_out(self):
        self.start()
        self.run_("slice", "--why", "x")
        self.assertNotIn("Ask the owner", self.run_("status"))
        self.run_("ready", self.target)
        self.assertIn("how run-0001 printed", self.run_("status"))
        self.run_("note", "only a thought")
        self.assertIn("how run-0001 printed", self.run_("slice", "--why", "newer"))
        self.run_("note", "fits well", "--result")
        self.assertIn("result run-0001: fits well", self.page())
        self.assertNotIn("Ask the owner", self.run_("status"))
        self.run_("note", "snapped after a week", "--result")
        self.run_("note", "thicker next time")
        self.assertIn("result run-0001: snapped", self.page())
        self.assertIn("note run-0002: thicker", self.page())
        self.run_("ready", self.target)
        self.assertIn("how run-0002 printed", self.run_("status"))

    def test_refused_places_and_names(self):
        self.assertIn("public", self.run_("new", "x", ok=False, project=printos.ROOT / "mine"))
        self.start()
        self.run_("new", "again", ok=False)
        self.assertIn("Nothing sliced yet", self.run_("status", ok=False))
        self.assertIn("what changed", self.run_("slice", "--why", " ", ok=False))
        self.run_("slice", "--why", "x")
        for bad in (self.dest / "a.stl", self.root / "none/a.3mf", self.p / "a.3mf"):
            self.run_("ready", bad, ok=False)
        (self.root / "outside.stl").write_bytes((self.p / "inputs/clip.stl").read_bytes())
        for models in ([], ["../../../outside.stl"], ["../../../../outside.stl"], ["clip.step"], ["gone.stl"]):
            self.config(models=models)
            self.run_("slice", "--why", "x", ok=False)
        self.config(models=["clip.stl"], profile_changes={"nozle": "1"})
        self.assertIn("nozle", self.run_("slice", "--why", "x", ok=False))
        self.config(profile_changes={}, settings={"wall_loops": 1, "sparse_infill_density": "5%", "enable_support": 0, "bed": 9})
        self.assertIn("filament_bed", self.run_("slice", "--why", "x", ok=False))

    def test_profile_changes_reach_the_slicer(self):
        self.start(profile_changes={"filament": "Generic PETG @BBL A1", "colour": "#000000"})
        said = self.run_("slice", "--why", "x")
        self.assertIn("Generic PETG @BBL A1 #000000", said)
        self.assertIn("filament_type should be", self.run_("slice", "--why", "x", ok=False, FAKE_SETTINGS='{"filament_type": ["PLA"]}'))

    def test_the_file_lists_what_was_changed(self):
        # Bambu Studio drops every changed setting that this list does not name, so a file without it must not pass.
        self.start(settings={"wall_loops": 4, "sparse_infill_density": "20%", "enable_support": 0, "nozzle_temperature": "215"})
        self.run_("slice", "--why", "x")
        plate = self.p / "runs/run-0001/slice.3mf"
        name = "Metadata/project_settings.config"
        with zipfile.ZipFile(plate) as z:
            parts = {n: z.read(n) for n in z.namelist()}
        settings = json.loads(parts[name])
        self.assertEqual(settings["different_settings_to_system"],
                         ["wall_loops;sparse_infill_density;enable_support", "nozzle_temperature", ""])
        self.assertIn("Metadata/plate_1.gcode.md5", parts)
        parts[name] = json.dumps(settings | {"different_settings_to_system": ["", "", ""]})
        with zipfile.ZipFile(plate, "w") as z:
            for n, data in parts.items():
                z.writestr(n, data)
        changed = {"different_settings_to_system": settings["different_settings_to_system"]}
        self.assertIn("different_settings_to_system should be", printos.check(plate, changed, 1)[0][0])

    def test_orient_leaves_out_the_same_pose_spun_on_the_plate(self):
        self.start(rotate=[0, 0, 90])
        poses = [line.split("  ")[0].strip() for line in self.run_("orient").splitlines() if line[:1] in "-0123456789"]
        self.assertEqual(len(poses), 7, poses)  # its own, five that stand on another side, and the slant of the triangle
        self.assertIn("0,0,90", poses)
        self.assertNotIn("0,0,0", poses)

    def test_orient_compares_and_changes_nothing(self):
        self.start()
        table = self.run_("orient", "--pose=45,0,0")
        for pose in ("0,0,0", "-90,0,0", "180,0,0", "45.0,0.0,0.0"):
            self.assertRegex(table, rf"(?m)^{pose} .*passed$")
        self.assertFalse((self.p / "runs").exists())
        self.assertIn("fake slicer failure", self.run_("orient", FAKE_FAIL="1"))


    def test_orient_also_lays_the_large_slanted_faces_down(self):
        self.start()
        # A wedge 30 wide and 40 high, 20 deep: its slanted side is 50 x 20 and looks out along 4, 0, 3. No quarter turn lays that down.
        wedge = prism([(0, 0), (30, 0), (0, 40)], 20)
        stl.write(self.p / "inputs/clip.stl", wedge)
        self.config(sizes=[])
        poses = [line.split("  ")[0].strip() for line in self.run_("orient").splitlines() if line[:1] in "-0123456789"]
        self.assertEqual(len(poses), 7, poses)
        self.assertIn("180.0,53.13,0", poses)
        self.assertAlmostEqual(lying(stl.turn(wedge, (180, 53.13, 0))), 1000, delta=0.1)
        again = [line for line in self.run_("orient", "--pose=180,53.13,0").splitlines() if "53.13" in line]
        self.assertEqual(len(again), 1, again)  # not once more because the owner named it too

    def test_faces_that_can_lie_on_the_plate(self):
        def poses(*shapes):
            files = [self.root / f"{i}.stl" for i in range(len(shapes))]
            for file, points in zip(files, shapes):
                stl.write(file, points)
            return printos.on_a_face(files)
        leaning = stl.turn(box((0, 40), (0, 30), (0, 10)), (20, 35, 50))
        found = poses(leaning)
        self.assertEqual(len(found), 6)
        for pose, area, high in zip(found, (1200, 1200, 400, 400, 300, 300), (10, 10, 30, 30, 40, 40)):
            down = stl.turn(leaning, pose)
            self.assertAlmostEqual(lying(down), area, delta=1)
            self.assertAlmostEqual(stl.size(down)[2], high, delta=0.03)
        # A V-shaped groove from edge to edge: its sides are 5 x sqrt(2) wide and look out, but nothing can lie on them.
        groove = prism([(20, 5), (15, 10), (0, 10), (0, 0), (40, 0), (40, 10), (25, 10)], 30)
        self.assertEqual(len(poses(groove)), 6)
        self.assertEqual(max(lying(stl.turn(groove, p)) for p in poses(groove)), 1200)
        # A round bar of 40 strips has only its two ends, and a chamfer of 1 x 1 is under a tenth of the largest face.
        ring = [(10 * math.cos(math.tau * i / 40), 10 * math.sin(math.tau * i / 40)) for i in range(40)]
        self.assertEqual(sorted(poses(prism(ring, 40))), [(-90, 0, 0), (90, 0, 0)])
        self.assertEqual(len(poses(prism([(0, 0), (39, 0), (40, 1), (40, 30), (0, 30)], 20))), 6)
        # Of several models the largest face counts, whichever has it.
        self.assertEqual(poses(box((0, 5), (0, 5), (0, 5)), prism([(0, 0), (30, 0), (0, 40)], 20))[0], (180, 53.13, 0))


def prism(outline, deep):
    """Between y 0 and `deep`, from an outline in x and z that goes round against the clock and can be seen whole from its first corner."""
    near, far, out = [(x, 0, z) for x, z in outline], [(x, deep, z) for x, z in outline], []
    for i in range(1, len(outline) - 1):
        out += [near[0], near[i], near[i + 1], far[0], far[i + 1], far[i]]
    for i in range(len(outline)):
        out += [near[i - 1], far[i - 1], far[i], near[i - 1], far[i], near[i]]
    return out


def lying(points):
    """How much of its surface touches the plate."""
    flat = [t for t in zip(points[::3], points[1::3], points[2::3]) if max(p[2] for p in t) < 0.05]
    return sum(abs((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])) / 2 for a, b, c in flat)


def box(x, y, z, inside_out=False):
    """Twelve triangles from three (low, high) pairs. Inside out, it is a hollow."""
    out = []
    for axis, pair in enumerate((x, y, z)):
        for end, level in enumerate(pair):
            u, v = ((y, z), (z, x), (x, y))[axis]
            ring = [(u[0], v[0]), (u[1], v[0]), (u[1], v[1]), (u[0], v[1])]
            if (end == 0) != inside_out:
                ring.reverse()
            corners = []
            for a, b in ring:
                p = [0, 0, 0]
                p[axis], p[(axis + 1) % 3], p[(axis + 2) % 3] = level, a, b
                corners.append(tuple(p))
            out += [corners[0], corners[1], corners[2], corners[0], corners[2], corners[3]]
    return out


class Sizes(Workbench):
    # A 40 x 20 x 10 block with a hollow from 5 to 13 in X, 6 to 11 in Y and 2 to 8 in Z.
    BLOCK = box((0, 40), (0, 20), (0, 10)) + box((5, 13), (6, 11), (2, 8), inside_out=True)

    def ask(self, *sizes, ok=True):
        self.config(sizes=[{"in" if k == "inside" else k: v for k, v in size.items()} for size in sizes])  # "in" is a Python word
        return self.run_("slice", "--why", "x", ok=ok)

    def setUp(self):
        super().setUp()
        self.start()
        stl.write(self.p / "inputs/clip.stl", self.BLOCK)

    def test_right_sizes_pass_and_are_shown(self):
        said = self.ask(dict(what="length", mm=40, along="X"), dict(what="depth", mm=20, along="Y"),
                        dict(what="hollow", mm=8, along="X", inside="gap", at=[9, 8, 5]), dict(what="hollow deep", mm=5, along="Y", inside="gap", at=[9, 8, 5]),
                        dict(what="hollow high", mm=6, along="Z", inside="gap", at=[9, 8, 5]),
                        dict(what="wall", mm=5, along="X", inside="plastic", at=[2, 8, 5]), dict(what="floor", mm=2, along="Z", inside="plastic", at=[9, 8, 1]))
        for line in ("length: asked 40 mm, measured 40.00 mm along X (whole model)", "hollow: asked 8 mm, measured 8.00 mm along X (gap)",
                     "wall: asked 5 mm, measured 5.00 mm along X (plastic)", "floor: asked 2 mm, measured 2.00 mm along Z (plastic)"):
            self.assertIn(line, said)
            self.assertIn(line, self.page())

    def test_slanted_surfaces(self):
        # A corner cut from a cube, 12 mm along each edge: its sloping side is where x + y + z = 12.
        a, b, c, d = (0, 0, 0), (12, 0, 0), (0, 12, 0), (0, 0, 12)
        stl.write(self.p / "inputs/clip.stl", [a, c, b, a, b, d, a, d, c, b, c, d])
        self.ask(dict(what="x", mm=7, along="X", inside="plastic", at=[1, 3, 2], within=0.01, model="clip.stl"),
                 dict(what="y", mm=9, along="Y", inside="plastic", at=[1, 3, 2], within=0.01), dict(what="z", mm=8, along="Z", inside="plastic", at=[1, 3, 2], within=0.01))

    def test_wrong_sizes_block(self):
        hole = dict(what="hollow", along="X", inside="gap", at=[9, 8, 5])
        said = self.ask(dict(what="length", mm=40, along="X"), hole | dict(mm=8.2), ok=False)
        self.assertIn("hollow: asked 8.2 mm, measured 8.00 mm", said)
        self.assertNotIn("length", said)
        self.assertFalse(list(self.p.glob("runs/*/slice.3mf")))
        self.assertIn("NOT ready", self.page())
        self.run_("ready", self.target, ok=False)
        self.ask(hole | dict(mm=8.1))
        self.ask(hole | dict(mm=7.9))
        self.ask(hole | dict(mm=8.2, within=0.2))
        self.ask(hole | dict(mm=8.05, within=0.02), ok=False)
        self.assertIn("no surface on both sides", self.ask(hole | dict(mm=8, inside="gap", at=[60, 8, 5]), ok=False))
        self.assertIn("lies on a surface", self.ask(hole | dict(mm=8, inside="gap", at=[5, 8, 5]), ok=False))

    def test_sizes_are_measured_before_turning_and_on_the_named_model(self):
        stl.write(self.p / "inputs/other.stl", box((0, 7), (0, 7), (0, 7)))
        self.config(models=["clip.stl", "other.stl"], rotate=[0, 90, 0])
        self.ask(dict(what="a", mm=40, along="X"), dict(what="b", mm=7, along="X", model="other.stl"))
        self.ask(dict(what="b", mm=40, along="X", model="other.stl"), ok=False)

    def test_changing_or_leaving_out_sizes_is_noticed(self):
        self.assertIn("nothing compared the model", self.ask())
        self.config(sizes=[dict(what="a", mm=41, along="X")])
        self.assertIn("Slice again", self.run_("status", ok=False))

    def test_mistakes_are_explained(self):
        good = dict(what="a", mm=40, along="X")
        for wrong in ({"mm": "40"}, {"mm": 0}, {"mm": True}, {"along": "x"}, {"at": [1, 2]}, {"at": [1, 2, "3"]}, {"model": "gone.step"}, {"model": 3},
                      {"within": -1}, {"within": 20.1}, {"what": None}, {"tolerance": 1}):
            with self.subTest(wrong):
                self.assertIn("sizes in project.json must be", self.ask(good | wrong, ok=False))
        self.ask(good | {"within": 20})
        self.assertIn("there is no gone.stl", self.ask(good | dict(model="gone.stl"), ok=False))
        self.config(sizes="40", models=[])
        self.assertIn("sizes in project.json must be", self.run_("slice", "--why", "x", ok=False))
        self.config(sizes=[good])
        self.assertIn("List the model files", self.run_("slice", "--why", "x", ok=False))
        self.run_("note", "sizes come before models, as the design skill says")

    def test_a_model_that_is_only_measured(self):
        stl.write(self.root / "maker.stl", box((0, 7), (0, 7), (0, 7)))
        make = f"import shutil; shutil.copy(r'{self.root / 'maker.stl'}', 'part.stl'); shutil.copy(r'{self.root / 'maker.stl'}', 'clip.stl')"
        self.config(build=[sys.executable, "-c", make])
        said = self.ask(dict(what="part", mm=7, along="X", model="part.stl"))
        self.assertIn("part: asked 7 mm, measured 7.00 mm along X (whole model), in part.stl, which is not one of the printed files", said)
        stl.write(self.p / "inputs/part.stl", box((0, 7), (0, 7), (0, 7)))  # an old one, which the script no longer writes
        self.config(build=[sys.executable, "-c", make.replace("'part.stl'", "'other.stl'")])
        self.assertIn("did not write it", self.ask(dict(what="part", mm=7, along="X", model="part.stl"), ok=False))

    def test_measuring_never_deletes_outside_the_project(self):
        stl.write(self.root / "keep.stl", self.BLOCK)
        self.config(build=[sys.executable, "-c", "pass"])
        for path in ("../../../../keep.stl", str(self.root / "keep.stl")):
            self.assertIn("must be an .stl inside inputs/", self.ask(dict(what="a", mm=40, along="X", model=path), ok=False))
            self.assertTrue((self.root / "keep.stl").is_file())

    def test_what_bambu_warns_of_is_passed_on(self):
        plate = self.root / "plate.3mf"
        fake_studio.write(plate, {}, warnings=("not_support_traditional_timelapse", "bed_too_hot", "bed_too_hot"))
        self.assertEqual(printos.check(plate, {}, 1)[1]["warnings"], ["bed_too_hot"])  # the first is on every A1 slice
        self.assertEqual(printos.check(plate, {}, 1)[1]["studio"], "02.09.02.65")
        self.ask(dict(what="length", mm=40, along="X"))
        run = printos.record(self.p / "runs/run-0001")
        run["facts"]["warnings"] = ["bed_too_hot"]
        self.assertIn("Bambu Studio warns: bed_too_hot", printos.summary(run, printos.load(self.p)))

    def test_ready_needs_a_size_of_what_is_printed(self):
        stl.write(self.p / "inputs/gauge.stl", box((0, 7), (0, 7), (0, 7)))
        self.ask(dict(what="gauge", mm=7, along="X", model="gauge.stl"))
        self.assertIn("Point at least one at clip.stl", self.run_("ready", self.target, ok=False))
        said = self.ask(dict(what="length", mm=40, along="X", model="./clip.stl"), dict(what="gauge", mm=7, along="X", model="gauge.stl"))
        self.assertIn("(whole model), in gauge.stl, which is not one of the printed files", said)
        self.assertNotIn("clip.stl, which is not", said)
        self.run_("ready", self.target)

    def test_ready_needs_a_size(self):
        self.ask()
        self.assertIn("No size is measured in a file that is printed", self.run_("ready", self.target, ok=False))
        self.assertFalse(self.target.exists())
        self.assertIn("1 separate body", self.ask(dict(what="length", mm=40, along="X")))
        self.run_("ready", self.target)

    def test_a_hole_is_not_the_same_as_plastic(self):
        solid = dict(what="hole", mm=20, along="Y", at=[30, 8, 5])
        self.assertIn("Expected gap", self.ask(solid | dict(inside="gap"), ok=False))
        self.assertIn("Say what is there", self.ask(solid, ok=False))
        self.ask(solid | dict(inside="plastic"))

    def test_bodies_that_touch_or_overlap_count_as_one(self):
        for second in ((4, 10), (2, 10)):
            stl.write(self.p / "inputs/clip.stl", box((0, 4), (0, 5), (0, 5)) + box(second, (0, 5), (0, 5)))
            for x in (1, 3, 6):
                self.ask(dict(what="bar", mm=10, along="X", at=[x, 2, 2], inside="plastic", within=0.01))
        stl.write(self.p / "inputs/clip.stl", box((0, 4), (0, 5), (0, 5)) + box((4.2, 10), (0, 5), (0, 5)))
        self.ask(dict(what="gap", mm=0.2, along="X", at=[4.1, 2.5, 2.5], inside="gap", within=0.01))
        stl.write(self.p / "inputs/clip.stl", box((0, 4), (0, 5), (0, 5))[:-6])  # the top is missing
        self.assertIn("not closed", self.ask(dict(what="x", mm=5, along="Z", at=[2, 2, 2], inside="plastic"), ok=False))


class Search(unittest.TestCase):
    def test_everyday_words_find_something(self):
        for word in ("tolerance", "warping", "overhang", "hinge", "PETG", "elephant foot", "stringing"):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                printos.main(["search", *word.split()])
            self.assertIn("knowledge/", out.getvalue())
        with self.assertRaises(ValueError):
            printos.main(["search", "zzzz"])

    def ask(self, question):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            printos.main(["search", *question.split()])
        return out.getvalue()

    def test_whole_questions_find_the_right_note(self):
        for question, note in {
                "what gap for a sliding joint": "joints.md [joints: Dovetail", "why does my print warp?": "failures.md",
                "how thick should walls be": "strength.md [strength: Walls", "magnet hole size": "fits.md [fits: Magnets",
                "how far can it bridge without support": "orientation.md [orientation: Bridges",
                "stringy hairs between parts": "failures.md", "maximum size the printer can make": "materials.md [materials: A1", "outdoor plant pot material": "materials.md"}.items():
            self.assertIn(note, self.ask(question), question)
        self.assertIn("256 x 256 x 256", self.ask("maximum size the printer can make"))
        self.assertIn("No note mentions: plant, pot", self.ask("outdoor plant pot material"))

    def test_long_notes_show_the_best_line_first(self):
        self.assertTrue(self.ask("elephant foot").split("failures.md")[1].splitlines()[1].startswith("  - Elephant foot"))

    def test_the_map_adds_linked_notes_and_is_not_needed(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(printos, "ROOT", Path(folder) / "PrintOS"):
            root = Path(folder) / "PrintOS"
            (root / "knowledge").mkdir(parents=True)
            (root / "graphify-out").mkdir()
            for name in ("joints", "fits", "strength"):
                (root / f"knowledge/{name}.md").write_text(f"# About {name}\nx\n")
            self.assertNotIn("Also linked", self.ask("fits"))
            edges = [{"source": "j", "target": "f", "relation": "references"}, {"source": "f", "target": "gone", "relation": "references"},
                     {"source": "f", "target": "s", "relation": "contains"}]
            nodes = [{"id": i, "source_file": f"knowledge/{n}.md"} for i, n in
                     (("j", "joints"), ("f", "fits"), ("s", "strength"), ("gone", "gone"))]
            graph = root / "graphify-out/graph.json"
            graph.write_text(json.dumps({"nodes": nodes, "links": edges}))
            self.assertIn("Also linked: knowledge/joints.md\n", self.ask("fits"))
            self.assertIn("Also linked: knowledge/fits.md\n", self.ask("joints"))
            for broken in ("{", "[]", "{}"):
                graph.write_text(broken)
                self.assertNotIn("Also linked", self.ask("fits"))


class Stl(unittest.TestCase):
    def test_turning(self):
        # A post 10 x 20 x 30. A quarter turn about X swaps depth and height; about Y swaps width and height.
        post = [(x, y, z) for x in (0, 10) for y in (0, 20) for z in (0, 30)] + [(0, 0, 0)]
        for degrees, size in (((0, 0, 0), [10, 20, 30]), ((90, 0, 0), [10, 30, 20]), ((0, 90, 0), [30, 20, 10]),
                              ((0, 0, 90), [20, 10, 30]), ((180, 0, 0), [10, 20, 30])):
            turned = stl.turn(post, degrees)
            self.assertEqual(stl.size(turned), size)
            self.assertAlmostEqual(min(p[2] for p in turned), 0)
        x, y, z = stl.turn([(1, 0, 0), (0, 0, -9)], (0, 0, 90))[0]
        self.assertEqual((round(x, 6), round(y, 6), z), (0, 1, 9))

    def test_both_kinds_of_file(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "a.stl"
            stl.write(path, TRIANGLE)
            self.assertEqual(path.stat().st_size, 84 + 50)
            self.assertEqual(struct.unpack_from("<I", path.read_bytes(), 80)[0], 1)
            self.assertEqual(stl.read(path), TRIANGLE)
            path.write_text("solid a\nfacet normal 0 0 1\nouter loop\nvertex 0 0 0\nvertex 1.0e1 0 0\nvertex 0 20 30\nendloop\nendfacet")
            self.assertEqual(stl.read(path), TRIANGLE)
            broken = struct.pack("<12fH", 0, 0, 0, float("nan"), *[0] * 9)
            for junk in (b"", b"not a model", bytes(80) + struct.pack("<I", 1) + broken, path.read_bytes()[:-60]):
                path.write_bytes(junk)
                with self.assertRaises(ValueError):
                    stl.read(path)
