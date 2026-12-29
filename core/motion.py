"""Do moving parts hit or come too close anywhere in a movement? Joints and distances come from text-to-cad.

`python3 -m core motion` calls `test`, which has `cad run` start this same file for the measuring. Every point of a part
moves at a known top speed, so two checked positions say how small the gap can be between them. Where that is not
enough, the middle is measured too. So a contact between two positions cannot slip through.
"""
import heapq
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

SLACK = 0.02  # mm: how far below the answer a gap may still fall between two checked positions
TOUCH = 1e-6  # mm: the kernel's zero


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


def test(folder, script, model, limit):
    """Check the model as it was in this run. Returns (what to note, whether all is clear)."""
    if not 0 < limit < 100:
        raise ValueError("--gap needs millimetres per side, such as 0.2")
    if not shutil.which("cad"):
        raise ValueError("This needs text-to-cad. With the owner's yes: uv tool install cad==0.11.30, then cad telemetry off")
    source = (folder / "source").resolve()
    file = (source / script).resolve()
    if not file.is_relative_to(source) or not file.is_file() or file.suffix != ".py":
        raise ValueError(f"{file.name} is not a design script in {source}")
    out = folder / "motion.json"
    out.unlink(missing_ok=True)  # so an old answer can never stand in for a failed check
    ran = subprocess.run(["cad", "run", Path(__file__).resolve(), file, model, str(limit), out],
                         cwd=source, capture_output=True, text=True, timeout=1800)
    # Links to the viewer carry its key, which has no place in a report.
    said = "\n".join(line for line in (ran.stdout + ran.stderr).splitlines() if "token=" not in line)
    if ran.returncode or not out.is_file():
        raise ValueError("The movement could not be checked, so nothing is known about it:\n" + said.strip()[-900:])
    result = json.loads(out.read_text())
    lines, trouble = judge(result, limit)
    print("\n".join([*dict.fromkeys(line.strip() for line in said.splitlines() if "warning:" in line), *lines]))
    print("Each joint or coupling was moved alone, the others as built. This is the drawn shape: it knows nothing of force, "
          "friction, flexing or how the print comes out.")
    if trouble:
        return f"{model} does not move freely. " + "; ".join(trouble), False
    least = min(pair["gap"] for move in result["movements"] for pair in move["pairs"])
    return f"{model} moves freely on paper: smallest gap measured {least:.2f} mm, wanted {limit:g} mm, each joint alone", True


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


def measure_model(file, name, limit):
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

    movements, still = [], None
    for name, limits, unit in movers:
        if len(limits) != 1 or None in limits[0] or not all(map(math.isfinite, limits[0])) or limits[0][0] >= limits[0][1]:
            raise ValueError(f"{name} needs one lower and one upper limit in the design script: the travel it really has")
        start, stop = limits[0]
        travel = stop - start

        def at(value):
            return leaves(posed(handle, {name: value}), paths=True)
        first = at(start)
        labels = ["/".join(path[1:]) or path[0] for path, _ in first]
        labels = [f"{n} #{labels[:i + 1].count(n)}" if labels.count(n) > 1 else n for i, n in enumerate(labels)]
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
                pairs.append(dict(parts=[labels[i], labels[j]], gap=seen[worst], at=worst, place=place[:3].tolist(), lowest=lowest,
                                  hits=hits, close=spans(seen, limit - 1e-4), shared=shared, positions=len(seen),
                                  step=max(y - x for x, y in zip(values, values[1:]))))
        movements.append(dict(name=name, unit=unit, start=start, stop=stop, moves=[labels[i] for i in moving], pairs=pairs))
        idle = [label for i, label in enumerate(labels) if i not in moving]
        still = idle if still is None else [label for label in still if label in idle]
    return dict(movements=movements, still=still)


if __name__ == "__main__":
    script, wanted, least, target = sys.argv[1:]
    try:
        answer = measure_model(Path(script), wanted, float(least))
    except ValueError as exc:
        raise SystemExit(f"{exc}")
    Path(target).write_text(json.dumps(answer))
