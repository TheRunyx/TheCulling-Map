#!/usr/bin/env python3
"""Build the Prison (Jungle2) layers from the FModel export, mirroring the Island's layer set.

  python3 -I tools/build_prison_layers.py [FModel Maps/Jungle2 folder]      (run from the viewer folder)

Every level file of the export goes through tools/extract_positions.py; the actors are then grouped into the same
layers as the Island (icons, colours, categories copied from maps/island/data/index.json by layer name) and written to
maps/prison/data/ together with its index.json.
  * Boundary: the 16 FenceJunction_C + 25 Shield_Relay static meshes, sorted by angle (also boundary_polygon.json).
  * Spawn Pod: Normal = SpawnsDecentral (16), Lightning = the 8 also tagged SpawnsLightning.
  * Airdrop Pad: Normal = Classic, Lightning = Lightning; the template pad at the origin and the LootPinata pad are left out.
  * Green Crate = CrateSpawner_Bunkers_C + CrateSpawner_Exterior_C.
  * Place Names: the 21 MapRegionMarker_C names, some moved by hand (REGION_POS).
  * Spawn chances from Docs/TheCulling_Jungle2_SpawnChances.csv (when present). No Weapon Spawn layer
    (the Prison has no WeaponSpawnerSimple).
  * Run tools/build_func_layers.py afterwards: it writes the F.U.N.C. (former contestants) and Dumpster layers and the FuncIntheFridge
    line of the Fridge points (this script rewrites containers_fridge.json without it and keeps the two new layers).
"""
import glob
import json
import math
import os
import subprocess
import sys
import tempfile

SRC = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser(
    "~/.local/share/FModel/Output/Exports/Victory/Content/Maps/Jungle2")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "maps/prison/data")
ISLAND_IDX = {e["file"]: e for e in json.load(open(os.path.join(ROOT, "maps/island/data/index.json")))}

# ---- extract every level file ---------------------------------------------------------------------------------
pts = []
with tempfile.TemporaryDirectory(dir="/tmp/opencode" if os.path.isdir("/tmp/opencode") else None) as tmp:
    for f in sorted(glob.glob(os.path.join(SRC, "*.json"))):
        level = os.path.basename(f)[:-5]
        dst = os.path.join(tmp, level + ".json")
        subprocess.run([sys.executable, "-I", os.path.join(HERE, "extract_positions.py"), f, dst],
                       check=True, stdout=subprocess.DEVNULL)
        for p in json.load(open(dst)):
            p["level"] = level
            pts.append(p)
print(len(pts), "actors from", SRC)


def tags(p):
    i = p.get("info", "")
    t = next((l[6:] for l in i.split(" | ") if l.startswith("Tags: ")), "")
    return [x.strip() for x in t.split(",") if x.strip() and x.strip() != "None"]


def clean(p, extra_before=(), level=False, title=None):
    """simple point; info = [title] + Tags + extra + [Level]"""
    q = {k: p[k] for k in ("name", "class", "x", "y", "z", "yaw") if k in p}
    lines = [title] if title else []
    t = tags(p)
    if t:
        lines.append("Tags: " + ", ".join(t))
    if p.get("group"):
        lines.append("Group: " + p["group"])
        q["group"] = p["group"]
    lines += list(extra_before)
    if level:
        lines.append("Level: " + p["level"])
    if lines:
        q["info"] = " | ".join(lines)
    return q


def of(*classes):
    return [p for p in pts if p["class"] in classes]


layers = []  # (file, points, index entry overrides)


def add(file, points, **over):
    layers.append((file, points, over))


# boundary ring
# boundary ring: the 16 FenceJunction_C plus the 25 shield relays between them (plain StaticMeshActors "Shield_Relay*" in
# Boundary.json; on the Island they are Fence_Relay_C), sorted by angle round the junctions' centre. Also written as
# maps/prison/boundary_polygon.json (crop of the tiles; rerun make_tiles.py + rotate_tiles.py after a change).
j = of("FenceJunction_C")
cx, cy = sum(p["x"] for p in j) / len(j), sum(p["y"] for p in j) / len(j)
relays = [dict(p, **{"class": "Shield_Relay"}) for p in pts
          if p["level"] == "Boundary" and p["class"] == "StaticMeshActor" and p["name"].startswith("Shield_Relay")]
