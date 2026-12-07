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


def test_ios_romfs_separate_keeps_game_files_out_of_the_ipa(tmp_path):
    steps = Nx2AppleBackend(cfg(tmp_path)).plan(Path("/g/x.nup"), Target.IOS, Path("/o"), "G", None,
                                                romfs="separate")
    argv = steps[0].argv
    assert argv[argv.index("--romfs") + 1] == "separate"


def test_ios_shader_files_splits_the_shader_library(tmp_path):
    steps = Nx2AppleBackend(cfg(tmp_path)).plan(Path("/g/x.nup"), Target.IOS, Path("/o"), "G", None,
                                                shader_files=True)
    assert "--shader-files" in steps[0].argv


def test_ios_install_prepares_the_xcode_project_then_installs(tmp_path):
    from gamemaster.backends.nx2apple import InstallRequest
    c = cfg(tmp_path)
    req = InstallRequest(team="TEAM123456", device="UDID-1", push_romfs=True)
    steps = Nx2AppleBackend(c).plan(Path("/g/x.nup"), Target.IOS, Path("/o"), "G", None, install=req,
                                    work_dir=Path("/w/g"))
    assert len(steps) == 2
    prep = steps[0].argv
    assert "--prepare-xcode" in prep
    assert prep[prep.index("--team-id") + 1] == "TEAM123456"
    assert prep[prep.index("--work-dir") + 1] == "/w/g"
    assert "-o" not in prep                         # no IPA is made
    inst = steps[1].argv
    assert inst[1:3] == ["-m", "gamemaster.ios_install"]
    assert inst[inst.index("--team") + 1] == "TEAM123456"
    assert inst[inst.index("--device") + 1] == "UDID-1"
    assert inst[inst.index("--work-dir") + 1] == "/w/g"
    assert inst[inst.index("--nx2apple-repo") + 1] == str(c.nx2apple_repo)
    assert "--push-romfs" in inst


def test_ios_install_keeps_the_xcode_workspace_in_the_work_folder(tmp_path):
    from gamemaster.backends.nx2apple import InstallRequest
    steps = Nx2AppleBackend(cfg(tmp_path)).plan(Path("/g/x.nup"), Target.IOS, Path("/o"), "G", None,
                                                install=InstallRequest(team="T"), work_dir=Path("/w/G"))
    prep = steps[0].argv
    assert prep[prep.index("--xcode-workspace") + 1] == "/w/G/NxNative.xcworkspace"


def test_ios_install_without_a_work_dir_is_an_error(tmp_path):
    from gamemaster.backends.nx2apple import InstallRequest
    with pytest.raises(GameMasterError, match="work"):
        Nx2AppleBackend(cfg(tmp_path)).plan(Path("/g/x.nup"), Target.IOS, Path("/o"), "G", None,
                                            install=InstallRequest(team="T"))


def test_ios_install_optional_flags_are_left_out_when_unset(tmp_path):
    from gamemaster.backends.nx2apple import InstallRequest
    steps = Nx2AppleBackend(cfg(tmp_path)).plan(Path("/g/x.nup"), Target.IOS, Path("/o"), "G", None,
                                                install=InstallRequest(team="T"), work_dir=Path("/w"))
    assert "--device" not in steps[1].argv and "--push-romfs" not in steps[1].argv


def test_ios_ipa_route_uses_the_given_work_dir(tmp_path):
    argv = Nx2AppleBackend(cfg(tmp_path)).plan(Path("/g/x.nup"), Target.IOS, Path("/o"), "G", None,
                                               work_dir=Path("/w/G"))[0].argv
    assert argv[argv.index("--work-dir") + 1] == "/w/G"


def test_ios_ipa_route_without_a_work_dir_leaves_nx2apples_default(tmp_path):
    argv = Nx2AppleBackend(cfg(tmp_path)).plan(Path("/g/x.nup"), Target.IOS, Path("/o"), "G", None)[0].argv
    assert "--work-dir" not in argv


def test_ios_icon_and_fallback_icon_are_passed_through(tmp_path):
    steps = Nx2AppleBackend(cfg(tmp_path)).plan(Path("/g/x.nup"), Target.IOS, Path("/o"), "G", None,
                                                icon=Path("/i/a b.png"), fallback_icon=Path("/i/c.jpg"))
    argv = steps[0].argv
    assert argv[argv.index("--icon") + 1] == "/i/a b.png"
    assert argv[argv.index("--fallback-icon") + 1] == "/i/c.jpg"


