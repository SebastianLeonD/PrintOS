# PrintOS
Local tools for AI-assisted print preparation. Use Python 3.11+ from the repository root. No package installation is needed. Point agents without automatic instruction discovery to [AGENTS.md](AGENTS.md).

## Try it
```sh
python3 -m core new ../Projects/clip "Make a clip with a sliding joint"
python3 -m core plan ../Projects/clip
python3 -m core search clearance
```
Keep work outside the checkout. Save source files and slicer presets in the new project's inputs/ folder. Update project.json with design decisions. After slicing in Bambu Studio, save a single sliced project as outputs/clip.3mf and run
```sh
python3 -m core verify ../Projects/clip ../Projects/clip/outputs/clip.3mf
python3 -m core status ../Projects/clip
```
A nonzero exit means the check did not pass. See [verification limits](docs/verification.md).

## Map
- core and templates manage private project records.
- workflows selects [skills](skills/) by keyword. Design and print guidance always accompany fabrication requests.
- [Knowledge](knowledge/) lists engineering sources. [Integrations](integrations/) tracks external tools.
- profiles and validators check sliced files. Run `python3 -m unittest discover -s tests` after changes.
- [Roadmap](roadmap/) separates planned work from available commands.
