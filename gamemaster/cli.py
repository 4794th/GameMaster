"""gamemaster detect | build | doctor | setup | clean   (add --json for events a front end can read, see events.py)"""
import argparse
import errno
import os
import shlex
import shutil
import subprocess
import sys
import threading
from pathlib import Path

from . import cleanup, discovery, keys as keyfinder
from .backends.mng import MngBackend
from .backends.nx2apple import InstallRequest, Nx2AppleBackend
from .backends.porter import PorterBackend
from .config import Config, load_config
from .detect import InputKind, console_files, detect
from .errors import GameMasterError
from .events import Sink
from .preflight import Problem, preflight
from .runner import run_steps
from .setup import collect, install_missing
from .targets import Target, allowed_targets, check_target

LOG_DIR = Path.home() / "Library/Logs/GameMaster"


EMULATORS = {"citron", "yuzu", "suyu", "sudachi", "torzu", "eden", "ryujinx", "ryubing", "skyline", "cemu"}
UNPACKED_MARKER = ".gamemaster-unpacked"
PROGRESS_SECONDS = 2.0          # how often an unpack reports how far it has got
UNPACK_GROWTH = 1.8             # an unpacked game is about 1.4 to 1.8 times its repack's size (measured: 1.41, 1.78)


def _backend(kind: InputKind, engine: str, cfg: Config):
    if kind == InputKind.WINDOWS:
        return PorterBackend(cfg)
    if kind in (InputKind.SWITCH1, InputKind.DUMP) or engine == "nx2apple":
        return Nx2AppleBackend(cfg)
    return MngBackend(cfg)


def cmd_detect(args, cfg, **_):
    sink = Sink(args.json)
    kind = detect(Path(args.input))
    sink.text(kind.value)
    sink.event("detect", kind=kind.value, targets=_targets_for(kind))
    return 0


def _targets_for(kind: InputKind) -> dict:
    return {engine: sorted(t.value for t in allowed_targets(kind, engine)) for engine in ("default", "nx2apple")}


def cmd_build(args, cfg, choose=None, **preflight_opts):
    sink = Sink(args.json)
    src = Path(args.input).expanduser()
    kind = detect(src)
    target = Target(args.target)
    check_target(kind, target, args.engine)
    name = args.name or src.stem
    out = Path(args.out).expanduser() if args.out else cfg.default_out
    problems = preflight(kind, target, out / f"{name}.app", cfg, engine=args.engine, **preflight_opts)
    if problems:
        for p in problems:
            sink.error(getattr(p, "code", "error"), str(p))
        return 2
    keys = Path(args.keys).expanduser() if args.keys else None
    if keys is None and kind == InputKind.SWITCH1:
        keys = _keys_from_unpacked_repack(src, cfg)
        if keys:
            sink.text(f"using the keys file found in the repack: {keys}")
    extra = {}
    ios_only = (args.romfs != "bundle" or args.shader_files or args.install or args.push_romfs
                or args.icon or args.fallback_icon)
    if ios_only and target != Target.IOS:
        raise GameMasterError("--romfs, --shader-files, --install, --push-romfs, --icon and --fallback-icon "
                              "only apply to --target ios", "ios_only_option")
    for flag, value in (("--icon", args.icon), ("--fallback-icon", args.fallback_icon)):
        if value:
            path = Path(value).expanduser()
            if not path.is_file():
                raise GameMasterError(f"{flag}: no such image file: {path}", "icon_missing")
            extra[flag[2:].replace("-", "_")] = path
    if args.install and not args.team:
        raise GameMasterError("--install needs --team <Apple team ID> (Xcode > Settings > Accounts shows it)",
                              "missing_team")
    if (args.team or args.device or args.push_romfs) and not args.install:
        raise GameMasterError("--team, --device and --push-romfs need --install", "needs_install")
    if args.install:
        extra["install"] = InstallRequest(team=args.team, device=args.device, push_romfs=args.push_romfs)
    if args.romfs != "bundle":
        extra["romfs"] = args.romfs
    if args.shader_files:
        extra["shader_files"] = True
    backend = _backend(kind, args.engine, cfg)
    work = None
    if isinstance(backend, Nx2AppleBackend):
        # NX2Apple keeps the extracted game, shaders and Xcode output (tens of GB) in a work folder; by default it
        # would sit beside the input (Downloads). Keep it in one place we can list and clean.
        work = Path(args.work_dir).expanduser() if args.work_dir else cleanup.work_dir_for(cfg.work_root, name)
        extra["work_dir"] = work
    elif args.work_dir:
        raise GameMasterError("--work-dir only applies to builds through NX2Apple (Switch games)", "work_dir_unsupported")
    steps = backend.plan(src, target, out, name, keys, **extra)
    if args.dry_run:
        for s in steps:
            sink.text(f"{shlex.join(s.argv)} (in {s.cwd})")
        sink.event("plan", steps=[{"argv": s.argv, "cwd": str(s.cwd)} for s in steps])
        return 0
    out.mkdir(parents=True, exist_ok=True)
    if work is not None and not args.work_dir:
        cleanup.prepare(work)
    code = run_steps(steps, LOG_DIR / f"{name}.log", sink.line)
    if code != 0 and code != 130 and sink.errors == 0:
        sink.error("build_stopped", f"the build stopped (exit code {code}); the log has the details: "
                                    f"{LOG_DIR / (name + '.log')}")
    if code == 0 and work is not None:
        _offer_cleanup(work, cfg, args.cleanup, choose, sink)
    return code


