# GameMaster Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One CLI (then a SwiftUI window) that takes a repack or console dump, detects what it is, and drives the right existing tool to build a Mac or iPhone/iPad app.

**Architecture:** A small Python package. `detect` classifies the input, `targets` says which outputs are valid, `preflight` checks the machine, and three backend classes turn (input, target, out) into an argv list that `runner` executes with logging. Backends only build commands; they never copy code from the other repos.

**Tech Stack:** Python 3.14 (venv `~/venvs/gamemaster`), stdlib only plus `pytest`; `tomllib` for config; SwiftUI for phase 2.

**Spec:** `docs/superpowers/specs/2026-12-05-gamemaster-design.md`

## Global Constraints

- Python 3.14; package name `gamemaster`; venv lives at `~/venvs/gamemaster`, outside the repo.
- Backends are called as subprocesses; no code is copied from mac-game-porter, NX2Apple or MacNativeGames.
- Repack -> Mac only. Switch 1 -> Mac or iPhone/iPad. Switch 2 `.nup` -> Mac (MacNativeGames default, NX2Apple via `--engine`).
- Default output folder `~/Applications`; never default to Desktop/Documents/iCloud.
- Config file `~/.config/gamemaster.toml` holds repo paths; logs go to `~/Library/Logs/GameMaster/<game>.log`.
- Never delete or overwrite anything unasked; stale `*.app.ready` folders are reported only.
- Min free space: 8 GB for repack; Switch builds warn below 40 GB.
- Commands are argv lists, never shell strings (paths contain spaces).

## Review Focus

1. Input or output path with spaces (`Ocarina of Time.app`): the argv must carry it as one element.
2. Output under iCloud (`~/Desktop`, `~/Documents`, `~/Library/Mobile Documents`): refused with the reason (`FinderInfo` breaks `codesign --strict`).
3. `--target ios` on a repack: clear error before any work starts.
4. A folder holding both repack archives and `.nsp` files, or an empty/missing path: `unknown` / error, never a guess.
5. A leftover `<out>.app.ready` staging folder: reported by `doctor`/preflight, not deleted.
6. Ctrl-C during a build: the child process group is terminated.
7. Switch 1 input without `--keys`: error naming the missing flag.

---

### Task 1: Scaffold and config

**Files:**
- Create: `pyproject.toml`, `gamemaster/__init__.py`, `gamemaster/config.py`, `tests/test_config.py`, `.gitignore`
- Run once: `git init` in `~/Git/GameMaster`

**Interfaces:**
- Produces: `@dataclass Config(porter_repo: Path, nx2apple_repo: Path, mng_repo: Path, mng_python: str, default_out: Path)`; `load_config(path: Path | None = None) -> Config`.

- [ ] **Step 1:** `git init`; create venv `python3.14 -m venv ~/venvs/gamemaster`; `pip install pytest`; `pyproject.toml` declares package `gamemaster`, `requires-python = ">=3.14"`, console script `gamemaster = gamemaster.cli:main`.
- [ ] **Step 2: Write failing tests** in `tests/test_config.py`: `test_defaults_when_no_file` (defaults: `~/Git/mac-game-porter/mac-game-porter`, `~/Git/NX2Apple`, `~/Git/MacNativeGames`, `mng_python == "python3.15"`, `default_out == ~/Applications`); `test_toml_overrides(tmp_path)` writes `mng_python = "python3.14"` and expects it.
- [ ] **Step 3:** Run `pytest tests/test_config.py -v`; expect FAIL (module missing).
- [ ] **Step 4:** Implement `load_config` with `tomllib`; `~` expanded.
- [ ] **Step 5:** Run tests; expect PASS. Commit `feat: scaffold and config`.

### Task 2: Input detection

**Files:** Create `gamemaster/detect.py`, `tests/test_detect.py`

**Interfaces:**
- Produces: `class InputKind(Enum): REPACK, SWITCH1, SWITCH2, UNKNOWN`; `detect(path: Path) -> InputKind`.

