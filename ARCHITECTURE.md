# Architecture
A Python command line tool with no dependencies, plus Markdown that any AI agent can read. There is no build step.

## Folder map
- `AGENTS.md`: the only instruction file. `CLAUDE.md` and `GEMINI.md` point to it. `.claude/skills` and `.agents/skills` are links to `skills/`.
- `core/__main__.py`: commands, records, `PROJECT.md`. `core/slicer.py`: presets and Bambu Studio. `core/check.py`: reads the sliced file. `core/stl.py`: turns models and splits them into bodies. `core/strength.py`: judges layers from a text-to-cad solution. `core/heat.py`: a temperature range from hand formulas. `core/clip.py`: a snap hook's stretch and force, likewise. `core/look.py`: the four pictures, two parts together (`fits`), sizes off any mesh (`measure`). `core/motion.py`: finds hits and small gaps in a movement; half of it runs inside text-to-cad.
- `app/`: the app, `python3 -m app`. `parts.py` reads the records for the page, `chat.py` runs `claude` and decides what needs a yes, `__main__.py` is the server, `sizes.py` changes numbers in a design and goes back to a version, `lines.py` reads the printed lines, `shows.py` gives the movement and the weak spots, `pictures.py` keeps photos, `page/` the page (`view.js` is the 3D view, `print.js`, `moves.js`, `sizes.js` and `chat.js` belong to the files above), `window/PrintOS.swift` the Mac window, built by `tools/window.sh FOLDER`.
- `phone/`: the same page in Expo Go, started by `tools/phone.sh`. It holds no logic of its own.
- `DESIGN.md`: why the app looks as it does.
- `graphify-out/`: optional map of how notes, skills and code connect, redrawn by Graphify on every commit, never published.
- `profiles/`: printer, process, filament, plate and colour, by Bambu Studio preset name.
- `skills/fit/printed_joints.py`: hinges and clips that were printed and worked, to copy into a project, so that its record holds the exact shape. Only printed sizes; a part goes in after it has worked for real.
- `knowledge/`: short notes with sources. `integrations/`: the MCP server and other projects.

## A project (kept outside this repository)
- `project.json`: request, build command, models, settings, rotation. `inputs/`: design source.
- `sizes` in `project.json`: what the owner asked for. `measure` compares it with the exported model before slicing, so a design script cannot vouch for itself. `ready` wants at least one on a printed model. A size may name an STL that is not printed, for a part that is hard to reach in the printed layout.
- `runs/run-0001/`: `source/` as it was, `run.json`, `slice.3mf`, `preview.png` (as it lies on the plate), `look.png` (above, below, cut open twice), logs. The highest number is the current one.
- `log.json`: notes, results, handovers, overrides. `replaced/`: files that `ready` replaced. `PROJECT.md`: generated from all of these.

## Why it is like this
- **Instructions are short and checks are code.** Agents skip long instructions. They cannot skip `ready`.
- **Required settings are read back from the sliced file.** Bambu Studio ignores names it does not know, without saying so.
- **`search` reads the text, the map only adds links.** Graphify matches headings, not text, and asked directly it answered "why does my print warp" with printer code. So `search` ranks the sections and the map names the linked notes.
- **The list of changed settings is written into the finished file.** Bambu Studio's window ignores any changed setting that the list does not name.
- **Heat is a hand calculation.** CalculiX landed inside its range on nine plates, and a simulation must guess the air film too.
- **`fits` works on meshes, not on the CAD model,** so also for downloads and without text-to-cad. Rays along X, Y and Z are read as plastic and air: exact along the ray, blind between rays. Beside slopes that overstated the play by several ray distances, so corners are also held against faces and sharp edges against edges, and a crossing counts only where the one ends and the other begins right beside it (parts that rest or slide cross too). Compared with exact arithmetic on 330 random cases it was then at most 0.02 mm off. A way in along an axis needs one set of rays for the whole way.
- **`fits` and `motion` both stay.** `motion` turns things and compares with the STL, but calls every lid that rests on its ledge a hit. `fits` allows touching, and only goes straight.
- **Numbers decide, pictures only warn.** Published comparisons and our own trial agree: exact sizes improve an AI's design most, a picture catches the gross fault, and an AI that judges its own picture lets faults pass. In the trial a hook drawn the wrong way round passed every number and was missed in the overview; it shows only close by (`--near`).
- **Where a size comes from is written down** (`from`), because the failed prints came from sizes read off photos. It does not block: the owner may choose a best guess, but is told. Measuring from a photo by its corners was left out on purpose: the height of the thing above the paper is unknown, and the answer would look exact.
- **Clips are a hand calculation.** CalculiX agreed within a third on rounded hooks, and PLA's own limits are known far less well than that.
- **PrintOS turns the model itself.** Bambu's `--rotate-x` left part of a model below the plate and sliced only the rest.
- **What is missing is found from the surface.** Every square millimetre or so of each model must have plastic within 0.5 to 1 mm; in one place up to 2 mm2 may be missing, or a strip under 0.5 mm wide, because tips and the edges of wedges always are. Faces that run inside another body of the model do not count: only infill belongs there.
- **Support is judged from the print path,** not the slicer's labels. A bridge is straight and held at both ends. Limits: 5 mm sticking out, 10 mm bridge, 1 mm floating, and 5 mm of leaning out more than 70 degrees, added up layer by layer. They are choices, not measurements: Bambu gives 55 degrees for PLA, and past that a print gets rough long before it fails. The one real data point so far: a PLA arm with about 14 mm lines over nothing drooped into loops.
- **CAD and simulation come from text-to-cad,** used as released, not forked: it changes daily. `core/strength.py` only reads its solver files, so a new version could break it; the version is pinned.
- **Strength across layers is taken as 14 MPa,** half of Bambu's data sheet figure, because sources disagree widely. Pull and shear between layers are combined as von Mises does.

