"""The ready-made joints, drawn by the real CAD tool."""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import __main__ as printos


@unittest.skipUnless(os.environ.get("PRINTOS_CAD") and shutil.which("cad"), "needs text-to-cad: PRINTOS_CAD=1")
class Joints(unittest.TestCase):
    def test_they_are_what_was_printed(self):
        here = Path(__file__).resolve()
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ):
            printos.choose_cad()
            ran = subprocess.run(["cad", "run", here.with_name("real_joints.py"), here.parents[1] / "skills/fit/printed_joints.py"],
                                 cwd=d, capture_output=True, text=True, timeout=600)
        self.assertEqual(ran.returncode, 0, (ran.stdout + ran.stderr)[-900:])
        self.assertIn("joints fine", ran.stdout)
