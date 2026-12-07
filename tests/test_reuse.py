import errno
import json
import os
from pathlib import Path

from gamemaster import cleanup
from gamemaster.cli import main
from gamemaster.config import Config

GB = 1 << 30
OK = dict(free_bytes=lambda p: 500 * GB, metal_check=lambda: True)

KEYS = "\n".join(f"{n} = {'cd' * 16}" for n in (
    "master_key_00", "master_key_01", "header_key", "aes_kek_generation_source", "key_area_key_application_source")) + "\n"


def make_cfg(tmp_path, porter=True):
    for n in ("nx2apple", "mng") + (("porter",) if porter else ()):
        (tmp_path / n).mkdir(exist_ok=True)
    return Config(tmp_path / "porter", tmp_path / "nx2apple", tmp_path / "mng", "python3.15",
                  tmp_path / "Applications", work_root=tmp_path / "work")


def make_repack(tmp_path):
    folder = tmp_path / "my repack"
    folder.mkdir(exist_ok=True)
    (folder / "data.bin").write_bytes(b"x" * 10 + b"ArC\x01")
    (folder / "setup.exe").write_bytes(b"MZ")
    return folder


def earlier_unpack(tmp_path, files=None):
    """An unpack made some time ago (for example by the porter)."""
    folder = tmp_path / "earlier" / "metroid"
    for rel, data in (files or {"MP4B.nsp": b"nsp", "citron.exe": b"MZ", "data/readme.txt": b"hi"}).items():
        (folder / rel).parent.mkdir(parents=True, exist_ok=True)
        (folder / rel).write_bytes(data) if isinstance(data, bytes) else (folder / rel).write_text(data)
    return folder


def events_of(capsys):
    return [json.loads(l) for l in capsys.readouterr().out.splitlines() if l.strip()]


def never_run(*a, **k):
    raise AssertionError("the porter must not run when reusing an earlier unpack")


def test_reusing_an_unpack_links_the_files_and_never_runs_the_porter(tmp_path, capsys, monkeypatch):
    cfg = make_cfg(tmp_path)
    monkeypatch.setattr("gamemaster.cli.run_steps", never_run)
    earlier = earlier_unpack(tmp_path)
    code = main(["extract", str(make_repack(tmp_path)), "--name", "G", "--reuse", str(earlier), "--json"],
                cfg=cfg, **OK)
    got = events_of(capsys)
    assert code == 0
    done = next(e for e in got if e["event"] == "unpacked")
    work = cleanup.work_dir_for(cfg.work_root, "G")
    assert done["kind"] == "switch1" and done["files"] == ["MP4B.nsp"] and done["emulator"] is True
    assert done["input"] == str(work / "input")
    unpacked = cleanup.unpacked_dir(work)
    for rel in ("MP4B.nsp", "citron.exe", "data/readme.txt"):               # mirrored, and linked not copied
        assert os.stat(unpacked / rel).st_ino == os.stat(earlier / rel).st_ino
    assert (unpacked / ".gamemaster-unpacked").exists()
    assert (earlier / "MP4B.nsp").read_bytes() == b"nsp"                    # the original is untouched


def test_reuse_needs_neither_the_porter_nor_free_space(tmp_path, capsys, monkeypatch):
    cfg = make_cfg(tmp_path, porter=False)
    monkeypatch.setattr("gamemaster.cli.run_steps", never_run)
    code = main(["extract", str(make_repack(tmp_path)), "--name", "G", "--reuse", str(earlier_unpack(tmp_path)),
                 "--json"], cfg=cfg, free_bytes=lambda p: 1, metal_check=lambda: True)
    assert code == 0


def test_reusing_a_folder_with_nothing_buildable_is_refused(tmp_path, capsys):
    junk = earlier_unpack(tmp_path, {"readme.txt": "hi"})
    code = main(["extract", str(make_repack(tmp_path)), "--name", "G", "--reuse", str(junk), "--json"],
                cfg=make_cfg(tmp_path), **OK)
    assert code == 2
    assert [e["code"] for e in events_of(capsys) if e["event"] == "error"] == ["reuse_unknown"]


def test_reusing_a_folder_that_does_not_exist_is_refused(tmp_path, capsys):
    code = main(["extract", str(make_repack(tmp_path)), "--name", "G", "--reuse", str(tmp_path / "nope"), "--json"],
                cfg=make_cfg(tmp_path), **OK)
    assert code == 2
    assert [e["code"] for e in events_of(capsys) if e["event"] == "error"] == ["reuse_missing"]


