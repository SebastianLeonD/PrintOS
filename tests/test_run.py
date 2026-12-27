import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from test_bambu import example


class RunTests(unittest.TestCase):
    def test_evidence(self):
        with tempfile.TemporaryDirectory() as d:
            project = Path(d) / 'project'
            studio = Path(d) / 'studio'
            studio.write_text('#!/bin/sh\ncp "$7" "$6"\n')
            studio.chmod(0o700)

            def cli(command, *args, ok=True):
                r = subprocess.run([sys.executable, '-m', 'core', command, project, *args],
                                   capture_output=True, text=True,
                                   env=dict(os.environ, BAMBU_STUDIO=str(studio)))
                self.assertEqual(r.returncode == 0, ok, r.stderr)

            cli('new', 'Make an interlocking block')
            source = project / 'inputs/project.3mf'
            source.write_bytes(example().getvalue())
            cli('slice', '--source-note', 'fixture')
            plate, = (project / 'outputs').glob('*/slice.3mf')
            cli('status')
            cli('verify', plate)
            (project / 'inputs/new.step').touch()
            cli('status', ok=False)
            cli('verify', plate, ok=False)
            cli('status', ok=False)
            cli('slice', '--source-note', 'updated')
            cli('status')
            latest, = set((project / 'outputs').glob('*/slice.3mf')) - {plate}
            latest_record = latest.with_name("run.json").read_bytes()
            partial = json.loads(latest_record)
            del partial["source_note"]
            latest.with_name('run.json').write_text(json.dumps(partial))
            cli('status', ok=False)
            studio.write_text('#!/bin/sh\nexit 1\n')
            cli('slice', '--source-note', 'failed', ok=False)
            cli('status', ok=False)
            latest.with_name('run.json').write_bytes(latest_record)
            cli('verify', latest, ok=False)
            cli('status', ok=False)
