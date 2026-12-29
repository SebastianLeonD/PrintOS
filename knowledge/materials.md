# Materials (A1, 0.4 mm)
Use when: choosing filament or checking whether the A1 can print it.

## A1 limits: maximum print size and temperatures
- Largest print: 256 x 256 x 256 mm (Bambu Studio's A1 profile); leave room for a brim
- Nozzle max 300 C, bed max 100 C; room 10 to 30 C, humidity under 85% [BFAQ]
- Open frame; Bambu advises against enclosing it [BFAQ]
- Fine: PLA, PETG, TPU. Not recommended: ABS, ASA, PC, PA, PET-CF and similar (warping, weak layers) [BFAQ]
- Carbon/glass filled filament needs a hardened nozzle: check the filament maker.

Temperatures below are starting points; the filament maker's profile wins.

## PLA: default. Easy, stiff, poor heat resistance
- Nozzle 190 to 230 C; bed 35 to 45 C per data sheet [TDS]; Bambu wiki says 55 to 65 C on textured PEI [BWARP]
- Dry 50 C, 8 h [TDS]. Softens near 57 C [TDS]

## PETG: tougher, more heat resistant (below 80 C), outdoor mostly fine [PPETG]
- Prusa: nozzle 230 to 240 C, bed 85 to 90 C [PPETG] (Bambu profiles may differ)
- Low warp; strings more, bridges and overhangs worse than PLA [PPETG]

## TPU: flexible, wear resistant [PTPU]
- Prusa: nozzle 230 to 245 C, bed 60 to 75 C, print slowly (about 20 mm/s), keep dry [PTPU]
- AMS: check hardness against Bambu's table; "TPU for AMS" is the grade made to auto-feed [BTPU]

## ABS: tough and heat resistant; avoid on A1
- Nozzle 255 C, bed 80 to 110 C, needs enclosure; fumes; shrinks about 1 to 2% [PABS]

## ASA: outdoor UV and heat (to 93 C); avoid on A1
- Nozzle 260 C, bed 105 to 110 C, enclosure for large parts; fumes [PASA]

## If the job needs heat or sun
- Try PETG first. Above about 80 C, this printer is the wrong tool: say so.

## Sources
[PPETG]: https://help.prusa3d.com/article/petg_2059
[PTPU]: https://help.prusa3d.com/article/flexible-materials_2057
[PABS]: https://help.prusa3d.com/article/abs_2058
[PASA]: https://help.prusa3d.com/article/asa_1809
[BFAQ]: https://wiki.bambulab.com/en/a1/manual/faq
[BWARP]: https://wiki.bambulab.com/en/filament-acc/filament/print-quality/warping-falling-off-collapsing
[BTPU]: https://wiki.bambulab.com/en/knowledge-sharing/tpu-printing-guide
[TDS]: https://store.bblcdn.com/s6/default/998fb7f07b4a42cd8b1291385043f4c0/Bambu_PLA_Basic_Technical_Data_Sheet_bf3411ce-be39-4db7-9669-1b4671d2196b.pdf
