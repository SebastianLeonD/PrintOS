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


def stresses(path):
    """Yield (element, (xx, yy, zz, xy, xz, yz)) for every point the solver worked out."""
    reading = False
    for line in path.read_text().splitlines():
        if re.match(r"\s*[a-z]", line):
            reading = line.strip().startswith("stresses")
        elif reading and line.strip():
            element, _, *values = line.split()
            yield int(element), tuple(map(float, values[:6]))


def up(degrees):
    """The direction across the layers, seen from the unturned model."""
    origin, *axes = stl.turn([(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)], degrees)
    return [a[2] - origin[2] for a in axes]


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


def compare(folder, poses, limits):
    """For each pose: (times stronger than the load needs, 'between layers' or 'in the plastic', MPa, place).

    Also the highest stress left out beside the held faces.
    """
    nodes, elements, held = deck(folder / "ccx.inp")
    middle = {e: tuple(sum(nodes[c][i] for c in corners) / 4 for i in range(3)) for e, corners in elements.items()}
    grid = {}
    for n in held:
        grid.setdefault(tuple(math.floor(v / NEAR) for v in nodes[n]), []).append(nodes[n])

    def beside_held(p):
        x, y, z = (math.floor(v / NEAR) for v in p)
        return any(math.dist(p, q) < NEAR for a in (-1, 0, 1) for b in (-1, 0, 1) for c in (-1, 0, 1)
                   for q in grid.get((x + a, y + b, z + c), ()))
    skipped = {e for e, p in middle.items() if beside_held(p) or held.intersection(elements[e])}
    everything = list(stresses(folder / "ccx.dat"))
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
