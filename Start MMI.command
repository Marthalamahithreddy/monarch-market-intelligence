#!/bin/sh
# Double-click to start Monarch Market Intelligence (MMI) on a Mac. On Linux, run it from a terminal.
cd "$(dirname "$0")" || exit 1
export PYTHONUTF8=1
stop() {
  echo
  echo "  $1"
  echo "  Press Return to close."
  read -r _
  exit 1
}
if command -v uv >/dev/null 2>&1; then
  UV=uv
else
  UV="$PWD/.tools/uv"
  if [ ! -x "$UV" ]; then
    echo "  Getting uv, the tool that sets up MMI. It goes into this folder only."
    mkdir -p .tools
    curl -LsSf https://astral.sh/uv/0.13.5/install.sh -o .tools/install.sh || stop "The download failed. Check your internet connection and try again."
    UV_UNMANAGED_INSTALL="$PWD/.tools" sh .tools/install.sh >/dev/null 2>&1
    [ -x "$UV" ] || stop "uv could not be set up. Check your internet connection and try again."
  fi
fi
echo "  Setting up. The first time downloads about 300 MB, so it can take a few minutes."
cd backend || exit 1
"$UV" sync --locked --no-dev || stop "MMI could not be set up. Check your internet connection and try again."
"$UV" run --no-sync python launch.py "$@" || stop "MMI stopped. The lines above say why."
