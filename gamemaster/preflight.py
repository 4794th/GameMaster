"""Machine checks run before any backend starts. Returns problems; never changes anything."""
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

from .config import Config
from .detect import InputKind
from .targets import Target

GB = 1 << 30


class Problem(str):
    """A preflight problem: the text a person reads, plus a stable `code` a front end can act on."""
    code: str

    def __new__(cls, message: str, code: str = "error"):
        obj = super().__new__(cls, message)
        obj.code = code
        return obj


MIN_FREE = {InputKind.REPACK: 8 * GB, InputKind.WINDOWS: 8 * GB, InputKind.SWITCH1: 40 * GB, InputKind.SWITCH2: 40 * GB,
            InputKind.DUMP: 40 * GB}
ICLOUD_DIRS = ("Desktop", "Documents", "Library/Mobile Documents")


def is_icloud_path(path: Path, home: Path | None = None) -> bool:
    home = home or Path.home()
    return any(Path(path).is_relative_to(home / d) for d in ICLOUD_DIRS)


def stale_staging(out: Path) -> list[Path]:
    """Leftover '<name>.ready' staging folders from a failed build, next to the output."""
    out = Path(out)
    found = [out.parent / f"{prefix}{out.name}.ready" for prefix in ("", ".")]
    return [p for p in found if p.exists()]


def _default_free_bytes(path: Path) -> int:
    probe = Path(path)
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    return shutil.disk_usage(probe).free


def _metal_available() -> bool:
    try:
        return subprocess.run(["xcrun", "-sdk", "macosx", "metal", "--version"],
                              capture_output=True).returncode == 0
    except OSError:
        return False


def preflight(kind: InputKind, target: Target, out: Path, cfg: Config, *,
              engine: str = "default",
              free_bytes: Callable[[Path], int] = _default_free_bytes,
              home: Path | None = None,
              metal_check: Callable[[], bool] = _metal_available) -> list[str]:
    problems = []
    out = Path(out)

    repo, label = None, ""
    if kind in (InputKind.REPACK, InputKind.WINDOWS):
        repo, label = cfg.porter_repo, "mac-game-porter"
    elif kind in (InputKind.SWITCH1, InputKind.DUMP) or (kind == InputKind.SWITCH2 and engine == "nx2apple"):
        repo, label = cfg.nx2apple_repo, "NX2Apple"
    elif kind == InputKind.SWITCH2:
        repo, label = cfg.mng_repo, "MacNativeGames"
    if repo is not None and not Path(repo).is_dir():
        problems.append(Problem(f"{label} not found at {repo} (set it in ~/.config/gamemaster.toml)",
                                "backend_missing"))

    if is_icloud_path(out, home):
        problems.append(Problem(f"{out} is in an iCloud-synced folder: iCloud adds FinderInfo to the app, "
                                "which breaks codesign --strict. Use a folder like ~/Applications",
                                "icloud_output"))

    need = MIN_FREE.get(kind)
    if need and free_bytes(out) < need:
        problems.append(Problem(f"free space below {need // GB} GB where {out} will be written", "low_disk"))

    if kind in (InputKind.SWITCH1, InputKind.SWITCH2, InputKind.DUMP) and not metal_check():
        problems.append(Problem("Metal compiler missing: run `xcodebuild -downloadComponent MetalToolchain`",
                                "no_metal"))

    for stale in stale_staging(out):
        problems.append(Problem(f"leftover staging folder {stale} from a failed build; "
                                "remove it yourself (GameMaster never deletes it)", "stale_staging"))
    return problems
