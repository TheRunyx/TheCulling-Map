#!/usr/bin/env python3
"""Turn the in-game object shots into web images and tell the viewer which object has which picture.

  python3 -I tools/build_shots.py [map id ...]          (run from the viewer folder; default: island prison)

Reads, per map, Mods/MapExporter/shotlist_<map>[_lightning]_manifest.json and output/objects/<file>.png from the MapExporter
mod (the Steam game folder; override with the environment variable MAPEXPORTER_DIR) and writes

  maps/<map>/shots/<file>.webp      1600 px wide, quality 72 (about 100 kB each instead of 6 MB)
  maps/<map>/data/<layer>.json     each point of the object gets  "shots": ["shots/<file>.webp", ...]

The viewer (script.js) shows the pictures in the info banner of a marker. A shot belongs to the point of that name nearest to the
position in the manifest (so points that share a name on different levels are kept apart). A shot of a row of lockers / toilets
is listed under every member of the row. Only the layers in LAYERS get pictures (crates, F.U.N.C. containers, exploding barrels).
Pictures of the same object are ordered like in the manifest (main view first, then e.g. the top-down view of a gas pylon).
Rerunning replaces the "shots" fields of those layers.
Images that are already converted and newer than the PNG are skipped, so the script can be run again after more shots.
Needs ImageMagick (`magick`) with WebP support.
"""
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MOD = os.environ.get("MAPEXPORTER_DIR") or os.path.expanduser(
    "~/.steam/steam/steamapps/common/TheCulling/Victory/Binaries/Win64/ue4ss/Mods/MapExporter")
WIDTH, QUALITY = 1600, 72
LAYERS = {"crate_blue", "crate_green", "crate_red", "containers_func", "barrels_exploding"}      # layer files that get pictures
# Objects that get no picture even if the mod shot them: LootContainer_Bunkers43 is the hotel crate that never spawns (see
# tools/add_crate_chances.py NEVER_SPAWNS), there is nothing to show.
NO_SHOT = {"LootContainer_Bunkers43"}


def convert(job):
    src, dst = job
    if os.path.exists(dst) and os.path.getmtime(dst) >= os.path.getmtime(src):
        return False
    subprocess.run(["magick", src, "-resize", f"{WIDTH}x", "-strip", "-quality", str(QUALITY), dst], check=True)
    return True


def build(slug):
    entries = []
    for suffix in ("", "_lightning"):
        p = os.path.join(MOD, f"shotlist_{slug}{suffix}_manifest.json")
        if os.path.exists(p):
            entries += json.load(open(p))
    if not entries:
        print(f"{slug}: no manifest in {MOD}")
        return
    out_dir = os.path.join(ROOT, "maps", slug, "shots")
    data = {f: json.load(open(os.path.join(ROOT, "maps", slug, "data", f + ".json"))) for f in LAYERS}
    jobs, shots, seen = [], {}, set()               # shots: (layer file, point index) -> pictures
    for e in entries:
        name = e["file"]
        src = os.path.join(MOD, "output", "objects", name)
        if name in seen or not os.path.exists(src):
            continue
        seen.add(name)
        layer_file = name.split("__")[1]                       # <map>__<layer file>__<actor>[__<tag>].png
        actors = e.get("actors") or [e["actor"]]
        if layer_file not in LAYERS or all(a in NO_SHOT for a in actors):
            continue
        stem = os.path.splitext(name)[0]
        jobs.append((src, os.path.join(out_dir, stem + ".webp")))
        for actor in e.get("actors") or [e["actor"]]:
            same = [i for i, q in enumerate(data[layer_file]) if q.get("name") == actor]
            if not same:
                print(f"{slug}: {actor} is not in {layer_file}.json, picture {name} not used")
                continue
            i = min(same, key=lambda i: (data[layer_file][i]["x"] - e["x"]) ** 2 + (data[layer_file][i]["y"] - e["y"]) ** 2)
            shots.setdefault((layer_file, i), []).append(f"shots/{stem}.webp")
    if not jobs:
        print(f"{slug}: no shots in {os.path.join(MOD, 'output', 'objects')} yet")
        return
    os.makedirs(out_dir, exist_ok=True)
    with ThreadPoolExecutor(max_workers=os.cpu_count() or 4) as ex:
        done = sum(ex.map(convert, jobs))
    # drop pictures of shots that are no longer in the list
    keep = {os.path.basename(d) for _, d in jobs}
    for f in os.listdir(out_dir):
        if f.endswith(".webp") and f not in keep:
            os.remove(os.path.join(out_dir, f))
    for layer_file, pts in data.items():
        for i, q in enumerate(pts):
            q.pop("shots", None)
            if (layer_file, i) in shots:
                q["shots"] = shots[(layer_file, i)]
        with open(os.path.join(ROOT, "maps", slug, "data", layer_file + ".json"), "w") as f:
            json.dump(pts, f, indent=0)
    size = sum(os.path.getsize(d) for _, d in jobs) / 1e6
    print(f"{slug}: {len(jobs)} pictures ({done} converted now, {size:.0f} MB), {len(shots)} points in maps/{slug}/data/")


if __name__ == "__main__":
    for s in sys.argv[1:] or ["island", "prison"]:
        build(s)