- **A drawn part is recognised by its corners.** However coarse an STL is, its corners lie exactly on the drawn surface, so three of them give the pose and the rest prove the shape. Volume or size would miss a hole 0.1 mm wider. The drawn surface is a fine mesh, for speed; a corner that misses it is measured against the exact surface, because the mesher does not keep its distance on every rounded corner.


## The app
- **Only this computer, only with the key.** The server takes a free port on 127.0.0.1 and makes a new key at each start. The page gets it after the # in the address, keeps it for its tab and sends it as a header. No cookie: those go to every port of this computer.
- **The phone comes in over Tailscale,** only after the owner turns it on, and only with the login of the Mac's own Tailscale account, which Tailscale writes and nobody can send along. Changes also need the right Origin. The server itself still listens on 127.0.0.1 only.
- **The app adds no truth of its own.** States, sizes and tests come from the same records as `PROJECT.md`. Its own data is in `~/.printos/app`: chats, and the answers of `check`, kept by the file's contents because a check takes seconds.
- **A result counts for another version only if the models, settings and profile are the same.**
- **The chat is the owner's own `claude`** in the private folder, in its manual mode, so its rules, sign-in and hooks hold. API keys are taken out of its environment. Work in the background is off: a slice would outlive its answer.
- **"Let it design"** (`designing` in `chat.py`) lists what is allowed; everything else asks. Python itself reads the script as it would be after the edit, and only modules for drawing pass: a list of forbidden words let 30 tricks through. It is a guard against accidents: a design script is code and can do what the owner can. The CAD tool runs in a server of its own, so a sandbox around the script would not hold it.
- **One app for one computer** (a lock): two would write over each other's chats. A second start opens the first.
- **Bambu Studio opens where the owner sits.** On another Mac the window gets the file from the page and starts it there; only the page's own host may ask that, and only for a `.3mf`. A file saved there since is not overwritten, and does not come back to the project.
- **On a phone the sliced file goes to the phone's own share list** (`shareIt` in `app.js`), as `.gcode.3mf`. Whether Bambu Handy is in that list is not known: Bambu documents no link or way in for a file, and other sites contradict each other (2026-12-30). Handing a print to the printer from here would need its Developer Mode, which switches Handy and the cloud off.
- **The window owns the server.** It ends when its input closes, so also after a crash. No login item.
- **A size changed by hand** is found with `ast`; the script is never run for that. Only the number itself is replaced, and the result is read again to prove that the rest is the same program. What was there is first kept in `replaced/DATE inputs/`, with a fingerprint of the result, so "Put it back" shows only while nothing else changed. Going back to a version copies only the files its record lists, if their hashes still match, and slices them as a new version.
- **The printed lines come from the sliced file itself,** with the slicer's move and turn of each object undone, so they lie exactly on the drawn part. Kept in `DATA/lines`, the newest 40.
- **What takes the time** (`app/times.py`): the slicer writes only totals, so they are shared out over the kinds of work from the moves in the sliced file. Speeding up and braking must stay in: plain length divided by speed gave filling 7.5 % instead of 16.6 % on one part. `orient` finds its slanted poses in `on_a_face`: a face counts when no corner of the model sticks out past it, it is at least a tenth of the largest one, and it is not a strip of a round side. At most three are added, because each costs a real slice.
- **`motion` also writes `moving.json`** (meshes, how each part turns and slides, where it hits) and `strength` a `strain.json` for each load. A surface point is as weak as the weakest element that touches it, so the picture never looks better than the answer. If the picture can't be made, the answer still stands.
- **Photos** are kept twice: privately with the chat, and in the part's `photos/`, which never makes a slice stale. A picture is served only to who may see its chat.
- **A message typed while Claude works waits on the server,** so a sleeping phone does not lose it. It goes only after an answer that ended well; otherwise it returns to the box.
- **"Push on it" and "Heat it"** (`core/push.py`, `app/tries.py`, `page/try.js`) work from the STL alone, so also for a part from elsewhere. Netgen and CalculiX are used where Studio or text-to-cad already put them; without them the buttons are not there. Everything is linear, so one answer (100 N, or the share of the heat) serves every weight and temperature, and the page only scales it. The lower weight takes the cautious strengths, a tenth off because the finest layer of the surface is not calculated, counts the plastic right beside the hold too (the average of each small piece there, which agrees with bars worked out by hand; the peak in the very corner is not real), and takes the part as thin throughout as it is on average; with more pieces on the plate the slice doesn't tell which is the hollow one, so then the others count as solid; the higher one is solid with the maker's strengths. What holds the part changes the answer more than all of that. Answers are in `DATA/tries`, the newest 40; "Note it" writes one with the part, in words the server makes.
- **"Point at it" and "Look inside"** (`page/look.js`) use only the triangles the page already has. A side is grown over the edges triangles share, a round one is a circle fitted through its corners, so a hole reads as drawn, not as printed. Cutting open leaves out what lies beyond a plane; the backs of the triangles are flat orange, which looks like solid plastic.
- **"See it on your desk"** (`app/ar.py`, `page/ar.js`) writes a version as USDZ: a text scene in an unpacked zip, its data at 64 bytes, metres, Y up. A link can't send our key, so the page fetches the file and hands Safari a `blob:` link. Above 100,000 triangles it is made coarser; the outer size stays exact. The 8 mm between models is also in `shape()` of `app.js`: change both.
- **A file dropped in becomes a project without a build script.** It is prepared in `Projects/.adding-*` and renamed into place in one step, so a refused file leaves nothing. From a 3MF only shapes, moves and units are taken; its settings are read only to count plates and leave out helper shapes. The upload is read after the key check, straight to disk.
- **The page has no library:** one scene, flat shading and picking by box is all it needs. WebGL 2.

