# Issues log
<!-- Newest first. Newest 15 here, older ones in ISSUES-archive.md. -->

## 2026-12-31 — `fits` gave more play than there is, before anyone used it
- **Symptom:** a block beside a slope got 0.57 mm of play where 0.20 was left. Meshes that were inside out, or open at both ends, counted as air without a word. Things in a 3MF could not be read at all.
- **Root cause:** rays are blind between each other, and a slope turns that into play. Skin that goes below nothing was not treated as a fault. My own tests used blocks and one slope that happened to suit the rays.
- **Fix:** corners against faces, sharp edges against edges, and refusal of inside-out models. Found by Astra and by a blind tester, separately; the last part, edges that cross, by comparing random shapes with exact arithmetic, which is now a test.

## 2026-12-31 — Failed prints came from sizes read off photos
- **Symptom:** a cap up to 1 mm too wide, a pedal 8% too small, a holder made lower than the one in the photo without saying so.
- **Root cause:** the records did not show which sizes were guesses, and the question for a ruler came after the design, or never.
- **Fix:** `from` on each size, told at slice, handover and in the app; the design skill starts with the sizes that decide the fit and what differs from the thing shown.

## 2026-12-29 — "Open in Bambu Studio" seemed to do nothing
- **Symptom:** the owner pressed it and saw nothing, and pressed again. Twelve copies were running, on the other Mac.
- **Root cause:** the owner sat at the second Mac, whose window only shows the first Mac's page; the file opened on the first. Also `open -a` starts Bambu Studio empty and hands the file over afterwards, which starts one more copy for each press. The first fix saw only that second fault, because nobody asked which Mac the owner was at.
- **Fix:** the page knows whether it is shown on another Mac. The window there fetches the file (`/api/file`), keeps it in `~/.printos/opened` and starts Bambu Studio itself. A browser downloads the file; a phone says "Open on your Mac". On the first Mac `app/bambu.py` starts one copy with the file. Both bring an open copy to the front. After a change of `PrintOS.swift`, build the window for both Macs again.

## 2026-12-29 — "Point at it" never gave an exact distance, and its tests passed
- **Root cause:** the number of the model overwrote the direction of the side, both called `n`. The tests called the sums directly and never went through a tap. Two flats with a bend were also called round, with an invented radius.
- **Fix:** the tests now tap through the real tool. Round needs four strips and every corner within 0.03 mm of the circle; sides that lean more than 0.06 degrees say "About"; two models have no distance. Found by a reviewer before it was live. The same review showed that importing `bd_warehouse` as a whole let a design script start programs: only its shapes, by name, are let through.

## 2026-12-29 — "Push on it" promised too much for short tabs and mixed plates
- **Root cause:** the plastic within 2 mm of a held side was left out, because a false peak sits in the corner. But a short tab breaks just there: an 8 mm one was given 135 N where a sum by hand says 78. And the fill was averaged over all pieces on the plate, so a hollow one looked fuller beside a solid one.
- **Fix:** beside the hold the average of each small piece counts, checked against five bars worked out by hand. Of several pieces the others count as solid. Found by a reviewer before it was live. It also found that an open model kept the Mac busy for 150 seconds, that quitting left the calculation running, and that a small hostile 3MF could keep it busy for an hour.

## 2026-12-29 — App: a waiting message, a size typed on another device or a half written change could be lost
- **Root cause:** a message was deleted when it was handed to the page, before the page had it. A form left open sent the newest state of the design instead of the one it showed. A change ended halfway left files of two versions, unmarked.
- **Fix:** the page confirms what it got; a sheet acts on what it shows; a mark is written before a change and `mend` puts it back at the next start. Also: a part Claude is still making can't be changed by hand, and a minus sign before a number that was 0 is refused, not dropped. Found by a reviewer that had not written it, before the owner used it.

## 2026-12-29 — App: "An empty plate" while it was still reading the parts
- **Root cause:** the first screen was drawn before anything was known. After each change of PrintOS that took about 12 seconds, because every remembered check was thrown away with any change in `core/`.
- **Fix:** it says it is opening, and only a change in `core/check.py`, which stands alone, makes the checks run again.

## 2026-12-29 — The Mac window could not pick a file
- **Root cause:** a WebKit window has no file picker unless the app gives it one, so a picture button does nothing there.
- **Fix:** `runOpenPanelWith` in `PrintOS.swift`. Build the window again.

## 2026-12-29 — `motion` did not recognise a hollow part with rounded inside corners
- **Symptom:** "Nothing has the shape of box, lid", with an STL fresh from the same script.
- **Root cause:** the drawn side of the comparison was wrong, not the print. The corners of the STL lay within 0.00001 mm of the drawn surface, but they were held against our own fine mesh of it. That was asked for at 0.002 mm, and where a fillet runs round a corner the mesher left it 0.0106 mm off, twice what is allowed.
- **Fix:** a corner that misses the mesh is measured against the exact surface, to the same 0.005 mm. No limit was loosened.

## 2026-12-29 — On the phone and in the Mac window: "PrintOS is not running any more"
- **Symptom:** the page opened, every request failed, though the server ran. In Chrome all was well.
- **Root cause:** the key was kept as `sessionStorage.key`. That is a built-in function, and Safari gives the function back.
- **Fix:** `getItem`/`setItem`. The page is now also tested in Safari's engine (`tests/webkit.swift`). A lost connection is tried again, as after the phone slept.

## 2026-12-29 — "Let it design" let scripts through that start programs
- **Symptom:** `import subXprocess` with the X edited away, `getattr(os, 'sys'+'tem')`, full-width letters, a script named `-cx.py`: all passed without a question. Never used by anyone; found by a blind tester before the app was handed over.
- **Root cause:** a list of forbidden words, held against the new text only.
- **Fix:** the file as it will be is read by Python, and only imports for drawing pass. Forbid by listing what is allowed.

## 2026-12-29 — App: a result or an opened file could belong to another version than the one on screen
- **Root cause:** the server took the newest version by itself. Likewise quitting left a slice running, and Stop did nothing before Claude had started.
- **Fix:** the page sends the version it shows. Every slice and chat is ended with the app. Found by Astra.

## 2026-12-29 — Pointed shapes were blocked, and steep walls passed at thin layers
- **Symptom:** a flat star was "7 mm2 missing". A flare at 74 degrees passed at 0.08 mm layers. Half of a slim tip was never looked at.
- **Root cause:** harmless tips were added up over the whole model; half a cell was let through on every layer, which at thin layers is most of the lean; and the skin was sampled in a pattern that depends on the order of a triangle's corners.
- **Fix:** each bare place counts by itself, and a narrow strip is an edge. The lean is measured to the line below, not to the nearest point on it. Tried on 20 new real slices at three layer heights and on 17 old ones.

## 2026-12-29 — Two commands at once: a hinge that hits was noted as moving freely
- **Root cause:** both `motion` commands wrote the same `motion.json`. Likewise a handover could finish after a newer slice had failed.
- **Fix:** each has its own answer file, and a slice and a handover wait for each other (`alone`). Found by a reviewer and by Astra, separately.

## 2026-12-29 — A design could land in this public folder
- **Symptom:** `python3 -m core cad model export ID part.stl`, run from here as the skills say, writes the part here. `ready` would copy one here too.
- **Root cause:** `cad` writes bare names into the current folder, and PrintOS must be run from its own.
- **Fix:** `cad` always runs outside PrintOS: beside the design, else in `~/.printos/drawings`. Paths into PrintOS are refused. The first try, a list of file endings, missed folders, `.urdf` and commands that also name a file elsewhere. Plain `cad` is not covered.
