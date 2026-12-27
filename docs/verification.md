# Verification rules and decisions
1. Use one trusted local project per plate and one writer at a time. Keep sources and settings under inputs/. Only a successful Bambu run on inputs/project.3mf establishes slice evidence.
2. Each outputs/run-* keeps run.json with the command, source note, request, decisions, executable and file fingerprints, plus studio.log and checks.json when available. latest.json binds the current attempt to the entire completed receipt. Failed attempts block older successes. Inspect the log and rerun slice to recover.
3. Status rechecks verification.json against current sources, configuration, profile, validator, receipt and plate. Verify cannot renew stale evidence. Fingerprinting follows the [DVC dependency approach](https://doc.dvc.org/command-reference/repro). Local records assume trusted files and are not signed.
4. The A1 check expects a single plate with no skipped objects, relative extrusion on a marked model path, a matching checksum, white PLA, textured PEI and a 0.4 mm nozzle. Other dialects can fail. Inspect settings, supports and geometry separately.
5. Source notes are human or agent statements. CAD regeneration, correct assembly, visual approval and physical fit remain unverified. Never auto-promote a slice. No hardware operations.

## Issue history
- Rechecking unrelated slices used to refresh their evidence. Replaced with fresh-run receipts.
- Old successes could mask newer failures and incomplete receipts could pass. Bound the latest attempt and full receipt digest.
- Header-only toolpaths and partially skipped plates passed. Added motion and object checks.
- Interlocking parts missed fit guidance. Added interface terms and tests for read-only reviews. Routing remains advisory.
