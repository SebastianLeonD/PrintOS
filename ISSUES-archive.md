# Older issues

## 2026-12-28 — The MCP server trusted too much
- **Symptom:** a downloaded project could name slicer options that write files, and the access code went to any printer with a valid certificate.
- **Fix:** only names in Bambu's own process preset pass, and the certificate must name the printer's serial.

## 2026-12-26 — Checking an old slice again made it count as current
- **Fix:** only a new slice can do that.