def test_a_folder_on_another_disk_is_refused_instead_of_copied(tmp_path, capsys, monkeypatch):
    def cross_device(src, dst):
        raise OSError(errno.EXDEV, "Cross-device link")
    monkeypatch.setattr("gamemaster.cli.os.link", cross_device)
    cfg = make_cfg(tmp_path)
    code = main(["extract", str(make_repack(tmp_path)), "--name", "G", "--reuse", str(earlier_unpack(tmp_path)),
                 "--json"], cfg=cfg, **OK)
    assert code == 2
    assert [e["code"] for e in events_of(capsys) if e["event"] == "error"] == ["reuse_cross_volume"]
    assert not cleanup.unpacked_dir(cleanup.work_dir_for(cfg.work_root, "G")).exists()      # no half-linked folder left


def test_reusing_twice_does_not_relink(tmp_path, capsys, monkeypatch):
    cfg = make_cfg(tmp_path)
    earlier = earlier_unpack(tmp_path)
    args = ["extract", str(make_repack(tmp_path)), "--name", "G", "--reuse", str(earlier), "--json"]
    assert main(args, cfg=cfg, **OK) == 0
    events_of(capsys)
    real_link = os.link

    def link(src, dst):
        assert "/unpacked/" not in str(dst), "the unpacked folder was linked a second time"
        real_link(src, dst)                                   # the small input folder is rebuilt each time
    monkeypatch.setattr("gamemaster.cli.os.link", link)
    assert main(args, cfg=cfg, **OK) == 0


def test_a_keys_file_in_a_reused_unpack_is_found_too(tmp_path, capsys):
    earlier = earlier_unpack(tmp_path, {"MP4B.nsp": b"nsp", "k/prod.keys": KEYS})
    main(["extract", str(make_repack(tmp_path)), "--name", "G", "--reuse", str(earlier), "--json"],
         cfg=make_cfg(tmp_path), **OK)
    done = next(e for e in events_of(capsys) if e["event"] == "unpacked")
    assert done["keys"] is not None and done["keys"].endswith("k/prod.keys")


def test_cleaning_removes_only_gamemasters_links(tmp_path):
    cfg = make_cfg(tmp_path)
    earlier = earlier_unpack(tmp_path)
    main(["extract", str(make_repack(tmp_path)), "--name", "G", "--reuse", str(earlier)], cfg=cfg, **OK)
    assert main(["clean", "--name", "G"], cfg=cfg) == 0
    assert (earlier / "MP4B.nsp").read_bytes() == b"nsp"
    assert not cleanup.work_dir_for(cfg.work_root, "G").exists()


def test_dry_run_with_reuse_changes_nothing(tmp_path, capsys):
    cfg = make_cfg(tmp_path)
    code = main(["extract", str(make_repack(tmp_path)), "--name", "G", "--reuse", str(earlier_unpack(tmp_path)),
                 "--dry-run", "--json"], cfg=cfg, **OK)
    assert code == 0 and not (tmp_path / "work").exists()


# ---- finding earlier unpacks

def test_earlier_unpacks_lists_buildable_folders_from_the_porters_games_folder(tmp_path, capsys, monkeypatch):
    games = tmp_path / "porter-home" / "games"
    switch = games / "metroid-prime-4---beyond"
    switch.mkdir(parents=True)
    (switch / "MP4B.nsp").write_bytes(b"x" * 1000)
    (switch / "citron.exe").write_bytes(b"MZ")
    windows = games / "some-pc-game"
    windows.mkdir()
    (windows / "game.exe").write_bytes(b"MZ")
    (games / "junk").mkdir()
    (games / "junk/readme.txt").write_text("hi")
    monkeypatch.setenv("PORTER_HOME", str(tmp_path / "porter-home"))
    assert main(["earlier-unpacks", "--json"], cfg=make_cfg(tmp_path)) == 0
    got = events_of(capsys)[0]
    assert got["event"] == "earlier_unpacks"
    names = {f["name"]: f for f in got["folders"]}
    assert set(names) == {"metroid-prime-4---beyond", "some-pc-game"}
    assert names["metroid-prime-4---beyond"]["kind"] == "switch1"
    assert names["metroid-prime-4---beyond"]["path"] == str(switch)
    assert names["metroid-prime-4---beyond"]["bytes"] >= 1000


def test_earlier_unpacks_also_lists_an_extracted_dump(tmp_path, capsys, monkeypatch):
    games = tmp_path / "porter-home/games/some-dump"
    (games / "base/exefs").mkdir(parents=True)
    (games / "base/exefs/main.npdm").write_bytes(b"META")
    monkeypatch.setenv("PORTER_HOME", str(tmp_path / "porter-home"))
    main(["earlier-unpacks", "--json"], cfg=make_cfg(tmp_path))
    folders = events_of(capsys)[0]["folders"]
    assert [(f["name"], f["kind"]) for f in folders] == [("some-dump", "dump")]


def test_earlier_unpacks_with_no_porter_folder_is_an_empty_list(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("PORTER_HOME", str(tmp_path / "nothing-here"))
    assert main(["earlier-unpacks", "--json"], cfg=make_cfg(tmp_path)) == 0
    assert events_of(capsys)[0] == {"event": "earlier_unpacks", "folders": []}
