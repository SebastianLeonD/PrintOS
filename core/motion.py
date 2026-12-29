"""Do moving parts hit or come too close anywhere in a movement? Joints and distances come from text-to-cad.

`python3 -m core motion` calls `test`, which has `cad run` start this same file for the measuring. Every point of a part
moves at a known top speed, so two checked positions say how small the gap can be between them. Where that is not
enough, the middle is measured too. So a contact between two positions cannot slip through.
"""
import heapq
import json
import math
import runpy
import shutil
import subprocess
import sys
import time
from itertools import chain
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

if __package__:
    from core import stl
else:  # text-to-cad's Python runs this file by itself. Not a plain import: a design script may have its own stl or core
    stl = SimpleNamespace(**runpy.run_path(str(Path(__file__).with_name("stl.py"))))

SLACK = 0.02  # mm: how far below the answer a gap may still fall between two checked positions
TOUCH = 1e-6  # mm: the kernel's zero
SAME = 0.005  # mm: how far a corner of the printed mesh may lie from the drawn surface
COARSE = 0.2  # mm: how far the flats of the printed mesh may cut inside or outside a drawn curve
PATIENCE = 60  # seconds to look for one drawn part among the printed ones


def sweep(gap, start, stop, speed, limit):
    """Measure gap(value) until nothing between the checked values can be SLACK under the smallest found, or under limit.

    `speed` is the most the gap can change per unit. Returns ({value: gap}, the lowest the gap can be anywhere).
    """
    seen, waiting = {}, []

    def measure(value):
        if value not in seen:
            seen[value] = gap(value)
            if not 0 <= seen[value] < math.inf:
                raise ValueError(f"The gap at {value:g} came out as {seen[value]}")
        return seen[value]

    def between(a, b):
        one, two, most = measure(a), measure(b), speed * (b - a)
        if abs(one - two) > most + 1e-3:
            raise ValueError(f"The gap jumps from {one:.3f} to {two:.3f} mm between {a:g} and {b:g}, faster than the parts move")
        heapq.heappush(waiting, (max(0, (one + two - most) / 2), a, b))
    marks = [start + (stop - start) * i / 24 for i in range(24)] + [stop]
    for a, b in zip(marks, marks[1:]):
        between(a, b)
    while waiting[0][0] < min(limit, *seen.values()) - SLACK:
        _, a, b = heapq.heappop(waiting)
        between(a, (a + b) / 2)
        between((a + b) / 2, b)
    lowest = waiting[0][0]
    # Find where trouble starts and ends more closely than the checked positions do.
    for level in (TOUCH, limit - 1e-4):
        values = sorted(seen)
        for a, b in zip(values, values[1:]):
            while b - a > (stop - start) / 2000 and (seen[a] < level) != (measure(b) < level):
                middle = (a + b) / 2
                a, b = (middle, b) if (measure(middle) < level) == (seen[a] < level) else (a, middle)
    return seen, lowest


def spans(seen, level):
    """The stretches of neighbouring checked values whose gap is under level."""
    found, inside = [], False
    for value in sorted(seen):
        if seen[value] < level:
            found[-1:] = [[found[-1][0], value]] if inside else [*found[-1:], [value, value]]
        inside = seen[value] < level
    return found


def compared(match, model, files):
    """What is wrong with the shapes, if anything. match: {drawn part: how far its mesh cuts corners, None if it is not
    printed, or words for why that could not be settled}."""
    if not match:
        raise ValueError(f"{model} has no solid part to compare with {files}")
    strange = [part for part, found in match.items() if found is None]
    unsure = [f"{part} ({found})" for part, found in match.items() if isinstance(found, str)]
    said = []
    if strange:
        said.append(f"Nothing in {files} has the shape of {', '.join(strange)}. Build {model} from the very same parts as the STL. "
                    "A bought part is not in the STL, so this check cannot vouch for it")
    if unsure:
        said.append(f"It could not be settled whether these are printed in this shape: {', '.join(unsure)}")
    return said and f"The movement of {model} was not checked. " + ". ".join(said)


