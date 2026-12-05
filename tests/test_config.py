from pathlib import Path

from gamemaster.config import load_config


def test_defaults_when_no_file(tmp_path):
    cfg = load_config(tmp_path / "missing.toml")
    home = Path.home()
    assert cfg.porter_repo == home / "Git/mac-game-porter/mac-game-porter"
    assert cfg.nx2apple_repo == home / "Git/NX2Apple"
    assert cfg.mng_repo == home / "Git/MacNativeGames"
    assert cfg.mng_python == "python3.15"
    assert cfg.default_out == home / "Applications"


def test_the_gamemaster_config_variable_picks_the_file(tmp_path, monkeypatch):
    f = tmp_path / "app-config.toml"
    f.write_text('mng_repo = "/managed/MacNativeGames"\nwork_root = "/managed/work"\n')
    monkeypatch.setenv("GAMEMASTER_CONFIG", str(f))
    cfg = load_config()
    assert cfg.mng_repo == Path("/managed/MacNativeGames") and cfg.work_root == Path("/managed/work")


def test_without_the_variable_the_home_config_is_used(monkeypatch):
    monkeypatch.delenv("GAMEMASTER_CONFIG", raising=False)
    from gamemaster import config
    assert config.config_path() == Path.home() / ".config/gamemaster.toml"


def test_toml_overrides(tmp_path):
    f = tmp_path / "gamemaster.toml"
    f.write_text('mng_python = "python3.14"\nnx2apple_repo = "~/elsewhere/NX2Apple"\n')
    cfg = load_config(f)
    assert cfg.mng_python == "python3.14"
    assert cfg.nx2apple_repo == Path.home() / "elsewhere/NX2Apple"
