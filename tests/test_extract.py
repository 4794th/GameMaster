import json
import os
from pathlib import Path

import pytest

from gamemaster import cleanup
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
    folder.mkdir(exist_ok=True)
    (folder / "data.bin").write_bytes(b"x" * 10 + b"ArC\x01")
    (folder / "setup.exe").write_bytes(b"MZ")
    return folder


def events_of(capsys):
    return [json.loads(l) for l in capsys.readouterr().out.splitlines() if l.strip()]


def unpacked_dir(cfg, name="G"):
    return cleanup.unpacked_dir(cleanup.work_dir_for(cfg.work_root, name))


def fake_unpack(files, code=0):
    """A run_steps stand-in for `porter.sh extract <repack> <dest>`: writes `files` into <dest>."""
    calls = []

    def run(steps, log, on_line):
        calls.append(steps)
        dest = Path(steps[0].argv[3])
        dest.mkdir(parents=True, exist_ok=True)
        for rel, data in files.items():
            (dest / rel).parent.mkdir(parents=True, exist_ok=True)
            (dest / rel).write_bytes(data)
        on_line("unpacking the archives")
        return code
    run.calls = calls
    return run


SWITCH_REPACK = {"MP4B.nsp": b"nsp", "citron.exe": b"MZ", "Qt6Core.dll": b"dll", "data/readme.txt": b"hi"}


def test_a_fresh_unpack_starts_from_a_clean_porter_state(tmp_path, capsys, monkeypatch):
    # Without this the porter says "already extracted" about archives whose files are gone, and verification fails.
    cfg = make_cfg(tmp_path)
    monkeypatch.setenv("PORTER_HOME", str(tmp_path / "porter-home"))
    state = tmp_path / "porter-home/work" / cleanup.porter_slug("G")
    state.mkdir(parents=True)
    (state / "extracted.json").write_text("stale")
    seen = []
    inner = fake_unpack(SWITCH_REPACK)

    def run(steps, log, on_line):
        seen.append(state.exists())
        return inner(steps, log, on_line)
    monkeypatch.setattr("gamemaster.cli.run_steps", run)
    assert main(["extract", str(make_repack(tmp_path)), "--name", "G", "--json"], cfg=cfg, **OK) == 0
    assert seen == [False]


def test_progress_is_reported_while_unpacking(tmp_path, capsys, monkeypatch):
    cfg = make_cfg(tmp_path)
    monkeypatch.setattr("gamemaster.cli.PROGRESS_SECONDS", 0.02)
    import time

    def run(steps, log, on_line):
        dest = Path(steps[0].argv[3])
        dest.mkdir(parents=True, exist_ok=True)
        for i in range(4):
            (dest / f"part{i}.bin").write_bytes(b"x" * 10)
            time.sleep(0.15)
        (dest / "MP4B.nsp").write_bytes(b"nsp")
        return 0
    monkeypatch.setattr("gamemaster.cli.run_steps", run)
    assert main(["extract", str(make_repack(tmp_path)), "--name", "G", "--json"], cfg=cfg, **OK) == 0
    got = events_of(capsys)
    stages = [e for e in got if e["event"] == "stage"]
    percents = [e["percent"] for e in stages if not e["done"]]
    assert len(percents) >= 2 and percents == sorted(percents) and all(0 <= p <= 99 for p in percents)
    assert all(e["name"] == "Unpacking" for e in stages)
    assert stages[-1]["done"] is True and stages[-1]["percent"] == 100
    assert got[-1] == {"event": "done", "code": 0}


def test_each_game_unpacks_into_a_folder_with_its_own_name(tmp_path, capsys):
    # The porter names its temporary work folder after this folder's NAME, so two games must never share it:
    # one game's finished archives would be mistaken for the other's ("already extracted").
    cfg = make_cfg(tmp_path)
    names = []
    for game in ("Metroid Prime 4", "Prince of Persia"):
        main(["extract", str(make_repack(tmp_path)), "--name", game, "--dry-run", "--json"], cfg=cfg, **OK)
        names.append(Path(events_of(capsys)[0]["steps"][0]["argv"][3]).name)
    assert len(set(names)) == 2 and "unpacked" not in names


def test_dry_run_plans_the_unpack_into_the_work_folder(tmp_path, capsys):
    cfg = make_cfg(tmp_path)
    code = main(["extract", str(make_repack(tmp_path)), "--name", "G", "--dry-run", "--json"], cfg=cfg, **OK)
    got = events_of(capsys)
    assert code == 0
    argv = got[0]["steps"][0]["argv"]
    assert argv[0].endswith("porter.sh") and argv[1] == "extract"
    assert argv[3] == str(unpacked_dir(cfg))
    assert not (tmp_path / "work").exists()


