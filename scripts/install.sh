#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

for tool in uv node npm ffmpeg ffprobe curl sha256sum unzip; do
    command -v "$tool" >/dev/null || { echo "Install $tool first. See README.md." >&2; exit 1; }
done

case "$(uname -m)" in
    x86_64)
        arch=x64
        digest=53102e91e0123f62d17627d5e02a24d9dcd08a165e75182c0f1d76d087510f37 ;;
    aarch64|arm64)
        arch=arm64
        digest=b8acb302df08f7751f2068c779380dec136882adb5af82a081cd0ead8f028a51 ;;
    *) echo "Supported Linux architectures are x86_64 and aarch64." >&2; exit 1 ;;
esac

uv sync --locked --python 3.13
npm ci
npm run build

mkdir -p .runtime/linux
archive=$(mktemp .runtime/slskd.XXXXXXXX)
trap 'rm -f -- "$archive"' EXIT
curl -fsSL --retry 3 "https://github.com/slskd/slskd/releases/download/0.26.2/slskd-0.26.2-linux-$arch.zip" -o "$archive"
printf '%s  %s\n' "$digest" "$archive" | sha256sum --check -
unzip -qo "$archive" -d .runtime/linux
chmod +x .runtime/linux/slskd
echo 'Installed. Run ./scripts/start.sh --demo or ./scripts/start.sh'
