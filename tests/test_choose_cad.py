"""Which `cad` builds a design: Studio's where it is installed and works, else the one on PATH."""
import contextlib
import io
import os
import unittest
from pathlib import Path
from unittest import mock

import test_project
from core import __main__ as printos

# Says which one ran and what it was given. A server start is only written down.
FAKE_CAD = """#!/bin/sh
if [ "$1 $2" = "server start" ]; then echo "$CAD_ENGINE_PORT $CAD_ENGINE_DIR $UV_OFFLINE" >> "{log}"; echo no room >&2; exit {code}; fi
echo "{name} $CAD_ENGINE_PORT $CAD_TELEMETRY $CAD_UPDATE_CHECK $*" > "{said}"
exit 7
"""


class ChooseCad(test_project.Workbench):
    def cad(self, folder, name, code=0):
        path = self.root / folder / "cad"
        path.parent.mkdir(parents=True)
        path.write_text(FAKE_CAD.format(log=self.root / "starts", said=self.root / "said", name=name, code=code))
        path.chmod(0o755)

    def setUp(self):
        super().setUp()
        self.cad("bin", "released")
        self.env = dict(PATH=f"{self.root}/bin:/usr/bin:/bin")
        self.home = self.root / ".text-to-cad-studio"

    def ran(self, *words, **env):
        with mock.patch.dict(os.environ, self.env | env), contextlib.redirect_stderr(io.StringIO()) as err:
            with self.assertRaises(SystemExit) as end:
                printos.main(["cad", *words])
        self.assertEqual(end.exception.code, 7)  # cad's own answer is passed on
        self.err = err.getvalue()
        return (self.root / "said").read_text().rstrip("\n")

    def test_without_studio_nothing_changes(self):
        self.assertEqual(self.ran("--version"), "released    --version")
        self.assertFalse((self.root / "starts").exists())

    def test_studio_is_used_with_an_offline_server_of_our_own(self):
        self.cad(".text-to-cad-studio/bin", "studio")
        self.assertEqual(self.ran("run", "a b", "--help"), "studio 3346 0 0 run a b --help")
        self.assertEqual((self.root / "starts").read_text(), f"3346 {self.root}/.printos/cad/engine 1\n")

    def test_inside_studio_its_settings_are_left_alone(self):
        self.cad(".text-to-cad-studio/bin", "studio")
        self.assertEqual(self.ran("model", CAD_LAUNCHER_DIR="/x", CAD_ENGINE_PORT="9"), "released 9   model")
        self.assertFalse((self.root / "starts").exists())

    def test_a_broken_studio_does_not_stop_printos(self):
        self.cad(".text-to-cad-studio/bin", "studio", code=1)
        self.assertEqual(self.ran("model"), "released    model")
        self.assertRegex(self.err, r"(?s)cannot build sketches.*no room")

    def test_a_studio_that_cannot_run_at_all_does_not_either(self):
        self.cad(".text-to-cad-studio/bin", "studio")
        (self.home / "bin/cad").write_text("#!/gone/after/the/app/was/deleted\n")
        self.assertEqual(self.ran("model"), "released    model")

    def test_nothing_drawn_lands_in_the_public_folder(self):
        # The tests run from the PrintOS folder, as an agent does.
        self.assertTrue(Path.cwd().is_relative_to(printos.ROOT))
        for words in (["run"], ["run", "clip.py"], ["run", "core/clip.py"], ["model", "export", "id", "clip.stl"],
                      ["model", "snapshot", "id", str(printos.ROOT / "out.PNG")]):
            with self.subTest(words), mock.patch.dict(os.environ, self.env), self.assertRaisesRegex(ValueError, "which is public"):
                printos.main(["cad", *words])
        self.assertFalse((self.root / "said").exists())
        self.assertIn("export id /tmp/clip.stl", self.ran("model", "export", "id", "/tmp/clip.stl"))
        self.assertIn("inspect id 0.5", self.ran("model", "inspect", "id", "0.5"))

    def test_a_design_builds_beside_its_project(self):
        # What it writes by a bare name goes to view/, because a file in inputs/ would count as a change to the design.
        self.start()
        script = self.p / "inputs/clip.py"
        script.write_text("x")
        path = self.root / "bin/cad"
        path.write_text(path.read_text().replace("exit 7", "pwd -P >> '%s'; exit 7" % (self.root / "said")))
        self.assertEqual(self.ran("run", str(script), "out.stl").splitlines(), [f"released    run {script} out.stl", str(self.p / "view")])
        loose = self.root / "loose.py"
        loose.write_text("x")
        self.assertEqual(self.ran("run", str(loose)).splitlines()[1], str(self.root))

    def test_slice_builds_with_studio(self):
        self.cad(".text-to-cad-studio/bin", "studio")
        self.start(build=["cad", "run", "clip.py"])
        self.assertIn("The design script failed", self.run_("slice", "--why", "x", ok=False, **self.env))
        self.assertEqual((self.root / "said").read_text(), "studio 3346 0 0 run clip.py\n")

    def test_a_design_without_cad_starts_no_server(self):
        self.cad(".text-to-cad-studio/bin", "studio")
        self.start()
        self.run_("slice", "--why", "x", **self.env)
        self.assertFalse((self.root / "starts").exists())

    def test_strength_and_motion_use_studio_too(self):
        self.cad(".text-to-cad-studio/bin", "studio")
        self.start()
        for name in ("clip.step", "load.json", "hinge.py"):
            (self.p / "inputs" / name).write_text("{}")
        self.run_("slice", "--why", "x")
        for command in (("strength", "clip.step", "load.json"), ("motion", "hinge.py", "hinge")):
            with self.subTest(command[0]):
                (self.root / "said").unlink(missing_ok=True)
                self.run_(*command, ok=False, **self.env)
                self.assertTrue((self.root / "said").read_text().startswith("studio 3346 "))


if __name__ == "__main__":
    unittest.main()
