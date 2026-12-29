"""Hinges and a snap clip that were printed on one A1 (0.4 mm nozzle, white PLA, 0.2 mm layers) and worked.

Settings then, for project.json: wall_loops 4, sparse_infill_density 20%, enable_support false, brim_type no_brim. A brim or a support
in the gap could lock a hinge.

Copy this file into the project's inputs/ and import it there. Join your own shapes to the parts with +. Everything lies as it
was printed, bottom on z = 0. Do not turn or scale it: another size or pose is a new design that needs its own test print.
"""
import build123d as bd

HINGES = {"stays": 0.2, "swings": 0.3}    # gap all round, mm. The first sticks until you break it loose by hand
HOOKS = (0.8, 1.2)                        # mm a hook reaches out on each side. Both come out by hand, 1.2 holds best

LONG, LEAF, THICK = 24.0, 14.0, 3.0       # hinge: length, leaf, leaf thickness
R, AXIS, CONE, TIP = 4.0, 3.6, 2.8, 0.4   # hinge: barrel radius, height of the axis, 45 degree cone from base to tip
REACH = R + 0.6                           # hinge: axis to the edge of a leaf
HALF, BEAM, LIP, HIGH, PLAY = 5.0, 1.2, 12.0, 5.0, 0.15   # clip: half width, arm, depth of the catch, height, gap per side
FOOT, EASE = 0.6, 0.3                     # the first layers spread out, so gaps are this much wider there


def _box(x, y, z):
    return bd.Pos((x[0] + x[1]) / 2, (y[0] + y[1]) / 2, (z[0] + z[1]) / 2) * bd.Box(x[1] - x[0], y[1] - y[0], z[1] - z[0])


def _along_x(low, length, r, r2=None):
    shape = bd.Cylinder(r, length) if r2 is None else bd.Cone(r, r2, length)
    return bd.Pos(low + length / 2, 0, AXIS) * bd.Rot(0, 90, 0) * shape


def hinge(kind):
    """Two leaves, printed in one piece lying open: (one at y > 0, one at y < 0). They turn about x at y = 0, z = AXIS.

    "stays" keeps its angle, tried with a leaf of about 1 g only. "swings" turns freely. Join a lid to the outer edge of a leaf,
    y beyond REACH, and keep it clear of the barrel. Folded shut, the top faces stay 2 x (AXIS - THICK) = 1.2 mm apart.
    For flat things: what stands on one leaf and what it folds onto may together be at most 2 x AXIS = 7.2 mm high, or they hit.
    A box with walls needs its axis at the rim, which is another hinge and needs its own test."""
    g, a, b = HINGES[kind], 7.0, LONG - 7.0
    one = _box((0, LONG), (REACH, REACH + LEAF), (0, THICK))
    for low, high in ((0, a), (b, LONG)):
        one += _along_x(low, high - low, R) + _box((low, high), (0, REACH), (0, THICK))
    wide, tall = CONE + 0.4142 * g, CONE - TIP    # a 45 degree cone moved out by g on its slope
    deep = wide - TIP
    one -= _along_x(a - deep, deep, TIP, wide) + _along_x(b, deep, wide, TIP)
    two = _box((0, LONG), (-REACH - LEAF, -REACH), (0, THICK)) + _box((a + g, b - g), (-REACH, 0), (0, THICK))
    two += _along_x(a + g, b - a - 2 * g, R)
    two += _along_x(a + g - tall, tall, TIP, CONE) + _along_x(b - g, tall, CONE, TIP)
    for low in (a, b - g):
        foot = _box((low - EASE, low + g + EASE), (-R - 0.5, R + 0.5), (0, FOOT))
        one, two = one - foot, two - foot
    floor = _box((-1, LONG + 1), (-30, 30), (-5, 0))
    return one - floor, two - floor


def clip(hook=1.2):
    """Two springy arms that point to +y, on a base 18 x 10 mm at y < 0. It goes in and holds along y only.
    Nothing keeps it from lifting out of the socket, up or down, so it cannot latch a lid that folds on the hinge above."""
    if hook not in HOOKS:
        raise ValueError(f"only hooks of {HOOKS} mm were printed")
    start = LIP + 0.2
    end = start + hook + 3.5
    side = [(HALF - BEAM, 0), (HALF, 0), (HALF, start), (HALF + hook, start + hook), (HALF + hook, start + hook + 0.5),
            (HALF - 0.7, end), (HALF - BEAM, end)]
    flat = bd.Pos(0, -5) * bd.Rectangle(18, 10)
    for sign in (1, -1):
        flat += bd.make_face(bd.Polyline(*[(sign * x, y) for x, y in side], close=True))
        inner = flat.vertices().sort_by_distance((sign * (HALF - BEAM), 0))[0]
        flat = bd.fillet(inner, 0.8)              # hooks snap at the root first
    return bd.extrude(flat, HIGH)


def socket(hook=1.2):
    """What to cut away for that clip, from a wall 5 mm high lying on the plate, with its mouth at y = 0.
    Leave 23 mm of depth and 6 mm beside it."""
    if hook not in HOOKS:
        raise ValueError(f"only hooks of {HOOKS} mm were printed")
    w = HALF + PLAY
    mouth = bd.make_face(bd.Polyline((-w - 0.8, 0), (w + 0.8, 0), (w, 0.8), (-w, 0.8), close=True))
    return (_box((-w, w), (-1, LIP + 1), (-1, HIGH + 1)) + _box((-w - EASE, w + EASE), (-1, LIP + 1), (-1, FOOT))
            + _box((-HALF - hook - 0.5, HALF + hook + 0.5), (LIP, 19), (-1, HIGH + 1)) + bd.extrude(mouth, HIGH))
