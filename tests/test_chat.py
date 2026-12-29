"""The chat's rules for pictures and for a message that waits. Expected values were worked out by hand."""
import base64
import json
import time
import unittest
from unittest import mock

import test_app
from app import chat, parts, pictures
from app.__main__ import App
from core import __main__ as printos

JPG, PNG = b"\xff\xd8\xff\xe0jpeg", b"\x89PNG\r\n\x1a\npng!"
b64 = lambda data: base64.b64encode(data).decode()
ASKS = json.dumps([["Bash", dict(command="x")]])  # holds Claude at work until it is answered


class Talk(test_app.Served):
    ask, talk = test_app.Page.ask, test_app.Page.talk

    def setUp(self):
        super().setUp()
        self.addCleanup(lambda: self.until(lambda: not any(c.busy for c in list(self.app.chats.values()))))  # or it still writes in the folder that goes

    def send(self, text="", *sent, name="one", **more):
        return self.ask("POST", "/api/pictures" if sent else "/api/send", dict(name=name, text=text, **(dict(pictures=[b64(s) for s in sent]) if sent else {})) | more)

    def until(self, true):
        for _ in range(200):
            if true():
                return
            time.sleep(0.02)
        self.fail("never happened")

    def files(self, folder):
        return sorted(p.name for p in folder.iterdir()) if folder.exists() else []

    def question(self, name="one"):
        waits = lambda c: any(e["who"] == "ask" and not e.get("answer") for e in c["events"])
        return next(e for e in self.talk(name, waits)["events"] if e["who"] == "ask" and not e.get("answer"))

    def answer(self, name="one"):
        self.ask("POST", "/api/answer", dict(name=name, id=self.question(name)["id"], answer="yes"))

    def said(self, name="one"):
        return json.loads([e for e in self.talk(name)["events"] if e["who"] == "ai"][-1]["text"])