Rules: REPACK = folder containing a `*.bin` whose last 4096 bytes contain `b'ArC\x01'` (same rule as mac-game-porter's `is_freearc`). SWITCH1 = `.nsp`/`.xci` file, or folder containing one. SWITCH2 = `.nup` file, or folder containing one. A folder matching more than one kind, or none, or a missing path = UNKNOWN.

- [ ] **Step 1: Write failing tests** with `tmp_path` fixtures: `test_freearc_folder_is_repack`, `test_nsp_file_is_switch1`, `test_folder_with_xci_is_switch1`, `test_nup_is_switch2`, `test_mixed_folder_is_unknown` (repack `.bin` plus a `.nsp`), `test_missing_and_empty_are_unknown`.
- [ ] **Step 2:** Run; expect FAIL.
- [ ] **Step 3:** Implement `detect` (scan non-recursively plus one level of subfolders; no heavy I/O except the 4 KB footer read).
- [ ] **Step 4:** Run; expect PASS. Commit.

### Task 3: Target matrix

**Files:** Create `gamemaster/targets.py`, `tests/test_targets.py`

**Interfaces:**
- Consumes: `InputKind`.
- Produces: `class Target(Enum): MAC, IOS`; `allowed_targets(kind: InputKind, engine: str = "default") -> set[Target]` (engine is `"default"`, `"mng"` or `"nx2apple"`); `check_target(kind, target, engine="default") -> None` raising `GameMasterError` (defined in `gamemaster/errors.py`) with a message that names the reason.

- [ ] **Step 1: Write failing tests:** repack allows only MAC and `check_target(REPACK, IOS)` raises with "Wine" in the message; SWITCH1 allows both; SWITCH2 with the default or `mng` engine allows MAC only, with `nx2apple` allows MAC and IOS; UNKNOWN allows none.
- [ ] **Step 2:** Run; expect FAIL. **Step 3:** Implement. **Step 4:** Run; PASS. Commit.

### Task 4: Preflight checks

**Files:** Create `gamemaster/preflight.py`, `tests/test_preflight.py`

**Interfaces:**
- Consumes: `Config`, `InputKind`, `Target`.
- Produces: `preflight(kind, target, out: Path, cfg: Config, free_bytes: Callable[[Path], int] = ...) -> list[str]` returning problems (empty = ok); `is_icloud_path(p: Path) -> bool`; `stale_staging(out: Path) -> list[Path]`.

Checks: backend repo exists; out not under iCloud (Desktop, Documents, `Library/Mobile Documents`); free space thresholds; Metal compiler (`xcrun -sdk macosx metal --version` exits 0) for Switch kinds; stale `<out name>.ready` / `.<name>.ready` siblings reported.

- [ ] **Step 1: Write failing tests** (inject `free_bytes` and a fake home): `test_icloud_desktop_refused`, `test_low_space_reported`, `test_stale_ready_folder_reported_not_deleted` (folder still exists afterwards), `test_missing_repo_reported`.
- [ ] **Step 2:** Run; FAIL. **Step 3:** Implement; Metal check isolated in one function so tests can stub it. **Step 4:** PASS. Commit.

### Task 5: Backend interface and mac-game-porter backend

**Files:** Create `gamemaster/backends/__init__.py`, `base.py`, `porter.py`, `tests/test_backend_porter.py`

**Interfaces:**
- Produces: `@dataclass Step(argv: list[str], cwd: Path, env: dict[str, str])`; `class Backend(Protocol): def plan(self, src: Path, target: Target, out: Path, name: str, keys: Path | None) -> list[Step]`; `class PorterBackend(Backend)`.

Command (from `porter/cli.py`): `<porter_repo>/porter.sh install <src> --name <name> --out <out>`, `cwd=porter_repo`.

- [ ] **Step 1: Write failing tests:** `test_porter_plan_argv` (exact argv, name with spaces stays one element); `test_porter_rejects_ios`.
- [ ] **Step 2:** FAIL. **Step 3:** Implement. **Step 4:** PASS. Commit.

### Task 6: MacNativeGames backend

**Files:** Create `gamemaster/backends/mng.py`, `tests/test_backend_mng.py`

Command (as used on this Mac): `<mng_python> build_app.py <src> -o <out>/<name>.app`, `cwd=mng_repo`.

- [ ] **Step 1: Write failing tests:** exact argv for a `.nup`; out path with spaces is one element; IOS raises.
- [ ] **Step 2:** FAIL. **Step 3:** Implement. **Step 4:** PASS. Commit.

### Task 7: NX2Apple backend

**Files:** Create `gamemaster/backends/nx2apple.py`, `tests/test_backend_nx2apple.py`

Commands (from NX2Apple `BUILDING.md`): IOS -> `python3 engine/scripts/build_ipa_from_nsp.py <src> -k <keys>`, `cwd=nx2apple_repo`; MAC -> `nxb build <src> -k <keys> --platform mac -o <out>/<name>.app --work-dir ~/Library/Caches/NX2Apple/nxkit/<name> --progress json`. **Open point:** before coding, read `engine/scripts/build_ipa_from_nsp.py --help` and `nxb build --help` and confirm flags; installing the IPA onto a paired device is out of scope for this task (the plan only produces the IPA).

- [ ] **Step 1: Write failing tests:** exact argv for MAC and IOS; missing `keys` for SWITCH1 raises an error naming `--keys`; `.nup` input needs no keys.
- [ ] **Step 2:** FAIL. **Step 3:** Implement. **Step 4:** PASS. Commit.

### Task 8: Runner

**Files:** Create `gamemaster/runner.py`, `tests/test_runner.py`

**Interfaces:**
- Consumes: `Step`.
- Produces: `run_steps(steps: list[Step], log_path: Path, on_line: Callable[[str], None]) -> int`.

Runs each step in its own process group, tees each stdout line to `log_path` and `on_line`; stops at the first non-zero exit and returns it; on `KeyboardInterrupt` sends SIGTERM to the process group.

- [ ] **Step 1: Write failing tests:** `test_lines_logged_and_streamed` (`["echo","hi"]`), `test_stops_at_first_failure` (second step not run), `test_interrupt_terminates_child` (spawn `sleep 30`, raise KeyboardInterrupt via injected hook, assert process gone).
- [ ] **Step 2:** FAIL. **Step 3:** Implement with `subprocess.Popen(start_new_session=True)`. **Step 4:** PASS. Commit.

### Task 9: CLI

**Files:** Create `gamemaster/cli.py`, `gamemaster/__main__.py`, `tests/test_cli.py`

**Interfaces:**
- Produces: `main(argv: list[str] | None = None) -> int` with subcommands `detect <input>`, `build <input> --target mac|ios [--name N] [--out DIR] [--keys FILE] [--engine mng|nx2apple] [--dry-run]`, `doctor`.

`build` flow: detect -> `check_target` -> `preflight` (abort on problems) -> pick backend (repack: porter; switch1: nx2apple; switch2: mng unless `--engine nx2apple`) -> `plan` -> `--dry-run` prints argv, else `run_steps`. Exit codes: 0 ok, 2 usage/validation, backend code otherwise.

- [ ] **Step 1: Write failing tests:** `test_detect_prints_kind`; `test_build_dry_run_prints_porter_argv`; `test_build_repack_ios_exit_2`; `test_build_switch1_without_keys_exit_2`; `test_build_icloud_out_refused`; `test_doctor_lists_stale_ready_folder`.
- [ ] **Step 2:** FAIL. **Step 3:** Implement with `argparse`. **Step 4:** PASS; run the full suite. Commit.
- [ ] **Step 5 (manual check):** `gamemaster build ~/Downloads/repack --target mac --name Test --dry-run` prints the `porter.sh install` command and exits 0.

### Task 10: SwiftUI window (phase 2)

**Files:** Create `window/GameMaster.swift`, `window/build.sh`

A single-window app: input picker (file/folder), target picker (iPhone disabled when `gamemaster detect` reports a repack), Start button, scrolling log. It runs `gamemaster build ... ` as a `Process` with the venv's Python and streams stdout. No logic beyond what the CLI provides.

- [ ] **Step 1:** `build.sh` compiles with `swiftc` into `build/GameMaster.app`.
- [ ] **Step 2 (manual check):** pick the repack folder, confirm the iPhone option is disabled, press Start with `--dry-run`, confirm the argv appears in the log.
- [ ] **Step 3:** Commit.
