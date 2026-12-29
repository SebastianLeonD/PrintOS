"""The PrintOS app: a page on this computer only, with every part and a chat that works on them. python3 -m app"""
import argparse
import hmac
import json
import os
import secrets
import signal
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None

from app import parts
from app.chat import Chat, kill
from core import __main__ as printos

PAGE = Path(__file__).with_name("page")
FILES = {"/favicon.ico": ("icon.png", "image/png"), "/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"), "/view.js": ("view.js", "text/javascript"),
         "/app.css": ("app.css", "text/css")}


class App:
    def __init__(self):
        self.key, self.chats, self.version, self.news = secrets.token_urlsafe(32), {}, 1, threading.Condition(threading.RLock())

    def changed(self, chat=None, name=None):
        """Wake the pages that wait. A chat about something new moves to the part that came out of it."""
        with self.news:
            if chat and not (parts.DATA / "chats" / f"part-{name}.json").exists() and not (name in self.chats and self.chats[name].events):
                moved = Chat(name, self.changed)
                moved.session, moved.events = chat.session, chat.events + [dict(who="note", text=f"This is now the chat of {name}")]
                moved.save()
                self.chats[name] = moved
                chat.session, chat.events, chat.moved = None, [], name
                chat.path.unlink(missing_ok=True)
            self.version += 1
            self.news.notify_all()

    def chat(self, name):
        if name:
            parts.folder_of(name)
        with self.news:
            if name not in self.chats:
                self.chats[name] = Chat(name, self.changed)
            return self.chats[name]

    def doing(self, name):
        chat = self.chats.get(name)
        return "asks" if chat and chat.waiting else "works" if chat and chat.busy else None

    def busy(self):
        return [name for name, c in self.chats.items() if c.busy] + [name for name, job in parts.jobs.items() if job["busy"]]

    def get(self, path, q):
        if path == "/api/parts":
            return dict(parts=[parts.show(name) | dict(chat=self.doing(name)) for name in parts.names()], gaps=parts.gaps())
        if path == "/api/busy":
            return dict(busy=self.busy())
        if path == "/api/chat":  # answers at once if something changed since `seen`, or when it does
            chat, until = self.chat(q.get("name", "")), time.monotonic() + 20
            with self.news:
                while self.version == int(q.get("seen", 0)) and time.monotonic() < until:
                    self.news.wait(until - time.monotonic())
                said = chat.look() | dict(seen=self.version, moved=getattr(chat, "moved", None))
                return json.loads(json.dumps(said))
        raise LookupError

    def post(self, path, body):
        name = body.get("name", "")
        text = str(body.get("text", "")).strip()
        if path == "/api/send":
            if not text:
                raise ValueError("Write something first")
            chat = self.chat(name)
            chat.moved = None
            chat.send(text)
        elif path == "/api/answer":
            if body.get("answer") not in ("yes", "no", "design"):
                raise ValueError("Answer yes or no")
            self.chat(name).answer(body.get("id"), body["answer"])
        elif path == "/api/stop":
            self.chat(name).stop()
        elif path == "/api/forget":
            self.chat(name).forget()
        elif path == "/api/slice":
            parts.slice_again(name, text or "Sliced again from the app", self.changed)
        elif path == "/api/result":
            if not text:
                raise ValueError("Say how it came out")
            parts.write(name, "result", text, body.get("run"))
        elif path == "/api/away":
            parts.write(name, "away" if body.get("away") else "back", "Put away in the app" if body.get("away") else "Taken out again in the app")
        elif path == "/api/open":
            project = parts.folder_of(name)
            shown = parts.show(name)
            file = parts.handed(project, project / "runs" / shown["run"]) if shown.get("run") else None
            if shown.get("run") != body.get("run"):
                raise ValueError("There is a newer version by now. Look at it first, then open it")
            if shown["state"] not in ("ready", "printed") or not file:
                raise ValueError("This version was not handed over for printing. Ask in the chat to make it ready")
            subprocess.run(["open", "-a", "BambuStudio", str(file)], check=True, capture_output=True, timeout=30)
        else:
            raise LookupError
        self.changed()
        return {}


def handler(app):
    class Handler(BaseHTTPRequestHandler):
        protocol_version, timeout = "HTTP/1.1", 60

        def log_message(self, *_):
            pass

        def reply(self, code, body, kind="application/json"):
            body = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(code)
            for name, value in (("Content-Type", kind + ("; charset=utf-8" if "text" in kind else "")), ("Content-Length", len(body)), ("Cache-Control", "no-store"),
                                ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"),
                                ("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")):
                self.send_header(name, str(value))
            self.end_headers()
            self.wfile.write(body)

        def answer(self, body=None):
            url = urlsplit(self.path)
            try:
                # Another website can make a browser call this address. It can't send our header, nor pass under its own name.
                if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
                    return self.reply(403, dict(error="Wrong address"))
                if body is None and url.path in FILES:
                    name, kind = FILES[url.path]
                    return self.reply(200, (PAGE / name).read_bytes(), kind)
                if not hmac.compare_digest(self.headers.get("X-Key", "").encode(), app.key.encode()):
                    return self.reply(403, dict(error="This page is from an earlier start. Open PrintOS again"))
                q = {k: v[0] for k, v in parse_qs(url.query).items()}
                if body is None and url.path == "/api/model":
                    return self.reply(200, parts.model(q.get("name", ""), q.get("run", ""), int(q.get("n", 0))), "model/stl")
                self.reply(200, app.get(url.path, q) if body is None else app.post(url.path, body))
            except LookupError:
                self.reply(404, dict(error="Not found"))
            except (ValueError, OSError, subprocess.SubprocessError) as exc:
                self.reply(400, dict(error=str(exc)))

        def do_GET(self):
            self.answer()

        def do_POST(self):
            try:
                size = int(self.headers.get("Content-Length", ""))
                if not 0 <= size <= 1_000_000:
                    raise ValueError
                body = json.loads(self.rfile.read(size))
                if not isinstance(body, dict) or not isinstance(body.get("name", ""), str):
                    raise ValueError
            except ValueError:
                self.close_connection = True
                return self.reply(400, dict(error="That message can't be read"))
            self.answer(body)
    return Handler


def main():
    parser = argparse.ArgumentParser(prog="python3 -m app", description=__doc__)
    parser.add_argument("--window", action="store_true", help="print the address instead of opening it in the browser, and end when the input closes")
    window = parser.parse_args().window
    parts.DATA.mkdir(parents=True, exist_ok=True, mode=0o700)
    parts.DATA.chmod(0o700)
    place = parts.DATA / "address"
    lock = (parts.DATA / "lock").open("w")
    if fcntl:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:  # one app for one folder: two would write each other's chats away
            url = place.read_text() if place.exists() else ""
            print(url, flush=True)
            if not window:
                webbrowser.open(url)
            return
    app = App()
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler(app))
    server.daemon_threads = True
    url = f"http://127.0.0.1:{server.server_port}/#{app.key}"
    place.touch(mode=0o600)
    place.chmod(0o600)
    place.write_text(url)

    def leave(*_):
        for process in [c.process for c in app.chats.values() if c.process] + list(parts.slicing.values()):
            kill(process)
        place.unlink(missing_ok=True)
        os._exit(0)
    signal.signal(signal.SIGTERM, leave)
    print(url, flush=True)
    if window:
        threading.Thread(target=lambda: (sys.stdin.read(), leave()), daemon=True).start()  # also when the window crashed
    else:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        leave()


if __name__ == "__main__":
    main()
