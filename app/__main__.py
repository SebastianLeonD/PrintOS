"""The PrintOS app: a page on this computer only, with every part and a chat that works on them. python3 -m app"""
import argparse
import hmac
import json
import os
import secrets
import shutil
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

from app import add, ar, lines, parts, pictures, shows, sizes, times, tries
from app.chat import Chat, kill
from core import __main__ as printos
from core import push

PHONE = 8871  # the port of its address on the owner's Tailscale
PAGE = Path(__file__).with_name("page")
FILES = {"/favicon.ico": ("icon.png", "image/png"), "/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"), "/view.js": ("view.js", "text/javascript"),
         "/add.js": ("add.js", "text/javascript"), "/ar.js": ("ar.js", "text/javascript"), "/chat.js": ("chat.js", "text/javascript"), "/moves.js": ("moves.js", "text/javascript"), "/try.js": ("try.js", "text/javascript"), "/look.js": ("look.js", "text/javascript"), "/print.js": ("print.js", "text/javascript"), "/times.js": ("times.js", "text/javascript"), "/sizes.js": ("sizes.js", "text/javascript"),
         "/app.css": ("app.css", "text/css"), "/icon.png": ("icon.png", "image/png")}


class App:
    def __init__(self):
        self.phone, self.port = None, None  # phone: who may come in over Tailscale, and by which address
        self.key, self.chats, self.version, self.news = secrets.token_urlsafe(32), {}, 1, threading.Condition(threading.RLock())

    def changed(self, chat=None, name=None):
        """Wake the pages that wait. A chat about something new moves to the part that came out of it, which is given back."""
        moved = None
        with self.news:
            if chat and not (parts.DATA / "chats" / f"part-{name}.json").exists() and not (name in self.chats and self.chats[name].events):
                moved = Chat(name, self.changed)
                moved.session, moved.events, moved.next = chat.session, chat.events + [dict(who="note", text=f"This is now the chat of {name}")], chat.next
                moved.save()
                self.chats[name] = moved
                chat.session, chat.events, chat.next, chat.moved = None, [], None, name
                chat.path.unlink(missing_ok=True)
            self.version += 1
            self.news.notify_all()
        for event in moved.events if moved else []:
            if event.get("pictures"):
                try:
                    pictures.keep(name, event["pictures"], event["text"])
                except Exception as exc:
                    moved.add("error", f"The pictures could not be kept with the part: {exc}")
        return moved

    def chat(self, name):
        if name:
            parts.folder_of(name)
        with self.news:
            if name not in self.chats:
                self.chats[name] = Chat(name, self.changed)
            return self.chats[name]

    def let_in(self, on):
        """Open the app to the owner's own devices, or close it again. Tailscale carries it and says who asks."""
        if not on:
            if self.phone:
                tailscale("serve", f"--https={PHONE}", "off")
            self.phone = None
            return
        me = json.loads(tailscale("status", "--json"))
        login, host = me["User"][str(me["Self"]["UserID"])]["LoginName"], me["Self"]["DNSName"].rstrip(".")
        if not login or not host or "@" not in login:
            raise ValueError("Tailscale does not say whose this Mac is")
        tailscale("serve", "--bg", f"--https={PHONE}", f"http://127.0.0.1:{self.port}")
        self.phone = dict(login=login, host=f"{host}:{PHONE}")

    def set_phone(self, on):
        self.let_in(on)
        mark = parts.DATA / "phone"
        mark.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        mark.touch() if on else mark.unlink(missing_ok=True)

    def admits(self, headers, changes):
        """Whether a request comes from this start's own page, or from the owner's own device over Tailscale."""
        if headers.get("Host") == f"127.0.0.1:{self.port}":
            return hmac.compare_digest(headers.get("X-Key", "").encode(), self.key.encode())
        # Tailscale writes the login itself and removes one that was sent along. X-Key, even empty, can't come from another site.
        return bool(self.phone) and headers.get("Host") == self.phone["host"] and headers.get("Tailscale-User-Login") == self.phone["login"] and (
            "X-Key" in headers and (not changes or headers.get("Origin") == f"https://{self.phone['host']}"))

    def doing(self, name):
        chat = self.chats.get(name)
        return "asks" if chat and chat.waiting else "works" if chat and chat.busy or self.made(name) else None

    def made(self, name):
        """Whether the chat of the first screen is at work on this part: it came while that chat was busy."""
        first = self.chats.get("")
        return bool(first and first.busy and name not in first.known)

    def busy(self):
        return [name for name, c in self.chats.items() if c.busy] + [name for name, job in parts.jobs.items() if job["busy"]]

    def get(self, path, q):
        if path == "/api/parts":
            return dict(parts=[parts.show(name) | sizes.show(name) | dict(chat=self.doing(name), shows=shows.offered(name), tries=tries.can(name)) for name in parts.names()], gaps=parts.gaps(), adds=add.LARGEST, ar=ar.MOST,
                        phone=dict(can=bool(shutil.which("tailscale")), url=self.phone and f"https://{self.phone['host']}"))
        if path == "/api/shows":
            return shows.fetch(q.get("name", ""), q.get("run", ""), q.get("study"))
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
        if path == "/api/add":
            return add.add(self, **body)
        name = body.get("name", "")
        text = str(body.get("text", "")).strip()
        if path in ("/api/send", "/api/pictures"):  # the second may be larger
            sent = body.get("pictures", []) if path == "/api/pictures" else []
            if not text and not sent:
                raise ValueError("Write something first")
            chat = self.chat(name)
            chat.moved = None
            chat.send(text, sent, later=body.get("later") is True)
        elif path == "/api/back":
            return self.chat(name).take_back(body.get("got"))
        elif path == "/api/again":
            self.chat(name).again()
        elif path == "/api/answer":
            if body.get("answer") not in ("yes", "no", "design"):
                raise ValueError("Answer yes or no")
            self.chat(name).answer(body.get("id"), body["answer"])
        elif path == "/api/stop":
            self.chat(name).stop()
        elif path == "/api/forget":
            self.chat(name).forget()
        elif path == "/api/keep":
            tries.keep(name, body.get("id"), body.get("way"))
        elif path == "/api/slice":
            parts.slice_again(name, text or "Sliced again from the app", self.changed)
        elif path == "/api/change":
            with self.chat("").lock:  # it may be making this very part
                if self.made(name):
                    raise ValueError("Claude is still making this part. Wait until it answers")
                sizes.make(name, body, self.chat(name), self.changed)
        elif path == "/api/result":
            if not text:
                raise ValueError("Say how it came out")
            parts.write(name, "result", text, body.get("run"))
        elif path == "/api/away":
            parts.write(name, "away" if body.get("away") else "back", "Put away in the app" if body.get("away") else "Taken out again in the app")
        elif path == "/api/phone":
            self.set_phone(bool(body.get("on")))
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


