"""Where the three backend repos live, read from ~/.config/gamemaster.toml (or the file GAMEMASTER_CONFIG names,
which the GameMaster app sets so its own checkouts never mix with yours)."""
import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

CONFIG_PATH = Path.home() / ".config/gamemaster.toml"


def config_path() -> Path:
    override = os.environ.get("GAMEMASTER_CONFIG")
    return Path(override).expanduser() if override else CONFIG_PATH


@dataclass
class Config:
    porter_repo: Path
    nx2apple_repo: Path
    mng_repo: Path
    mng_python: str
    default_out: Path
    nxb: str = "nxb"             # NX2Apple's nxkit builder (bundled in the launcher app, not in the repo)
    nxkit_host: str = ""         # path for NXB_NXKIT_HOST; empty = not set
    work_root: Path = Path.home() / "Library/Caches/GameMaster/work"   # one work folder per game, see cleanup.py


def _path(value: str) -> Path:
    return Path(value).expanduser()


def load_config(path: Path | None = None) -> Config:
    home = Path.home()
    data = {}
    f = path or config_path()
    if f.exists():
        data = tomllib.loads(f.read_text())
    return Config(
        porter_repo=_path(data.get("porter_repo", str(home / "Git/mac-game-porter/mac-game-porter"))),
        nx2apple_repo=_path(data.get("nx2apple_repo", str(home / "Git/NX2Apple"))),
        mng_repo=_path(data.get("mng_repo", str(home / "Git/MacNativeGames"))),
        mng_python=data.get("mng_python", "python3.15"),
        default_out=_path(data.get("default_out", str(home / "Applications"))),
        nxb=data.get("nxb", "nxb"),
        nxkit_host=data.get("nxkit_host", ""),
        work_root=_path(data.get("work_root", str(home / "Library/Caches/GameMaster/work"))),
    )
