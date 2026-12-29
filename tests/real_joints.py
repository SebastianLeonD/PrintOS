"""Run by text-to-cad for test_joints.py: do the ready-made joints still have the gaps, travel and catch that were printed?"""
import runpy
import sys

import build123d as bd

j = runpy.run_path(sys.argv[1])
AXIS = bd.Axis((0, 0, j["AXIS"]), (1, 0, 0))


def shared(a, b):
    both = a & b
    return 0 if both is None else sum(s.volume for s in both.solids())


def whole(part):
    assert part.is_valid and len(part.solids()) == 1 and abs(part.bounding_box().min.Z) < 1e-3, "not one sound part on the plate"


def exactly(part, was):
    # mm3 of the shapes in the owner's print. Any change to the file shows here, also one that still moves and catches.
    assert abs(part.volume - was) < 0.05, f"not the printed shape: {part.volume:.2f} mm3, was {was}"


for kind, gap, was in (("stays", 0.2, (1703.41, 1564.25)), ("swings", 0.3, (1701.22, 1553.57))):
    one, two = j["hinge"](kind)
    whole(one), whole(two)
    exactly(one, was[0]), exactly(two, was[1])
    assert abs(one.distance_to(two) - gap) < 0.02, (kind, one.distance_to(two))
    for angle in range(0, 181, 5):
        assert shared(one.rotate(AXIS, angle), two) < 1e-6, f"{kind} hits itself at {angle} degrees"
    assert shared(one.translate((0, 1.5, 0)), two) > 0.1, f"the cones of {kind} do not hold"
for hook, was in ((0.8, (1108.07, 1923.71)), (1.2, (1124.87, 1895.71))):
    plug, wall = j["clip"](hook), bd.Pos(0, 11.5, 2.5) * bd.Box(26, 23, 5) - j["socket"](hook)
    whole(plug), whole(wall)
    exactly(plug, was[0]), exactly(wall, was[1])
    assert shared(plug, wall) < 1e-6, f"clip {hook} does not fit when closed"
    assert shared(plug.translate((0, -1.5, 0)), wall) > 0.1, f"clip {hook} does not catch"
for call in (lambda: j["clip"](1.0), lambda: j["socket"](2), lambda: j["hinge"]("loose")):
    try:
        call()
    except (ValueError, KeyError):
        continue
    raise AssertionError("a size nobody printed was accepted")
print("joints fine")
