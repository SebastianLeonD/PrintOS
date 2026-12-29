---
name: heat
description: Estimate whether a printed part gets hot enough to soften. Use for electronics boxes, lamp and LED parts, chargers, power supplies, anything near a heater or in a car, or when asked if a print will melt, sag or warp in use.
---
1. Find the heat in watts. Everything a circuit in the box takes in and does not send out becomes heat: measure at the plug or USB meter, or use the label as the high end. Not known: say so and measure, never invent it. Give LOW,HIGH.
2. Heat loose in a closed box: `python3 -m core heat PLA --watts 2,4 --room 18,30 --wall 2 --box 100,70,40`. Outside sizes, from the latest model.
3. Something hot touches or nearly touches the plastic, such as an LED or a voltage regulator: `... --plate 60,60 --touch 20`. The plate is the largest piece of that wall centred on the spot. Inside a box, also run step 2 and add its rise to `--room`.
4. If the thing's own temperature is known, skip the sum: plastic touching it gets that hot.
5. Not PLA or PETG: give the lowest heat deflection temperature from the filament's data sheet instead of a name.
6. Tell the owner the range, the verdict and the guess that matters most. "Cannot tell" means no: add vents, a bigger box or an air gap, choose PETG, or measure that guess.
7. Sun, a parked car, a bulb's glow and hot air from a heater are not worked out. Read `knowledge/heat.md`. For mains power, or anything that could start a fire, a good number is not enough: say so.
8. After the first print, have the owner measure it warm after an hour or more, and record it with `note --result`.
