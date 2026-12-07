"""Classify an input path: a FreeArc repack (a container to unpack first), a Switch 1 / Switch 2 dump, or a
Windows game folder."""
import os
from enum import Enum
from pathlib import Path

ARC_FOOTER = b"ArC\x01"      # same rule as mac-game-porter's is_freearc
ARCHIVE_SUFFIXES = {".bin", ".arc", ".0"}
SWITCH1_SUFFIXES = {".nsp", ".xci"}
SWITCH2_SUFFIXES = {".nup"}
CONSOLE_SUFFIXES = SWITCH1_SUFFIXES | SWITCH2_SUFFIXES
# Windows programs that are never the game itself.
NOT_A_GAME_EXE = ("unins", "vcredist", "vc_redist", "dxsetup", "dotnet", "setup")


class InputKind(Enum):
    REPACK = "repack"
    SWITCH1 = "switch1"
    SWITCH2 = "switch2"
    WINDOWS = "windows"       # an unpacked or installed Windows game folder: wrap it with Wine for the Mac
    DUMP = "dump"             # a Switch game already extracted into folders (exefs/romfs): no prod.keys needed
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


def _is_dump_folder(folder: Path) -> bool:
    """A Switch game already extracted into folders, in the layout NX2Apple's pack_dump.py documents: the game's code
    (exefs/main.npdm) directly in the folder, under base/, or under updates/<version>/."""
    try:
        if (folder / "exefs/main.npdm").is_file() or (folder / "base/exefs/main.npdm").is_file():
            return True
        updates = folder / "updates"
        return updates.is_dir() and any((v / "exefs/main.npdm").is_file() for v in updates.iterdir() if v.is_dir())
    except OSError:
        return False


def console_files(folder: Path) -> list[Path]:
    """The Switch files (.nsp .xci .nup) in a folder and one level down."""
    return [f for f in _files(Path(folder)) if f.suffix.lower() in CONSOLE_SUFFIXES]


def _has_game_exe(folder: Path, depth: int = 3) -> bool:
    """A Windows program that looks like a game, within `depth` folders (games nest their exe)."""
    base = len(folder.parts)
    for root, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if not d.startswith(".") and len(Path(root, d).parts) - base < depth]
        for name in files:
            lower = name.lower()
            if lower.endswith(".exe") and not lower.startswith(NOT_A_GAME_EXE):
                return True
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
        if _is_dump_folder(path):
            kinds.add(InputKind.DUMP)
        if not kinds and _has_game_exe(path):
            kinds.add(InputKind.WINDOWS)       # only when there is no console file: an emulator beside one is ignored
    else:
        return InputKind.UNKNOWN
    return next(iter(kinds)) if len(kinds) == 1 else InputKind.UNKNOWN