def _keys_from_unpacked_repack(src: Path, cfg: Config) -> Path | None:
    """`extract` leaves <work>/unpacked and <work>/input. Building that input needs keys: use the repack's own file.
    Only for folders GameMaster made itself, so nothing outside its work root is ever searched."""
    if src.name != "input" or not cleanup.is_ours(src.parent, cfg.work_root):
        return None
    return keyfinder.find_keys(src.parent / "unpacked")


def _repack_bytes(folder: Path) -> int:
    return sum(p.stat().st_size for p in folder.iterdir() if p.is_file())


def _watch_unpack(dest: Path, expected: int, sink: Sink, stop: threading.Event) -> None:
    """While the porter unpacks, report how much of the expected size is on disk (an estimate, never 100 until done)."""
    last = -1
    while not stop.wait(PROGRESS_SECONDS):
        try:
            size = cleanup.folder_size(dest)
        except OSError:
            continue
        percent = min(99, int(100 * size / max(expected, 1)))
        if percent != last:
            last = percent
            sink.event("stage", index=1, total=1, name="Unpacking", percent=percent, done=False)


def _link_tree(source: Path, dest: Path) -> None:
    """Mirror `source` into `dest` with hard links: the same files under a second name, no extra disk. A copy of tens
    of GB is never made silently; a folder on another disk is refused instead."""
    for root, dirs, files in os.walk(source):
        dirs[:] = [d for d in dirs if not os.path.islink(os.path.join(root, d))]
        target = dest / Path(root).relative_to(source)
        target.mkdir(parents=True, exist_ok=True)
        for name in files:
            file = Path(root, name)
            if file.is_symlink():
                continue
            try:
                os.link(file, target / name)
            except OSError as e:
                if e.errno == errno.EXDEV:
                    raise GameMasterError(f"{source} is on a different disk than GameMaster's work folder, so it cannot "
                                          "be linked. Copy it to the same disk first", "reuse_cross_volume") from e
                raise GameMasterError(f"could not link {file}: {e.strerror}", "reuse_link_failed") from e


def cmd_earlier_unpacks(args, cfg, **_):
    sink = Sink(args.json)
    found = discovery.earlier_unpacks()
    for f in found:
        sink.text(f"{f['bytes'] / 1e9:8.1f} GB  {f['kind']:8}  {f['path']}")
    if not found:
        sink.text("no earlier unpacks found")
    sink.event("earlier_unpacks", folders=found)
    return 0


