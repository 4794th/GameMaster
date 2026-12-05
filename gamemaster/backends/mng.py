"""Switch / Switch 2 dump -> Mac app, through MacNativeGames' build_app.py."""
from pathlib import Path

from ..config import Config
from ..errors import GameMasterError
from ..targets import Target
from .base import Step


class MngBackend:
    def __init__(self, cfg: Config):
        self.cfg = cfg

    def plan(self, src: Path, target: Target, out: Path, name: str, keys: Path | None) -> list[Step]:
        if target != Target.MAC:
            raise GameMasterError("the MacNativeGames engine builds Mac apps only (try --engine nx2apple)")
        app = Path(out) / f"{name}.app"
        return [Step([self.cfg.mng_python, "build_app.py", str(src), "-o", str(app)], self.cfg.mng_repo)]
