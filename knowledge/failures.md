# Print failures
Use when: a print failed or looks wrong. Change one thing, reprint.
Format: symptom -> likely cause -> first fix.

- Warping, corners lift -> dirty plate, shrink, drafts -> wash plate with dish soap, then bed +5 to 10 C, brim 8 to 10 mm [BWARP]
- First layer not sticking -> grease, wrong plate type in slicer, nozzle too high -> wash, match plate type, run bed leveling [BWARP]
- Elephant foot (flared base) -> soft first layer squashed -> Bambu Studio "Elephant foot compensation" [BELF]; 45 deg chamfer [FDM]
- Stringing, thin hairs between parts -> nozzle hot or wet filament -> dry filament; nozzle -5 to 10 C [PSTR]
- Layer shift -> nozzle hit a warped part or blob, speed mode raised, loose belt/pulley -> stop warping, keep speed mode, check belts [BSHIFT][PSHIFT]
- Spaghetti -> part came off the bed or collapsed -> fix adhesion (bed +5 to 10 C), add brim or support [PSPAG]
- Gaps in top surface -> wrong flow or nozzle size, dirty extruder -> check nozzle setting and extruder, then flow calibration [BCOM]
- Lines printed in mid-air -> overhang or floating feature without support -> reorient, chamfer, or enable support [FDM]
- Drooping loops under an arm although supports were on -> thin tree supports came loose -> normal supports, or a pose that puts the arm on the plate (seen once on an A1, PLA)
- Sagging bridge -> too long, or wrong bridge speed/flow -> support, or tune bridge speed and flow [BCOM]
- Weak or splitting layers -> under-extrusion, too cold, too much cooling -> nozzle +5 C steps, slow down, clear clog [BCOM][PSPLIT]
- Parts fused (print-in-place) -> gap too small in XY or Z -> widen to 0.3 to 0.5 mm per side [PMOD][JLC]
- Holes too small -> normal FDM undersize -> XY hole compensation (half the diameter error) [BXY] or drill [FDM]
- Rough underside on overhang -> past the angle limit -> rotate, chamfer or support [FDM]

See also: [fits.md](fits.md), [orientation.md](orientation.md).

## Sources
[FDM]: https://www.hubs.com/knowledge-base/how-design-parts-fdm-3d-printing/
[PMOD]: https://help.prusa3d.com/article/modeling-with-3d-printing-in-mind_164135
[PSHIFT]: https://help.prusa3d.com/article/layer-shifting_2020
[PSTR]: https://help.prusa3d.com/article/stringing-and-oozing_1805
[PSPAG]: https://help.prusa3d.com/article/spaghetti-monster_1999
[PSPLIT]: https://help.prusa3d.com/article/layers-separation-and-splitting-pla_1806
[BWARP]: https://wiki.bambulab.com/en/filament-acc/filament/print-quality/warping-falling-off-collapsing
[BCOM]: https://wiki.bambulab.com/en/knowledge-sharing/common-print-quality-problem
[BSHIFT]: https://wiki.bambulab.com/en/knowledge-sharing/layer-shifts
[BELF]: https://wiki.bambulab.com/en/software/bambu-studio/parameter/elephant-foot
[BXY]: https://wiki.bambulab.com/en/software/bambu-studio/xy-hole-contour-compensation
[JLC]: https://jlc3dp.com/blog/print-in-place-hinge
