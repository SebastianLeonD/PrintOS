"""PrintOS: prepare a 3D print so that the file, its checks and its record always agree."""
import argparse
import contextlib
import hashlib
import json
import math
import operator
import re
import os
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from zipfile import BadZipFile, ZipFile

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None

from core import clip, heat, look, motion, slicer, stl, strength
from core.check import check

ROOT = Path(__file__).resolve().parents[1]
DECIDE = ("wall_loops", "sparse_infill_density", "enable_support")
SOURCES = dict(owner="measured on the real thing", maker="from its maker's drawing or a standard", printed="settled by a fit test",
               choice="our own choice, nothing real has to fit it", photo="read off a photo", guess="guessed")
POSES = [(0, 0, 0), (90, 0, 0), (-90, 0, 0), (180, 0, 0), (0, 90, 0), (0, -90, 0)]


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def load(project):
    """Read project.json and refuse anything that is not what the rest of the program expects."""
    config = read(project / "project.json")
    if not isinstance(config, dict):
        raise ValueError("project.json must hold named values. Compare it with one made by new")

    def texts(value):
        return isinstance(value, list) and all(isinstance(v, str) for v in value)

    def numbers(value):
        return isinstance(value, list) and len(value) == 3 and all(type(v) in (int, float) and abs(v) <= 360 for v in value)
    for key, good, wanted in (
            ("request", lambda v: isinstance(v, str), "text"),
            ("profile", lambda v: isinstance(v, str) and re.fullmatch(r"[\w-]+", v), "the name of a file in profiles/"),
            ("profile_changes", lambda v: isinstance(v, dict) and texts([*v.values()]), 'named texts, such as {"colour": "#000000"}'),
            ("build", texts, 'a list of texts, such as ["python3", "make.py"]'),
            ("models", texts, 'a list of file names, such as ["clip.stl"]'),
            ("rotate", numbers, "three angles in degrees, such as [90, 0, 0]"),
            ("settings", lambda v: isinstance(v, dict), "named values")):
        if key not in config or not good(config[key]):
            raise ValueError(f"{key} in project.json must be {wanted}")

    def asked(size):
        return (isinstance(size, dict) and set(size) <= {"what", "mm", "along", "at", "in", "model", "within", "from"}
                and isinstance(size.get("what"), str) and size.get("along") in ("X", "Y", "Z")
                and all(type(v) in (int, float) and 0 < v < 1e4 for v in (size.get("mm"), size.get("within", 0.1)))
                and ("within" not in size or size["within"] <= size["mm"] / 2)
                and ("at" not in size or isinstance(size["at"], list) and len(size["at"]) == 3
                     and all(type(v) in (int, float) and abs(v) < 1e4 for v in size["at"]))
                and str(size.get("from", "guess")) in SOURCES
                and size.get("in", "gap") in ("gap", "plastic")
                and (size.get("model") is None or isinstance(size["model"], str) and size["model"].lower().endswith(".stl")))
    if not isinstance(config.get("sizes", []), list) or not all(map(asked, config.get("sizes", []))):
        raise ValueError('sizes in project.json must be a list such as [{"what": "hole for the pin", "mm": 8.2, "along": "X", '
                         '"at": [0, 0, 5], "in": "gap"}]. "model" must be an .stl file, "within" at most half of "mm", and "from" one of ' + ", ".join(SOURCES) + '. See skills/design/SKILL.md')
    kinds = {"wall_loops": r"\d+", "sparse_infill_density": r"\d+(\.\d+)?%", "enable_support": r"[01]"}
    examples = {"wall_loops": "a whole number", "sparse_infill_density": 'a percentage, such as "15%"', "enable_support": "true or false"}
    for key, value in config["settings"].items():
        if value is None and key in DECIDE:
            continue  # not decided yet, which slice refuses with its own words
        if not isinstance(value, (str, int, float)) or not re.fullmatch(kinds.get(key, r"(?s).*\S.*"), slicer.text(value)):
            raise ValueError(f"{key} under settings must be {examples.get(key, 'one text or number')}")
    return config


def begin(project, request):
    if (project / "project.json").exists():
        raise ValueError(f"{project.name} exists already. Change its project.json instead")
    (project / "inputs").mkdir(parents=True)
    save(project / "project.json", dict(request=request, profile="a1", profile_changes={}, build=[], models=[], sizes=[],
                                        rotate=[0, 0, 0], settings=dict.fromkeys(DECIDE)))


def save(path, data):
    data = data if isinstance(data, str) else json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    with NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf8", delete=False) as f:
        f.write(data)
    try:
        Path(f.name).replace(path)
    finally:
        Path(f.name).unlink(missing_ok=True)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def junk(path):
    """Files the computer makes by itself. They never make a slice out of date."""
    return any(part.startswith(".") or part == "__pycache__" for part in path.parts)


def snapshot(project, config):
    """What the print depends on: input files, choices in project.json and Bambu's presets, but not the request text."""
    inputs = project / "inputs"
    for f in inputs.rglob("*"):
        if f.is_symlink() and f.is_dir():
            raise ValueError(f"{f.name} in inputs/ is a link to another folder, so a change there would go unnoticed. Copy the files in")
    files = {str(f.relative_to(inputs)): digest(f) for f in sorted(inputs.rglob("*"))
             if f.is_file() and not junk(f.relative_to(inputs))}
    choices = {k: v for k, v in config.items() if k != "request"}
    if "sizes" in choices:  # where a size comes from says nothing about the print, and is often known only later
        choices["sizes"] = [{k: v for k, v in size.items() if k != "from"} for size in choices["sizes"]]
    presets, _ = slicer.configure(profile(config), config["settings"])
    return {"files": files, "choices": choices, "profile": profile(config),
            "presets": hashlib.sha256(json.dumps(presets, sort_keys=True).encode()).hexdigest()}


