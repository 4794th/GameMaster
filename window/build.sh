#!/bin/zsh
# Build build/GameMaster.app from window/GameMaster.swift (needs Xcode command line tools).
set -e
cd "${0:A:h}/.."
APP=build/GameMaster.app
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS"
swiftc -parse-as-library -O window/GameMaster.swift -o "$APP/Contents/MacOS/GameMaster"
cat > "$APP/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleName</key><string>GameMaster</string>
<key>CFBundleIdentifier</key><string>local.gamemaster</string>
<key>CFBundleExecutable</key><string>GameMaster</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>LSMinimumSystemVersion</key><string>13.0</string>
<key>NSHighResolutionCapable</key><true/>
</dict></plist>
PLIST
codesign --force --sign - "$APP"
echo "built $APP"
