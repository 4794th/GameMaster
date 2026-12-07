## GameMaster 0.2.0

A macOS app that turns games you own into Mac and iPhone/iPad apps, and the command line it runs on.

### New in 0.2.0
- **Switch games already extracted into folders** (`base/exefs`, `base/romfs`, optional `updates/` and `dlc/`) are recognised
  and can be built for Mac or iPhone. **They need no `prod.keys`.**

### Download
- **`GameMaster-0.2.0.zip`**: the app. **This is the easiest way to use GameMaster.**
- `GameMaster-ui-source-0.2.0.zip`: the app's source, to read or build yourself.
- `SHA256SUMS.txt`: checksums of both (`shasum -a 256 -c SHA256SUMS.txt`).

### First time
Unzip, drag **GameMaster** to Applications, then right-click it and choose **Open** (twice, once). macOS asks because the
app is not signed with a paid Apple Developer ID. Then follow the screens. Needs an Apple silicon Mac, macOS 13 or later.

### What it does
- Unpacks a **repack** first, then lets you choose what to make from what is inside: a **Switch** game as a Mac or iPhone
  app, or a **Windows** game wrapped with Wine for the Mac.
- Finds a `prod.keys` inside a repack if there is one (never reads or shows it), and can reuse an unpack you already have.
- Installs on your iPhone through Xcode under your own Apple ID (a free one works), so the app keeps the memory
  permission games need.
- Keeps its work files in one place, shows what they take, and clears them when you ask.

### Honest status
Early, personal-project quality. Verified end to end: a Switch 2 `.nup` and a Switch repack, each built and installed on an
iPhone. **Not yet run through GameMaster:** the Mac outputs, the Windows (Wine) path, and a real extracted-folder dump
(its detection follows NX2Apple's documented layout). The screens have not been tried by a first-time, non-technical user.
See the README's "What has been verified".

### Legal
Use it only with games you own, and with keys dumped from your own console. GameMaster contains no game content, keys or
firmware. It is not affiliated with Nintendo, Apple or the authors of the tools it calls.

If you are more advanced, the same things can be done with the command line (see the README).
