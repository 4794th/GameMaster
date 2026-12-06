# GameMaster: release

| File | What it is |
|---|---|
| `GameMaster-<version>.zip` | **The app.** This is the easiest way to use GameMaster. |
| `GameMaster-ui-source-<version>.zip` | The source of the app (and the small Python package it installs), to read, change or build it yourself. |
| `SHA256SUMS.txt` | Checksums of both files. |
| `NOTES.md` | The text shown on the GitHub release page. |

## Use the app

1. Unzip `GameMaster-<version>.zip` and drag **GameMaster** to your Applications folder.
2. **First time only:** macOS will say it can't verify the app, because it is not signed with a paid Apple Developer
   ID. Right-click the app, choose **Open**, then **Open** again.
3. Follow the screens: a short one-time setup, then **Build a game**.

It needs an Apple silicon Mac with macOS 13 or later. Everything else is in the main
[README](../README.md), including what you need to install (Xcode and a few small tools) and what has been verified.

If you are more advanced, you don't need the app: the same things can be done with the
[command line](../README.md#for-advanced-users-the-command-line).

## Check the download

```sh
cd RELEASE
shasum -a 256 -c SHA256SUMS.txt
```

## Build the app from the source

```sh
unzip GameMaster-ui-source-<version>.zip && cd GameMaster-ui-source-<version>
swift test --package-path window        # the app's tests
./window/build.sh                       # needs Xcode; makes build/GameMaster.app and a zip
```

(Inside a clone of the repository, `./window/release.sh` rebuilds this folder from the last commit.)

The app contains no personal paths: `build.sh` rewrites the build machine's paths and refuses to produce an app that
still carries its home folder or user name.
