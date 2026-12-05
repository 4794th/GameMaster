"""gamemaster detect | build | doctor"""
import argparse
import shlex
import subprocess
import sys
from pathlib import Path

from .backends.mng import MngBackend
from .backends.nx2apple import Nx2AppleBackend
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
    steps = _backend(kind, args.engine, cfg).plan(src, target, out, name, keys)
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
