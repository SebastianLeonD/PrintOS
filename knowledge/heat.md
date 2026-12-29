# Heat
Use when: a part holds electronics or a lamp, sits near a heater, or lives in a car or the sun. Command: `heat`.

## When printed plastic softens
- PLA Basic: heat deflection 57 C at 0.45 MPa, 54 C at 1.8 MPa; glass transition 60 C [PLA]
- PETG Basic: heat deflection 69 C at 0.45 MPa, 65 C at 1.8 MPa; glass transition 68 C [PETG]
- `heat` uses the lower figure. A part under steady load can sag slowly below it: see creep in the strength note.

## Parked car and sun
- Tempe, Arizona, hot summer days, after one hour in the sun: dashboard 69 C on average, cabin air 47 C. In shade: dashboard 48 C, air about 38 C [CAR]
- So in hot sun a dashboard is past the limit of both PLA and PETG. Milder climates and longer parking: unknown.
- Sun on an outdoor box: no source found, test it. Dark colours will be worse.

## How well printed plastic conducts, W/mK
- PLA 0.13 at 40% grid infill, 0.18 to 0.20 solid; PETG 0.13 and 0.20 to 0.21; ABS 0.12 and 0.17 to 0.18 [COND]
- `heat` uses 0.10 to 0.21. The 0.10 is our estimate, that trend carried on down to 15% infill. Hollow walls: unknown.

## How well still air carries heat away, W/m2K, one surface, radiation included
- Buildings: 10 upwards, 7.7 sideways, 5.9 downwards (surface resistance 0.10, 0.13, 0.17) [ISO]
- Small hot things do better: 1.42 x (degrees above the air / height in m)^0.25 on an upright face, before radiation [AIR].
  60 C above the air and 2 cm high gives 10.5; radiation at emissivity 0.92 [EMIT] adds about 8.
- `heat` uses 5.9 to 20 for that reason. Wind or a fan does better still.
- Check: a 1219 x 914 x 406 mm sealed cabinet with 300 W inside runs about 17 C above the room [BOX]. `heat`'s formula gives 4 to 39 C.

## Why no simulation
- Plastic spreads heat only about 2 to 12 mm sideways, so the rest of the shape hardly matters.
- CalculiX on nine plates with a hot spot landed between the simple formula's two ends each time. The air guess alone doubles the rise or more, and a simulation has to make the same guess.

## Sources
[PLA]: https://cdn.shopify.com/s/files/1/0380/5149/files/Bambu_PLA_Basic_Technical_Data_Sheet.pdf
[PETG]: https://www.additive-x.com/shop/mpattachments/file/viewonline/id/580/product_id/2330
[CAR]: https://www.sciencedaily.com/releases/2018/05/180524081730.htm
[COND]: https://pmc.ncbi.nlm.nih.gov/articles/PMC12428860/
[ISO]: https://cdn.standards.iteh.ai/samples/18244/fb2dcbc807fb4246aaf67d4f1a56c0ec/ISO-6946-1996.pdf
[AIR]: https://www.electronics-cooling.com/?p=215
[EMIT]: https://www.osti.gov/servlets/purl/1341825
[BOX]: https://www.elliottelectric.com/StaticPages/ElectricalReferences/Guides/Heat_Dissipation_Electrical_Enclosures.aspx