def profile(config):
    values = read(ROOT / "profiles" / f"{config['profile']}.json")
    unknown = set(config["profile_changes"]) - set(values)
    if unknown:
        raise ValueError(f"profile_changes can only hold {', '.join(values)}. Remove {', '.join(unknown)}")
    return values | config["profile_changes"]


def runs(project):
    return sorted((project / "runs").glob("run-*"))


def record(folder):
    path = folder / "run.json"
    return read(path) if path.exists() else dict(date="", why="stopped before it began", state="unfinished")


@contextlib.contextmanager
def alone(project):
    """Let no other command change this project's records meanwhile. Never use one inside another: it would wait for itself."""
    with (project / ".log.lock").open("w") as lock:
        if fcntl:
            fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def log(project, **event):
    with alone(project):  # two at once would each write back what they read, and one entry would be gone
        events = history(project) + [dict(date=f"{datetime.now():%Y-%m-%d %H:%M}", **event)]
        save(project / "log.json", events)


def history(project):
    path = project / "log.json"
    return read(path) if path.exists() else []


def handed_over(project):
    """The run last copied for printing, and whether anyone has said how it came out."""
    run, answered = None, True
    for event in history(project):
        if event["kind"] == "ready":
            answered = answered and run == event["run"]
            run = event["run"]
        elif event["kind"] == "result" and event["run"] == run:
            answered = True
    return run, answered


def choose_cad():
    """Make `cad` mean Studio's where Studio is installed. Only that one can build the sketches people draw there by hand."""
    home, own = Path.home() / ".text-to-cad-studio", Path.home() / ".printos/cad"
    if os.environ.get("CAD_LAUNCHER_DIR") or not (home / "bin/cad").is_file():  # Studio sets that one for the AI inside it
        return
    # As in Studio's own studioEngine.ts, but with a server of our own: Studio starts its server with downloads allowed.
    studio = dict(CAD_STATE_DIR=f"{own}/state", CAD_CACHE_DIR=f"{own}/cache", CAD_ENGINE_DIR=f"{own}/engine",
                  CAD_ENGINE_PORT="3346", CAD_LAUNCHER_DIR=f"{home}/bin", CAD_UPDATE_CHECK="0", CAD_TELEMETRY="0",
                  CAD_STUDIO_ENGINE="1", UV_OFFLINE="1", PATH=f"{home}/bin{os.pathsep}{os.environ.get('PATH', '')}")
    try:
        # Does nothing where it runs already. Offline, because any design script could download packages.
        subprocess.run([home / "bin/cad", "server", "start"], env=os.environ | studio,
                       capture_output=True, text=True, timeout=120, check=True)
        os.environ.update(studio)
    except (OSError, subprocess.SubprocessError) as exc:
        print(f"Studio's cad did not start, so the other cad is used. It cannot build sketches drawn in Studio. {exc}\n"
              + (getattr(exc, "stderr", None) or "")[-300:], file=sys.stderr)


def build(project, config, folder):
    """Copy the inputs, rebuild the models from source, and return them turned the chosen way."""
    source = folder / "source"
    shutil.copytree(project / "inputs", source, ignore=lambda _, names: [n for n in names if junk(Path(n))])
    models = [(source / m).resolve() for m in config["models"]]
    if not models:
        raise ValueError("List the model files to print under models in project.json")
    measured = [(source / size["model"]).resolve() for size in config.get("sizes", []) if size.get("model")]
    for model in models + measured:
        if not model.is_relative_to(source.resolve()) or model.suffix.lower() != ".stl":
            raise ValueError(f"{model.name} must be an .stl inside inputs/")
    if config["build"]:
        for model in {*models, *measured}:
            model.unlink(missing_ok=True)  # so an old export can never stand in for a failed build
    if config["build"]:
        if config["build"][0] == "cad":
            choose_cad()
        with (folder / "build.log").open("wb") as out:
            code = subprocess.run(config["build"], cwd=source, stdout=out, stderr=subprocess.STDOUT,
                                  timeout=1800).returncode
        if code:
            tail = (folder / "build.log").read_text(errors="replace").strip()[-800:]
            raise ValueError(f"The design script failed, so nothing was sliced.\n{tail}")
    missing = [m.name for m in models if not m.is_file()]
    if missing:
        raise ValueError(f"No {', '.join(missing)} " + ("came out of the design script" if config["build"] else "in inputs/"))
    return models


def printed(folder, config, size):
    """Whether a size is measured on a model that is printed, however its name is written."""
    name = size.get("model") or config["models"][0]
    return any((folder / name).samefile(folder / model) for model in config["models"])


def measure(config, source):
    """Measure the finished models where project.json says, and refuse if one is not what was asked for."""
    lines, wrong = [], []
    for size in config.get("sizes", []):
        axis = "XYZ".index(size["along"])
        name = size.get("model") or config["models"][0]
        try:
            if not (source / name).is_file():
                raise ValueError(f"there is no {name}, " + ("the design script did not write it" if config["build"] else "put it in inputs/"))
            points = stl.read(source / name)
            found, kind = stl.across(points, axis, size["at"]) if "at" in size else (stl.size(points)[axis], "whole model")
            line = f"{size['what']}: asked {size['mm']} mm, measured {found:.2f} mm along {size['along']} ({kind})"
            line += "" if printed(source, config, size) else f", in {name}, which is not one of the printed files"
            good = abs(found - size["mm"]) <= size.get("within", 0.1) + 1e-6
            if "at" in size and size.get("in") != kind:
                good = False
                line += f'. Expected {size["in"]}' if "in" in size else '. Say what is there: "in": "gap" or "in": "plastic"'
        except ValueError as exc:
            line, good = f"{size['what']}: {exc}", False
        lines.append(line)
        wrong += [] if good else [line]
    if wrong:
        raise ValueError("The model is not the size that was asked for, so nothing was sliced.\n" + "\n".join(wrong))
    return lines