class Pictures(Talk):
    def test_claude_gets_them_and_the_part_keeps_them(self):
        self.assertEqual(self.send("Too tight", JPG, PNG)[0], 200)
        shown = self.said()["shown"]
        photos = self.files(self.one / "photos")
        # 8 bytes are 12 letters in base64, and 12 bytes 16
        self.assertEqual([s[:3] for s in shown], [["image", "image/jpeg", 12], ["image", "image/png", 16], ["text", None, 0]])
        self.assertEqual(sorted(p.rsplit(".")[-1] for p in photos), ["jpg", "png"])
        self.assertTrue(shown[2][3].startswith("Too tight\n\n(Kept with the part"))
        for name in photos:
            self.assertIn(str(self.one / "photos" / name), shown[2][3])
            self.assertIn(f"photos/{name}", (self.one / "PROJECT.md").read_text())
        self.assertLess(shown[2][3].index(".jpg"), shown[2][3].index(".png"))
        event = self.talk("one")["events"][0]
        self.assertEqual((event["who"], event["text"], len(event["pictures"])), ("me", "Too tight", 2))
        self.assertEqual([self.ask("GET", f"/api/picture?name=one&id={i}") for i in event["pictures"]], [(200, JPG), (200, PNG)])
        self.assertEqual((parts.DATA / "pictures").stat().st_mode & 0o777, 0o700)
        self.assertEqual({p.stat().st_mode & 0o777 for p in (parts.DATA / "pictures").iterdir()}, {0o600})
        self.assertIn("photos/", self.app.chat("one").command()[self.app.chat("one").command().index("--append-system-prompt") + 1])

    def test_a_picture_needs_no_words(self):
        self.assertEqual(self.send("", JPG)[0], 200)
        self.assertEqual([s[0] for s in self.said()["shown"]], ["image", "text"])  # the text says where it is kept
        self.assertEqual(self.send("", JPG, name="")[0], 200)
        self.assertEqual([s[0] for s in self.said("")["shown"]], ["image"])  # never an empty text, which Claude refuses

    def test_what_is_refused_leaves_nothing_behind(self):
        for sent in ([b64(b"GIF89a")], [b64(b"<svg>")], [b64(b"")], ["%%%"], ["é"], [3], "x", {"a": 1}, [b64(JPG)] * 7, [b64(JPG), b64(b"no")], [b64(JPG + bytes(2_000_000))]):
            self.assertEqual(self.ask("POST", "/api/pictures", dict(name="one", text="x", pictures=sent))[0], 400, str(sent)[:40])
        self.assertEqual(self.ask("POST", "/api/pictures", dict(name="../one", text="x", pictures=[b64(JPG)]))[0], 400)
        self.assertEqual((self.files(parts.DATA / "pictures"), self.files(self.one / "photos"), self.talk("one")["events"]), ([], [], []))
        self.assertEqual(self.ask("POST", "/api/pictures", dict(name="one", text="x", pictures=[b64(JPG + bytes(1_999_992))] * 6))[0], 200)  # exactly 2 MB each

    def test_only_that_address_takes_more_than_1_mb_and_only_with_the_key(self):
        big = dict(name="one", text="x" * 1_100_000)
        self.assertEqual(self.ask("POST", "/api/send", b"{}", Content_Length="1000001")[0], 400)
        self.assertEqual(self.ask("POST", "/api/pictures", b"{}", Content_Length="1000001", X_Key="x")[0], 400)
        self.assertEqual(self.ask("POST", "/api/pictures", b"{}", Content_Length="17000001")[0], 400)
        self.assertEqual(self.ask("POST", "/api/pictures", dict(name="one", text="x", pictures=[b64(JPG)]), X_Key="x")[0], 403)
        self.assertEqual(self.ask("GET", "/api/picture?name=one&id=x", X_Key="x")[0], 403)
        self.assertEqual(self.ask("POST", "/api/back", dict(name="one"), X_Key="x")[0], 403)
        self.assertEqual(self.ask("POST", "/api/pictures", big)[0], 200)

    def test_only_pictures_of_that_chat_are_served(self):
        self.part("two")
        self.send("x", JPG)
        one = self.talk("one")["events"][0]["pictures"][0]
        (parts.DATA / "secret.jpg").write_bytes(JPG)
        for q in (f"name=two&id={one}", f"name=&id={one}", "name=one&id=../secret.jpg", "name=one&id=", "name=one", f"name=one&id={one}x", "name=one&id=/etc/hosts"):
            self.assertEqual(self.ask("GET", f"/api/picture?{q}")[0], 404, q)
        # a chat file that was changed by hand leads nowhere else either
        self.app.chat("one").events[0]["pictures"] = ["../secret.jpg"]
        self.assertEqual(self.ask("GET", "/api/picture?name=one&id=../secret.jpg")[0], 400)

    def test_start_over_removes_the_chats_copies_and_not_the_parts(self):
        self.part("two")
        self.send("x", JPG)
        self.send("x", PNG, name="two")
        self.talk("one"), self.talk("two")
        self.assertEqual(len(self.files(parts.DATA / "pictures")), 2)
        self.assertEqual(self.ask("POST", "/api/forget", dict(name="one"))[0], 200)
        self.assertEqual(self.files(parts.DATA / "pictures"), self.talk("two")["events"][0]["pictures"])
        self.assertEqual(len(self.files(self.one / "photos")), 1)

    def test_nothing_in_the_part_is_replaced_and_no_link_followed(self):
        (self.one / "photos").mkdir()
        with mock.patch.object(pictures.time, "strftime", return_value="2026-01-02"):
            name = pictures.take([b64(JPG)])[0]
            mine = self.one / f"photos/2026-01-02-{name[:8]}.jpg"
            mine.write_bytes(b"older")
            with self.assertRaises(OSError):
                pictures.keep("one", [name])
        self.assertEqual(mine.read_bytes(), b"older")
        two = self.part("two")
        (self.home / "far").mkdir()
        (two / "photos").symlink_to(self.home / "far")
        self.send("look", JPG, name="two")
        events = self.talk("two")["events"]
        self.assertEqual((self.files(self.home / "far"), [e["who"] for e in events]), ([], ["me", "error", "ai"]))  # Claude still gets it

    def test_photos_do_not_make_a_slice_out_of_date(self):
        config = printos.load(self.one)
        with mock.patch.object(printos.slicer, "configure", return_value=({}, {})):
            before = printos.snapshot(self.one, config)
            pictures.keep("one", pictures.take([b64(JPG)]), "x")
            self.assertEqual(printos.snapshot(self.one, config), before)
            (self.one / "inputs/a.jpg").write_bytes(JPG)
            self.assertNotEqual(printos.snapshot(self.one, config), before)

    def test_pictures_go_along_to_the_part_an_idea_became(self):
        self.send("make hook", JPG, name="")
        self.talk("", lambda c: c["moved"])
        event = self.talk("hook", lambda c: c["events"])["events"][0]
        self.assertEqual(self.ask("GET", f"/api/picture?name=hook&id={event['pictures'][0]}"), (200, JPG))
        self.until(lambda: "photos/" in (parts.PROJECTS / "hook/PROJECT.md").read_text() if (parts.PROJECTS / "hook/PROJECT.md").exists() else False)
        self.assertEqual(len(self.files(parts.PROJECTS / "hook/photos")), 1)


