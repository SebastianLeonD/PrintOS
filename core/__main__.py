"""Local PrintOS project manager."""
import argparse
import hashlib
import json
import re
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


def route(request):
    routes = read(ROOT / "workflows/routes.json")
    for name, terms in routes.items():
        if name in ("design", "print") or any(
            re.search(r"\b" + re.escape(term.lower()) + r"s?\b", request.lower())
            for term in terms
        ):
            yield f"skills/{name}/SKILL.md"


def snapshot(project, profile):
    paths = [project / "project.json", *sorted((project / "inputs").rglob("*"))]
    result = {str(p.relative_to(project)): digest(p) for p in paths if p.is_file()}
    result["profile"] = digest(profile)
    result["validator"] = digest(ROOT / "validators/bambu.py")
    return result


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(required=True, dest="command")
    for cmd in ("new", "plan", "verify", "status", "search"):
        sub = commands.add_parser(cmd)
        if cmd != "search":
            sub.add_argument("project", type=Path)
        if cmd in ("new", "search"):
            sub.add_argument("text")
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
    if args.command == "status":
        if not report.exists():
            raise SystemExit("Unverified")
        last = read(report)
        plate = p / last["plate"]
        if (last["inputs"] != snapshot(p, profile) or not plate.is_file()
                or last["sha256"] != digest(plate)):
            raise SystemExit("Stale verification")
        if last["errors"]:
            raise SystemExit("\n".join(last["errors"]))
        print("Sliced file checks current:", plate)
        return
    plate = args.plate.resolve()
    if not plate.is_relative_to(p / "outputs") or not plate.is_file():
        parser.error("Supply a sliced project in the project's outputs directory")
    before = snapshot(p, profile)
    if not any(k.startswith("inputs/") for k in before):
        parser.error("Add model sources to inputs first")
    checksum = digest(plate)
    errors = check(plate, read(profile))
    if before != snapshot(p, profile) or digest(plate) != checksum:
        raise SystemExit("Files changed during verification")
    save(report, dict(inputs=before, plate=str(plate.relative_to(p)),
                      sha256=checksum, errors=errors))
    if errors:
        raise SystemExit("\n".join(errors))
    print("Sliced file checks passed:", plate)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError) as exc:
        raise SystemExit(str(exc))
