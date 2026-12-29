# Older issues

## 2026-12-28 — A stopped slice left "Checks passed" on the page
- **Root cause:** `PROJECT.md` was written only at the end of a command.
- **Fix:** written when a run starts and after every command, including refused ones.

## 2026-12-28 — Curves were measured as straight lines
- **Symptom:** a good slice measured 8.6 mm printed over nothing.
- **Root cause:** G2 and G3 arcs were treated as shortcuts across the hole they go round.
- **Fix:** arcs are followed.

## 2026-12-28 — A print without supports and with 2 walls instead of 6 passed
- **Root cause:** the checks covered printer, plate and filament only.
- **Fix:** walls, infill and supports must be decided, and every setting is read back from the sliced file.

## 2026-12-28 — The MCP server trusted too much
- **Symptom:** a downloaded project could name slicer options that write files, and the access code went to any printer with a valid certificate.
- **Fix:** only names in Bambu's own process preset pass, and the certificate must name the printer's serial.

## 2026-12-26 — Checking an old slice again made it count as current
- **Fix:** only a new slice can do that.
