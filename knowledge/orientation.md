# Orientation and supports
Use when: choosing how a part sits on the bed, or deciding on supports, bridges or splitting.

## Pick the pose in this order
1. Load: tension and bending along layers, never pulling layers apart [ORI].
2. Critical holes and faces: hole axis vertical avoids support inside [FDM].
3. Least support, then largest stable bed contact, then looks and time.
Compare sliced time and material before choosing.

## Layer direction strength
- Z (across layers) is weaker. Sources disagree a lot:
  4 to 5 times weaker in general [ORI]; Bambu PLA Basic 35 MPa XY vs 31 MPa Z
  (ideal coupons: 100% infill, dried/annealed) [TDS]; PLA on another printer about 40 across, 60 lying [TEMP]. Design for the weak figure; test loaded parts.
- Tearing between layers: rotate so the load runs in XY, fillet the corner, add walls [ORI].
  Print settings: see [failures.md](failures.md) "weak layers".

## Overhang (angle measured from vertical)
- Safe without support: 45 degrees [FDM]
- Bambu PLA Basic: up to 55 degrees [TDS]. Some Prusa printers claim 75 [PMOD]; do not assume that on A1.
- Bed-side edges: chamfer 45 degrees, not fillet (a fillet starts as a steep overhang) [PMOD]

## Bridges
- Clean surface: under 5 mm [FDM].
- Bambu PLA Basic maximum: 30 mm [TDS]; expect sag, test it.
- Bridge needs support at both ends; a one-ended ledge is an overhang (plain geometry).

## Supports
- Worth it when an overhang is past the limit and rotating or splitting cannot fix it.
- Cost: marks on the supported face, material, removal [FDM].
- Avoid inside closed cavities and small horizontal holes (hard to remove) [FDM].

## Splitting a part
- Split to remove support or to give each piece its own strong direction [PMOD][FDM].
- Join by glue [FDM], pins, dovetail or screws (joints.md). Keep the joint out of peak stress.
- Also split if it exceeds the A1 bed, 256 x 256 x 256 mm [BFAQ].

## Sources
[TEMP]: https://www.cnckitchen.com/blog/the-influence-of-extrusion-temperature-on-layer-adhesion
[FDM]: https://www.hubs.com/knowledge-base/how-design-parts-fdm-3d-printing/
[ORI]: https://www.hubs.com/knowledge-base/how-does-part-orientation-affect-3d-print/
[PMOD]: https://help.prusa3d.com/article/modeling-with-3d-printing-in-mind_164135
[TDS]: https://store.bblcdn.com/s6/default/998fb7f07b4a42cd8b1291385043f4c0/Bambu_PLA_Basic_Technical_Data_Sheet_bf3411ce-be39-4db7-9669-1b4671d2196b.pdf
[BFAQ]: https://wiki.bambulab.com/en/a1/manual/faq
