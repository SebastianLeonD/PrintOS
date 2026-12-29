---
name: motion
description: Find out whether moving parts hit each other or come too close anywhere in the whole movement. Use for hinges, lids, sliders, drawers, gears and anything that turns or slides, before printing it.
---
Needs the `cad` command and a sliced project whose design script holds the parts and their joints.
1. In the design script, write one `@model` function that returns the whole mechanism, built from the same parts as the STL, each with its own label. Join them as the [cad skill](../cad/references/kinematics.md) explains: `RevoluteJoint` to turn, `LinearJoint` to slide, `gear_pair` for gears. Measuring curved gears takes minutes, so let them turn one or two teeth. Give each joint the travel the real thing has as its limits.
2. `slice PROJECT --why "..."`, then `motion PROJECT FILE.py FUNCTION`. It moves each joint through its whole travel, the others as built.
3. Check that it names every joint and moved the parts you meant. Look at the list of parts no joint moves.
4. The smallest gap wanted is 0.2 mm per side, which moved freely on our A1 for upright parts printed apart. `search` the gap for other cases, such as parts printed together, and pass it as `--gap 0.4`.
5. HIT and TOO CLOSE name the two parts, the place and the stretch of the movement. Change the design there, slice and test again.
6. Contact only where parts are meant to rest, such as a closed lid, is fine if the stretch is just that end. The command still says no: tell the owner why it is fine, or start the joint's limits just clear of it and say so.
7. Two joints moved together, such as a lid opened while a drawer is out, are only checked if a second `@model` is built in that position. A joint that closes a loop and a coupling that carries one joint on another are refused, not checked.
8. It compares drawn shapes. It does not simulate force, friction or flexing, so a snap that must bend shows as a hit. For a first moving joint, still print a fit test.
