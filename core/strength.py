"""Would the part split between its layers? Reads a CalculiX solution made by text-to-cad.

Its own answer treats the plastic as equally strong every way. Printed layers are not, so this looks at the stress on
the planes between layers. The stress does not depend on the print pose here, so one solution answers for every pose.
"""
import math
import re

from core import stl

# MPa. Bambu's PLA Basic data sheet V3.0, low ends: 31 along the layers, 28 across, for solid annealed samples.
# Other sources find printed layers far weaker across, so half is used. A cautious choice, not a measurement.
PLA = (31, 14)
NEAR = 2.0  # mm: a held face is infinitely stiff in the model, which makes false peaks right beside it


def name_faces(study, faces):
    """Replace every "at X,Y,Z" in a study by the face whose centre is there. Names change with the shape, places hardly do."""
    said = []

    def find(wanted):
        if not isinstance(wanted, str) or not wanted.startswith("at "):
            return wanted
        place = [float(v) for v in wanted[3:].split(",")]
        if len(place) != 3:
            raise ValueError(f"{wanted!r} needs three numbers, such as \"at 30,-46,10\"")
        face = min(faces, key=lambda f: math.dist(place, f["center_mm"]))
        if math.dist(place, face["center_mm"]) > 3:
            raise ValueError(f"No face has its centre within 3 mm of {wanted[3:]}. The nearest is at {face['center_mm']}, {face['hint']}")
        said.append(f"{wanted}: {face['hint']}, {face['area_mm2']:.0f} mm2")
        return face["ref"]
    for part in ("fixtures", "loads", "checks"):
        for entry in study.get(part, []):
            if "faces" in entry:
                entry["faces"] = [find(f) for f in entry["faces"]]
    return said


def deck(path):
    """Corner nodes, elements and held nodes from the solver's input."""
    nodes, elements, held, section = {}, {}, set(), ""
    for line in path.read_text().splitlines():
        if line.startswith("*"):
            section = line.upper()
        elif section.startswith("*NODE, NSET=NALL"):
            n, *xyz = line.split(",")
            nodes[int(n)] = tuple(map(float, xyz))
        elif section.startswith("*ELEMENT"):
            n, *corners = map(int, line.strip().rstrip(",").split(",")[:5])
            elements[n] = corners
        elif section.startswith("*NSET, NSET=NHELD"):
            held |= {int(n) for n in line.split(",") if n.strip()}
    return nodes, elements, held


def stresses(path, sign=1):
    """Yield (element, (xx, yy, zz, xy, xz, yz)) for every point the solver worked out. With sign -1 as if the load went the other way."""
    reading = False
    for line in path.read_text().splitlines():
        if re.match(r"\s*[a-z]", line):
            reading = line.strip().startswith("stresses")
        elif reading and line.strip():
            element, _, *values = line.split()
            yield int(element), tuple(sign * float(v) for v in values[:6])


def bends(path):
    """{node: how far it moves, in mm}"""
    found, reading = {}, False
    for line in path.read_text().splitlines():
        if re.match(r"\s*[a-z]", line):
            reading = line.strip().startswith("displacements")
        elif reading and line.strip():
            node, *values = line.split()
            found[int(node)] = tuple(map(float, values[:3]))
    return found


def frame(degrees):
    """X, Y and Z as it prints, each seen from the unturned model."""
    origin, *axes = stl.turn([(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)], degrees)
    return [[a[i] - origin[i] for a in axes] for i in range(3)]


def up(degrees):
    """The direction across the layers, seen from the unturned model."""
    return frame(degrees)[2]


def skin(nodes, elements):
    """The outside: its triangles, each the right way round, and the nodes they number."""
    walls, faces = {}, []
    for corners in elements.values():
        for i in range(4):
            three = corners[:i] + corners[i + 1:]
            walls.setdefault(tuple(sorted(three)), []).append((three, corners[i]))
    for (three, inner), *twin in walls.values():
        if not twin:  # a wall between two elements is inside
            a, b, c, d = (nodes[n] for n in (*three, inner))
            u, v, w = ([q - p for p, q in zip(a, x)] for x in (b, c, d))
            inward = sum(w[i] * (u[i - 2] * v[i - 1] - u[i - 1] * v[i - 2]) for i in range(3)) > 0
            faces.append(three[::-1] if inward else three)
    used = {n: i for i, n in enumerate(dict.fromkeys(n for three in faces for n in three))}
    return [[used[n] for n in three] for three in faces], used


