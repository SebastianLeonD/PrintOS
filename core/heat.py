"""Will a printed part get too hot? Steady heat worked out by hand formulas, always as a range.

No simulation on purpose: CalculiX landed between the two ends of these formulas on every plate tried, and it must guess
the air film too, which alone doubles the rise or more. Sources: knowledge/heat.md.
"""
import math

SOFTENS = {"PLA": 54, "PETG": 65}  # C, the lower heat deflection figure on Bambu's data sheets
# Each guess as (cautious, kind).
FILM = (5.9, 20)  # W/m2K, still air plus radiation, from one surface
PLASTIC = (0.10, 0.21)  # W/mK, printed at 15% infill up to solid


def pair(text, low, high, what):
    """Read "5" or "3,6" as (highest, lowest), the cautious one first."""
    try:
        values = [float(v) for v in text.split(",")]
    except ValueError:
        values = []
    if len(values) not in (1, 2) or not all(low <= v <= high for v in values):
        raise ValueError(f"{what} must be one number, or LOW,HIGH, from {low} to {high}. If it is not known, measure it first")
    return max(values), min(values)


def lengths(text, count, what, low=1):
    try:
        values = [float(v) for v in text.split(",")]
    except ValueError:
        values = []
    if len(values) != count or not all(low <= v <= 500 for v in values):
        raise ValueError(f"{what} needs {count} length{'s' * (count > 1)} from {low} to 500 mm" + ", separated by commas" * (count > 1))
    return values


def box(watts, size, wall, film, plastic, all_faces):
    """Degrees above the room of (the air inside, the inside of the wall) in a closed box. Sizes in mm."""
    def area(x, y, z):
        faces = sorted((x * y, y * z, x * z))
        return (2 * sum(faces) - (0 if all_faces else faces[-1])) / 1e6
    outside, inside = area(*size), area(*(v - 2 * wall for v in size))
    skin = watts / (film * outside)
    through = watts * wall / 1000 / (plastic * math.sqrt(inside * outside))
    return skin + through + watts / (film * inside), skin + through


def bessel_k1(x):
    return sum(math.exp(-x * math.cosh(u / 100)) * math.cosh(u / 100) for u in range(1, 1500)) / 100 + math.exp(-x) / 200


def bessel_i1(x):
    return sum(math.exp(x * math.cos(a)) * math.cos(a) for a in ((i + .5) * math.pi / 400 for i in range(400))) / 400


def spot(watts, radius, edge, wall, film, plastic):
    """Degrees above the room in the middle of a heated disc on a thin round plate that cools by film. Sizes in mm."""
    fade = math.sqrt(film / (plastic * wall / 1000)) / 1000  # 1/mm: how fast the heat dies away sideways
    r, e = fade * radius, fade * edge
    spread = r * (bessel_k1(r) - bessel_i1(r) * bessel_k1(e) / bessel_i1(e))
    return watts / (math.pi * radius ** 2 / 1e6) / film * (1 - spread)


def hottest_in_box(size, wall, watts, room, film, plastic, kind):
    air, plastic_inside = box(watts, size, wall, film, plastic, all_faces=kind)
    # The wall is cooler than the air inside, but nobody knows by how much right above the source. So cautiously: as hot.
    return room + (plastic_inside if kind else air)


def hottest_at_spot(plate, radius, wall, watts, room, film, plastic, kind):
    # Cautious: only the far side cools, the nearest edge is all round, and all heat crosses the full wall.
    edge = math.sqrt(plate[0] * plate[1] / math.pi) if kind else min(plate) / 2
    across = 0 if kind else watts / (math.pi * radius ** 2 / 1e6) * wall / 1000 / plastic
    return room + across + spot(watts, radius, edge, wall, film * (2 if kind else 1), plastic)


def answer(args):
    name = args.material.upper()
    if name in SOFTENS:
        limit = SOFTENS[name]
    else:
        try:
            limit = float(args.material)
        except ValueError:
            limit = 0
        if not 30 <= limit <= 300:
            raise ValueError(f"Unknown when {args.material} softens. Give PLA, PETG, or the lowest heat deflection "
                             "temperature in C on the filament's data sheet")
    watts = pair(args.watts, 0.001, 1000, "--watts")
    room = pair(args.room, -40, 150, "--room")
    [wall] = lengths(args.wall, 1, "--wall", 0.4)
    if args.box:
        if args.touch:
            raise ValueError("--touch goes with --plate: the largest piece of wall centred on the hot spot")
        size = lengths(args.box, 3, "--box")
        if min(size) <= 2 * wall:
            raise ValueError("The walls fill the whole box. --box takes the outside size")

        def hottest(*guess):
            return hottest_in_box(size, wall, *guess)
        last = "which faces are free: one large face may be blocked"
    else:
        if not args.touch:
            raise ValueError("--plate needs --touch, the width in mm of the spot where the heat goes in")
        plate, [touch] = lengths(args.plate, 2, "--plate"), lengths(args.touch, 1, "--touch")
        if touch > min(plate):
            raise ValueError("The hot spot is wider than the plate")

        def hottest(*guess):
            return hottest_at_spot(plate, touch / 2, wall, *guess)
        last = "whether one side or both can cool"
    guesses = {"the heat in watts": watts, "the room temperature": room, "how well air carries heat away": FILM,
               "how well the printed plastic conducts": PLASTIC, last: (False, True)}
    worst = [cautious for cautious, _ in guesses.values()]
    high, low = hottest(*worst), hottest(*(kind for _, kind in guesses.values()))
    if not math.isfinite(high) or not math.isfinite(low):
        raise ValueError("No answer: the sum did not come out")
    high, low = math.ceil(high), math.floor(low)
    print(f"Hottest plastic: between {low} and {high} C. It softens from about {limit:g} C.")
    print("Where: " + ("the inside of the walls, most of all above the heat source" if args.box else "the middle of the hot spot"))
    if high < limit:
        print(f"Should stay stiff: {limit - high:g} C to spare even with every guess at its worst.")
    elif low >= limit:
        print("TOO HOT, even with every guess at its best.")
    else:
        print("CANNOT TELL: it softens if the guesses are bad. Treat it as too hot until measured.")
    # From the worst case, let one guess at a time be kind.
    drops = {what: hottest(*worst) - hottest(*worst[:i], kind, *worst[i + 1:]) for i, (what, (_, kind)) in enumerate(guesses.items())}
    print("The guess that matters most:", max(drops, key=drops.get) + f" ({max(drops.values()):.0f} C of the range).")
    for what, (a, b) in (("watts", watts), ("room", room)):
        if a == b:
            print(f"--{what} was taken as exact. Give LOW,HIGH if it is not measured.")
    if name not in SOFTENS:
        print("How well this plastic conducts was not looked up: PLA, PETG and ABS figures were used.")
    print("Not counted: sun, " + ("vents, a cupboard or a second blocked face, and anything hot that touches the wall or sits "
                                 "close to it (use --plate for that)." if args.box else
                                 "other heat sources, and the edge if the spot is not in the middle."))
    print("These are the sizes you typed, not read from the model. An estimate: measure the first print while it runs.")
