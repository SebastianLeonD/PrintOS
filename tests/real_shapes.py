"""Run by text-to-cad for test_motion.py: is a drawn part recognised in a printed mesh? Prints a JSON answer for each case."""
import json
import runpy
import sys
import time
from pathlib import Path

import build123d as bd
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.BRepTools import BRepTools

CORE = Path(sys.argv[1])
motion, stl = (runpy.run_path(str(CORE / name)) for name in ("motion.py", "stl.py"))
MOVED = bd.Pos(31, -17, 6) * bd.Rot(0, 90, 0)
ASKEW = bd.Pos(-40, 8, 21) * bd.Rot(37, 11, 73)


def lever(hole=5.0, extra=0.0, recess=0.0):
    """An arm with a boss, unlike its own mirror image."""
    part = bd.Box(40, 12, 4) + bd.Pos(-14, 1, 5) * bd.Cylinder(4.5, 6) + bd.Pos(15, 9, 0) * bd.Box(6, 8, 4)
    part -= bd.Pos(-14, 1, 0) * bd.Cylinder(hole / 2, 40)
    if extra:
        part -= bd.Pos(6, -2, 0) * bd.Cylinder(extra / 2, 40)
    if recess:
        part -= bd.Pos(6, -2, 2) * bd.Box(5, 5, 2 * recess)
    return part


def sheet(hole):
    part = bd.Box(30, 20, 0.2)
    return part - bd.Pos(4, 3) * bd.Cylinder(1, 5) if hole else part


def drilled_pin():
    return bd.Cylinder(4, 30) - bd.Rot(90, 0, 0) * bd.Cylinder(0.5, 30)


def flat_pin():
    return bd.Cylinder(4, 30) - bd.Pos(4.85, 0) * bd.Box(2, 20, 40)


def hollow():
    return bd.Box(20, 14, 10) - bd.Pos(1, 1, 1) * bd.Box(8, 6, 5)


def blob():
    lines = [bd.Pos(0, 0, z) * bd.Spline((a, 0), (0, b), (-a, 1), (0, -b), periodic=True) for z, a, b in ((0, 8, 5), (9, 5, 7), (16, 7, 4))]
    return bd.loft([bd.make_face(line) for line in lines])


def gear():
    from bd_warehouse.gear import SpurGear
    return SpurGear(module=1.5, tooth_count=17, pressure_angle=20, thickness=6) - bd.Cylinder(2.5, 20)


def mesh(part, distance=0.01, angle=0.1):
    BRepTools.Clean_s(part.wrapped)
    BRepMesh_IncrementalMesh(part.wrapped, distance, False, angle, True)
    spots, threes = part.tessellate(100)
    return [tuple(spots[n]) for three in threes for n in three]


def coarse(part):
    """text-to-cad's own default: 0.25 % of the mean side and 28.5 degrees."""
    return mesh(part, sum(part.bounding_box().size) / 3 * 0.0025, 0.4974)


def torn():
    return mesh(lever())[3:]


pin, ball, ring = lambda r=4, h=30: bd.Cylinder(r, h), lambda r=6: bd.Sphere(r), lambda: bd.Torus(4, 1)
CASES = {
    "as drawn": (lever(), [mesh(lever())]),
    "turned 90 degrees and moved": (lever(), [mesh(MOVED * lever())]),
    "askew": (lever(), [mesh(ASKEW * lever())]),
    "second of two bodies": (lever(), [mesh(pin()) + mesh(MOVED * lever())]),
    "in another file": (lever(), [mesh(pin()), mesh(lever())]),
    "coarse": (lever(), [coarse(MOVED * lever())]),
    "far too coarse": (pin(20), [mesh(pin(20), 9, 0.9)]),
    "mirrored": (lever(), [mesh(lever().mirror(bd.Plane.XZ))]),
    "hole printed wider": (lever(), [mesh(lever(hole=5.1))]),
    "hole drawn wider": (lever(hole=5.1), [mesh(lever())]),
    "extra hole printed": (lever(), [mesh(lever(extra=1))]),
    "extra hole drawn": (lever(extra=1), [mesh(lever())]),
    "extra hole printed in a thin sheet": (sheet(False), [mesh(sheet(True))]),
    "extra hole drawn in a thin sheet": (sheet(True), [mesh(sheet(False))]),
    "shallow recess printed": (lever(), [mesh(lever(recess=0.1))]),
    "shallow recess drawn": (lever(recess=0.1), [mesh(lever())]),
    "pin": (pin(), [mesh(ASKEW * pin())]),
    "coarse pin": (pin(), [coarse(ASKEW * pin())]),
    "pin 0.02 thinner": (pin(), [mesh(MOVED * pin(3.99), 0.05, 0.4)]),
    "pin 0.05 longer": (pin(), [mesh(MOVED * pin(4, 30.05))]),
    "pin with a cross hole printed": (pin(), [mesh(drilled_pin(), 0.05, 0.4)]),
    "pin with a cross hole drawn": (drilled_pin(), [mesh(pin())]),
    "pin with a shallow flat printed": (pin(), [mesh(flat_pin())]),
    "pin with a shallow flat drawn": (flat_pin(), [mesh(pin())]),
    "ball": (ball(), [mesh(ASKEW * ball())]),
    "ball 0.02 smaller": (ball(), [mesh(ball(5.99))]),
    "ring as drawn": (ring(), [mesh(ring())]),
    "ring moved": (ring(), [mesh(ASKEW * ring())]),
    "cube": (bd.Box(10, 10, 10), [mesh(ASKEW * bd.Box(10, 10, 10))]),
    "hollow": (hollow(), [mesh(MOVED * hollow())]),
    "hollow only drawn": (hollow(), [mesh(bd.Box(20, 14, 10))]),
    "hollow only printed": (bd.Box(20, 14, 10), [mesh(hollow())]),
    "free form": (blob(), [mesh(ASKEW * blob())]),
    "gear": (gear(), [mesh(ASKEW * gear())]),
    "coarse gear": (gear(), [coarse(MOVED * gear())]),
    "large free form": (bd.scale(blob(), 3), [mesh(ASKEW * bd.scale(blob(), 3), 0.05, 0.3)]),
    "opening in the STL": (lever(), [torn()]),
}
answers = {}
for name, (part, files) in CASES.items():
    printed = []
    for points in files:
        stl["write"](Path(sys.argv[2]) / "x.stl", points)  # through a real file, for its rounding
        printed += stl["bodies"](stl["read"](Path(sys.argv[2]) / "x.stl"))
    began = time.monotonic()
    answers[name] = [motion["as_printed"](solid, printed) for solid in part.solids()]
    print(f"{time.monotonic() - began:5.1f} s {name}: {answers[name]}", flush=True)
(Path(sys.argv[2]) / "answers.json").write_text(json.dumps(answers))
