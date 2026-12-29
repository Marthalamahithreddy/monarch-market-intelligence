#!/bin/sh
# Installs Monarch Market Intelligence (MMI) on a Mac with an Apple chip, or on Linux:
#
#   curl -fsSL https://marthalamahithreddy.github.io/monarch-market-intelligence/install.sh | sh
#
# It downloads MMI from its page on GitHub and starts the "Start MMI" file inside. That puts MMI in your own home folder,
# gives it an icon and opens it. It needs no password and changes nothing outside your home folder. If you already have
# MMI, your trades and notes stay as they are. To remove MMI: Settings, then Starting and stopping.

fail() {
  echo "  $1" >&2
  exit 1
}

# In a function, so that a download of this file that stops halfway runs nothing.
main() {
  [ "$(id -u)" != 0 ] || fail "Run this without sudo. MMI needs no password."
  case $(uname) in
    Darwin | Linux) ;;
    *) fail "This line is for a Mac or Linux. On Windows, download MMI.zip instead." ;;
  esac
  work=$(mktemp -d) || fail "There is no room for the download."
  trap 'rm -rf "$work"' EXIT
  trap 'exit 1' HUP INT TERM
  echo "  Downloading Monarch Market Intelligence."
  zip=${MMI_ZIP:-https://github.com/Marthalamahithreddy/monarch-market-intelligence/releases/latest/download/MMI.zip}
  curl -fsSL --retry 3 -o "$work/MMI.zip" "$zip" || fail "The download failed. Check your internet connection and try again."
  unzip -q "$work/MMI.zip" -d "$work" || fail "The download was damaged on its way. Try again."
  start="$work/Monarch Market Intelligence/Start MMI.command"
  grep -q MMI_LINE "$start" 2>/dev/null || fail "This needs MMI 2.3.0, which is not out yet. Download MMI.zip instead."
  MMI_LINE=1 sh "$start" </dev/null
}

main
