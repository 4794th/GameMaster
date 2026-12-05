"""Switch dump -> Mac app (nxb) or iPhone/iPad IPA (build_ipa_from_nsp.py), through NX2Apple.

Commands follow NX2Apple's BUILDING.md. Installing the IPA on a paired device is not done here.
"""
import os
from pathlib import Path

from ..config import Config
from ..errors import GameMasterError
from ..targets import Target
from .base import Step


class Nx2AppleBackend:
    def __init__(self, cfg: Config):
        self.cfg = cfg

    def plan(self, src: Path, target: Target, out: Path, name: str, keys: Path | None) -> list[Step]:
        src = Path(src)
        needs_keys = src.suffix.lower() != ".nup"          # Switch 2 dumps need no prod.keys
        if needs_keys and keys is None:
            raise GameMasterError("Switch 1 input needs your prod.keys: pass --keys <file>")
        key_args = ["-k", str(keys)] if needs_keys else []
        repo = self.cfg.nx2apple_repo
        if target == Target.IOS:
            venv = Path(repo) / ".venv"                              # has the pip packages BUILDING.md installs
            venv_python = venv / "bin/python"
            python = str(venv_python) if venv_python.exists() else "python3"
            # The script runs its own steps through `python3` from PATH, so a Python venv active in the
            # caller's shell (e.g. another project's) would be picked instead: put NX2Apple's first.
            env = ({"PATH": f"{venv / 'bin'}:{os.environ.get('PATH', '')}", "VIRTUAL_ENV": str(venv)}
                   if venv_python.exists() else {})
            ipa = Path(out) / f"{name}.ipa"
            return [Step([python, "engine/scripts/build_ipa_from_nsp.py", str(src), *key_args,
                          "--app-name", name, "-o", str(ipa)], repo, env)]
        app = Path(out) / f"{name}.app"
        work = Path.home() / "Library/Caches/NX2Apple/nxkit" / name
        argv = [self.cfg.nxb, "build", str(src), *key_args, "--platform", "mac",
                "-o", str(app), "--work-dir", str(work), "--progress", "json"]
        env = {"NXB_NXKIT_HOST": self.cfg.nxkit_host} if self.cfg.nxkit_host else {}
        return [Step(argv, repo, env)]
