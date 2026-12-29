#!/usr/bin/env bash
# Shows PrintOS in Expo Go on your phone. Needs Tailscale on both, "On your phone" turned on in the app, and once: (cd phone && npm install)
set -euo pipefail
cd "$(dirname "$0")/../phone"
[ -d node_modules ] || { echo "Once, with the owner's yes: (cd phone && npm install)" >&2; exit 1; }
host="$(tailscale status --json | python3 -c 'import json,sys; print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))')"
export EXPO_PUBLIC_PRINTOS="https://$host:8871" REACT_NATIVE_PACKAGER_HOSTNAME="$(tailscale ip -4 | head -1)" EXPO_NO_TELEMETRY=1
echo "Scan the code with the phone's camera, or open exp://$REACT_NATIVE_PACKAGER_HOSTNAME:8872 in Expo Go."
exec npx --no-install expo start --go --port 8872
