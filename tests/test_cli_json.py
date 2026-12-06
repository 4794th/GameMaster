import json
from pathlib import Path

import pytest

from gamemaster import cleanup
from gamemaster.backends.base import Step
from gamemaster.cli import main
from gamemaster.config import Config

GB = 1 << 30
OK = dict(free_bytes=lambda p: 500 * GB, metal_check=lambda: True)


def make_cfg(tmp_path):
    for n in ("porter", "nx2apple", "mng"):
        (tmp_path / n).mkdir(exist_ok=True)
    return Config(tmp_path / "porter", tmp_path / "nx2apple", tmp_path / "mng", "python3.15",
                  tmp_path / "Applications", work_root=tmp_path / "work")


def events_of(capsys):
    return [json.loads(l) for l in capsys.readouterr().out.splitlines() if l.strip()]


def nup(tmp_path):
    f = tmp_path / "game.nup"
    f.write_bytes(b"")
    return f


def repack(tmp_path):
    folder = tmp_path / "my repack"
    folder.mkdir()
    (folder / "data.bin").write_bytes(b"x" * 10 + b"ArC\x01")
    (folder / "setup.exe").write_bytes(b"MZ")
    return folder


def windows_game(tmp_path):
    folder = tmp_path / "my game"
    folder.mkdir()
    (folder / "game.exe").write_bytes(b"MZ")
    return folder


def test_detect_json_gives_the_kind_and_the_valid_targets(tmp_path, capsys):
    assert main(["detect", str(nup(tmp_path)), "--json"], cfg=make_cfg(tmp_path)) == 0
    got = events_of(capsys)
    assert got[0] == {"event": "detect", "kind": "switch2",
                      "targets": {"default": ["mac"], "nx2apple": ["ios", "mac"]}}
    assert got[-1] == {"event": "done", "code": 0}


def test_detect_json_for_an_unknown_input_has_no_targets(tmp_path, capsys):
    main(["detect", str(tmp_path), "--json"], cfg=make_cfg(tmp_path))
    got = events_of(capsys)
    assert got[0]["kind"] == "unknown" and got[0]["targets"] == {"default": [], "nx2apple": []}


def test_build_dry_run_json_lists_the_steps(tmp_path, capsys):
    code = main(["build", str(windows_game(tmp_path)), "--target", "mac", "--name", "G", "--dry-run", "--json"],
                cfg=make_cfg(tmp_path), **OK)
    got = events_of(capsys)
    assert code == 0
    assert got[0]["event"] == "plan" and got[0]["steps"][0]["argv"][0].endswith("porter.sh")
    assert got[-1] == {"event": "done", "code": 0}


def test_build_json_streams_lines_and_stages(tmp_path, capsys, monkeypatch):
    def fake_run(steps, log, on_line):
        on_line("[10:00:00] [1/2] unpack · unpacking: 40%")
        on_line("plain line")
        return 0
    monkeypatch.setattr("gamemaster.cli.run_steps", fake_run)
    code = main(["build", str(windows_game(tmp_path)), "--target", "mac", "--name", "G", "--json"],
                cfg=make_cfg(tmp_path), **OK)
    got = events_of(capsys)
    assert code == 0
    assert [e["event"] for e in got] == ["line", "stage", "line", "done"]
    assert got[1]["percent"] == 40 and got[-1]["code"] == 0


def test_build_json_preflight_problem_has_a_code(tmp_path, capsys):
    home = tmp_path / "home"
    code = main(["build", str(windows_game(tmp_path)), "--target", "mac", "--out", str(home / "Desktop"), "--json"],
                cfg=make_cfg(tmp_path), home=home, **OK)
    got = events_of(capsys)
    assert code == 2
    assert any(e["event"] == "error" and e["code"] == "icloud_output" for e in got)
    assert got[-1] == {"event": "done", "code": 2}