def _link_or_copy(src: Path, dst: Path) -> None:
    """A second name for the same file (no extra disk); a copy only when linking is impossible."""
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def cmd_extract(args, cfg, **preflight_opts):
    """Unpack a repack into GameMaster's work folder and say what is inside, so the user can pick what to build."""
    sink = Sink(args.json)
    src = Path(args.input).expanduser()
    if detect(src) != InputKind.REPACK:
        raise GameMasterError(f"{src} is not a repack (a folder with setup.exe and FreeArc .bin archives)", "not_a_repack")
    name = args.name or cleanup.friendly_name(src.name)
    work = cleanup.work_dir_for(cfg.work_root, name)
    dest = cleanup.unpacked_dir(work)
    reuse = Path(args.reuse).expanduser() if args.reuse else None
    if reuse is not None:
        if not reuse.is_dir():
            raise GameMasterError(f"{reuse} is not a folder", "reuse_missing")
        if detect(reuse) not in (InputKind.SWITCH1, InputKind.SWITCH2, InputKind.DUMP, InputKind.WINDOWS):
            raise GameMasterError(f"{reuse} holds no Switch game file or Windows game GameMaster can build", "reuse_unknown")
    problems = preflight(InputKind.REPACK, Target.MAC, work, cfg, **preflight_opts)
    free_bytes = preflight_opts.get("free_bytes")
    need = int(_repack_bytes(src) * 1.6) + 5 * (1 << 30)        # a game unpacks to about 1.5 times its repack
    if reuse is not None:
        # Linking an earlier unpack needs no porter and no space: only the iCloud check still applies.
        problems = [p for p in problems if getattr(p, "code", "") == "icloud_output"]
    elif free_bytes and free_bytes(work) < need and not any(getattr(p, "code", "") == "low_disk" for p in problems):
        problems.append(Problem(f"free space below {need // (1 << 30)} GB where the unpacked game will be written",
                                "low_disk"))
    if problems:
        for p in problems:
            sink.error(getattr(p, "code", "error"), str(p))
        return 2
    steps = [] if reuse is not None else PorterBackend(cfg).extract_plan(src, dest)
    if args.dry_run:
        if reuse is not None:
            sink.text(f"would reuse the earlier unpack in {reuse} (linked, not copied)")
        for s in steps:
            sink.text(f"{shlex.join(s.argv)} (in {s.cwd})")
        sink.event("plan", steps=[{"argv": s.argv, "cwd": str(s.cwd)} for s in steps])
        return 0
    cleanup.prepare(work)
    marker = dest / UNPACKED_MARKER
    if marker.exists():
        sink.text(f"already unpacked in {dest}")
    elif reuse is not None:
        shutil.rmtree(dest, ignore_errors=True)
        sink.text(f"reusing the earlier unpack in {reuse}")
        try:
            _link_tree(reuse, dest)
        except GameMasterError:
            shutil.rmtree(dest, ignore_errors=True)         # never leave a half-linked folder behind
            raise
        marker.write_text("linked from an earlier unpack by GameMaster\n")
    else:
        if dest.exists():
            shutil.rmtree(dest)             # a half-finished earlier attempt, inside our own marked work folder
        cleanup.forget_porter_state(work)   # its notes would say "already extracted" about files that are gone
        dest.mkdir(parents=True)
        stop = threading.Event()
        watcher = threading.Thread(target=_watch_unpack, daemon=True,
                                   args=(dest, int(_repack_bytes(src) * UNPACK_GROWTH), sink, stop))
        watcher.start()
        try:
            code = run_steps(steps, LOG_DIR / f"{name}.log", sink.line)
        finally:
            stop.set()
            watcher.join(timeout=5)
        if code != 0:
            if sink.errors == 0:
                sink.error("unpack_failed", f"the unpack stopped (exit code {code}); the log has the details: "
                           f"{LOG_DIR / (name + '.log')}")
            return code
        sink.event("stage", index=1, total=1, name="Unpacking", percent=100, done=True)
        marker.write_text("unpacked by GameMaster\n")
    kind = detect(dest)
    if kind in (InputKind.UNKNOWN, InputKind.REPACK):
        raise GameMasterError("the repack unpacked, but there is no Switch game file (.nsp .xci .nup) or Windows game "
                              "in it that GameMaster can build", "unpacked_unknown")
    files = console_files(dest)
    build_input = dest
    if files:
        # NX2Apple wants a folder of only the game: link the game file(s) into one, leaving the emulator behind.
        build_input = work / "input"
        shutil.rmtree(build_input, ignore_errors=True)
        build_input.mkdir()
        for f in files:
            _link_or_copy(f, build_input / f.name)
    emulator = any(p.suffix.lower() == ".exe" and p.stem.lower() in EMULATORS
                   for p in dest.iterdir() if p.is_file())
    names = [f.name for f in files]
    keys_file = keyfinder.find_keys(dest) if kind in (InputKind.SWITCH1,) else None
    label = {"switch1": "a Nintendo Switch game", "switch2": "a Nintendo Switch 2 game",
             "dump": "a Nintendo Switch game, already extracted into folders",
             "windows": "a Windows game"}[kind.value]
    sink.text(f"unpacked: {label}" + (f" ({', '.join(names)})" if names else ""))
    if emulator:
        sink.text("it also contains an emulator (ignored): GameMaster builds the game itself, not the emulator")
    if keys_file:
        sink.text(f"found a keys file in the repack: {keys_file}")
    sink.event("unpacked", folder=str(dest), kind=kind.value, input=str(build_input), files=names,
               emulator=emulator, targets=_targets_for(kind), keys=str(keys_file) if keys_file else None)
    return 0


