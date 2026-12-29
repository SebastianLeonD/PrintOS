# PrintOS

Instructions, knowledge and one tool that let any AI agent prepare 3D prints properly: Claude Code, Codex, Gemini CLI or another that can read files and run commands.

You say "make me a clip for this cable". The agent designs it, tries it in several poses, slices it in Bambu Studio, and gives you a file to print with a picture and the numbers. PrintOS makes sure of the parts agents forget:

- **The file matches the design.** Every slice rebuilds the model from its source, so an old export cannot slip through.
- **The model is the size you asked for.** Holes, walls and lengths are measured on the finished model, not taken from the design script.
- **The settings are really in the file.** Walls, infill, supports, filament and plate are read back from the sliced file.
- **Nothing is printed over thin air.** Lines that start in mid-air, stick out or span too far are found in the print path itself.
- **A failed check blocks the file.** On a Mac, only a click by you in a window can let it through, and that is recorded.
- **The record writes itself.** Each project has a `PROJECT.md` with the picture, numbers, history and how the prints came out.

With [text-to-cad](https://github.com/earthtojake/text-to-cad) installed you can also watch the part change live, and test whether it holds a weight **in each print pose**, because prints split between their layers:

```text
rotate x,y,z     times stronger  gives way first
0,0,0                       2.8  in the plastic, 13.1 MPa near (0, -27, 19)  <- now
90,0,0                      1.1  between layers, 14.1 MPa near (6, -43, 9)
```

It never starts a print. Passing the checks does not prove that a part fits or is strong enough.

## What you need
- A Mac with [Bambu Studio](https://bambulab.com/en/download/studio). Tested with version 2.9.2 and an A1 profile. Other systems and printers are untested.
- Python 3.11 or newer. PrintOS itself needs no packages.
- [uv](https://docs.astral.sh/uv/) for designs written in CadQuery and for the optional [Bambu MCP server](integrations/README.md).

## Start
```sh
git clone https://github.com/SebastianLeonD/PrintOS.git
cd PrintOS
```
Open the folder in your AI agent and ask for something. It reads [AGENTS.md](AGENTS.md), and your projects go in a `Projects` folder beside this one, never inside it.

There is also an app: every part in 3D on the plate, whether it can be printed, how it came out, and a chat with your own [Claude Code](https://claude.com/code) that asks before it changes anything. You can watch the real print lines grow layer by layer, see joints move and where a part would give way first, tap a place to measure it or to tell Claude about it, cut it open, push on it or heat it, compare versions, change a size and go back, all without a command. Drop in an STL or 3MF from elsewhere and it becomes a part too. It runs on your computer only.
```sh
python3 -m app                       # in the browser
tools/window.sh ~/Applications       # or build a Mac window for it, needs Apple's command line tools
```
With [Tailscale](https://tailscale.com) on both, "On your phone" in the app opens it to your own devices. For Expo Go: `(cd phone && npm install)` once, then `tools/phone.sh`.

By hand:
```sh
python3 -m core new ../Projects/clip "A clip that holds a 6 mm cable under a desk"
# put clip.stl in ../Projects/clip/inputs, then fill in models and settings in project.json
python3 -m core orient ../Projects/clip
python3 -m core slice ../Projects/clip --why "first version"
python3 -m core ready ../Projects/clip ~/Desktop/clip.3mf
python3 -m core note ../Projects/clip "holds well, a bit tight" --result
python3 -m core search "what gap for a sliding joint"
```
`orient` slices the part standing on each side, and on its largest slanted faces, and compares them. For an upside-down L shape:

```text
rotate x,y,z     minutes   grams  support g  loose mm  bridge mm  checks
90,0,0                25     7.0        0.0         0        2.0  passed
180,0,0               44     7.1        0.0         0        2.0  passed
0,0,0                 44     7.1        0.0      96.8        2.0  96.8 mm of overhang wall sticks out over nothing
```

## More
[Skills](skills/) · [Knowledge](knowledge/README.md) · [How it works](ARCHITECTURE.md) · [Bambu MCP and other projects](integrations/README.md) · [What is next](NOW.md) · MIT [license](LICENSE)

Not affiliated with Bambu Lab.
