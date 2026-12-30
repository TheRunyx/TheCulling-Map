#!/bin/sh
# Builds the production site into _site/ (same script as the GitHub Pages workflow) and serves it at http://localhost:8001
# Plain static server on purpose, close to Pages: no custom cache headers, missing tiles are 404s.   ./serve-prod.sh [port]
set -eu
cd "$(dirname "$0")"
python3 -I tools/check_site.py
sh tools/build_site.sh _site
PORT="${1:-8001}"
echo "open http://localhost:$PORT"
exec python3 -I -m http.server "$PORT" --directory _site
