import json
from pathlib import Path

from gamemaster import cleanup, keys
from gamemaster.cli import main
from gamemaster.config import Config

GB = 1 << 30
OK = dict(free_bytes=lambda p: 500 * GB, metal_check=lambda: True)

# Made-up placeholder lines in the shape of a keys file (not real keys).
VALID = "\n".join(f"{name} = {'ab' * 16}" for name in (
    "master_key_00", "master_key_01", "header_key", "aes_kek_generation_source",
    "key_area_key_application_source", "titlekek_source")) + "\n"


def put(folder: Path, rel: str, text: str) -> Path:
    path = folder / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def test_a_keys_file_nested_in_the_folder_is_found(tmp_path):
    found = put(tmp_path, "data/keys/prod.keys", VALID)
    assert keys.find_keys(tmp_path) == found


def test_the_name_is_matched_ignoring_case(tmp_path):
    found = put(tmp_path, "Keys/PROD.KEYS", VALID)
    assert keys.find_keys(tmp_path) == found


def test_a_file_that_is_not_a_keys_file_is_ignored(tmp_path):
    put(tmp_path, "prod.keys", "")
    put(tmp_path, "a/prod.keys", "hello world\nthis is not a key file\n")
    assert keys.find_keys(tmp_path) is None


def test_the_first_valid_one_wins_over_an_invalid_one(tmp_path):
    put(tmp_path, "a/prod.keys", "junk")
    good = put(tmp_path, "b/prod.keys", VALID)
    assert keys.find_keys(tmp_path) == good


def test_a_huge_file_is_never_read(tmp_path):
    path = tmp_path / "prod.keys"
    with open(path, "wb") as f:
        f.truncate(50 * 1024 * 1024)
    assert keys.find_keys(tmp_path) is None


def test_the_search_does_not_go_arbitrarily_deep(tmp_path):
    put(tmp_path, "a/b/c/d/e/f/prod.keys", VALID)
    assert keys.find_keys(tmp_path) is None
    near = put(tmp_path, "a/b/prod.keys", VALID)
    assert keys.find_keys(tmp_path) == near


def test_nothing_found_in_an_empty_or_missing_folder(tmp_path):
    assert keys.find_keys(tmp_path) is None
    assert keys.find_keys(tmp_path / "missing") is None


# ---- through the CLI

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


def fake_unpack(files):
    def run(steps, log, on_line):
        dest = Path(steps[0].argv[3])
        dest.mkdir(parents=True, exist_ok=True)
        for rel, data in files.items():
            (dest / rel).parent.mkdir(parents=True, exist_ok=True)
            (dest / rel).write_text(data) if isinstance(data, str) else (dest / rel).write_bytes(data)
        return 0
    return run


def unpacked_event(capsys):
    out = [json.loads(l) for l in capsys.readouterr().out.splitlines() if l.strip()]
    return next(e for e in out if e["event"] == "unpacked")


def test_extract_reports_the_keys_file_it_found(tmp_path, capsys, monkeypatch):
    cfg = make_cfg(tmp_path)
    monkeypatch.setattr("gamemaster.cli.run_steps",
                        fake_unpack({"MP4B.nsp": b"nsp", "citron.exe": b"MZ", "data/keys/prod.keys": VALID}))
    assert main(["extract", str(make_repack(tmp_path)), "--name", "G", "--json"], cfg=cfg, **OK) == 0
    event = unpacked_event(capsys)
    unpacked = cleanup.unpacked_dir(cleanup.work_dir_for(cfg.work_root, "G"))
    assert event["keys"] == str(unpacked / "data/keys/prod.keys")
    assert "ab" * 16 not in json.dumps(event)                       # the path only, never the contents


def test_extract_says_null_when_there_are_no_keys(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr("gamemaster.cli.run_steps", fake_unpack({"MP4B.nsp": b"nsp"}))
    main(["extract", str(make_repack(tmp_path)), "--name", "G", "--json"], cfg=make_cfg(tmp_path), **OK)
    assert unpacked_event(capsys)["keys"] is None


def test_plain_extract_output_names_the_file_not_its_contents(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr("gamemaster.cli.run_steps", fake_unpack({"MP4B.nsp": b"nsp", "k/prod.keys": VALID}))
    main(["extract", str(make_repack(tmp_path)), "--name", "G"], cfg=make_cfg(tmp_path), **OK)
    out = capsys.readouterr().out
    assert "keys file" in out and "prod.keys" in out and "ab" * 16 not in out


def work_layout(tmp_path, keys_text=VALID):
    """What `extract` leaves: <work>/unpacked (with a keys file) and <work>/input (only the game)."""
    cfg = make_cfg(tmp_path)
    work = cleanup.work_dir_for(cfg.work_root, "G")
    cleanup.prepare(work)
    put(work, "unpacked/data/keys/prod.keys", keys_text) if keys_text is not None else None
    (work / "unpacked").mkdir(exist_ok=True)
    (work / "input").mkdir()
    (work / "input/MP4B.nsp").write_bytes(b"nsp")
    return cfg, work


def test_build_uses_the_keys_found_in_the_repack_when_none_is_given(tmp_path, capsys):
    cfg, work = work_layout(tmp_path)
    code = main(["build", str(work / "input"), "--target", "mac", "--name", "G", "--dry-run"], cfg=cfg, **OK)
    out = capsys.readouterr().out
    assert code == 0
    assert f"-k {work / 'unpacked/data/keys/prod.keys'}" in out
    assert "keys file found in the repack" in out and "ab" * 16 not in out


def test_an_explicit_keys_file_wins(tmp_path, capsys):
    cfg, work = work_layout(tmp_path)
    mine = put(tmp_path, "mine/prod.keys", VALID)
    main(["build", str(work / "input"), "--target", "mac", "--name", "G", "--keys", str(mine), "--dry-run"],
         cfg=cfg, **OK)
    out = capsys.readouterr().out
    assert f"-k {mine}" in out and "found in the repack" not in out


def test_without_any_keys_the_error_is_still_clear(tmp_path, capsys):
    cfg, work = work_layout(tmp_path, keys_text=None)
    code = main(["build", str(work / "input"), "--target", "mac", "--name", "G", "--dry-run"], cfg=cfg, **OK)
    assert code == 2
    assert "--keys" in capsys.readouterr().err


def test_a_folder_that_is_not_a_gamemaster_input_never_searches_elsewhere(tmp_path, capsys):
    cfg = make_cfg(tmp_path)
    folder = tmp_path / "somewhere/input"
    folder.mkdir(parents=True)
    (folder / "game.nsp").write_bytes(b"nsp")
    put(tmp_path, "somewhere/unpacked/prod.keys", VALID)               # looks similar, but not ours
    code = main(["build", str(folder), "--target", "mac", "--name", "G", "--dry-run"], cfg=cfg, **OK)
    assert code == 2