def tailscale(*words):
    try:
        return subprocess.run(["tailscale", *words], check=True, capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError(f"Tailscale did not do that. {(getattr(exc, 'stderr', None) or str(exc)).strip()[-300:]}")


def handler(app):
    class Handler(BaseHTTPRequestHandler):
        protocol_version, timeout = "HTTP/1.1", 60

        def log_message(self, *_):
            pass

        def reply(self, code, body, kind="application/json", packed=False):
            body = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(code)
            for name, value in (("Content-Type", kind + ("; charset=utf-8" if "text" in kind else "")), ("Content-Length", len(body)), ("Cache-Control", "no-store"),
                                ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"),
                                ("Content-Security-Policy", "default-src 'self'; img-src 'self' blob:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"),
                                *([("Content-Encoding", "gzip")] if packed else [])):
                self.send_header(name, str(value))
            self.end_headers()
            self.wfile.write(body)

        def answer(self, body=None):
            url = urlsplit(self.path)
            try:
                # Another website can make a browser call this address. It can't send our header, nor pass under its own name.
                if self.headers.get("Host") not in (f"127.0.0.1:{app.port}", app.phone and app.phone["host"]):
                    return self.reply(403, dict(error="Wrong address"))
                if body is None and url.path in FILES:
                    name, kind = FILES[url.path]
                    return self.reply(200, (PAGE / name).read_bytes(), kind)
                if not app.admits(self.headers, body is not None):
                    return self.reply(403, dict(error="This page is from an earlier start, or not yours. Open PrintOS again"))
                q = {k: v[0] for k, v in parse_qs(url.query).items()}
                if body is None and url.path == "/api/model":
                    return self.reply(200, parts.model(q.get("name", ""), q.get("run", ""), int(q.get("n", 0))), "model/stl")
                if body is None and url.path == "/api/ar":
                    return self.reply(200, ar.file(q.get("name", ""), q.get("run", "")), "model/vnd.usdz+zip")
                if body is None and url.path == "/api/picture":  # only one that stands in that chat
                    if q.get("id") not in app.chat(q.get("name", "")).pictures():
                        raise LookupError
                    return self.reply(200, pictures.read(q["id"]), "image/png" if q["id"].endswith("png") else "image/jpeg")
                if body is None and url.path == "/api/lines":
                    return self.reply(200, lines.packed(q.get("name", ""), q.get("run", "")), "application/octet-stream", packed=True)
                if body is None and url.path == "/api/times":
                    return self.reply(200, times.of(q.get("name", ""), q.get("run", "")))
                if body is not None and url.path == "/api/try":  # changes nothing, and is large
                    return self.reply(200, tries.work_out(body.get("name", ""), body), packed=True)
                self.reply(200, app.get(url.path, q) if body is None else app.post(url.path, body))
            except ConnectionError:
                self.close_connection = True  # the page has gone
            except LookupError:
                self.reply(404, dict(error="Not found"))
            except (ValueError, OSError, subprocess.SubprocessError) as exc:
                self.reply(400, dict(error=str(exc)))

        def do_GET(self):
            self.answer()

        def do_POST(self):
            url = urlsplit(self.path)
            if url.path == "/api/add":  # a whole file, read only once the key was checked
                self.close_connection = True  # it may be left unread
                return self.answer(dict(title=parse_qs(url.query).get("file", [""])[0], source=self.rfile, size=self.headers.get("Content-Length")))
            try:
                size = int(self.headers.get("Content-Length", ""))
                most = pictures.BODY if self.path == "/api/pictures" and app.admits(self.headers, True) else 1_000_000
                if not 0 <= size <= most:
                    raise ValueError
                body = json.loads(self.rfile.read(size))
                if not isinstance(body, dict) or not isinstance(body.get("name", ""), str):
                    raise ValueError
            except ValueError:
                self.close_connection = True
                return self.reply(400, dict(error="That message can't be read"))
            self.answer(body)
    return Handler


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], ConnectionError):  # a page that closed is no fault
            super().handle_error(request, client_address)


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
    add.tidy()
    for name in parts.names():
        sizes.mend(name)
    app = App()
    server = Server(("127.0.0.1", 0), handler(app))
    app.port = server.server_port
    url = f"http://127.0.0.1:{server.server_port}/#{app.key}"
    place.touch(mode=0o600)
    place.chmod(0o600)
    place.write_text(url)

    def leave(*_):
        for process in [c.process for c in app.chats.values() if c.process] + list(parts.slicing.values()):
            kill(process)
        push.stop()
        try:
            app.let_in(False)
        except ValueError:
            pass
        place.unlink(missing_ok=True)
        os._exit(0)
    signal.signal(signal.SIGTERM, leave)
    if (parts.DATA / "phone").exists():
        try:
            app.let_in(True)
        except (ValueError, KeyError) as exc:
            print(exc, file=sys.stderr)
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
