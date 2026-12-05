import json
import plistlib
from pathlib import Path

import pytest

from gamemaster import ios_install as ii
from gamemaster.errors import GameMasterError


def opts(tmp_path, **kw):
    base = dict(work=tmp_path / "work", team="TEAM123456", device="UDID-1", push_romfs=False,
                nx2apple_repo=tmp_path / "nx")
    base.update(kw)
    return ii.InstallOptions(**base)


def listing(*schemes):
    return "Command line invocation:\n" + json.dumps({"project": {"schemes": list(schemes)}})


def make_app(work, bundle_id="org.nxnative.x.TEAM123456"):
    app = work / "xcode-derived-data/Build/Products/Release-iphoneos/DmIOS.app"
    app.mkdir(parents=True)
    (app / "Info.plist").write_bytes(plistlib.dumps({"CFBundleIdentifier": bundle_id}))
    return app


class Fake:
    """Records argvs; answers per prefix."""
    def __init__(self, answers=None):
        self.calls, self.answers = [], answers or {}

    def __call__(self, argv, cwd=None):
        self.calls.append(list(map(str, argv)))
        for prefix, reply in self.answers.items():
            if " ".join(map(str, argv)).startswith(prefix):
                return reply
        return 0, ""


def test_pick_scheme_takes_the_only_scheme():
    assert ii.pick_scheme(listing("Ocarina of Time (0400486024DEC000)")) == "Ocarina of Time (0400486024DEC000)"


def test_pick_scheme_refuses_zero_or_many():
    for text in (listing(), listing("a", "b")):
        with pytest.raises(GameMasterError, match="scheme"):
            ii.pick_scheme(text)


def test_build_argv_signs_with_the_team_for_the_device(tmp_path):
    o = opts(tmp_path)
    argv = ii.build_argv(o, "S (ID)")
    assert argv[0] == "xcodebuild"
    assert argv[argv.index("-scheme") + 1] == "S (ID)"
    assert argv[argv.index("-destination") + 1] == "id=UDID-1"
    assert argv[argv.index("-project") + 1] == str(o.work / "xcode/DmIOS.xcodeproj")
    assert argv[argv.index("-derivedDataPath") + 1] == str(o.work / "xcode-derived-data")
    assert "-allowProvisioningUpdates" in argv and "DEVELOPMENT_TEAM=TEAM123456" in argv
    assert argv[argv.index("-configuration") + 1] == "Release"


def test_run_builds_then_installs(tmp_path):
    o = opts(tmp_path)
    app = make_app(o.work)
    fake = Fake({"xcodebuild -project": (0, listing("S (ID)"))})
    ii.run_install(o, fake, say=lambda s: None)
    assert [c[0] for c in fake.calls] == ["xcodebuild", "xcodebuild", "xcrun"]
    assert fake.calls[0][-2:] == ["-list", "-json"] and fake.calls[1][-1] == "build"
    assert fake.calls[-1] == ["xcrun", "devicectl", "device", "install", "app", "--device", "UDID-1", str(app)]


def test_no_xcode_account_names_the_fix(tmp_path):
    o = opts(tmp_path)
    fake = Fake({"xcodebuild -project": (0, listing("S (ID)")),
                 "xcodebuild -scheme": (65, "error: No Accounts: Add a new account in Accounts settings.")})
    with pytest.raises(GameMasterError, match="Xcode.*Settings.*Accounts"):
        ii.run_install(o, fake, say=lambda s: None)


def test_failed_install_is_an_error(tmp_path):
    o = opts(tmp_path)
    make_app(o.work)
    fake = Fake({"xcodebuild -project": (0, listing("S")), "xcrun devicectl": (1, "boom")})
    with pytest.raises(GameMasterError, match="install"):
        ii.run_install(o, fake, say=lambda s: None)


def test_push_romfs_uses_the_installed_bundle_id_and_newest_image(tmp_path):
    o = opts(tmp_path, push_romfs=True)
    make_app(o.work, "org.nxnative.abc.TEAM123456")
    old = o.work / "extract/v1/RomFS.img"
    new = o.work / "extract/v2/RomFS.img"
    for p in (old, new):
        p.parent.mkdir(parents=True)
        p.write_text("")
    import os
    os.utime(old, (1, 1))
    fake = Fake({"xcodebuild -project": (0, listing("S"))})
    ii.run_install(o, fake, say=lambda s: None)
    assert fake.calls[-1] == [str(o.nx2apple_repo / "engine/scripts/push_romfs.sh"), "UDID-1",
                              "org.nxnative.abc.TEAM123456", str(new)]


def test_push_romfs_without_an_image_is_an_error(tmp_path):
    o = opts(tmp_path, push_romfs=True)
    make_app(o.work)
    with pytest.raises(GameMasterError, match="RomFS"):
        ii.run_install(o, Fake({"xcodebuild -project": (0, listing("S"))}), say=lambda s: None)


def test_device_is_detected_when_exactly_one_is_connected(tmp_path):
    o = opts(tmp_path, device=None)
    make_app(o.work)
    fake = Fake({"idevice_id": (0, "00008160-AAAA\n"), "xcodebuild -project": (0, listing("S"))})
    ii.run_install(o, fake, say=lambda s: None)
    assert fake.calls[-1][-2] == "00008160-AAAA" or "00008160-AAAA" in fake.calls[-1]


@pytest.mark.parametrize("out", ["", "a\nb\n"])
def test_device_detection_needs_exactly_one(tmp_path, out):
    o = opts(tmp_path, device=None)
    with pytest.raises(GameMasterError, match="--device"):
        ii.run_install(o, Fake({"idevice_id": (0, out)}), say=lambda s: None)