class Waiting(Talk):
    def test_it_goes_by_itself_when_the_answer_is_done(self):
        self.send(ASKS)
        self.question()
        self.assertEqual(self.send("then this", later=True)[0], 200)
        self.assertEqual(self.send("and this", JPG, later=True)[0], 200)
        held = self.talk("one", lambda c: c["next"])
        self.assertEqual((held["next"]["text"], len(held["next"]["pictures"]), "back" in held["next"]), ("then this\n\nand this", 1, False))
        self.assertEqual([e["text"] for e in held["events"] if e["who"] == "me"], [ASKS])
        self.assertEqual(self.files(self.one / "photos"), [])  # not sent yet, so not the part's yet
        self.answer()
        c = self.talk("one", lambda c: not c["busy"] and not c["next"] and sum(e["who"] == "ai" for e in c["events"]) == 2)
        self.assertEqual([e["who"] for e in c["events"]], ["me", "ask", "ai", "me", "ai"])
        self.assertEqual((c["events"][3]["text"], self.said()["resumed"], len(self.files(self.one / "photos"))), ("then this\n\nand this", True, 1))

    def test_without_asking_for_it_nothing_waits(self):
        self.send(ASKS)
        self.question()
        for later in (False, None, "yes", 1):
            self.assertEqual(self.send("more", later=later)[0], 400)
        self.assertEqual(self.send("more", *[JPG] * 4, later=True)[0], 200)
        self.assertEqual(self.send("more", *[JPG] * 3, later=True)[0], 400)  # seven in one message
        self.assertEqual(len(self.files(parts.DATA / "pictures")), 4)
        self.answer()
        self.talk("one", lambda c: not c["busy"] and not c["next"])

    def test_it_can_be_taken_back_once(self):
        self.send(ASKS)
        self.question()
        self.send("oh wait", JPG, later=True)
        for _ in range(2):  # the first answer may have been lost on the way
            code, got = self.ask("POST", "/api/back", dict(name="one"))
            self.assertEqual((code, got["text"], got["pictures"]), (200, "oh wait", [b64(JPG)]))
        self.ask("POST", "/api/back", dict(name="one", got="another"))
        self.assertTrue(self.talk("one", lambda c: True)["next"]["back"])
        self.assertEqual(self.ask("POST", "/api/back", dict(name="one", got=got["id"])), (200, {}))
        self.assertEqual(self.ask("POST", "/api/back", dict(name="one")), (200, dict(text="", pictures=[], id=None)))
        self.assertEqual(self.files(parts.DATA / "pictures"), [])
        self.answer()
        self.assertEqual([e["who"] for e in self.talk("one")["events"]], ["me", "ask", "ai"])

    def test_after_stop_or_an_error_it_does_not_go(self):
        self.send("sleep")
        self.talk("one", lambda c: c["live"])
        self.send("next", later=True)
        self.ask("POST", "/api/stop", dict(name="one"))
        c = self.talk("one")
        time.sleep(0.1)
        c["next"].pop("id")
        self.assertEqual((c["next"], [e["who"] for e in self.talk("one")["events"]]), (dict(text="next", pictures=[], back=True), ["me", "ai", "note"]))
        self.assertEqual(self.ask("POST", "/api/back", dict(name="one"))[1]["text"], "next")
        self.part("two")
        real = chat.Chat.turn

        def fails(it, *a):
            real(it, *a)
            return "limit"
        with mock.patch.object(chat.Chat, "turn", fails):
            self.send(ASKS, name="two")
            self.question("two")
            self.send("next", name="two", later=True)
            self.answer("two")
            self.assertTrue(self.talk("two")["next"]["back"])

    def test_it_outlives_the_app_and_then_waits_for_the_owner(self):
        self.send(ASKS)
        self.question()
        self.send("next", later=True)
        again = App().chat("one")
        again.go_on()
        self.assertEqual((again.next["text"], again.next["back"], again.busy), ("next", True, False))
        self.ask("POST", "/api/back", dict(name="one", got=again.next["id"]))
        self.answer()
        self.talk("one")

    def test_what_was_held_back_goes_when_the_owner_says_so(self):
        self.send(ASKS)
        self.question()
        self.send("next", later=True)
        self.ask("POST", "/api/stop", dict(name="one"))
        self.assertTrue(self.talk("one")["next"]["back"])
        self.assertEqual(self.ask("POST", "/api/again", dict(name="one"))[0], 200)
        c = self.talk("one", lambda c: not c["busy"] and not c["next"])
        self.assertEqual([e["text"] for e in c["events"] if e["who"] == "me"], [ASKS, "next"])

    def test_an_odd_log_does_not_lock_the_chat(self):
        (self.one / "log.json").write_text("{}")
        self.send("look", JPG)
        c = self.talk("one")
        self.assertEqual((c["busy"], [e["who"] for e in c["events"]]), (False, ["me", "error", "ai"]))
        with mock.patch.object(chat.Chat, "turn", side_effect=TypeError("odd")):
            self.send("again")
            self.assertEqual(self.talk("one")["events"][-1], dict(who="error", text="odd"))

    def test_a_part_in_the_making_is_not_changed_by_hand(self):
        held = chat.threading.Event()
        self.addCleanup(held.set)
        with mock.patch.object(chat.Chat, "turn", lambda *_: held.wait(5) and None):
            self.send("make hook", name="")
            self.part("hook")
            doing = {p["name"]: p["chat"] for p in self.ask("GET", "/api/parts")[1]["parts"]}
            self.assertEqual(doing, {"hook": "works", "one": None})
            code, said = self.ask("POST", "/api/change", dict(name="hook", do="sizes", seen="x", sizes={}))
            self.assertEqual((code, "still making" in said["error"]), (400, True))
            self.assertNotIn("still making", self.ask("POST", "/api/change", dict(name="one", do="sizes", seen="x", sizes={}))[1]["error"])
            held.set()
            self.until(lambda: not self.app.chat("").busy)

    def test_it_follows_an_idea_to_its_part(self):
        held = chat.threading.Event()
        real = chat.Chat.turn

        def slow(it, *a):
            held.wait(5)
            return real(it, *a)
        with mock.patch.object(chat.Chat, "turn", slow):
            self.send("make hook", name="")
            self.send("make it blue", name="", later=True)
            held.set()
            self.until(lambda: (parts.DATA / "chats/part-hook.json").exists())
            c = self.talk("hook", lambda c: not c["busy"] and sum(e["who"] == "ai" for e in c["events"]) == 2)
        self.assertEqual([e["text"] for e in c["events"] if e["who"] == "me"], ["make hook", "make it blue"])
        self.assertEqual((self.talk("")["next"], self.talk("")["events"]), (None, []))


del Talk
if __name__ == "__main__":
    unittest.main()
