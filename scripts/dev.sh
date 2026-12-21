#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
node_modules/.bin/vite build --watch --emptyOutDir=false &
watcher=$!
cleanup() {
    kill "$watcher" 2>/dev/null || true
    wait "$watcher" 2>/dev/null || true
}
trap cleanup EXIT
./scripts/start.sh --demo "$@"
