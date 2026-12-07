from pathlib import Path

import pytest

from gamemaster.cli import main
from gamemaster.config import Config

GB = 1 << 30
OK = dict(free_bytes=lambda p: 500 * GB, metal_check=lambda: True)


def make_cfg(tmp_path):
    for n in ("porter", "nx2apple", "mng"):
        (tmp_path / n).mkdir(exist_ok=True)
    return Config(tmp_path / "porter", tmp_path / "nx2apple", tmp_path / "mng", "python3.15",
                  tmp_path / "Applications", work_root=tmp_path / "work")


def make_repack(tmp_path):
    folder = tmp_path / "my repack"
    folder.mkdir()
    (folder / "data.bin").write_bytes(b"x" * 10 + b"ArC\x01")
    (folder / "setup.exe").write_bytes(b"MZ")
    return folder


def make_windows_game(tmp_path):
    folder = tmp_path / "my game"
    folder.mkdir()
    (folder / "game.exe").write_bytes(b"MZ")
    return folder


def make_dump(tmp_path):
    folder = tmp_path / "my dump"
    (folder / "base/exefs").mkdir(parents=True)
    (folder / "base/exefs/main.npdm").write_bytes(b"META")
    return folder


def test_build_an_extracted_dump_needs_no_keys_for_iphone_or_mac(tmp_path, capsys):
    dump = make_dump(tmp_path)
    for target, marker in (("ios", "--prepare-xcode"), ("mac", "--platform mac-app")):
        extra = ["--install", "--team", "T"] if target == "ios" else []
        code = main(["build", str(dump), "--target", target, "--name", "G", "--dry-run", *extra],
                    cfg=make_cfg(tmp_path), **OK)
        out = capsys.readouterr().out
        assert code == 0 and marker in out and " -k " not in out
        assert "work-dir" in out                      # kept in GameMaster's work folder like the other Switch builds


def test_detect_prints_kind(tmp_path, capsys):
    assert main(["detect", str(make_repack(tmp_path))], cfg=make_cfg(tmp_path)) == 0
    assert capsys.readouterr().out.strip() == "repack"


def test_build_dry_run_prints_porter_argv(tmp_path, capsys):
    cfg = make_cfg(tmp_path)
    src = make_windows_game(tmp_path)
    code = main(["build", str(src), "--target", "mac", "--name", "Test Game", "--dry-run"], cfg=cfg, **OK)
    assert code == 0
    out = capsys.readouterr().out
    assert "porter.sh install" in out
    assert "'Test Game'" in out          # shell-quoted: spaces stay one argument
    assert not (tmp_path / "Applications").exists()


def test_build_ios_romfs_separate_reaches_the_builder(tmp_path, capsys):
    nup = tmp_path / "game.nup"
    nup.write_bytes(b"")
    code = main(["build", str(nup), "--target", "ios", "--engine", "nx2apple",
                 "--romfs", "separate", "--dry-run"],
                cfg=make_cfg(tmp_path), **OK)
    assert code == 0
    assert "--romfs separate" in capsys.readouterr().out


def test_build_ios_shader_files_reaches_the_builder(tmp_path, capsys):
    nup = tmp_path / "game.nup"
    nup.write_bytes(b"")
    code = main(["build", str(nup), "--target", "ios", "--engine", "nx2apple",
                 "--shader-files", "--dry-run"], cfg=make_cfg(tmp_path), **OK)
    assert code == 0
    assert "--shader-files" in capsys.readouterr().out


def test_build_ios_install_plans_prepare_and_install(tmp_path, capsys):
    nup = tmp_path / "game.nup"
    nup.write_bytes(b"")
    code = main(["build", str(nup), "--target", "ios", "--engine", "nx2apple", "--install",
                 "--team", "TEAM123456", "--dry-run"], cfg=make_cfg(tmp_path), **OK)
    assert code == 0
    out = capsys.readouterr().out
    assert "--prepare-xcode" in out and "gamemaster.ios_install" in out


@pytest.mark.parametrize("extra, message", [
    (["--install"], "--team"),
    (["--team", "T"], "--install"),
    (["--push-romfs"], "--install"),
])
def test_build_install_flag_combinations_are_refused(tmp_path, capsys, extra, message):
    nup = tmp_path / "game.nup"
    nup.write_bytes(b"")
    code = main(["build", str(nup), "--target", "ios", "--engine", "nx2apple", "--dry-run", *extra],
                cfg=make_cfg(tmp_path), **OK)
    assert code == 2
    assert message in capsys.readouterr().err


def test_build_install_is_ios_only(tmp_path, capsys):
    nup = tmp_path / "game.nup"
    nup.write_bytes(b"")
    code = main(["build", str(nup), "--target", "mac", "--install", "--team", "T", "--dry-run"],
                cfg=make_cfg(tmp_path), **OK)
    assert code == 2
    assert "ios" in capsys.readouterr().err


