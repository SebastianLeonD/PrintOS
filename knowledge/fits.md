# Fits and clearances
Use when: choosing a tolerance or clearance for parts that must press, slide, turn or print together.

"Per side" = gap on each face (radial). "Total" = hole diameter minus pin diameter (= 2 x per side).
No universal values exist: printer, filament and pose change them [SNAP]. Always run the coupon first.

## Measured gaps: one A1, 0.4 mm nozzle, generic white PLA
Upright 8 mm pin in upright holes 10 mm deep, 0.2 mm layers, 4 walls, no hole compensation, tried by hand. One print, so use it to start and still test.
- Press fit, stays put: 0.05 mm per side goes in only with a hard push.
- Snug, removable by hand: 0.10 mm per side. Tight the first times, then little force in and out, probably because the surfaces wear in. Push a new fit in and out a few times before judging it.
- Sliding, close: 0.15 mm per side slides and scrapes all round.
- Moving freely: 0.20 mm per side, already loose. 0.30 and more visibly wobbles.
- The plate end of the 0.05 mm hole was clearly tighter than the top, even with a 0.8 mm flare. Give mating edges at the plate extra room, and try fits from both ends.
- Holes lying on their side, same pin, 10 mm deep: 0.10 mm per side goes in and out with very little force, 0.15 slides freely, 0.20 and 0.30 show a gap. So use the upright numbers there too, or one step tighter.
  Their top edge comes out slightly chipped. Where it shows or guides something, make the top a point (teardrop).
- Hinges and clips printed on this printer: [joints.md](joints.md). Not covered: other filament, other sizes.
- The slicer keeps gaps to within 0.01 mm of the drawing (13 gaps looked up in its print path). A tighter fit than drawn comes from the plastic, so change the drawing, not the slicer.

## Starting values (FDM)
- Press fit, printed to printed: no source found, test it. Coupon 0.0 to 0.15 mm per side.
- Snug, removable by hand: no source found, test it. Coupon 0.1 to 0.25 mm per side.
- Sliding / moving parts: at least 0.3 mm (source does not say per side or total; treat as total, then test) [PMOD]
- Loose, interlocking joints: 0.5 mm tolerance (per side or total not stated) [INT]
- Snap fit: 0.5 mm clearance (per side or total not stated) [SNAP]
- Printed pocket for a hex nut, loose: 0.2 mm total = 0.1 mm per side [THR]
- Print-in-place moving gap: 0.3 mm [PMOD] to 0.5 mm [JLC], surface to surface (per side). Test it.

## Magnets (extra on diameter = total) [MAG]
- Tight press +0.1 mm; normal +0.2 mm; glued +0.4 mm. Hole depth = magnet height + 0.2 mm.

## Holes and pins
- Vertical-axis holes print undersize; small holes suffer most [FDM].
- Critical diameter: print under, then drill to size [FDM].
- Or set Bambu Studio "XY hole compensation": enter half the measured diameter error [BXY].
  Do this OR enlarge the CAD hole, not both.
- Pins under 5 mm diameter are weak: fillet the base, or use a metal pin in a printed hole [FDM].
- Horizontal holes sag at the top: make the top a point (teardrop) or drill it to size.
- Bed-face edges flare (elephant foot): 45 degree chamfer on every mating edge there [FDM].

## Fit test (coupon)
1. Same filament, printer, layer height, walls and print direction as the real part.
2. One small block with 5 holes or slots, per-side gap 0.05, 0.10, 0.15, 0.20, 0.30 mm; one matching pin.
   Label each with its gap. For moving parts add 0.4 and 0.5 mm.
3. Cool fully, then try. Pick the tightest gap that does the job; write it down with filament and pose.
4. Repeat after changing filament, nozzle, plate or printer.

## Sources
[FDM]: https://www.hubs.com/knowledge-base/how-design-parts-fdm-3d-printing/
[SNAP]: https://www.hubs.com/knowledge-base/how-design-snap-fit-joints-3d-printing/
[INT]: https://www.hubs.com/knowledge-base/how-design-interlocking-joints-fastening-3d-printed-parts/
[THR]: https://www.hubs.com/knowledge-base/how-assemble-3d-printed-parts-threaded-fasteners/
[PMOD]: https://help.prusa3d.com/article/modeling-with-3d-printing-in-mind_164135
[BXY]: https://wiki.bambulab.com/en/software/bambu-studio/xy-hole-contour-compensation
[MAG]: https://printago.io/guides/how-to-add-magnet-holes-to-a-3d-print
[JLC]: https://jlc3dp.com/blog/print-in-place-hinge
