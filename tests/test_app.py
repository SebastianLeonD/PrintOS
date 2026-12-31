"""The app's rules: who may ask it anything, what Claude may do unasked, and that it shows what the records say."""
import gzip
import http.client
import json
import os
import struct
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from app import bambu, chat, parts
from app.__main__ import App, Server, handler
from core import __main__ as printos

FAKE = Path(__file__).with_name("fake_claude.py")


class Folder(unittest.TestCase):
    """A private folder with one part in it, never the owner's."""

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = Path(d.name).resolve()
        fake = self.home / "claude"
        fake.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{FAKE}" "$@"\n')
        fake.chmod(0o755)
        for name, value in dict(HOME=self.home, PROJECTS=self.home / "Projects", DATA=self.home / "data", jobs={}, turned={}).items():
            patch = mock.patch.object(parts, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        env = mock.patch.dict(os.environ, PRINTOS_CLAUDE=str(fake), ANTHROPIC_API_KEY="x")
        env.start()
        self.addCleanup(env.stop)
        self.one = self.part("one")

    def part(self, name, **more):
        folder = parts.PROJECTS / name
        (folder / "inputs").mkdir(parents=True)
        printos.save(folder / "project.json", dict(request="A block", profile="a1", profile_changes={}, build=["python3", "make.py"], models=["a.stl"],
                                                   sizes=[], rotate=[0, 0, 0], settings=dict(wall_loops=2, sparse_infill_density="15%", enable_support=False)) | more)
        return folder

    def run_of(self, project, number, stl=b"", state="done", problems=(), **more):
        folder = project / "runs" / f"run-{number:04d}"
        (folder / "source").mkdir(parents=True)
        if stl is not None:
            (folder / "source/a.stl").write_bytes(bytes(80) + struct.pack("<I", 1) + struct.pack("<12fH", 0, 0, 0, 0, 0, 1, 10, 0, 1, 0, 20, 31, 0) + stl)
        printos.save(folder / "run.json", dict(date="2026-01-01 10:00", why="First", state=state, problems=list(problems), sha256=f"{number}",
                                               inputs=dict(choices=printos.load(project), profile={}), measured=[]) | more)
        return folder


class Designing(Folder):
    """What "Let it design" covers. Written from the rule: a part's own design, and PrintOS commands that stand alone."""

    def bash(self, command):
        return chat.designing("Bash", dict(command=command))

    def core(self, rest, folder=None):
        return self.bash(f'cd "{folder or parts.ROOT}" && python3 -m core {rest}')

    def test_commands_it_covers(self):
        one = self.one
        for rest in (f"slice {one} --why 'Wider (by 2 mm); see $5 & more'", f'slice "{one}" --why "Hole (8.2 mm), wider; better"', f"status {one}", f"orient {one} --pose=45,0,0",
                     f'note {one} "Uses 0.2 mm"', f'new {parts.PROJECTS}/hook "A hook"', "search which gap slides", "new --help", f"slice --why 'x y' {one}", f"slice --why=x {one}", "heat PLA --watts 1,2 --room 20,30 --wall 2 --box 9,9,9",
                     os.path.relpath(one, parts.ROOT).join(["status ", ""])):
            self.assertTrue(self.core(rest), rest)

    def test_commands_that_ask(self):
        one = self.one
        for rest in (f"ready {one} /tmp/x.3mf", f"ready {one} /tmp/x.3mf --override yes", "cad server start", f"slice {one} --why x; brew install y", f"slice {one} --why x && ls",
                     f"slice {one} --why x | sh", f"slice {one} --why $(brew install y)", f'slice {one} --why "$(id)"', f'slice {one} --why "`id`"', f"slice {one} --why x > /tmp/y",
                     f"slice {one} --why x\nbrew install y", f"slice {one} --why x &", f"slice {one} --why *(e:id:)", "slice /tmp/elsewhere --why x", f"slice {parts.PROJECTS} --why x",
                     f"slice {one}/inputs --why x", f"new {self.home}/other x", f"new {parts.ROOT}/x y", f"slice {one}/../../x --why x", f"--help slice {one}", f"slice --why {one}", f"status =ls", f"heat =ls", f"note {one} =ls", f"slice --why x /tmp/y", "slice", ""):
            self.assertFalse(self.core(rest), rest)
        for command in (f"python3 -m core status {one}", f"cd /tmp && python3 -m core status {one}", f"cd {self.home} && python3 -m core status {one}", "ls", "", "brew install x",
                        f'PATH=/tmp cd "{parts.ROOT}" && python3 -m core status {one}', f'cd "{parts.ROOT}" && python3 -m core.slicer {one}', f'cd "{parts.ROOT}" && python3 -m app status {one}',
                        f'cd "{parts.ROOT}" && python3 -c x status {one}', f'cd "{parts.ROOT}" ; python3 -m core status {one}'):
            self.assertFalse(self.bash(command), command)

    def test_looking_at_the_owners_models_needs_no_yes(self):
        a, b = f"{self.one}/runs/run-0001/source/a.stl", f"{self.one}/runs/run-0001/source/b.3mf"
        for rest in (f"look '{a}'", f"look '{a}' '{b}' --cut Y=12.5 --near=0,-5,3", f"measure '{a}#2' --at=0,0,3 --at 1,2,3", f"fits '{a}' '{b}' --turn=180,0,0 --move=0,71.8,38 --from=0,0,50", "fits --help"):
            self.assertTrue(self.core(rest), rest)
            self.assertNotIn("If you do not know", rest if "--help" in rest else chat.plainly("Bash", dict(command=f'cd "{parts.ROOT}" && python3 -m core {rest}'))[1])
        (self.one / "inputs/out.stl").symlink_to("/tmp/out.stl")
        for rest in ("look", "look --cut Y=1", "look /etc/passwd", "measure /tmp/a.stl", f"measure '{self.one}/project.json'", f"measure '{self.one}/../../a.stl'", f"look '{self.one.parent}/a.stl'",
                     f"look '{a}' --out=/tmp/x", f"look '{a}' --cut /tmp/x.stl", f"look '{a}' --near", f"fits '{a}' /tmp/b.stl", f"measure '{self.one}/.hidden/a.stl'", f"look '{self.one}/inputs/out.stl'"):
            self.assertFalse(self.core(rest), rest)

    def test_a_build_command_that_does_more_than_run_the_script_asks(self):
        for build, good in ((["cad", "run", "make.py"], True), (["python3", "make.py"], True), ([], True), (["brew", "install", "x"], False), (["cad", "run", "--with", "x", "make.py"], False),
                            (["sh", "-c", "x"], False), (["python3", "-c", "x"], False), (["python3", "../make.py"], False), (["uv", "run", "make.py"], False), (["python3"], False), (["python3", "-cx.py"], False), (["cad", "run", "-wx.py"], False)):
            printos.save(self.one / "project.json", printos.read(self.one / "project.json") | dict(build=build))
            for command in ("slice {} --why x", "orient {}", "strength {} a.step load.json", "motion {} make.py hinge"):
                self.assertEqual(self.core(command.format(self.one)), good, (command, build))
            self.assertTrue(self.core(f"status {self.one}"))
        printos.save(self.one / "project.json", printos.read(self.one / "project.json") | dict(build=["python3", "make.py"]))
        self.assertTrue(self.core(f"motion {self.one} make.py hinge --gap 0.2"))
        self.assertFalse(self.core(f"motion {self.one} ../../x.py hinge"))
        (self.one / "inputs/make.py").symlink_to("/tmp/other.py")
        self.assertFalse(self.core(f"slice {self.one} --why x"))
        (self.one / "project.json").write_text("{")
        self.assertFalse(self.core(f"slice {self.one} --why x"))
        self.assertFalse(chat.designing("Bash", dict(command=f'cd "{parts.ROOT}" && python3 -m core status {self.one}', dangerouslyDisableSandbox=True)))

    def test_files_it_covers(self):
        one = self.one
        (one / "inputs/out").symlink_to(self.home)
        for path, good in ((one / "inputs/make.py", True), (one / "inputs/deep/er.py", True), (one / "project.json", True), (one / "log.json", False), (one / "runs/run-0001/run.json", False),
                           (one / "inputs/../../../x.py", False), (one / "inputs/out/x.py", False), (one / "inputs/.hidden", False), (one / "inputs/uv.toml", False), (one / "inputs", False),
                           (parts.PROJECTS / "project.json", False), (self.home / "AGENTS.md", False), (parts.ROOT / "core/check.py", False), ("make.py", False)):
            text = (one / "project.json").read_text() if str(path).endswith("json") else "width = 3"
            self.assertEqual(chat.designing("Write", dict(file_path=str(path), content=text)), good, path)
        for name in ("run.sh", "x.pth", "A.TOML", "make"):
            self.assertFalse(chat.designing("Write", dict(file_path=str(one / "inputs" / name), content="")), name)
        (one / "inputs/can.py").write_text("")
        script = one / "inputs/make.py"
        for text, good in (("import subprocess", False), ("os.system('x')", False), ("from urllib.request import urlopen", False), ("shutil.rmtree('/')", False), ("__import__('os')", False),
                           ("from pathlib import Path", False), ("eval('1')", False), ("import \uff53ubprocess", False), ("math.\uff53ystem('x')", False), ("import json\njson.codecs.open('x')", False),
                           ("import random\nrandom._os", False), ("import pty", False), ("from bd_warehouse.thread import IsoThread\nfrom bd_warehouse.gear import SpurGear as G", True), ("import bd_warehouse.fastener as f", False),
                           ("import bd_warehouse", False), ("from bd_warehouse import fastener", False), ("from bd_warehouse.fastener import resources", False), ("from bd_warehouse.fastener import *", False),
                           ("from bd_warehouse.fastener import IsoThread, is_safe", False), ("from bd_warehouse.fastener import Path", False), ("().__class__", False), ("from math import os", False), ("import cad.os", False), ("getattr(a, 'b')", False),
                           ("open('x', 'w')", False), ("part.export('/tmp/x.stl')", False), ("part.export('../x.stl')", False), ("# /// script\n# dependencies = ['x']\n# ///", False), ("width = ", False),
                           ("import math\nimport build123d as bd\nfrom cad import model\nfrom can import can\n# remove the sharp edge of the coordinate system\n"
                            "@model\ndef a():\n    return bd.Box(1, 2, 3)\nif __name__ == '__main__':\n    a().export('a.stl')\n", True)):
            self.assertEqual(chat.designing("Write", dict(file_path=str(script), content=text)), good, text)
            script.write_text("X")
            self.assertEqual(chat.designing("Edit", dict(file_path=str(script), old_string="X", new_string=text)), good, text)
        script.write_text("import subXprocess")
        self.assertFalse(chat.designing("Edit", dict(file_path=str(script), old_string="X", new_string="")))  # completes a word
        config = one / "project.json"
        self.assertFalse(chat.designing("Edit", dict(file_path=str(config), old_string='"python3"', new_string='"sh"')))
        self.assertTrue(chat.designing("Edit", dict(file_path=str(config), old_string='"15%"', new_string='"20%"')))
        for tool in ("WebFetch", "Agent", "NotebookEdit", "mcp__x__y", "bash"):
            self.assertFalse(chat.designing(tool, dict(file_path=str(one / "inputs/make.py"), content="", command="ls")), tool)
        for given in (None, [], "x", 5, dict(file_path="/\ud800", content=""), dict(file_path="/a\0b", content=""), {}, dict(file_path=None, content=""), dict(file_path=str(one / "inputs/a.py")), dict(file_path=str(one / "inputs/a.py"), content=3)):
            for tool in ("Write", "Edit", "Bash"):
                self.assertFalse(chat.designing(tool, given), given)


class Served(Folder):
    def setUp(self):
        super().setUp()
        self.app = App()
        self.server = Server(("127.0.0.1", 0), handler(self.app))
        self.app.port = self.server.server_port
        threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)