## Known limits
- `fits` compares drawn shapes: no bending, no friction, no print tolerance. It follows a straight way along one axis, not a turn. A touch narrower than 1.5 times the ray distance it prints can be missed. How deep a part runs in is tried at three places of each stretch, and a rail that is a little too tight only at five places of the way.
- `look.png` is left out above 200,000 triangles or after 30 seconds. The slice does not depend on it.
- "Push on it" knows one steady push on PLA, on one closed piece. No dents, knocks, hours under weight, or parts touching each other. Checked against bars worked out by hand, not against a broken print. "Heat it" is the end state in still air, not how long it takes.
- An STL has no unit: a 2 inch part exported in inches arrives as 2 mm. The part's sheet shows the measured size.
- Changing a size by hand does not reach numbers inside dictionaries, scripts that are not UTF-8, or designs with links in them. Only this part's own chat is held off; work from elsewhere is noticed by comparing just before writing. Nothing clears `replaced/` out.
- Above 300,000 printed lines the lower layers show only their outside; above 3 million the drawn model is cut instead.
- Comparing versions colours what can be seen from outside, and leaves out what differs less than about 0.1 mm.
- A moving part is shown as drawn, not as printed, and only for the last movement test of a version. The direction of a load is not drawn.
- The app needs a Mac or Linux for the lock, Claude Code for the chat. The phone reaches it only while it runs on the Mac.
- `motion` moves one joint or coupling at a time and compares drawn shapes, not prints.
- `motion` accepts a part only if a body in the STL has its shape: every corner of the mesh within 0.005 mm of the drawn surface, every drawn corner in the mesh, each triangle on one drawn face, flats at most 0.2 mm off a curve. So a flat under 0.2 mm on a round printed part passes, with a remark. A same shape whose edges are split differently, a bare ring that was moved, and bodies that touch in the STL are refused. It does not count parts, nor notice that bodies overlap in the STL.
- `ready` cannot know that a part carries weight or snaps, so it only says which tests were never run. One trivial size satisfies it.
- `motion` can miss a hole under about 1 mm that is printed shut: a flat may lie 0.2 mm off a curve, and such a hole is hardly wider.
- A design script can write anywhere its owner can; nothing fences it in.
- A wall that leans too far but has an upright step every few millimetres starts the count again, and passes.
- An agent could still copy files by hand or forge records. This stops mistakes, not sabotage. Away from a Mac, the override question is a typed "yes" in the terminal, which an agent could type.
- A detail that reaches less than about 1 mm out of the part, such as thin raised letters, can be left out of the print unnoticed. So can a gap or hole that closes up.
- One line may lie up to 1.3 mm beside the plastic below it and still count as held, so a ledge that narrow passes.
- A raft and vase mode are always blocked as missing plastic. An edge sharper than about 20 degrees, such as a doorstop's, is blocked until it is cut blunt.
- Nothing compares the model inside the sliced file with the one that went in. It has never been seen to differ.
- Lengths are measured in steps of 0.4 mm, so a line within that of a limit can fall either way.
- One plate and one filament per project. STL only.
- The tests use a stand-in for Bambu Studio, so try a real slice after changing `core/slicer.py` or `core/check.py`.
