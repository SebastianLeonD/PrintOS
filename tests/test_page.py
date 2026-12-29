"""Opens the real page in a hidden Chrome, where there is one."""
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from core import __main__ as printos
from test_app import Page as Served

CHROME = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")


@unittest.skipUnless(CHROME.exists(), "needs Chrome")
class Opened(unittest.TestCase):
    setUp, part, run_of, show = Served.setUp, Served.part, Served.run_of, Served.show

    def dom(self, key):
        with tempfile.TemporaryDirectory() as d:
            url = f"http://127.0.0.1:{self.server.server_port}/#{key}"
            return subprocess.run([CHROME, "--headless=new", f"--user-data-dir={d}", "--no-first-run", "--timeout=2500", "--dump-dom", url],
                                  capture_output=True, text=True, timeout=60).stdout

    def test_it_shows_the_parts_and_text_can_not_act(self):
        bad = "<img src=x onerror=\"document.title='acted'\"><script>document.title='acted'</script>"
        printos.save(self.one / "project.json", printos.read(self.one / "project.json") | dict(request=bad))
        self.part("a<b>bold").joinpath("log.json").write_text("{")
        away = self.part("gone")
        printos.log(away, kind="away", text="x", run=None)
        page = self.dom(self.app.key)
        self.assertIn("<title>PrintOS</title>", page)
        tags = re.findall(r'<button class="tag (\w+)[^>]*>(.*?)<small>(.*?)</small>', page)
        self.assertEqual(sorted(tags), [("broken", "A&lt;b&gt;bold", "Can't be read"), ("empty", "One", "Nothing sliced yet")])
        self.assertIn("Put away", page)
        self.assertIn("Needs you", page)
        self.assertNotIn('role="alert"', page)

    def test_without_the_key_it_shows_nothing(self):
        page = self.dom("x" * 43)
        self.assertIn("Open PrintOS again", page)
        self.assertNotIn("One", page)


if __name__ == "__main__":
    unittest.main()