def place(models, folder, degrees):
    sizes, placed = {}, []
    for i, model in enumerate(models):
        points = stl.turn(stl.read(model), degrees)
        target = folder / f"{i + 1}-{model.name}"
        stl.write(target, points)
        sizes[model.name] = stl.size(points)
        placed.append(target)
    return placed, sizes


def slice_run(project, config, why):
    for key in DECIDE:
        if config["settings"].get(key) is None:
            raise ValueError(f"Decide {key} under settings in project.json first. See skills/print/SKILL.md")
    before = snapshot(project, config)
    run = dict(date=f"{datetime.now():%Y-%m-%d %H:%M}", why=why, state="unfinished", inputs=before)
    with alone(project):  # so a handover of an older run is either finished, or sees this one
        number = int(runs(project)[-1].name[4:]) + 1 if runs(project) else 1
        folder = project / "runs" / f"run-{number:04d}"
        folder.mkdir(parents=True)
        save(folder / "run.json", run)
    report(project, config)  # so the page never shows the older run as current if this one is stopped
    try:
        presets, want = slicer.configure(before["profile"], config["settings"])
        models = build(project, config, folder)
        run["measured"] = measure(config, folder / "source")
        run["pieces"] = {m.name: len(stl.bodies(stl.read(m))) for m in models}
        placed, run["sizes"] = place(models, folder, config["rotate"])
        with ThreadPoolExecutor(1) as beside:  # drawn while Bambu Studio works, so it costs next to no time
            halt = threading.Event()
            pictures = beside.submit(save_look, folder, models, halt)
            try:
                plate = slicer.run(folder, placed, presets, want["different_settings_to_system"])
                run["look"] = pictures.result()
            finally:
                halt.set()  # a slicer that failed waits for no picture
        for path in placed:
            path.unlink()
        run["problems"], run["facts"] = check(plate, want, len(placed))
        run["sha256"] = digest(plate)
        if snapshot(project, load(project)) != before:
            raise ValueError("Inputs changed while slicing. Slice again")
        run["state"] = "done"
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        run |= dict(state="failed", problems=[str(exc)])
    save(folder / "run.json", run)
    save_preview(folder)
    return folder


def save_look(folder, models, halt):
    """Four pictures of the models as drawn: above, below, and cut open twice."""
    try:
        until = time.monotonic() + 30
        points = [stl.read(m) for m in models]
        if sum(map(len, points)) > 3 * 200_000:
            return ["No look.png: too many triangles to draw each time. Use look if you need it"]
        return look.sheet(points, folder / "look.png", enough=lambda: halt.is_set() or time.monotonic() > until)
    except Exception as exc:
        return [f"No look.png: {exc or type(exc).__name__}. The slice does not depend on it"]  # a picture is a convenience, never a reason to fail


def save_preview(folder):
    try:
        with ZipFile(folder / "slice.3mf") as z:
            (folder / "preview.png").write_bytes(z.read("Metadata/plate_1.png"))
    except (OSError, KeyError, BadZipFile):
        pass  # a picture is a convenience, never a reason to fail


def status(project, config):
    """Return (latest run folder, problems that only a new slice can fix, problems the owner may accept)."""
    if not runs(project):
        return None, ["Nothing sliced yet"], []
    folder = runs(project)[-1]
    run = record(folder)
    if run["state"] != "done":
        return folder, run.get("problems") or [f"{folder.name} is still running or was stopped. Slice again if nothing is running"], []
    plate = folder / "slice.3mf"
    if not plate.is_file() or digest(plate) != run["sha256"]:
        return folder, ["The sliced file changed after it was checked. Slice again"], []
    try:
        now = snapshot(project, config)
    except (OSError, ValueError, KeyError) as exc:
        return folder, [f"project.json has a mistake: {exc}"], []
    if run["inputs"] != now:
        was, files = run["inputs"], now["files"]
        changed = sorted(n for n in {*was["files"], *files} if was["files"].get(n) != files.get(n))
        return folder, ["The design or settings changed after this slice" + (f" ({', '.join(changed)})" if changed else "") + ". Slice again"], []
    _, want = slicer.configure(profile(config), config["settings"])
    return folder, [], check(plate, want, len(config["models"]))[0]


def unsure(sizes):
    """What to tell the owner about sizes that nobody measured. Three failed prints came from sizes read off a photo."""
    lines = [f"NOT MEASURED, {SOURCES[kind]}: " + "; ".join(f"{s['what']} ({s['mm']} mm)" for s in found)
             for kind in ("photo", "guess") if (found := [s for s in sizes if s.get("from") == kind])]
    if unsaid := sum("from" not in s for s in sizes):
        lines.append(f'{unsaid} of {len(sizes)} sizes do not say where they come from. Add "from" to each: {", ".join(SOURCES)}')
    return lines