def _ask_cleanup(work: Path, total: int, cheap: int) -> str:
    gb = lambda n: f"{n / 1e9:.1f} GB"   # noqa: E731
    print(f"\nThe build left {gb(total)} of work files in {work}")
    print("  [k] keep everything: a rebuild takes minutes (default)")
    print(f"  [c] clean the Xcode build output ({gb(cheap)}), keep the extracted game and shaders")
    print("  [a] delete everything: the next build starts from scratch (extraction and shaders again)")
    try:
        answer = input("Choice [K/c/a]: ").strip().lower()
    except EOFError:
        answer = ""
    return {"c": "cheap", "a": "all"}.get(answer, "keep")


def _offer_cleanup(work: Path, cfg: Config, mode: str, choose=None, sink: Sink | None = None) -> None:
    """After a successful build: keep the work folder or clean it. Only folders GameMaster made are touched."""
    sink = sink or Sink(False)
    if not cleanup.is_ours(work, cfg.work_root):
        return
    if mode == "ask":
        if sink.json_mode or (choose is None and not sys.stdin.isatty()):
            mode = "keep"                       # nobody to ask (a script, or a front end that passes --cleanup)
        else:
            mode = (choose or _ask_cleanup)(work, cleanup.folder_size(work), cleanup.cheap_size(work))
    freed = 0
    if mode in cleanup.LEVELS:
        freed = cleanup.clean(work, cfg.work_root, mode)
        sink.text(f"cleaned: freed {freed / 1e9:.1f} GB")
    else:
        mode = "keep"
        sink.text(f"kept the work files in {work} (`gamemaster clean` removes them later)")
    sink.event("cleanup", choice=mode, freed_bytes=freed)


def cmd_clean(args, cfg, **_):
    sink = Sink(args.json)
    root = cfg.work_root
    if not args.name and not args.all:
        rows = cleanup.listing(root)
        for path, size in rows:
            sink.text(f"{size / 1e9:8.2f} GB  {path}")
        sink.text(f"{sum(s for _, s in rows) / 1e9:8.2f} GB  total, {len(rows)} work folder(s) in {root}" if rows
                  else f"no GameMaster work folders in {root}")
        sink.event("work_folders", root=str(root), total_bytes=sum(s for _, s in rows),
                   folders=[{"name": p.name, "path": str(p), "bytes": s} for p, s in rows])
        return 0
    if args.all:
        targets = [p for p, _ in cleanup.listing(root)]
    else:
        path = cleanup.work_dir_for(root, args.name)
        if not cleanup.is_ours(path, root):
            raise GameMasterError(f"no GameMaster work folder for {args.name!r} in {root}", "unknown_work_folder")
        targets = [path]
    freed = sum(cleanup.clean(p, root, args.level, dry_run=args.dry_run) for p in targets)
    sink.text(f"{'would free' if args.dry_run else 'freed'} {freed / 1e9:.1f} GB in {len(targets)} folder(s)")
    sink.event("cleaned", freed_bytes=freed, folders=len(targets), dry_run=bool(args.dry_run))
    return 0


