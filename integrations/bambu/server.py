# /// script
# requires-python = ">=3.11"
# dependencies = ["mcp>=1.12,<2", "paho-mqtt>=2,<3"]
# ///
"""MCP server: read a printer's status, and read or change the settings of a saved Bambu Studio project."""
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).resolve().parents[2])]
from mcp.server.fastmcp import FastMCP

from core.slicer import STUDIO, list_changes, preset
from lan import status

mcp = FastMCP("Bambu Project Tools")


@mcp.tool()
def printer_status() -> dict:
    """Read the printer's latest report: job, progress, temperatures and errors. Cannot control it."""
    return status()


def project_path(path: str) -> Path:
    project = Path(path).expanduser().resolve(strict=True)
    if not project.is_file() or project.suffix.lower() != ".3mf":
        raise ValueError("Provide the path to a saved Bambu Studio .3mf project.")
    return project


@mcp.tool()
def inspect_project(path: str) -> dict:
    """Read the slicer settings inside a Bambu Studio 3MF."""
    project = project_path(path)
    with ZipFile(project) as archive:
        try:
            settings = json.loads(archive.read("Metadata/project_settings.config"))
        except KeyError as exc:
            raise ValueError("Save this model as a project in Bambu Studio first.") from exc
    return {"project": str(project), "settings": settings}


def overrides(existing: dict, changes: dict) -> list[str]:
    """Turn changes into command options. The file may come from anyone, so its own keys are not trusted:
    only names in Bambu Studio's own presets pass, and never the one that runs a program."""
    allowed = set(preset("process", "0.20mm Standard @BBL A1")) - {"post_process"}
    args = []
    for key, value in changes.items():
        if (key not in allowed or key not in existing or not re.fullmatch(r"[a-z][a-z0-9_]*", key)
                or isinstance(existing[key], (list, dict))):
            raise ValueError(f"Expected a single-value print setting, got {key!r}.")
        args.append(f"--{key.replace('_', '-')}={int(value) if isinstance(value, bool) else value}")
    return args


@mcp.tool()
def apply_settings(path: str, changes: dict[str, str | int | float | bool]) -> dict:
    """Change settings in a saved Bambu 3MF, slice it, and return a new 3MF beside the original.
    Use keys from inspect_project and strings for percentages, such as '25%'.
    The result is NOT checked. For something to print, use PrintOS slice and ready.
    """
    project = project_path(path)
    if not changes:
        raise ValueError("Provide at least one setting to change.")
    settings = inspect_project(str(project))["settings"]
    args = overrides(settings, changes)
    # Process, each filament, printer: the changes Bambu Studio's window keeps when it opens the file.
    listed = list(settings.get("different_settings_to_system") or [""] * (len(settings.get("filament_settings_id", [""])) + 2))
    listed[0] = ";".join(dict.fromkeys([*filter(None, listed[0].split(";")), *changes]))
    if not STUDIO.is_file():
        raise RuntimeError(f"Bambu Studio is missing at {STUDIO}.")
    output = project.with_name(f"{project.stem}-updated.3mf")
    with tempfile.TemporaryDirectory(prefix=".bambu-", dir=project.parent) as scratch:
        result = subprocess.run(
            [str(STUDIO), "--slice", "0", "--outputdir", scratch, "--export-3mf", "project.3mf", *args, str(project)],
            cwd=scratch, capture_output=True, text=True, errors="replace", timeout=600)
        generated = Path(scratch) / "project.3mf"
        if result.returncode or not generated.is_file():
            raise RuntimeError((result.stderr + "\n" + result.stdout)[-5000:].strip()
                               or f"Bambu Studio did not export a project (exit {result.returncode}).")
        list_changes(generated, listed)
        applied = inspect_project(str(generated))["settings"]
        with ZipFile(generated) as archive:
            if not any(re.fullmatch(r"Metadata/plate_\d+\.gcode", name) for name in archive.namelist()):
                raise RuntimeError("The exported project does not contain sliced plates.")
        for revision in range(1, 10000):
            candidate = output if revision == 1 else output.with_stem(f"{output.stem}-{revision}")
            try:
                candidate.hardlink_to(generated)
                break
            except FileExistsError:
                continue
        else:
            raise RuntimeError("Could not allocate a new output filename.")
    return {"project": str(candidate), "settings": {key: applied.get(key) for key in changes}}


if __name__ == "__main__":
    mcp.run()
