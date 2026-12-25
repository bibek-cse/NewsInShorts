#!/usr/bin/env bash
# Keeps this week's script, pictures and the last video id on the branch `weekly`. One fresh commit each time.
set -euo pipefail
cd "$1"; test -s current.json
rm -rf .git; git init -q -b weekly; git add -A
git -c user.name="github-actions[bot]" -c user.email="41898282+github-actions[bot]@users.noreply.github.com" commit -qm "Weekly pack"
git push -qf "https://x-access-token:${GH_TOKEN}@github.com/${GITHUB_REPOSITORY}" weekly 2>/dev/null || { echo "Could not keep the weekly pack"; exit 1; }
rm -rf .git
