#!/usr/bin/env python3
"""Check the viewer before publishing (used by .github/workflows/pages.yml; also fine to run locally from the viewer folder).

  python3 -I tools/check_site.py

Fails (exit 1) when a JSON file does not parse, a map in maps.json has no map.json / tiles, a data/index.json entry
points at a missing file, or an icon referenced by an index entry is missing. A map without map.json is allowed
(the viewer shows "No map tiles yet").
"""
import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
errors = []


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        errors.append(f"{os.path.relpath(path, ROOT)}: {e}")
        return None


for f in ["maps.json"] + glob.glob("maps/**/*.json", root_dir=ROOT, recursive=True):
    load(os.path.join(ROOT, f))

maps = load(os.path.join(ROOT, "maps.json")) or {}
for m in maps.get("maps", []):
    md = os.path.join(ROOT, "maps", m["id"])
    cfg_path = os.path.join(md, "map.json")
    if not os.path.exists(cfg_path):
        print(f"note: {m['id']} has no map.json (shown as 'No map tiles yet')")
        continue
    cfg = load(cfg_path) or {}
    z = cfg.get("maxZoom")
    if not glob.glob(os.path.join(md, "tiles", str(z), "*", f"*.{cfg.get('ext', 'jpg')}")):
        errors.append(f"maps/{m['id']}: no tiles at maxZoom {z}")
    idx_path = os.path.join(md, "data", "index.json")
    if not os.path.exists(idx_path):
        continue
    for e in load(idx_path) or []:
        if not os.path.exists(os.path.join(md, "data", e.get("file", ""))):
            errors.append(f"maps/{m['id']}/data/index.json: missing file {e.get('file')}")
        for k in ("icon", "iconColor", "iconHover", "dotIcon"):
            if e.get(k) and not os.path.exists(os.path.join(ROOT, e[k])):
                errors.append(f"maps/{m['id']}/data/index.json: {e.get('name')}: missing {k} {e[k]}")

for f in ("index.html", "tokens.css", "vendor/leaflet.js", "vendor/leaflet.css"):
    if not os.path.exists(os.path.join(ROOT, f)):
        errors.append(f"missing {f}")

if errors:
    print("\n".join("error: " + e for e in errors))
    sys.exit(1)
print("site ok")
