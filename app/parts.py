"""What the app shows of each project. Reads the records PrintOS keeps, and changes them only through PrintOS."""
import hashlib
import json
import os
import re
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path

from core import __main__ as printos
from core import stl

ROOT = printos.ROOT
HOME = Path(os.environ.get("PRINTOS_FOLDER") or ROOT.parent).resolve()  # the private folder that holds Projects/
PROJECTS = HOME / "Projects"
DATA = Path(os.environ.get("PRINTOS_APP_DATA") or Path.home() / ".printos/app")
ASKED = re.compile(r"(.*): asked ([\d.]+) mm, measured ([\d.]+) mm along [XYZ] \((?:gap|plastic|whole model)\)(.*)", re.S)
CODE = hashlib.sha256((ROOT / "core/check.py").read_bytes()).hexdigest()  # it stands alone, so nothing else can change its answer
jobs, slicing, turned, guard, slow = {}, {}, {}, threading.Lock(), printos.check


def remembered(plate, want, count):
    """The check of a sliced file takes seconds and gives the same answer for the same file, so each is done once."""
    key = hashlib.sha256(json.dumps([printos.digest(plate), want, count, CODE], sort_keys=True).encode()).hexdigest()
    path = DATA / "checks" / f"{key}.json"
    if path.exists():
        return printos.read(path)
    answer = list(slow(plate, want, count))
    path.parent.mkdir(parents=True, exist_ok=True)
    printos.save(path, answer)
    return answer


printos.check = remembered


def folder_of(name):
    """The folder of a part, only if it is one of those listed. A name from outside can never lead anywhere else."""
    if name not in names():
        raise ValueError("That part is not there any more")
    return PROJECTS / name


def names():
    return sorted(p.parent.name for p in PROJECTS.glob("*/project.json") if not p.parent.name.startswith("."))


def chosen(project, folder):
    """The choices a version was made with. Those of today may name other models."""
    return (printos.record(folder).get("inputs") or {}).get("choices") or printos.load(project)


def drawn(project, folder):
    """The model files of a version, or None if it stopped before they were made."""
    files = [folder / "source" / m for m in chosen(project, folder)["models"]]
    return files if files and all(f.is_file() for f in files) else None


def same_print(project, one, other):
    """Whether two versions put the same plastic in the same place, so that a result of one counts for the other."""
    a, b = (printos.record(project / "runs" / n) for n in (one, other))
    if a["state"] != "done" or b["state"] != "done":
        return False
    first, second = (({k: r["inputs"]["choices"].get(k) for k in ("models", "rotate", "settings")}, r["inputs"]["profile"], r["inputs"].get("presets")) for r in (a, b))
    if first != second:
        return False
    pairs = [[project / "runs" / n / "source" / m for n in (one, other)] for m in first[0]["models"]]
    return all(x.is_file() and y.is_file() and printos.digest(x) == printos.digest(y) for x, y in pairs)


def handed(project, folder):
    """The file the owner prints from, if it still is exactly this version."""
    copies = [e for e in printos.history(project) if e["kind"] == "ready" and e.get("run") == folder.name]
    if not copies:
        return None
    # Older handovers did not write down where to.
    places = [Path(copies[-1]["path"])] if copies[-1].get("path") else [p for p in HOME.glob("*/*.3mf") if p.name == copies[-1]["text"]]
    return next((p for p in places if p.is_file() and printos.digest(p) == printos.record(folder).get("sha256")), None)


def to_print(name, run):
    """The handed over file of the version the owner is looking at."""
    project, shown = folder_of(name), show(name)
    file = handed(project, project / "runs" / shown["run"]) if shown.get("run") else None
    if shown.get("run") != run:
        raise ValueError("There is a newer version by now. Look at it first, then open it")
    if shown["state"] not in ("ready", "printed") or not file:
        raise ValueError("This version was not handed over for printing. Ask in the chat to make it ready")
    return file


def show(name):
    project = folder_of(name)
    said = dict(name=name, title=name.replace("-", " ").capitalize(), job=jobs.get(name))
    try:
        return said | told(project)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        return said | dict(state="broken", why=[f"Its records can't be read: {exc}"], ask="", away=False, log=[], versions=[], models=[])


