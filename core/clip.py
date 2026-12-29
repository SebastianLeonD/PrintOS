"""Will a snap hook survive being bent in, and how hard is it to push in and pull out? Hand formulas, always as a range.

No simulation on purpose: on rounded hooks CalculiX agreed with these formulas far better than anyone knows the strain
printed PLA takes, its stiffness or its friction. Sources and the comparison: knowledge/clips.md.
"""
import math

from core.heat import lengths

# Printed PLA by layer direction, as (cautious, kind): strain it takes once, and stiffness in MPa (cautious = hard to push).
TAKES = {"along": (.0196, .0621), "across": (.0053, .0164)}
STIFF = {"along": (3700, 1440), "across": (3020, 590)}
FRICTION = (.38, .08)  # printed PLA on printed PLA
GIVES = 5  # a root in a thin edge gives way: 1 + 5 x thickness / length times less strain and force, at most


def strain(length, thick, bend):
    """Stretch of the skin at the root of a straight beam."""
    return 1.5 * thick * bend / length ** 2


def sideways(length, thick, wide, stiff, stretch):
    """N at the hook that goes with this strain at the root."""
    return wide * thick ** 2 / 6 * stiff * stretch / length


def ramp(friction, degrees):
    """N along the push for each N sideways, on a face at this angle to the push. Infinite if it jams."""
    slope = math.tan(math.radians(min(degrees, 89.999)))
    return (friction + slope) / (1 - friction * slope) if degrees < 90 and friction * slope < 1 else math.inf


def corner(fillet, thick):
    """How much more the real root stretches than the formula says, at worst, by CalculiX. A sharp corner has no limit."""
    return 1.2 if fillet >= thick / 2 else 1.3 if fillet >= thick / 4 else math.inf


def most(work_out, guesses):
    """The guess that, made kind alone, moves the cautious answer most."""
    worst = [cautious for cautious, _ in guesses.values()]
    moved = {what: work_out(*worst[:i], kind, *worst[i + 1:]) for i, (what, (_, kind)) in enumerate(guesses.items())}
    return min(moved, key=moved.get)


def answer(args):
    if args.material.upper() != "PLA":
        raise ValueError("Only PLA is built in: nobody has looked up how far other printed plastics bend. Print a test clip")
    length, thick, wide = lengths(args.beam, 3, "--beam", .4)
    [fillet], [overlap], [play] = (lengths(text, 1, name, 0) for text, name in (
        (args.fillet, "--fillet"), (args.overlap, "--overlap"), (args.play, "--play")))
    if not 1 <= args.lead <= 80 or not 1 <= args.catch <= 90:
        raise ValueError("--lead must be from 1 to 80 degrees and --catch from 1 to 90, measured from the push direction")
    if not 1 <= args.arms <= 20:
        raise ValueError("--arms must be from 1 to 20")
    slip = play if args.arms > 1 else 2 * play  # one hook alone can move away from its catch by the play on both sides
    if overlap <= slip:
        raise ValueError(f"DOES NOT CATCH: {overlap:g} mm of hook in {slip:g} mm of play. Make the hook stick out more")
    if length < 5 * thick:
        raise ValueError(f"Cannot tell: the beam is only {length / thick:.1f} times as long as thick, and this is for 5 or more. "
                         f"Make it at least {5 * thick:g} mm long, or print a test clip")
    if overlap > length / 5:
        raise ValueError(f"Cannot tell: the hook bends more than a fifth of its length, too far for these formulas. "
                         f"Make the beam at least {5 * overlap:g} mm long, or print a test clip")

    def stretch(bend, root):
        return strain(length, thick, bend) * root
    # Pushed to one side of its play, one arm bends by the whole overlap.
    bend, soft = (overlap, overlap - slip), 1 / (1 + GIVES * thick / length)
    limits, root = TAKES[args.layers], (corner(fillet, thick), soft)
    high, low = stretch(bend[0], root[0]), stretch(bend[1], root[1])
    print(f"The root stretches {100 * low:.1f} to " + (f"{100 * high:.1f}%" if high < math.inf else "an unknown %, as its corner is sharp")
          + f". Printed PLA takes {100 * limits[0]:.1f} to {100 * limits[1]:.1f}% once, with layers {args.layers} the beam.")
    if high < limits[0]:
        print(f"SURVIVES being pushed in once: {limits[0] / high:.1f} times to spare even with every guess at its worst.")
    elif low >= limits[1]:
        print("TOO FAR: it breaks or stays bent, even with every guess at its best.")
    else:
        print("CANNOT TELL: it breaks if the guesses are bad. Change it, or print a test clip.")
    if high >= limits[0]:
        changes = [] if fillet >= thick / 2 else [f"round the root by {thick / 2:.2g} mm or more"]
        if args.layers == "across":
            changes.append("print it lying down, layers along the beam")
        over = stretch(bend[0], corner(thick, thick)) / limits[0]  # with a well rounded root
        if over >= 1:
            longer, less = math.ceil(10 * length * math.sqrt(over) + .1) / 10, math.floor(10 * overlap / over - .1) / 10
            changes.append(f"make the beam {longer:g} mm long" + (f" or the overlap {less:g} mm" if less > slip else ""))
        print("To change: " + "; ".join(changes) + ".")
        if fillet < thick / 2 and over >= 1:
            print("That length or overlap counts on the rounded root.")
    print("The guess that matters most for breaking:", most(
        lambda takes, bend, root: stretch(bend, root) / takes,
        {"how far printed PLA stretches": limits, "how much of the play is used up": bend, "how the root is shaped and held": root}) + ".")
    if low < limits[1]:
        def force(bend, root, stiff, friction, tips, face, way):
            tilt = math.degrees(math.atan(1.5 * bend / length)) if tips else 0  # the hook leans as its beam bends
            return args.arms * sideways(length, thick, wide, stiff, stretch(bend, root)) * ramp(friction, max(0, face + way * tilt))
        guesses = {"how much of the play is used up": bend, "how much the root gives": (1.05, soft),
                   "how stiff the print is": STIFF[args.layers], "friction": FRICTION}
        worst, best = zip(*guesses.values())
        # Leaning makes the lead-in steeper and the catch easier.
        for what, face, way in (("Push in", args.lead, 1), ("Pull out", args.catch, -1)):
            # Bending further pushes harder but also leans a steep catch open, so the least can lie anywhere in between.
            least = min(force(bend[1] + (bend[0] - bend[1]) * i / 50, *best[1:], way < 0, face, way) for i in range(51))
            top = force(*worst, way > 0, face, way)
            print(f"{what}: " + ("it does not slide out; something has to break." if least == math.inf else
                                 f"{math.floor(least * 10) / 10:.1f} N or more. It may jam and break instead." if top == math.inf else
                                 f"{math.floor(least * 10) / 10:.1f} to {math.ceil(top * 10) / 10:.1f} N for {args.arms} arm{'s' * (args.arms > 1)}."))
        print("10 N is the weight of 1 kg. The guess that matters most for force:",
              # 45 at most, so that a steep lead-in that jams still leaves numbers to compare
              most(lambda *g: force(*g, True, min(args.lead, 45), 1), guesses) + ".")
    print("Not counted: pushing in many times, staying bent for long (PLA creeps), heat, a crooked push, pulling the beam in two, "
          "room behind the hook to bend into, and a socket that gives. Keep the beam solid: walls, no infill.")
    print("These are the sizes you typed, not read from the model. An estimate: print one clip first.")
