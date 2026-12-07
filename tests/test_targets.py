import pytest

from gamemaster.detect import InputKind
from gamemaster.errors import GameMasterError
from gamemaster.targets import Target, allowed_targets, check_target


def test_a_repack_is_only_a_container_and_must_be_unpacked_first():
    assert allowed_targets(InputKind.REPACK) == set()
    for target in (Target.MAC, Target.IOS):
        with pytest.raises(GameMasterError, match="unpack") as e:
            check_target(InputKind.REPACK, target)
        assert e.value.code == "unpack_first"


def test_windows_game_allows_only_mac():
    assert allowed_targets(InputKind.WINDOWS) == {Target.MAC}
    assert allowed_targets(InputKind.WINDOWS, "nx2apple") == {Target.MAC}


def test_windows_game_ios_error_names_wine():
    with pytest.raises(GameMasterError, match="Wine") as e:
        check_target(InputKind.WINDOWS, Target.IOS)
    assert e.value.code == "windows_to_ios"


def test_switch1_allows_both():
    assert allowed_targets(InputKind.SWITCH1) == {Target.MAC, Target.IOS}


def test_an_extracted_dump_allows_both_like_switch1():
    assert allowed_targets(InputKind.DUMP) == {Target.MAC, Target.IOS}
    assert allowed_targets(InputKind.DUMP, "nx2apple") == {Target.MAC, Target.IOS}


def test_switch2_default_and_mng_mac_only():
    assert allowed_targets(InputKind.SWITCH2) == {Target.MAC}
    assert allowed_targets(InputKind.SWITCH2, "mng") == {Target.MAC}


def test_switch2_nx2apple_allows_both():
    assert allowed_targets(InputKind.SWITCH2, "nx2apple") == {Target.MAC, Target.IOS}


def test_unknown_allows_none():
    assert allowed_targets(InputKind.UNKNOWN) == set()
    with pytest.raises(GameMasterError):
        check_target(InputKind.UNKNOWN, Target.MAC)
