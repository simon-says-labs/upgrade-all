#!/bin/sh
# build.sh OUTPUT_DIR -- builds "Upgrade All.app" into OUTPUT_DIR.
#
# Signature: UPGRADE_ALL_SIGN_IDENTITY names a "Developer ID Application" identity (stable: permissions and the
# keychain entry survive every later version). Without it the app is signed ad hoc: it works the same, but macOS
# treats every rebuild as a new program and asks once more.
#
# Copyright (c) 2026 Simon Eckmiller. MIT License.
set -eu
HIER="$(cd "$(dirname "$0")" && pwd)"
OUT="${1:?usage: build.sh OUTPUT_DIR}"
VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$HIER/../upgrade_all/__init__.py")"
APP="$OUT/Upgrade All.app"
IDENTITY="${UPGRADE_ALL_SIGN_IDENTITY:--}"

mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
# Build into a temporary file, then move: a binary overwritten in place is killed by macOS on its next start
# (OS_REASON_CODESIGNING).
swiftc -O -framework Security "$HIER/UpgradeAll.swift" -o "$APP/Contents/MacOS/upgrade-all.new"
mv -f "$APP/Contents/MacOS/upgrade-all.new" "$APP/Contents/MacOS/upgrade-all"
sed "s|@VERSION@|$VERSION|g" "$HIER/Info.plist" > "$APP/Contents/Info.plist"
if [ -f "$HIER/UpgradeAll.icns" ]; then cp "$HIER/UpgradeAll.icns" "$APP/Contents/Resources/UpgradeAll.icns"; fi
if [ "$IDENTITY" = "-" ]; then
    codesign --force --sign - --identifier labs.simon-says.upgrade-all "$APP"
else
    codesign --force --sign "$IDENTITY" --options runtime --timestamp --identifier labs.simon-says.upgrade-all "$APP"
fi
codesign --verify --strict "$APP"
echo "$APP ($VERSION, signature: $IDENTITY)"
