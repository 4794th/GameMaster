import os

import pytest

from gamemaster import cleanup
from gamemaster.errors import GameMasterError


def fill(path, size=10):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)


def made(root, name="Game", **files):
    work = cleanup.work_dir_for(root, name)
    cleanup.prepare(work)
    for rel, size in files.items():
        fill(work / rel.replace("__", "/"), size)
    return work


def test_work_dir_is_a_safe_slug_under_the_root(tmp_path):
    assert cleanup.work_dir_for(tmp_path, "The Legend: Zelda/OoT") == tmp_path / "The-Legend-Zelda-OoT"
    assert cleanup.work_dir_for(tmp_path, "///") == tmp_path / "game"


def test_prepare_marks_the_folder_as_ours(tmp_path):
    work = cleanup.work_dir_for(tmp_path, "G")
    cleanup.prepare(work)
    assert cleanup.is_ours(work, tmp_path)


def test_a_folder_without_the_marker_is_not_ours(tmp_path):
    (tmp_path / "theirs").mkdir()
    assert not cleanup.is_ours(tmp_path / "theirs", tmp_path)


def test_a_marked_folder_outside_the_root_is_not_ours(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    elsewhere = tmp_path / "elsewhere"
    cleanup.prepare(elsewhere)
    assert not cleanup.is_ours(elsewhere, root)


def test_a_symlinked_work_folder_is_not_ours(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    real = tmp_path / "real"
    cleanup.prepare(real)
    link = root / "link"
    link.symlink_to(real)
    assert not cleanup.is_ours(link, root)


def test_cheap_clean_removes_only_regenerable_output(tmp_path):
    work = made(tmp_path)
    fill(work / "xcode-derived-data/a", 100)
    fill(work / "ipa/b", 20)
    fill(work / "tmp/c", 5)
    fill(work / "extract/v1/RomFS.img", 1000)
    fill(work / "shader/s", 500)
    freed = cleanup.clean(work, tmp_path, "cheap")
    assert freed == 125
    assert not (work / "xcode-derived-data").exists() and not (work / "ipa").exists()
    assert (work / "extract/v1/RomFS.img").exists() and (work / "shader/s").exists()


def test_all_clean_removes_the_whole_folder(tmp_path):
    work = made(tmp_path)
    fill(work / "extract/x", 1000)
    assert cleanup.clean(work, tmp_path, "all") >= 1000
    assert not work.exists()


def test_clean_refuses_a_folder_that_is_not_ours(tmp_path):
    theirs = tmp_path / "theirs"
    fill(theirs / "important", 10)
    with pytest.raises(GameMasterError, match="not created by GameMaster"):
        cleanup.clean(theirs, tmp_path, "all")
    assert (theirs / "important").exists()


def test_dry_run_reports_but_deletes_nothing(tmp_path):
    work = made(tmp_path)
    fill(work / "xcode-derived-data/a", 100)
    assert cleanup.clean(work, tmp_path, "cheap", dry_run=True) == 100
    assert (work / "xcode-derived-data/a").exists()


def test_unknown_level_is_an_error(tmp_path):
    with pytest.raises(GameMasterError, match="level"):
        cleanup.clean(made(tmp_path), tmp_path, "everything")


def test_listing_shows_only_marked_folders_with_sizes(tmp_path):
    a = made(tmp_path, "A")
    fill(a / "extract/x", 300)
    (tmp_path / "stranger").mkdir()
    fill(tmp_path / "stranger/y", 999)
    rows = cleanup.listing(tmp_path)
    assert [(p.name, size >= 300) for p, size in rows] == [("A", True)]
    assert cleanup.listing(tmp_path / "missing") == []


def porter_state(tmp_path, monkeypatch, name="G"):
    """The porter's own work folder for a game: its 'already extracted' notes live there, outside our work folder."""
    monkeypatch.setenv("PORTER_HOME", str(tmp_path / "porter-home"))
    state = tmp_path / "porter-home/work" / cleanup.porter_slug(name)
    state.mkdir(parents=True)
    (state / "extracted.json").write_text("{}")
    return state


def test_the_porters_slug_matches_the_porters_rule():
    assert cleanup.porter_slug("Prince-of-Persia---The-Lost-Crown") == "prince-of-persia---the-lost-crown"
    assert cleanup.porter_slug("Some Game!") == "some-game"
    assert cleanup.porter_slug("---") == "game"


def test_deleting_everything_also_forgets_the_porters_notes_for_that_game(tmp_path, monkeypatch):
    work = made(tmp_path, "Some Game")
    state = porter_state(tmp_path, monkeypatch, work.name)
    other = porter_state(tmp_path, monkeypatch, "another-game")
    cleanup.clean(work, tmp_path, "all")
    assert not state.exists()                       # otherwise the next unpack skips everything and finds nothing
    assert other.exists()                           # another game's notes are never touched


def test_a_dry_run_and_a_cheap_clean_leave_the_porters_notes(tmp_path, monkeypatch):
    work = made(tmp_path, "Some Game")
    state = porter_state(tmp_path, monkeypatch, work.name)
    cleanup.clean(work, tmp_path, "all", dry_run=True)
    cleanup.clean(work, tmp_path, "cheap")
    assert state.exists()


def test_friendly_name_drops_a_trailing_repack_tag_only():
    assert cleanup.friendly_name("Metroid Prime 4 - Beyond [FitGirl Repack]") == "Metroid Prime 4 - Beyond"
    assert cleanup.friendly_name("Some Game [DODI Repack]") == "Some Game"
    assert cleanup.friendly_name("Some Game [repack]  ") == "Some Game"
    assert cleanup.friendly_name("Game [Deluxe Edition]") == "Game [Deluxe Edition]"      # not a repack tag
    assert cleanup.friendly_name("[FitGirl Repack]") == "[FitGirl Repack]"                  # never leave an empty name
    assert cleanup.friendly_name("plain") == "plain"


def test_a_file_with_two_names_is_counted_once(tmp_path):
    # The unpack step links the game file into a second folder: that is one file on disk, not two.
    work = made(tmp_path)
    fill(work / "unpacked/game.nsp", 1000)
    (work / "input").mkdir()
    os.link(work / "unpacked/game.nsp", work / "input/game.nsp")
    assert 1000 <= cleanup.folder_size(work) < 1500
    assert cleanup.clean(work, tmp_path, "all", dry_run=True) < 1500


def test_cheap_size_counts_only_the_cheap_folders(tmp_path):
    work = made(tmp_path)
    fill(work / "xcode-derived-data/a", 100)
    fill(work / "extract/x", 5000)
    assert cleanup.cheap_size(work) == 100
    assert cleanup.folder_size(work) >= 5100