ring = sorted(j + relays, key=lambda p: math.atan2(p["y"] - cy, p["x"] - cx))
add("boundary.json", [clean(p) for p in ring], maxGap=15000)
json.dump([[p["x"], p["y"]] for p in ring], open(os.path.join(ROOT, "maps/prison/boundary_polygon.json"), "w"), indent=0)

ps = of("PlayerStart")
add("spawns_normal.json", [clean(p) for p in ps if "SpawnsDecentral" in tags(p)])
add("spawns_lightning.json", [clean(p) for p in ps if "SpawnsLightning" in tags(p)])
ad = [p for p in of("CargoDropTarget_C") if math.hypot(p["x"], p["y"]) > 1000]
add("airdrops_normal.json", [clean(p) for p in ad if "Classic" in tags(p)])
add("airdrops_lightning.json", [clean(p) for p in ad if "Lightning" in tags(p)])

add("containers_fridge.json", [clean(p) for p in of("Storage_FridgeLarge_LeftHinge_C")])
add("containers_medicine.json", [clean(p) for p in of("Storage_MedicineCabinet_LeftHinge_C")])
add("containers_locker_large.json", [clean(p) for p in of("Storage_CabinetLarge_DualHinge_C")])
add("containers_locker_small.json", [clean(p) for p in of("Storage_Locker_LeftHinge_C")])
add("containers_func.json", [clean(p, level=True) for p in of("CrateSpawner_FUNC_C")])
add("toilets.json", [clean(p, level=True) for p in of("LootContainer_Toilet_C")])

add("crate_blue.json", [clean(p, ["F.U.N.C. requirement: 50"], True, "Blue Crate") for p in of("CrateSpawner_BlueCrate_C")])
add("crate_green.json", [clean(p, (), True, "Green Crate") for p in of("CrateSpawner_Bunkers_C", "CrateSpawner_Exterior_C")])
add("crate_red.json", [clean(p, (), True, "Red Crate") for p in of("CrateSpawner_Explosives_C")])
add("barrels_exploding.json", [clean(p, (), True, "Exploding Barrel") for p in of("CrateSpawner_ExplosveBarrel_C")])

add("vending_recycler.json", [clean(p) for p in of("FuncRecycler_C")])
add("vending_medstation.json", [clean(p) for p in of("MedStation_C")])
add("hazards_gas_pylons.json", [clean(p) for p in of("PylonSpawner_Gas_C")])
add("misc_gameshow_camera.json", [clean(p) for p in of("GameShowCamera_C", "GameShowCamera_Busted_C", "GameShowCamera_NoAnim_C")])

# Place Names: MapRegionMarker_C in Jungle2_P, label at the centre of the marker's Box1 (or REGION_POS below)
def region_markers():
    d = json.load(open(os.path.join(SRC, "Jungle2_P.json")))
    props = {o["Name"]: o["Properties"] for o in d if o.get("Type") == "MapRegionMarker_C"}
    comps = {}
    for o in d:
        ob = (o.get("Outer") or {}).get("ObjectName", "")
        for n in props:
            if ob.endswith("." + n + "'"):
                comps.setdefault(n, {})[o["Name"]] = o.get("Properties") or {}
    out = []
    for n, pr in props.items():
        c = comps.get(n, {})
        root = (c.get("DefaultSceneRoot") or {}).get("RelativeLocation") or {}
        yaw = math.radians(((c.get("DefaultSceneRoot") or {}).get("RelativeRotation") or {}).get("Yaw", 0))
        box = c.get("Box1") or {}
        bl = box.get("RelativeLocation") or {}
        bx, by = bl.get("X", 0), bl.get("Y", 0)
        x = root.get("X", 0) + bx * math.cos(yaw) - by * math.sin(yaw)
        y = root.get("Y", 0) + bx * math.sin(yaw) + by * math.cos(yaw)
        out.append({"name": str(pr.get("Region Name", n)).strip(), "class": "PlaceName", "x": round(x, 1), "y": round(y, 1),
                    "z": root.get("Z", 0), "marker": n})
    return out


