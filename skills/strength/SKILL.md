---
name: strength
description: Find out whether a printed part holds a load, and which print pose is strongest. Use for hooks, brackets, stands, handles, clamps, or when asked if something will hold or why it broke.
---
Needs the `cad` command and a sliced project whose design script also writes a STEP file.
1. Agree on the load: the real weight, times two or three for tugs and knocks. 1 kg is 9.81 N.
2. List the faces: `python3 -m core cad step solve ../Projects/NAME/runs/LATEST/source/FILE.step`. Write the study as `inputs/NAME.json`; the [fea skill](../fea/SKILL.md) explains it. Name each face by its centre, as `"at 30,-46,10"`, not by its ref, which changes with the shape. For PLA use `{"name": "PLA", "E_MPa": 2160, "nu": 0.35, "yield_MPa": 31}`.
3. Hold only what the real object touches, and put the push where it really pushes. A hook on a shelf is held at the front edge and under its back tip, not glued along the whole top. This changes the answer more than anything else.
4. `slice PROJECT --why "..."`, then `strength PROJECT FILE.step NAME.json`, both as bare file names. A new study counts as a change, so write all of them before slicing. Check that it found the faces you meant. Look at `stress.png` in `runs/LATEST/strength/NAME/`: is it bending the way it would in life?
5. text-to-cad's own safety factor ignores layers. Use the table: it shows each pose and whether layers or plastic give way first.
6. Under 3 times: change the pose, thicken the part or round the inside corner it names. Then slice and test again.
7. A part that is meant to bend, such as a clip's arm: it is the distance it bends that is fixed, not the force. Change the force until the movement in the result is the real one, then read the table.
8. A weight that hangs there for months: PLA sags and lets go far below what this says. `search` creep.
9. Tell the owner it is an estimate. For anything that could hurt someone or break something valuable, load a real print first.
