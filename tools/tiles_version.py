#!/usr/bin/env python3
"""Set "tilesVersion" in every maps/<id>/map.json below a folder to a hash of that map's tiles.

  python3 -I tools/tiles_version.py <folder>

Only for the production copy (tools/build_site.sh runs it on _site/ before minifying). The page appends ?v=<tilesVersion>
to every tile URL, and tiles are cached as immutable, so the version must change exactly when a tile changes: the hash
covers the path and the bytes of every file in maps/<id>/tiles/. map.json itself is always revalidated, so a new hash
reaches visitors on their next page load and makes them fetch the new tiles.
"""
import hashlib
import json
import os
import sys


def tiles_hash(tiles):
    h = hashlib.sha256()
    for d, dirs, names in os.walk(tiles):
        dirs.sort()                                        # walk in a fixed order, so the hash doesn't depend on the filesystem
        for n in sorted(names):
            p = os.path.join(d, n)
            h.update(os.path.relpath(p, tiles).replace(os.sep, "/").encode() + b"\0")
            with open(p, "rb") as f:
                h.update(hashlib.sha256(f.read()).digest())
    return h.hexdigest()[:12]


def main():
    maps = os.path.join(sys.argv[1], "maps")
    for mid in sorted(os.listdir(maps)):
        cfg_path, tiles = os.path.join(maps, mid, "map.json"), os.path.join(maps, mid, "tiles")
        if not (os.path.isfile(cfg_path) and os.path.isdir(tiles)):
            continue
        with open(cfg_path, encoding="utf-8") as f:
            cfg = json.load(f)
        cfg["tilesVersion"] = tiles_hash(tiles)
        with open(cfg_path, "w", encoding="utf-8") as f:   # rsync gave us a real copy of the file, never a link to the source
            json.dump(cfg, f, ensure_ascii=False, indent=1)
        print(f"{mid}: tilesVersion {cfg['tilesVersion']}")


if __name__ == "__main__":
    main()