def test_a_switch_repack_reports_the_console_file_and_a_clean_input(tmp_path, capsys, monkeypatch):
    cfg = make_cfg(tmp_path)
    monkeypatch.setattr("gamemaster.cli.run_steps", fake_unpack(SWITCH_REPACK))
    code = main(["extract", str(make_repack(tmp_path)), "--name", "G", "--json"], cfg=cfg, **OK)
    got = events_of(capsys)
    assert code == 0
    done = next(e for e in got if e["event"] == "unpacked")
    work = cleanup.work_dir_for(cfg.work_root, "G")
    assert done["kind"] == "switch1"
    assert done["folder"] == str(cleanup.unpacked_dir(work))
    assert done["input"] == str(work / "input")
    assert done["files"] == ["MP4B.nsp"]
    assert done["emulator"] is True
    assert done["targets"] == {"default": ["ios", "mac"], "nx2apple": ["ios", "mac"]}
    assert sorted(os.listdir(work / "input")) == ["MP4B.nsp"]                # only the game, no emulator files
    assert os.stat(work / "input/MP4B.nsp").st_ino == os.stat(cleanup.unpacked_dir(work) / "MP4B.nsp").st_ino   # no extra disk
    assert got[-1] == {"event": "done", "code": 0}


def test_a_windows_repack_is_built_from_the_unpacked_folder(tmp_path, capsys, monkeypatch):
    cfg = make_cfg(tmp_path)
    monkeypatch.setattr("gamemaster.cli.run_steps", fake_unpack({"Game/game.exe": b"MZ", "Game/data.pak": b"x"}))
    main(["extract", str(make_repack(tmp_path)), "--name", "G", "--json"], cfg=cfg, **OK)
    done = next(e for e in events_of(capsys) if e["event"] == "unpacked")
    assert done["kind"] == "windows"
    assert done["input"] == done["folder"] == str(unpacked_dir(cfg))
    assert done["targets"] == {"default": ["mac"], "nx2apple": ["mac"]}
    assert done["files"] == [] and done["emulator"] is False


def test_a_repack_that_holds_an_extracted_dump_is_built_from_the_unpacked_folder(tmp_path, capsys, monkeypatch):
    cfg = make_cfg(tmp_path)
    monkeypatch.setattr("gamemaster.cli.run_steps", fake_unpack({"base/exefs/main.npdm": b"META", "base/romfs/a.bin": b"x"}))
    main(["extract", str(make_repack(tmp_path)), "--name", "G", "--json"], cfg=cfg, **OK)
    done = next(e for e in events_of(capsys) if e["event"] == "unpacked")
    assert done["kind"] == "dump" and done["files"] == [] and done["keys"] is None
    assert done["input"] == done["folder"] == str(unpacked_dir(cfg))
    assert done["targets"] == {"default": ["ios", "mac"], "nx2apple": ["ios", "mac"]}


def test_a_switch_2_repack_is_reported_as_switch2(tmp_path, capsys, monkeypatch):
    cfg = make_cfg(tmp_path)
    monkeypatch.setattr("gamemaster.cli.run_steps", fake_unpack({"0400486024dec000_v1.nup": b"nup"}))
    main(["extract", str(make_repack(tmp_path)), "--name", "G", "--json"], cfg=cfg, **OK)
    done = next(e for e in events_of(capsys) if e["event"] == "unpacked")
    assert done["kind"] == "switch2" and done["files"] == ["0400486024dec000_v1.nup"]
    assert done["targets"] == {"default": ["mac"], "nx2apple": ["ios", "mac"]}


def test_the_work_folder_is_marked_so_clean_can_remove_it(tmp_path, monkeypatch):
    cfg = make_cfg(tmp_path)
    monkeypatch.setattr("gamemaster.cli.run_steps", fake_unpack(SWITCH_REPACK))
    main(["extract", str(make_repack(tmp_path)), "--name", "G"], cfg=cfg, **OK)
    assert cleanup.is_ours(cleanup.work_dir_for(cfg.work_root, "G"), cfg.work_root)


def test_a_repack_tag_is_dropped_from_the_default_name(tmp_path, capsys, monkeypatch):
    cfg = make_cfg(tmp_path)
    monkeypatch.setattr("gamemaster.cli.run_steps", fake_unpack(SWITCH_REPACK))
    folder = tmp_path / "Prince of Persia - The Lost Crown [FitGirl Repack]"
    folder.mkdir()
    (folder / "data.bin").write_bytes(b"x" * 10 + b"ArC\x01")
    (folder / "setup.exe").write_bytes(b"MZ")
    main(["extract", str(folder), "--json"], cfg=cfg, **OK)
    done = next(e for e in events_of(capsys) if e["event"] == "unpacked")
    assert done["folder"] == str(unpacked_dir(cfg, "Prince of Persia - The Lost Crown"))


