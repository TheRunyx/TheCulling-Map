#!/usr/bin/env python3
"""Build the F.U.N.C. (former contestants) and Dumpster layers and the FuncIntheFridge chance line of both maps from the FModel export.

  python3 -I tools/build_func_layers.py [FModel Maps folder]      (run from the viewer folder)

  * F.U.N.C. (former contestants) (category Loot): the AreaItemSpawner actors ("FunkSpawner*") whose item list holds FuncIntheWorld_C.
    Each spawner drops SpawnCount (3) pickups inside its SpawnArea box; the marker is the centre of that box. The box
    size is scale x 64 units (assumed default BoxComponent size, see BOX_UNIT); it is stored as "box": [width, height]
    and drawn by the viewer on hover.
    Island: Pickups_New (60). Prison: Pickups (16), Cave (1), Sewer (3).
  * Dumpster (category Containers): every dumpster_C. Its blueprint has two item spawners (left, right); each one gives
    FuncIntheFridge with 50 % (weights 50 / 49 nothing / 1 OrangeJuice).
  * Fridge: the 50 % chance of FuncIntheFridge (Storage_FridgeLarge_LeftHinge_C item list, same weights) is added as an
    info line to every point of containers_fridge.json.
The chances are read from the exported blueprints, not typed in. Layer entries go into maps/<map>/data/index.json
(F.U.N.C. (former contestants) after Weapon Spawn / the Loot category, Dumpster after Toilet); rerunning replaces them.
build_prison_layers.py keeps both new layers when it is rerun (it keeps files built by other tools); it also writes the
fridge line itself.
"""
import glob
import json
import os
import subprocess
import sys
import tempfile

MAPS = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser(
    "~/.local/share/FModel/Output/Exports/Victory/Content/Maps")
CONTENT = os.path.dirname(MAPS)
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ITEM = "FuncIntheWorld_C"


def pct(blueprint, item):
    """chance in % of `item` for the first item list of an exported container blueprint (weights incl. the empty slot)"""
    out = []
    for o in json.load(open(os.path.join(CONTENT, "Blueprints/Container", blueprint + ".json"))):
        for v in (o.get("Properties") or {}).values():
            if isinstance(v, list) and v and isinstance(v[0], dict) and "ItemClass" in v[0]:
                tot = sum(i.get("Weight") or 0 for i in v)
                for i in v:
                    if item in ((i.get("ItemClass") or {}).get("ObjectName") or ""):
                        out.append(100 * (i.get("Weight") or 0) / tot)
    return out


def fmt(x):
    return f"{x:g} %"


FRIDGE = pct("Storage_FridgeLarge_LeftHinge", "FuncIntheFridge_C")
DUMP = pct("dumpster", "FuncIntheFridge_C")            # one value per item spawner (left, right)
assert len(FRIDGE) == 1 and len(DUMP) == 2, (FRIDGE, DUMP)


def extract(folder):
    """root-component positions of every AreaItemSpawner and dumpster_C in all level files of a map folder"""
    pts = []
    with tempfile.TemporaryDirectory(dir="/tmp/opencode" if os.path.isdir("/tmp/opencode") else None) as tmp:
        for f in sorted(glob.glob(os.path.join(MAPS, folder, "*.json"))):
            level = os.path.basename(f)[:-5]
            dst = os.path.join(tmp, level + ".json")
            subprocess.run([sys.executable, "-I", os.path.join(HERE, "extract_positions.py"), f, dst,
                            "--class", r"^(AreaItemSpawner|dumpster_C)$"], check=True, stdout=subprocess.DEVNULL)
            for p in json.load(open(dst)):
                p["level"] = level
                pts.append(p)
    return pts


# The export only holds the scale of the SpawnArea box, not its size before scaling (that is a default of the native
# AreaItemSpawner class). Assumed: Unreal's default BoxComponent, half-extent 32 units = 64 units wide at scale 1.
BOX_UNIT = 64.0


