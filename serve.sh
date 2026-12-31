#!/bin/sh
# Serve the viewer at http://localhost:8000
# news.json (NEWS popup) is generated from the git history first; it is git-ignored in the repository folder.
python3 -I "$(dirname "$0")/tools/build_news.py" "$(dirname "$0")" || echo "news.json not updated"
exec python3 "$(dirname "$0")/serve.py" "$@"
