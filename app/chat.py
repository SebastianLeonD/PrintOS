"""The app's own chat: the signed-in `claude` program at work in the private folder, asking the owner before it changes anything."""
import ast
import base64
import difflib
import json
import os
import re
import shutil
import signal
import subprocess
import threading
import time
import uuid
from pathlib import Path

from app import parts, pictures
from core import __main__ as printos

PLAIN = {"search", "heat", "clip"}  # these only answer
ON_A_PART = {"new", "status", "note", "slice", "orient", "strength", "motion"}
LOOKS = {"look", "measure", "fits"}  # these read models, and draw into the part's view/
PLACE = re.compile(r"(?:[XYZxyz]=)?-?[\d.]+(?:,-?[\d.]+)*")
BUILDS = {"slice", "orient", "strength", "motion"}  # these run the design script
# Nothing the shell would act on: no variables, chains, patterns or redirects, and no word that starts with = (zsh looks that one up).
WORD = r"""(?!=)(?:[\w./:,+@%=-]|'[^']*'|"[^"$`\\!]*")+"""
COMMAND = re.compile(rf"cd ({WORD}) && (python3 -m core(?: {WORD})+)")
SCRIPT = re.compile(r"\w[\w-]*\.py")
# What a script that only draws needs. One that uses more is shown to the owner first.
DRAWS_WITH = {"math", "cad", "build123d", "cadquery", "numpy", "functools", "itertools", "collections", "dataclasses", "typing", "copy", "random", "json", "__future__"}
REACHES = {"eval", "exec", "compile", "getattr", "setattr", "delattr", "vars", "globals", "locals", "open", "input", "breakpoint", "os", "sys", "subprocess", "shutil", "system",
           "builtins", "modules", "importlib", "pathlib", "Path", "codecs", "ctypeslib", "f2py", "load", "fromfile", "tofile", "save", "savetxt", "memmap"}
TOLD = """You are the chat of the PrintOS app. The person types here, in a window or on a page, and sees your words, not your tool output.
{where}
Work in the PrintOS folder as its AGENTS.md says. Give each PrintOS command by itself in exactly this form, because the person can then approve it once
for a whole answer: cd "{root}" && python3 -m core COMMAND PART ...
Change files with Edit and Write. Never start, stop or send a print, and never open or control other programs. Download or install nothing without a yes.
The app shows the part, its sizes and its checks by itself, so do not repeat those tables. Answer short and in plain words. Ask questions in your answer."""


def inside(path):
    """The parts of a path below Projects/, or nothing if it lies elsewhere."""
    path = Path(os.path.realpath(path))
    return path.relative_to(parts.PROJECTS).parts if path.is_relative_to(parts.PROJECTS) else ()


def tame(build):
    """Whether a build command only runs one of the part's own scripts, and adds no packages."""
    return build == [] or (isinstance(build, list) and build[:-1] in (["cad", "run"], ["python3"]) and isinstance(build[-1], str) and bool(SCRIPT.fullmatch(build[-1])))


def draws(text, folder):
    """Whether a design script only draws, as far as reading it can tell. Python itself reads it, so odd spelling hides nothing."""
    if "# ///" in text:  # a list of packages to fetch
        return False
    for node in ast.walk(ast.parse(text)):
        modules, names = [], []
        if isinstance(node, ast.Import):
            modules = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            modules, names = [node.module or "" if not node.level else ""], [a.name for a in node.names]
        elif isinstance(node, ast.Name):
            names = [node.id]
        elif isinstance(node, ast.Attribute):
            names = [node.attr]
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and (node.value.startswith(("/", "~")) or "../" in node.value):
            return False  # a path out of its own folder
        if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("bd_warehouse.") and not node.level and all(n[:1].isupper() for n in names):
            modules = []  # its threads and screws. Not the module itself: that has ways to run text and to reach files
        for module in modules:
            top, *rest = module.split(".")
            if top not in DRAWS_WITH and not (top.isidentifier() and (folder / f"{top}.py").is_file()):
                return False
            names += rest
        if any(n in REACHES or n.startswith("_") and n not in ("_", "__name__", "__file__", "__future__") and not isinstance(node, ast.Name) or n.startswith("__")
               and n not in ("__name__", "__file__") for n in names):
            return False
    return True


