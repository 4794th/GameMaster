"""Windows game -> Mac app (Wine + GPTK), and repack -> unpacked folder, through mac-game-porter."""
from pathlib import Path

from ..config import Config
from ..errors import GameMasterError
from ..targets import Target
from .base import Step


class PorterBackend:
    def __init__(self, cfg: Config):
        self.cfg = cfg

    def plan(self, src: Path, target: Target, out: Path, name: str, keys: Path | None) -> list[Step]:
        if target != Target.MAC:
            raise GameMasterError("a Windows game can only be built for Mac: "
                                  "iPhone/iPad cannot run Wine or Game Porting Toolkit", "windows_to_ios")
        repo = self.cfg.porter_repo
        # `install` on a plain folder clones the game into the porter's own games folder and wraps it, so the app
        # keeps working after GameMaster's unpacked copy is cleaned up.
        return [Step([str(repo / "porter.sh"), "install", str(src), "--name", name, "--out", str(out)], repo)]

    def extract_plan(self, repack: Path, dest: Path) -> list[Step]:
        """Only unpack a repack into `dest` (no Wine app): the decoders run under Wine, then the files are ready."""
        repo = self.cfg.porter_repo
        return [Step([str(repo / "porter.sh"), "extract", str(repack), str(dest)], repo)]