def test_the_name_defaults_to_the_repack_folder(tmp_path, capsys, monkeypatch):
    cfg = make_cfg(tmp_path)
    monkeypatch.setattr("gamemaster.cli.run_steps", fake_unpack(SWITCH_REPACK))
    main(["extract", str(make_repack(tmp_path)), "--json"], cfg=cfg, **OK)
    done = next(e for e in events_of(capsys) if e["event"] == "unpacked")
    assert done["folder"] == str(unpacked_dir(cfg, "my repack"))


def test_unpacking_nothing_buildable_is_an_error(tmp_path, capsys, monkeypatch):
    cfg = make_cfg(tmp_path)
    monkeypatch.setattr("gamemaster.cli.run_steps", fake_unpack({"readme.txt": b"hi"}))
    code = main(["extract", str(make_repack(tmp_path)), "--name", "G", "--json"], cfg=cfg, **OK)
    got = events_of(capsys)
    assert code == 2
    assert [e["code"] for e in got if e["event"] == "error"] == ["unpacked_unknown"]
    assert not any(e["event"] == "unpacked" for e in got)


def test_a_failed_unpack_reports_nothing_and_can_be_retried(tmp_path, capsys, monkeypatch):
    cfg = make_cfg(tmp_path)
    monkeypatch.setattr("gamemaster.cli.run_steps", fake_unpack(SWITCH_REPACK, code=1))
    code = main(["extract", str(make_repack(tmp_path)), "--name", "G", "--json"], cfg=cfg, **OK)
    got = events_of(capsys)
    assert code == 1
    assert not any(e["event"] == "unpacked" for e in got)
    assert not (unpacked_dir(cfg) / ".gamemaster-unpacked").exists()
    assert [e["code"] for e in got if e["event"] == "error"] == ["unpack_failed"]      # said in words, not just an exit code
    run = fake_unpack(SWITCH_REPACK)
    monkeypatch.setattr("gamemaster.cli.run_steps", run)
    assert main(["extract", str(make_repack(tmp_path)), "--name", "G", "--json"], cfg=cfg, **OK) == 0
    assert len(run.calls) == 1


def test_an_unpack_that_already_finished_is_reused(tmp_path, capsys, monkeypatch):
    cfg = make_cfg(tmp_path)
    run = fake_unpack(SWITCH_REPACK)
    monkeypatch.setattr("gamemaster.cli.run_steps", run)
    main(["extract", str(make_repack(tmp_path)), "--name", "G", "--json"], cfg=cfg, **OK)
    events_of(capsys)
    main(["extract", str(make_repack(tmp_path)), "--name", "G", "--json"], cfg=cfg, **OK)
    got = events_of(capsys)
    assert len(run.calls) == 1                                    # not unpacked a second time
    assert next(e for e in got if e["event"] == "unpacked")["kind"] == "switch1"


def test_extract_refuses_something_that_is_not_a_repack(tmp_path, capsys):
    folder = tmp_path / "plain"
    folder.mkdir()
    (folder / "game.exe").write_bytes(b"MZ")
    code = main(["extract", str(folder), "--json"], cfg=make_cfg(tmp_path), **OK)
    assert code == 2
    assert [e["code"] for e in events_of(capsys) if e["event"] == "error"] == ["not_a_repack"]


def test_extract_checks_free_space_first(tmp_path, capsys, monkeypatch):
    run = fake_unpack(SWITCH_REPACK)
    monkeypatch.setattr("gamemaster.cli.run_steps", run)
    code = main(["extract", str(make_repack(tmp_path)), "--name", "G", "--json"], cfg=make_cfg(tmp_path),
                free_bytes=lambda p: 1 * GB, metal_check=lambda: True)
    assert code == 2
    assert [e["code"] for e in events_of(capsys) if e["event"] == "error"] == ["low_disk"]
    assert run.calls == []


def test_extract_needs_the_porter_repo(tmp_path, capsys):
    cfg = make_cfg(tmp_path)
    (tmp_path / "porter").rmdir()
    code = main(["extract", str(make_repack(tmp_path)), "--json"], cfg=cfg, **OK)
    assert code == 2
    assert "backend_missing" in [e["code"] for e in events_of(capsys) if e["event"] == "error"]


def test_plain_output_says_what_was_found(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr("gamemaster.cli.run_steps", fake_unpack(SWITCH_REPACK))
    main(["extract", str(make_repack(tmp_path)), "--name", "G"], cfg=make_cfg(tmp_path), **OK)
    out = capsys.readouterr().out
    assert "unpacking the archives" in out
    assert "Switch" in out and "MP4B.nsp" in out and "emulator" in out