def after(tool, given, path):
    """What the file will hold: an edit can complete what was harmless in pieces."""
    if tool == "Write":
        return given["content"]
    text, old = path.read_text(encoding="utf8"), given["old_string"]
    if not old or old not in text:
        raise ValueError("nothing to change")
    return text.replace(old, given["new_string"], -1 if given.get("replace_all") else 1)


def designing(tool, given):
    """What "Let it design" covers: changing a part's own design, and PrintOS commands that stand alone. Everything else still asks."""
    try:
        return own_file(tool, given) if tool in ("Edit", "Write") else own_command(given) if tool == "Bash" else False
    except (OSError, ValueError, TypeError, KeyError, AttributeError, SyntaxError, RecursionError):
        return False


def own_file(tool, given):
    path = Path(given["file_path"])
    where = inside(path) if path.is_absolute() else ()
    if len(where) < 2 or any(w.startswith(".") for w in where):
        return False
    path = parts.PROJECTS.joinpath(*where)
    if len(where) == 2:
        return where[1] == "project.json" and tame(json.loads(after(tool, given, path))["build"])
    if where[1] != "inputs" or path.suffix not in (".py", ".json", ".md", ".txt"):
        return False
    return path.suffix != ".py" or draws(after(tool, given, path), path.parent)


def own_command(given):
    if not set(given) <= {"command", "description", "timeout"}:
        return False
    found = COMMAND.fullmatch(given["command"].strip())
    if not found:
        return False
    words = [re.sub(r"""'([^']*)'|"([^"]*)\"""", lambda m: m[1] or m[2] or "", w) for w in re.findall(WORD, found[0])]
    if os.path.realpath(words[1]) != str(parts.ROOT) or not os.path.isabs(words[1]):
        return False
    command, rest = words[5], words[6:]
    if command in PLAIN or command in ON_A_PART and rest == ["--help"]:
        return True
    if command in LOOKS:
        return rest == ["--help"] or models(rest)
    if command == "slice" and rest[:1] == ["--why"]:
        rest = rest[2:]
    elif command == "slice" and rest and rest[0].startswith("--why="):
        rest = rest[1:]
    if command not in ON_A_PART or not rest or rest[0].startswith("-"):
        return False
    where = inside(parts.ROOT / rest[0])
    if len(where) != 1 or where[0].startswith("."):
        return False
    if command not in BUILDS:
        return True
    inputs, build = parts.PROJECTS / where[0] / "inputs", printos.load(parts.PROJECTS / where[0])["build"]
    scripts = build[-1:] + (rest[1:2] if command == "motion" else [])
    return tame(build) and all(SCRIPT.fullmatch(s) and (inputs / s).resolve().parent == inputs for s in scripts)


def models(words):
    """Whether these are only models of the owner's parts, and places on them."""
    files, words = 0, iter(words)
    for word in words:
        option, equals, value = word.partition("=")
        if word.startswith("-"):
            if option not in ("--cut", "--near", "--at", "--turn", "--move", "--from") or not PLACE.fullmatch(value if equals else next(words, "")):
                return False
            continue
        path = Path(os.path.realpath(parts.ROOT / re.sub(r"#\d+$", "", word)))
        where = inside(path)
        if len(where) < 2 or any(w.startswith(".") for w in where) or path.suffix.lower() not in (".stl", ".3mf"):
            return False
        files += 1
    return files > 0


DOES = {"look": ("Look at the shape from four sides", "Changes nothing about the part."), "measure": ("Read sizes off a model", "Changes nothing."),
        "fits": ("See whether two parts fit together", "Calculates only."),
        "new": ("Start a new part", "Makes an empty folder for it."), "slice": ("Build, slice and check it", "Takes a minute or more. Nothing is printed."),
        "status": ("Look whether it is ready", "Changes nothing."), "orient": ("Try it in several poses", "Slices it a few times to compare. Nothing is printed."),
        "strength": ("Test how much it holds", "Calculates only."), "motion": ("Test the moving parts", "Calculates only."), "note": ("Write a note with this part", ""),
        "ready": ("Put it in the folder you print from", "An older file of that name is kept in replaced/. Nothing is printed."),
        "search": ("Look something up in the notes", "Changes nothing."), "heat": ("Estimate how warm it gets", "Calculates only."), "clip": ("Estimate whether the clip holds", "Calculates only.")}


