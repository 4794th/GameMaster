from pathlib import Path

import pytest

from gamemaster.backends.porter import PorterBackend
from gamemaster.config import Config
from gamemaster.errors import GameMasterError
from gamemaster.targets import Target


def cfg(tmp_path):
    return Config(tmp_path / "porter", tmp_path / "nx", tmp_path / "mng", "python3.15", tmp_path / "Applications")


def test_porter_plan_argv(tmp_path):
    c = cfg(tmp_path)
    src = Path("/Users/me/Downloads/my repack")
    steps = PorterBackend(c).plan(src, Target.MAC, Path("/Users/me/Applications"), "Ocarina of Time", None)
    assert len(steps) == 1
    assert steps[0].argv == [str(c.porter_repo / "porter.sh"), "install", str(src),
                             "--name", "Ocarina of Time", "--out", "/Users/me/Applications"]
    assert steps[0].cwd == c.porter_repo


def test_porter_rejects_ios(tmp_path):
    with pytest.raises(GameMasterError, match="Wine"):
        PorterBackend(cfg(tmp_path)).plan(Path("/x"), Target.IOS, Path("/o"), "G", None)
