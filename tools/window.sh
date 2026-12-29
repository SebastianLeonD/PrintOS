#!/usr/bin/env bash
# Builds PrintOS.app, the Mac window around `python3 -m app`, into the folder given. Needs Apple's command line tools.
# With an address as well, it is the window for another Mac of yours: tools/window.sh FOLDER https://this-mac.your-tailnet.ts.net:8871
# It remembers where this folder, Python and claude are, so build it again after moving one of them.
set -euo pipefail
cd "$(dirname "$0")/.."; to="${1:?Give the folder to put PrintOS.app in}"; far="${2:-}"; tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
app="$tmp/PrintOS.app"; mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources" "$tmp/icon.iconset"
xml() { sed 's/&/\&amp;/g; s/</\&lt;/g' <<< "$1"; }
for s in 16 32 128 256 512; do sips -z $s $s app/page/icon.png --out "$tmp/icon.iconset/icon_${s}x$s.png" >/dev/null; done
iconutil -c icns "$tmp/icon.iconset" -o "$app/Contents/Resources/icon.icns"
python="$(command -v python3)"; path="$(dirname "$python")"; for t in claude cad uv node tailscale; do p="$(command -v $t || true)"; [ -z "$p" ] || path="$path:$(dirname "$p")"; done
cat > "$app/Contents/Info.plist" <<P
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleIdentifier</key><string>local.printos.window</string><key>CFBundleName</key><string>PrintOS</string><key>CFBundleExecutable</key><string>PrintOS</string>
  <key>CFBundleIconFile</key><string>icon</string><key>CFBundlePackageType</key><string>APPL</string><key>CFBundleShortVersionString</key><string>1.0</string>
  <key>LSMinimumSystemVersion</key><string>13.0</string><key>NSHighResolutionCapable</key><true/>
  <key>NSAppTransportSecurity</key><dict><key>NSAllowsLocalNetworking</key><true/></dict>
  <key>NSDocumentsFolderUsageDescription</key><string>Your designs are in there. Without it PrintOS can show and change nothing.</string>
$([ -z "$far" ] || echo "  <key>PrintOSAddress</key><string>$(xml "$far")</string>")
  <key>PrintOSFolder</key><string>$(xml "$PWD")</string><key>PrintOSPython</key><string>$(xml "$python")</string>
  <key>PrintOSPath</key><string>$(xml "$path:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin")</string>
</dict></plist>
P
swiftc -O -parse-as-library -target "$(uname -m)-apple-macos13.0" app/window/PrintOS.swift -o "$app/Contents/MacOS/PrintOS"
codesign --force --sign - "$app" 2>/dev/null
mkdir -p "$to"; rm -rf "$to/PrintOS.app"; ditto "$app" "$to/PrintOS.app"; echo "Built $to/PrintOS.app"
