# GameMaster — design

Personal-use tool. One input (a repack or a console dump), one output choice (Mac or iPhone/iPad), one Start.

## Intent and why
The owner buys games and wants to play them on a Mac/iPhone. Three existing projects each do part of it:
- **mac-game-porter** (`~/Git/mac-game-porter/mac-game-porter`): FreeArc repack -> extracted Windows game -> Mac `.app` running under Wine + GPTK. Mac only.
- **NX2Apple** (`~/Git/NX2Apple`): Switch dump (NSP/XCI/NUP) -> Mac app or iPhone/iPad app. Engines: nxnative (default), nxkit, MacNativeGames, S2Arm.
- **MacNativeGames** (`~/Git/MacNativeGames`): `build_app.py <dump> -o <app>` for Switch/Switch 2 games on Mac.

GameMaster is the single front door over them. It does not reimplement any of them.

## Goals
- Detect the input type automatically and route it to the right backend.
- Offer only valid outputs for that input (see matrix).
- One command, resumable, with a readable progress/log and a free-disk-space check before starting.
- CLI first; then a small SwiftUI window over the same core.

## Non-goals
- No copying or forking backend code. No bundling of game files, keys or firmware.
- No new decoding, rewriting or graphics work.
- Not for distribution; no signing/notarization, no auto-update.

## Anti-goals (failure even if it "works")
- Silently picking a backend that cannot produce the chosen output.
- Writing into iCloud-synced folders (Desktop/Documents): the `FinderInfo` xattr breaks `codesign --strict`. Default output is `~/Applications`.
- Deleting or overwriting anything without being asked (stale `.ready` staging folders are reported, not removed).

## Input -> output matrix
| Input | Mac | iPhone/iPad | Backend |
|---|---|---|---|
| FreeArc repack folder (`.bin` + `arc.ini`) | yes | no (iOS cannot run Wine/GPTK) | mac-game-porter |
| Switch 1 NSP/XCI (+ `prod.keys`) | yes | yes | NX2Apple engine scripts |
| Switch 2 `.nup` / game folder | yes | NX2Apple only | MacNativeGames `build_app.py` (default) or NX2Apple |

## Approaches considered
- **A. Thin orchestrator calling the existing tools (chosen).** Backends update through their own repos; GameMaster only detects, routes, and wraps.
- B. Copy the logic in. Rejected: three fast-moving forks to maintain, mixed licenses.
- C. Plugin inside NX2Apple. Rejected by the owner (wants a separate personal tool).

## Design
- Python 3.14 package `gamemaster`, venv at `~/venvs/gamemaster` (outside the repo).
- `detect(path) -> InputKind` (repack | switch1 | switch2 | unknown). Repack detection reuses mac-game-porter's `is_repack` rule (top-level `setup.exe` plus a `.bin`/`.arc`/`.0` file whose last 4 KB holds the FreeArc footer `ArC\x01`; `arc.ini` is inside `setup.exe`, not beside it); Switch kinds by extension/structure.
- `Backend` interface: `available() -> problems`, `plan(input, target, out) -> list[Step]`, `run(plan)`. Backends: `PorterBackend`, `Nx2AppleBackend`, `MacNativeGamesBackend`, each a subprocess wrapper with configurable repo path (`~/.config/gamemaster.toml`).
- Progress: stream and tee the backend's stdout to `~/Library/Logs/GameMaster/<game>.log`; surface the last `[porter]`/stage line as status.
- Preflight: backend repo exists, Xcode Metal Toolchain present (Switch), free space (>= 8 GB repack, more for Switch), output not under iCloud, `prod.keys` path given for Switch 1.
- CLI: `gamemaster build <input> --target mac|ios [--name N] [--out DIR] [--keys prod.keys] [--engine ...]`; `gamemaster detect <input>`; `gamemaster doctor`.
- Window (phase 2): SwiftUI view with input picker, target picker, Start, progress and log; calls the CLI as a subprocess. No logic of its own.

## Constraints
- Apple silicon Mac, Xcode with Metal Toolchain for Switch builds; Xcode 27.2 for NVN games under NX2Apple.
- Switch builds take about an hour; decoders in repacks are slow. Every step must be resumable by rerunning.
- Owner supplies their own dumps and `prod.keys`; nothing is downloaded for them.

## Calls I made (change any of them)
- Default Switch 2 backend = MacNativeGames (it just worked for the owner's OoT build); NX2Apple selectable with `--engine`.
- Default output folder `~/Applications`.
- The window is a thin subprocess wrapper, not a reimplementation.

## Left to the builder
- Exact NX2Apple script invocation for iPhone output (needs a paired device; Xcode signing).
- Parsing backend progress into percentages.
- Whether the Wine runtime for repacks stays in mac-game-porter's cache or is shared.
