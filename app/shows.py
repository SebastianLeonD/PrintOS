"""What a version can show beyond its shape: joints that move, and how near each place is to giving way."""

from app import parts
from core import __main__ as printos


def latest(name):
    found = printos.runs(parts.folder_of(name))
    return found[-1] if found else None


def offered(name):
    """What the newest version has to show, and which of its tests were run before PrintOS kept that."""
    folder = latest(name)
    if not folder:
        return dict(moving=False, strain=[], again=[])
    try:
        measured = "movements" in printos.read(folder / "motion.json")  # a refused model was never moved
    except (OSError, ValueError, TypeError):
        measured = False
    studies = sorted(p.parent for p in folder.glob("strength/*/result.json"))
    moving, strain = (folder / "moving.json").is_file(), [s.name for s in studies if (s / "strain.json").is_file()]
    return dict(moving=moving, strain=strain, again=[kind for kind, old in (("motion", measured and not moving), ("strength", studies and not strain)) if old])


def fetch(name, run, study=None):
    """One of the things offered, only of the version the page is looking at."""
    folder, has = latest(name), offered(name)
    if not folder or folder.name != run or (study not in has["strain"] if study is not None else not has["moving"]):
        raise ValueError("That is not there any more")
    return printos.read(folder / "moving.json" if study is None else folder / "strength" / study / "strain.json")
