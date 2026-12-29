"""Push on a printed part, or heat it, at places someone pointed at. Works from the STL alone.

`solve` has Netgen fill the part with small pieces (this same file, started in a Python that has Netgen), CalculiX work it
out, and core/strength.py judge the layers. Both programs come with text-to-cad and are only ever used where they already are.
Everything is linear, so one answer serves every weight and every temperature.
"""
import contextlib
import json
import math
import os
import shutil
import signal
import struct
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

NEWTON = 100  # the push that is worked out; the page scales it
STIFF, SQUEEZE = 2160, .35  # PLA, as in skills/strength
CONDUCTS, AIR = .21e-3, 6e-6  # W/mmK and W/mm2K. Good conduction and the stillest air: the heat gets as far as it can (knowledge/heat.md)
FINGER = 5  # mm: the push is spread over a spot this far around the place pointed at
SIDES = ((0, 1, 2), (0, 3, 1), (1, 3, 2), (2, 3, 0))  # CalculiX's faces of a tetrahedron
EDGES = ((0, 1), (1, 2), (2, 0), (0, 3), (1, 3), (2, 3))  # where its nodes 5 to 10 lie
PIECES = 60_000  # more would take minutes and hundreds of megabytes

running = {}  # what is calculating now, and its folder


def tools():
    """How to start Netgen's Python and CalculiX: from Studio, or from what text-to-cad fetched for itself. Nothing is ever downloaded."""
    places = [Path("/Applications/Studio.app/Contents/Resources/studio/python"),
              *sorted(p for home in (".cache/cad/base", ".printos/cad/cache/base") for p in (Path.home() / home).glob("*"))]
    with_netgen = [p for p in places if (p / "bin/python3").exists() and list(p.glob("lib/python3*/site-packages/netgen"))]
    with_ccx = [p for p in places if (p / "bin/python3").exists() and (p / "bin/ccx").is_file()]
    if not with_netgen or not with_ccx:
        raise ValueError("This needs the calculation programs that come with Studio or text-to-cad, and they are not on this Mac")
    return [with_netgen[0] / "bin/python3"], [with_ccx[0] / "bin/python3", with_ccx[0] / "bin/ccx"]


