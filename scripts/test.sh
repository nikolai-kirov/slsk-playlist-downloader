#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
export PATH="$PWD/.venv/bin:$PATH"
export SLSKD_EXE="${SLSKD_EXE:-$PWD/.runtime/linux/slskd}"
npm run build
.venv/bin/python -m pytest
npm test
if [[ -z "${CHROME:-}" ]]; then
    node_modules/.bin/playwright install chromium
fi
node_modules/.bin/playwright test tests/