def plainly(tool, given):
    """What a step does, for someone who does not read commands: a title, what it means, what changes, and exactly what."""
    given = {k: v for k, v in given.items()}
    path = str(given.get("file_path") or given.get("path") or "")
    name = os.path.basename(path)
    if tool == "Bash":
        command = str(given.get("command", ""))
        own = COMMAND.fullmatch(command.strip())
        verb = re.findall(WORD, own[2])[3] if own else ""
        if verb in DOES and "--help" not in command:
            return *DOES[verb], "", command
        return str(given.get("description") or "Run a command"), "A command on this Mac. If you do not know what it is for, say Not now and ask.", "", command
    if tool == "Edit":
        old, new = str(given.get("old_string", "")).split("\n"), str(given.get("new_string", "")).split("\n")
        lines = [line for line in difflib.ndiff(old, new) if line[0] in "+-"]
        return f"Change {name}", "", "\n".join(lines)[:4000], path
    if tool == "Write":
        return f"Write {name}", "", "", f"{path}\n{given.get('content', '')}"
    if tool in ("Read", "Grep", "Glob"):
        return f"Look at {name}" if name else "Search the folder", "Changes nothing.", "", path or str(given.get("pattern", ""))
    return tool, "", "", json.dumps(given, indent=1, ensure_ascii=False)


