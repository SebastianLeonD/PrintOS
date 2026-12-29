# Joints, fasteners and motion
Use when: designing snap fits, dovetails, hinges, threads, inserts, magnets, axles or gears.
Clearances and magnet holes: [fits.md](fits.md).
## Snap fit
- Measured, one A1, white PLA, two arms 12 x 1.2 x 5 mm lying flat, 0.15 mm play, both faces sloped (catch 45 degrees): hooks of 0.5, 0.8 and 1.2 mm
  all click in, none was reported cracked, and all come out by hand. 0.5 lets go at a very slight pull, 0.8 a little later, 1.2 needs a firm pull.
  Use that slope for lids that open often, with a hook of 0.8 to 1.2 mm. To stay shut, make the catch face steeper, not the hook bigger: 1.2 is already near what PLA takes.
- 0.5 mm clearance for FDM (per side or total not stated); beam 1 mm+ thick at the root,
  hook overlap 1 mm+, width 5 mm+ [SNAP]
- Will the hook survive, and how hard does it push: `clip` command, [clips.md](clips.md).
- Print the beam flat, layers along it [ORI]. Fillet the root; add walls or infill there [INF]

## Dovetail / sliding joint
- Start 0.5 mm tolerance (per side or total not stated) [INT], then coupon (fits.md).
- Flank angle: no source found, test it. Keep flanks within your overhang limit (orientation.md).

## Hinges
- Measured, one A1, white PLA, printed in one piece lying flat, 8 mm barrel on 45 degree cones, more room at the plate (gap + 0.6 mm):
  0.2 mm all round was stuck, broke loose by hand, then stays at any angle (a lid that holds itself open). 0.3 and 0.4 mm swing freely and drop. All turned both ways.
  One print each. How long the 0.2 mm one keeps its grip is not known.
- Print-in-place: 0.3 to 0.5 mm per side [PMOD][JLC]; gap needed in XY and in Z [JLC].
- Living hinge: 0.3 to 0.8 mm thick, at least 2 layers, 5 mm+ long (sources differ) [LIV]
  PLA cycle life: no source found, test it. Prefer a pin hinge for repeated use.

## Threads and screws
- Printed threads: avoid below M5; run the screw in and out a few times before assembly [THR]
- Wall around a threaded hole: at least the screw diameter (M5 -> 5 mm) [THR]
- Self-tapping screw: pilot for 75 to 80% thread engagement, or screw maker's figure; for repeated assembly use inserts or nuts [THR]

## Heat-set inserts
- Hole diameter: use the insert maker's table [THR]; then test one hole.
- Blind hole about 1 mm deeper than the insert; straight, not tapered; chamfer normally not needed [CNCK]
- Iron 10 to 20 C above print temperature (PLA about 225 C) [CNCK]
- Melt in about 90%, press the rest with a flat tool, hold until it sets [CNCK]

## Magnets, axles, gears
- Magnet hole sizes: [fits.md](fits.md). Mark polarity before gluing.
- Axle: metal rod beats a printed pin under 5 mm [FDM]. Running gap: [fits.md](fits.md), sliding.
- Print gears flat, axis vertical, so teeth are not split across layers [ORI]
- Smallest module and backlash on a 0.4 mm nozzle: no source found, test it.

## Sources
[FDM]: https://www.hubs.com/knowledge-base/how-design-parts-fdm-3d-printing/
[SNAP]: https://www.hubs.com/knowledge-base/how-design-snap-fit-joints-3d-printing/
[INT]: https://www.hubs.com/knowledge-base/how-design-interlocking-joints-fastening-3d-printed-parts/
[THR]: https://www.hubs.com/knowledge-base/how-assemble-3d-printed-parts-threaded-fasteners/
[ORI]: https://www.hubs.com/knowledge-base/how-does-part-orientation-affect-3d-print/
[INF]: https://www.hubs.com/knowledge-base/selecting-optimal-shell-and-infill-parameters-fdm-3d-printing/
[LIV]: https://www.hubs.com/knowledge-base/how-design-living-hinges-3d-printing/
[PMOD]: https://help.prusa3d.com/article/modeling-with-3d-printing-in-mind_164135
[CNCK]: https://www.cnckitchen.com/blog/tipps-amp-tricks-fr-gewindeeinstze-im-3d-druck-3awey
[JLC]: https://jlc3dp.com/blog/print-in-place-hinge