def summary(run, config):
    facts, told = run.get("facts"), unsure(config.get("sizes", []))
    if not facts:
        return told
    choices = run["inputs"]["choices"]
    used = run["inputs"]["profile"]
    lines = [f"{facts['minutes']} min, {facts['grams']} g, of which {facts['support_grams']} g is support",
             f"Longest line sticking out over nothing {facts['loose_mm']} mm, longest bridge {facts['bridge_mm']} mm, "
             f"leaning out steeper than prints well {facts.get('steep_mm', '?')} mm",
             f"{used['printer']}, {used['filament']} {used['colour']}, {used['plate']}",
             "Settings: " + ", ".join(f"{k} {v}" for k, v in choices["settings"].items())]
    lines += [f"{name}: {' x '.join(map(str, size))} mm as it sits on the plate" for name, size in run["sizes"].items()]
    lines += [f"{name}: {n} separate bod{'y' if n == 1 else 'ies'} in the model" for name, n in run.get("pieces", {}).items()]
    lines += [f"Bambu Studio warns: {w}" for w in facts.get("warnings", [])]
    lines += run.get("measured") or ["No sizes under sizes in project.json, so nothing compared the model with the request"]
    lines += told
    if not choices["build"]:
        lines.append("Models used as given, not rebuilt from a design script")
    return lines


def report(project, config):
    """Write PROJECT.md from the records, so it is right even if nobody remembered to update it."""
    out = [f"# {project.name}", "", "Written by PrintOS. Do not edit: use `note` or `slice`.", "",
           f"**Asked for:** {config['request']}", ""]
    folder, stale, problems = status(project, config)
    if folder:
        run = record(folder)
        state = "Checks passed" if not stale + problems else "NOT ready to print"
        out += [f"**{state}** ({folder.name}, {run['date']})", ""]
        out += [f"- {p}" for p in stale + problems]
        if (folder / "preview.png").is_file():
            out += ["", f"![Preview](runs/{folder.name}/preview.png)", ""]
        out += [f"- {line}" for line in summary(run, config)] + [""]
    printed, answered = handed_over(project)
    if not answered:
        out += [f"**Not known yet:** how {printed} printed.", ""]
    out += ["## Notes and results", ""]
    out += [f"- {e['date']} {e['kind']}{' ' + e['run'] if e.get('run') else ''}: {e['text']}"
            for e in reversed(history(project))]
    out += ["", "## Runs", ""]
    for past in reversed(runs(project)):
        run = record(past)
        facts = run.get("facts") or {}
        numbers = f" {facts['minutes']} min, {facts['grams']} g." if facts else ""
        verdict = "unfinished" if run["state"] == "unfinished" else "failed" if run["state"] != "done" else "problems found" if run["problems"] else "passed"
        out.append(f"- {past.name} {run['date']} {verdict}:{numbers} {run['why']}")
    save(project / "PROJECT.md", "\n".join(out) + "\n")


def owner_accepts(problems, reason):
    """Ask the person at the computer. The program asks, so an AI cannot answer by adding a flag."""
    question = "Use this print file although it failed its checks?\n\n" + "\n".join(problems) + f"\n\nReason given: {reason}"
    if sys.platform == "darwin":
        script = ('on run a', 'display dialog (item 1 of a) with title "PrintOS" buttons {"Use it anyway", "Keep blocked"} '
                  'default button 2 with icon caution giving up after 100', 'end run')
        answer = subprocess.run(["osascript", *(x for line in script for x in ("-e", line)), question],
                                capture_output=True, text=True).stdout
        return "button returned:Use it anyway" in answer
    return sys.stdin.isatty() and input(question + "\nType yes to accept: ").strip().lower() == "yes"


def ready(project, config, target, reason):
    folder, stale, problems = status(project, config)
    if stale:
        raise ValueError("\n".join(stale))
    if target.suffix != ".3mf" or not target.parent.is_dir() or target.is_relative_to(project) or target.is_relative_to(ROOT):
        raise ValueError("Give a .3mf name in an existing folder outside the project and outside PrintOS, which is public")
    if not any(printed(folder / "source", config, size) for size in config.get("sizes", [])):
        raise ValueError("No size is measured in a file that is printed, so nothing shows that this is what was asked for. Point at least one at "
                         f"{config['models'][0]}: sizes measured in other files don't count. Put every size the owner "
                         "named or that must fit under sizes in project.json, then slice again. See skills/design/SKILL.md")
    if problems:
        if not reason:
            raise ValueError("Blocked:\n" + "\n".join(problems) + "\nFix it, or ask the owner and pass --override with their reason")
        if not owner_accepts(problems, reason):
            raise ValueError("Still blocked: the owner did not accept it")
        if status(project, load(project)) != (folder, [], problems):
            raise ValueError("Something changed while the owner was deciding. Run status and ask again")
        log(project, kind="override", run=folder.name, text=f"{reason} | " + "; ".join(problems))
    copy = target.with_name(f".{target.name}.{os.getpid()}.new")  # its own name, so two at once cannot mix
    try:
        shutil.copyfile(folder / "slice.3mf", copy)
        if digest(copy) != read(folder / "run.json")["sha256"]:
            raise ValueError("The copy came out different. Try again")
        with alone(project):
            if status(project, load(project)) != (folder, [], problems):
                raise ValueError("Something changed while the file was being copied. Run status and try again")
            if target.exists() and digest(target) != digest(copy):
                kept = project / "replaced"
                kept.mkdir(exist_ok=True)
                shutil.copy2(target, kept / f"{datetime.now():%Y%m%d-%H%M%S-%f} {target.name}")
            copy.replace(target)
    finally:
        copy.unlink(missing_ok=True)
    log(project, kind="ready", run=folder.name, text=target.name, path=str(target))
    print(f"Copied to {target}. Nothing was sent to the printer.")
    print("\n".join(summary(record(folder), config)))
    done = {event["kind"] for event in history(project) if event.get("run") == folder.name}
    if any(size.get("from") in ("photo", "guess") for size in config.get("sizes", [])):
        print("Before the owner prints: name the sizes that are NOT MEASURED and ask for a ruler or caliper on the one that decides the fit. "
              "If they can't measure it, offer a test piece first: only the place that has to fit, in three sizes. See skills/fit/SKILL.md")
    if left := [name for name in ("strength", "motion") if name not in done]:
        print(f"Never run on this version: {', '.join(left)}. Fine only if nothing carries weight or moves. Snap hooks need clip")
    print(f"Show the owner {folder / 'preview.png'}. After it prints, ask how it came out and record it with note --result.")