def func_spawners(folder):
    """{(level, actor name): (SpawnCount, [width, height] of the SpawnArea in units)} of the AreaItemSpawners that spawn
    FuncIntheWorld_C"""
    out = {}
    for f in sorted(glob.glob(os.path.join(MAPS, folder, "*.json"))):
        level = os.path.basename(f)[:-5]
        objs = json.load(open(f))
        scale = {}
        for o in objs:
            if o.get("Type") == "BoxComponent" and o.get("Name") == "SpawnArea":
                actor = ((o.get("Outer") or {}).get("ObjectName") or "").rstrip("'").split(".")[-1]
                scale[actor] = (o.get("Properties") or {}).get("RelativeScale3D") or {}
        for o in objs:
            if o.get("Type") != "AreaItemSpawner":
                continue
            p = o.get("Properties") or {}
            if any(ITEM in ((i.get("ItemClass") or {}).get("ObjectName") or "") for i in p.get("ItemList") or []):
                s = scale.get(o["Name"])
                assert s, (level, o["Name"], "no SpawnArea scale")
                out[(level, o["Name"])] = (p.get("SpawnCount", 1), [round(s.get("X", 1.0) * BOX_UNIT, 2), round(s.get("Y", 1.0) * BOX_UNIT, 2)])
    return out


def point(p, lines):
    q = {k: p[k] for k in ("name", "class", "x", "y", "z", "yaw") if k in p}
    q["info"] = " | ".join(lines)
    return q


def build(slug, folder):
    data = os.path.join(ROOT, "maps", slug, "data")
    pts = extract(folder)
    spawners = func_spawners(folder)

    world = []
    for p in pts:
        if (p["level"], p["name"]) not in spawners:
            continue
        count, box = spawners[(p["level"], p["name"])]
        q = point(p, [f"Spawns {count} pickups inside its area", "Level: " + p["level"]])
        q["box"] = box                                   # the viewer draws it as a rectangle while the pointer is over the marker
        world.append(q)
    dumpsters = [point(p, [(f"Chance to spawn F.U.N.C. (former contestant) in the dumpster: {fmt(DUMP[0])} per side (left and right)" if DUMP[0] == DUMP[1]
                                  else f"Chance to spawn F.U.N.C. (former contestant) in the dumpster: {fmt(DUMP[0])} left, {fmt(DUMP[1])} right"), "Level: " + p["level"]])
                 for p in pts if p["class"] == "dumpster_C"]
    assert len(world) == len(spawners), (len(world), len(spawners))
    json.dump(world, open(os.path.join(data, "loot_func_in_the_world.json"), "w"), indent=0)
    json.dump(dumpsters, open(os.path.join(data, "containers_dumpster.json"), "w"), indent=0)

    fp = os.path.join(data, "containers_fridge.json")
    fridges = json.load(open(fp))
    for q in fridges:
        q["info"] = f"Chance to spawn F.U.N.C. (former contestant) in the fridge: {fmt(FRIDGE[0])}"
    json.dump(fridges, open(fp, "w"), indent=0)

    ip = os.path.join(data, "index.json")
    idx = [e for e in json.load(open(ip)) if e["file"] not in ("loot_func_in_the_world.json", "containers_dumpster.json")]
    e_world = {"file": "loot_func_in_the_world.json", "name": "F.U.N.C. (former contestants)", "single": True, "color": "#e6dcc3",
               "category": "Loot", "icon": "icons/bone_pile.svg", "iconColor": "icons/bone_pile_color.svg", "iconSize": 28}
    e_dump = {"file": "containers_dumpster.json", "name": "Dumpster", "single": True, "color": "#78909c", "category": "Containers",
              "icon": "icons/dumpster.svg", "iconColor": "icons/dumpster_color.svg"}
    at = next((i + 1 for i, e in enumerate(idx) if e["name"] == "Weapon Spawn"), None)
    if at is None:                                      # no Loot layer yet: after the last layer of the Vending Machines
        at = next((i + 1 for i, e in enumerate(idx) if e["category"] == "Vending Machines"), len(idx))
        at = max([at] + [i + 1 for i, e in enumerate(idx) if e["category"] == "Vending Machines"])
    idx.insert(at, e_world)
    at = next(i + 1 for i, e in enumerate(idx) if e["name"] == "Toilet")
    idx.insert(at, e_dump)
    json.dump(idx, open(ip, "w"), indent=1)
    print(f"  {slug:7s} FuncInTheWorld {len(world):3d}  Dumpster {len(dumpsters):3d}  Fridge line on {len(fridges)}")


build("island", "Jungle")
build("prison", "Jungle2")