def picture(folder, pose, limits, sign=1):
    """What the app draws: the surface as it prints, how far each point bends, and how many times stronger than needed it is there.

    A point is as weak as the weakest element touching it, so the surface never looks better than the answer of `compare`.
    None is for points that only touch elements `compare` leaves out.
    """
    nodes, elements, held = deck(folder / "ccx.inp")
    skipped, turned, moved = left_out(nodes, elements, held), frame(pose), bends(folder / "ccx.dat")
    times = {}
    for e, s in stresses(folder / "ccx.dat", sign):
        if e not in skipped:
            times[e] = min([times.get(e, 99), *(limit / stress for limit, stress in ((limits[0], along(s)), (limits[1], across(s, turned[2]))) if stress)])
    weak = {}
    for e, corners in elements.items():
        for n in corners if e in times else ():
            weak[n] = min(weak.get(n, 99), times[e])
    faces, used = skin(nodes, elements)

    def laid(p):
        return [round(sum(a * b for a, b in zip(row, p)), 5) for row in turned]
    worst = min(times, key=times.get)
    middle, drift = ([sum(of[n][i] for n in elements[worst]) / 4 for i in range(3)] for of in (nodes, moved))
    return dict(points=[laid(nodes[n]) for n in used], bends=[laid(moved[n]) for n in used], faces=faces,
                times=[weak.get(n) and round(weak[n], 3) for n in used], weakest=dict(place=laid(middle), bends=laid(drift)))


def across(s, n):
    """Pull plus shear on a layer plane as one number, shear counted as von Mises does. Pressing layers together is harmless."""
    xx, yy, zz, xy, xz, yz = s
    t = (xx * n[0] + xy * n[1] + xz * n[2], xy * n[0] + yy * n[1] + yz * n[2], xz * n[0] + yz * n[1] + zz * n[2])
    pull = sum(a * b for a, b in zip(t, n))
    shear2 = max(0, sum(a * a for a in t) - pull * pull)
    return math.sqrt(max(0, pull) ** 2 + 3 * shear2)


def along(s):
    xx, yy, zz, xy, xz, yz = s
    return math.sqrt(((xx - yy) ** 2 + (yy - zz) ** 2 + (zz - xx) ** 2) / 2 + 3 * (xy * xy + xz * xz + yz * yz))


def middles(nodes, elements):
    return {e: tuple(sum(nodes[c][i] for c in corners) / 4 for i in range(3)) for e, corners in elements.items()}


def left_out(nodes, elements, held):
    """The elements beside held faces, where the peaks are false."""
    grid = {}
    for n in held:
        grid.setdefault(tuple(math.floor(v / NEAR) for v in nodes[n]), []).append(nodes[n])

    def beside_held(p):
        x, y, z = (math.floor(v / NEAR) for v in p)
        return any(math.dist(p, q) < NEAR for a in (-1, 0, 1) for b in (-1, 0, 1) for c in (-1, 0, 1)
                   for q in grid.get((x + a, y + b, z + c), ()))
    return {e for e, p in middles(nodes, elements).items() if beside_held(p) or held.intersection(elements[e])}


def compare(folder, poses, limits, sign=1):
    """For each pose: (times stronger than the load needs, 'between layers' or 'in the plastic', MPa, place).

    Also the highest stress left out beside the held faces.
    """
    nodes, elements, held = deck(folder / "ccx.inp")
    middle, skipped = middles(nodes, elements), left_out(nodes, elements, held)
    everything = list(stresses(folder / "ccx.dat", sign))
    # Every element is worked out at four points. Fewer means the solver stopped early, perhaps before the worst one.
    if sorted(e for e, _ in everything) != sorted(e for e in elements for _ in range(4)) or not all(
            len(s) == 6 and all(map(math.isfinite, s)) for _, s in everything):
        raise ValueError("The solver's answer is incomplete")
    points = [(e, s) for e, s in everything if e not in skipped]
    if not any(along(s) for _, s in points):
        raise ValueError("The solution holds no stress away from the held faces. Check where the study holds and pushes")
    beside = max((along(s) for e, s in everything if e in skipped), default=0)
    worst = max(points, key=lambda p: along(p[1]))
    results = []
    for pose in poses:
        n = up(pose)
        split = max(points, key=lambda p: across(p[1], n))
        answers = [(limits[0], along(worst[1]), "in the plastic", worst[0]), (limits[1], across(split[1], n), "between layers", split[0])]
        times, limit, stress, where, element = min(((limit / stress if stress else math.inf), limit, stress, where, element)
                                                   for limit, stress, where, element in answers)
        results.append((pose, times, where, stress, tuple(round(v) for v in middle[element])))
    return results, beside