def judge(result, limit):
    """Sentences for each movement, and those that are trouble."""
    lines, trouble = [], []
    if not result["movements"]:
        raise ValueError("The model has no joint to move")
    for move in result["movements"]:
        unit = move["unit"]
        lines.append(f"{move['name']} from {move['start']:g} to {move['stop']:g} {unit}, moving {', '.join(move['moves'])}:")
        if not move["pairs"]:
            raise ValueError(f"{move['name']} moves no part past another, so nothing was checked")
        for pair in sorted(move["pairs"], key=lambda p: p["gap"]):
            place = f"at {pair['at']:.4g} {unit} near ({', '.join(f'{v:.1f}' for v in pair['place'])})"
            where = ", ".join(f"{a:.4g} to {b:.4g}" for a, b in pair["hits"] or pair["close"])
            below = math.floor(pair["lowest"] * 100 + 1e-6) / 100
            if pair["hits"]:
                kind = f"HIT, {pair['shared']:.2f} mm3 inside each other" if pair["shared"] > 0.001 else "TOUCH"
                said = f"{kind} {place}. In contact at least from {where} {unit}"
            elif pair["close"]:
                said = f"TOO CLOSE, {pair['gap']:.2f} mm {place}, perhaps {below:.2f} mm in between. Under {limit:g} mm at least from {where} {unit}"
            else:
                said = f"clear, smallest gap measured {pair['gap']:.2f} mm {place}, nowhere under {below:.2f} mm"
            said = f"{' and '.join(pair['parts'])}: {said}"
            lines.append(f"  {said} ({pair['positions']} positions, at most {pair['step']:.3g} {unit} apart)")
            if pair["hits"] or pair["close"]:
                trouble.append(f"{move['name']}: {said}")
    if result["still"]:
        lines.append(f"No joint moves {', '.join(result['still'])}.")
    return lines, trouble


def test(folder, script, model, limit, models):
    """Check the model as it was in this run. Returns (what to note, whether all is clear)."""
    if not 0 < limit < 100:
        raise ValueError("--gap needs millimetres per side, such as 0.2")
    if not shutil.which("cad"):
        raise ValueError("This needs text-to-cad. With the owner's yes: uv tool install cad==0.11.30, then cad telemetry off")
    source = (folder / "source").resolve()
    file = (source / script).resolve()
    if not file.is_relative_to(source) or not file.is_file() or file.suffix != ".py":
        raise ValueError(f"{file.name} is not a design script in {source}")
    kept, moving = folder / "motion.json", folder / "moving.json"
    for old in (kept, moving):
        old.unlink(missing_ok=True)  # so an old answer can never stand in for a failed check
    with TemporaryDirectory() as scratch:
        printed, out = Path(scratch) / "printed.json", Path(scratch) / "motion.json"  # its own, or two at once read each other's
        printed.write_text(json.dumps([body for name in models for body in stl.bodies(stl.read(source / name))]))
        ran = subprocess.run(["cad", "run", Path(__file__).resolve(), file, model, str(limit), out, printed],
                             cwd=source, capture_output=True, text=True, timeout=1800)
        # Links to the viewer carry its key, which has no place in a report.
        said = "\n".join(line for line in (ran.stdout + ran.stderr).splitlines() if "token=" not in line)
        if ran.returncode or not out.is_file():
            raise ValueError("The movement could not be checked, so nothing is known about it:\n" + said.strip()[-900:])
        result = json.loads(out.read_text())
    drawn = result.pop("drawn", None)  # megabytes, only for whoever wants to see it move
    kept.write_text(json.dumps(result))
    if drawn:
        moving.write_text(json.dumps(dict(limit=limit, drawn=drawn, movements=result["movements"])))
    if wrong := compared(result["match"], model, ", ".join(models)):
        return wrong, False
    lines, trouble = judge(result, limit)
    print("\n".join([*dict.fromkeys(line.strip() for line in said.splitlines() if "warning:" in line), *lines]))
    print("Each joint or coupling was moved alone, the others as built. This is the drawn shape: it knows nothing of force, "
          "friction, flexing or how the print comes out.")
    if trouble:
        return f"{model} does not move freely. " + "; ".join(trouble), False
    least = min(pair["gap"] for move in result["movements"] for pair in move["pairs"])
    off = max(result["match"].values())
    coarse = (f". The STL is coarse: its flats lie up to {off:.2f} mm off the drawn curves, so a printed gap can be smaller than "
              "drawn. Export it finer, with tolerance=0.02") if off > 0.025 else ""
    return (f"{model} moves freely on paper: smallest gap measured {least:.2f} mm, wanted {limit:g} mm, each joint alone, "
            f"every part shaped as in the STL{coarse}"), True


