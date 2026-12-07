from pathlib import Path

from gamemaster.config import Config
from gamemaster.detect import InputKind
from gamemaster.preflight import is_icloud_path, preflight, stale_staging
from gamemaster.targets import Target

GB = 1 << 30


def make_cfg(tmp_path, create=("porter", "nx2apple", "mng")):
    repos = {n: tmp_path / n for n in ("porter", "nx2apple", "mng")}
    for n in create:
        repos[n].mkdir()
    return Config(repos["porter"], repos["nx2apple"], repos["mng"], "python3.15", tmp_path / "Applications")


def run(tmp_path, kind=InputKind.REPACK, out=None, free=100 * GB, cfg=None, home=None, **kw):
    return preflight(kind, Target.MAC, out or tmp_path / "Applications/Game.app",
                     cfg or make_cfg(tmp_path), free_bytes=lambda p: free,
                     home=home or tmp_path / "home", metal_check=lambda: True, **kw)


def test_clean_run_has_no_problems(tmp_path):
    assert run(tmp_path) == []


def test_icloud_desktop_refused(tmp_path):
    home = tmp_path / "home"
    out = home / "Desktop/Ocarina of Time.app"
    assert is_icloud_path(out, home)
    problems = run(tmp_path, out=out, home=home)
    assert any("iCloud" in p for p in problems)


def test_applications_is_not_icloud(tmp_path):
    home = tmp_path / "home"
    assert not is_icloud_path(home / "Applications/Game.app", home)


def test_low_space_reported_for_repack(tmp_path):
    problems = run(tmp_path, free=2 * GB)
    assert any("free space" in p for p in problems)


def test_stale_ready_folder_reported_not_deleted(tmp_path):
    out = tmp_path / "Applications/Game.app"
    stale = out.parent / ".Game.app.ready"
    stale.mkdir(parents=True)
    assert stale_staging(out) == [stale]
    problems = run(tmp_path, out=out)
    assert any(".Game.app.ready" in p for p in problems)
    assert stale.exists()


def test_missing_repo_reported(tmp_path):
    cfg = make_cfg(tmp_path, create=("nx2apple", "mng"))
    problems = run(tmp_path, cfg=cfg)
    assert any("mac-game-porter" in p for p in problems)


def test_a_windows_game_is_checked_like_a_repack(tmp_path):
    cfg = make_cfg(tmp_path)
    assert run(tmp_path, kind=InputKind.WINDOWS, cfg=cfg) == []
    assert any("free space" in p for p in run(tmp_path, kind=InputKind.WINDOWS, free=2 * GB, cfg=cfg))


def test_a_windows_game_needs_the_porter_repo(tmp_path):
    cfg = make_cfg(tmp_path, create=("nx2apple", "mng"))
    assert any("mac-game-porter" in p for p in run(tmp_path, kind=InputKind.WINDOWS, cfg=cfg))


def test_a_dump_is_checked_like_a_switch_game(tmp_path):
    cfg = make_cfg(tmp_path)
    assert run(tmp_path, kind=InputKind.DUMP, cfg=cfg) == []
    assert any("free space" in p for p in run(tmp_path, kind=InputKind.DUMP, free=10 * GB, cfg=cfg))
    problems = preflight(InputKind.DUMP, Target.MAC, tmp_path / "Applications/G.app", cfg,
                         free_bytes=lambda p: 100 * GB, home=tmp_path / "home", metal_check=lambda: False)
    assert any("Metal" in p for p in problems)


def test_a_dump_needs_the_nx2apple_repo(tmp_path):
    cfg = make_cfg(tmp_path, create=("porter", "mng"))
    assert any("NX2Apple" in p for p in run(tmp_path, kind=InputKind.DUMP, cfg=cfg))


def test_missing_metal_reported_for_switch(tmp_path):
    problems = preflight(InputKind.SWITCH1, Target.MAC, tmp_path / "Applications/G.app",
                         make_cfg(tmp_path), free_bytes=lambda p: 100 * GB,
                         home=tmp_path / "home", metal_check=lambda: False)
    assert any("Metal" in p for p in problems)
