# Where this project stands

## Running
Projects, rebuild, slicing, checks, pose comparison, handover, records and search work on a Mac with Bambu Studio 2.9.2 and the A1 profile. The Bambu MCP server reads and changes saved projects.

The app (`python3 -m app`, or the Mac window from `tools/window.sh`) shows every part on the plate and has a chat that works on them. Tried with a real part from sentence to slice on 2026-12-29. Since 2026-12-29 it also shows the real print lines, earlier versions and what changed, joints moving, weak spots in colour, and lets the owner change sizes, go back to a version and send photos. After an update of the app: quit and open it again. `tools/window.sh` must be run again for the picture button in the Mac window. Since the same day: "Push on it" and "Heat it" (tap what holds it, tap where, drag the weight), "Point at it" (what it is, distances, tell Claude about that place), "Look inside", and on an iPhone "See it on your desk", what takes the time in the "Print" fold, and an STL or 3MF dropped on the page becomes a part. The phone version (`phone/`) is served to Expo Go by `tools/phone.sh`; not yet seen on a real phone. After `tools/window.sh` macOS asks for the Documents folder again, because each build is signed anew. With the screen locked macOS cancels that question by itself, which counts as a no: `tccutil reset SystemPolicyDocumentsFolder local.printos.window` lets it ask again. `python3 -m app` from a terminal works meanwhile.

Since 2026-12-31 an AI has eyes for more than one part: every slice draws `look.png`, `fits` puts two parts together (play each way, the way in, a picture cut open at the tightest place), `measure` reads any mesh, and each size says where it comes from. Tried by fresh AIs on copies: a tray with a sliding lid, and the same click-on lid with the old and the new tools. Both lids fit on paper; the new way took 8 minutes instead of 13 and no scripts of its own, one try each. The old one chose the stronger print direction for its arms, so that choice still hangs on the AI.

## Never without the owner's yes
Start a print, install software, publish private designs, copy in code whose license does not fit MIT.

## Easy to get wrong
- Projects are private and live outside this folder.
- `text-to-cad` is optional, pinned to 0.11.30, and has its own server: `UV_OFFLINE=1 cad server start`, so that it cannot download. With Studio installed, PrintOS uses Studio's `cad` on its own offline server (port 3346).
- `motion` refuses a mechanism whose parts are not shaped as in the STL. Its real tests need text-to-cad and a minute: `PRINTOS_CAD=1`. Two joints at once and faster curves are unfinished on the local branch `worktree-agent-a541361cb5cba82a3`.
- `clip` was right about three printed clips, but no force was measured. Do not narrow its ranges on that.
- `search` takes whole questions. When it misses, put the everyday word in the note, not in the code.
- Graphify is optional and stays: it links notes, and grows useful as notes, parts and tools are added.
- "Push on it" is checked against hand-worked bars only. The printed strength test would show how far off it is.
- A strength answer depends mostly on where the study holds the part.
- "Checks passed" says nothing about fit or strength.

## Not tried yet
On a real iPhone: whether Bambu Handy shows up under "Open in an app". Bambu's estimate counts time-lapse steps even when none is recorded: compare one real print to confirm. No thread or gear from `bd_warehouse` has been printed. The owner using the app for a week. Photos and "See it on your desk" on a real iPhone, and a real Claude chat with photos. A person editing in Studio's window (its engine is tested). Reading status from a real printer, other printers, Linux and Windows, more than one plate or filament.

## Next, in order
0. `motion` stops being useful where parts are meant to rest on each other: it reports one long hit and hides the rest. It needs a way to name contacts that are meant. The first try at a box lost 9 of 20 minutes there.
1. The printer is measured: gaps in `knowledge/fits.md`, hinges and clips in `knowledge/joints.md`. The layer strength test is ready but only worth printing before a part that carries weight; its answers go in `core/strength.py`.
2. More ready-made joints in `skills/fit/printed_joints.py`: it has two hinges and two clips. Next would be a screw mount, once one has been printed and works. All were printed lying flat; none stands upright.
3. Lighter shapes: tried and parked on the local branch `lighten`. It works, but at normal infill a thinner plate does nearly as well and prints faster. Take it up for long parts printed solid.
4. Rebuild a part from photos and a few measurements.

## Long run
What desktop CAD programs such as Fusion do, for the owner and the AI together:
- See everything in one place. Done: the part, its joints moving, weak spots, the slice. Pushing on it and heating it by a tap too. `orient` compares print poses; the app does not show that yet.
- Design by hand there too, with the AI able to carry on from the owner's changes and the other way round. Changing the named sizes by hand works; drawing was left out on purpose.
- More simulation: friction, a snap pushed into its catch, several joints at once. A fall on the floor was left out: the answer would look exact and be a guess.
Look first at what text-to-cad's own viewer and existing programs already do. Build only what is missing.
