"""Build, sign and install a prepared NX2Apple iPhone project on a connected phone.

Run after `build_ipa_from_nsp.py --prepare-xcode` (the backend plans both steps). Xcode signs the app at
build time with the user's own team, so the Increased Memory Limit entitlement survives: an unsigned IPA
re-signed by a third-party tool (Sideloadly) loses it and the game cannot reserve its memory.

    python -m gamemaster.ios_install --work-dir W --team ID [--device UDID] [--push-romfs --nx2apple-repo R]
"""
import argparse
import json
import plistlib
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .errors import GameMasterError
from .events import ERROR_MARK

NO_ACCOUNT = ("Xcode has no Apple ID to sign with: open Xcode > Settings > Accounts, add the Apple ID "
              "(a free one works), then run this again")

Runner = Callable[..., tuple[int, str]]


@dataclass
class InstallOptions:
    work: Path
    team: str
    device: str | None = None
    push_romfs: bool = False
    nx2apple_repo: Path | None = None


def pick_scheme(listing: str) -> str:
    """The one scheme of the prepared project, from `xcodebuild -list -json` output."""
    try:
        schemes = json.loads(listing[listing.index("{"):])["project"]["schemes"]
    except (ValueError, KeyError) as e:
        raise GameMasterError(f"could not read the Xcode project's schemes: {e}", "xcode_project") from e
    if len(schemes) != 1:
        raise GameMasterError(f"expected one Xcode scheme in the prepared project, found {len(schemes)}: {schemes}",
                              "xcode_project")
    return schemes[0]


def _project(o: InstallOptions) -> Path:
    return o.work / "xcode/DmIOS.xcodeproj"


def _derived(o: InstallOptions) -> Path:
    return o.work / "xcode-derived-data"


def list_argv(o: InstallOptions) -> list[str]:
    return ["xcodebuild", "-project", str(_project(o)), "-list", "-json"]


def build_argv(o: InstallOptions, scheme: str) -> list[str]:
    return ["xcodebuild", "-scheme", scheme, "-project", str(_project(o)), "-configuration", "Release",
            "-destination", f"id={o.device}", "-derivedDataPath", str(_derived(o)),
            "-allowProvisioningUpdates", f"DEVELOPMENT_TEAM={o.team}", "build"]


def app_path(o: InstallOptions) -> Path:
    return _derived(o) / "Build/Products/Release-iphoneos/DmIOS.app"


def install_argv(device: str, app: Path) -> list[str]:
    return ["xcrun", "devicectl", "device", "install", "app", "--device", device, str(app)]


def find_romfs(work: Path) -> Path:
    images = sorted(Path(work).glob("extract/v*/RomFS.img"), key=lambda p: p.stat().st_mtime)
    if not images:
        raise GameMasterError(f"no RomFS.img under {work}/extract (the prepare step makes it)", "romfs_missing")
    return images[-1]


def detect_device(run: Runner) -> str:
    code, out = run(["idevice_id", "-l"])
    devices = [line.strip() for line in out.splitlines() if line.strip()] if code == 0 else []
    if len(devices) != 1:
        raise GameMasterError(f"found {len(devices)} connected iPhones; pass --device <UDID> "
                              "(idevice_id -l lists them; needs brew install libimobiledevice)",
                              "phone_not_found" if not devices else "several_phones")
    return devices[0]


def run_install(o: InstallOptions, run: Runner, say: Callable[[str], None] = print) -> None:
    device = o.device or detect_device(run)
    o = InstallOptions(o.work, o.team, device, o.push_romfs, o.nx2apple_repo)
    code, out = run(list_argv(o))
    if code != 0:
        raise GameMasterError(f"xcodebuild -list failed:\n{out}", "xcode_project")
    scheme = pick_scheme(out)
    say(f"building and signing {scheme} with team {o.team}")
    code, out = run(build_argv(o, scheme))
    if code != 0:
        if "No Accounts" in out:
            raise GameMasterError(NO_ACCOUNT, "no_xcode_account")
        raise GameMasterError(f"xcodebuild failed (exit {code})", "build_failed")
    app = app_path(o)
    say(f"installing {app.name} on {device}")
    code, out = run(install_argv(device, app))
    if code != 0:
        raise GameMasterError(f"devicectl install failed (exit {code}); is the phone unlocked and trusted?",
                              "install_failed")
    if o.push_romfs:
        image = find_romfs(o.work)
        bundle = plistlib.loads((app / "Info.plist").read_bytes())["CFBundleIdentifier"]
        say(f"copying the game files ({image.stat().st_size >> 20} MB) to {bundle}")
        code, out = run([str(o.nx2apple_repo / "engine/scripts/push_romfs.sh"), device, bundle, str(image)])
        if code != 0:
            raise GameMasterError(f"copying the game files failed (exit {code}); run it again", "push_failed")
    say("installed")


def _stream(argv, cwd=None) -> tuple[int, str]:
    proc = subprocess.Popen(argv, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    lines = []
    for line in proc.stdout:
        lines.append(line)
        if argv[0] != "xcodebuild" or "error:" in line:     # xcodebuild's full output is long; keep errors
            print(line, end="", flush=True)
    return proc.wait(), "".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m gamemaster.ios_install")
    ap.add_argument("--work-dir", required=True)
    ap.add_argument("--team", required=True)
    ap.add_argument("--device")
    ap.add_argument("--push-romfs", action="store_true")
    ap.add_argument("--nx2apple-repo")
    a = ap.parse_args(argv)
    if a.push_romfs and not a.nx2apple_repo:
        ap.error("--push-romfs needs --nx2apple-repo")
    opts = InstallOptions(Path(a.work_dir), a.team, a.device, a.push_romfs,
                          Path(a.nx2apple_repo) if a.nx2apple_repo else None)
    try:
        run_install(opts, _stream)
    except GameMasterError as e:
        print(f"error: {e}", file=sys.stderr)
        print(f"{ERROR_MARK} {e.code}: {e}", file=sys.stderr, flush=True)   # lets the GUI show its own message
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