# ---- From here on it runs inside text-to-cad's Python, started by test ----

def screw(before, after, step):
    """The turn and slide per unit that carries one placement to the other: (direction, point on the axis, radians, mm)."""
    import numpy as np
    moved = after @ np.linalg.inv(before)
    turn, shift = moved[:3, :3], moved[:3, 3]
    twist = np.array([turn[2, 1] - turn[1, 2], turn[0, 2] - turn[2, 0], turn[1, 0] - turn[0, 1]]) / 2
    angle = math.atan2(np.linalg.norm(twist), (np.trace(turn) - 1) / 2)
    if angle < 1e-9:
        far = np.linalg.norm(shift)
        return (shift / far if far > 1e-9 else np.array([0, 0, 1.0])), np.zeros(3), 0.0, (far if far > 1e-9 else 0.0) / step
    along = twist / np.linalg.norm(twist)
    slide = along @ shift
    flat = shift - slide * along
    return along, (flat + np.cross(along, flat) / math.tan(angle / 2)) / 2, angle / step, slide / step


def carried(motion, amount):
    """The 4x4 placement change after moving that many units."""
    import numpy as np
    (x, y, z), point, spin, slide = motion
    cross = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    turn = np.eye(3) + math.sin(spin * amount) * cross + (1 - math.cos(spin * amount)) * cross @ cross
    full = np.eye(4)
    full[:3, :3] = turn
    full[:3, 3] = point - turn @ point + slide * amount * motion[0]
    return full


def distances(point, triangles):
    """How far the point is from each triangle."""
    import numpy as np
    a, b, c = triangles[:, 0], triangles[:, 1], triangles[:, 2]
    normal = np.cross(b - a, c - a)
    size = np.linalg.norm(normal, axis=1)
    inside, least = size > 0, np.full(len(triangles), np.inf)
    for p, q in ((a, b), (b, c), (c, a)):
        side, to = q - p, point - p
        along = np.clip((to * side).sum(1) / np.maximum((side * side).sum(1), 1e-30), 0, 1)
        least = np.minimum(least, np.linalg.norm(to - along[:, None] * side, axis=1))
        inside &= (np.cross(side, to) * normal).sum(1) >= 0
    return np.where(inside, abs(((point - a) * normal).sum(1)) / np.maximum(size, 1e-30), least)


def centre(triangles):
    import numpy as np
    weight = np.linalg.det(triangles)
    return (weight[:, None] * triangles.sum(1)).sum(0) / 4 / weight.sum()


def placements(corners, middle, points, heart):
    """Turns and shifts that carry three points of a printed mesh onto three corners of the drawn part. The mesh has every drawn
    corner exactly, however coarse it is. A round part has too few corners, so its centre helps out."""
    import numpy as np

    def off_line(some, a, b):
        return np.linalg.norm(np.cross(some - a, (b - a) / np.linalg.norm(b - a)), axis=1)

    def widest(some):
        a = some[np.linalg.norm(some - middle, axis=1).argmax()]
        b = some[np.linalg.norm(some - a, axis=1).argmax()]
        return a, b, (some[off_line(some, a, b).argmax()] if np.linalg.norm(b - a) > 0.01 else a)

    def frame(a, b, c):
        x = (b - a) / np.linalg.norm(b - a)
        z = np.cross(x, c - a)
        if np.linalg.norm(z) < 0.01:  # all in one line, as on a ball: any turn about it will do
            z = np.cross(x, np.eye(3)[abs(x).argmin()])
        z /= np.linalg.norm(z)
        return np.array([x, np.cross(z, x), z]).T
    a, b, c = widest(corners)
    if np.linalg.norm(np.cross(b - a, c - a)) < 0.01 * max(1, np.linalg.norm(b - a)):
        a, b, c = widest(np.vstack([corners, middle]))
        points = np.vstack([points, heart])
    if np.linalg.norm(b - a) <= 0.01:
        return
    drawn, out = frame(a, b, c), np.linalg.norm(points - heart, axis=1)
    # A coarse mesh has its centre a little elsewhere, never by more than it cuts corners.
    for_a, for_b, for_c = (points[abs(out - np.linalg.norm(p - middle)) < COARSE] for p in (a, b, c))

    def apart(some, p, q, r):
        return abs(np.linalg.norm(some - p, axis=1) - np.linalg.norm(q - r)) < SAME
    for p in for_a:
        for q in for_b[apart(for_b, p, a, b)]:
            for r in for_c[apart(for_c, p, a, c) & apart(for_c, q, b, c)]:
                turn = drawn @ frame(p, q, r).T
                yield turn, a - turn @ p


