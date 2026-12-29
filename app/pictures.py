"""Photos the owner sends along in the chat. The chat keeps its own private copy; a part keeps one too, in its photos/ folder."""
import base64
import re
import time
import uuid

from app import parts

MOST, EACH = 6, 2_000_000  # in one message, and bytes of one. The page makes them far smaller
BODY = MOST * EACH * 4 // 3 + 1_000_000
STARTS = {b"\xff\xd8\xff": ("jpg", "image/jpeg"), b"\x89PNG\r\n\x1a\n": ("png", "image/png")}
NAME = re.compile(r"[0-9a-f]{32}\.(jpg|png)")


def kind(data):
    return next((k for start, k in STARTS.items() if data.startswith(start)), None)


def take(sent):
    """Keep what a page sent, all or nothing, and give back the names. What the page says about a picture is not believed."""
    if not isinstance(sent, list) or not all(isinstance(s, str) for s in sent):
        raise ValueError("Those pictures can't be read")
    if len(sent) > MOST:
        raise ValueError(f"At most {MOST} pictures in one message")
    found = []
    for text in sent:
        try:
            data = base64.b64decode(text, validate=True)
        except ValueError:
            raise ValueError("Those pictures can't be read") from None
        if len(data) > EACH:
            raise ValueError("That picture is too large")
        if not kind(data):
            raise ValueError("Only JPEG and PNG pictures can be sent")
        found.append(data)
    folder = parts.DATA / "pictures"
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    folder.chmod(0o700)
    names = []
    for data in found:
        names.append(f"{uuid.uuid4().hex}.{kind(data)[0]}")
        path = folder / names[-1]
        path.touch(mode=0o600, exist_ok=False)
        path.write_bytes(data)
    return names


def read(name):
    path = parts.DATA / "pictures" / name
    if not NAME.fullmatch(name) or not path.is_file():
        raise ValueError("That picture is not there any more")
    return path.read_bytes()


def forget(names):
    for name in names:
        if NAME.fullmatch(name):
            (parts.DATA / "pictures" / name).unlink(missing_ok=True)


def block(name):
    """A picture as Claude's own message format wants it."""
    data = read(name)
    return dict(type="image", source=dict(type="base64", media_type=kind(data)[1], data=base64.b64encode(data).decode()))


def keep(part, names, said=""):
    """Put copies with the part and write that in its log, so that whoever works on it later finds them. Nothing there is ever replaced."""
    folder = parts.folder_of(part) / "photos"
    if folder.is_symlink():
        raise ValueError("photos/ is a link to another folder")
    folder.mkdir(exist_ok=True)
    paths = []
    for name in names:
        path = folder / f"{time.strftime('%Y-%m-%d')}-{name[:8]}{name[32:]}"
        with path.open("xb") as f:
            f.write(read(name))
        paths.append(path)
    said = " ".join(said.split())
    parts.write(part, "note", f"The owner sent {', '.join(f'photos/{p.name}' for p in paths)}" + (f": {said[:300]}" if said else ""))
    return paths
