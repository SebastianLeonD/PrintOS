"""Changing a design by hand: its named numbers, and going back to an earlier version. Nothing is written before a copy is kept."""
import ast
import functools
import hashlib
import json
import math
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile

from app import parts
from core import __main__ as printos

NUMBER = re.compile(r"[+-]?\d{1,5}(\.\d{1,4})?")
NOT_A_SIZE = re.compile(r"COLOU?R|SEED|VERSION|DEBUG")
CHANGED = "This design changed meanwhile, so nothing was written. Press Leave it, and look again"


# ---- the numbers in a script, read without running it
def constants(tree):
    """Yield (name, place in a list or None, the number, its statement) for numbers bound once at the top level."""
    bound, inner = [], [tree]
    while inner:
        node = inner.pop()
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.Name) and not isinstance(child.ctx, ast.Load):
                bound.append(child.id)
            if not isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
                inner.append(child)
    bound += [name for node in ast.walk(tree) if isinstance(node, ast.Global) for name in node.names * 2]
    for line in tree.body:
        if isinstance(line, ast.Assign) and len(line.targets) == 1:
            target, value = line.targets[0], line.value
        elif isinstance(line, ast.AnnAssign) and line.value:
            target, value = line.target, line.value
        else:
            continue
        pairs = [(target, value)]
        if isinstance(target, (ast.Tuple, ast.List)) and isinstance(value, (ast.Tuple, ast.List)) and len(target.elts) == len(value.elts):
            pairs = list(zip(target.elts, value.elts))
        for name, value in pairs:
            if not isinstance(name, ast.Name) or bound.count(name.id) != 1 or name.id.startswith("_") or NOT_A_SIZE.search(name.id.upper()):
                continue
            many = isinstance(value, (ast.Tuple, ast.List))
            for i, one in enumerate(value.elts if many else [value]):
                bare = one.operand if isinstance(one, ast.UnaryOp) and isinstance(one.op, (ast.USub, ast.UAdd)) else one
                if isinstance(bare, ast.Constant) and type(bare.value) in (int, float) and math.isfinite(bare.value):
                    yield name.id, i if many else None, one, line


def words(name):
    return name.replace("_", " ").strip().lower().capitalize()


def remark(line, name, rows):
    """What the comment behind a line says about one name in it. It is split only where it clearly names each in turn."""
    said = re.match(rb"\s*#\s*(.*)", rows[line.end_lineno - 1][line.end_col_offset:].rstrip())
    said = said[1].decode() if said else ""
    target = line.targets[0] if isinstance(line, ast.Assign) else line.target
    if isinstance(target, (ast.Tuple, ast.List)):
        each = re.split(r",\s*", re.sub(r"^[^:,]*:\s*", "", said))
        if len(each) == len(target.elts) > 2 and not any(re.search(r";|^\d|^$", s) for s in each):
            return each[[getattr(t, "id", None) for t in target.elts].index(name)], True
        return said, False
    return said, True


def scripts(project, config):
    """The design scripts that the build runs, with those of the same folder that they import."""
    inputs, found = project / "inputs", {}
    waiting = [w for w in config["build"] if w.endswith(".py")]
    while waiting:
        name = waiting.pop(0)
        path = inputs / name
        if name in found or Path(name).name != name or path.is_symlink() or not path.is_file():
            continue
        try:
            text = path.read_bytes()
            text.decode("utf8")
            if text.startswith(b"\xef\xbb\xbf"):  # shifts the columns of the first line
                continue
            found[name] = text, ast.parse(text)
        except (SyntaxError, ValueError, RecursionError):
            continue
        for node in ast.walk(found[name][1]):
            waiting += [f"{a.name}.py" for a in node.names] if isinstance(node, ast.Import) else [f"{node.module}.py"] if isinstance(node, ast.ImportFrom) else []
    return found


