#!/bin/sh
# Double-click to start Monarch Market Intelligence (MMI) on a Mac. On Linux, run it from a terminal.
# The first time, it puts MMI where it stays, in the user's own Library. The downloaded folder is not needed afterwards.
cd "$(dirname "$0")" || exit 1
export PYTHONUTF8=1

stop() {
  echo
  echo "  $1"
  if [ -t 0 ]; then
    echo "  Press Return to close."
    read -r _
  fi
  exit 1
}

# --- Where MMI stays ---

number() {
  sed -n 's/^version = "\([0-9.]*\)"$/\1/p' "$1/backend/pyproject.toml" 2>/dev/null | head -n 1
}
in_use() { # an update can be newer than the copy that starts it
  {
    number "$1"
    sed -n 's/.*"version": "\([0-9.]*\)".*/\1/p' "$1/versions/current.json" 2>/dev/null
  } | sort -V | tail -n 1
}
newer() {
  [ "$1" != "$2" ] && [ "$(printf '%s\n%s\n' "$1" "$2" | sort -V | tail -n 1)" = "$1" ]
}
works() {
  [ -n "$(number "$1")" ] && [ -x "$1/backend/.venv/bin/python" ]
}
go_back() { # to the copy from before this one
  if [ -d "$program/.tools" ] && [ ! -e "$old/.tools" ]; then mv "$program/.tools" "$old/"; fi
  rm -rf "$program"
  mv "$old" "$program"
}

install() {
  program="$place/program" new="$place/program.new" old="$place/program.old" lock="$place/installing"
  mine=$(number .)
  mkdir -p "$place" || stop "MMI may not write in $place."
  if ! mkdir "$lock" 2>/dev/null; then
    other=$(cat "$lock/pid" 2>/dev/null)
    if [ -n "$other" ] && ps -p "$other" -o command= 2>/dev/null | grep -q "Start MMI"; then
      stop "MMI is already being installed in another window. Wait until that one is done."
    fi
  fi
  echo $$ >"$lock/pid"
  trap 'rm -rf "$lock" "$new"' EXIT
  trap 'exit 1' HUP INT TERM
  if [ -d "$old" ]; then # the last time was cut short
    if works "$program"; then rm -rf "$old"; else go_back; fi
  fi
  if works "$program"; then
    have=$(in_use "$program")
    if ! newer "$mine" "$have"; then
      echo "  MMI $have is already installed."
      sh "$program/Start MMI.command" </dev/null && exit 0
      [ "$mine" = "$have" ] || stop "It did not start. Download the newest MMI and start that."
      echo "  Installing it again. Your trades and notes stay as they are."
    fi
  fi
  echo "  Putting MMI $mine where it stays: $program"
  rm -rf "$new"
  mkdir "$new" || stop "MMI may not write in $place."
  COPYFILE_DISABLE=1 tar -cf - --exclude ./backend/.venv --exclude ./versions --exclude ./.tools --exclude .DS_Store . |
    tar -xf - -C "$new" || stop "MMI could not be copied. Is the disk full?"
  if [ "$(number "$new")" != "$mine" ] || [ ! -f "$new/frontend/dist/index.html" ]; then
    stop "MMI could not be copied. Unzip the whole download, and open Start MMI in the folder that makes."
  fi
  if [ -d "$program" ]; then
    if works "$program"; then # it must not run while its files change
      "$program/backend/.venv/bin/python" "$program/backend/installed.py" --stop 2>/dev/null
      [ $? != 3 ] || stop "Nothing was changed. Try again in a moment."
    fi
    # What the user chose there: their keys, and whether they want the icon.
    if [ -f "$program/.env" ] && [ ! -e "$new/.env" ]; then cp -p "$program/.env" "$new/.env"; fi
    if [ -f "$program/versions/current.json" ]; then
      mkdir "$new/versions" && cp -p "$program/versions/current.json" "$new/versions/"
    fi
    mv "$program" "$old" || stop "MMI may not write in $place."
  fi
  mv "$new" "$program" || stop "MMI may not write in $place."
  if [ -d "$old/.tools" ]; then mv "$old/.tools" "$program/"; fi
  if sh "$program/Start MMI.command" </dev/null; then
    rm -rf "$old"
    if [ -z "$MMI_LINE" ]; then echo "  You can delete the folder you downloaded. MMI no longer needs it."; fi
    exit 0
  fi
  if [ -d "$old" ]; then
    go_back
    stop "MMI $mine could not start, so the MMI you had is back in its place. Open it with its icon. The lines above say why."
  fi
  stop "MMI is not ready yet. The lines above say why. You can try again at any time."
}

# hw.optional.arm64 is 1 on every Mac with an Apple chip, even when the Terminal runs in Intel mode.
if [ "$(uname)" = Darwin ] && [ "$(sysctl -n hw.optional.arm64 2>/dev/null)" != 1 ]; then
  stop "This Mac has an Intel chip. MMI needs a Mac with an Apple chip (M1 or newer), or Windows."
fi
case $(uname) in # as in versions.py
  Darwin) place="$HOME/Library/Application Support/MMI" ;;
  *) place="${XDG_DATA_HOME:-$HOME/.local/share}/mmi" ;;
esac
# A copy made with git stays where it is, and so does one that keeps its trades in its own folder.
if [ $# = 0 ] && [ ! -e .git ] && [ ! -d data ] && [ "$(pwd -P)" != "$(cd "$place/program" 2>/dev/null && pwd -P)" ]; then
  install
fi

# --- Setting it up and starting it ---

if command -v uv >/dev/null 2>&1; then
  UV=uv
else
  UV="$PWD/.tools/uv"
  # Everything it gets stays in this folder too, so that nothing is left over when MMI is removed.
  export UV_CACHE_DIR="$PWD/.tools/cache" UV_PYTHON_INSTALL_DIR="$PWD/.tools/python"
  if [ ! -x "$UV" ]; then
    echo "  Getting uv, the tool that sets up MMI. It goes into this folder only."
    mkdir -p .tools
    curl -LsSf https://astral.sh/uv/0.13.5/install.sh -o .tools/install.sh || stop "The download failed. Check your internet connection and try again."
    UV_UNMANAGED_INSTALL="$PWD/.tools" sh .tools/install.sh >/dev/null 2>&1
    [ -x "$UV" ] || stop "uv could not be set up. Check your internet connection and try again."
  fi
fi
echo "  Setting up. The first time downloads about 130 MB, so it can take a few minutes."
cd backend || exit 1
"$UV" sync --locked --no-dev || stop "MMI could not be set up. Check your internet connection and try again."
"$UV" run --no-sync python launch.py "$@" || stop "MMI stopped. The lines above say why."