def test_build_icon_options_reach_the_builder(tmp_path, capsys):
    nup = tmp_path / "game.nup"
    nup.write_bytes(b"")
    icon = tmp_path / "cover.png"
    icon.write_bytes(b"png")
    code = main(["build", str(nup), "--target", "ios", "--engine", "nx2apple", "--icon", str(icon),
                 "--fallback-icon", str(icon), "--dry-run"], cfg=make_cfg(tmp_path), **OK)
    assert code == 0
    out = capsys.readouterr().out
    assert f"--icon {icon}" in out and f"--fallback-icon {icon}" in out


def test_build_icon_file_must_exist(tmp_path, capsys):
    nup = tmp_path / "game.nup"
    nup.write_bytes(b"")
    code = main(["build", str(nup), "--target", "ios", "--engine", "nx2apple",
                 "--icon", str(tmp_path / "missing.png"), "--dry-run"], cfg=make_cfg(tmp_path), **OK)
    assert code == 2
    assert "missing.png" in capsys.readouterr().err


def test_build_icon_is_ios_only(tmp_path, capsys):
    nup = tmp_path / "game.nup"
    nup.write_bytes(b"")
    icon = tmp_path / "cover.png"
    icon.write_bytes(b"png")
    code = main(["build", str(nup), "--target", "mac", "--icon", str(icon), "--dry-run"],
                cfg=make_cfg(tmp_path), **OK)
    assert code == 2
    assert "--icon" in capsys.readouterr().err


def test_build_romfs_separate_is_ios_only(tmp_path, capsys):
    nup = tmp_path / "game.nup"
    nup.write_bytes(b"")
    code = main(["build", str(nup), "--target", "mac", "--romfs", "separate", "--dry-run"],
                cfg=make_cfg(tmp_path), **OK)
    assert code == 2
    assert "--romfs" in capsys.readouterr().err


def test_build_windows_game_ios_exit_2(tmp_path, capsys):
    code = main(["build", str(make_windows_game(tmp_path)), "--target", "ios", "--dry-run"],
                cfg=make_cfg(tmp_path), **OK)
    assert code == 2
    assert "Wine" in capsys.readouterr().err


def test_build_repack_asks_to_unpack_first(tmp_path, capsys):
    code = main(["build", str(make_repack(tmp_path)), "--target", "mac", "--dry-run"], cfg=make_cfg(tmp_path), **OK)
    assert code == 2
    assert "gamemaster extract" in capsys.readouterr().err


def test_build_switch1_without_keys_exit_2(tmp_path, capsys):
    nsp = tmp_path / "game.nsp"
    nsp.write_bytes(b"")
    code = main(["build", str(nsp), "--target", "mac", "--dry-run"], cfg=make_cfg(tmp_path), **OK)
    assert code == 2
    assert "--keys" in capsys.readouterr().err


def test_build_icloud_out_refused(tmp_path, capsys):
    home = tmp_path / "home"
    code = main(["build", str(make_windows_game(tmp_path)), "--target", "mac",
                 "--out", str(home / "Desktop"), "--dry-run"],
                cfg=make_cfg(tmp_path), home=home, **OK)
    assert code == 2
    assert "iCloud" in capsys.readouterr().err


class NoToolsSystem:
    def which(self, name):
        return None

    def run(self, argv, cwd=None):
        return 1, ""


def test_setup_without_install_reports_and_runs_nothing(tmp_path, capsys):
    ran = []
    code = main(["setup"], cfg=make_cfg(tmp_path), system=NoToolsSystem(), run_step=ran.append)
    out = capsys.readouterr().out
    assert code == 1
    assert "[missing] Homebrew" in out and "[missing] Xcode" in out
    assert "developer.apple.com" in out
    assert ran == []


def test_setup_install_yes_runs_the_fixes(tmp_path):
    ran = []
    cfg = Config(tmp_path / "no-porter", tmp_path / "no-nx2apple", tmp_path / "no-mng", "python3.15",
                 tmp_path / "Applications")
    main(["setup", "--install", "--yes"], cfg=cfg, system=NoToolsSystem(),
         run_step=lambda step: ran.append(step.argv[0]))
    assert "git" in ran                      # the missing repos get cloned
    assert "/bin/bash" in ran                # Homebrew's installer, only because --install --yes was given


def test_doctor_lists_stale_ready_folder(tmp_path, capsys):
    cfg = make_cfg(tmp_path)
    stale = cfg.default_out / ".Old Game.app.ready"
    stale.mkdir(parents=True)
    code = main(["doctor"], cfg=cfg, **OK)
    assert code == 1
    assert ".Old Game.app.ready" in capsys.readouterr().out
    assert stale.exists()
