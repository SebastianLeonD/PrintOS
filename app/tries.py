"""Push on it, or heat it: what the owner points at on the plate, worked out by core/push.py. Kept in the app's own data."""
import gzip
import hashlib
import json
import math
import re
import struct
import threading
from pathlib import Path

from app import parts
from core import __main__ as printos
from core import push, slicer, stl, strength

SHEET = (31, 28)  # MPa, the maker's own figures; strength.PLA halves the second, because other sources find far less
PLA_WEIGHS = 1.24e-3  # g/mm3
SKIN = .9  # the fixed piece size finds up to a tenth less stress at the skin than there is: tried on a bar worked out by hand
CODE = hashlib.sha256(Path(push.__file__).read_bytes() + Path(strength.__file__).read_bytes() + Path(__file__).read_bytes()).hexdigest()
busy = threading.Lock()  # one at a time: each takes a whole core and some hundred megabytes


def can(name):
    """Whether this part can be tried here: plain PLA, and the programs are there."""
    try:
        push.tools()
        return is_pla(parts.folder_of(name))
    except (ValueError, OSError, KeyError, TypeError, AttributeError):
        return False


def is_pla(project):
    return slicer.preset("filament", printos.profile(printos.load(project))["filament"]).get("filament_type") == ["PLA"]


def corners(name, run, index):
    """The triangles in the order in which the page has them, so that it can point at one by its number."""
    data = parts.model(name, run, index)
    return [p for t in struct.iter_unpack("<12fH", data[84:]) for p in (t[3:6], t[6:9], t[9:12])]


def filled(name, run):
    """How much of the part is plastic, from its real slice. 1 where that is not known would be too kind, so then it is refused."""
    folder = parts.PROJECTS / name / "runs" / run
    facts, count = printos.record(folder).get("facts") or {}, len(parts.chosen(parts.PROJECTS / name, folder)["models"])
    whole = sum(stl.volume(b) for n in range(count) for b in stl.bodies(corners(name, run, n))) * PLA_WEIGHS
    if not facts.get("grams") or whole <= 0:
        raise ValueError("This version was never sliced, so it is not known how full it is printed. Slice it first")
    return min(1, max(.05, (facts["grams"] - (facts.get("support_grams") or 0)) / whole))


def one_body(points, triangles):
    """The separate thing these triangles belong to, and their numbers in it."""
    place = {id(points[3 * t]): t for t in triangles}
    for body in stl.bodies(points):
        found = {place[id(body[i])]: i // 3 for i in range(0, len(body), 3) if id(body[i]) in place}
        if found:
            if len(found) < len(place):
                raise ValueError("Those places are on separate pieces. Tap places on one and the same piece")
            return body, [found[t] for t in triangles]
    raise ValueError("That piece is not closed, so it can't be calculated")


def path_of(key):
    if not isinstance(key, str) or not re.fullmatch(r"[0-9a-f]{64}", key):
        raise ValueError("That is not there any more")
    return parts.DATA / "tries" / f"{key}.gz"


def work_out(name, body):
    """held: numbers of triangles. spot: [number, [x, y, z]], or nothing for heat."""
    project, run, n, held, spot = parts.folder_of(name), body.get("run"), body.get("n"), body.get("held"), body.get("spot")
    if not is_pla(project):
        raise ValueError("Only PLA is built in, and this part prints in something else")
    if run not in [f.name for f in printos.runs(project)] or type(n) is not int or not 0 <= n < len(parts.chosen(project, project / "runs" / run)["models"]):
        raise ValueError("That is not there any more. Look at the part again")
    points = corners(name, run, n)
    number = lambda t: type(t) is int and 0 <= t < len(points) // 3
    if not isinstance(held, list) or not held or not all(map(number, held)):
        raise ValueError("Tap a place first")
    held = sorted(set(held))
    if spot is not None and not (isinstance(spot, list) and len(spot) == 2 and number(spot[0]) and isinstance(spot[1], list) and len(spot[1]) == 3
                                 and all(type(v) in (int, float) and math.isfinite(v) for v in spot[1])):
        raise ValueError("Tap where it is pushed")
    full = filled(name, run) if spot else 1
    key = hashlib.sha256(json.dumps([hashlib.sha256(parts.model(name, run, n)).hexdigest(), held, spot, full, CODE]).encode()).hexdigest()
    path = path_of(key)
    if not path.is_file():
        thing, mine = one_body(points, held + ([spot[0]] if spot else []))
        if not busy.acquire(timeout=60):
            raise ValueError("Another calculation is still running. Try again in a moment")
        try:
            found = push.solve(thing, mine[:len(held)], [mine[-1], spot[1]] if spot else None, strength.PLA, SHEET)
        finally:
            busy.release()
        found |= dict(id=key, name=name, run=run, full=round(full, 2), held=len(held), spot=spot and spot[1])
        for way in found.get("ways", {}).values():
            way["breaks"] = round(push.NEWTON * way["holds"] * SKIN * full, 2)  # newton. As if it were as thin all through as it is on average: cautious
            way["most"] = round(push.NEWTON * way["most"], 2)  # solid, and layers as strong as the maker says
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with gzip.open(path, "wt") as f:
            json.dump(found, f)
        for old in sorted(path.parent.glob("*.gz"), key=lambda p: p.stat().st_mtime)[:-40]:
            old.unlink(missing_ok=True)
    return path.read_bytes()


def keep(name, key, way):
    """Write one answer with the part, in words worked out here and not by the page."""
    path = path_of(key)
    if not path.is_file():
        raise ValueError("That is not there any more. Work it out again")
    with gzip.open(path, "rt") as f:
        found = json.load(f)
    if found["name"] != name or way not in (found.get("ways") or {}):
        raise ValueError("That belongs to another part")
    force, most, place = found["ways"][way]["breaks"], found["ways"][way]["most"], ", ".join(f"{v:.0f}" for v in found["spot"])
    parts.write(name, "strength", f"Tried in the app: {'pushed' if way == 'push' else 'pulled'} at ({place}) as it lies on the plate. It gives way between "
                f"{force / 4.448:.1f} and {most / 4.448:.1f} lb ({force:.0f} and {most:.0f} N), {found['ways'][way]['where']}. Keep to a third of the lower one. An estimate for {found['full']:.0%} plastic", found["run"])
