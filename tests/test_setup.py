from pathlib import Path

from gamemaster.backends.base import Step
from gamemaster.config import Config
from gamemaster.setup import BREW_PACKAGES, Result, collect, install_missing, load_backends


def make_cfg(tmp_path):
    return Config(tmp_path / "porter", tmp_path / "nx2apple", tmp_path / "mng", "python3.15",
                  tmp_path / "Applications")


class FakeSystem:
    """Stands in for the machine: which programs exist and what commands print."""
    def __init__(self, brew=True, xcode="/Applications/Xcode.app/Contents/Developer", metal=True,
                 installed=BREW_PACKAGES, head="deadbeef", uv=True, pythons=("3.14", "3.15")):
        self.brew, self.xcode, self.metal, self.installed, self.head = brew, xcode, metal, installed, head
        self.uv, self.pythons = uv, pythons

    def which(self, name):
        if name == "uv":
            return "/opt/homebrew/bin/uv" if self.uv else None
        return "/opt/homebrew/bin/brew" if name == "brew" and self.brew else None

    def run(self, argv, cwd=None):
        if argv[:3] == ["uv", "python", "find"]:
            return (0, f"/py/{argv[3]}/bin/python") if argv[3] in self.pythons else (1, "")
        if argv[:2] == ["xcode-select", "-p"]:
            return 0, self.xcode
        if argv[:1] == ["xcrun"]:
            return (0 if self.metal else 1), ""
        if argv[:3] == ["brew", "list", "--formula"]:
            return 0, "\n".join(self.installed)
        if argv[:2] == ["git", "rev-parse"]:
            return 0, self.head
        return 1, ""


def by_name(results, name):
    return next(r for r in results if r.name == name)


def test_backends_file_names_three_repos_with_pinned_commits():
    backends = load_backends()
    assert set(backends) == {"porter", "nx2apple", "mng"}
    assert all(len(b["tested"]) == 40 and b["url"].startswith("https://github.com/") for b in backends.values())


def test_everything_present_is_ok(tmp_path):
    cfg = make_cfg(tmp_path)
    for repo in (cfg.porter_repo, cfg.nx2apple_repo, cfg.mng_repo):
        repo.mkdir()
    (cfg.nx2apple_repo / "engine").mkdir()
    (cfg.nx2apple_repo / ".venv/bin").mkdir(parents=True)
    (cfg.nx2apple_repo / ".venv/bin/python").write_text("")
    results = collect(cfg, FakeSystem())
    assert [r.name for r in results if not r.ok] == []


def test_missing_homebrew_offers_the_official_installer_and_does_not_run_it(tmp_path):
    result = by_name(collect(make_cfg(tmp_path), FakeSystem(brew=False)), "Homebrew")
    assert not result.ok
    assert "raw.githubusercontent.com/Homebrew/install" in " ".join(result.steps[0].argv)


def test_command_line_tools_only_is_not_full_xcode_and_cannot_be_auto_installed(tmp_path):
    result = by_name(collect(make_cfg(tmp_path), FakeSystem(xcode="/Library/Developer/CommandLineTools")), "Xcode")
    assert not result.ok
    assert result.steps == []
    assert "developer.apple.com" in result.hint


def test_missing_metal_toolchain_has_download_step(tmp_path):
    result = by_name(collect(make_cfg(tmp_path), FakeSystem(metal=False)), "Metal Toolchain")
    assert not result.ok
    assert result.steps[0].argv == ["xcodebuild", "-downloadComponent", "MetalToolchain"]


def test_missing_brew_packages_are_installed_in_one_step(tmp_path):
    result = by_name(collect(make_cfg(tmp_path), FakeSystem(installed=("zstd",))), "Homebrew packages")
    assert not result.ok
    assert result.steps[0].argv == ["brew", "install", *[p for p in BREW_PACKAGES if p != "zstd"]]


def test_missing_backend_repo_gets_a_clone_step(tmp_path):
    cfg = make_cfg(tmp_path)
    result = by_name(collect(cfg, FakeSystem()), "NX2Apple repo")
    assert not result.ok
    assert result.steps[0].argv == ["git", "clone", "https://github.com/LNPANDY/NX2Apple.git", str(cfg.nx2apple_repo)]
    tested = load_backends()["nx2apple"]["tested"]
    assert result.steps[1].argv == ["git", "-C", str(cfg.nx2apple_repo), "checkout", "--quiet", tested]
    assert len(result.steps) == 2


def test_an_existing_repo_is_never_moved_to_the_pinned_commit(tmp_path):
    cfg = make_cfg(tmp_path)
    cfg.mng_repo.mkdir()
    result = by_name(collect(cfg, FakeSystem(head="0" * 40)), "MacNativeGames repo")
    assert result.steps == []


def test_brew_list_has_what_the_phone_and_python_steps_need():
    assert "libimobiledevice" in BREW_PACKAGES and "uv" in BREW_PACKAGES


def test_python_314_present_is_ok(tmp_path):
    assert by_name(collect(make_cfg(tmp_path), FakeSystem()), "Python 3.14").ok


def test_missing_python_314_is_installed_through_uv(tmp_path):
    result = by_name(collect(make_cfg(tmp_path), FakeSystem(pythons=("3.15",))), "Python 3.14")
    assert not result.ok and result.fixable
    assert result.steps[0].argv == ["uv", "python", "install", "3.14"]
    assert result.id == "python-3-14" and not result.optional


def test_python_without_uv_needs_uv_first(tmp_path):
    result = by_name(collect(make_cfg(tmp_path), FakeSystem(uv=False, pythons=())), "Python 3.14")
    assert not result.ok and result.steps == [] and "uv" in result.hint


def test_python_315_is_optional_and_only_for_macnativegames(tmp_path):
    result = by_name(collect(make_cfg(tmp_path), FakeSystem(pythons=("3.14",))), "Python 3.15")
    assert not result.ok and result.optional
    assert "MacNativeGames" in result.detail
    assert result.steps[0].argv == ["uv", "python", "install", "3.15"]


def test_repo_at_a_different_commit_is_ok_but_says_so(tmp_path):
    cfg = make_cfg(tmp_path)
    cfg.mng_repo.mkdir()
    result = by_name(collect(cfg, FakeSystem(head="0" * 40)), "MacNativeGames repo")
    assert result.ok
    assert "tested against" in result.detail


def test_nx2apple_without_engine_gets_venv_and_sync_steps(tmp_path):
    cfg = make_cfg(tmp_path)
    cfg.nx2apple_repo.mkdir()
    result = by_name(collect(cfg, FakeSystem()), "NX2Apple engine")
    assert not result.ok
    assert result.steps[-1].argv[-2:] == ["tools/engine.py", "sync"]
    assert all(s.cwd == cfg.nx2apple_repo for s in result.steps)


def test_nothing_runs_without_install_flag_or_with_a_no(tmp_path):
    ran = []
    results = [Result("Metal Toolchain", False, "missing", [Step(["echo", "x"], Path.cwd())])]
    install_missing(results, run_step=ran.append, confirm=lambda q: True, install=False)
    install_missing(results, run_step=ran.append, confirm=lambda q: False, install=True)
    assert ran == []


def test_install_runs_confirmed_steps_and_skips_ok_ones(tmp_path):
    ran = []
    step = Step(["echo", "x"], Path.cwd())
    results = [Result("A", True, "", [step]), Result("B", False, "missing", [step]), Result("C", False, "", [])]
    install_missing(results, run_step=ran.append, confirm=lambda q: True, install=True)
    assert ran == [step]