class Page(Served):
    def ask(self, method, path, body=None, **headers):
        c = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=30)
        self.addCleanup(c.close)
        c.request(method, path, body if body is None or isinstance(body, bytes) else json.dumps(body), {"X-Key": self.app.key} | {k.replace("_", "-"): v for k, v in headers.items()})
        r = c.getresponse()
        data = r.read()
        data = gzip.decompress(data) if r.headers["Content-Encoding"] == "gzip" else data
        return r.status, json.loads(data) if "json" in r.headers["Content-Type"] else data

    def talk(self, name="", until=lambda c: not c["busy"]):
        for _ in range(400):
            c = self.ask("GET", f"/api/chat?name={name}")[1]
            if until(c):
                return c
            time.sleep(0.02)
        self.fail(f"never got there: {c}")

    def test_only_with_the_key_and_only_under_its_own_name(self):
        posts = [f"/api/{x}" for x in ("send", "answer", "stop", "forget", "slice", "result", "away", "open")]
        for key in ("", "x", self.app.key[:-1], self.app.key + "x", "é"):
            for path in ("/api/parts", "/api/busy", "/api/chat", "/api/model?name=one&run=run-0001"):
                self.assertEqual(self.ask("GET", path, X_Key=key.encode())[0], 403, path)
            for path in posts:
                self.assertEqual(self.ask("POST", path, dict(name="one", text="hi"), X_Key=key.encode())[0], 403, path)
        for host in ("evil.example", f"evil.example:{self.server.server_port}", "127.0.0.1", f"localhost:{self.server.server_port}"):
            self.assertEqual(self.ask("GET", "/api/parts", Host=host)[0], 403, host)
            self.assertEqual(self.ask("GET", "/", Host=host)[0], 403, host)
        self.assertEqual(printos.history(self.one), [])
        self.assertEqual(self.ask("GET", "/api/parts")[0], 200)
        self.assertNotIn(self.app.key.encode(), b"".join(self.ask("GET", p, X_Key="")[1] for p in ("/", "/app.js", "/view.js", "/app.css")))
        self.assertEqual(self.server.server_address[0], "127.0.0.1")

    def test_the_phone_comes_in_only_as_the_owner(self):
        mine = dict(Host="mac.tail.ts.net:8871", Tailscale_User_Login="me@x.org", X_Key="", Origin="https://mac.tail.ts.net:8871")
        said = json.dumps(dict(User={"7": dict(LoginName="me@x.org")}, Self=dict(UserID=7, DNSName="mac.tail.ts.net.")))
        look, change = (lambda **h: self.ask("GET", "/api/parts", **mine | h)[0]), (lambda **h: self.ask("POST", "/api/result", dict(name="one", text=""), **mine | h)[0])
        self.assertEqual((look(), change()), (403, 403))  # off until the owner turns it on
        with mock.patch("app.__main__.tailscale", return_value=said) as run:
            self.assertEqual(self.ask("POST", "/api/phone", dict(on=True))[0], 200)
            run.assert_called_with("serve", "--bg", "--https=8871", f"http://127.0.0.1:{self.app.port}")
            self.assertTrue((parts.DATA / "phone").exists())
            self.assertEqual((look(), change()), (200, 400))
            self.assertEqual(self.ask("GET", "/", Host="mac.tail.ts.net:8871")[0], 200)
            for h in (dict(Tailscale_User_Login="you@x.org"), dict(Tailscale_User_Login=""), dict(Host="mac.tail.ts.net"), dict(Host="evil.example:8871")):
                self.assertEqual((look(**h), change(**h)), (403, 403), h)
            for origin in ("https://evil.example", "", "null", "http://mac.tail.ts.net:8871"):
                self.assertEqual(change(Origin=origin), 403, origin)
            self.assertEqual(look(Host=f"127.0.0.1:{self.app.port}"), 403)  # being the owner there does not replace the key here
            self.assertEqual(self.ask("GET", "/api/parts")[1]["phone"]["url"], "https://mac.tail.ts.net:8871")
            self.ask("POST", "/api/phone", dict(on=False))
            run.assert_called_with("serve", "--https=8871", "off")
        self.assertEqual((look(), change()), (403, 403))
        self.assertFalse((parts.DATA / "phone").exists())

    def test_names_lead_nowhere_else(self):
        (self.home / "secret").mkdir()
        (self.home / "secret/project.json").write_text("{}")
        self.run_of(self.one, 1)
        for name in ("../secret", "..", ".", "one/", "one/../one", "/etc", "two", "%2e%2e", "one%00"):
            self.assertEqual(self.ask("GET", f"/api/model?name={name}&run=run-0001")[0], 400, name)
            self.assertEqual(self.ask("GET", f"/api/chat?name={name}")[0], 400, name)
            self.assertEqual(self.ask("POST", "/api/result", dict(name=name, text="x"))[0], 400, name)
        for q in ("run=../run-0001", "run=run-0002", "run=", "run=run-0001&n=5", "run=run-0001&n=x"):
            self.assertIn(self.ask("GET", f"/api/model?name=one&{q}")[0], (400, 404), q)
        for path in ("/../core/stl.py", "/app/chat.py", "/index.html", "/api/nothing"):
            self.assertEqual(self.ask("GET", path)[0], 404, path)
        self.assertFalse((self.home / "data/chats").exists() and any("secret" in p.name for p in (self.home / "data/chats").iterdir()))

    def test_a_model_file_outside_the_version_is_refused(self):
        printos.save(self.one / "project.json", printos.read(self.one / "project.json") | dict(models=["../../../../../x.stl"]))
        self.run_of(self.one, 1)
        (self.home / "x.stl").write_bytes(b"solid")
        self.assertEqual(self.ask("GET", "/api/model?name=one&run=run-0001")[0], 400)

    def test_unreadable_messages(self):
        for body in (b"", b"[]", b"{", b'{"name": 3}', b'"x"'):
            self.assertEqual(self.ask("POST", "/api/send", body)[0], 400, body)
        self.assertEqual(self.ask("POST", "/api/send", b"{}", Content_Length="2000000")[0], 400)
        self.assertEqual(self.ask("POST", "/api/send", dict(name="one", text="  "))[0], 400)
        self.assertEqual(self.ask("POST", "/api/nothing", {})[0], 404)

    def test_the_model_lies_as_it_is_printed(self):
        printos.save(self.one / "project.json", printos.read(self.one / "project.json") | dict(rotate=[90, 0, 0]))
        self.run_of(self.one, 1)
        data = self.ask("GET", "/api/model?name=one&run=run-0001")[1]
        self.assertEqual(struct.unpack_from("<I", data, 80)[0], 1)
        found = [round(v, 3) for v in struct.unpack_from("<12fH", data, 84)[3:12]]
        self.assertEqual(found, [0, -1, 0, 10, -1, 0, 0, -31, 20])  # y becomes z, z becomes minus y

    # ---- the chat
    def test_it_asks_and_each_answer_reaches_claude(self):
        self.ask("POST", "/api/send", dict(name="one", text=json.dumps([["Bash", dict(command="ls /", description="Look")], ["Bash", dict(command="brew install x")]])))
        for answer in ("yes", "no"):
            c = self.talk("one", lambda c: any(e["who"] == "ask" and not e.get("answer") for e in c["events"]))
            event = c["events"][-1]
            self.assertFalse(event["design"])
            self.assertEqual(self.ask("POST", "/api/answer", dict(name="one", id=event["id"], answer="design"))[0], 400)
            self.assertEqual(self.ask("POST", "/api/answer", dict(name="one", id=event["id"], answer="maybe"))[0], 400)
            self.assertEqual(self.ask("POST", "/api/answer", dict(name="one", id=event["id"], answer=answer))[0], 200)
            self.ask("POST", "/api/answer", dict(name="one", id=event["id"], answer="yes"))  # a second answer changes nothing
        said = json.loads(self.talk("one")["events"][-1]["text"])
        self.assertEqual(said, dict(answers=["allow", "deny"], session="s1", resumed=False, cwd=str(self.home), keys=[], offline="1", mode="manual"))
        self.assertEqual([e.get("answer") for e in self.talk("one")["events"] if e["who"] == "ask"], ["yes", "no"])

    def test_let_it_design_lasts_one_answer_and_covers_only_designing(self):
        design = ["Write", dict(file_path=str(self.one / "inputs/make.py"), content="w = 1")]
        guarded = [*design, dict(decision_reason_type="hook", decision_reason="This downloads")]
        self.ask("POST", "/api/send", dict(name="one", text=json.dumps([design, design, ["Bash", dict(command="brew install x")], guarded, design])))
        waits = lambda c: any(e["who"] == "ask" and not e.get("answer") for e in c["events"])
        for answer, title in (("design", "Write make.py"), ("no", "Run a command"), ("no", "Write make.py")):
            event = self.talk("one", waits)["events"][-1]
            self.assertEqual(event["text"], title)
            self.ask("POST", "/api/answer", dict(name="one", id=event["id"], answer=answer))
        self.assertEqual(event["warn"], "This downloads")
        c = self.talk("one")
        self.assertEqual(json.loads(c["events"][-1]["text"])["answers"], ["allow", "allow", "deny", "deny", "allow"])
        self.ask("POST", "/api/send", dict(name="one", text=json.dumps([design])))
        event = self.talk("one", waits)["events"][-1]  # a new answer asks again
        self.ask("POST", "/api/answer", dict(name="one", id=event["id"], answer="no"))
        self.assertTrue(json.loads(self.talk("one")["events"][-1]["text"])["resumed"])

    def test_one_at_a_time_stop_and_start_over(self):
        self.ask("POST", "/api/send", dict(name="one", text="sleep"))
        self.talk("one", lambda c: c["live"])
        self.assertEqual(self.ask("POST", "/api/send", dict(name="one", text="more"))[0], 400)
        self.assertEqual(self.ask("POST", "/api/forget", dict(name="one"))[0], 400)
        self.assertEqual(self.ask("GET", "/api/busy")[1], dict(busy=["one"]))
        self.ask("POST", "/api/stop", dict(name="one"))
        c = self.talk("one")
        self.assertEqual([(e["who"], e["text"]) for e in c["events"]], [("me", "sleep"), ("ai", "Half a sen"), ("note", "Stopped")])
        self.ask("POST", "/api/forget", dict(name="one"))
        self.assertEqual(self.talk("one")["events"], [])
        self.assertFalse((parts.DATA / "chats/part-one.json").exists())

    def test_stop_while_it_asks_revokes_the_question(self):
        self.ask("POST", "/api/send", dict(name="one", text=json.dumps([["Bash", dict(command="x")]])))
        event = self.talk("one", lambda c: c["events"][-1]["who"] == "ask")["events"][-1]
        with mock.patch.object(chat.threading, "Timer", lambda _, f, a: threading.Thread(target=f, args=a)):
            self.ask("POST", "/api/stop", dict(name="one"))
        c = self.talk("one")
        self.assertEqual(next(e for e in c["events"] if e["who"] == "ask")["answer"], "gone")
        self.ask("POST", "/api/answer", dict(name="one", id=event["id"], answer="yes"))
        self.assertEqual(next(e for e in self.talk("one")["events"] if e["who"] == "ask")["answer"], "gone")

    def test_a_question_claude_takes_back_can_not_be_answered(self):
        self.ask("POST", "/api/send", dict(name="one", text="withdraw"))
        c = self.talk("one", lambda c: any(e.get("answer") == "gone" for e in c["events"]))
        first, second = [e for e in c["events"] if e["who"] == "ask"]
        self.assertEqual((first["answer"], second.get("answer")), ("gone", None))
        for event in (first, second):
            self.ask("POST", "/api/answer", dict(name="one", id=event["id"], answer="yes"))
        self.assertEqual(self.talk("one")["events"][-1]["text"], "w2 allow")

    def test_an_answer_that_did_not_arrive_does_not_count(self):
        c = self.app.chat("one")
        c.process = mock.Mock()
        c.process.stdin.write.side_effect = BrokenPipeError
        c.asked("q", dict(subtype="can_use_tool", tool_name="Write", input=dict(file_path=str(self.one / "inputs/make.py"), content="")))
        c.answer(c.events[-1]["id"], "design")
        self.assertEqual((c.events[-1]["answer"], c.free), ("gone", False))

    def test_questions_speak_plainly(self):
        self.assertEqual(chat.plainly("Bash", dict(command=f'cd "{parts.ROOT}" && python3 -m core ready {self.one} /x/01.3mf', description="x"))[0], "Put it in the folder you print from")
        for command in ("brew install x", f'cd "{parts.ROOT}" && python3 -m core ready a b; brew install x'):  # never dressed up as something harmless
            self.assertEqual(chat.plainly("Bash", dict(command=command))[0], "Run a command")
        title, _, change, path = chat.plainly("Edit", dict(file_path="/a/b.py", old_string="w = 1\nh = 2", new_string="w = 3\nh = 2"))
        self.assertEqual((title, change, path), ("Change b.py", "- w = 1\n+ w = 3", "/a/b.py"))

    def test_what_went_wrong_is_said(self):
        for text, said in (("die", "no sign-in"), ("limit", "You've hit your limit")):
            self.ask("POST", "/api/send", dict(name="one", text=text))
            self.assertEqual(self.talk("one")["events"][-1], dict(who="error", text=said))
        with mock.patch.dict(os.environ, PRINTOS_CLAUDE="/nowhere/claude"):
            self.ask("POST", "/api/send", dict(name="one", text="hi"))
            self.assertIn("Claude Code is not on this Mac", self.talk("one")["events"][-1]["text"])

    def test_a_chat_outlives_the_app_and_belongs_to_its_part(self):
        self.part("two")
        self.ask("POST", "/api/send", dict(name="one", text="hi"))
        self.talk("one")
        self.assertEqual(self.talk("two")["events"], [])
        again = App().chat("one")
        self.assertEqual((again.session, again.events[0]["text"]), ("s1", "hi"))
        self.assertEqual((parts.DATA / "chats").stat().st_mode & 0o077, 0)

    def test_a_new_idea_moves_to_the_part_it_became(self):
        self.ask("POST", "/api/send", dict(text="make hook"))
        c = self.talk("", lambda c: c["moved"])
        self.assertEqual((c["moved"], c["events"]), ("hook", []))
        moved = self.talk("hook")
        self.assertEqual((moved["events"][0]["text"], moved["events"][-1]["who"]), ("make hook", "note"))
        self.ask("POST", "/api/send", dict(name="hook", text="hi"))
        self.assertTrue(json.loads(self.talk("hook")["events"][-1]["text"])["resumed"])

    # ---- what is shown
    def show(self, project=None, stale=(), problems=()):
        runs = printos.runs(project or self.one)
        with mock.patch.object(printos, "status", return_value=(runs[-1] if runs else None, list(stale), list(problems))):
            return parts.show((project or self.one).name)

    def test_states(self):
        self.assertEqual(self.show()["state"], "empty")
        folder = self.run_of(self.one, 1, sha256=printos.hashlib.sha256(b"sliced").hexdigest())
        self.assertEqual(self.show()["state"], "checked")
        self.assertEqual((self.show(stale=["Slice again"])["state"], self.show(stale=["Slice again"])["why"]), ("blocked", ["Slice again"]))
        self.assertEqual(self.show(problems=["Bridge"])["state"], "blocked")
        printos.log(self.one, kind="ready", run=folder.name, text="01 One.3mf")
        self.assertEqual(self.show()["state"], "checked")  # the file is not there
        (self.home / "Prints").mkdir()
        (self.home / "Prints/01 One.3mf").write_bytes(b"other")
        self.assertEqual(self.show()["state"], "checked")  # nor is it this version
        (self.home / "Prints/01 One.3mf").write_bytes(b"sliced")
        self.assertEqual((self.show()["state"], self.show()["file"]), ("ready", "01 One.3mf"))
        with mock.patch.object(printos, "report"):
            self.ask("POST", "/api/result", dict(name="one", run="run-0001", text="It works"))
        self.assertEqual((self.show()["state"], self.show()["result"]["text"]), ("printed", "It works"))
        self.assertEqual(self.show(problems=["Bridge"])["state"], "blocked")
        (self.one / "project.json").write_text("{")
        self.assertEqual(parts.show("one")["state"], "broken")

    def test_a_result_counts_only_for_the_same_shape_and_settings(self):
        self.run_of(self.one, 1)
        printos.log(self.one, kind="result", run="run-0001", text="Works")
        self.run_of(self.one, 2)
        self.assertEqual(self.show()["state"], "printed")
        self.run_of(self.one, 3, stl=b"")
        (self.one / "runs/run-0003/source/a.stl").write_bytes(b"changed")
        said = self.show()
        self.assertEqual((said["state"], said["result"], said["older"]["text"]), ("checked", None, "Works"))
        printos.save(self.one / "project.json", printos.read(self.one / "project.json") | dict(settings=dict(wall_loops=6)))
        self.run_of(self.one, 4)
        self.assertEqual(self.show()["state"], "checked")
        self.run_of(self.one, 5)
        printos.log(self.one, kind="result", run="run-0004", text="Works")
        self.assertEqual(self.show()["state"], "printed")
        self.run_of(self.one, 6, inputs=dict(choices=printos.load(self.one), profile={}, presets="new"))
        self.assertEqual(self.show()["state"], "checked")  # Bambu's own preset changed

    def test_a_result_goes_to_the_version_that_was_looked_at(self):
        self.run_of(self.one, 1)
        self.run_of(self.one, 2)
        for run in ("run-0001", "run-0002"):
            printos.log(self.one, kind="ready", run=run, text="01 One.3mf")
        with mock.patch.object(printos, "report"):
            self.assertEqual(self.ask("POST", "/api/result", dict(name="one", run="run-0001", text="Too tight"))[0], 200)
            for run in ("run-0003", None):
                self.assertEqual(self.ask("POST", "/api/result", dict(name="one", run=run, text="x"))[0], 400)
        self.assertEqual([e["run"] for e in printos.history(self.one) if e["kind"] == "result"], ["run-0001"])

    def test_a_file_handed_over_anywhere_is_found(self):
        self.run_of(self.one, 1, sha256=printos.hashlib.sha256(b"sliced").hexdigest())
        far = self.home / "a/b/c"
        far.mkdir(parents=True)
        (far / "x.3mf").write_bytes(b"sliced")
        printos.log(self.one, kind="ready", run="run-0001", text="x.3mf", path=str(far / "x.3mf"))
        self.assertEqual(self.show()["state"], "ready")
        (far / "x.3mf").unlink()
        self.assertEqual(self.show()["state"], "checked")

    def test_an_old_version_keeps_its_own_models(self):
        self.run_of(self.one, 1)
        printos.save(self.one / "project.json", printos.read(self.one / "project.json") | dict(models=["b.stl"]))
        self.run_of(self.one, 2, stl=None, state="failed", problems=["x"])
        said = self.show(stale=["x"])
        self.assertEqual((said["shape"], said["models"]), ("run-0001", ["a.stl"]))
        self.assertEqual(self.ask("GET", "/api/model?name=one&run=run-0001")[0], 200)

    def test_stop_before_claude_has_started(self):
        real, held = chat.subprocess.Popen, threading.Event()

        def late(*a, **k):
            held.wait(5)
            return real(*a, **k)
        with mock.patch.object(chat.subprocess, "Popen", late):
            self.ask("POST", "/api/send", dict(name="one", text="deaf"))
            self.ask("POST", "/api/stop", dict(name="one"))
            held.set()
            self.assertEqual(self.talk("one")["events"][-1], dict(who="note", text="Stopped"))

    def test_quitting_ends_the_slice_too(self):
        parts.DATA.mkdir(exist_ok=True)
        script = 'import os,time\nfrom app import __main__ as a, parts\nimport subprocess as s\nreal=s.Popen\nparts.subprocess.Popen=lambda *x,**k: real(["sh","-c","sleep 60 & echo $! > data/child; wait"],**{**k,"cwd":parts.HOME})\n' \
                 'parts.slice_again("one","x",lambda: None)\ntime.sleep(.5)\na.main()'
        env = os.environ | dict(PRINTOS_FOLDER=str(self.home), PRINTOS_APP_DATA=str(self.home / "data"))
        p = chat.subprocess.Popen([sys.executable, "-c", script, "--window"], cwd=parts.ROOT, env=env, stdin=-1, stdout=-1, text=True)
        self.assertIn("http://127.0.0.1:", p.stdout.readline())
        child = int((parts.DATA / "child").read_text())
        os.kill(child, 0)
        p.stdin.close()
        p.wait(10)
        p.stdout.close()
        for _ in range(100):
            try:
                os.kill(child, 0)
            except ProcessLookupError:
                return
            time.sleep(0.02)
        self.fail("the slice outlived the app")

    def test_a_failed_version_keeps_the_last_shape_and_says_so(self):
        self.run_of(self.one, 1)
        self.run_of(self.one, 2, stl=None, state="failed", problems=["The design script failed"])
        said = self.show(stale=["The design script failed"])
        self.assertEqual((said["run"], said["shape"], said["state"]), ("run-0002", "run-0001", "blocked"))

    def test_sizes_and_tests_belong_to_this_version(self):
        self.run_of(self.one, 1)
        printos.log(self.one, kind="strength", run="run-0001", text="4 times")
        self.assertEqual(self.show()["tests"], dict(strength="4 times", motion=None))
        self.run_of(self.one, 2, measured=["hole: big: asked 8.2 mm, measured 8.21 mm along X (gap)", "lid: asked 3 mm, measured 3.00 mm along Z (plastic), in b.stl, which is not printed",
                                           "No sizes"])
        said = self.show()
        self.assertEqual(said["tests"], dict(strength=None, motion=None))
        self.assertEqual(said["sizes"], [dict(what="hole: big", asked=8.2, got=8.21, more=""), dict(what="lid", asked=3.0, got=3.0, more="in b.stl, which is not printed")])
        self.assertEqual(said["other"], ["No sizes"])

    def test_away_and_back(self):
        with mock.patch.object(printos, "report"):
            for away in (True, False, True):
                self.ask("POST", "/api/away", dict(name="one", away=away))
                self.assertEqual(self.show()["away"], away)

    def test_only_a_handed_over_version_opens_for_printing(self):
        with mock.patch("app.bambu.show") as show:
            self.assertEqual(self.ask("POST", "/api/open", dict(name="one"))[0], 400)
            self.assertEqual(self.ask("GET", "/api/file?name=one&run=")[0], 400)
            self.run_of(self.one, 1, sha256=printos.hashlib.sha256(b"sliced").hexdigest())
            (self.home / "Prints").mkdir()
            (self.home / "Prints/01 One.3mf").write_bytes(b"sliced")
            printos.log(self.one, kind="ready", run="run-0001", text="01 One.3mf")
            self.assertEqual(self.ask("POST", "/api/open", dict(name="one", run="run-0000"))[0], 400)
            for stale, code in ((["Slice again"], 400), ([], 200)):
                with mock.patch.object(printos, "status", return_value=(printos.runs(self.one)[-1], stale, [])):
                    self.assertEqual(self.ask("POST", "/api/open", dict(name="one", run="run-0001"))[0], code)
                    got = self.ask("GET", "/api/file?name=one&run=run-0001")  # for a window on another Mac
                    self.assertEqual(got if code == 200 else got[0], (200, b"sliced") if code == 200 else 400)
                    self.assertEqual(self.ask("GET", "/api/file?name=one&run=run-0001", X_Key="x")[0], 403)
            self.assertEqual([c.args for c in show.call_args_list], [(self.home / "Prints/01 One.3mf",)])

    def test_bambu_studio_opens_once_for_a_file(self):
        file = self.home / "01 One.3mf"
        file.write_bytes(b"x")
        os.utime(file, (time.time() - 60,) * 2)
        row = lambda pid, ago, path: f" {pid} {time.strftime('%a %b %e %H:%M:%S %Y', time.localtime(time.time() - ago))}     /Applications/BambuStudio.app/Contents/MacOS/BambuStudio {path}\n"
        start = ["open", "-n", "-a", "BambuStudio", "--args", str(file)]
        for listed, front, last in (("", "", start), (row(7, 20, file), "true", None), (row(7, 20, file), "false", start), (row(7, 90, file), "true", start), (row(7, 20, f"{file}x") + row(8, 20, ""), "true", start)):
            ran = []  # not open, open, gone meanwhile, open with what the file held before, open with something else
            with mock.patch.object(bambu.subprocess, "run", lambda words, **_: ran.append(words) or mock.Mock(stdout=listed if words[0] == "ps" else front)):
                bambu.show(file)
            if last:
                self.assertEqual(ran[-1], last)
            else:
                self.assertEqual((ran[-1][0], ran[-1][-1], len(ran)), ("osascript", "7", 2))

    def test_slicing_happens_once_at_a_time_and_says_why_it_failed(self):
        go = threading.Event()

        def slow(*a, **k):
            go.wait(10)
            self.words, self.env = a[0], k["env"]
            process = mock.MagicMock(returncode=1)
            process.__enter__.return_value = process
            process.communicate.return_value = ("", "No room")
            return process
        with mock.patch.object(parts.subprocess, "Popen", slow):
            self.assertEqual(self.ask("POST", "/api/slice", dict(name="one", text="--bad"))[0], 200)
            self.assertEqual(self.ask("POST", "/api/slice", dict(name="one"))[0], 400)
            self.assertEqual(self.ask("GET", "/api/busy")[1], dict(busy=["one"]))
            go.set()
            for _ in range(200):
                if not parts.jobs["one"]["busy"]:
                    break
                time.sleep(0.01)
        self.assertEqual(parts.jobs["one"], dict(busy=False, text="No room"))
        self.assertEqual((self.words[-3:], self.env["UV_OFFLINE"]), (["slice", str(self.one), "--why=--bad"], "1"))

    def test_the_printer_numbers_come_from_the_notes(self):
        found = " ".join(parts.gaps())
        for word in ("0.05 mm per side", "0.15 mm per side slides", "8 mm barrel"):
            self.assertIn(word, found)
        self.assertIn("then stays at any angle", found)
        self.assertNotIn("](", found)
        self.assertNotIn("[", found)


if __name__ == "__main__":
    unittest.main()
