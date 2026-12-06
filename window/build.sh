#!/bin/zsh
# Build build/GameMaster.app and build/GameMaster-<version>.zip (needs Xcode or its command line tools).
# The app carries a copy of the gamemaster Python package; on first launch it installs its own Python and
# environment from it (see Bootstrap.swift), so users need no Terminal.
set -e
cd "${0:A:h}/.."
APP=build/GameMaster.app
VERSION=$(sed -n 's/^version = "\(.*\)"/\1/p' pyproject.toml)
# A fingerprint of the bundled Python source: the app reinstalls its environment when this changes.
SOURCE_VERSION=$(git ls-files -z gamemaster pyproject.toml LICENSE | xargs -0 shasum -a 256 | shasum -a 256 | cut -c1-16)

echo "Building the app ($VERSION, source $SOURCE_VERSION)"
# The compiler records the build machine's paths (your home folder and user name) in the program. Rewrite them to a
# neutral /GameMaster so a published app carries none.
swift build -c release --package-path window \
  -Xswiftc -file-prefix-map -Xswiftc "$PWD=/GameMaster" \
  -Xswiftc -debug-prefix-map -Xswiftc "$PWD=/GameMaster"

rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources/gamemaster-src"
cp window/.build/release/GameMaster "$APP/Contents/MacOS/GameMaster"
strip -S -x "$APP/Contents/MacOS/GameMaster"     # no debug records (they hold object-file paths)

# The Python package the app installs from.
git ls-files -z gamemaster pyproject.toml README.md LICENSE | while IFS= read -r -d '' f; do
  mkdir -p "$APP/Contents/Resources/gamemaster-src/${f:h}"
  cp "$f" "$APP/Contents/Resources/gamemaster-src/$f"
done

# The icon.
ICONSET=build/AppIcon.iconset
rm -rf "$ICONSET"
swift window/tools/make_icon.swift "$ICONSET"
iconutil -c icns "$ICONSET" -o "$APP/Contents/Resources/AppIcon.icns"
rm -rf "$ICONSET"

cat > "$APP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleName</key><string>GameMaster</string>
<key>CFBundleDisplayName</key><string>GameMaster</string>
<key>CFBundleIdentifier</key><string>com.github.4794th.gamemaster</string>
<key>CFBundleExecutable</key><string>GameMaster</string>
<key>CFBundleIconFile</key><string>AppIcon</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>$VERSION</string>
<key>CFBundleVersion</key><string>$SOURCE_VERSION</string>
<key>GameMasterSourceVersion</key><string>$SOURCE_VERSION</string>
<key>LSMinimumSystemVersion</key><string>13.0</string>
<key>LSApplicationCategoryType</key><string>public.app-category.utilities</string>
<key>NSHighResolutionCapable</key><true/>
</dict></plist>
PLIST

# Refuse to ship an app that carries the builder's home folder or user name.
if grep -rqa -e "$HOME" -e "/Users/$USER" "$APP"; then
  echo "error: the app still contains this machine's home folder ($HOME) or user name; not publishing it" >&2
  exit 1
fi

# Ad-hoc signature: free, and enough for the right-click > Open first run (no Apple Developer ID needed).
codesign --force --deep --sign - "$APP"
codesign --verify --strict "$APP"

ZIP="build/GameMaster-$VERSION.zip"
rm -f "$ZIP"
ditto -c -k --keepParent "$APP" "$ZIP"
echo "built $APP"
echo "zipped $ZIP ($(du -h "$ZIP" | cut -f1))"