def cmd_doctor(args, cfg, **preflight_opts):
    sink = Sink(args.json)
    problems = []
    for kind, engine in ((InputKind.WINDOWS, "default"), (InputKind.SWITCH1, "default"),
                         (InputKind.SWITCH2, "default")):
        problems += preflight(kind, Target.MAC, cfg.default_out / "doctor.app", cfg,
                              engine=engine, **preflight_opts)
    if cfg.default_out.is_dir():
        for stale in stale_staging_in(cfg.default_out):
            problems.append(Problem(f"leftover staging folder {stale} from a failed build; remove it yourself",
                                    "stale_staging"))
    problems = list(dict.fromkeys(problems))
    for p in problems:
        sink.text(str(p))
    if not problems:
        sink.text("all good")
    sink.event("doctor", problems=[{"code": getattr(p, "code", "error"), "message": str(p)} for p in problems])
    return 1 if problems else 0


def cmd_setup(args, cfg, *, system=None, run_step=None, confirm=None, **_):
    sink = Sink(args.json)
    results = collect(cfg, system)
    def default_run(step):
        Path(step.cwd).mkdir(parents=True, exist_ok=True)       # e.g. the backends folder before the first clone
        return subprocess.run(step.argv, cwd=step.cwd).returncode
    run = run_step or default_run
    if args.fix:
        match = next((r for r in results if r.id == args.fix), None)
        if match is None:
            raise GameMasterError(f"no requirement called {args.fix!r}", "unknown_requirement")
        if match.ok:
            sink.text(f"{match.name}: already fine")
            return 0
        if not match.steps:
            raise GameMasterError(f"{match.name} needs you: {match.hint or match.detail}", "needs_user")
        for step in match.steps:
            rc = run(step)
            if rc:
                return rc if isinstance(rc, int) else 1
        return 0
    if args.json and args.install:
        raise GameMasterError("--install asks questions; with --json use --fix <id> for one requirement at a time",
                              "interactive_in_json")
    for r in results:
        sink.text(f"[{'ok' if r.ok else 'missing'}] {r.name}: {r.detail}")
        if r.hint:
            sink.text(f"        {r.hint}")
        sink.event("requirement", id=r.id, name=r.name, ok=r.ok, detail=r.detail, hint=r.hint, fixable=r.fixable,
                   optional=r.optional)
    ask = confirm or (lambda q: args.yes or input(f"{q} [y/N] ").strip().lower() == "y")
    install_missing(results, run_step=run, confirm=ask, install=args.install)
    if args.install:
        results = collect(cfg, system)
        sink.text("after install: " + ("all requirements met" if all(r.ok for r in results)
                                       else ", ".join(r.name for r in results if not r.ok) + " still missing"))
    return 0 if all(r.ok for r in results) else 1


def cmd_devices(args, cfg, run=None, **_):
    sink = Sink(args.json)
    found = discovery.devices(run or discovery.default_run)
    for d in found:
        sink.text(f"{d['udid']}  {d['name']} ({d['model']}, iOS {d['os']})"
                  f"{'' if d['connected'] else '  [not connected]'}{'' if d['paired'] else '  [not paired]'}")
    if not found:
        sink.text("no iPhone found: plug it in, unlock it and tap Trust")
    sink.event("devices", devices=found)
    return 0


def cmd_teams(args, cfg, run=None, **_):
    sink = Sink(args.json)
    found = discovery.teams(run or discovery.default_run)
    for t in found:
        sink.text(f"{t['id']}  {t['name']}")
    if not found:
        sink.text("no Apple team found: add your Apple ID in Xcode > Settings > Accounts and build once")
    sink.event("teams", teams=found)
    return 0