# hand-placed label positions (X, Y) that replace the marker box centre
REGION_POS = {
    "Culmination": (0, 0),
    "3C Basketball Courts": (360, 12217),
    "3C Garage": (-9376, 14815),
    "Prison Overlook": (-15682, 16630),
    "3C Water Tower": (-16617, 30650),
    "West Guard Shed": (-24023, -3209),
    "3C Welcome Center": (-4681, -11918),
    "East Utilities": (16123, -23350),
    "North Guard Shed": (2485, -24267),
}
regions = region_markers()
for r in regions:
    if r["name"] in REGION_POS:
        r["x"], r["y"] = map(float, REGION_POS[r["name"]])
assert all(any(r["name"] == n for r in regions) for n in REGION_POS), "REGION_POS name not found"
layers.insert(1, ("place_names.json", regions, {}))       # right after the Boundary, like the Island

# spawn chances (crates, exploding barrels, F.U.N.C.) from the Prison CSV, same wording as tools/add_crate_chances.py:
# per-mode "chance" field + info line "Spawn Chance: {chance}" before "F.U.N.C. requirement" / "Level:"
CHANCES = os.path.expanduser("~/Documents/Unreal Projects/ArenaGame/Docs/TheCulling_Jungle2_SpawnChances.csv")
if os.path.exists(CHANCES):
    import csv
    sys.path.insert(0, HERE)
    from add_crate_chances import chance, find
    rows = list(csv.DictReader(open(CHANCES, newline="")))
    for file, points, _ in layers:
        if file not in ("crate_blue.json", "crate_green.json", "crate_red.json", "barrels_exploding.json", "containers_func.json"):
            continue
        hit = 0
        for q in points:
            r = find(rows, q["x"], q["y"])
            if not r:
                continue
            cls = r["spawner_class"]
            q["chance"] = {
                "normal": chance(r["classic_pct"], r.get("classic_pct_alt_green"), r["in_classic"], cls),
                "lightning": chance(r["lightning_pct_if_same_count"], r.get("lightning_pct_alt_green"), r["in_lightning"], cls),
            }
            lines = q.get("info", "").split(" | ") if q.get("info") else []
            at = next((i for i, l in enumerate(lines) if l.startswith(("F.U.N.C.", "Level:"))), len(lines))
            q["info"] = " | ".join(lines[:at] + ["Spawn Chance: {chance}"] + lines[at:])
            hit += 1
        print(f"chances {file}: {hit}/{len(points)}")
else:
    print("no spawn chances:", CHANCES, "not found")

# same layer order as the Island's index.json (layers it does not have go last)
ORDER = list(ISLAND_IDX)
layers.sort(key=lambda t: ORDER.index(t[0]) if t[0] in ORDER else len(ORDER))

# ---- write ------------------------------------------------------------------------------------------------------
os.makedirs(OUT, exist_ok=True)
index = []
for file, points, over in layers:
    json.dump(points, open(os.path.join(OUT, file), "w"), indent=0)
    e = dict(ISLAND_IDX.get(file, {"file": file}))
    e.update(over)
    index.append(e)
    print(f"{file:30s} {len(points):4d}  {e['name']}")
# keep layers built by other tools (e.g. events.json from build_event_layers.py) that are already in the old index
IDX = os.path.join(OUT, "index.json")
built = {e["file"] for e in index}
for e in (json.load(open(IDX)) if os.path.exists(IDX) else []):
    if e["file"] not in built and os.path.exists(os.path.join(OUT, e["file"])):
        index.append(e)
        print(f"{e['file']:30s}  kept  {e['name']}")
index.sort(key=lambda e: ORDER.index(e["file"]) if e["file"] in ORDER else len(ORDER))
json.dump(index, open(os.path.join(OUT, "index.json"), "w"), indent=1)
print("index.json:", len(index), "layers")
