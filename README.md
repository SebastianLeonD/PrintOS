# PrintOS
Local tools for AI-assisted print preparation. Use Python 3.11+ from the repository root. No package installation is needed. Point agents without automatic instruction discovery to [AGENTS.md](AGENTS.md).

## Try it
```sh
python3 -m core new ../Projects/clip "Make a clip with a sliding joint"
python3 -m core plan ../Projects/clip
python3 -m core search clearance
```
Keep work outside the checkout. Save source files and slicer presets in the new project's inputs/ folder. Update project.json with design decisions. Regenerate the model and save a configured single-plate Bambu project as inputs/project.3mf. Describe the actual source in the note.
```sh
python3 -m core slice ../Projects/clip --source-note "Regenerated from clip.py and checked dimensions"
python3 -m core status ../Projects/clip
```
Set BAMBU_STUDIO to the executable outside the standard Mac location. Use `python3 -m core verify PROJECT PLATE` with the printed output path to recheck a current run. Earlier manual slices need a new run.
A nonzero exit means the check did not pass. See [verification limits](docs/verification.md).

## Map
- core and templates manage private project records.
- workflows selects [skills](skills/) by keyword. Design and print guidance always accompany fabrication requests.
- [Knowledge](knowledge/) lists engineering sources. [Integrations](integrations/) tracks external tools.
- profiles and validators check sliced files. Run `python3 -m unittest discover -s tests` after changes.
- [Roadmap](roadmap/) separates planned work from available commands.
