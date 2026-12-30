#!/bin/sh
# Serve the viewer at http://localhost:8000
exec python3 "$(dirname "$0")/serve.py" "$@"
