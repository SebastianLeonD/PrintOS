# Integrations

## Bambu Studio
`core/slicer.py` runs the installed app's [command line](https://github.com/bambulab/BambuStudio/wiki/Command-Line-Usage). Tested with 2.9.2 on macOS. Elsewhere, set `BAMBU_STUDIO` to the program and `BAMBU_PRESETS` to its `profiles/BBL` folder; nobody has tried that yet.

## Bambu MCP server
Lets an AI app read printer status and read or change settings in a saved project. It cannot start, stop or send a print. Register it in any MCP app as a stdio server, with [uv](https://docs.astral.sh/uv/) installed:

    uv run --script /full/path/to/PrintOS/integrations/bambu/server.py

For printer status, create `~/.config/bambu-mcp/printer.json`, then run `chmod 600` on it. The access code stays in that file.

    {"host": "PRINTER_IP", "serial": "PRINTER_SERIAL", "access_code": "LAN_ACCESS_CODE", "ca_file": "/full/path/to/bambu-ca.pem"}

The server refuses to send the access code unless the printer's certificate is signed by that CA and names that serial.

## Studio
[Studio](https://github.com/amywork777/studio) (MIT, tested with 0.1.23 on macOS) is an app around text-to-cad: chat with an AI, and change the same design script by hand. It needs no setup in PrintOS.

- In Studio, import the project's own folder, `Projects/NAME`. Edit the script in `inputs/`, never the copies in `runs/`. Then `slice` as always.
- Tried with Studio's own editing engine, not yet by hand in its window: change a named size, drill a hole, draw a sketch and cut it, with edits in the script in between. All of it reaches the sliced part. `tests/test_studio.py` repeats this; run it after a Studio update.
- Studio keeps its own `project.json` in `~/studio-projects`, so it does not touch the one from PrintOS.
- The AI inside Studio reads the instruction files in the folder and above it, not your personal ones. Put an `AGENTS.md` above your projects that sends it to PrintOS's `AGENTS.md`, and a `CLAUDE.md` with the line `@AGENTS.md`. For Codex both must be inside the same git repository as the project.
- Where Studio is installed, PrintOS builds with Studio's `cad`, on a server of its own that cannot download (port 3346, files in `~/.printos`). The released `cad` cannot build sketches drawn in Studio. Keep `uv.toml` files out of the folders above a design: `cad` then downloads a separate 240 MB environment for it. `python3 -m core cad ...` runs the right one by hand.
- text-to-cad already has an MCP server, `cad mcp`. It shows a model and reads what you selected in it. Building, checking and slicing are commands, so PrintOS has no second server.

To keep designs on your computer: turn off Settings > About > Share usage data (counts only, no designs), do not sign in to GitHub there, and do not use Back up. What you type to the AI, and the files it reads, still go to that AI's company. A script that asks for extra packages can download them when Studio itself runs it.

## Recommended, installed separately
| Project | For | License | Why it is not copied here |
|---|---|---|---|
| [text-to-cad](https://github.com/earthtojake/text-to-cad) 0.11.30 | CAD, live view, strength simulation | MIT | The program is large. Its `cad` and `fea` skills are copied, see below |
| [CadQuery](https://github.com/CadQuery/cadquery) | CAD scripts | Apache 2.0 | Fetched by `uv` when a design needs it |
| [Graphify](https://github.com/Graphify-Labs/graphify) 0.9.120 | A map of how notes, skills and code connect | Apache 2.0 | A separate program; everything works without it |

### Graphify
`graphify update .` draws the map into `graphify-out/`, which stays on your computer. `graphify hook install` redraws it after every commit. `search` reads the map to name the notes linked to its best answer, so link notes to each other with normal Markdown links. When changing PrintOS, `graphify affected NAME` shows what uses a function.

### text-to-cad
    uv tool install cad==0.11.30
    cad telemetry off
    cad update auto off

It downloads about 500 MB the first time it is used. It sends usage statistics unless turned off, as above. `skills/cad` and `skills/fea` are copies from its version 0.11.30 (commit 5ee29e3), under the MIT license in each folder. Only two lines were added: which `cad` to run here, and that downloads need the owner's yes. Put them back after an update. Update the program and both folders together.

PrintOS adds what it leaves out: printed layers are weaker than the plastic. `core/strength.py` reads the same solution and works out the pull and shear between layers for each print pose.

Looked at and left out: [Flowful CAD skill](https://github.com/flowful-ai/cad-skill) allows noncommercial use only, which does not fit an MIT project. [Tweaker-3](https://github.com/ChristophSchranz/Tweaker-3) (GPL) guesses a good pose; `orient` slices each pose instead.
