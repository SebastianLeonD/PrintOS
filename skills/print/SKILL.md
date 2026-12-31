---
name: print
description: Choose pose, supports and settings, then slice, check and hand over a print. Also use when a print failed.
---
1. Fill in `settings` in `project.json`. These three must be decided, never guessed silently: `wall_loops`, `sparse_infill_density`, `enable_support`. Light objects do well near 2 walls and 15%. See `knowledge/strength.md` for parts that carry load. Any other Bambu Studio setting name works too. At 100% infill also set `sparse_infill_pattern` to `zig-zag`, because grid is refused.
2. Different filament, colour, plate or layer height: put `filament`, `colour`, `plate` or `process` in `profile_changes`, using Bambu Studio's exact preset names.
3. Run `orient`. Drop poses where the load pulls layers apart, then prefer no supports. If a faster pose needs more cleanup, give the owner both numbers and let them choose. Put the choice in `rotate`.
4. If every pose needs support in a bad place, consider splitting the part or changing the shape.
5. `slice --why "..."`, then open `look.png` in the new run (above, below, cut open twice, as drawn) and `preview.png` (as it lies on the plate). Is it the right object, the right way up, and is everything there that should be?
6. `ready PROJECT "FOLDER/NAME.3mf"`. Follow the owner's own rules for names and order.
7. Before a print is sent from the Bambu Studio window, its own slice must show the same grams and minutes as `status`. If not, the window changed the settings: do not send it.
8. A failed print: record it with `note --result`, look it up in `knowledge/failures.md`, change one thing, slice again.