def fields(project, config):
    found = scripts(project, config)
    nodes = [n for _, tree in found.values() for n in ast.walk(tree)]
    used = {n.id for n in nodes if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)} | {n.attr for n in nodes if isinstance(n, ast.Attribute)}
    counts = {a.id for n in nodes if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "range" for x in n.args for a in ast.walk(x) if isinstance(a, ast.Name)}
    out = []
    for script, (text, tree) in found.items():
        rows = text.splitlines(keepends=True)
        for name, i, node, line in constants(tree):
            if name not in used:
                continue
            hint, own = remark(line, name, rows)
            value = ast.literal_eval(node)
            label = words(hint) if own and hint and len(name) < 3 else words(name)
            label += f" {i + 1}" if i is not None else ""
            whole = name in counts and type(value) is int
            turn = own and re.search(r"(?<!any )\bangle\b|\bdegrees?\b", re.split("[:;,]", hint)[0]) or re.search(r"ANGLE|DEGREE", name)
            unit = "" if whole or re.search(r"SCALE|RATIO|FACTOR", name) else "°" if turn else "mm"
            told = re.findall(r"[a-z]{3,}", name.lower())
            asked = [dict(i=n, what=s["what"], mm=s["mm"], near=any(re.search(rf"\b{t}", s["what"].lower()) for t in told))
                     for n, s in enumerate(config.get("sizes", [])) if unit == "mm" and abs(s["mm"] - abs(value)) < 1e-6]
            out.append(dict(id=f"{script}:{name}" + (f":{i}" if i is not None else ""), label=label, hint="" if hint.lower() == label.lower() else hint,
                            unit=unit, value=value, whole=whole, asked=asked, rank=max([1 + a["near"] for a in asked], default=0)))
    out.sort(key=lambda f: -f["rank"])
    first = sum(f["rank"] > 0 for f in out)
    for n, f in enumerate(out):
        f["first"] = n < min(6, first or 6)
        del f["rank"]
    return out


def wanted(field, said):
    """The number the owner typed, or a sentence that helps."""
    text, old, name = str(said).strip().replace(",", ".").replace("−", "-"), field["value"], field["label"]
    if not NUMBER.fullmatch(text):
        raise ValueError(f"{name}: type a plain number, such as {abs(old) or 2:g}")
    new = float(text)
    if not old and new < 0:
        raise ValueError(f"{name}: it is 0 now, and below zero can't be written here. Ask for it in the chat")
    if old and new * old <= 0:
        raise ValueError(f"{name}: this must stay {'above' if old > 0 else 'below'} zero. It is {old:g} now")
    if field["whole"] and not new.is_integer():
        raise ValueError(f"{name}: this counts something, so it must be a whole number")
    if abs(new) >= (abs(old) * 10 or 100):
        raise ValueError(f"{name}: {new:g} is ten times what it is now ({old:g}) or more. If you mean it, go there in steps or ask in the chat")
    return int(new) if type(old) is int and new.is_integer() else new


def rewritten(text, changes):
    """The script with only these number tokens replaced. Proven by reading it again: all else must be the same program."""
    tree, places = ast.parse(text), []
    rows = text.splitlines(keepends=True)
    for name, i, node, _ in constants(tree):
        if (name, i) not in changes:
            continue
        bare = node.operand if isinstance(node, ast.UnaryOp) else node
        start = sum(map(len, rows[:bare.lineno - 1])) + bare.col_offset
        end = sum(map(len, rows[:bare.end_lineno - 1])) + bare.end_col_offset
        if ast.literal_eval(text[start:end].decode()) != bare.value:
            raise ValueError("That number could not be found exactly in the design, so nothing was written")
        bare.value = abs(changes[name, i])
        # 0.0001 would come out as 1e-04
        places.append((start, end, (f"{bare.value:.4f}".rstrip("0") + "0" * bare.value.is_integer() if type(bare.value) is float else str(bare.value)).encode()))
    if len(places) != len(changes):
        raise ValueError(CHANGED)
    for start, end, new in sorted(places, reverse=True):
        text = text[:start] + new + text[end:]
    if ast.dump(ast.parse(text)) != ast.dump(tree):
        raise ValueError("The design would have changed in more than that number, so nothing was written")
    return text


# ---- writing, with everything kept first
def inside(project):
    """The input files, refusing links: a copy of one would not hold what it leads to."""
    inputs = project / "inputs"
    for path in (project, project / "project.json", inputs, project / "replaced", *inputs.rglob("*")):
        if path.is_symlink():
            raise ValueError(f"{path.name} is a link to somewhere else, so the app does not change this design. Ask in the chat")
    return [str(f.relative_to(inputs)) for f in sorted(inputs.rglob("*")) if f.is_file() and not printos.junk(f.relative_to(inputs))]


def state(project):
    """What the design is now, in one word: changes with any file or choice."""
    files = {n: printos.digest(project / "inputs" / n) for n in inside(project)}
    return hashlib.sha256(json.dumps([files, printos.digest(project / "project.json")]).encode()).hexdigest()


def place(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, prefix=".", delete=False) as f:
        f.write(data)
    try:
        if path.exists():
            shutil.copymode(path, f.name)
        else:
            Path(f.name).chmod(0o644)
        Path(f.name).replace(path)
    finally:
        Path(f.name).unlink(missing_ok=True)


