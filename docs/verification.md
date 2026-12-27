# Verification scope
One verification.json per project records the last checked slice, errors, and fingerprints of inputs, project metadata, profile, validator and output. Status recomputes fingerprints on demand. It cannot observe files outside those locations or prevent direct edits. Keep the active source set complete and use one project per independently checked plate.

The default profile checks a single A1 plate with a 0.4 mm nozzle, white PLA and textured PEI. The validator checks selected project settings, slice metadata, a layer header and the embedded G-code checksum. Use trusted local archives.

Rechecking an old slice against changed inputs cannot establish provenance. Regenerate and reslice first. Verify process settings, geometry, support access and plate preview separately. The CLI neither promotes files nor controls hardware.
