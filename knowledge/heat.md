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

## How well still air carries heat away, one surface
- Moving air, W/m2K: 1.42 x (degrees above the air / height in m)^0.25 on an upright face, 0.59 instead of 1.42 on a warm face looking down [AIR]
- Radiation counts as much: plastics have emissivity 0.90 to 0.97, printed PLA and ABS about 0.92 [EMIT]
- A box on a desk loses nothing downwards, and its sides see only half the room [ADAPTER]
- Inside a closed box, take the same sums from the air to the walls. That understates the radiation [INSIDE], so it is cautious.
- Such sums came out up to 3.5% too kind against a flow simulation [ADAPTER], so the cautious end takes 5% off.
- Together that is about 6 to 20 W/m2K, more as the part gets hotter. Wind or a fan does better still.

## Checked against
- 1219 x 914 x 406 mm cabinet, 300 W: about 17 C above the room [BOX]; `heat`'s sums give 9 to 37 C.
- 1200 W in 55.6 square feet: 50 C [RULE]; 26 to 81 C.
- Plastic adapter boxes of 164 ml on a desk, 5.8 to 9.2 W: outside 35 C above the room [ADAPTER]; 20 to 50 C.
- CalculiX on nine plates with a hot spot, same air: always between the two ends. It must guess the air too, so `heat` does without it.

## Sources
[PLA]: https://cdn.shopify.com/s/files/1/0380/5149/files/Bambu_PLA_Basic_Technical_Data_Sheet.pdf
[PETG]: https://www.additive-x.com/shop/mpattachments/file/viewonline/id/580/product_id/2330
[CAR]: https://www.sciencedaily.com/releases/2018/05/180524081730.htm
[COND]: https://pmc.ncbi.nlm.nih.gov/articles/PMC12428860/
[AIR]: https://www.electronics-cooling.com/?p=215
[EMIT]: https://www.osti.gov/servlets/purl/1341825
[BOX]: https://www.elliottelectric.com/StaticPages/ElectricalReferences/Guides/Heat_Dissipation_Electrical_Enclosures.aspx
[ADAPTER]: https://vtechworks.lib.vt.edu/server/api/core/bitstreams/37fd93db-14bd-4a6d-9c5c-af9eada60509/content
[INSIDE]: https://www.heatsinkcalculator.com/blog/how-to-calculate-the-temperature-rise-in-a-sealed-enclosure/
[RULE]: https://support.automationdirect.com/notes/enclosure_environment.html
