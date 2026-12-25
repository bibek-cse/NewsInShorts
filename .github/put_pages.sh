#!/usr/bin/env bash
# Writes the story pages and feeds into main, which GitHub Pages serves, and asks Pages to build.
# A push made with the workflow token does not start a Pages build by itself.
set -uo pipefail
raw="https://raw.githubusercontent.com/${GITHUB_REPOSITORY}"
work="$(mktemp -d)"
curl -fsS --retry 3 -H 'Cache-Control: no-cache' "$raw/gh-pages/feed.json" -o "$work/feed.json" || cp public/feed.json "$work/feed.json" || exit 0
[ -s public/feed.json ] && cp public/feed.json "$work/feed.json"
curl -fsS --retry 3 "$raw/wire/wire.json" -o "$work/wire.json" || true
[ -s wire/wire.json ] && cp wire/wire.json "$work/wire.json"
url="https://x-access-token:${GH_TOKEN}@github.com/${GITHUB_REPOSITORY}"
for try in 1 2 3; do
  rm -rf "$work/main"; git clone -q --depth 1 --branch main "$url" "$work/main" || exit 0
  python -m newsinshorts.pages --feed "$work/feed.json" --wire "$work/wire.json" --out "$work/main" --changed "$work/changed.txt" || exit 0
  cd "$work/main"; git add -A news sitemap.xml news-sitemap.xml rss.xml news.json headlines.json latest.md llms.txt ./*.txt
  if git diff --cached --quiet; then echo "Story pages are up to date"; exit 0; fi
  git -c user.name="github-actions[bot]" -c user.email="41898282+github-actions[bot]@users.noreply.github.com" commit -qm "Update story pages and feeds"
  if git push -q origin main 2>/dev/null; then pushed=1; break; fi
  cd - > /dev/null; sleep $((try * 5))
done
cd - > /dev/null
[ "${pushed:-}" = 1 ] || { echo "::warning::Could not update the story pages this time"; exit 0; }
gh api -X POST "repos/${GITHUB_REPOSITORY}/pages/builds" --jq .status || echo "::warning::Pages build not requested"
sleep 100
python -m newsinshorts.pages --tell "$work/changed.txt" || true
