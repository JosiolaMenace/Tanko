#!/bin/bash
# Builds ../Tanko.app. Needs only the Xcode Command Line Tools.
# Pick another icon with e.g.  ICON=3-Volumes ./build.sh  (designs are in Tools/make-icon.swift)
set -euo pipefail
cd "$(dirname "$0")"
ICON="${ICON:-9-Gutters}"
swift build -c release --product Tanko
APP=../Tanko.app
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp .build/release/Tanko "$APP/Contents/MacOS/Tanko"
mkdir -p build
rm -rf build/AppIcon.iconset
swift Tools/make-icon.swift "$ICON" build/AppIcon.iconset
iconutil -c icns build/AppIcon.iconset -o build/AppIcon.icns
cp build/AppIcon.icns Resources/uyomi_helper.py "$APP/Contents/Resources/"
cat > "$APP/Contents/Info.plist" <<'P'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleIdentifier</key><string>local.tanko.reader</string>
  <key>CFBundleName</key><string>Tankō</string>
  <key>CFBundleDisplayName</key><string>Tankō</string>
  <key>CFBundleExecutable</key><string>Tanko</string>
  <key>CFBundleIconFile</key><string>AppIcon</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>2.1</string>
  <key>CFBundleVersion</key><string>4</string>
  <key>LSMinimumSystemVersion</key><string>14.0</string>
  <key>LSApplicationCategoryType</key><string>public.app-category.books</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>CFBundleDocumentTypes</key><array><dict>
    <key>CFBundleTypeName</key><string>Manga</string>
    <key>CFBundleTypeRole</key><string>Viewer</string>
    <key>LSHandlerRank</key><string>Alternate</string>
    <key>CFBundleTypeExtensions</key><array>
      <string>cbz</string><string>cbr</string><string>cb7</string><string>cbt</string>
      <string>zip</string><string>rar</string><string>7z</string><string>pdf</string><string>epub</string>
    </array>
  </dict></array>
</dict></plist>
P
codesign --force --sign - "$APP"
echo "Built $APP"
