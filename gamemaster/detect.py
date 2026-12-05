"""Classify an input path as a FreeArc repack or a Switch 1 / Switch 2 dump."""
from enum import Enum
from pathlib import Path

ARC_FOOTER = b"ArC\x01"      # same rule as mac-game-porter's is_freearc
ARCHIVE_SUFFIXES = {".bin", ".arc", ".0"}
SWITCH1_SUFFIXES ={".nsp", ".xci"}
SWITCH2_SUFFIXES = {".nup"}


class InputKind(Enum):
    REPACK = "repack"
    SWITCH1 = "switch1"
    SWITCH2 = "switch2"
    UNKNOWN = "unknown"


def _is_freearc(path: Path) -> bool:
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - 4096))
            return ARC_FOOTER in f.read()
    except OSError:
        return False


def _files(folder: Path):
    """The folder's files plus those one level down (repacks sometimes nest)."""
    try:
        for entry in sorted(folder.iterdir()):
            if entry.is_file():
                yield entry
            elif entry.is_dir() and not entry.name.startswith("."):
                try:
                    yield from (e for e in sorted(entry.iterdir()) if e.is_file())
                except OSError:
                    continue
    except OSError:
        return


def _is_repack_folder(folder: Path) -> bool:
    """Same rule as mac-game-porter's is_repack: setup.exe plus a FreeArc archive, both at the top level."""
    try:
        return (folder / "setup.exe").exists() and any(
            p.is_file() and p.suffix.lower() in ARCHIVE_SUFFIXES and _is_freearc(p) for p in folder.iterdir())
    except OSError:
        return False


def _kinds_in(files) -> set:
    kinds = set()
    for f in files:
        suffix = f.suffix.lower()
        if suffix in SWITCH1_SUFFIXES:
            kinds.add(InputKind.SWITCH1)
        elif suffix in SWITCH2_SUFFIXES:
            kinds.add(InputKind.SWITCH2)
    return kinds


def detect(path: Path) -> InputKind:
    path = Path(path).expanduser()
    if path.is_file():
        kinds = _kinds_in([path])
    elif path.is_dir():
        kinds = _kinds_in(_files(path))
        if _is_repack_folder(path):
            kinds.add(InputKind.REPACK)
    else:
        return InputKind.UNKNOWN
    return next(iter(kinds)) if len(kinds) == 1 else InputKind.UNKNOWN