def on_a_face(models):
    """Poses that lay one of the large flat outside faces on the plate, largest first.
    A face can lie on the plate when no corner of the model sticks out past it."""
    faces = []
    for model in models:
        points, areas = stl.read(model), {}
        for i in range(0, len(points), 3):
            a, b, c = points[i:i + 3]
            u, v = [q - p for p, q in zip(a, b)], [q - p for p, q in zip(a, c)]
            n = [u[k - 2] * v[k - 1] - u[k - 1] * v[k - 2] for k in range(3)]
            if long := math.hypot(*n):
                n = [k / long for k in n]
                areas.setdefault(tuple(round(k, 2) for k in n), []).append((long / 2, n, a))
        corners = set(points)
        sides = sorted(((sum(t[0] for t in found), found) for found in areas.values()), key=lambda s: -s[0])
        for whole, found in sides[:40]:  # shortcut: a part with 40 larger faces hidden inside loses the rest, raise it if one turns up
            n = max(found)[1]
            along = lambda p: sum(map(operator.mul, n, p))
            out = max(map(along, corners))
            if area := sum(t[0] for t in found if out - along(t[2]) < 0.05):
                faces.append((area, n))
    faces.sort(key=lambda f: -f[0])
    # One strip of a round side has a like strip on both sides of it. Each lies as badly as the next, so none is worth a slice.
    beside = lambda f: sum(f[0] / 2 < area < f[0] * 2 and 0.94 < sum(map(operator.mul, f[1], n)) < 0.9999 for area, n in faces)
    flat = [f for f in faces if f[0] >= faces[0][0] / 10 and beside(f) < 2]
    return [(round(math.degrees(math.atan2(0.0 - y, -z)), 2) + 0.0, round(math.degrees(math.atan2(x, math.hypot(y, z))), 2) + 0.0, 0) for _, (x, y, z) in flat]


def orient(project, config, extra):
    presets, want = slicer.configure(profile(config), config["settings"])
    with TemporaryDirectory() as scratch:
        scratch = Path(scratch)
        models = build(project, config, scratch)

        def attempt(pose):
            folder = scratch / "_".join(map(str, pose))
            folder.mkdir()
            try:
                placed, _ = place(models, folder, pose)
                return pose, *check(slicer.run(folder, placed, presets, want["different_settings_to_system"]), want, len(models))
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                return pose, [str(exc)], {}
        now = tuple(config["rotate"])
        same_side_up = [p for p in POSES if p != now and math.dist(strength.up(p), strength.up(now)) < 1e-6]
        poses = dict.fromkeys([now, *(p for p in POSES if p not in same_side_up), *extra])
        tried = len(poses)
        for pose in on_a_face(models):
            if len(poses) < tried + 3 and all(math.dist(strength.up(p), strength.up(pose)) > 0.02 for p in poses):
                poses[pose] = None
        with ThreadPoolExecutor(3) as pool:
            results = list(pool.map(attempt, poses))
    print(f"{'rotate x,y,z':<20}{'minutes':>8}{'grams':>8}{'support g':>11}{'loose mm':>10}{'bridge mm':>11}{'steep mm':>10}  checks")
    for pose, problems, facts in sorted(results, key=lambda r: (bool(r[1]), r[2].get("minutes", 1e9))):
        numbers = [facts.get(k, "-") for k in ("minutes", "grams", "support_grams", "loose_mm", "bridge_mm", "steep_mm")]
        print(f"{','.join(map(str, pose)):<20}{numbers[0]:>8}{numbers[1]:>8}{numbers[2]:>11}{numbers[3]:>10}{numbers[4]:>11}{numbers[5]:>10}  "
              + ("; ".join(problems)[:110] or "passed"))
    print("Layers are the weak direction: rule out poses where the load pulls layers apart. If speed and supports "
          "still disagree, ask the owner which matters. Then set rotate in project.json.")


