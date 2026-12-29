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
- PLA Basic pulled apart: 39 MPa along layers, 35 across, solid annealed samples [TDS]. Real prints can be far weaker across.
- Compare poses for a real load with the `strength` command.

## Creep (slow sag under steady load)
- PLA parts creep; print settings change how fast [CREEP].
- Safe long-term stress: no source found, test it. Load a sample for days and measure.
- For springs, clamps and always-loaded hooks: lower the stress, or use another material and test.

## Sources
[FDM]: https://www.hubs.com/knowledge-base/how-design-parts-fdm-3d-printing/
[THR]: https://www.hubs.com/knowledge-base/how-assemble-3d-printed-parts-threaded-fasteners/
[ORI]: https://www.hubs.com/knowledge-base/how-does-part-orientation-affect-3d-print/
[INF]: https://www.hubs.com/knowledge-base/selecting-optimal-shell-and-infill-parameters-fdm-3d-printing/
[PMOD]: https://help.prusa3d.com/article/modeling-with-3d-printing-in-mind_164135
[PRUSAMENT]: https://prusament.com/materials/pla/
[TDS]: https://cdn.shopify.com/s/files/1/0380/5149/files/Bambu_PLA_Basic_Technical_Data_Sheet.pdf
[CREEP]: https://pmc.ncbi.nlm.nih.gov/articles/PMC7764475/
