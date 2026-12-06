"""Find a `prod.keys` file inside a folder (for example an unpacked repack) without ever showing what is in it.

GameMaster ships, downloads and generates no keys. This only points at a file the user already has, in a folder
the user chose, so a Switch 1 build can use it without the user hunting for the path.
"""
import os
import re
from pathlib import Path

MAX_BYTES = 2 * 1024 * 1024          # a keys file is a few KB; anything big is something else
MAX_DEPTH = 4
# Names that appear in a Switch keys file. Only the names are checked, never printed.
MARKERS = ("header_key", "master_key_00", "aes_kek_generation_source", "key_area_key_application_source")
_KEY_LINE = re.compile(r"^\s*[a-z0-9_]+\s*=\s*[0-9a-fA-F]+\s*$")


def looks_like_keys(path: Path) -> bool:
    """True when the file has the shape of a keys file: `name = hex` lines and at least one well-known key name."""
    try:
        if path.stat().st_size > MAX_BYTES or path.stat().st_size == 0:
            return False
        text = path.read_text(errors="ignore")
    except OSError:
        return False
    lines = [l for l in text.splitlines() if _KEY_LINE.match(l)]
    return len(lines) >= 5 and any(m in text for m in MARKERS)


def find_keys(folder: Path) -> Path | None:
    """The first valid `prod.keys` under `folder`, up to a few levels down; None when there is none."""
    folder = Path(folder)
    if not folder.is_dir():
        return None
    base = len(folder.parts)
    for root, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if len(Path(root, d).parts) - base < MAX_DEPTH)
        for name in sorted(files):
            if name.lower() == "prod.keys":
                path = Path(root, name)
                if not path.is_symlink() and looks_like_keys(path):
                    return path
    return None
