# Strength
Use when: a part must carry load, hold a screw, bend, or live somewhere warm.

## Walls before infill
- Outer shells carry bending; add walls and fix orientation before adding infill [ORI].
- 0.4 mm nozzle wall thickness is about: 1 line 0.45, 2 lines 0.9, 3 lines 1.35, 4 lines 1.8 mm [PMOD]
  (Prusa line widths; slicer profiles differ.)
- Thinner than one line does not print [PMOD].
- Load-bearing start: 4 walls. This is a design choice, not a sourced number; test it.

## Infill
- Common default 18 to 20% [INF].
- 25 -> 50% infill: about 25% stronger; 50 -> 75%: only about 10% more (rough guide) [INF]
- Screws drilled into the part: 50% or more [INF]
- Snap-fit and thin features: more infill or walls at the root [INF]
- Patterns: triangle or honeycomb over rectangular for strength [INF]; gyroid with thick walls also good [ORI].
  Best pattern depends on load direction: test it.

## Making it lighter
- First less infill, then a thinner part. Cut-out bracing seldom pays: every edge costs walls. Computed for a 150 x 40 mm PLA arm at 40% infill: braced 33.8 g and 74 min, plain thinner plate 32.5 g and 54 min, bending almost the same.
- Bracing does pay in long parts printed solid: 1.45 times as stiff as a plate of equal weight. Under about 40 mm it rarely does.
- Computed with CalculiX, not printed. Check the thinner part with `strength`.

## Shape
- Fillet inside corners and pin roots to spread stress [FDM]. Radius: no source found, test it.
- Stiffness rises far faster with height in the bending direction (cube of height, beam geometry):
  a rib or taller section beats more infill.
- Screw bosses: wall at least the screw diameter [THR].

## PLA heat limits (Bambu PLA Basic) [TDS]
- Glass transition 60 C. Heat deflection 57 C at 0.45 MPa, 54 C at 1.8 MPa.
- Prusament PLA: loses strength above 60 C [PRUSAMENT]
- Not for a parked car, near heaters or hot liquids. Outdoors is a poor fit (UV, heat) [PRUSAMENT].

## Pose and load
- PLA Basic pulled apart: 35 +- 4 MPa along layers, 31 +- 3 across, solid annealed samples [TDS]. Real prints can be far weaker across.
- Compare poses for a real load with the `strength` command.

## Creep (slow sag under steady load)
- PLA parts creep. Held bent for 170 h at 20 C, one solid bar lost over 40% of its stiffness and was still moving [CREEP].
- Safe long-term stress: no source found, test it. A strength answer is for one steady push, not for months.
  One paper has printed PLA breaking within 3 h at 15 MPa, but its creep rates cannot be right, so it is not used here. Load a sample for days and measure.
- For springs, clamps and always-loaded hooks: lower the stress, or use another material and test.

## Load that comes and goes
- Solid printed PLA pulled again and again: a proposed design curve puts the safe pull at about 10% of its strength for 2 million times,
  meant to hold for at least 95% of parts. That end is worked out beyond the tests, not seen [FAT]. Our sums from its curve: 60% for 100 times, 40% for 1,000, 26% for 10,000. Flat samples, so not for layers pulled apart.

## Sources
[FDM]: https://www.hubs.com/knowledge-base/how-design-parts-fdm-3d-printing/
[THR]: https://www.hubs.com/knowledge-base/how-assemble-3d-printed-parts-threaded-fasteners/
[ORI]: https://www.hubs.com/knowledge-base/how-does-part-orientation-affect-3d-print/
[INF]: https://www.hubs.com/knowledge-base/selecting-optimal-shell-and-infill-parameters-fdm-3d-printing/
[PMOD]: https://help.prusa3d.com/article/modeling-with-3d-printing-in-mind_164135
[PRUSAMENT]: https://prusament.com/materials/pla/
[TDS]: https://store.bblcdn.com/s6/default/998fb7f07b4a42cd8b1291385043f4c0/Bambu_PLA_Basic_Technical_Data_Sheet_bf3411ce-be39-4db7-9669-1b4671d2196b.pdf
[CREEP]: https://arxiv.org/html/2302.11240v2
[FAT]: https://eprints.whiterose.ac.uk/id/eprint/133457/1/1-s2.0-S2452321618300076-main.pdf