def test_strength(project, config, step, study, limits):
    """Solve one load with text-to-cad, then judge the layers in every pose from that one solution."""
    folder, stale, _ = status(project, config)
    if stale:
        raise ValueError("\n".join(stale))
    if not limits:
        if slicer.preset("filament", profile(config)["filament"]).get("filament_type") != ["PLA"]:
            raise ValueError("Only PLA's strength is built in. Give --limits ALONG,ACROSS in MPa from the filament's data sheet")
        limits = strength.PLA
    if len(limits) != 2 or not all(0 < v < math.inf for v in limits):
        raise ValueError("--limits needs two strengths in MPa: along the layers, then across them, such as 31,14")
    choose_cad()
    if not shutil.which("cad"):
        raise ValueError("This needs text-to-cad. With the owner's yes: uv tool install cad==0.11.30, then cad telemetry off")
    source = (folder / "source").resolve()
    files = [(source / name).resolve() for name in (step, study)]
    for file in files:
        if not file.is_relative_to(source) or not file.is_file():
            raise ValueError(f"{file.name} is not in {source}. The design script must write the STEP, and the study goes in inputs/")
    if config["build"] and (project / "inputs" / step).exists():
        raise ValueError(f"inputs/ holds a {step}, so an old one could be tested. Delete it and let the design script write it")
    listed = subprocess.run(["cad", "step", "solve", files[0], "--json"], capture_output=True, text=True, timeout=300)
    if listed.returncode:
        raise ValueError("text-to-cad could not read this:\n" + (listed.stdout + listed.stderr).strip()[-900:])
    wanted = read(files[1])
    print("\n".join(strength.name_faces(wanted, json.loads(listed.stdout)["faces"])))
    kept = folder / "strength" / Path(study).stem  # one for each load, so a second does not wipe out the first
    scratch = TemporaryDirectory(dir=folder)  # its own folder, or two tests at once could read each other's answer
    out = Path(scratch.name) / "strength"
    solve = subprocess.run(["cad", "step", "solve", files[0], "--study", json.dumps(wanted), "--out", out, "--deck"],
                           capture_output=True, text=True, timeout=900)
    result = read(out / "result.json") if (out / "result.json").is_file() else {}
    # It exits 1 when the part breaks on paper, with a full solution all the same.
    if solve.returncode not in (0, 1) or not result.get("measurements") or not (out / "ccx.inp").is_file():
        raise ValueError("text-to-cad could not solve this:\n" + (solve.stdout + solve.stderr).strip()[-900:])
    subprocess.run(["cad", "run", "ccx", "-i", "ccx"], cwd=out, capture_output=True, timeout=900, check=True)
    now = tuple(config["rotate"])
    results, beside = strength.compare(out, dict.fromkeys([now, *POSES]), limits)
    _, times, where, *_ = results[0]
    try:
        save(out / "strain.json", json.dumps(dict(holds=min(times, 99), where=where, **strength.picture(out, now, limits))))
    except Exception as exc:  # the answer below stands without it
        print(f"The app cannot show this in colours: {type(exc).__name__} {exc}")
    for path in out.glob("ccx.*"):
        path.unlink()  # tens of megabytes, and made again in seconds
    with alone(project):
        shutil.rmtree(kept, ignore_errors=True)
        shutil.copytree(out, kept)
    scratch.cleanup()
    print(f"{'rotate x,y,z':<16}{'times stronger':>15}  gives way first")
    for pose, times, where, stress, place in results:
        times = math.floor(times * 10) / 10  # 2.96 must not read as 3
        print(f"{','.join(map(str, pose)):<16}{times:>15.1f}  {where}, {stress:.1f} MPa near {place}" + ("  <- now" if pose == now else ""))
    _, times, where, stress, place = results[0]
    times = math.floor(times * 10) / 10
    for finding in result.get("findings", []):
        if finding["code"] not in ("yields", "low_margin", "peak_at_fixture"):  # said better by the table and the line below
            print(f"text-to-cad: {finding['message']}")
    log(project, kind="strength", run=folder.name,
        text=f"{times:.1f} times what {study} needs as it prints now; gives way first {where} near {place}")
    print(f"Pictures are in {kept}. Aim for 3 or more. This assumes solid plastic and one steady push: thin walls, low infill, "
          f"drops, heat and months of load all lower it. Right beside the held faces the model reads up to {beside:.1f} MPa. "
          "That is usually false and is left out, but look there in stress.png.")


COMMON = set("""a about an and any are at be best but by can do does for from get have how i if in is it its make
me my need of on or out part print printed should so than that the there thing this to too use way what when
where which why will with would you""".split())


def stem(word):
    return re.sub(r"(?<=\w{3})(ing|est|er|ed|es|e|s|y)$", "", word)


def sections(path):
    """Yield (heading, lines) for each part of a note, without its source list."""
    title = heading = path.parent.name if path.name in ("SKILL.md", "PROJECT.md") else path.stem
    lines = []
    for line in [*path.read_text(encoding="utf8").splitlines(), "## end"]:
        if re.match(r"#+ ", line):
            if lines and heading != "Sources":
                yield f"{title}: {heading}", lines
            heading, lines = line.lstrip("# "), []
        elif line.strip():
            lines.append(line.strip())


def linked(path):
    """Notes that link to this one or that it links to, from Graphify's map if there is one."""
    try:
        graph = read(ROOT / "graphify-out/graph.json")
        files = {node["id"]: node.get("source_file") for node in graph["nodes"]}
        pairs = [(files.get(e["source"]), files.get(e["target"])) for e in graph["links"] if e["relation"] == "references"]
    except (OSError, ValueError, KeyError, TypeError):
        return []
    here = path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else None
    near = {b if a == here else a for a, b in pairs if here in (a, b)} - {here, None}
    return sorted(n for n in near if re.fullmatch(r"knowledge/(?!README)\w+\.md|skills/\w+/SKILL\.md", n) and (ROOT / n).exists())