def change(project, seen, files, config, why, undo=True):
    """Make the inputs exactly `files` and project.json `config`, after keeping what is there in replaced/."""
    with printos.alone(project):
        old = {n: (project / "inputs" / n).read_bytes() for n in inside(project)}
        choices = (project / "project.json").read_bytes()
        if state(project) != seen:
            raise ValueError(CHANGED)
        kept = project / "replaced" / f"{datetime.now():%Y%m%d-%H%M%S-%f} inputs"
        for name, data in old.items():
            place(kept / "inputs" / name, data)
        place(kept / "project.json", choices)
        if state(project) != seen:  # the copy took time, and an editor knows nothing of our lock
            shutil.rmtree(kept)
            raise ValueError(CHANGED)
        mark = kept / "started.json"  # for mend(), should the app end before all is written
        printos.save(mark, dict(files={n: hashlib.sha256(d).hexdigest() for n, d in files.items()}, config=config))
        try:
            put(project, old, files)
            if config != json.loads(choices):
                printos.save(project / "project.json", config)
            printos.load(project)
            printos.save(kept / "why.json", dict(why=why, after=state(project), undo=undo))
        except BaseException:
            put(project, files, old)
            place(project / "project.json", choices)
            mark.unlink()
            raise
        mark.unlink()


def mend(name):
    """After a crash halfway through a change: put the design back as it was, unless someone worked on it since."""
    project = parts.folder_of(name)
    try:
        for mark in sorted(project.glob("replaced/* inputs/started.json")):
            with printos.alone(project):
                half, copy = printos.read(mark), mark.parent
                if (copy / "why.json").exists():  # all was written
                    mark.unlink()
                    continue
                old = {str(f.relative_to(copy / "inputs")): f.read_bytes() for f in (copy / "inputs").rglob("*") if f.is_file()}
                now = {n: (project / "inputs" / n).read_bytes() for n in inside(project)}
                sha = lambda of, n: hashlib.sha256(of[n]).hexdigest() if n in of else None
                ours = printos.read(project / "project.json") in (half["config"], printos.read(copy / "project.json")) and all(
                    sha(now, n) in (sha(old, n), half["files"].get(n)) for n in {*old, *now, *half["files"]})
                if ours:
                    put(project, now, old)
                    place(project / "project.json", (copy / "project.json").read_bytes())
                mark.unlink()
            parts.write(name, "note", "A change by hand was cut off halfway. " + ("The design was put back as it was" if ours else f"It was changed again since, so look at it. What it was is in replaced/{copy.name}"))
    except Exception as exc:  # one odd part must not keep the app from opening
        print(f"{name}: {exc}", file=sys.stderr)


def put(project, old, files):
    for name in old.keys() - files.keys():
        (project / "inputs" / name).unlink(missing_ok=True)
    for name, data in files.items():
        path = project / "inputs" / name
        if not path.is_file() or path.read_bytes() != data:
            place(path, data)


# ---- earlier versions
@functools.lru_cache(4096)
def known(path, _changed, _size):
    return printos.digest(path)


def whole(folder):
    """The input files of a version, if its record names them and each is still exactly what it was. A build may write over one."""
    files = (printos.record(folder).get("inputs") or {}).get("files") or {}
    source = folder / "source"
    for name, was in files.items():
        path = source / name
        if Path(name).is_absolute() or ".." in Path(name).parts or not path.is_file() or not path.resolve().is_relative_to(source.resolve()):
            return None
        if known(path, path.stat().st_mtime_ns, path.stat().st_size) != was:
            return None
    return files or None


def older(project, config):
    """The versions one can go back to: finished, complete, and not what the design is already."""
    now = {n: printos.digest(project / "inputs" / n) for n in inside(project)}
    choices = {k: v for k, v in config.items() if k != "request"}
    return [f.name for f in printos.runs(project)[:-1] if printos.record(f)["state"] == "done" and (files := whole(f))
            and (files, printos.record(f)["inputs"]["choices"]) != (now, choices)]


def kept(project, seen):
    """The copy from just before the last change by hand, if nothing changed since."""
    for path in sorted(project.glob("replaced/* inputs/why.json"), reverse=True):
        was = printos.read(path)
        if was["undo"] and was["after"] == seen:
            return path.parent, was["why"]
    return None


