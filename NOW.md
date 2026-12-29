# Where this project stands

## Running
Projects, rebuild, slicing, checks, pose comparison, handover, records and search work on a Mac with Bambu Studio 2.9.2 and the A1 profile. The Bambu MCP server reads and changes saved projects.

## Never without the owner's yes
Start a print, install software, publish private designs, copy in code whose license does not fit MIT.

## Easy to get wrong
- Projects are private and live outside this folder.
- `text-to-cad` is optional, pinned to 0.11.30, and has its own server: `cad server start`.
- A strength answer depends mostly on where the study holds the part.
- "Checks passed" says nothing about fit or strength.

## Not tried yet
Reading status from a real printer, other printers, Linux and Windows, more than one plate or filament.

## Next, in order
1. Learn from real prints: compare each `note --result` with what the checks said and correct the limits.
2. Reusable tested parts such as hinges, clips and screw mounts, added once one has been printed and works.
3. Break a few printed test bars to replace the guessed layer strength.
4. Lighter shapes, then image to CAD.