def search(words):
    # cad and fea are manuals for their own tools, and answer nothing about printing.
    skills = [p for p in (ROOT / "skills").glob("*/SKILL.md") if p.parent.name not in ("cad", "fea")]
    places = [*(ROOT / "knowledge").glob("*.md"), *skills, *(ROOT.parent / "Projects").glob("*/PROJECT.md")]
    asked = re.findall(r"\w+", " ".join(words).casefold())
    stems = list(dict.fromkeys(stem(w) for w in asked if w not in COMMON)) or [stem(w) for w in asked]
    parts = [(path, heading, lines) for path in sorted(places) for heading, lines in sections(path)]

    def has(text, word):
        return re.search(rf"\b{re.escape(word)}", text.casefold())
    hits = {w: [has(f"{heading} {' '.join(lines)}", w) for _, heading, lines in parts] for w in stems}
    # A rare word says more than a common one, and a heading says more than a line.
    worth = {w: math.log(1 + len(parts) / max(1, sum(map(bool, found)))) for w, found in hits.items()}
    scores = [sum(worth[w] * (2 if has(parts[i][1], w) else 1) for w in stems if hits[w][i]) for i in range(len(parts))]
    best = [i for i in sorted(range(len(parts)), key=lambda i: -scores[i]) if scores[i] > max(scores) / 2][:3]
    if not best:
        raise ValueError("Nothing found. Try other words, or search online and add what you learn to knowledge/")
    for i in best:
        path, heading, lines = parts[i]
        if len(lines) > 8:
            lines = sorted(lines, key=lambda line: -sum(worth[w] for w in stems if has(line, w)))[:6]
        print(path, f"[{heading}]")
        print(*[f"  {line[:300]}" for line in lines], sep="\n")
    missing = [w for w in stems if not any(hits[w])]
    if missing:
        print("No note mentions:", ", ".join(missing))
    if near := linked(parts[best[0]][0]):
        print("Also linked:", ", ".join(near))


def arguments(argv):
    parser = argparse.ArgumentParser(prog="python3 -m core", description=__doc__)
    commands = parser.add_subparsers(required=True, dest="command", metavar="command")

    def add(name, about, project=True):
        sub = commands.add_parser(name, help=about, description=about)
        if project:
            sub.add_argument("project", type=Path)
        return sub
    add("new", "start a project").add_argument("request", help="what the owner asked for, in their words")
    add("orient", "slice the part in several poses and compare").add_argument(
        "--pose", action="append", default=[], metavar="X,Y,Z", help="also try this rotation in degrees, as --pose=45,0,0")
    add("slice", "rebuild, slice and check").add_argument("--why", required=True, help="what changed and why")
    add("status", "say whether the latest slice is current and passes")
    sub = add("strength", "test a load, and compare how each pose holds it")
    sub.add_argument("step", help="STEP file the design script writes")
    sub.add_argument("study", help="study file in inputs/, see skills/fea/SKILL.md")
    sub.add_argument("--limits", metavar="ALONG,ACROSS", help="strength in MPa along and across the layers")
    sub = add("motion", "check that moving parts keep their gap through the whole movement")
    sub.add_argument("script", help="design script in inputs/ that holds the joints")
    sub.add_argument("model", help="its @model function that returns the whole mechanism")
    sub.add_argument("--gap", type=float, default=0.2, metavar="MM", help="smallest gap wanted per side, 0.2 unless given")
    sub = add("ready", "copy a passing slice to where the owner prints from")
    sub.add_argument("target", type=Path)
    sub.add_argument("--override", metavar="REASON", help="the owner's own reason. They must also confirm on screen")
    sub = add("note", "record a decision, or with --result how a print came out")
    sub.add_argument("text")
    sub.add_argument("--result", action="store_true")
    sub = add("look", "draw four pictures: from above, from below, and cut open twice. Several files are drawn together", project=False)
    sub.add_argument("files", nargs="+", metavar="FILE", help="STL or 3MF. FILE.stl#2 is its second largest body")
    sub.add_argument("--cut", action="append", default=[], metavar="Y=12.5", help="cut here, twice at most. Through the middle unless given")
    sub.add_argument("--near", metavar="X,Y,Z", help="show the cuts close by, 24 mm around this place")
    sub = add("measure", "read sizes off any STL or 3MF: bodies, flat faces, and the walls and gaps through a point", project=False)
    sub.add_argument("file", metavar="FILE", help="STL or 3MF. FILE.stl#2 is its second largest body")
    sub.add_argument("--at", action="append", metavar="X,Y,Z", help="list plastic and gaps along X, Y and Z through here, as --at=0,-5,3")
    sub = add("fits", "put two parts together: do they run into each other, and how much play is there each way", project=False)
    sub.add_argument("first", metavar="FILE", help="the part that is moved. FILE.stl#2 is its second largest body")
    sub.add_argument("second", metavar="FILE", help="the part that stays")
    sub.add_argument("--turn", metavar="X,Y,Z", help="turn the first by these degrees about the origin, before it is moved")
    sub.add_argument("--move", metavar="X,Y,Z", help="move the first by this many mm, as --move=0,0,-3")
    sub.add_argument("--from", dest="way", metavar="X,Y,Z", help="also follow its straight way in, from this far away, as --from=0,60,0")
    sub.add_argument("--near", metavar="X,Y,Z", help="cut the picture here, such as through a hook, and not at the tightest place")
    sub = add("heat", "estimate whether a part gets hot enough to soften", project=False)
    sub.add_argument("material", help="PLA, PETG, or the softening temperature in C from the filament's data sheet")
    sub.add_argument("--watts", required=True, metavar="LOW,HIGH", help="heat given off inside the box or into the spot")
    sub.add_argument("--room", required=True, metavar="LOW,HIGH", help="air temperature around the part in C. Below zero as --room=-5,10")
    sub.add_argument("--wall", required=True, metavar="MM", help="wall thickness")
    where = sub.add_mutually_exclusive_group(required=True)
    where.add_argument("--box", metavar="X,Y,Z", help="closed box, outside size in mm, with the heat loose inside")
    where.add_argument("--plate", metavar="X,Y", help="wall in mm that something hot touches in the middle")
    sub.add_argument("--touch", metavar="MM", help="with --plate: how wide the hot spot is")
    sub = add("clip", "estimate whether a snap hook survives, and how hard it pushes in and pulls out", project=False)
    sub.add_argument("material", help="PLA, the only one looked up")
    sub.add_argument("--beam", required=True, metavar="L,T,W", help="mm from root to catch, thickness in the bending direction, width")
    sub.add_argument("--fillet", required=True, metavar="MM", help="radius at the root, 0 if sharp")
    sub.add_argument("--overlap", required=True, metavar="MM", help="how far one hook sticks out past its beam")
    sub.add_argument("--play", required=True, metavar="MM", help="gap per side between beam and socket")
    sub.add_argument("--lead", required=True, type=float, metavar="DEGREES", help="slope of the lead-in from the push direction")
    sub.add_argument("--catch", required=True, type=float, metavar="DEGREES", help="slope of the catch face, 90 if square")
    sub.add_argument("--arms", required=True, type=int, help="how many hooks bend at once")
    sub.add_argument("--layers", required=True, choices=clip.TAKES, help="along: beam printed lying down. across: standing up")
    # It has no option letters of its own, so that --version and the like reach cad.
    commands.add_parser("cad", help="run cad, the one from Studio where Studio is installed",
                        prefix_chars="+").add_argument("words", nargs=argparse.REMAINDER)
    add("search", "answer a question from the notes, skills and past projects", project=False).add_argument("words", nargs="+")
    return parser.parse_args(argv)


