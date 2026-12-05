"""gamemaster detect | build | doctor"""
import argparse
import shlex
import subprocess
import sys
from pathlib import Path

from .backends.mng import MngBackend
from .backends.nx2apple import InstallRequest, Nx2AppleBackend
from .backends.porter import PorterBackend
from .config import Config, load_config
from .detect import InputKind, detect
from .errors import GameMasterError
from .preflight import preflight
from .runner import run_steps
from .setup import collect, install_missing
from .targets import Target, check_target

LOG_DIR = Path.home() / "Library/Logs/GameMaster"


def _backend(kind: InputKind, engine: str, cfg: Config):
    if kind == InputKind.REPACK:
        return PorterBackend(cfg)
    if kind == InputKind.SWITCH1 or engine == "nx2apple":
        return Nx2AppleBackend(cfg)
    return MngBackend(cfg)


def cmd_detect(args, cfg, **_):
    print(detect(Path(args.input)).value)
    return 0


def cmd_build(args, cfg, **preflight_opts):
    src = Path(args.input).expanduser()
    kind = detect(src)
    target = Target(args.target)
    check_target(kind, target, args.engine)
    name = args.name or src.stem
    out = Path(args.out).expanduser() if args.out else cfg.default_out
    problems = preflight(kind, target, out / f"{name}.app", cfg, engine=args.engine, **preflight_opts)
    if problems:
        for p in problems:
            print(f"error: {p}", file=sys.stderr)
        return 2
    keys = Path(args.keys).expanduser() if args.keys else None
    extra = {}
    ios_only = (args.romfs != "bundle" or args.shader_files or args.install or args.push_romfs
                or args.icon or args.fallback_icon)
    if ios_only and target != Target.IOS:
        print("error: --romfs, --shader-files, --install, --push-romfs, --icon and --fallback-icon "
              "only apply to --target ios", file=sys.stderr)
        return 2
    for flag, value in (("--icon", args.icon), ("--fallback-icon", args.fallback_icon)):
        if value:
            path = Path(value).expanduser()
            if not path.is_file():
                print(f"error: {flag}: no such image file: {path}", file=sys.stderr)
                return 2
            extra[flag[2:].replace("-", "_")] = path
    if args.install and not args.team:
        print("error: --install needs --team <Apple team ID> (Xcode > Settings > Accounts shows it)",
              file=sys.stderr)
        return 2
    if (args.team or args.device or args.push_romfs) and not args.install:
        print("error: --team, --device and --push-romfs need --install", file=sys.stderr)
        return 2
    if args.install:
        extra["install"] = InstallRequest(team=args.team, device=args.device, push_romfs=args.push_romfs,
                                          work_dir=Path(args.work_dir).expanduser() if args.work_dir else None)
    if args.romfs != "bundle":
        extra["romfs"] = args.romfs
    if args.shader_files:
        extra["shader_files"] = True
    steps = _backend(kind, args.engine, cfg).plan(src, target, out, name, keys, **extra)
    if args.dry_run:
        for s in steps:
            print(shlex.join(s.argv), f"(in {s.cwd})")
        return 0
    out.mkdir(parents=True, exist_ok=True)
    return run_steps(steps, LOG_DIR / f"{name}.log", print)


def cmd_doctor(args, cfg, **preflight_opts):
    problems = []
    for kind, engine in ((InputKind.REPACK, "default"), (InputKind.SWITCH1, "default"),
                         (InputKind.SWITCH2, "default")):
        problems += preflight(kind, Target.MAC, cfg.default_out / "doctor.app", cfg,
                              engine=engine, **preflight_opts)
    if cfg.default_out.is_dir():
        for stale in stale_staging_in(cfg.default_out):
            problems.append(f"leftover staging folder {stale} from a failed build; remove it yourself")
    problems = list(dict.fromkeys(problems))
    for p in problems:
        print(p)
    if not problems:
        print("all good")
    return 1 if problems else 0


def cmd_setup(args, cfg, *, system=None, run_step=None, confirm=None):
    results = collect(cfg, system)
    for r in results:
        print(f"[{'ok' if r.ok else 'missing'}] {r.name}: {r.detail}")
        if r.hint:
            print(f"        {r.hint}")
    ask = confirm or (lambda q: args.yes or input(f"{q} [y/N] ").strip().lower() == "y")
    run = run_step or (lambda step: subprocess.run(step.argv, cwd=step.cwd).returncode)
    install_missing(results, run_step=run, confirm=ask, install=args.install)
    if args.install:
        results = collect(cfg, system)
        print("after install: " + ("all requirements met" if all(r.ok for r in results)
                                    else ", ".join(r.name for r in results if not r.ok) + " still missing"))
    return 0 if all(r.ok for r in results) else 1


def stale_staging_in(folder: Path) -> list[Path]:
    return sorted(p for p in folder.iterdir() if p.is_dir() and p.name.endswith(".app.ready"))


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="gamemaster")
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("detect")
    d.add_argument("input")
    b = sub.add_parser("build")
    b.add_argument("input")
    b.add_argument("--target", required=True, choices=["mac", "ios"])
    b.add_argument("--name")
    b.add_argument("--out")
    b.add_argument("--keys")
    b.add_argument("--engine", choices=["default", "mng", "nx2apple"], default="default")
    b.add_argument("--romfs", choices=["bundle", "separate"], default="bundle",
                   help="ios: 'separate' keeps the game files out of the IPA (small install; copy them "
                        "to the phone once with the push_romfs.sh command the build prints)")
    b.add_argument("--shader-files", action="store_true",
                   help="ios: ship the shader library as many small files instead of one multi-GB "
                        "file (for installers that fail on a huge file)")
    b.add_argument("--icon", help="ios: the app's home-screen icon, a JPEG or PNG of any size (wins over the game's own)")
    b.add_argument("--fallback-icon", help="ios: the icon to use only when the game carries none "
                                           "(a Switch 2 .nup or a dump often does not)")
    b.add_argument("--install", action="store_true",
                   help="ios: build with Xcode under your own team and install on the connected phone "
                        "(no IPA; keeps the Increased Memory Limit entitlement a re-signed IPA loses)")
    b.add_argument("--team", help="with --install: your Apple team ID (Xcode > Settings > Accounts)")
    b.add_argument("--device", help="with --install: the phone's UDID (default: the one connected)")
    b.add_argument("--push-romfs", action="store_true",
                   help="with --install: also copy the game files to the phone (needed once per game version)")
    b.add_argument("--work-dir", help="with --install: build folder (default ~/Library/Caches/GameMaster/...); "
                                      "pass an existing <title ID>_build to reuse its extracted files")
    b.add_argument("--dry-run", action="store_true")
    sub.add_parser("doctor")
    s = sub.add_parser("setup", help="check (and with --install, install) what the backends need")
    s.add_argument("--install", action="store_true", help="run the fixes, asking before each one")
    s.add_argument("--yes", action="store_true", help="with --install: do not ask")
    return ap


def main(argv: list[str] | None = None, *, cfg: Config | None = None, **preflight_opts) -> int:
    args = build_parser().parse_args(argv)
    cfg = cfg or load_config()
    handler = {"detect": cmd_detect, "build": cmd_build, "doctor": cmd_doctor, "setup": cmd_setup}[args.cmd]
    try:
        return handler(args, cfg, **preflight_opts)
    except GameMasterError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
