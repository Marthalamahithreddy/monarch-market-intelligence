#!/bin/sh
# Starts the download on this Mac as a new user would: no uv, an empty home folder, and none of your own data.
# Run it before a release, after `bun run build` and a commit. It takes a few minutes and downloads about 130 MB.
set -e
cd "$(dirname "$0")/.."
./.github/make-download.sh
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir "$work/home"
unzip -q MMI.zip -d "$work"
env -i HOME="$work/home" PATH=/usr/bin:/bin:/usr/sbin:/sbin TMPDIR="$work" \
  "$work/Monarch Market Intelligence/Start MMI.command" --check < /dev/null
# The icon, starting at sign-in, stopping, and a newer download taking over. Also with a home folder of its own.
MMI_REHEARSAL=icon uv run -q --no-project python .github/try-update.py MMI.zip