def cmd_disk(args, cfg, **_):
    sink = Sink(args.json)
    path = Path(args.out).expanduser() if args.out else cfg.default_out
    info = discovery.disk(path)
    work_bytes = sum(size for _, size in cleanup.listing(cfg.work_root))
    sink.text(f"{info['free_bytes'] / 1e9:.0f} GB free of {info['total_bytes'] / 1e9:.0f} GB where {path} is; "
              f"GameMaster work files: {work_bytes / 1e9:.1f} GB")
    sink.event("disk", **info, work_root=str(cfg.work_root), work_bytes=work_bytes)
    return 0


def stale_staging_in(folder: Path) -> list[Path]:
    return sorted(p for p in folder.iterdir() if p.is_dir() and p.name.endswith(".app.ready"))


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="gamemaster")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def json_flag(p):
        p.add_argument("--json", action="store_true",
                       help="print one JSON event per line (for the GUI and scripts) instead of text")

    d = sub.add_parser("detect")
    d.add_argument("input")
    json_flag(d)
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
    b.add_argument("--work-dir", help="ios via NX2Apple: the build folder (default: one folder per game under "
                                      "~/Library/Caches/GameMaster/work); pass an existing <title ID>_build to "
                                      "reuse its extracted files. A folder you name is never cleaned")
    b.add_argument("--cleanup", choices=["ask", "keep", "cheap", "all"], default="ask",
                   help="after a successful build: ask (default; keeps when there is no terminal or with --json), "
                        "keep the work files, cheap = remove the Xcode build output only, all = remove everything")
    b.add_argument("--dry-run", action="store_true")
    json_flag(b)
    c = sub.add_parser("clean", help="list, or remove, the work folders GameMaster made (never anything else)")
    c.add_argument("--name", help="the game's name, as given to build --name")
    c.add_argument("--all", action="store_true", help="every GameMaster work folder")
    c.add_argument("--level", choices=["cheap", "all"], default="all",
                   help="cheap = Xcode build output only; all = the whole folder (default)")
    c.add_argument("--dry-run", action="store_true", help="only say how much would be freed")
    json_flag(c)
    x = sub.add_parser("extract", help="unpack a repack, then say what is inside (build that next)")
    x.add_argument("input", help="the repack folder (setup.exe plus FreeArc .bin files)")
    x.add_argument("--name", help="the game's name (default: the folder's name); names its work folder")
    x.add_argument("--reuse", metavar="FOLDER",
                   help="use an earlier unpack of this game (linked, not copied) instead of unpacking again")
    x.add_argument("--dry-run", action="store_true")
    json_flag(x)
    json_flag(sub.add_parser("earlier-unpacks", help="games already unpacked on this Mac (reusable with extract --reuse)"))
    doc = sub.add_parser("doctor")
    json_flag(doc)
    json_flag(sub.add_parser("devices", help="connected iPhones and iPads"))
    json_flag(sub.add_parser("teams", help="Apple team ids you can sign with"))
    k = sub.add_parser("disk", help="free disk space and GameMaster's work files")
    k.add_argument("--out", help="the folder the app will be written to (default: the configured output folder)")
    json_flag(k)
    s = sub.add_parser("setup", help="check (and with --install, install) what the backends need")
    s.add_argument("--install", action="store_true", help="run the fixes, asking before each one")
    s.add_argument("--yes", action="store_true", help="with --install: do not ask")
    s.add_argument("--fix", metavar="ID", help="run the fix for one requirement (its id from --json), no questions")
    json_flag(s)
    return ap


def main(argv: list[str] | None = None, *, cfg: Config | None = None, **preflight_opts) -> int:
    args = build_parser().parse_args(argv)
    cfg = cfg or load_config()
    handler = {"detect": cmd_detect, "build": cmd_build, "doctor": cmd_doctor, "setup": cmd_setup,
               "clean": cmd_clean, "devices": cmd_devices, "teams": cmd_teams, "disk": cmd_disk,
               "extract": cmd_extract, "earlier-unpacks": cmd_earlier_unpacks}[args.cmd]
    sink = Sink(args.json)
    try:
        code = handler(args, cfg, **preflight_opts)
    except GameMasterError as e:
        sink.error(e.code, str(e))
        code = 2
    sink.event("done", code=code)       # always the last event; the exit code
    return code


if __name__ == "__main__":
    sys.exit(main())
