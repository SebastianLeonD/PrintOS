---
name: fit
description: Get parts to fit. Use for joints, holes, screws, hinges, clips, lids, axles, gears, or a part that must fit a real object.
---
1. `search` the joint type, then choose a gap. State whether it is per side or total.
2. Measurements read from a photo are guesses. Ask for a caliper reading of the ones that decide the fit.
3. A hinge or snap clip: first see whether [printed_joints.py](printed_joints.py) will do. Two hinges, one that stays at any angle and one that swings, and two clips with their sockets, in sizes that printed and worked. They suit flat things: its text says what they cannot do. Copy it into `inputs/` and join your shapes to it. It needs the `cad` command. Another size, pose or material needs its own fit test.
4. If a wrong fit would waste a long print, make a fit test first: only the joint, same pose, walls and material, in three to five gaps, each marked with its number. Give it its own `project.json` in a folder `test` inside the object's project, and put it first in the print order.
5. When the owner says which one fits, record it with `note --result`, use that gap in the real part and slice again.
6. A hook that bends to snap in: before printing, run `python3 -m core clip PLA --beam 12,1.2,5 --fillet 0.6 --overlap 0.8 --play 0.15 --lead 30 --catch 45 --arms 2 --layers along`. Beam is length from root to catch, thickness, width; angles are from the push direction; `across` means the beam is printed standing up. Take the sizes from the latest model. For a clip round a pole, `search` "C clip round pole" for the angles.
7. Tell the owner whether it survives, the push and pull range, and the guess that matters most. "Cannot tell" means change it as the command says, or print one clip first. Opening it often, or leaving it bent, is not covered: PLA slowly goes slack under a steady push, so let nothing stay bent.
8. A thread, screw, nut, gear or bearing seat: do not draw it yourself. With Studio installed, `bd_warehouse` comes with `cad`, nothing to install: `from bd_warehouse.thread import IsoThread` (also `MetricTrapezoidalThread`, `PlasticBottleThread`), `.fastener`, `.gear`, `.bearing`. Its sizes are for metal: make one of the two larger or smaller by a gap from `search`, print threads standing up, and try a ring of thread first. No thread or gear has been printed here yet.
