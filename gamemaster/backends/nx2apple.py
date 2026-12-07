"""Switch dump -> Mac app (nxb) or iPhone/iPad IPA (build_ipa_from_nsp.py), through NX2Apple.

Commands follow NX2Apple's BUILDING.md. Installing the IPA on a paired device is not done here.
"""
import os
import sys
from dataclasses import dataclass
from pathlib import Path

from ..config import Config
from ..detect import InputKind, detect
from ..errors import GameMasterError
from ..targets import Target
from .base import Step


@dataclass
class InstallRequest:
    """Build with Xcode under the user's own team and install on the phone (keeps the memory entitlement)."""
    team: str
    device: str | None = None
    push_romfs: bool = False


class Nx2AppleBackend:
    def __init__(self, cfg: Config):
        self.cfg = cfg

    def plan(self, src: Path, target: Target, out: Path, name: str, keys: Path | None,
             romfs: str = "bundle", shader_files: bool = False,
             install: InstallRequest | None = None, icon: Path | None = None,
             fallback_icon: Path | None = None, work_dir: Path | None = None) -> list[Step]:
        src = Path(src)
        # No prod.keys for: a Switch 2 .nup (or a folder holding one) and a game already extracted into folders (a dump)
        needs_keys = not (src.suffix.lower() == ".nup"
                          or (src.is_dir() and detect(src) in (InputKind.SWITCH2, InputKind.DUMP)))
        if needs_keys and keys is None:
            raise GameMasterError("Switch 1 input needs your prod.keys: pass --keys <file>", "missing_keys")
        key_args = ["-k", str(keys)] if needs_keys else []
        repo = self.cfg.nx2apple_repo
        venv = Path(repo) / ".venv"                                  # has the pip packages BUILDING.md installs
        venv_python = venv / "bin/python"
        python = str(venv_python) if venv_python.exists() else "python3"
        # The script runs its own steps through `python3` from PATH, so a Python venv active in the
        # caller's shell (e.g. another project's) would be picked instead: put NX2Apple's first.
        env = ({"PATH": f"{venv / 'bin'}:{os.environ.get('PATH', '')}", "VIRTUAL_ENV": str(venv)}
               if venv_python.exists() else {})
        work_args = ["--work-dir", str(work_dir)] if work_dir else []
        if target == Target.MAC:
            # NX2Apple's own, documented Mac mode: a self-contained, double-clickable app of the game.
            app = Path(out) / f"{name}.app"
            return [Step([python, "engine/scripts/build_ipa_from_nsp.py", str(src), *key_args,
                          "--app-name", name, "--platform", "mac-app", *work_args, "-o", str(app)], repo, env)]
        if target == Target.IOS:
            # --icon always wins; --fallback-icon only when the game carries none (a NUP or dump may not)
            icon_args = ([*("--icon", str(icon))] if icon else []) + \
                        ([*("--fallback-icon", str(fallback_icon))] if fallback_icon else [])
            if install:
                if not work_dir:
                    raise GameMasterError("--install needs a work folder (the Xcode project and its build live there)")
                work = work_dir
                prepare =[python, "engine/scripts/build_ipa_from_nsp.py", str(src), *key_args,
                           "--app-name", name, "--prepare-xcode", "--team-id", install.team,
                           "--work-dir", str(work), *icon_args,
                           # NX2Apple's shared Xcode workspace would sit beside the input; keep it with the rest
                           "--xcode-workspace", str(work / "NxNative.xcworkspace")]
                finish = [sys.executable, "-m", "gamemaster.ios_install", "--work-dir", str(work),
                          "--team", install.team, "--nx2apple-repo", str(repo)]
                if install.device:
                    finish += ["--device", install.device]
                if install.push_romfs:
                    finish.append("--push-romfs")
                return [Step(prepare, repo, env), Step(finish, repo, env)]
            ipa = Path(out) / f"{name}.ipa"
            # 'separate' keeps the game files out of the IPA (a small install); they are copied to the
            # phone once with the push_romfs.sh command the build prints at the end.
            romfs_args = ["--romfs", romfs] if romfs != "bundle" else []
            if shader_files:                    # the shader library as many files, not one multi-GB file
                romfs_args.append("--shader-files")
            return [Step([python, "engine/scripts/build_ipa_from_nsp.py", str(src), *key_args,
                          "--app-name", name, *romfs_args, *icon_args, *work_args, "-o", str(ipa)], repo, env)]
        raise GameMasterError(f"NX2Apple cannot build for {target}", "target_unavailable")
