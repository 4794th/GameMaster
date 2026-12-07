# GameMaster

**One front door for turning your own games into Mac and iPhone/iPad apps.**

Pick an input (a Windows game installer or a console dump), pick an output (Mac or iPhone/iPad), press start.
GameMaster works out what the input is and hands it to the right existing tool. It does **not** reimplement
any of them: it detects, routes, checks your machine, and keeps a log.

> ### Using the app is the easiest way
> Download the **GameMaster app** (in the [`RELEASE`](RELEASE) folder), open it, and follow the screens: no Terminal,
> no commands. It does everything below for you. If you are **more advanced**, you can skip the app and use the
> [command line](#for-advanced-users-the-command-line) instead; the app is just a friendly window over the same commands.

| You have | Output | GameMaster calls |
|---|---|---|
| A **repack**: a folder with `setup.exe` and FreeArc archives (`.bin` / `.arc` / `.0`) | Unpacked first (`gamemaster extract`), then whatever is inside | [mac-game-porter](https://github.com/KarmSakha/mac-game-porter) unpacks it |
| A Windows game folder (a repack, unpacked, that holds a Windows game) | Mac, run with Wine | [mac-game-porter](https://github.com/KarmSakha/mac-game-porter) (Wine + Apple Game Porting Toolkit) |
| Nintendo Switch dump (`.nsp`, `.xci`) + your `prod.keys` | Mac, iPhone/iPad | [NX2Apple](https://github.com/LNPANDY/NX2Apple) |
| A Switch game **already extracted into folders** (`base/exefs`, `base/romfs`, optional `updates/<version>/`, `dlc/`): no keys needed | Mac, iPhone/iPad | [NX2Apple](https://github.com/LNPANDY/NX2Apple) |
| Nintendo Switch 2 dump (`.nup`) | Mac (default) | [MacNativeGames](https://github.com/ly05010419/MacNativeGames) |
| Nintendo Switch 2 dump (`.nup`) with `--engine nx2apple` | Mac, iPhone/iPad | [NX2Apple](https://github.com/LNPANDY/NX2Apple) |

A Windows game cannot be built for iPhone/iPad: iOS cannot run Wine or Game Porting Toolkit, and GameMaster
refuses that combination up front instead of failing an hour in.

> **Status: early, personal-project quality.** The routing, checks and command building are covered by
> automated tests (`pytest` and `swift test`). End to end, real builds have been run for an iPhone: a Switch 2 `.nup`,
> and a Switch repack unpacked and installed through the app. The Mac outputs and the Windows (Wine) path build
> their commands correctly but have not been run through GameMaster yet; see
> [What has been verified](#what-has-been-verified).

## Legal

**You must own the game.** Use GameMaster only with games you bought, and with keys and system files dumped
from your own console. It is an independent, non-commercial tool; it is not affiliated with or endorsed by
Nintendo, Apple, or the authors of the tools it calls. Game and platform names belong to their owners.

GameMaster contains no game content, keys or firmware, and downloads none. The apps you build contain the game
and are for your own use only; do not share them. Whether dumping games, keys and system files is legal depends
on where you live: check and follow your local laws. Each backend has its own license and legal notice; read them.

## Requirements

An **Apple silicon Mac**, and:

- **Python 3.14 or newer** to run GameMaster itself (standard library only, no pip dependencies).
- **Homebrew**, and the packages `xcodegen zstd spirv-cross glslang innoextract`.
- **The full Xcode app** (not just the Command Line Tools). NX2Apple's Switch builds want Xcode 27.2; see its README.
- **The Metal Toolchain** (`xcodebuild -downloadComponent MetalToolchain`), needed to compile shaders.
- The three backend repositories, cloned next to each other (default `~/Git/<name>`), and NX2Apple's engine
  (`tools/engine.py sync`, about 80 MB) with its own Python virtual environment.
- For iPhone/iPad: iOS/iPadOS 26 or later and a device paired with the Mac.
- Plenty of disk space: at least 8 GB free for a Windows game, 40 GB or more for Switch builds, and about 1.5 times a repack's size to unpack it.

You don't have to set this up by hand:

```sh
gamemaster setup              # report what is missing; changes nothing
gamemaster setup --install    # fix what it can, asking before each step (add --yes to skip the questions)
```

`setup --install` clones missing backend repositories, installs Homebrew (via Homebrew's official installer,
shown to you first) and the Brew packages, downloads the Metal Toolchain, and prepares NX2Apple's engine.
**Xcode it cannot install**: it tells you where to get it.

## The app (no Terminal needed)

**This is the easiest way to use GameMaster.** Download `GameMaster-<version>.zip` from the [`RELEASE`](RELEASE) folder
(or the [Releases](https://github.com/4794th/GameMaster/releases) page), unzip it and drag **GameMaster** to your
Applications folder. The source of the app is in [`window/`](window) and in the `RELEASE` folder too. It needs an Apple silicon Mac with macOS 13 or later.

**The first time you open it,** macOS will say it can't verify the app (it is not signed with a paid Apple Developer
ID, so it is not notarized). Right-click the app, choose **Open**, then **Open** again. You only do this once.

Then the app walks you through it:

1. **Welcome**, and a one-time **Prepare GameMaster** step (about a minute, needs internet). It installs GameMaster's
   own copy of Python in `~/Library/Application Support/GameMaster`, so nothing else on your Mac is changed.
2. **Setup**: a checklist of what your Mac needs (Homebrew, Xcode and its Metal toolchain, a few small programs, the
   three helper tools). It fixes what it can with one press, and explains in plain words what only you can do:
   installing Xcode, adding your Apple ID in Xcode, and Homebrew's installer (it asks for your Mac password, so it
   runs in Terminal; the app copies the command for you).
3. **Build a game**: drop in a repack, a Windows game folder or a Switch dump. A repack is unpacked first (GameMaster tells you
   what was inside, for example a Switch game, and ignores any emulator that came with it). Then choose Mac or iPhone, choose options, check the
   summary (including disk space), press Start. Progress shows stage by stage; Cancel stops it cleanly.
4. **When it finishes**: Show in Finder (or "installed on your iPhone"), and the choice to keep the work files or clear
   them. **Storage** lists what GameMaster's files take and clears them on request.

The app contains no build logic. It runs the same `gamemaster` command described below, with `--json`, and shows
the result. To build it yourself: `./window/build.sh` (needs Xcode); to test it: `cd window && swift test`.
`GameMaster --bootstrap` (inside the app bundle) runs the first-run setup without a window, for testing and CI.
`GameMaster --render-finished out.png [icon.png]` draws the success screen to an image without a window, to check how it looks.

> The app's logic (events, options, errors, first-run setup) is covered by automated tests, and the first-run setup
> has been run on an empty account. The screens themselves have not yet been used by a person, so expect rough edges.

## For advanced users: the command line

If you are comfortable in Terminal you can skip the app: it does exactly what the commands below do, with `--json`
for its output. Everything the app can do, the command line can do.

### Install the command line

```sh
git clone https://github.com/4794th/GameMaster.git
cd GameMaster
python3.14 -m venv ~/venvs/gamemaster          # or: uv venv --python 3.14 ~/venvs/gamemaster
~/venvs/gamemaster/bin/pip install -e .
~/venvs/gamemaster/bin/gamemaster setup
```

Add `alias gamemaster=~/venvs/gamemaster/bin/gamemaster` to your shell profile to type less.
Backend locations and a few options live in `~/.config/gamemaster.toml` (all optional):

```toml
porter_repo   = "~/Git/mac-game-porter/mac-game-porter"
nx2apple_repo = "~/Git/NX2Apple"
mng_repo      = "~/Git/MacNativeGames"
mng_python    = "python3.15"          # the Python MacNativeGames' build_app.py is run with
default_out   = "~/Applications"
work_root     = "~/Library/Caches/GameMaster/work"
```

`GAMEMASTER_CONFIG=<file>` makes GameMaster read another config file (the app uses this for its own checkouts).

## Use

```sh
gamemaster detect <input>                       # what is this? repack | windows | switch1 | switch2 | dump | unknown
gamemaster extract <repack> [--name "Game"] [--reuse <folder>]   # unpack a repack, then say what is inside (build that next);
                                                # --reuse links an earlier unpack instead (no copy, no extra disk)
gamemaster earlier-unpacks                      # games already unpacked on this Mac that --reuse can use
gamemaster build  <input> --target mac|ios [--name "Game"] [--out DIR] [--keys prod.keys] \
                          [--engine mng|nx2apple] [--romfs separate] [--shader-files] \
                          [--icon FILE] [--fallback-icon FILE] \
                          [--install --team ID [--device UDID] [--push-romfs]] \
                          [--work-dir DIR] [--cleanup ask|keep|cheap|all] [--dry-run]
gamemaster clean  [--name "Game" | --all] [--level cheap|all] [--dry-run]   # work files, see Disk space
gamemaster doctor                               # backends, Metal toolchain, leftover staging folders
gamemaster setup  [--install] [--yes]           # see Requirements
```

Always try `--dry-run` first: it prints the exact command that would run and starts nothing.

```sh
# a repack: unpack it, then build what it reports (here a Switch game inside it)
gamemaster extract ~/Downloads/some-repack --name "Some Game"
# ... it prints the folder to build; use that folder as the input below

# a Windows game folder, to a Mac app (run with Wine)
gamemaster build ~/Downloads/some-game --target mac --name "Some Game"

# a Switch 2 .nup, to an iPhone IPA
gamemaster build ~/Downloads/game.nup --target ios --engine nx2apple --name "My Game" --out ~/Applications

# a Switch 1 dump needs your keys (if a repack you unpacked contains a prod.keys, `extract` finds it and
# `build` uses it for that game; GameMaster never reads or shows what is inside a keys file)
gamemaster build ~/Downloads/game.nsp --target mac --keys ~/keys/prod.keys

# a Switch game already extracted into folders (base/exefs, base/romfs, ...) needs no keys at all
gamemaster build ~/Downloads/game-dump --target mac
```

Builds take hours (extraction, shader translation). They are resumable: rerun the same command. Everything
the backend prints is also written to `~/Library/Logs/GameMaster/<name>.log`. Ctrl-C stops the build and its
child processes cleanly.

**iPhone/iPad builds produce an IPA by default.** Installing that IPA is up to you, and a third-party signer
(Sideloadly) can strip the Increased Memory Limit entitlement the games need, so the game closes at start-up with
`FATAL reserve guest AS … requires com.apple.developer.kernel.increased-memory-limit` in the app's `log.txt`.

**`--install` avoids that.** It builds the Xcode project with your own team and installs it on the connected phone,
so Xcode signs the app and the entitlement stays (a free Apple ID works):

```sh
# one-time: Xcode > Settings > Accounts > add your Apple ID; plug in and unlock the phone; brew install libimobiledevice
gamemaster build ~/Downloads/game.nup --target ios --engine nx2apple --name "My Game" \
                 --install --team <your team ID> --push-romfs
```

- `--team` is the team ID Xcode shows for your Apple ID (ten characters).
- `--push-romfs` copies the game files (tens of GB, about 30 MB/s over USB) to the phone. They are not inside the
  app; do it on the first install and whenever the game version changes, not on every reinstall.
- `--device <UDID>` picks the phone when more than one is connected; `--work-dir` reuses an existing
  `<title ID>_build` folder instead of extracting again (see [Disk space](#disk-space-and-cleanup)).
- A Switch 2 `.nup` often carries no icon, so the home-screen icon is blank. Give one with `--icon image.png`
  (a JPEG or PNG of any size; it wins over the game's own), or `--fallback-icon image.png` to use it only when the
  game has none. Both are for iPhone/iPad builds.
- The first launch of the game builds its graphics pipelines on the phone ("preparing shaders"): about 20 minutes
  on an iPhone with an A20 Pro, once.

### Disk space and cleanup

An iPhone build through NX2Apple leaves tens of GB behind: the extracted game, the translated shaders and Xcode's
build output (about 77 GB for one Switch 2 game). GameMaster keeps all of it in one work folder per game,
`~/Library/Caches/GameMaster/work/<name>` (change it with `work_root` in `~/.config/gamemaster.toml`), instead of
next to your input file.

After a successful build it asks what to do with the folder:

```
  [k] keep everything: a rebuild takes minutes (default)
  [c] clean the Xcode build output, keep the extracted game and shaders
  [a] delete everything: the next build starts from scratch (extraction and shaders again)
```

- Answer ahead of time with `--cleanup keep|cheap|all`. With no terminal (the window, a script) the default is to
  keep: GameMaster never deletes without an answer. A failed build asks nothing and deletes nothing, so it can resume.
- NX2Apple's shared Xcode workspace (`NxNative.xcworkspace`) lives in the same folder, not in your Downloads.
- Later: `gamemaster clean` lists the folders and their sizes; `clean --name "My Game"` or `clean --all` removes them
  (`--level cheap` for the Xcode output only, `--dry-run` to see how much would be freed).
- Only folders GameMaster created (they hold a `.gamemaster-work` marker, directly under the work root, not a
  symlink) are ever removed. A folder you pass with `--work-dir`, your input files and your finished apps are never
  touched.
- Not covered: Xcode's own `~/Library/Developer/Xcode/iOS DeviceSupport` (a few GB, made when you connect a phone),
  mac-game-porter's Wine runtime in `~/Library/Application Support/MacGamePorter`, and NX2Apple's
  `~/Library/Application Support/nxnative/build-seeds` cache. GameMaster doesn't manage those.

### For front ends and scripts: `--json`

`detect`, `build`, `doctor`, `setup` and `clean` accept `--json`. They then print one JSON object per line instead
of text, and never ask a question (a front end passes `--cleanup`, and uses `setup --fix <id>` one requirement at a
time). The last line is always `{"event":"done","code":N}`, the exit code.

| Event | Fields |
|---|---|
| `line` | `text`: one line of a backend's output |
| `stage` | `index`, `total`, `name`, `percent` (or `null`), `done`: parsed from NX2Apple's `[k/n] stage` lines; `extract` sends `Unpacking` with an estimate of how much of the game is on disk |
| `error` | `code`, `message`: a problem the user can fix (see below) |
| `plan` | `steps`: the `argv` and `cwd` of each step (`build --dry-run`) |
| `detect` | `kind`, `targets` per engine |
| `earlier_unpacks` | `folders`: `name`, `path`, `kind`, `bytes` of games already unpacked on this Mac (`gamemaster earlier-unpacks`) |
| `unpacked` | `folder`, `kind`, `input`, `files`, `emulator`, `targets`, `keys` (`gamemaster extract`; `keys` is the path of a `prod.keys` found in the repack, or `null`) |
| `doctor` | `problems`: list of `{code, message}` |
| `requirement` | `id`, `name`, `ok`, `detail`, `hint`, `fixable`, `optional` (`setup`; `setup --fix <id>` runs one fix) |
| `devices` | `devices`: `udid`, `name`, `model`, `os`, `connected`, `paired` for each iPhone/iPad (`gamemaster devices`) |
| `teams` | `teams`: `id`, `name` of the Apple teams your signing certificates belong to (`gamemaster teams`) |
| `disk` | `path`, `free_bytes`, `total_bytes`, `work_root`, `work_bytes` (`gamemaster disk [--out DIR]`) |
| `cleanup` | `choice`, `freed_bytes` (after a successful build) |
| `work_folders` / `cleaned` | sizes of GameMaster's work folders / what `clean` freed |

Error codes: `backend_missing`, `icloud_output`, `low_disk`, `no_metal`, `stale_staging`, `input_unrecognised`,
`unpack_first`, `not_a_repack`, `unpack_failed`, `build_stopped`, `unpacked_unknown`, `reuse_missing`, `reuse_unknown`, `reuse_cross_volume`, `reuse_link_failed`, `windows_to_ios`, `target_unavailable`, `missing_keys`, `ios_only_option`, `icon_missing`, `missing_team`,
`needs_install`, `work_dir_unsupported`, `no_xcode_account`, `phone_not_found`, `several_phones`, `build_failed`,
`install_failed`, `push_failed`, `romfs_missing`, `xcode_project`, `unknown_requirement`, `needs_user`,
`unknown_work_folder`, `not_ours`, `bad_level`, `interactive_in_json`. Anything else is `error`.

### The app

See [The app](#the-app-no-terminal-needed). It drives everything above through `--json`.

## What GameMaster protects you from

- **iCloud folders.** Output under `~/Desktop`, `~/Documents` or iCloud Drive is refused: iCloud attaches Finder
  metadata to the app bundle, which breaks `codesign --verify --strict` at the very end of a long build. The default
  output is `~/Applications`.
- **Wrong combinations**, such as a Windows game to iPhone/iPad, building a repack that has not been unpacked, or a Switch 1 dump without `--keys`.
- **Missing tools**, such as the Metal toolchain, found before the build instead of an hour into it.
- **A busy shell.** NX2Apple's script runs its own steps with `python3` from `PATH`; GameMaster puts NX2Apple's
  virtual environment first so another project's active venv doesn't leak in.
- **Surprises.** GameMaster never deletes your files. The only thing it removes is its own work folders, and only
  when you ask (see [Disk space and cleanup](#disk-space-and-cleanup)). Leftover `*.app.ready` staging folders from a
  failed build are reported for you to remove.

## What has been verified

| Path | Command building | Run through GameMaster end to end |
|---|---|---|
| Switch 2 `.nup` -> iPhone IPA (NX2Apple) | tested | **yes**, one build |
| Switch 2 `.nup` -> iPhone, signed by Xcode and installed (`--install`) | tested | **yes**: one run (prepare, Xcode signing with a free Apple ID, install, `--icon`) completed with no errors, the icon showed and the game launched on an iPhone (A20 Pro, free Apple ID) |
| The app: first-run setup (own Python, checksum-verified `uv`, install of the bundled package) | tested (Swift and Python) | **yes**, on an empty account: it downloaded and verified `uv`, installed Python 3.14, built its environment, ran `gamemaster`, and `setup --fix` cloned a helper tool at its pinned commit |
| The app: a Switch repack, unpacked and built for an iPhone | tested | **yes**, one run: Prince of Persia was unpacked from its repack, built and installed on an iPhone through the app, which ended on its "All done" screen. Whether the game then plays well was not assessed here |
| The app: the screens (welcome, setup, wizard, progress, finish, storage) | the logic behind them is tested | **partly**: the author clicked through setup, unpacking, the build, the finish and storage screens and fixed what was found. It has **not** been tried by a first-time, non-technical user yet |
| Switch 2 `.nup` -> Mac app (MacNativeGames) | tested | not yet (built directly with `build_app.py`) |
| Repack -> unpack (`extract`) -> what is inside | tested | **yes, from the unpacked files**: a Switch repack that shipped an emulator was recognised as a Switch game, the emulator was ignored and a clean input folder was made without copying 28 GB. The porter's own unpacking was not re-run |
| Windows game folder -> Mac app (mac-game-porter, Wine) | tested | not yet |
| Switch 1 -> Mac / iPhone (NX2Apple) | tested | not yet |
| Switch -> Mac through NX2Apple's `--platform mac-app` | tested | not yet; the mode is documented by NX2Apple but has not been run through GameMaster |

Each backend is pinned to the commit it was tested against in
[`gamemaster/backends.toml`](gamemaster/backends.toml). `gamemaster setup` warns if yours differs but never changes it.

## Troubleshooting

| Message | Cause and fix |
|---|---|
| `no Metal compiler` | `xcodebuild -downloadComponent MetalToolchain` |
| `... is in an iCloud-synced folder` | Pass `--out` pointing outside Desktop/Documents, e.g. `~/Applications` |
| `the current Python ... is missing modules` | Run `gamemaster setup --install` so NX2Apple's `.venv` exists |
| `engine/scripts/build_ipa_from_nsp.py: No such file` | NX2Apple's engine isn't synced: `gamemaster setup --install` |
| `Xcode has no Apple ID to sign with` | Xcode > Settings > Accounts > add your Apple ID, then rerun (`--install`) |
| `found 0 connected iPhones; pass --device` | Plug in and unlock the phone, `brew install libimobiledevice`, or pass `--device <UDID>` |
| App closes at start-up, `log.txt` says `increased-memory-limit` | The app was re-signed by a tool that dropped the entitlement: use `--install` |
| `input not recognised` | The folder must hold exactly one kind of input: a repack (`setup.exe` plus FreeArc archives), a Switch file (`.nsp`/`.xci`, or `.nup`), a Switch game extracted into folders, or a Windows game with an `.exe` |
| `a repack has to be unpacked first` | Run `gamemaster extract <repack> --name "Game"`, then build the folder it reports |
| `... a leftover staging folder` | Delete the named `.app.ready` folder yourself and rerun |

## Development

```sh
python3.14 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/python -m pytest -q
```

The code is small on purpose: `detect.py` (what is it), `targets.py` (what may it become), `preflight.py` (will the
machine cope), `backends/` (one class per tool, each only builds an argument list), `runner.py` (runs steps, logs,
cleans up on Ctrl-C), `setup.py` (requirements), `cli.py`. Design notes and the implementation plan are in
[`docs/superpowers`](docs/superpowers). Backends return argv lists, never shell strings, so paths with spaces are safe.

Issues and pull requests that contain or ask for game files, keys or firmware will be deleted.

## Credits and license

GameMaster is [MIT licensed](LICENSE). All the work of actually converting games is done by the projects it calls,
each MIT licensed and each with its own authors and notices:

- [mac-game-porter](https://github.com/KarmSakha/mac-game-porter)
- [NX2Apple](https://github.com/LNPANDY/NX2Apple), a fork of [nxnative](https://github.com/seedds/nxnative)
- [MacNativeGames](https://github.com/ly05010419/MacNativeGames)

Please star and support them; GameMaster is only the glue.
