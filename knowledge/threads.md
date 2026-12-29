# Threads, screws and inserts
Use when: something screws on or in, a cap or adapter must fit a bought thread, or a screw goes into or through plastic.

## Which thread is it
Measure the outside of the male thread and count the threads over 10 mm; pitch = 10 / count. Male threads measure a little under these.
- Metric coarse, pitch mm: M3 0.5, M4 0.7, M5 0.8, M6 1.0, M8 1.25, M10 1.5, M12 1.75 [ISO]
- Water and gas pipe, G (BSP), outside / pitch mm: G1/4 13.16/1.337, G3/8 16.66/1.337, G1/2 20.96/1.814, G3/4 26.44/1.814, G1 33.25/2.309 [BSP]
- US garden hose: 27.0 / 2.21 mm, not the same as G3/4 [GHT]. Lamp bases: E14 14 / 2.82, E27 27 / 3.62 mm [EDI]
- Drink bottles: PCO-1881 27.4 / 2.7 mm, older PCO-1810 pitch 3.18 (one blog) [PCO]. Tap aerators, male: M24x1, M21.5x1 and smaller [AER]

## Printed threads
- Printed threads: avoid below M5; run the screw in and out a few times before assembly [THR]
- Wall around a threaded hole: at least the screw diameter (M5 -> 5 mm) [THR]
- Self-tapping screw: pilot for 75 to 80% thread engagement, or screw maker's figure; for repeated assembly use inserts or nuts [THR]
- Gap between printed threads: nobody seems to have measured it. Print a short ring in three gaps first, 0.1, 0.2 and 0.3 mm per side.

## Screws through the part, into a wall or a nut
- Hole for a 4 mm wood screw or M4: 4.5 mm [M4]. Other metric sizes: M3 3.4, M5 5.5, M6 6.6 (ISO 273, medium).
- Countersunk head, 90 degrees, across: wood screw 4 mm 7.5, 5 mm 9.2 (DIN 7997) [WOOD]; M4 up to 8.4 (ISO 7046) [M4]. Draw the cone 0.5 mm wider.
- Choose the screw by the wall and its plug, and tighten by hand: a countersunk head wedges the plastic apart.

## Screws straight into PLA
- Hole in the drawing, mm, for M2 / M2.5 / M3 / M4: upright 1.84 / 2.30 / 2.72 / 3.55, lying 2.10 / 2.50 / 2.90 / 3.75. From a Bambu forum guide without its test data [BSCREW]
- M3 straight into a 2.7 mm hole in solid PLA held 142 kg of pull, nearly as much as an insert, but stripped at about 1 Nm; inserts took 3 to 4 [PULLOUT]. Use inserts where a screw comes out often.

## Heat-set inserts
- M3: 4.0 mm hole in the drawing held most [INS]. Other sizes: the maker's table, then test one hole.
- Blind hole about 1 mm deeper than the insert; straight, not tapered; chamfer normally not needed [CNCK]
- Iron 10 to 20 C above print temperature (PLA about 225 C) [CNCK]
- Melt in about 90%, press the rest with a flat tool, hold until it sets [CNCK]

## Sources
[THR]: https://www.hubs.com/knowledge-base/how-assemble-3d-printed-parts-threaded-fasteners/
[CNCK]: https://www.cnckitchen.com/blog/tipps-amp-tricks-fr-gewindeeinstze-im-3d-druck-3awey
[ISO]: https://en.wikipedia.org/wiki/ISO_metric_screw_thread
[WOOD]: https://www.fasten.it/en/norms/norm/din_7997
[M4]: https://mlc.org.uk/guides/m4-screw-dimensions
[BSP]: https://en.wikipedia.org/wiki/British_Standard_Pipe
[GHT]: https://en.wikipedia.org/wiki/Garden_hose_thread
[EDI]: https://en.wikipedia.org/wiki/Edison_screw
[PCO]: https://alpaco.it/blog/pet-bottle-thread-sizes/
[AER]: https://www.neoperl.com/global/en/oem/products/faucet-aerators/threaded-aerators
[BSCREW]: https://forum.bambulab.com/t/how-to-design-screw-holes-for-3d-printing/217352
[INS]: https://www.cnckitchen.com/blog/are-our-heat-set-insert-datasheets-wrong
[PULLOUT]: https://www.cnckitchen.com/blog/threaded-inserts-for-3d-prints-cheap-vs-expensive