def outside(words):
    """The words for cad and a folder to run it in, so that nothing it writes lands in PrintOS. The words were typed in PrintOS."""
    moved, files = [], []
    for word in words:
        option, equals, value = word.partition("=") if word.startswith("-") else ("", "", word)
        # os.path takes any text, such as a study written out in full. A folder such as "." stays as it is: it means the new one.
        if os.path.isfile(value) or value.startswith(".."):
            value = str(Path(value).resolve())
        word, path = option + equals + value, Path(value)
        if path.is_absolute() and path.resolve().is_relative_to(ROOT):
            raise ValueError("Keep designs outside the PrintOS folder, which is public. Give full paths, of the script and of what it writes")
        files += [path] if os.path.isfile(path) and path.is_absolute() else []
        moved.append(word)
    home = files[0].parent if files else Path.home() / ".printos" / "drawings"
    # A file written into inputs/ would count as a change to the design.
    folder = home.parent / "view" if home.name == "inputs" else home
    folder.mkdir(parents=True, exist_ok=True)
    if not files:
        print(f"Files given without a full path are in {folder}", file=sys.stderr)
    return moved, folder


def main(argv=None):
    args = arguments(argv)
    if args.command == "search":
        return search(args.words)
    if args.command == "cad":
        choose_cad()
        words, cwd = args.words, None
        if Path.cwd().is_relative_to(ROOT):  # what a design writes must not land here: this folder is public
            words, cwd = outside(words)
        raise SystemExit(subprocess.run(["cad", *words], cwd=cwd).returncode)
    if args.command == "heat":
        return heat.answer(args)
    if args.command in ("look", "measure", "fits"):
        return getattr(look, f"answer_{args.command}")(args)
    if args.command == "clip":
        return clip.answer(args)
    project = args.project.resolve()
    if project.is_relative_to(ROOT):
        raise ValueError("Keep projects outside the PrintOS folder, which is public")
    if args.command == "new":
        begin(project, args.request)
        print(f"Created {project}. Put the design in inputs/ and fill in project.json. See skills/design/SKILL.md")
    config = load(project)
    if args.command == "orient":
        return orient(project, config, [tuple(map(float, p.split(","))) for p in args.pose])
    try:
        if args.command == "slice":
            if not args.why.strip():
                raise ValueError("Say what changed and why")
            mine = record(slice_run(project, config, args.why.strip()))
        if args.command == "note":
            latest = runs(project)[-1].name if runs(project) else None
            log(project, kind="result" if args.result else "note", text=args.text,
                run=args.result and handed_over(project)[0] or latest)
        if args.command == "strength":
            test_strength(project, config, args.step, args.study, args.limits and [float(v) for v in args.limits.split(",")])
        if args.command == "motion":
            folder, stale, _ = status(project, config)
            if stale:
                raise ValueError("\n".join(stale))
            choose_cad()
            said, clear = motion.test(folder, args.script, args.model, args.gap, config["models"])
            log(project, kind="motion", run=folder.name, text=said)
            if not clear:
                raise ValueError(said)
        if args.command == "ready":
            ready(project, config, args.target.resolve(), args.override)
    finally:
        report(project, config)
    failed = []
    if args.command in ("slice", "status"):
        folder, stale, problems = status(project, config)
        failed = stale + problems
        if args.command == "slice" and mine["state"] == "failed" and not failed:  # another slice came out well meanwhile, which says nothing about this one
            failed = mine["problems"]
        if folder:
            print("\n".join(summary(record(folder), config)))
        if not failed:
            seen = "look.png" if (folder / "look.png").is_file() else "preview.png"
            print(f"Checks passed for {folder.name}. Now open {folder / seen}: checks cannot tell whether it is the object the owner wanted.")
            print("\n".join(record(folder).get("look", [])))
    printed, answered = handed_over(project)
    if args.command not in ("note", "ready") and not answered:
        print(f"Nobody has recorded how {printed} printed. Ask the owner, then use note --result.")
    if failed:
        raise ValueError("NOT ready to print:\n" + "\n".join(failed))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        raise SystemExit(f"Missing {exc} in a project file" if isinstance(exc, KeyError) else str(exc))
    except (TypeError, AttributeError) as exc:
        raise SystemExit(f"log.json or run.json in the project is damaged ({exc}). Restore it, or slice again")
