"""`gamemaster setup`: check (and, only when asked, install) everything the three backends need."""
import re
import shlex
import shutil
import subprocess
import sys
import tomllib
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from .backends.base import Step
from .config import Config

# NX2Apple's Brewfile (minus the .NET cask, only needed for its S2Arm engine) plus innoextract for repacks.
# libimobiledevice: afcclient/idevice_id for copying game files to a phone; uv: installs the Pythons below.
BREW_PACKAGES = ("xcodegen", "zstd", "spirv-cross", "glslang", "innoextract", "libimobiledevice", "uv")
NX2APPLE_PIP = ("lz4", "capstone>=5,<6", "fonttools", "zbic", "nsz")      # from NX2Apple's BUILDING.md
HOMEBREW_INSTALLER = ('/bin/bash -c "$(curl -fsSL '
                      'https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"')
XCODE_HINT = ("install the full Xcode (not just the command line tools) from https://developer.apple.com/download/all/ "
              "(NX2Apple's NVN games want Xcode 27.2), then `sudo xcode-select -s /Applications/Xcode.app/Contents/Developer`")


@dataclass
class Result:
    name: str
    ok: bool
    detail: str = ""
    steps: list[Step] = field(default_factory=list)     # what would fix it; empty = needs you
    hint: str = ""
    optional: bool = False                              # only some builds need it; a front end can hide the path

    @property
    def id(self) -> str:
        """A stable slug for front ends: 'Homebrew packages' -> 'homebrew-packages'."""
        return re.sub(r"[^a-z0-9]+", "-", self.name.lower()).strip("-")

    @property
    def fixable(self) -> bool:
        return not self.ok and bool(self.steps)


class RealSystem:
    def which(self, name: str) -> str | None:
        return shutil.which(name) or ("/opt/homebrew/bin/brew" if name == "brew"
                                      and Path("/opt/homebrew/bin/brew").exists() else None)

    def run(self, argv: list[str], cwd: Path | None = None) -> tuple[int, str]:
        try:
            p = subprocess.run(argv, cwd=cwd, capture_output=True, text=True)
        except OSError:
            return 127, ""
        return p.returncode, p.stdout.strip()


def load_backends() -> dict:
    return tomllib.loads((Path(__file__).parent / "backends.toml").read_text())


def _repo_results(cfg: Config, system) -> list[Result]:
    backends = load_backends()
    paths = {"porter": cfg.porter_repo, "nx2apple": cfg.nx2apple_repo, "mng": cfg.mng_repo}
    out = []
    for key, path in paths.items():
        b = backends[key]
        name = f"{b['name']} repo"
        if not path.is_dir():
            # A fresh clone is put on the commit GameMaster was tested against. An existing checkout is never moved.
            out.append(Result(name, False, f"not found at {path}",
                              [Step(["git", "clone", b["url"], str(path)], path.parent),
                               Step(["git", "-C", str(path), "checkout", "--quiet", b["tested"]], path.parent)]))
            continue
        rc, head = system.run(["git", "rev-parse", "HEAD"], cwd=path)
        detail = f"{path} at {head[:7]}" if rc == 0 else str(path)
        if rc == 0 and head != b["tested"]:
            detail += f" (GameMaster was tested against {b['tested'][:7]})"
        out.append(Result(name, True, detail))
    return out


def _python_results(system) -> list[Result]:
    """Pythons come from uv: 3.14 runs GameMaster and NX2Apple, 3.15 only MacNativeGames (Switch 2 -> Mac)."""
    out = []
    for version, optional in (("3.14", False), ("3.15", True)):
        name = f"Python {version}"
        note = " (only needed for Switch 2 -> Mac through MacNativeGames)" if optional else ""
        if not system.which("uv"):
            out.append(Result(name, False, "needs uv first" + note, hint="uv is part of the Homebrew packages above",
                              optional=optional))
            continue
        rc, path = system.run(["uv", "python", "find", version])
        if rc == 0:
            out.append(Result(name, True, path.strip() or "found", optional=optional))
        else:
            out.append(Result(name, False, "not installed" + note,
                              [Step(["uv", "python", "install", version], Path.home())], optional=optional))
    return out


def _engine_result(cfg: Config) -> Result:
    repo = cfg.nx2apple_repo
    venv_python = repo / ".venv/bin/python"
    if (repo / "engine").is_dir() and venv_python.exists():
        return Result("NX2Apple engine", True, "engine/ and .venv present")
    if not repo.is_dir():
        return Result("NX2Apple engine", False, "needs the NX2Apple repo first")
    steps = []
    if not venv_python.exists():
        steps.append(Step([sys.executable, "-m", "venv", ".venv"], repo))
        steps.append(Step([str(venv_python), "-m", "pip", "install", *NX2APPLE_PIP], repo))
    steps.append(Step([str(venv_python), "tools/engine.py", "sync"], repo))
    return Result("NX2Apple engine", False, "engine/ or .venv missing (sync is ~80 MB)", steps)


def collect(cfg: Config, system=None) -> list[Result]:
    system = system or RealSystem()
    results = []

    brew = system.which("brew")
    results.append(Result("Homebrew", bool(brew), brew or "not installed",
                          [] if brew else [Step(["/bin/bash", "-c", HOMEBREW_INSTALLER], Path.home())]))

    rc, dev = system.run(["xcode-select", "-p"])
    full_xcode = rc == 0 and ".app/Contents/Developer" in dev
    results.append(Result("Xcode", full_xcode, dev if rc == 0 else "not selected",
                          hint="" if full_xcode else XCODE_HINT))

    metal = system.run(["xcrun", "-sdk", "macosx", "metal", "--version"])[0] == 0
    results.append(Result("Metal Toolchain", metal, "available" if metal else "missing",
                          [] if metal else [Step(["xcodebuild", "-downloadComponent", "MetalToolchain"], Path.home())]))

    if brew:
        installed = set(system.run(["brew", "list", "--formula"])[1].split())
        missing = [p for p in BREW_PACKAGES if p not in installed]
        results.append(Result("Homebrew packages", not missing,
                              "all present" if not missing else "missing: " + ", ".join(missing),
                              [Step(["brew", "install", *missing], Path.home())] if missing else []))
    else:
        results.append(Result("Homebrew packages", False, "needs Homebrew first"))

    results += _python_results(system)
    results += _repo_results(cfg, system)
    results.append(_engine_result(cfg))
    return results


def install_missing(results: list[Result], *, run_step: Callable[[Step], int | None],
                    confirm: Callable[[str], bool], install: bool) -> None:
    """Run the fix for each missing requirement, one confirmed requirement at a time. No-op unless `install`."""
    if not install:
        return
    for r in results:
        if r.ok or not r.steps:
            continue
        commands = "; ".join(shlex.join(s.argv) for s in r.steps)
        if not confirm(f"{r.name}: run `{commands}`?"):
            continue
        for step in r.steps:
            if run_step(step):
                break
