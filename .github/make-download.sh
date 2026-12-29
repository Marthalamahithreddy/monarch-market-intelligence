#!/bin/sh
# Makes MMI.zip: the app with its web pages already built, so that it starts with a double-click.
# Run it from the project folder after `bun run build`. It packs only what is committed, or the git tree you name.
set -e
test -f frontend/dist/index.html
folder="Monarch Market Intelligence"
work=$(mktemp -d)
mkdir "$work/$folder"
git archive "${1:-HEAD}" "Start MMI.command" "Start MMI.cmd" README.md CHANGELOG.md LICENSE .env.example 'docs/*.md' \
  backend/app backend/launch.py backend/versions.py backend/mmi.py backend/shortcut.py backend/doctor.py \
  backend/background.py backend/icon.py backend/installed.py \
  backend/send_alerts.py backend/check_feeds.py \
  backend/pyproject.toml backend/uv.lock backend/.python-version | tar -x -C "$work/$folder"
mkdir "$work/$folder/frontend"
cp -R frontend/dist "$work/$folder/frontend/dist"
rm -f MMI.zip
(cd "$work" && zip -qr -X MMI.zip "$folder")
mv "$work/MMI.zip" MMI.zip
rm -r "$work"
