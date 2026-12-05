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


def test_toml_overrides(tmp_path):
    f = tmp_path / "gamemaster.toml"
    f.write_text('mng_python = "python3.14"\nnx2apple_repo = "~/elsewhere/NX2Apple"\n')
    cfg = load_config(f)
    assert cfg.mng_python == "python3.14"
    assert cfg.nx2apple_repo == Path.home() / "elsewhere/NX2Apple"
