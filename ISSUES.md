# Issues log
<!-- Newest first. Newest 15 here, older ones in ISSUES-archive.md. -->

## 2026-12-29 — App: "An empty plate" while it was still reading the parts
- **Root cause:** the first screen was drawn before anything was known. After each change of PrintOS that took about 12 seconds, because every remembered check was thrown away with any change in `core/`.
- **Fix:** it says it is opening, and only a change in `core/check.py`, which stands alone, makes the checks run again.

## 2026-12-29 — The Mac window could not pick a file
- **Root cause:** a WebKit window has no file picker unless the app gives it one, so a picture button does nothing there.
- **Fix:** `runOpenPanelWith` in `PrintOS.swift`. Build the window again.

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

## 2026-12-29 — Ordinary models were blocked, and steep ones were not
- **Symptom:** a post sunk into a base was "499 mm2 missing from the print". A flare at 78 degrees passed with "0 mm sticking out over nothing".
- **Root cause:** the new check for missing plastic also looked at faces buried inside another body. And any line within 1.3 mm of plastic below counted as held, which at 0.2 mm layers allows 81 degrees.
- **Fix:** buried faces are skipped, and the outward steps of a leaning wall are added up over the layers. Tried on 30 real slices. Found by a reviewer that had not written it.

## 2026-12-29 — Two commands at the same moment could lose or mix records
- **Symptom:** of two notes written together one was lost, every time. Two handovers to one name, or two strength tests, could use each other's files.
- **Root cause:** read, change, write without a lock, and fixed names for temporary files.
- **Fix:** a lock around the log, and a temporary name for each command. Found separately by two reviewers.

## 2026-12-29 — Strength used an outdated data sheet
- **Root cause:** Bambu's old link still serves sheet V2.0 (39 and 35 MPa). V3.0 says 35 and 31.
- **Fix:** 31 along and 14 across. A dated or versioned link is worth looking for.

## 2026-12-29 — A test with a deliberate break kept failing after the break was undone
- **Root cause:** the file went back within the same second and at the same size, so Python kept using its cached copy of the broken one.
- **Fix:** delete `__pycache__`, or run such tests with `PYTHONDONTWRITEBYTECODE=1`.

## 2026-12-29 — A thin fin was missing from the print and the check passed
- **Symptom:** a 0.3 mm fin, 10 mm tall, got no plastic at all, and `ready` handed the file over.
- **Root cause:** the check looked at what is printed, never at what is missing. The slicer drops anything thinner than a line without a word.
- **Fix:** every piece of the model's surface must have plastic near it. Tried on 13 real slices without a false alarm, and on fins pointing up, sideways and flat.

## 2026-12-29 — A download happened although downloads were off
- **Symptom:** `cad run --with meshio` fetched a package and built a 681 MB environment with `UV_OFFLINE=1` set.
- **Root cause:** the `cad` server does the downloading, and only the setting it was started with counts.
- **Fix:** start it with `UV_OFFLINE=1 cad server start`. Tried with a script that names an unknown package: refused, network disabled. Without the server's setting, a script's own header can download too.

## 2026-12-29 — The size check could pass a hole that was solid plastic
- **Symptom:** "hole, 8 mm" passed inside a solid 8 mm block. A bar made of two touching bodies measured as one of them. Sizes written before the models blocked every command.
- **Root cause:** only the number was compared, the nearest surface was taken as the end, and `load` wanted the model to exist already.
- **Fix:** every measured point states `gap` or `plastic`, bodies are counted along the line, and sizes may come first. Found by a reviewer that had not written it.

