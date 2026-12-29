# Where this project stands

## Running
Projects, rebuild, slicing, checks, pose comparison, handover, records and search work on a Mac with Bambu Studio 2.9.2 and the A1 profile. The Bambu MCP server reads and changes saved projects.

## Never without the owner's yes
Start a print, install software, publish private designs, copy in code whose license does not fit MIT.

## Easy to get wrong
- Projects are private and live outside this folder.
- `text-to-cad` is optional, pinned to 0.11.30, and has its own server: `cad server start`.
- `search` takes whole questions. When it misses, put the everyday word in the note, not in the code.
- Graphify is optional and stays: it links notes, and grows useful as notes, parts and tools are added.
- A strength answer depends mostly on where the study holds the part.
- "Checks passed" says nothing about fit or strength.

## Not tried yet
Reading status from a real printer, other printers, Linux and Windows, more than one plate or filament.

## Next, in order
1. Measure the printer: a test print of gaps and of fingers that snap has been designed and waits for printing. Put its answers in `core/strength.py` and `knowledge/fits.md`, marked as one printer.
2. State what the owner asked for as sizes that `slice` measures on the finished model, so a wrong design is caught too.
3. Reusable tested parts such as hinges, clips and screw mounts, added once one has been printed and works.
4. Lighter shapes from strength results.
5. Rebuild a part from photos and a few measurements.