def told(project):
    config, events = printos.load(project), printos.history(project)
    folder, stale, problems = printos.status(project, config)
    run = printos.record(folder) if folder else {}
    results = [e for e in events if e["kind"] == "result"]
    counts = [e for e in results if folder and e.get("run") and (e["run"] == folder.name or same_print(project, e["run"], folder.name))]
    moves = [e["kind"] for e in events if e["kind"] in ("away", "back")]
    file = handed(project, folder) if folder else None
    if not folder:
        state, why = "empty", []
    elif stale or problems:
        state, why = "blocked", stale + problems
    else:
        state, why = "printed" if counts else "ready" if file else "checked", []
    # The newest version that has a shape: a failed one must not empty the plate.
    shaped = next((f for f in reversed(printos.runs(project)) if drawn(project, f)), None)
    sizes = [ASKED.fullmatch(line) for line in run.get("measured") or []]
    facts, choices = run.get("facts") or {}, (run.get("inputs") or {}).get("choices") or config
    return dict(
        ask=config["request"], state=state, why=why, away=bool(moves) and moves[-1] == "away",
        run=folder.name if folder else None, date=run.get("date"), file=file.name if file else None,
        result=(counts or [None])[-1], older=(results or [None])[-1],
        sizes=[dict(what=m[1], asked=float(m[2]), got=float(m[3]), more=m[4].strip(". ,")) for m in sizes if m],
        unsure=[dict(what=s["what"], mm=s["mm"], how=printos.SOURCES[s["from"]]) for s in choices.get("sizes", []) if s.get("from") in ("photo", "guess")],
        other=[line for line, m in zip(run.get("measured") or [], sizes) if not m],
        tests={kind: next((e["text"] for e in reversed(events) if e["kind"] == kind and folder and e.get("run") == folder.name), None)
               for kind in ("strength", "motion")},
        minutes=facts.get("minutes"), grams=facts.get("grams"), support=facts.get("support_grams"), warnings=facts.get("warnings", []),
        settings=choices["settings"], models=chosen(project, shaped)["models"] if shaped else [], shape=shaped.name if shaped else None,
        log=[dict(date=e["date"], kind=e["kind"], text=e["text"], run=e.get("run")) for e in reversed(events)],
        versions=[dict(run=f.name, date=r["date"], state=r["state"], why=r["why"], problems=len(r.get("problems") or []),
                       models=chosen(project, f)["models"] if drawn(project, f) else [], lines=(f / "slice.3mf").is_file())
                  for f in reversed(printos.runs(project)) for r in [printos.record(f)]])


def model(name, run, index):
    """One model of a version as STL bytes, lying as it is printed."""
    project = folder_of(name)
    if run not in [f.name for f in printos.runs(project)]:
        raise ValueError("That version is not there")
    folder = project / "runs" / run
    choices = chosen(project, folder)
    path = (folder / "source" / choices["models"][index]).resolve()
    if not path.is_relative_to(folder.resolve()) or path.suffix.lower() != ".stl":
        raise ValueError("That is not a model of this part")
    key = (path, path.stat().st_mtime_ns, tuple(choices["rotate"]))
    if key not in turned:
        points = stl.turn(stl.read(path), choices["rotate"])
        with guard:
            while len(turned) > 20:
                turned.pop(next(iter(turned)))
            turned[key] = bytes(80) + struct.pack("<I", len(points) // 3) + b"".join(
                struct.pack("<12fH", 0, 0, 0, *points[i], *points[i + 1], *points[i + 2], 0) for i in range(0, len(points), 3))
    return turned[key]


def write(name, kind, text, run=None):
    """Add to the log. A result belongs to the version the owner was looking at, which must have been handed over."""
    project = folder_of(name)
    if kind == "result" and run not in [e["run"] for e in printos.history(project) if e["kind"] == "ready"]:
        raise ValueError("That version was never handed over for printing")
    printos.log(project, kind=kind, text=text, run=run)
    printos.report(project, printos.load(project))


def slice_again(name, why, done, first=None):
    """Slice in the background. `first` changes the design; it runs once no other slice can start, and if it refuses nothing is sliced."""
    project = folder_of(name)
    with guard:
        if (jobs.get(name) or {}).get("busy"):
            raise ValueError("This part is being sliced already")
        before = jobs.get(name)
        jobs[name] = dict(busy=True, began=time.time(), text="")
    if first:
        try:
            first()
        except BaseException:
            if before:
                jobs[name] = before
            else:
                del jobs[name]
            raise

    def work():
        before = len(printos.runs(project))
        try:
            with subprocess.Popen([sys.executable, "-m", "core", "slice", str(project), f"--why={why}"], cwd=ROOT, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.PIPE, text=True, env=os.environ | {"UV_OFFLINE": "1"}, start_new_session=True) as process:
                slicing[name] = process
                text = process.communicate()[1].strip()[-1500:]
            text = "" if process.returncode == 0 or len(printos.runs(project)) > before else text  # a new version says itself what is wrong
        except OSError as exc:
            text = str(exc)
        slicing.pop(name, None)
        jobs[name] = dict(busy=False, text=text)
        done()
    threading.Thread(target=work, daemon=True).start()


def gaps():
    """This printer's measured fits, as written in the notes."""
    found = []
    for file, heading in (("fits.md", "Measured gaps"), ("joints.md", "Hinges")):
        text = re.search(rf"## {heading}.*?\n(.*?)(?=\n## |\Z)", (ROOT / "knowledge" / file).read_text(encoding="utf8"), re.S)
        points = [" ".join(p.split()) for p in re.split(r"(?m)^- ", text[1])[1:]] if text else []
        found += [p for p in points if "](" not in p and (file == "fits.md" or p.startswith("Measured"))]  # the rest is from books
    return found
