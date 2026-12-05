from pathlib import Path

import pytest

from gamemaster.backends.mng import MngBackend
from gamemaster.config import Config
from gamemaster.errors import GameMasterError
from gamemaster.targets import Target


def cfg(tmp_path):
    return Config(tmp_path / "porter", tmp_path / "nx", tmp_path / "mng", "python3.15", tmp_path / "Applications")


def test_mng_plan_argv_for_nup(tmp_path):
    c = cfg(tmp_path)
    src = Path("/Users/me/Downloads/repack-extracted/0400486024dec000_v131072.nup")
    steps = MngBackend(c).plan(src, Target.MAC, Path("/Users/me/Applications"), "Ocarina of Time", None)
    assert len(steps) == 1
    assert steps[0].argv == ["python3.15", "build_app.py", str(src),
                             "-o", "/Users/me/Applications/Ocarina of Time.app"]
    assert steps[0].cwd == c.mng_repo


def test_mng_rejects_ios(tmp_path):
    with pytest.raises(GameMasterError, match="--engine nx2apple"):
        MngBackend(cfg(tmp_path)).plan(Path("/x.nup"), Target.IOS, Path("/o"), "G", None)
