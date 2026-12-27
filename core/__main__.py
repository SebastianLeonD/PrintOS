"""Local PrintOS project manager."""
import argparse
import hashlib
import json
import os
import subprocess
from tempfile import mkdtemp
from core.routing import route
from pathlib import Path
from tempfile import NamedTemporaryFile

from validators.bambu import check

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def save(path, data):
    with NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf8", delete=False) as f:
        f.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    Path(f.name).replace(path)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def snapshot(project, profile):
    paths = [project / "project.json", *sorted((project / "inputs").rglob("*"))]
    result = {str(p.relative_to(project)): digest(p) for p in paths if p.is_file()}
    result["profile"] = digest(profile)
    result["validator"] = digest(ROOT / "validators/bambu.py")
    return result


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(required=True, dest="command")
    for cmd in ("new", "plan", "slice", "verify", "status", "search"):
        sub = commands.add_parser(cmd)
        if cmd != "search":
            sub.add_argument("project", type=Path)
        if cmd in ("new", "search"):
            sub.add_argument("text")
        if cmd == "slice":
            sub.add_argument("--source-note", required=True, type=str.strip)
        if cmd == "verify":
            sub.add_argument("plate", type=Path)
    args = parser.parse_args()
    if args.command == "search":
        for folder in ("skills", "knowledge"):
            for path in sorted((ROOT / folder).rglob("*.md")):
                for line in path.read_text().splitlines():
                    if args.text.casefold() in line.casefold():
                        print(path.relative_to(ROOT), line[:200])
                        break
        return
    p = args.project.resolve()
    if p == ROOT or ROOT in p.parents:
        parser.error("Choose a private project outside PrintOS")
    if args.command == "new":
        config = read(ROOT / "templates/project.json")
        config["request"] = args.text
        p.mkdir(parents=True, exist_ok=False)
        (p / "inputs").mkdir()
        (p / "outputs").mkdir()
        save(p / "project.json", config)
    config = read(p / "project.json")
    if args.command in ("new", "plan"):
        print(config["request"], *route(config["request"]), sep="\n")
        return
    profile = ROOT / "profiles" / (config["profile"] + ".json")
    report = p / "verification.json"
    latest = p / "latest.json"
    if args.command == "slice":
        source = p / "inputs/project.3mf"
        if not source.is_file() or not args.source_note:
            parser.error("Provide inputs/project.3mf and describe its CAD origin")
        before = snapshot(p, profile)
        folder = Path(mkdtemp(dir=p / "outputs", prefix="run-"))
        plate = folder / "slice.3mf"
        studio = Path(os.environ.get("BAMBU_STUDIO",
                      "/Applications/BambuStudio.app/Contents/MacOS/BambuStudio")).resolve()
        command = [str(studio), "--slice", "0", "--outputdir", str(folder),
                   "--export-3mf", plate.name, str(source)]
        receipt = dict(inputs=before, plate=str(plate.relative_to(p)), command=command,
                       source_note=args.source_note, request=config["request"],
                       decisions=config.get("decisions", []), state="pending")
        record = folder / "run.json"
        save(record, receipt)
        save(latest, {"pending": str(folder)})
        save(report, {"pending": str(folder)})
        try:
            receipt["studio_sha256"] = digest(studio)
            with (folder / "studio.log").open("wb") as log:
                subprocess.run(command, cwd=folder, stdout=log, stderr=subprocess.STDOUT,
                               timeout=600, check=True)
            receipt["sha256"] = digest(plate)
            if before != snapshot(p, profile):
                raise ValueError("Inputs changed during slicing")
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            save(record, dict(receipt, state="failed", reason=str(exc)))
            raise SystemExit(f"Slice failed: {exc}. See {folder}")
        save(record, dict(receipt, state="sliced"))
        if read(latest).get("pending") != str(folder):
            raise SystemExit("Superseded by another run")
        save(latest, {"plate": receipt["plate"], "receipt": digest(record)})
        args.plate = plate
    if args.command == "status":
        if not report.exists():
            raise SystemExit("Unverified")
        last = read(report)
        if "pending" in last:
            raise SystemExit("Incomplete slice. Inspect " + last["pending"])
        plate = p / last["plate"]
        if (last["inputs"] != snapshot(p, profile) or not plate.is_file()
                or last["sha256"] != digest(plate)):
            raise SystemExit("Stale verification")
        if last["errors"]:
            raise SystemExit("\n".join(last["errors"]))
        args.plate = plate
    plate = args.plate.resolve()
    if not plate.is_relative_to(p / "outputs") or not plate.is_file():
        parser.error("Supply a sliced project in the project's outputs directory")
    before = snapshot(p, profile)
    if not any(k.startswith("inputs/") for k in before):
        parser.error("Add model sources to inputs first")
    checksum = digest(plate)
    errors = check(plate, read(profile))
    record = plate.parent / "run.json"
    run = read(record) if record.is_file() else {}
    current = read(latest) if latest.exists() else {}
    matched = (current.get("plate") == str(plate.relative_to(p))
               and record.is_file() and current.get("receipt") == digest(record)
               and run.get("state") == "sliced" and run.get("inputs") == before
               and run.get("plate") == str(plate.relative_to(p))
               and run.get("sha256") == checksum)
    if not matched:
        errors.append("Missing or stale run evidence. Run slice on the current configured project.")
    if before != snapshot(p, profile) or digest(plate) != checksum:
        raise SystemExit("Files changed during verification")
    if args.command != "status" and (matched or not latest.exists()):
        result = dict(inputs=before, plate=str(plate.relative_to(p)),
                      sha256=checksum, errors=errors)
        save(report, result)
        if matched:
            save(plate.parent / "checks.json", result)
    if errors:
        raise SystemExit("\n".join(errors))
    print("Slice checks passed. CAD freshness and visual review unverified:", plate)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError) as exc:
        raise SystemExit(str(exc))
