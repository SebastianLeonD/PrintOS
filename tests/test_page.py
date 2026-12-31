"""Opens the real page in a hidden Chrome, where there is one."""
import base64
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from app import __main__ as server, parts, pictures
from core import __main__ as printos
import test_app

SWIFT = sys.platform == "darwin" and shutil.which("swiftc")  # Linux can have Swift too, but no Safari
CHROME = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")


@unittest.skipUnless(CHROME.exists(), "needs Chrome")
class Opened(test_app.Served):

    def dom(self, key, then=""):
        """The page as it stands after two seconds: Chrome writes it out once a slow picture has come. `then` is done on it first."""
        served = self.server.RequestHandlerClass

        class Slow(served):
            def do_GET(self):
                if self.path == "/slow":
                    time.sleep(2)
                super().do_GET()
        self.server.RequestHandlerClass = Slow
        with tempfile.TemporaryDirectory() as d:
            page = Path(d) / "page"
            shutil.copytree(server.PAGE, page)
            page.joinpath("index.html").write_text((page / "index.html").read_text() + '<img src="/slow" alt="">')
            page.joinpath("app.js").write_text((page / "app.js").read_text() + f"\nsetTimeout(() => {{ {then} }}, 800);")
            with mock.patch.object(server, "PAGE", page):
                return subprocess.run([CHROME, "--headless=new", f"--user-data-dir={d}/chrome", "--no-first-run", "--dump-dom",
                                       f"http://127.0.0.1:{self.server.server_port}/#{key}"], capture_output=True, text=True, timeout=60).stdout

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
        self.assertIn("2 parts need you", page)
        self.assertIn("Add a file", page)
        self.assertNotIn('role="alert"', page)

    def test_sizes_nobody_measured_stand_with_the_part(self):
        sizes = [dict(what="slot <b>wide</b>", mm=70, along="X", **{"from": "photo"}), dict(what="wall", mm=2, along="Y", **{"from": "choice"})]
        printos.save(self.one / "project.json", printos.read(self.one / "project.json") | dict(sizes=sizes))
        # A part that was never sliced has nothing to print, so it is sliced as far as a wrong size.
        folder = self.one / "runs/run-0001"
        folder.mkdir(parents=True)
        printos.save(folder / "run.json", dict(date="2026-12-31 01:00", why="x", state="failed", problems=["wrong"], inputs=dict(choices=printos.read(self.one / "project.json"))))
        page = self.dom(self.app.key, "document.querySelector('.tag').click(); setTimeout(() => { const box = document.querySelector('#say textarea'); box.value = 'half a thought'; "
                        "[...document.querySelectorAll('button')].find((b) => b.textContent === 'I measured it').click(); box.setAttribute('data-now', box.value); }, 300);")
        self.assertIn("Nobody measured: slot &lt;b&gt;wide&lt;/b&gt; (70 mm, read off a photo). If it has to fit", page)
        self.assertNotIn("wall (2", page)
        now = re.search(r'data-now="([^"]*)"', page)[1].replace("&lt;", "<").replace("&gt;", ">").replace("&#10;", "\n")
        self.assertEqual(now, "I measured slot <b>wide</b>:\nhalf a thought")

    def test_the_talk_folds_its_steps_and_shows_its_pictures(self):
        jpg = base64.b64decode("/9j/4AAQ")
        did = dict(who="did", text="Look at a.py", detail="/a.py")
        kept = pictures.take([base64.b64encode(jpg).decode()])
        chats = parts.DATA / "chats"
        chats.mkdir(parents=True)
        printos.save(chats / "new.json", dict(session="s", events=[dict(who="me", text="See <b>this</b>", pictures=kept), did, did, dict(who="ai", text="Fine"), did]))
        page = self.dom(self.app.key)
        self.assertIn('alt="Picture 1 of 1 you sent: See &lt;b&gt;this&lt;/b&gt;" src="blob:', page)
        self.assertEqual((page.count("<summary>Looked at 2 things</summary>"), page.count("<summary>Look at a.py</summary>")), (1, 3))

    def test_an_app_from_before_the_printed_lines_still_shows_the_page(self):
        with mock.patch.object(server, "FILES", {k: v for k, v in server.FILES.items() if k not in ("/print.js", "/add.js", "/ar.js")}):
            page = self.dom(self.app.key)
        self.assertIn("1 part needs you", page)
        self.assertNotIn("Add a file", page)

    def test_without_the_key_it_shows_nothing(self):
        page = self.dom("x" * 43)
        self.assertIn("Open PrintOS again", page)
        self.assertNotIn("One", page)


@unittest.skipUnless(SWIFT, "needs Apple's command line tools")
class InSafari(test_app.Served):
    """iPhones and the Mac window use Safari's engine, which is stricter than Chrome in places."""

    def text(self, key):
        with tempfile.TemporaryDirectory() as d:
            look = Path(d) / "look"
            subprocess.run([SWIFT, "-o", look, Path(__file__).with_name("webkit.swift")], check=True, capture_output=True, timeout=60)
            return subprocess.run([look, f"http://127.0.0.1:{self.server.server_port}/#{key}"], capture_output=True, text=True, timeout=30).stdout

    def test_it_reaches_the_server(self):
        said = self.text(self.app.key)
        self.assertIn("1 part needs you", said)
        self.assertIn("One", said)
        self.assertNotIn("does not answer", said)


if __name__ == "__main__":
    unittest.main()
