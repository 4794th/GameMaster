"""FreeArc repack -> Mac app, through mac-game-porter (Wine + GPTK)."""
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
            raise GameMasterError("a Windows repack can only be built for Mac: "
                                  "iPhone/iPad cannot run Wine or Game Porting Toolkit")
        repo = self.cfg.porter_repo
        return [Step([str(repo / "porter.sh"), "install", str(src), "--name", name, "--out", str(out)], repo)]