def as_printed(solid, printed):
    """How far the mesh of the printed body with this shape cuts corners, None if no body has it, or why that is not settled."""
    import numpy as np
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeVertex
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.BRepTools import BRepTools
    from OCP.gp import gp_Pnt
    skin, face, faces = [], [], solid.faces()
    # All faces in one go and to a fixed distance. build123d's own tessellate takes the distance as a share of the size.
    BRepTools.Clean_s(solid.wrapped)
    BRepMesh_IncrementalMesh(solid.wrapped, 0.002, False, 0.2, True)
    for n, one in enumerate(faces):
        spots, threes = one.tessellate(1)  # reads the mesh just made
        skin += [[tuple(spots[k]) for k in three] for three in threes]
        face += [n] * len(threes)
    if not stl.closed([p for three in skin for p in three]):
        return "its drawn surface has an opening"
    skin, face = np.array(skin), np.array(face)
    middle = centre(skin)
    # A curved part has a hundred thousand triangles or more, so neighbours are put in groups and far groups are skipped whole.
    spot = skin.mean(1)
    order = np.lexsort(np.floor(12 * (spot - spot.min(0)) / (np.ptp(spot, axis=0) + 1e-9)).T)
    skin, face = skin[order], face[order]
    low, high, size = skin.min(1), skin.max(1), math.isqrt(len(skin))
    starts = np.arange(0, len(skin), size)
    group_low, group_high = np.minimum.reduceat(low, starts), np.maximum.reduceat(high, starts)
    corners = np.array([tuple(v) for v in solid.vertices()])

    def near(point, within):
        groups = starts[((point >= group_low - within) & (point <= group_high + within)).all(1)]
        some = (groups[:, None] + np.arange(size)).ravel()
        some = some[some < len(skin)]
        some = some[((point >= low[some] - within) & (point <= high[some] + within)).all(1)]
        return some, distances(point, skin[some])

    def truly_on(point):
        """The drawn faces this point lies on, asked of the kernel: slow, but `skin` cuts up to 0.01 mm inside a rounded corner."""
        some, far = near(point, COARSE)
        spot = BRepBuilderAPI_MakeVertex(gp_Pnt(*point.tolist())).Vertex()
        return {n for n in set(face[some[far <= COARSE]].tolist())
                if BRepExtrema_DistShapeShape(spot, faces[n].wrapped).Value() <= SAME}

    def fits(points, threes, turn, shift):
        laid = points @ turn.T + shift
        if any(np.linalg.norm(laid - corner, axis=1).min() > SAME for corner in corners):
            return None  # the drawn part has a corner, so perhaps a hole, that is not printed
        on = []
        for point in laid:
            some, far = near(point, SAME)
            on.append(set(face[some[far <= SAME]].tolist()) or truly_on(point))
            if not on[-1]:
                return None
        # The wall of a hole that is only in the print has all its corners on drawn faces, but not on the same one.
        for three in threes:
            if not set.intersection(*(on[k] for k in three)):
                for k in three:
                    on[k] |= truly_on(laid[k])
                if not set.intersection(*(on[k] for k in three)):
                    return None
        edges = np.unique(np.sort(np.vstack([threes[:, [0, 1]], threes[:, [1, 2]], threes[:, [2, 0]]]), axis=1), axis=0)
        off = 0.0
        # The middles too: one triangle across the mouth of a hole has its corners and its edges on the drawn surface.
        for point in chain(laid[edges].mean(1), laid[threes].mean(1)):
            off = max(off, near(point, COARSE)[1].min(initial=math.inf))
            if off > COARSE:
                return None
        return float(off)

    until = time.monotonic() + PATIENCE
    for body in printed:
        points, threes = np.unique(np.array(body), axis=0, return_inverse=True)
        threes = threes.reshape(-1, 3)
        # Most mechanisms are drawn where they print, and a ring with one corner can only be recognised there.
        for turn, shift in chain([(np.eye(3), np.zeros(3))], placements(corners, middle, points, centre(points[threes]))):
            off = fits(points, threes, turn, shift)
            if off is not None:
                return off if stl.closed(body) else "that part of the STL has an opening"
            if time.monotonic() > until:
                return f"not found in {PATIENCE} seconds"
    if np.linalg.matrix_rank(np.vstack([corners, middle]) - middle, tol=0.01) < 2:
        return "too round to recognise anywhere but where it prints, so draw it there"
    return None