class Chat:
    """One conversation. Kept outside the public folder; Claude keeps its own memory of it under `session`."""

    def __init__(self, name, changed):
        self.name, self.changed = name, changed
        self.busy, self.live, self.doing, self.began, self.process, self.waiting, self.free = False, "", "", 0, None, {}, False
        self.path = parts.DATA / "chats" / (f"part-{name}.json" if name else "new.json")
        kept = printos.read(self.path) if self.path.exists() else {}
        self.session, self.events = kept.get("session"), kept.get("events", [])
        self.next = kept.get("next")  # typed while Claude worked: a message, and `back` once it will not go by itself any more
        if self.next:
            self.next["back"] = True
        for event in self.events:
            if event["who"] == "ask" and not event.get("answer"):
                event["answer"] = "gone"
        self.lock, self.known = threading.RLock(), set()

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        printos.save(self.path, dict(session=self.session, events=self.events, next=self.next))

    def add(self, who, text, **more):
        with self.lock:
            self.events.append(dict(who=who, text=text, **more))
            self.save()
        self.changed()

    def look(self):
        return dict(name=self.name, events=self.events, live=self.live, busy=self.busy, doing=self.doing, began=self.began, next=self.next)

    def send(self, text, sent=(), later=False):
        """Send it now, or with `later` once the answer that is being written is done."""
        with self.lock:
            if self.busy and not later:
                raise ValueError("Claude is still working here. Wait, or press Stop")
            before = self.next or dict(text="", pictures=[])
            if self.busy and len(before["pictures"]) + len(sent) > pictures.MOST:
                raise ValueError(f"At most {pictures.MOST} pictures in one message")
            names = pictures.take(list(sent)) if sent else []
            if not self.busy:
                return self.start(text, names)
            self.next = dict(text="\n\n".join(t for t in (before["text"], text) if t), pictures=before["pictures"] + names, id=uuid.uuid4().hex)
            self.save()
        self.changed()

    def start(self, text, names):
        self.busy, self.live, self.doing, self.began, self.free, self.stopped = True, "", "Thinking", time.time(), False, False
        self.known = set(parts.names())
        self.add("me", text, **(dict(pictures=names) if names else {}))
        threading.Thread(target=self.work, args=(text, names), daemon=True).start()

    def go_on(self):
        with self.lock:
            if self.next and not self.busy and not self.next.get("back"):
                message, self.next = self.next, None
                self.start(message["text"], message["pictures"])

    def take_back(self, got=None):
        """Give the waiting message to the page that asks for it. It stays here, unsent, until that page says it `got` it: an answer can be lost on the way."""
        with self.lock:
            message = self.next or dict(text="", pictures=[], id=None)
            if got:
                if got == message.get("id"):
                    self.next = None
                    pictures.forget(message["pictures"])
                    self.save()
                found = []
            else:
                found = [base64.b64encode(pictures.read(n)).decode() for n in message["pictures"] if (parts.DATA / "pictures" / n).is_file()]
                if self.next:
                    self.next["back"] = True
                    self.save()
        self.changed()
        return {} if got else dict(text=message["text"], pictures=found, id=message.get("id"))

    def again(self):
        """Send what was held back after Stop, an error or a new start."""
        with self.lock:
            if self.next:
                self.next.pop("back", None)
                self.save()
        self.go_on()
        self.changed()

    def pictures(self):
        return [n for e in self.events + [self.next or {}] for n in e.get("pictures", [])]

    def work(self, text, names):
        error = None
        try:
            error = self.turn(text, names)
        except Exception as exc:  # whatever it is, the chat must not stay busy for ever
            error = str(exc) or type(exc).__name__
        with self.lock:
            for event in self.events:
                if event["who"] == "ask" and not event.get("answer"):
                    event["answer"] = "gone"
            self.waiting.clear()
        if self.live.strip():  # stopped in the middle of a sentence
            self.add("ai", self.live)
        self.live, self.process = "", None
        if self.stopped:
            self.add("note", "Stopped")
        elif error:
            self.add("error", error)
        new = set(parts.names()) - self.known  # a file dropped in meanwhile is known
        with self.lock:
            if self.next and (self.stopped or error):
                self.next["back"] = True
                self.save()
            self.busy = False
        (self.changed(self if not self.name and len(new) == 1 else None, *new) or self).go_on()

    def command(self):
        project = parts.PROJECTS / self.name if self.name else None
        where = (f"They are looking at the part in {project}. Read its PROJECT.md first." + (
                 " Photos they sent of it are in its photos/ folder." if (project / "photos").is_dir() else "") if project else
                 f"They are on the first screen. If they describe a new object, start it with `new` in {parts.PROJECTS} before anything else.")
        words = [os.environ.get("PRINTOS_CLAUDE") or shutil.which("claude") or str(Path.home() / ".local/bin/claude"),
                 "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose", "--include-partial-messages",
                 "--permission-prompt-tool", "stdio", "--permission-mode", "manual", "--strict-mcp-config", "--add-dir", str(parts.ROOT),
                 "--disallowedTools", "AskUserQuestion,EnterPlanMode,ExitPlanMode,EnterWorktree",
                 "--append-system-prompt", TOLD.format(where=where, root=parts.ROOT)]
        return words + (["--resume", self.session] if self.session else [])

    def message(self, text, names):
        """What Claude gets: the pictures themselves, the words, and where the pictures are kept."""
        if not names:
            return text
        blocks = [pictures.block(n) for n in names]
        if self.name:
            try:
                text += "\n\n(Kept with the part, in this order: " + ", ".join(map(str, pictures.keep(self.name, names, text))) + ")"
            except Exception as exc:  # such as a log that can't be read
                self.add("error", f"Claude sees the pictures, but they could not be kept with the part: {exc}")
        return blocks + ([dict(type="text", text=text.strip())] if text.strip() else [])

    def turn(self, text, names):
        content = self.message(text, names)
        # Its own sign-in is used: a key in the environment would be billed apart. In the background a slice would outlive the answer.
        env = {k: v for k, v in os.environ.items() if not k.startswith(("ANTHROPIC_", "CLAUDE"))}
        env |= dict(UV_OFFLINE="1", CLAUDE_CODE_DISABLE_BACKGROUND_TASKS="1", BASH_DEFAULT_TIMEOUT_MS="1800000", BASH_MAX_TIMEOUT_MS="1800000")
        try:
            self.process = subprocess.Popen(self.command(), cwd=parts.HOME, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                            stderr=subprocess.PIPE, text=True, encoding="utf8", errors="replace", start_new_session=True)
        except FileNotFoundError:
            return "Claude Code is not on this Mac, and this chat works through it. Install it from claude.com/code and sign in"
        process, last = self.process, []
        if self.stopped:  # pressed before there was anything to stop
            kill(process)
        reader = threading.Thread(target=lambda: last.extend(process.stderr.read()[-1500:].splitlines()), daemon=True)
        reader.start()
        self.tell(dict(type="user", message=dict(role="user", content=content)))
        result = None
        for line in process.stdout:
            try:
                m = json.loads(line)
            except ValueError:
                continue
            if m.get("type") == "result":
                result = m
                break
            self.hear(m)
        self.end(process, reader, 0 if self.stopped else 60)
        if result is None:
            reader.join(2)
            return "\n".join(last[-5:]) or "Claude stopped without an answer. Send it again"
        self.session = result.get("session_id") or self.session
        if result.get("is_error"):
            return str(result.get("result") or "\n".join(map(str, result.get("errors") or [])) or "Claude stopped with an error")

    def end(self, process, reader, wait):
        """Let it finish its own closing checks, but never keep the owner waiting for them."""
        def close():
            try:
                process.stdin.close()
            except OSError:
                pass
            def rest():
                with process.stdout, process.stderr:
                    process.stdout.read()
                    reader.join()
            threading.Thread(target=rest, daemon=True).start()
            try:
                process.wait(wait)
            except subprocess.TimeoutExpired:
                kill(process)
        threading.Thread(target=close, daemon=True).start()

    def tell(self, message):
        with self.lock:
            try:
                self.process.stdin.write(json.dumps(message) + "\n")
                self.process.stdin.flush()
                return True
            except (OSError, ValueError, AttributeError):
                return False  # it has ended, which the reader notices

    def hear(self, m):
        kind, mine = m.get("type"), not m.get("parent_tool_use_id")
        if m.get("session_id") and kind == "system" and m.get("subtype") == "init":
            self.session = m["session_id"]
        if kind == "stream_event" and mine and (m["event"].get("delta") or {}).get("type") == "text_delta":
            self.live += m["event"]["delta"]["text"]
            self.changed()
        if kind == "assistant" and mine:
            for block in m["message"]["content"]:
                if block["type"] == "text" and block["text"].strip():
                    self.live = ""
                    self.add("ai", block["text"])
                if block["type"] == "tool_use":
                    title, _, change, exact = plainly(block["name"], block["input"])
                    self.doing = title
                    self.add("did", title, detail=(f"{exact}\n{change}" if change else exact)[:20000])
        if kind == "user" and mine:
            self.doing = "Thinking"
            self.changed()
        if kind == "control_request":
            self.asked(m["request_id"], m["request"])
        if kind == "control_cancel_request":
            self.answer(m.get("request_id"), "gone")

    def asked(self, number, request):
        if request.get("subtype") != "can_use_tool":
            return self.tell(dict(type="control_response", response=dict(subtype="error", request_id=number, error="not supported")))
        tool, given = request["tool_name"], request.get("input")
        given = given if isinstance(given, dict) else {}
        warned = request.get("decision_reason_type") == "hook"  # the folder's own guard against downloads wants the owner
        if self.free and not warned and designing(tool, given):
            return self.reply(number, given, True)
        title, note, change, exact = plainly(tool, given)
        with self.lock:
            if self.events and self.events[-1]["who"] == "did" and self.events[-1]["text"] == title:
                self.events.pop()  # the question says the same
        key = uuid.uuid4().hex
        self.waiting[key] = (number, given)
        self.add("ask", title, note=note, change=change, detail=exact[:20000], id=key, warn=str(request.get("decision_reason") or "") if warned else "",
                 design=designing(tool, given) and not warned)

    def reply(self, number, given, yes):
        answer = dict(behavior="allow", updatedInput=given) if yes else dict(behavior="deny", message="The owner said no. Do not try it another way; ask what they want")
        return self.tell(dict(type="control_response", response=dict(subtype="success", request_id=number, response=answer)))

    def answer(self, key, said):
        """The owner's answer to one question. Each counts once."""
        with self.lock:
            if said == "gone":
                key = next((k for k, (number, _) in self.waiting.items() if number == key), None)
            if key not in self.waiting:
                return
            event = next(e for e in self.events if e.get("id") == key)
            if said == "design" and not event["design"]:
                raise ValueError("That needs a yes of its own")
            number, given = self.waiting.pop(key)
            # Sent first: only what reached Claude may stand there as answered.
            sent = said != "gone" and self.reply(number, given, said in ("yes", "design"))
            event["answer"] = said if sent else "gone"
            self.free = self.free or sent and said == "design"
            self.save()
        self.changed()

    def stop(self):
        if self.busy:
            self.stopped, self.doing, process = True, "Stopping", self.process
            if not process:
                return
            timer = threading.Timer(4, kill, (process,))  # first: while a large message is still going in, telling has to wait
            timer.daemon = True
            timer.start()
            self.tell(dict(type="control_request", request_id="stop", request=dict(subtype="interrupt")))
            self.changed()

    def forget(self):
        with self.lock:
            if self.busy:
                raise ValueError("Claude is still working here. Press Stop first")
            pictures.forget(self.pictures())
            self.session, self.events, self.next = None, [], None
            self.path.unlink(missing_ok=True)
        self.changed()


def kill(process):
    if process.poll() is None:
        try:
            os.killpg(process.pid, signal.SIGTERM)  # with what it started, such as a slice
        except (ProcessLookupError, PermissionError):
            process.terminate()