def test_ios_install_prepare_step_gets_the_icons_too(tmp_path):
    from gamemaster.backends.nx2apple import InstallRequest
    steps = Nx2AppleBackend(cfg(tmp_path)).plan(Path("/g/x.nup"), Target.IOS, Path("/o"), "G", None,
                                                install=InstallRequest(team="T"), icon=Path("/i/a.png"),
                                                work_dir=Path("/w"))
    assert steps[0].argv[steps[0].argv.index("--icon") + 1] == "/i/a.png"
    assert "--icon" not in steps[1].argv


def test_ios_without_icons_passes_neither_flag(tmp_path):
    argv = Nx2AppleBackend(cfg(tmp_path)).plan(Path("/g/x.nup"), Target.IOS, Path("/o"), "G", None)[0].argv
    assert "--icon" not in argv and "--fallback-icon" not in argv


def test_ios_default_passes_no_romfs_flag(tmp_path):
    steps = Nx2AppleBackend(cfg(tmp_path)).plan(Path("/g/x.nup"), Target.IOS, Path("/o"), "G", None)
    assert "--romfs" not in steps[0].argv


def test_mac_builds_an_app_through_the_nx2apple_script(tmp_path):
    c = cfg(tmp_path)
    steps = Nx2AppleBackend(c).plan(Path("/g/Hades 2"), Target.MAC, Path("/Users/me/Applications"),
                                    "Hades 2", Path("/k/prod.keys"), work_dir=Path("/w/Hades-2"))
    assert len(steps) == 1
    argv = steps[0].argv
    assert argv[:3] == ["python3", "engine/scripts/build_ipa_from_nsp.py", "/g/Hades 2"]
    assert argv[argv.index("-k") + 1] == "/k/prod.keys"
    assert argv[argv.index("--app-name") + 1] == "Hades 2"
    assert argv[argv.index("--platform") + 1] == "mac-app"
    assert argv[argv.index("-o") + 1] == "/Users/me/Applications/Hades 2.app"
    assert argv[argv.index("--work-dir") + 1] == "/w/Hades-2"
    assert steps[0].cwd == c.nx2apple_repo


def test_mac_without_a_work_dir_leaves_nx2apples_default(tmp_path):
    argv = Nx2AppleBackend(cfg(tmp_path)).plan(Path("/g/x.nup"), Target.MAC, Path("/o"), "G", None)[0].argv
    assert "--work-dir" not in argv and "-k" not in argv


def test_mac_uses_the_repo_venv_like_the_iphone_route(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", "/usr/bin")
    c = cfg(tmp_path)
    (c.nx2apple_repo / ".venv/bin").mkdir(parents=True)
    (c.nx2apple_repo / ".venv/bin/python").write_text("")
    step = Nx2AppleBackend(c).plan(Path("/g/x.nup"), Target.MAC, Path("/o"), "G", None)[0]
    assert step.argv[0] == str(c.nx2apple_repo / ".venv/bin/python")
    assert step.env["PATH"].startswith(str(c.nx2apple_repo / ".venv/bin"))


def test_switch1_without_keys_names_the_flag(tmp_path):
    with pytest.raises(GameMasterError, match="--keys"):
        Nx2AppleBackend(cfg(tmp_path)).plan(Path("/g/game.nsp"), Target.MAC, Path("/o"), "G", None)


def test_a_folder_holding_a_nup_needs_no_keys_either(tmp_path):
    folder = tmp_path / "input"
    folder.mkdir()
    (folder / "game.nup").write_bytes(b"")
    steps = Nx2AppleBackend(cfg(tmp_path)).plan(folder, Target.IOS, Path("/o"), "G", None)
    assert "-k" not in steps[0].argv


def test_a_folder_holding_a_nsp_needs_keys(tmp_path):
    folder = tmp_path / "input"
    folder.mkdir()
    (folder / "game.nsp").write_bytes(b"")
    with pytest.raises(GameMasterError, match="--keys"):
        Nx2AppleBackend(cfg(tmp_path)).plan(folder, Target.IOS, Path("/o"), "G", None)


def test_an_extracted_dump_folder_needs_no_keys(tmp_path):
    folder = tmp_path / "dump"
    (folder / "base/exefs").mkdir(parents=True)
    (folder / "base/exefs/main.npdm").write_bytes(b"META")
    for target in (Target.IOS, Target.MAC):
        steps = Nx2AppleBackend(cfg(tmp_path)).plan(folder, target, Path("/o"), "G", None)
        assert "-k" not in steps[0].argv and steps[0].argv[2] == str(folder)


def test_nup_needs_no_keys(tmp_path):
    steps = Nx2AppleBackend(cfg(tmp_path)).plan(Path("/g/x.nup"), Target.MAC, Path("/o"), "G", None)
    assert "-k" not in steps[0].argv
