import pytest

from gamemaster.detect import InputKind
from gamemaster.errors import GameMasterError
from gamemaster.targets import Target, allowed_targets, check_target


def test_repack_allows_only_mac():
    assert allowed_targets(InputKind.REPACK) == {Target.MAC}


def test_repack_ios_error_names_wine():
    with pytest.raises(GameMasterError, match="Wine"):
        check_target(InputKind.REPACK, Target.IOS)


def test_switch1_allows_both():
    assert allowed_targets(InputKind.SWITCH1) == {Target.MAC, Target.IOS}


def test_switch2_default_and_mng_mac_only():
    assert allowed_targets(InputKind.SWITCH2) == {Target.MAC}
    assert allowed_targets(InputKind.SWITCH2, "mng") == {Target.MAC}


def test_switch2_nx2apple_allows_both():
    assert allowed_targets(InputKind.SWITCH2, "nx2apple") == {Target.MAC, Target.IOS}


def test_unknown_allows_none():
    assert allowed_targets(InputKind.UNKNOWN) == set()
    with pytest.raises(GameMasterError):
        check_target(InputKind.UNKNOWN, Target.MAC)
