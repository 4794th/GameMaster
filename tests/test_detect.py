from gamemaster.detect import InputKind, detect


def make_repack(folder, archive="data-1.bin"):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / archive).write_bytes(b"x" * 100 + b"ArC\x01")
    (folder / "setup.exe").write_bytes(b"MZ")
    return folder


def test_freearc_folder_is_repack(tmp_path):
    assert detect(make_repack(tmp_path / "game")) == InputKind.REPACK


def test_repack_archive_suffixes_match_the_porter(tmp_path):
    for i, suffix in enumerate((".arc", ".0", ".BIN")):
        assert detect(make_repack(tmp_path / f"g{i}", f"data{suffix}")) == InputKind.REPACK


def test_bin_without_setup_exe_is_not_a_repack(tmp_path):
    (tmp_path / "a.bin").write_bytes(b"x" + b"ArC\x01")
    assert detect(tmp_path) == InputKind.UNKNOWN


def test_plain_bin_without_footer_is_not_repack(tmp_path):
    (tmp_path / "a.bin").write_bytes(b"nothing here")
    (tmp_path / "setup.exe").write_bytes(b"MZ")
    assert detect(tmp_path) == InputKind.UNKNOWN


def test_nsp_file_is_switch1(tmp_path):
    f = tmp_path / "game.nsp"
    f.write_bytes(b"")
    assert detect(f) == InputKind.SWITCH1


def test_folder_with_xci_is_switch1(tmp_path):
    (tmp_path / "game.xci").write_bytes(b"")
    assert detect(tmp_path) == InputKind.SWITCH1


def test_nup_is_switch2(tmp_path):
    f = tmp_path / "0400486024dec000_v131072.nup"
    f.write_bytes(b"")
    assert detect(f) == InputKind.SWITCH2


def test_mixed_folder_is_unknown(tmp_path):
    make_repack(tmp_path)
    (tmp_path / "game.nsp").write_bytes(b"")
    assert detect(tmp_path) == InputKind.UNKNOWN


def make_windows_game(folder, exe="game.exe", nested=False):
    target = folder / "bin" if nested else folder
    target.mkdir(parents=True, exist_ok=True)
    (target / exe).write_bytes(b"MZ")
    return folder


def test_folder_with_a_game_exe_is_a_windows_game(tmp_path):
    assert detect(make_windows_game(tmp_path / "g")) == InputKind.WINDOWS


def test_an_exe_one_level_down_counts(tmp_path):
    assert detect(make_windows_game(tmp_path / "g", nested=True)) == InputKind.WINDOWS


def test_a_lone_installer_is_not_a_windows_game(tmp_path):
    (tmp_path / "setup.exe").write_bytes(b"MZ")
    assert detect(tmp_path) == InputKind.UNKNOWN


def test_a_switch_file_beside_an_emulator_is_a_switch_game(tmp_path):
    # An unpacked repack that ships its own emulator: the console file decides, not the .exe files.
    (tmp_path / "MP4B.nsp").write_bytes(b"")
    (tmp_path / "citron.exe").write_bytes(b"MZ")
    (tmp_path / "Qt6Core.dll").write_bytes(b"")
    assert detect(tmp_path) == InputKind.SWITCH1


def test_two_kinds_of_console_file_are_unknown_even_with_exes(tmp_path):
    (tmp_path / "a.nsp").write_bytes(b"")
    (tmp_path / "b.nup").write_bytes(b"")
    (tmp_path / "citron.exe").write_bytes(b"MZ")
    assert detect(tmp_path) == InputKind.UNKNOWN


def make_dump(folder, layout="base"):
    """A Switch game already extracted into folders, as NX2Apple's pack_dump.py documents them."""
    paths = {"base": "base/exefs/main.npdm", "flat": "exefs/main.npdm", "update": "updates/458752/exefs/main.npdm"}
    npdm = folder / paths[layout]
    npdm.parent.mkdir(parents=True, exist_ok=True)
    npdm.write_bytes(b"META")
    return folder


def test_a_folder_with_base_exefs_is_an_extracted_dump(tmp_path):
    assert detect(make_dump(tmp_path / "g", "base")) == InputKind.DUMP


def test_exefs_directly_in_the_folder_counts_as_the_base(tmp_path):
    assert detect(make_dump(tmp_path / "g", "flat")) == InputKind.DUMP


def test_a_dump_that_holds_only_an_update_is_still_a_dump(tmp_path):
    assert detect(make_dump(tmp_path / "g", "update")) == InputKind.DUMP


def test_folders_without_code_are_not_dumps(tmp_path):
    (tmp_path / "base/romfs").mkdir(parents=True)
    (tmp_path / "base/exefs").mkdir()                      # no main.npdm inside
    (tmp_path / "base/romfs/a.bin").write_bytes(b"x")
    assert detect(tmp_path) == InputKind.UNKNOWN


def test_a_dump_beside_a_console_file_is_ambiguous(tmp_path):
    make_dump(tmp_path, "base")
    (tmp_path / "game.nsp").write_bytes(b"")
    assert detect(tmp_path) == InputKind.UNKNOWN


def test_a_dump_beside_exe_files_is_still_a_dump(tmp_path):
    make_dump(tmp_path, "base")
    (tmp_path / "tool.exe").write_bytes(b"MZ")
    assert detect(tmp_path) == InputKind.DUMP


def test_missing_and_empty_are_unknown(tmp_path):
    assert detect(tmp_path / "nope") == InputKind.UNKNOWN
    assert detect(tmp_path) == InputKind.UNKNOWN
