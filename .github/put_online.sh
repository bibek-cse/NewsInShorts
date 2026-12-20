#!/usr/bin/env bash
# Puts the site folder online. Runs after every finished short, so nobody waits for the whole edition.
# One fresh commit each time, so old videos never pile up in the history.
set -euo pipefail
branch="${2:-gh-pages}"; cd "$1"; test -s feed.json || test -s wire.json
rm -rf .git; git init -q -b "$branch"; git add -A
git -c user.name="github-actions[bot]" -c user.email="41898282+github-actions[bot]@users.noreply.github.com" commit -qm "Edition $(TZ=Asia/Kolkata date '+%d %b %Y, %H:%M') IST"
git push -qf "https://x-access-token:${GH_TOKEN}@github.com/${GITHUB_REPOSITORY}" "$branch" 2>/dev/null || { echo "Could not put the site online"; exit 1; }
rm -rf .git; echo "Online: $(TZ=Asia/Kolkata date '+%H:%M') IST"