@pytest.mark.parametrize("extra, code_name", [
    (["--target", "ios"], "windows_to_ios"),
    (["--target", "mac", "--romfs", "separate"], "ios_only_option"),
    (["--target", "mac", "--install"], "ios_only_option"),
    (["--target", "ios", "--engine", "nx2apple", "--install"], "missing_team"),
])
def test_user_fixable_errors_carry_codes(tmp_path, capsys, extra, code_name):
    src = windows_game(tmp_path) if code_name == "windows_to_ios" else nup(tmp_path)
    code = main(["build", str(src), *extra, "--dry-run", "--json"], cfg=make_cfg(tmp_path), **OK)
    got = events_of(capsys)
    assert code == 2
    assert [e["code"] for e in got if e["event"] == "error"] == [code_name]
    assert got[-1] == {"event": "done", "code": 2}


def test_switch1_without_keys_has_a_code(tmp_path, capsys):
    nsp = tmp_path / "game.nsp"
    nsp.write_bytes(b"")
    main(["build", str(nsp), "--target", "mac", "--dry-run", "--json"], cfg=make_cfg(tmp_path), **OK)
    assert [e["code"] for e in events_of(capsys) if e["event"] == "error"] == ["missing_keys"]


def test_a_failed_build_without_a_coded_error_gets_a_generic_one(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr("gamemaster.cli.run_steps", lambda steps, log, on_line: 3)
    code = main(["build", str(windows_game(tmp_path)), "--target", "mac", "--name", "G", "--json"],
                cfg=make_cfg(tmp_path), **OK)
    got = events_of(capsys)
    assert code == 3
    assert [e["code"] for e in got if e["event"] == "error"] == ["build_stopped"]


def test_a_failure_that_already_reported_its_cause_is_not_reported_twice(tmp_path, capsys, monkeypatch):
    def run(steps, log, on_line):
        on_line("gamemaster-error: no_xcode_account: add your Apple ID")
        return 1
    monkeypatch.setattr("gamemaster.cli.run_steps", run)
    main(["build", str(windows_game(tmp_path)), "--target", "mac", "--name", "G", "--json"],
         cfg=make_cfg(tmp_path), **OK)
    assert [e["code"] for e in events_of(capsys) if e["event"] == "error"] == ["no_xcode_account"]


def test_json_never_prompts_about_cleanup(tmp_path, capsys, monkeypatch):
    work = cleanup.work_dir_for(tmp_path / "work", "G")

    def fake_run(steps, log, on_line):
        (work / "xcode-derived-data").mkdir(parents=True, exist_ok=True)
        (work / "xcode-derived-data/a").write_bytes(b"x")
        return 0
    monkeypatch.setattr("gamemaster.cli.run_steps", fake_run)
    monkeypatch.setattr("sys.stdin.isatty", lambda: True, raising=False)
    monkeypatch.setattr("builtins.input", lambda *a: pytest.fail("prompted in --json mode"))
    code = main(["build", str(nup(tmp_path)), "--target", "ios", "--engine", "nx2apple", "--name", "G", "--json"],
                cfg=make_cfg(tmp_path), **OK)
    assert code == 0 and (work / "xcode-derived-data/a").exists()
    assert any(e["event"] == "cleanup" and e["choice"] == "keep" for e in events_of(capsys))


def test_cleanup_answer_is_reported_in_json(tmp_path, capsys, monkeypatch):
    work = cleanup.work_dir_for(tmp_path / "work", "G")

    def fake_run(steps, log, on_line):
        (work / "xcode-derived-data").mkdir(parents=True, exist_ok=True)
        (work / "xcode-derived-data/a").write_bytes(b"x" * 50)
        return 0
    monkeypatch.setattr("gamemaster.cli.run_steps", fake_run)
    main(["build", str(nup(tmp_path)), "--target", "ios", "--engine", "nx2apple", "--name", "G",
          "--cleanup", "cheap", "--json"], cfg=make_cfg(tmp_path), **OK)
    got = [e for e in events_of(capsys) if e["event"] == "cleanup"]
    assert got == [{"event": "cleanup", "choice": "cheap", "freed_bytes": 50}]


def test_doctor_json_lists_problems_with_codes(tmp_path, capsys):
    cfg = make_cfg(tmp_path)
    code = main(["doctor", "--json"], cfg=cfg, free_bytes=lambda p: 1, metal_check=lambda: False)
    got = events_of(capsys)
    assert code == 1
    problems = got[0]["problems"]
    assert {p["code"] for p in problems} >= {"low_disk", "no_metal"}
    assert all(set(p) == {"code", "message"} for p in problems)
    assert got[-1] == {"event": "done", "code": 1}


def test_doctor_json_when_all_is_well(tmp_path, capsys):
    code = main(["doctor", "--json"], cfg=make_cfg(tmp_path), **OK)
    assert code == 0 and events_of(capsys)[0] == {"event": "doctor", "problems": []}


class Missing:
    """A system where nothing is installed."""
    def which(self, name):
        return None

    def run(self, argv, cwd=None):
        return 1, ""


def test_setup_json_lists_requirements_with_ids_and_fixability(tmp_path, capsys):
    cfg = Config(tmp_path / "a", tmp_path / "b", tmp_path / "c", "python3.15", tmp_path / "out")
    main(["setup", "--json"], cfg=cfg, system=Missing())
    reqs = [e for e in events_of(capsys) if e["event"] == "requirement"]
    by_id = {r["id"]: r for r in reqs}
    assert {"homebrew", "xcode", "metal-toolchain", "homebrew-packages"} <= set(by_id)
    assert by_id["homebrew"]["ok"] is False and by_id["homebrew"]["fixable"] is True
    assert by_id["xcode"]["fixable"] is False and by_id["xcode"]["hint"]
    assert set(by_id["homebrew"]) == {"event", "id", "name", "ok", "detail", "hint", "fixable", "optional"}
    assert by_id["python-3-15"]["optional"] is True and by_id["python-3-14"]["optional"] is False


def test_setup_fix_runs_only_that_requirements_steps(tmp_path, capsys):
    cfg = Config(tmp_path / "a", tmp_path / "b", tmp_path / "c", "python3.15", tmp_path / "out")
    ran = []

    def run_step(step: Step):
        ran.append(step.argv)
        return 0
    code = main(["setup", "--fix", "metal-toolchain", "--json"], cfg=cfg, system=Missing(), run_step=run_step)
    assert code == 0
    assert ran == [["xcodebuild", "-downloadComponent", "MetalToolchain"]]


def test_setup_fix_stops_at_the_first_failing_step(tmp_path):
    cfg = Config(tmp_path / "a", tmp_path / "b", tmp_path / "c", "python3.15", tmp_path / "out")
    ran = []
    code = main(["setup", "--fix", "mac-game-porter-repo"], cfg=cfg, system=Missing(),
                run_step=lambda s: ran.append(s.argv) or 1)
    assert code == 1 and len(ran) == 1


def test_setup_fix_creates_a_missing_working_folder_before_running(tmp_path, monkeypatch):
    # In the app, backends are cloned into a folder that does not exist yet (Application Support/.../backends).
    cfg = Config(tmp_path / "backends/mac-game-porter", tmp_path / "backends/NX2Apple", tmp_path / "backends/MNG",
                 "python3.15", tmp_path / "out")
    seen = []

    class Done:
        returncode = 0

    def fake_run(argv, cwd=None, **kw):
        seen.append((argv[:2], Path(cwd).is_dir()))
        return Done()
    monkeypatch.setattr("gamemaster.cli.subprocess.run", fake_run)
    assert main(["setup", "--fix", "nx2apple-repo"], cfg=cfg, system=Missing()) == 0
    assert seen and all(existed for _, existed in seen)


def test_setup_fix_unknown_id_is_an_error(tmp_path, capsys):
    cfg = Config(tmp_path / "a", tmp_path / "b", tmp_path / "c", "python3.15", tmp_path / "out")
    code = main(["setup", "--fix", "nope", "--json"], cfg=cfg, system=Missing(), run_step=lambda s: 0)
    got = events_of(capsys)
    assert code == 2 and [e["code"] for e in got if e["event"] == "error"] == ["unknown_requirement"]


def test_setup_fix_on_a_requirement_that_needs_the_user_is_an_error(tmp_path, capsys):
    cfg = Config(tmp_path / "a", tmp_path / "b", tmp_path / "c", "python3.15", tmp_path / "out")
    code = main(["setup", "--fix", "xcode", "--json"], cfg=cfg, system=Missing(), run_step=lambda s: 0)
    assert code == 2
    assert [e["code"] for e in events_of(capsys) if e["event"] == "error"] == ["needs_user"]


def test_setup_install_cannot_ask_questions_in_json_mode(tmp_path, capsys):
    cfg = Config(tmp_path / "a", tmp_path / "b", tmp_path / "c", "python3.15", tmp_path / "out")
    code = main(["setup", "--install", "--json"], cfg=cfg, system=Missing())
    assert code == 2
    assert [e["code"] for e in events_of(capsys) if e["event"] == "error"] == ["interactive_in_json"]


def test_devices_json(tmp_path, capsys):
    def run(argv, input=None):
        if "--json-output" not in argv:
            return (0, "U1") if argv[:2] == ["idevice_id", "-l"] else (0, "")     # the extra reachability checks
        path = argv[argv.index("--json-output") + 1]
        Path(path).write_text(json.dumps({"result": {"devices": [{
            "hardwareProperties": {"udid": "U1", "marketingName": "iPhone", "platform": "iOS", "reality": "physical"},
            "deviceProperties": {"name": "Phone", "osVersionNumber": "27"},
            "connectionProperties": {"tunnelState": "connected", "pairingState": "paired"}}]}}))
        return 0, ""
    assert main(["devices", "--json"], cfg=make_cfg(tmp_path), run=run) == 0
    got = events_of(capsys)
    assert got[0] == {"event": "devices", "devices": [{"udid": "U1", "name": "Phone", "model": "iPhone", "os": "27",
                                                        "connected": True, "paired": True}]}


def test_teams_json(tmp_path, capsys):
    def run(argv, input=None):
        if argv[:2] == ["security", "find-identity"]:
            return 0, '  1) ' + "A" * 40 + ' "Apple Development: Jo (ABCDE12345)"\n'
        if argv[:2] == ["security", "find-certificate"]:
            return 0, "-----BEGIN CERTIFICATE-----\nx\n-----END CERTIFICATE-----\n"
        return 0, "subject=OU=TEAM000001,O=Jo"
    assert main(["teams", "--json"], cfg=make_cfg(tmp_path), run=run) == 0
    assert events_of(capsys)[0] == {"event": "teams", "teams": [{"id": "TEAM000001", "name": "Jo"}]}


def test_disk_json_reports_free_space_and_work_files(tmp_path, capsys):
    cfg = make_cfg(tmp_path)
    work = cleanup.work_dir_for(cfg.work_root, "G")
    cleanup.prepare(work)
    (work / "extract").mkdir()
    (work / "extract/e").write_bytes(b"x" * 300)
    assert main(["disk", "--json", "--out", str(tmp_path)], cfg=cfg) == 0
    got = events_of(capsys)[0]
    assert got["event"] == "disk" and got["path"] == str(tmp_path)
    assert got["free_bytes"] > 0 and got["total_bytes"] >= got["free_bytes"]
    assert got["work_root"] == str(cfg.work_root) and got["work_bytes"] >= 300


def test_clean_json_lists_work_folders(tmp_path, capsys):
    cfg = make_cfg(tmp_path)
    work = cleanup.work_dir_for(cfg.work_root, "My Game")
    cleanup.prepare(work)
    (work / "extract").mkdir()
    (work / "extract/e").write_bytes(b"x" * 100)
    main(["clean", "--json"], cfg=cfg)
    got = events_of(capsys)
    assert got[0]["event"] == "work_folders"
    folder = got[0]["folders"][0]
    assert folder["name"] == "My-Game" and folder["path"] == str(work) and folder["bytes"] >= 100
    assert got[0]["total_bytes"] >= 100 and got[0]["root"] == str(cfg.work_root)


def test_clean_name_json_reports_what_was_freed(tmp_path, capsys):
    cfg = make_cfg(tmp_path)
    work = cleanup.work_dir_for(cfg.work_root, "A")
    cleanup.prepare(work)
    (work / "xcode-derived-data").mkdir()
    (work / "xcode-derived-data/a").write_bytes(b"x" * 70)
    main(["clean", "--name", "A", "--level", "cheap", "--json"], cfg=cfg)
    got = events_of(capsys)
    assert {"event": "cleaned", "freed_bytes": 70, "folders": 1, "dry_run": False} in got
