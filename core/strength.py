"""Would the part split between its layers? Reads a CalculiX solution made by text-to-cad.

Its own answer treats the plastic as equally strong every way. Printed layers are not, so this looks at the stress on
the planes between layers. The stress does not depend on the print pose here, so one solution answers for every pose.
"""
import math
import re

from core import stl

# MPa. Bambu's PLA Basic data sheet, low ends: 37 along the layers, 32 across, for solid annealed samples.
# Other sources find printed layers far weaker across, so half is used. A cautious choice, not a measurement.
PLA = (37, 16)
NEAR = 2.0  # mm: a held face is infinitely stiff in the model, which makes false peaks right beside it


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
    """For each pose: (times stronger than the load needs, 'between layers' or 'in the plastic', MPa, place)."""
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
    points = [(e, s) for e, s in stresses(folder / "ccx.dat") if e not in skipped]
    if not points:
        raise ValueError("The solution holds no stress away from the held faces")
    worst = max(points, key=lambda p: along(p[1]))
    results = []
    for pose in poses:
        n = up(pose)
        split = max(points, key=lambda p: across(p[1], n))
        answers = [(limits[0], along(worst[1]), "in the plastic", worst[0]), (limits[1], across(split[1], n), "between layers", split[0])]
        times, limit, stress, where, element = min(((limit / stress if stress else math.inf), limit, stress, where, element)
                                                   for limit, stress, where, element in answers)
        results.append((pose, times, where, stress, tuple(round(v) for v in middle[element])))
    return results