def outside(part):
    """The surface as numbers, nine to a triangle: fine enough to look at, far coarser than the one that is compared."""
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.BRepTools import BRepTools
    BRepTools.Clean_s(part.wrapped)
    BRepMesh_IncrementalMesh(part.wrapped, 0.05, False, 0.25, True)
    found = []
    for face in part.faces():
        spots, threes = face.tessellate(1)  # reads the mesh just made
        found += [round(v, 3) for three in threes for k in three for v in tuple(spots[k])]
    return found


def measure_model(file, name, limit, printed):
    import importlib

    import build123d as bd
    import numpy as np
    from cad import model
    from cad.build123d import closest_points, leaves, overlap_volume, posed
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    from OCP.gp import gp_Trsf
    from OCP.TopLoc import TopLoc_Location

    sys.path.insert(0, str(file.parent))
    function = getattr(importlib.import_module(file.stem), name, None)
    if not callable(function):
        raise ValueError(f"{file.name} has no model called {name}")
    handle = function()
    facts = model.inspect(handle, query="structure")["summary"]
    coupled = {j["name"] for c in facts["couplings"] for j in c["joints"]}
    movers = [(c["name"], [c["range"]], "units") for c in facts["couplings"]]
    movers += [(j["name"], j["range"], j["units"][0]) for j in facts["joints"] if j["name"] not in coupled]

    def matrix(location):
        t = location.wrapped.Transformation()
        return np.array([[t.Value(r, c) for c in range(1, 5)] for r in range(1, 4)] + [[0, 0, 0, 1.0]])

    def moved(shape, change):
        t = gp_Trsf()
        t.SetValues(*change[:3].flatten().tolist())
        return bd.Compound.cast(shape.wrapped.Moved(TopLoc_Location(t)))

    def corners(shape):
        box = Bnd_Box()
        BRepBndLib.AddOptimal_s(shape.wrapped, box, False, False)
        a, b = box.CornerMin(), box.CornerMax()
        return np.array([[x, y, z, 1] for x in (a.X(), b.X()) for y in (a.Y(), b.Y()) for z in (a.Z(), b.Z())])

    def reach(shape, motion):
        """The farthest any point of the shape is from the axis, or a little more."""
        axis = bd.Plane(origin=tuple(motion[1]), z_dir=tuple(motion[0])).location
        return max(math.hypot(x, y) for x, y, *_ in corners(moved(shape, np.linalg.inv(matrix(axis)))))

    def numbered(names):
        return [f"{n} #{names[:i + 1].count(n)}" if names.count(n) > 1 else n for i, n in enumerate(names)]
    solids = [("/".join(path[1:]) or path[0] or "a part without a name", solid)
              for path, part in leaves(posed(handle, {}), paths=True) for solid in part.solids()]
    match = {name: as_printed(solid, printed) for name, (_, solid) in zip(numbered([n for n, _ in solids]), solids)}
    if not match or any(not isinstance(found, float) for found in match.values()):
        return dict(match=match)  # measuring the movement can take minutes and would say nothing about the print
    movements, still, built = [], None, leaves(posed(handle, {}), paths=True)
    for name, limits, unit in movers:
        if len(limits) != 1 or None in limits[0] or not all(map(math.isfinite, limits[0])) or limits[0][0] >= limits[0][1]:
            raise ValueError(f"{name} needs one lower and one upper limit in the design script: the travel it really has")
        start, stop = limits[0]
        travel = stop - start

        def at(value):
            return leaves(posed(handle, {name: value}), paths=True)
        first = at(start)
        labels = numbered(["/".join(path[1:]) or path[0] for path, _ in first])
        for label, (_, part) in zip(labels, first):
            if not part.solids():
                raise ValueError(f"{label} is not a solid, so it cannot be checked")
        near = at(start + travel / 400)
        motions = [screw(matrix(a.location), matrix(b.location), travel / 400) for (_, a), (_, b) in zip(first, near)]
        boxes = [corners(part) for _, part in first]
        # One turn or slide per part is assumed, so compare it with the real thing along the way.
        for share in (0.137, 0.5, 0.811, 1):
            for label, motion, box, (_, a), (_, b) in zip(labels, motions, boxes, first, at(start + travel * share)):
                off = box @ (carried(motion, travel * share) - matrix(b.location) @ np.linalg.inv(matrix(a.location))).T
                if abs(off).max() > 1e-4:
                    raise ValueError(f"{name} moves {label} by several joints at once, which this check cannot follow")

        def together(i, j):
            return all(abs(boxes[i] @ (carried(motions[i], travel * s) - carried(motions[j], travel * s)).T).max() < 1e-6
                       for s in (0.137, 1))
        moving = [i for i, m in enumerate(motions) if m[2] or m[3]]
        pairs = []
        for i in range(len(first)):
            for j in range(i + 1, len(first)):
                if together(i, j):
                    continue
                a, b = first[i][1], first[j][1]
                if i in moving and j in moving:
                    speed = sum(motions[k][2] * reach(first[k][1], motions[k]) + abs(motions[k][3]) for k in (i, j))
                else:  # seen from the moving part the other one turns, so the smaller of the two sets the speed
                    motion = motions[i if i in moving else j]
                    speed = motion[2] * min(reach(a, motion), reach(b, motion)) + abs(motion[3])

                def placed(value):
                    back = carried(motions[j], value - start)
                    return moved(a, np.linalg.inv(back) @ carried(motions[i], value - start)), back

                def gap(value):
                    shape = placed(value)[0]
                    found = closest_points(shape, b).distance
                    if found < TOUCH and overlap_volume(shape, b) == 0:
                        # The kernel can take a corner far outside a curved part for one inside it. The surfaces know better.
                        found = closest_points(bd.Compound(shape.shells()), bd.Compound(b.shells())).distance
                    return found
                seen, lowest = sweep(gap, start, stop, speed, limit)
                hits = spans(seen, TOUCH)
                shared, worst = 0.0, min(seen, key=seen.get)
                for value in [v for v in seen if seen[v] < TOUCH]:
                    volume = overlap_volume(placed(value)[0], b)
                    if volume > shared:
                        shared, worst = volume, value
                shape, back = placed(worst)
                place = back @ [*closest_points(shape, b).point_b, 1]
                values = sorted(seen)
                # The spot wanders along with the movement. Two dozen are enough to follow it by eye.
                marks = []
                for value in [v for v in values if seen[v] < limit - 1e-4]:
                    if not marks or value - marks[-1][0] >= travel / 24:
                        shape, back = placed(value)
                        marks.append([value, *(back @ [*closest_points(shape, b).point_b, 1])[:3].tolist()])
                pairs.append(dict(parts=[labels[i], labels[j]], gap=seen[worst], at=worst, place=place[:3].tolist(), lowest=lowest,
                                  hits=hits, close=spans(seen, limit - 1e-4), shared=shared, marks=marks, positions=len(seen),
                                  step=max(y - x for x, y in zip(values, values[1:]))))
        movements.append(dict(name=name, unit=unit, start=start, stop=stop, moves=[labels[i] for i in moving], pairs=pairs,
                              # For each part, in the order of `drawn`: how it gets from as drawn to the start, then its turn and slide per unit.
                              motions=[dict(first=(matrix(a.location) @ np.linalg.inv(matrix(was.location)))[:3].tolist(), along=m[0].tolist(),
                                            point=m[1].tolist(), turn=float(m[2]), slide=float(m[3]))
                                       for (_, was), (_, a), m in zip(built, first, motions)]))
        idle = [label for i, label in enumerate(labels) if i not in moving]
        still = idle if still is None else [label for label in still if label in idle]
    try:
        drawn = [dict(name=name, mesh=outside(part)) for name, (_, part) in zip(numbered(["/".join(path[1:]) or path[0] for path, _ in built]), built)]
    except Exception as exc:  # the verdict stands without the picture
        print(f"warning: the app cannot show this movement: {exc}")
        drawn = None
    return dict(match=match, movements=movements, still=still, drawn=drawn)


if __name__ == "__main__":
    script, wanted, least, target, shapes = sys.argv[1:]
    try:
        answer = measure_model(Path(script), wanted, float(least), json.loads(Path(shapes).read_text()))
    except ValueError as exc:
        raise SystemExit(f"{exc}")
    Path(target).write_text(json.dumps(answer))
