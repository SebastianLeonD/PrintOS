import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class ProjectTests(unittest.TestCase):
    def test_lifecycle(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "clip"

            def run(command, *args):
                return subprocess.run([sys.executable, "-m", "core", command, p, *args],
                                      capture_output=True, text=True)

            result = run("new", "Make a block with screw holes")
            self.assertIn("skills/fit/", result.stdout)
            self.assertNotIn("skills/review/", result.stdout)
            self.assertNotEqual(run("new", "overwrite").returncode, 0)
            self.assertEqual(run("plan").stdout, result.stdout)
            self.assertNotEqual(run("status").returncode, 0)
            (p / "inputs/model.py").touch()
            plate = p / "outputs/test.3mf"
            plate.touch()
            self.assertNotEqual(run("verify", plate).returncode, 0)
            self.assertIn("Cannot verify", run("status").stderr)
            plate.write_bytes(b"changed")
            self.assertIn("Stale", run("status").stderr)
