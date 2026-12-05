from pathlib import Path

import pytest

from gamemaster.backends.nx2apple import Nx2AppleBackend
from gamemaster.config import Config
from gamemaster.errors import GameMasterError
from gamemaster.targets import Target


def cfg(tmp_path, **kw):
    return Config(tmp_path / "porter", tmp_path / "nx", tmp_path / "mng", "python3.15",
                  tmp_path / "Applications", **kw)


def test_ios_argv_builds_ipa_with_keys(tmp_path):
    c = cfg(tmp_path)
    src = Path("/Users/me/Games/Hades 2")
    steps = Nx2AppleBackend(c).plan(src, Target.IOS, Path("/o dir"), "Hades 2", Path("/Users/me/keys/prod.keys"))
    assert steps[0].argv == ["python3", "engine/scripts/build_ipa_from_nsp.py", str(src),
                             "-k", "/Users/me/keys/prod.keys",
                             "--app-name", "Hades 2", "-o", "/o dir/Hades 2.ipa"]
    assert steps[0].cwd == c.nx2apple_repo


def test_ios_uses_the_repo_venv_python_when_present(tmp_path):
    c = cfg(tmp_path)
    venv_python = c.nx2apple_repo / ".venv/bin/python"
    venv_python.parent.mkdir(parents=True)
    venv_python.write_text("")
    steps = Nx2AppleBackend(c).plan(Path("/g/x.nup"), Target.IOS, Path("/o"), "G", None)
    assert steps[0].argv[0] == str(venv_python)


def test_ios_puts_the_repo_venv_first_on_path(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", "/Users/me/venvs/repack/bin:/usr/bin")
    c = cfg(tmp_path)
    venv_bin = c.nx2apple_repo / ".venv/bin"
    venv_bin.mkdir(parents=True)
    (venv_bin / "python").write_text("")
    env = Nx2AppleBackend(c).plan(Path("/g/x.nup"), Target.IOS, Path("/o"), "G", None)[0].env
    assert env["PATH"] == f"{venv_bin}:/Users/me/venvs/repack/bin:/usr/bin"
    assert env["VIRTUAL_ENV"] == str(c.nx2apple_repo / ".venv")


def test_mac_argv_uses_nxb(tmp_path):
    c = cfg(tmp_path, nxb="/opt/nxb/nxb", nxkit_host="/opt/nxb/nxkit-host")
    steps = Nx2AppleBackend(c).plan(Path("/g/Hades 2"), Target.MAC, Path("/Users/me/Applications"),
                                    "Hades 2", Path("/k/prod.keys"))
    s = steps[0]
    assert s.argv[:3] == ["/opt/nxb/nxb", "build", "/g/Hades 2"]
    assert s.argv[s.argv.index("-k") + 1] == "/k/prod.keys"
    assert s.argv[s.argv.index("--platform") + 1] == "mac"
    assert s.argv[s.argv.index("-o") + 1] == "/Users/me/Applications/Hades 2.app"
    assert "--progress" in s.argv and s.argv[s.argv.index("--progress") + 1] == "json"
    assert s.env == {"NXB_NXKIT_HOST": "/opt/nxb/nxkit-host"}


def test_switch1_without_keys_names_the_flag(tmp_path):
    with pytest.raises(GameMasterError, match="--keys"):
        Nx2AppleBackend(cfg(tmp_path)).plan(Path("/g/game.nsp"), Target.MAC, Path("/o"), "G", None)


def test_nup_needs_no_keys(tmp_path):
    steps = Nx2AppleBackend(cfg(tmp_path)).plan(Path("/g/x.nup"), Target.MAC, Path("/o"), "G", None)
    assert "-k" not in steps[0].argv
