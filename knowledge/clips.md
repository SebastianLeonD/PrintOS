# Clips
Use when: a snap hook must bend in, click and hold. Command: `clip`. Shapes and sizes to start from: [joints.md](joints.md).

## Formulas for a straight beam held at its root
- Strain at the root = 1.5 x thickness x bend / length^2; sideways force = width x thickness^2 x stiffness x strain / (6 x length) [EQ][BAYER]
- Push or pull = sideways force x (friction + tan angle) / (1 - friction x tan angle), angle from the push direction [EQ][BAYER].
  A steep face can make that endless: the hook then holds until something breaks.
- A root on the edge of a thin part gives way: at length 5 x thickness, half the strain [EQ], so half the force too. `clip` lets that fade with length (our own scaling).

## How far printed PLA bends once, strain
- Layers along: broke at 2.0 to 2.4% when pulled [PULL]; group averages 3.4 to 6.2% when bent, in tests that stopped near 5% [BEND]. `clip` uses 2.0 to 6.2%.
- Layers across the beam: 0.5 to 1.6% when bent [BEND]. Printing the beam standing up costs about three quarters of it.
- Bambu's sheet says 12.2% along and 7.5% across, for solid annealed samples [TDS]. Far above the others, so not relied on.
- Repeated use: a plastics maker allows 60% of the one-time strain for its own plastics [BAYER]. PLA: no source found, test it.

## Stiffness and friction
- Bent PLA: 1440 to 3700 MPa along, 590 to 3020 across, over many settings [BEND]. Pulled: 2700 to 3300 flat, 2200 to 2400 upright [BUILD].
- Printed PLA on printed PLA: 0.12 to 0.38 at rest [REST, abstract only]; sliding, unannealed, about 0.08 to 0.24, read off a graph [SLIDE].

## Checked against
- Published hooks: 32.5 N sideways and 58.5 N to push in [BAYER]; 1.5% strain, and 7.1 lb to push for 8.1 sideways [EQ]. The same formulas give these.
  How [EQ] got the 8.1 does not add up: it allows for the soft root twice. Statics gives 16.
- CalculiX on 13 hooks, length 3 to 20 x thickness. On a solid block with the root rounded by half the thickness or more, real strain was 0.92 to
  1.16 x the formula, and the formula's force 0.99 to 1.18 x the real one. On walls as thin as the beam: strain 0.87 to 1.00, force 1.10 to 1.33.
- Root rounded by a quarter of the thickness: strain up to 1.27 x. By a twelfth: 1.86 x, and a sharp corner has no limit.
- Bending by a fifth of the length: large-bend theory gives 4% more force. Further than that `clip` refuses.
- So the solve adds little: strain limits, stiffness and friction are 3 to 5 times wider guesses. Three printed clips, predicted before anyone tried them: right that all catch and survive once, and right about their order. Forces were only felt, and seemed to be at the low end.

## Sources
[BAYER]: https://fab.cba.mit.edu/classes/S62.12/people/vernelle.noel/Plastic_Snap_fit_design.pdf
[EQ]: https://www.machinedesign.com/archive/article/21818595/new-equations-make-fastening-plastic-components-a-snap
[PULL]: https://www.torontomu.ca/content/dam/frames/publications/Fayazbakhsh_Movahedi_Kalman_2019.pdf
[BEND]: https://pmc.ncbi.nlm.nih.gov/articles/PMC6926899
[BUILD]: https://www.mdpi.com/1996-1944/17/23/5951
[TDS]: https://store.bblcdn.com/s6/default/998fb7f07b4a42cd8b1291385043f4c0/Bambu_PLA_Basic_Technical_Data_Sheet_bf3411ce-be39-4db7-9669-1b4671d2196b.pdf
[REST]: https://api.crossref.org/works/10.1177/1464420720978997
[SLIDE]: https://atna-mam.utcluj.ro/index.php/Acta/article/download/2329/1791