def differing(project, config):
    """What the last version measured where that differs from what was asked: [(which size, new mm)]. None if anything else is wrong."""
    run = printos.record(printos.runs(project)[-1]) if printos.runs(project) else {}
    lines = "\n".join(run.get("problems") or []).split("\n")
    if run.get("state") != "failed" or not lines[0].startswith("The model is not the size"):
        return []
    found = []
    for line in lines[1:]:
        m = parts.ASKED.fullmatch(line)
        fits = [i for i, s in enumerate(config.get("sizes", [])) if m and s["what"] == m[1] and s["mm"] == float(m[2])]
        if not m or len(fits) != 1 or "Expected" in m[4] or "Say what" in m[4] or float(m[3]) <= 0:
            return []
        found.append((fits[0], float(m[3])))
    return found


def show(name):
    """What the page needs for this part, or nothing where it can't be changed by hand."""
    try:
        project = parts.folder_of(name)
        config, seen = printos.load(project), state(project)
        back = kept(project, seen)
        folder, stale, problems = printos.status(project, config)
        undo = back and (stale or problems) and dict(why=back[1], sizes=[dict(what=config["sizes"][i]["what"], asked=config["sizes"][i]["mm"], got=mm)
                                                                         for i, mm in differing(project, config)])
        return dict(hand=dict(seen=seen, fields=fields(project, config), back=older(project, config), undo=undo or None))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return {}


def ready(name, body):
    """Work out one change asked for by the page. Returns why, and what then writes it."""
    project = parts.folder_of(name)
    config, seen = printos.load(project), state(project)
    if body.get("seen") != seen:
        raise ValueError(CHANGED)
    raw, inputs, do, undo = printos.read(project / "project.json"), project / "inputs", body.get("do"), True
    files = {n: (inputs / n).read_bytes() for n in inside(project)}
    if do == "sizes":
        listed, typed, asked = {f["id"]: f for f in fields(project, config)}, body.get("sizes"), body.get("asked", [])
        if not isinstance(typed, dict) or not set(typed) <= set(listed) or not isinstance(asked, list):
            raise ValueError(CHANGED)
        new = {i: wanted(listed[i], v) for i, v in typed.items()}
        new = {i: v for i, v in new.items() if v != listed[i]["value"]}
        if not new:
            raise ValueError("No size was changed")
        for script in {i.split(":")[0] for i in new}:
            spots = {(p[1], int(p[2]) if len(p) > 2 else None): v for i, v in new.items() for p in [i.split(":")] if p[0] == script}
            files[script] = rewritten(files[script], spots)
        ties = {(i, a["i"]): abs(v) for i, v in new.items() for a in listed[i]["asked"]}
        agreed = {}
        for pair in asked:
            if not isinstance(pair, list) or tuple(map(str, pair)) not in {(a, str(b)) for a, b in ties}:
                raise ValueError(CHANGED)
            mm = ties[tuple(pair)]
            if agreed.setdefault(pair[1], mm) != mm:
                raise ValueError(f"Two of your sizes would both change what you asked for “{raw['sizes'][pair[1]]['what']}”. Tick it at one of them only")
            raw["sizes"][pair[1]]["mm"] = mm
        why = ", ".join(f"{listed[i]['label']} {listed[i]['value']:g} to {v:g}" for i, v in new.items())
    elif do == "asked":
        found = differing(project, config)
        if not found or not kept(project, seen):
            raise ValueError("There is no size to agree to any more")
        why = "Asked for now: " + ", ".join(f"{raw['sizes'][i]['what']} {mm:g} mm" for i, mm in found)
        for i, mm in found:
            raw["sizes"][i]["mm"] = mm
    elif do == "version":
        if body.get("run") not in older(project, config):
            raise ValueError("That version can't be brought back")
        folder = project / "runs" / body["run"]
        was = printos.record(folder)["inputs"]
        files = {n: (folder / "source" / n).read_bytes() for n in was["files"]}
        raw, why = dict(request=raw["request"]) | was["choices"], f"Back to version {int(body['run'][4:])}"
    elif do == "undo":
        found = kept(project, seen)
        if not found:
            raise ValueError("There is nothing to put back")
        files = {str(f.relative_to(found[0] / "inputs")): f.read_bytes() for f in (found[0] / "inputs").rglob("*") if f.is_file()}
        raw, why, undo = printos.read(found[0] / "project.json"), f"Taken back: {found[1]}", False
    else:
        raise LookupError
    return why, lambda: change(project, seen, files, raw, why, undo)


def make(name, body, chat, done):
    """Change the design, then slice it. Held against the chat of this part, which writes the same files."""
    with chat.lock:
        if chat.busy:
            raise ValueError("Claude is working on this part. Wait until it answers, or press Stop")
        if (parts.jobs.get(name) or {}).get("busy"):
            raise ValueError("This part is being sliced. Wait until that is done")
        why, write = ready(name, body)
        parts.slice_again(name, why, done, write)