def solve(body, held, spot, limits, kind):
    """body: the triangles of one closed thing as it lies on the plate, a flat list of corners. held: which of them stay put, or are hot.
    spot: (triangle, place) of the push, or None to work out heat.
    limits, kind: what the plastic takes along and across the layers, by the cautious and by the kind source."""
    from core import strength
    if not held or not all(type(t) is int and 0 <= t < len(body) // 3 for t in held):
        raise ValueError("Tap where it is held first" if spot else "Tap what gets hot first")
    if spot and spot[0] in set(held):
        raise ValueError("It is held right where you push, so nothing would move. Push somewhere else")
    netgen, ccx = tools()
    with TemporaryDirectory() as scratch:
        folder = Path(scratch)
        (folder / "body.stl").write_bytes(facing(body))
        (folder / "job.json").write_text(json.dumps(dict(held=sorted(set(held)), spot=spot)))
        code, text = run([*netgen, "-P", "-B", Path(__file__).resolve(), folder], folder, 150)
        if code or not (folder / "ccx.inp").is_file():
            said = (folder / "said").read_text() if (folder / "said").is_file() else ""
            raise ValueError(said or "This shape could not be prepared for the calculation. Its model may have gaps, or be very fine")
        code, text = run([*ccx, "-i", "ccx"], folder, 300)
        if code or not (folder / "ccx.dat").is_file():
            raise ValueError("The calculation did not finish: " + text.strip()[-300:])
        if not spot:
            return heat(folder)
        ways = {}
        for way, sign in (("push", 1), ("pull", -1)):
            (_, times, where, *_), = strength.compare(folder, [(0, 0, 0)], limits, sign)[0]
            most = strength.compare(folder, [(0, 0, 0)], kind, sign)[0][0][1]
            ways[way] = strength.picture(folder, (0, 0, 0), limits, sign) | dict(holds=times, most=most, where=where)
            close, kind_of, spot_there = beside(folder, limits, sign)
            if close < times:
                ways[way] |= dict(holds=close, where=f"{kind_of}, right beside where it is held", weakest=spot_there)
        job, moved = json.loads((folder / "job.json").read_text()), strength.bends(folder / "ccx.dat")
        there = [sum(moved[n][i] for n in job["pushed"]) / len(job["pushed"]) for i in range(3)]
        shared = {k: ways["push"][k] for k in ("points", "bends", "faces")}
        return dict(kind="push", newton=NEWTON, moves=math.hypot(*there), **shared,
                    ways={way: {k: v for k, v in found.items() if k not in shared} for way, found in ways.items()})


def beside(folder, limits, sign):
    """How much the plastic right beside the held places takes, and where: a short tab breaks there and nowhere else.
    The very corner has a peak that is not real, and grows with finer pieces. The middle of each piece's four points agrees with bars worked out by hand."""
    from core import strength
    nodes, elements, held = strength.deck(folder / "ccx.inp")
    skipped, found = strength.left_out(nodes, elements, held), {}
    for e, s in strength.stresses(folder / "ccx.dat", sign):
        if e in skipped:
            found.setdefault(e, []).append(s)
    holds, worst, where = math.inf, None, ""
    for e, all_four in found.items():
        s = [sum(v) / len(v) for v in zip(*all_four)]
        for limit, stress, name in ((limits[0], strength.along(s), "in the plastic"), (limits[1], strength.across(s, (0, 0, 1)), "between layers")):
            if stress and limit / stress < holds:
                holds, worst, where = limit / stress, e, name
    moved = strength.bends(folder / "ccx.dat")
    place, drift = ([round(sum(of[n][i] for n in elements[worst]) / 4, 5) for i in range(3)] if worst else None for of in (nodes, moved))
    return holds, where, dict(place=place, bends=drift)


def run(command, folder, seconds):
    """In a group of its own: CalculiX is started by a script, and would run on if only that were stopped."""
    with subprocess.Popen(command, cwd=folder, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", start_new_session=True) as process:
        running[process] = folder
        try:
            text = process.communicate(timeout=seconds)[0]
            return process.returncode, text
        except BaseException as exc:
            os.killpg(process.pid, signal.SIGKILL)
            if isinstance(exc, subprocess.TimeoutExpired):
                raise ValueError("This shape takes too long to calculate. A simpler model of it would work") from None
            raise
        finally:
            del running[process]


def stop():
    """For when the app ends in the middle: nothing would clear up after it."""
    for process, folder in list(running.items()):
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(process.pid, signal.SIGKILL)
        shutil.rmtree(folder, ignore_errors=True)


def facing(points):
    """An STL that says which way each triangle looks. Netgen believes that and does not work it out."""
    said = [bytes(80), struct.pack("<I", len(points) // 3)]
    for i in range(0, len(points), 3):
        a, b, c = points[i:i + 3]
        u, v = [q - p for p, q in zip(a, b)], [q - p for p, q in zip(a, c)]
        n = [u[k - 2] * v[k - 1] - u[k - 1] * v[k - 2] for k in range(3)]
        size = math.hypot(*n) or 1
        said.append(struct.pack("<12fH", *(x / size for x in n), *a, *b, *c, 0))
    return b"".join(said)


def heat(folder):
    """How much of the difference between the hot thing and the air reaches each place: 1 where it touches, 0 far away."""
    from core import strength
    nodes, elements, _ = strength.deck(folder / "ccx.inp")
    warm, reading = {}, False
    for line in (folder / "ccx.dat").read_text().splitlines():
        if "temperatures" in line:
            reading = True
        elif reading and line.strip():
            n, value = line.split()
            warm[int(n)] = float(value)
    if set(nodes) - set(warm) or not all(map(math.isfinite, warm.values())):
        raise ValueError("The calculation's answer is incomplete")
    faces, used = strength.skin(nodes, elements)
    return dict(kind="heat", points=[[round(v, 3) for v in nodes[n]] for n in used], faces=faces, warm=[round(min(1, max(0, warm[n])), 4) for n in used])


# ---- From here on it runs in the Python that has Netgen, started by solve ----

def near_any(places, corners, reach):
    """Which places lie within reach of any of the triangles."""
    import numpy as np
    found = np.zeros(len(places), bool)
    for a, b, c in corners:
        left = np.flatnonzero(~found & np.all((places > np.minimum(np.minimum(a, b), c) - reach) & (places < np.maximum(np.maximum(a, b), c) + reach), 1))
        if not len(left):
            continue
        p, best = places[left], np.full(len(left), np.inf)
        for u, v in ((a, b), (b, c), (c, a)):
            along = np.clip((p - u) @ (v - u) / max((v - u) @ (v - u), 1e-18), 0, 1)
            best = np.minimum(best, np.linalg.norm(p - u - along[:, None] * (v - u), axis=1))
        n = np.cross(b - a, c - a)
        if size := np.linalg.norm(n):
            n = n / size
            inside = np.all([np.cross(v - u, p - u) @ n >= 0 for u, v in ((a, b), (b, c), (c, a))], axis=0)
            best = np.where(inside, np.abs((p - a) @ n), best)
        found[left[best < reach]] = True
    return found


def prepare(folder):
    import netgen.meshing as meshing
    import numpy as np
    from netgen.stl import STLGeometry
    meshing.SetMessageImportance(0)
    job, data = json.loads((folder / "job.json").read_text()), (folder / "body.stl").read_bytes()
    corners = np.frombuffer(data[84:], np.dtype([("n", "<f4", 3), ("p", "<f4", (3, 3)), ("x", "<u2")]))["p"].astype(float)
    size, spot = np.linalg.norm(corners.max((0, 1)) - corners.min((0, 1))), job["spot"]
    fine = max(size / 40, .8)
    for step in (1, 1.6, 2.6, 4):
        wanted = meshing.MeshingParameters(maxh=fine * step)
        if spot:
            wanted.RestrictH(*spot[1], h=min(2, fine * step))
        mesh = STLGeometry(str(folder / "body.stl")).GenerateMesh(mp=wanted)
        if 0 < len(mesh.Elements3D()) <= PIECES:
            break
    else:
        raise ValueError("This shape is too fine to calculate. A simpler model of it would work")
    mesh.SecondOrder()
    nodes = np.array(mesh.Coordinates())
    raw = np.array(mesh.Elements3D().NumPy()["nodes"])[:, :10].astype(int) - 1
    if raw.min() < 0:
        raise ValueError("This shape could not be prepared for the calculation")
    # Middle nodes go halfway: laid on a round side, they can turn a thin piece inside out. An STL is made of flats anyway.
    for k, (i, j) in enumerate(((0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3))):
        nodes[raw[:, 4 + k]] = (nodes[raw[:, i]] + nodes[raw[:, j]]) / 2
    # Netgen turns its pieces the other way round, and has its middle nodes on 01 02 03 12 13 23.
    a, b, c, d = (nodes[raw[:, k]] for k in range(4))
    order = np.where((np.einsum("ij,ij->i", np.cross(b - a, c - a), d - a) < 0)[:, None], [0, 2, 1, 3], [0, 1, 2, 3])
    slot = np.zeros((4, 4), int)
    for k, (i, j) in enumerate(((0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3))):
        slot[i, j] = slot[j, i] = 4 + k
    pieces = np.column_stack([np.take_along_axis(raw, order, 1)] + [raw[np.arange(len(raw)), slot[order[:, i], order[:, j]]] for i, j in EDGES])
    # The outside: sides that only one piece has.
    middle = {frozenset(e): 4 + k for k, e in enumerate(EDGES)}
    sides = np.concatenate([pieces[:, list(s)] for s in SIDES])
    mids = np.concatenate([pieces[:, [middle[frozenset((s[i], s[i - 2]))] for i in range(3)]] for s in SIDES])
    owner, which = np.tile(np.arange(len(pieces)), 4), np.repeat(np.arange(4), len(pieces))
    _, first, count = np.unique(np.sort(sides, 1), axis=0, return_index=True, return_counts=True)
    out = first[count == 1]
    sides, mids, owner, which = sides[out], mids[out], owner[out], which[out]
    p, q, r = (nodes[sides[:, k]] for k in range(3))
    normal, centre = np.cross(q - p, r - p), (p + q + r) / 3
    area = np.linalg.norm(normal, axis=1) / 2
    inner = nodes[pieces[owner]][:, :4].mean(1)
    normal *= (np.sign(np.einsum("ij,ij->i", normal, centre - inner)) / np.maximum(area * 2, 1e-18))[:, None]

    def facing(triangles, least):
        n = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
        n /= np.maximum(np.linalg.norm(n, axis=1), 1e-18)[:, None]
        return (normal @ n.T).max(1) > least
    chosen = corners[job["held"]]
    held = near_any(centre, chosen, .25) & facing(chosen, .8)
    if not held.any():
        raise ValueError("That place is too small to calculate with. Tap a larger side")
    fixed = np.unique(np.concatenate([sides[held], mids[held]]))
    text = ["*NODE, NSET=NALL"] + [f"{n}, {x:.9e}, {y:.9e}, {z:.9e}" for n, (x, y, z) in enumerate(nodes.tolist(), 1)]
    text.append(f"*ELEMENT, TYPE={'C3D10' if spot else 'DC3D10'}, ELSET=PART")
    text += [f"{e}, " + ", ".join(map(str, row)) for e, row in enumerate((pieces + 1).tolist(), 1)]
    text += ["*NSET, NSET=NHELD"] + [f"{n + 1}," for n in fixed.tolist()] + ["*MATERIAL, NAME=PLA"]
    if spot:
        place, here = np.array(spot[1], float), corners[spot[0]]
        straight = np.cross(here[1] - here[0], here[2] - here[0])
        straight /= max(np.linalg.norm(straight), 1e-18)
        away = np.linalg.norm(centre - place, axis=1)
        pushed = (away < FINGER) & facing(here[None], .5) & ~held
        if not pushed.any():
            pushed = away == away[~held].min()
        # An even pressure on a six node triangle rests on its middle nodes alone, a third on each.
        share = np.zeros(len(nodes))
        np.add.at(share, mids[pushed].ravel(), np.repeat(area[pushed] / 3, 3))
        share[fixed] = 0
        if not share.any():
            raise ValueError("It is held right where you push, so nothing would move. Push somewhere else")
        force = -NEWTON * np.outer(share / share.sum(), straight)
        job["pushed"] = (np.flatnonzero(share) + 1).tolist()
        (folder / "job.json").write_text(json.dumps(job))
        text += ["*ELASTIC", f"{STIFF}, {SQUEEZE}", "*SOLID SECTION, ELSET=PART, MATERIAL=PLA", "*STEP", "*STATIC", "*BOUNDARY", "NHELD, 1, 3", "*CLOAD"]
        text += [f"{n + 1}, {k + 1}, {force[n, k]:.9e}" for n, k in np.argwhere(force).tolist()]
        text += ["*NODE PRINT, NSET=NALL", "U", "*EL PRINT, ELSET=PART", "S", "*END STEP", ""]
    else:
        text += ["*CONDUCTIVITY", f"{CONDUCTS}", "*SOLID SECTION, ELSET=PART, MATERIAL=PLA", "*INITIAL CONDITIONS, TYPE=TEMPERATURE", "NALL, 0", "*STEP",
                 "*HEAT TRANSFER, STEADY STATE", "*BOUNDARY", "NHELD, 11, 11, 1", "*FILM"]
        text += [f"{e + 1}, F{s + 1}, 0, {AIR}" for e, s in zip(owner[~held].tolist(), which[~held].tolist())]
        text += ["*NODE PRINT, NSET=NALL", "NT", "*END STEP", ""]
    (folder / "ccx.inp").write_text("\n".join(text))


if __name__ == "__main__":
    place = Path(sys.argv[1])
    try:
        prepare(place)
    except ValueError as exc:
        (place / "said").write_text(str(exc))
        raise SystemExit(1)
