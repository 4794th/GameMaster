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


def nup(tmp_path):
    f = tmp_path / "game.nup"
    f.write_bytes(b"")
    return f


def build_args(tmp_path, *extra):
    return ["build", str(nup(tmp_path)), "--target", "ios", "--engine", "nx2apple", "--name", "My Game", *extra]


def fake_run(tmp_path, code=0):
    """A run_steps stand-in that leaves work files behind, as a real build would."""
    def run(steps, log, on_line):
        work = cleanup.work_dir_for(tmp_path / "work", "My Game")
        (work / "xcode-derived-data").mkdir(parents=True, exist_ok=True)
        (work / "xcode-derived-data/a").write_bytes(b"x" * 100)
        (work / "extract").mkdir(exist_ok=True)
        (work / "extract/e").write_bytes(b"x" * 1000)
        return code
    return run


def work_of(tmp_path):
    return cleanup.work_dir_for(tmp_path / "work", "My Game")


def test_dry_run_plans_the_work_root_and_creates_nothing(tmp_path, capsys):
    code = main(build_args(tmp_path, "--dry-run"), cfg=make_cfg(tmp_path), **OK)
    assert code == 0
    assert f"--work-dir {work_of(tmp_path)}" in capsys.readouterr().out
    assert not (tmp_path / "work").exists()


def test_a_given_work_dir_wins_and_is_never_cleaned(tmp_path, monkeypatch):
    mine = tmp_path / "existing_build"
    mine.mkdir()
    (mine / "extract").mkdir()
    (mine / "extract/e").write_bytes(b"x")
    asked = []
    monkeypatch.setattr("gamemaster.cli.run_steps", lambda *a, **k: 0)
    code = main(build_args(tmp_path, "--work-dir", str(mine), "--cleanup", "all"), cfg=make_cfg(tmp_path),
                choose=lambda *a: asked.append(a) or "all", **OK)
    assert code == 0 and asked == []
    assert (mine / "extract/e").exists()


@pytest.mark.parametrize("choice, derived_left, extract_left, work_left", [
    ("keep", True, True, True),
    ("cheap", False, True, True),
    ("all", False, False, False),
])
def test_the_answer_decides_what_is_removed(tmp_path, monkeypatch, choice, derived_left, extract_left, work_left):
    monkeypatch.setattr("gamemaster.cli.run_steps", fake_run(tmp_path))
    code = main(build_args(tmp_path), cfg=make_cfg(tmp_path), choose=lambda *a: choice, **OK)
    work = work_of(tmp_path)
    assert code == 0
    assert (work / "xcode-derived-data/a").exists() is derived_left
    assert (work / "extract/e").exists() is extract_left
    assert work.exists() is work_left


def test_the_question_gets_the_sizes(tmp_path, monkeypatch):
    monkeypatch.setattr("gamemaster.cli.run_steps", fake_run(tmp_path))
    seen = []
    main(build_args(tmp_path), cfg=make_cfg(tmp_path), choose=lambda work, total, cheap: seen.append((work, total, cheap)) or "keep", **OK)
    work, total, cheap = seen[0]
    assert work == work_of(tmp_path) and cheap == 100 and total >= 1100


def test_a_failed_build_asks_nothing_and_removes_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr("gamemaster.cli.run_steps", fake_run(tmp_path, code=1))
    asked = []
    code = main(build_args(tmp_path, "--cleanup", "all"), cfg=make_cfg(tmp_path),
                choose=lambda *a: asked.append(a) or "all", **OK)
    assert code == 1 and asked == []
    assert (work_of(tmp_path) / "extract/e").exists()


@pytest.mark.parametrize("flag, derived_left, work_left", [
    ("keep", True, True), ("cheap", False, True), ("all", False, False)])
def test_cleanup_flag_answers_in_advance(tmp_path, monkeypatch, flag, derived_left, work_left):
    monkeypatch.setattr("gamemaster.cli.run_steps", fake_run(tmp_path))
    asked = []
    main(build_args(tmp_path, "--cleanup", flag), cfg=make_cfg(tmp_path),
         choose=lambda *a: asked.append(a) or "keep", **OK)
    work = work_of(tmp_path)
    assert asked == []
    assert (work / "xcode-derived-data/a").exists() is derived_left and work.exists() is work_left


def test_with_no_terminal_the_default_is_to_keep(tmp_path, monkeypatch):
    monkeypatch.setattr("gamemaster.cli.run_steps", fake_run(tmp_path))
    monkeypatch.setattr("sys.stdin.isatty", lambda: False, raising=False)
    code = main(build_args(tmp_path), cfg=make_cfg(tmp_path), **OK)
    assert code == 0
    assert (work_of(tmp_path) / "xcode-derived-data/a").exists()


def test_clean_lists_work_folders_with_sizes(tmp_path, capsys):
    cfg = make_cfg(tmp_path)
    work = cleanup.work_dir_for(cfg.work_root, "My Game")
    cleanup.prepare(work)
    (work / "extract").mkdir()
    (work / "extract/e").write_bytes(b"x" * 2048)
    assert main(["clean"], cfg=cfg) == 0
    assert "My-Game" in capsys.readouterr().out


def test_clean_name_removes_that_folder_only(tmp_path):
    cfg = make_cfg(tmp_path)
    a, b = (cleanup.work_dir_for(cfg.work_root, n) for n in ("A", "B"))
    cleanup.prepare(a)
    cleanup.prepare(b)
    assert main(["clean", "--name", "A"], cfg=cfg) == 0
    assert not a.exists() and b.exists()


def test_clean_all_dry_run_removes_nothing(tmp_path, capsys):
    cfg = make_cfg(tmp_path)
    a = cleanup.work_dir_for(cfg.work_root, "A")
    cleanup.prepare(a)
    assert main(["clean", "--all", "--dry-run"], cfg=cfg) == 0
    assert a.exists() and "would free" in capsys.readouterr().out


def test_clean_all_with_cheap_level_keeps_the_extracted_game(tmp_path):
    cfg = make_cfg(tmp_path)
    a = cleanup.work_dir_for(cfg.work_root, "A")
    cleanup.prepare(a)
    (a / "xcode-derived-data").mkdir()
    (a / "extract").mkdir()
    assert main(["clean", "--all", "--level", "cheap"], cfg=cfg) == 0
    assert not (a / "xcode-derived-data").exists() and (a / "extract").exists()


def test_clean_unknown_name_is_an_error(tmp_path, capsys):
    assert main(["clean", "--name", "Nope"], cfg=make_cfg(tmp_path)) == 2
    assert "Nope" in capsys.readouterr().err
