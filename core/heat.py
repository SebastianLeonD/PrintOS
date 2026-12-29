"""Will a printed part get too hot? Steady heat worked out by hand formulas, always as a range.

No simulation on purpose: CalculiX landed between the two ends of these formulas on every plate tried, and it must guess
the air film too, which alone doubles the rise or more. Sources: knowledge/heat.md.
"""
import math

SOFTENS = {"PLA": 54, "PETG": 65}  # C, the lower heat deflection figure on Bambu's data sheets
PLASTIC = (0.10, 0.21)  # W/mK, printed at 15% infill up to solid, as (cautious, kind)
DOWN, SIDE = 0.59, 1.42  # still air under a warm face that looks down, and along an upright one, the best there is
GLOW = (0.90, 0.97)  # emissivity of plastics, as (cautious, kind)
SHARE = (0.95, 1)  # formulas like these promised up to 3.5% more cooling than a flow simulation of small boxes found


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


def film(rise, room, still, sees, glow, length):
    """W/m2K from a face this many degrees above the room: moving air plus radiation. Length in mm."""
    cold, warm = room + 273, room + rise + 273
    return still * (rise / length * 1000) ** .25 + sees * glow * 5.67e-8 * (warm * warm + cold * cold) * (warm + cold)


def solve(carried, watts):
    """The rise at which this much heat is carried away. More rise always carries more."""
    low, high = 0, 1
    while carried(high) < watts:
        high *= 2
    for _ in range(50):
        middle = (low + high) / 2
        low, high = (middle, high) if carried(middle) < watts else (low, middle)
    return high


def box(watts, room, size, wall, air, plastic, free):
    """Degrees above the room of (the air inside, the inside of the wall) in a closed box. Sizes in mm.

    air: False for the worst still air, True for the best. free: whether all six faces cool. If not, the largest is
    blocked, the one opposite looks down, and what blocks it also takes half the view of the other four.
    """
    def faces(x, y, z):
        *small, large = sorted((x * y / 1e6, y * z / 1e6, x * z / 1e6))
        return large * (2 if free else 1), 2 * sum(small)

    def carried(rise, cold, size):
        large, small = faces(*size)
        length = min(size) if air else max(size)
        return SHARE[air] * rise * (large * film(rise, cold, SIDE if air else DOWN, 1, GLOW[air], length)
                                    + small * film(rise, cold, SIDE, 1 if free else .5, GLOW[air], length))
    inner = [v - 2 * wall for v in size]
    skin = solve(lambda rise: carried(rise, room, size), watts)
    through = watts * wall / 1000 / (plastic * math.sqrt(sum(faces(*size)) * sum(faces(*inner))))
    # Inside, the source glows at the walls as if it were only as hot as the air. It is hotter, so this is cautious.
    wall_rise = skin + through
    return wall_rise + solve(lambda rise: carried(rise, room + wall_rise, inner), watts), wall_rise


def spot(watts, radius, edge, wall, plastic, cooling):
    """Degrees above the room in the middle of a heated disc on a thin round plate, worked out ring by ring. Sizes in mm.

    cooling: W/m2K for a rise, both sides together.
    """
    ends = [radius * i / 100 for i in range(101)]
    if edge > radius * 1.001:
        ends += [radius * (edge / radius) ** (i / 200) for i in range(1, 201)]
    area = [math.pi * (b * b - a * a) / 1e6 for a, b in zip(ends, ends[1:])]
    middle = [(a + b) / 2 for a, b in zip(ends, ends[1:])]
    link = [2 * math.pi * plastic * wall / 1000 / math.log(b / a) for a, b in zip(middle, middle[1:])] + [0]
    source = [watts * a / sum(area[:100]) if i < 100 else 0 for i, a in enumerate(area)]
    rises = [1] * len(area)
    for _ in range(200):
        # What a ring takes in, it gives to the air and to the next ring: eliminate outwards, then fill in inwards.
        ahead, own, left, last = [], [], 0, (0, 0)
        for a, rise, out, heat in zip(area, rises, link, source):
            pivot = cooling(rise) * a + out + left * (1 - last[0])
            last = out / pivot, (heat + left * last[1]) / pivot
            ahead.append(last[0])
            own.append(last[1])
            left = out
        found = [own[-1]]
        for a, o in zip(ahead[-2::-1], own[-2::-1]):
            found.append(o + a * found[-1])
        found.reverse()
        if abs(found[0] - rises[0]) < 1e-6 * found[0]:
            return found[0]
        # A small step each time: glow grows so fast with heat that whole steps overshoot.
        rises = [max(r ** .7 * f ** .3, 1e-9) for r, f in zip(rises, found)]
    raise ValueError("No answer: the sum did not settle")


def hottest_in_box(size, wall, watts, room, air, plastic, free, even):
    inside, skin = box(watts, room, size, wall, air, plastic, free)
    # The wall is cooler than the air inside, but nobody knows by how much right above the source. So cautiously: as hot.
    return room + (skin if even else inside)


def hottest_at_spot(plate, radius, wall, watts, room, air, plastic, free):
    def cooling(rise):
        if air:
            one = film(rise, room, SIDE, 1, GLOW[1], 2 * radius)
        else:  # the worse of looking down with a clear view, and upright with something blocking half the view
            one = min(film(rise, room, DOWN, 1, GLOW[0], max(plate)), film(rise, room, SIDE, .5, GLOW[0], max(plate)))
        return SHARE[air] * one * (2 if free else 1)
    # Cautious: only the far side cools, the nearest edge is all round, and all heat crosses the full wall.
    edge = math.sqrt(plate[0] * plate[1] / math.pi) if free else min(plate) / 2
    across = 0 if free else watts / (math.pi * radius ** 2 / 1e6) * wall / 1000 / plastic
    return room + across + spot(watts, radius, edge, wall, plastic, cooling)


def answer(args):
    name = args.material.upper()
    if name in SOFTENS:
        limit = SOFTENS[name]
    else:
        try:
            limit = float(args.material)
        except ValueError:
            limit = 0
        if not 30 <= limit <= 180:  # nozzle temperatures start near 190
            raise ValueError(f"Unknown when {args.material} softens. Give PLA, PETG, or the lowest heat deflection "
                             "temperature in C on the filament's data sheet, not the nozzle temperature")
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
        last = {"whether all six faces are free": (False, True), "how much hotter the wall gets right above the source": (False, True)}
    else:
        if not args.touch:
            raise ValueError("--plate needs --touch, the width in mm of the spot where the heat goes in")
        plate, [touch] = lengths(args.plate, 2, "--plate"), lengths(args.touch, 1, "--touch")
        if touch > min(plate):
            raise ValueError("The hot spot is wider than the plate")

        def hottest(*guess):
            return hottest_at_spot(plate, touch / 2, wall, *guess)
        last = {"whether one side or both can cool, and how evenly": (False, True)}
    guesses = {"the heat in watts": watts, "the room temperature": room, "how well air carries heat away": (False, True),
               "how well the printed plastic conducts": PLASTIC} | last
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
    print("Assumes at least 15% infill: emptier or hollow walls run hotter.")
    print("These are the sizes you typed, not read from the model. An estimate: measure the first print while it runs.")
