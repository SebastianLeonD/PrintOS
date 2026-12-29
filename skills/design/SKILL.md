---
name: design
description: Create or change a printable object. Use for any request to make, model, resize or modify a physical part.
---
1. Write down what it must do, the sizes that matter in mm, where force pushes and what must stay clear. Ask only for sizes you cannot work out. Put the sizes that matter in `sizes` in `project.json` before designing, from the owner's words and measurements, never copied from the script. `slice` measures them on the finished model:
   `"sizes": [{"what": "whole clip", "mm": 40, "along": "X"}, {"what": "hole for the 8 mm pin", "mm": 8.4, "along": "X", "at": [0, 0, 5], "in": "gap"}]`
   Without `at` it is the whole length. With `at` it is the distance between the surfaces on both sides of that point: `"in": "gap"` for a hole or slot, `"in": "plastic"` for a wall or pin. Coordinates are the script's, before `rotate`. Optional: `within` (0.1 mm), and `model`: also an STL the script writes only to be measured, such as the lid by itself. `ready` refuses a project without any size. If one is wrong, fix the design, not the number.
2. Look online before designing, by the name of the object, never with the owner's photos or details:
   - Existing designs. Show the owner the best one or two with link and license, and what you would change. Use one only if its license allows it.
   - Real sizes of whatever it must fit: maker's drawing or datasheet first, then a standard, then someone's measurement. Put the source next to the value in the script. For a tight fit, also ask the owner to measure theirs.
   If how it looks is a choice, show two or three simple versions as pictures and let the owner pick before finishing one.
3. Write the design as a script in the project's `inputs/`, with every dimension a named value at the top. If the `cad` command is installed, follow the [cad skill](../cad/SKILL.md), run `UV_OFFLINE=1 cad server start` (without that setting any script can download packages; `python3 -m core cad` does it by itself), export both STL and STEP, and give the owner the `view:` link so they can watch the part change. If anything must fit, export the STL finer, `export("clip.stl", tolerance=0.005, angle=3)`: the default leaves flat sides on holes that took 0.03 mm off each side of an 8 mm hole. Otherwise use CadQuery through `uv`. Installing anything needs the owner's yes.
   With [Studio](../../integrations/README.md#studio) installed, the owner may change the script by hand there, so read it again before you edit it. Keep it in `inputs/`, even if Studio suggests `parts/`. Outside Studio, write `python3 -m core cad` with full paths wherever a skill says `cad`: only Studio's own can build `cad.sketch` and `cad.mates`.
   Cut-in numbers and letters: `font_size` 8 or more. Strokes are about 0.08 x the size, and at 3 to 5 they are thinner than the 0.42 mm line and come out faint.
4. More than one part on a plate: place them in the script and export one STL, 15 mm or more apart. Bambu Studio's own arranging leaves under 3 mm, and touching brims pull each other loose. On the A1 a tall thin part stands with its wide side along Y, the way the plate moves.
5. Make the script test itself. Assert the requested sizes, one valid solid per part, and that moving parts clear each other through the whole movement. A failed assert stops the print.
6. In `project.json` set `build` to the command as a list, and `models` to the STL files it writes:
   `"build": ["cad", "run", "clip.py"], "models": ["clip.stl"]`, or for CadQuery
   `"build": ["uv", "run", "--python", "3.12", "--with", "cadquery>=2.6,<2.8", "python", "make.py"], "models": ["clip.stl"]`
   For a downloaded STL, leave `build` empty. If some parts are scripted and one is downloaded, have the script write out the downloaded one too.
7. Continue with the print skill.
