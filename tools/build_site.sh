#!/bin/sh
# Assemble the production site into a folder, default _site/.
# Used by Cloudflare Workers Builds (build command: python3 -I tools/check_site.py && sh tools/build_site.sh _site),
# .github/workflows/pages.yml and ./serve-prod.sh, so the local prod build is the deployed one.
#   - copies only the files the page needs (no tools/, serve scripts, README, patch.json, git/editor folders)
#   - writes news.json (NEWS popup) from the git history (tools/build_news.py)
#   - sets "tilesVersion" in each maps/<id>/map.json to a hash of its tiles (tools/tiles_version.py)
#   - minifies every .json file of the copy (tools/minify_json.py)
#   - marks index.html as data-build="production": the page then removes its dev-only tools (layer import, go-to X/Y)
# Re-runs are incremental (rsync --delete), so only changed files are copied after the first build.
# Without rsync (the Cloudflare build image has none) the copy is made with tar instead: same files, but nothing is deleted,
# so use a fresh output folder there.
set -eu
cd "$(dirname "$0")/.."
OUT="${1:-_site}"
mkdir -p "$OUT"
# keep both lists in sync: rsync patterns, and the same for tar (members are named ./path)
if command -v rsync >/dev/null 2>&1; then
  rsync -a --delete ./ "$OUT/" \
    --exclude '.git' --exclude '.github' --exclude '.gitignore' --exclude '.hallmark' --exclude '.openchamber' \
    --exclude 'tools/' --exclude 'serve.py' --exclude 'serve.sh' --exclude 'serve-prod.sh' --exclude 'README.md' \
    --exclude '__pycache__' --exclude '_site' --exclude "/$OUT" --exclude 'news-skip.txt' --exclude '/news.json' \
    --exclude 'maps/*/patch.json'
else
  tar -cf - \
    --exclude='./.git' --exclude='./.github' --exclude='./.gitignore' --exclude='./.hallmark' --exclude='./.openchamber' \
    --exclude='./tools' --exclude='./serve.py' --exclude='./serve.sh' --exclude='./serve-prod.sh' --exclude='./README.md' \
    --exclude='__pycache__' --exclude='./_site' --exclude="./$OUT" --exclude='./news-skip.txt' --exclude='./news.json' \
    --exclude='./maps/*/patch.json' \
    . | tar -xf - -C "$OUT"
fi
# news.json for the NEWS popup, from the git history (minus news-skip.txt / "[skip news]")
python3 -I tools/build_news.py "$OUT"
# tilesVersion in each map.json = hash of that map's tiles, so cached tiles are replaced exactly when they change
python3 -I tools/tiles_version.py "$OUT"
# minify all JSON of the copy (the sources stay readable)
python3 -I tools/minify_json.py "$OUT"
# fail loudly if the marker is gone, instead of silently deploying the dev tools
grep -q 'data-build="dev"' "$OUT/index.html"
sed -i 's/data-build="dev"/data-build="production"/' "$OUT/index.html"
du -sh "$OUT"
find "$OUT" -type f | wc -l
