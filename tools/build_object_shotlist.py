#!/usr/bin/env python3
"""Build the in-game object shot lists for the MapExporter UE4SS mod from the layer files of both maps.

  python3 -I tools/build_object_shotlist.py [mod folder]      (run from the viewer folder)

The mod folder defaults to the one in the Steam game directory
(.../TheCulling/Victory/Binaries/Win64/ue4ss/Mods/MapExporter). For every point of every layer it writes one close-up shot:

  shotlist_island.lua, shotlist_prison.lua                    layers without a mode and the "normal" layers
  shotlist_island_lightning.lua, shotlist_prison_lightning.lua  the layers that exist in Lightning Round only
  shotlist_<map>_manifest.json                                file name -> layer, actor, position (for linking the shots later)

In the game (practice match on the matching map): F3 shoots the list, Shift+F3 the lightning list, F8 cancels. Shots
already in output/objects/ are skipped, so the run can be continued. The images are named
<map>__<layer file>__<actor>[__<mode>].png.

Left out: Boundary, Place Names (lines / labels) and the F.U.N.C. (former contestants) layer, whose pickups are placed at
random. The camera looks at the object from its front: the layer's yaw is the way the object faces (the "Front" arrow of
the spawner blueprints), so the camera stands in front and looks back. Points without a yaw are shot from +X.
In the game each shot first fires the crate / barrel / pylon spawners near its target (the mod's force-spawn), so the
objects are present even where the match did not spawn them. The shots are ordered as a route (nearest neighbour), so the player pawn only moves a short way between two shots.
The per-layer distance / angle are in LOOK below; adjust them and run the script again.
"""
import json
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MOD = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser(
    "~/.steam/steam/steamapps/common/TheCulling/Victory/Binaries/Win64/ue4ss/Mods/MapExporter")

SKIP = {"Boundary", "Place Names", "F.U.N.C. (former contestants)"}

DIST_SCALE = 1.8           # multiplies every distance below (the first test run was too close at 1.0)

# cluster = one shot for a row of neighbours: points of the layer closer than `link` uu (single linkage) with about the same
# yaw (+-yaw_tol degrees) and height (+-z_tol) share one shot, aimed at the middle of the row; a row is cut into pieces
# that are at most max_width uu wide. The shot file is named after the first locker + "__xN", the manifest lists all.
CLUSTER = dict(yaw_tol=15.0, z_tol=80.0, max_width=700.0)

# camera per layer: face = extra yaw (degrees) from the actor's X axis to the side that faces the player (from the
# blueprints: lockers, cabinets, fridge, toilet have their door / usable box on +X; the recycler and the med station on +Y;
# the dumpster opens towards -Y), dist = distance from the look-at point (uu, 100 = 1 m), pitch = degrees (negative looks down),
# lookZ = height of the look-at point above the object's position, fov = degrees, views = yaw offsets (degrees) added to the
# object's front direction (a dict entry dict(off, pitch, dist, lookZ, tag) is an extra shot with its own angle, saved as
# <name>__<tag>.png), noyaw_views = same for points without a yaw (the facing is unknown)
# clip = the camera is pulled in front of whatever blocks the line of sight to the object (line trace in the game, uu kept
# free in front of the obstacle; None = off), clear = where that trace starts, measured from the look-at point (uu, must
# be outside the object itself), complex = trace against the detailed collision (for foliage), doors = stall doors within that many uu of the object are opened before the shot
DEFAULT = dict(dist=350, pitch=-20, lookZ=60, fov=75, face=0, views=[0], noyaw_views=[0], clip=40, clear=80, doors=None, complex=False)
LOOK = {
    "Fridge": dict(dist=400, lookZ=100),
    "Medicine Cabinet": dict(dist=230, pitch=0, lookZ=45, fov=65, clear=40, cluster=dict(link=520)),
    "Locker (large)": dict(dist=400, lookZ=110, cluster=dict(link=230)),
    "Locker (small)": dict(dist=350, lookZ=90, cluster=dict(link=130)),
    "Toilet": dict(dist=300, pitch=-30, lookZ=60, doors=450, cluster=dict(link=260)),
    "Dumpster": dict(dist=500, lookZ=100, face=-90),
    "Blue Crate": dict(dist=300, pitch=-30, lookZ=40),
    "Green Crate": dict(dist=300, pitch=-30, lookZ=40),
    "Red Crate": dict(dist=300, pitch=-30, lookZ=40),
    "F.U.N.C. Container": dict(dist=300, pitch=-30, lookZ=50),
    "Exploding Barrel": dict(dist=300, pitch=-25, lookZ=60),
    "F.U.N.C. Recycler": dict(dist=450, lookZ=120, face=90),
    "Med Station": dict(dist=450, lookZ=120, face=90),
    "Weapon Spawn": dict(dist=300, pitch=-30, lookZ=50),
    "Gameshow Camera": dict(dist=600, lookZ=0),
    "Spawn Pod": dict(dist=900, lookZ=150),
    "Airdrop Pad": dict(dist=1200, pitch=-35, lookZ=0),
    "Gas Pylon": dict(dist=300, pitch=-25, lookZ=100, face=45, clear=100, clip=60, complex=True,
                 views=[0, dict(off=0, pitch=-80, dist=700, lookZ=0, tag="top")],
                 noyaw_views=[0, dict(off=0, pitch=-80, dist=700, lookZ=0, tag="top")]),
    "Loot Express": dict(dist=500, pitch=-30, lookZ=40),
    "Three Crate Monte": dict(dist=500, pitch=-30, lookZ=40),
    "Loot Pinata": dict(dist=600, lookZ=100),
    "The Chokening": dict(dist=500, lookZ=80),
    "Contestant 17": dict(dist=400, pitch=-5, lookZ=150, noyaw_views=[0, 90, 180, 270]),
}
PAWN_ABOVE = 8000          # the pawn hovers this far above the object: close enough to stream the area, far out of the shot


def angdiff(a, b):
    return abs((a - b + 180.0) % 360.0 - 180.0)


def cluster(points, link):
    """merge neighbouring points (same yaw and height) into rows; returns pseudo points with `members` and `half` (half width)"""
    n = len(points)
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(n):
        a = points[i]
        for j in range(i + 1, n):
            b = points[j]
            if (math.hypot(a["x"] - b["x"], a["y"] - b["y"]) <= link and abs(a["z"] - b["z"]) <= CLUSTER["z_tol"]
                    and angdiff(a.get("yaw", 0.0), b.get("yaw", 0.0)) <= CLUSTER["yaw_tol"] and ("yaw" in a) == ("yaw" in b)):
                parent[find(i)] = find(j)
    groups = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(points[i])
    out = []
    for g in groups.values():
        yaw = g[0].get("yaw")
        if yaw is not None:                                           # circular mean of the member yaws
            yaw = math.degrees(math.atan2(sum(math.sin(math.radians(q["yaw"])) for q in g),
                                          sum(math.cos(math.radians(q["yaw"])) for q in g)))
            lat = (-math.sin(math.radians(yaw)), math.cos(math.radians(yaw)))   # along the row = sideways of the facing
        else:
            lat = (0.0, 1.0)
        g.sort(key=lambda q: q["x"] * lat[0] + q["y"] * lat[1])
        pieces, cur = [], []
        for q in g:                                                    # cut long rows into pieces of at most max_width
            s0 = (cur[0]["x"] * lat[0] + cur[0]["y"] * lat[1]) if cur else 0.0
            if cur and q["x"] * lat[0] + q["y"] * lat[1] - s0 > CLUSTER["max_width"]:
                pieces.append(cur)
                cur = []
            cur.append(q)
        pieces.append(cur)
        for pc in pieces:
            s = [q["x"] * lat[0] + q["y"] * lat[1] for q in pc]
            q0 = dict(pc[0])
            q0["x"] = sum(q["x"] for q in pc) / len(pc)
            q0["y"] = sum(q["y"] for q in pc) / len(pc)
            q0["z"] = sum(q["z"] for q in pc) / len(pc)
            if yaw is not None:
                q0["yaw"] = yaw
            q0["members"] = [q.get("name", "") for q in pc]
            q0["half"] = (max(s) - min(s)) / 2.0
            if len(pc) > 1:
                q0["name"] = f"{pc[0].get('name', 'point')}__x{len(pc)}"
            out.append(q0)
    return out


def safe(s):
    return re.sub(r"[^A-Za-z0-9_.-]", "_", str(s))


def settle_for(dist):
    return 1200 if dist < 3000 else 2500 if dist < 15000 else 5000


def shot(slug, layer, base, p, mode):
    cfg = dict(DEFAULT, **LOOK.get(layer, {}))
    yaw = p.get("yaw")
    views = cfg["views"] if yaw is not None else cfg["noyaw_views"]
    plain = [v for v in views if not isinstance(v, dict)]
    out = []
    for view in views:
        v = view if isinstance(view, dict) else dict(off=view)     # a dict view overrides pitch / dist / lookZ and has a name tag
        off = v.get("off", 0)
        vpitch = v.get("pitch", cfg["pitch"])
        heading = (yaw if yaw is not None else 0.0) + cfg["face"] + off
        face = math.radians(heading)                                         # direction the camera stands in, seen from the object
        cam_yaw = heading + 180.0
        pitch = math.radians(vpitch)
        tx, ty, tz = p["x"], p["y"], p["z"] + v.get("lookZ", cfg["lookZ"])
        dist = v.get("dist", cfg["dist"]) * DIST_SCALE
        need = (p.get("half", 0.0) + 60.0) / math.tan(math.radians(cfg["fov"] / 2)) * 1.15      # the whole row must fit the picture
        dist = max(dist, need / max(math.cos(math.radians(vpitch)), 0.3))
        horiz = math.cos(pitch) * dist
        cam = (tx + math.cos(face) * horiz, ty + math.sin(face) * horiz, tz - math.sin(pitch) * dist)
        tag = f"__{v['tag']}" if v.get("tag") else (f"__v{off}" if len(plain) > 1 else "")
        name = f"{slug}__{base}" + (f"__{mode}" if mode else "") + tag + ".png"
        out.append(dict(name=name, layer=layer, actor=p.get("name", ""), members=p.get("members") or [p.get("name", "")],
                        x=p["x"], y=p["y"], z=p["z"], mode=mode,
                        cam=cam, rot=(vpitch, (cam_yaw + 180) % 360 - 180, 0.0), fov=cfg["fov"],   # yaw wrapped to -180..180
                        look=(tx, ty, tz), clip=cfg["clip"], clear=cfg["clear"], doors=cfg["doors"], complex=cfg["complex"]))
    return out


def route(shots):
    """nearest-neighbour order starting at the lowest X / Y corner"""
    left = list(shots)
    left.sort(key=lambda s: (s["x"], s["y"]))
    cur = left.pop(0)
    order = [cur]
    while left:
        j = min(range(len(left)), key=lambda i: (left[i]["x"] - cur["x"]) ** 2 + (left[i]["y"] - cur["y"]) ** 2 + (left[i]["z"] - cur["z"]) ** 2)
        cur = left.pop(j)
        order.append(cur)
    return order


def extras(s):
    out = ""
    if s.get("clip"):
        out += ", look = { X = %.1f, Y = %.1f, Z = %.1f }, clip = %d, clear = %d" % (*s["look"], s["clip"], s["clear"])
    if s.get("complex"):
        out += ", complex = true"
    if s.get("doors"):
        out += ", doors = %d" % s["doors"]
    return out


def lua(shots):
    lines = ["-- generated by Map/tools/build_object_shotlist.py - do not edit, run the script again", "local list = {"]
    prev = None
    for i, s in enumerate(shots):
        jump = 99999 if prev is None else math.dist((s["x"], s["y"]), (prev["x"], prev["y"]))
        settle = 6000 if prev is None else settle_for(jump)
        c = s["cam"]
        lines.append(
            '  { name = "%s", x = %.1f, y = %.1f, camPos = { X = %.1f, Y = %.1f, Z = %.1f }, '
            'camRot = { Pitch = %.2f, Yaw = %.2f, Roll = 0 }, fov = %.1f, settle = %d, pawn = { X = %.1f, Y = %.1f, Z = %.1f }%s },'
            % (s["name"], s["x"], s["y"], c[0], c[1], c[2], s["rot"][0], s["rot"][1], s["fov"], settle,
               s["x"], s["y"], s["z"] + PAWN_ABOVE, extras(s)))
        prev = s
    lines += ["}", "return list", ""]
    return "\n".join(lines)


def build(slug):
    data = os.path.join(ROOT, "maps", slug, "data")
    idx = json.load(open(os.path.join(data, "index.json")))
    normal, lightning, manifest, names, skipped = [], [], [], set(), []
    for e in idx:
        if e["name"] in SKIP or e.get("type") in ("line", "label"):
            continue
        mode = (e.get("modes") or [None])[0]
        base_slug = os.path.splitext(e["file"])[0]
        pts = []
        for p in json.load(open(os.path.join(data, e["file"]))):
            if "x" not in p or "y" not in p:
                continue
            if not p.get("z"):                                        # no height: the camera would end up underground
                skipped.append((e["name"], p.get("name")))
                continue
            pts.append(p)
        link = LOOK.get(e["name"], {}).get("cluster", {}).get("link")
        if link:
            n0 = len(pts)
            pts = cluster(pts, link)
            print(f"  {slug:7s} {e['name']}: {n0} points -> {len(pts)} shots (rows of neighbours merged)")
        for p in pts:
            base = safe(p.get("name") or "point")
            for s in shot(f"{slug}__{base_slug}", e["name"], base, p, mode if mode and mode != "normal" else None):
                n, k = s["name"], 2
                while s["name"] in names:                             # same actor name twice in a layer
                    s["name"] = n[:-4] + f"_{k}.png"
                    k += 1
                names.add(s["name"])
                (lightning if mode == "lightning" else normal).append(s)
    for suffix, lst in (("", normal), ("_lightning", lightning)):
        if not lst:
            continue
        lst = route(lst)
        with open(os.path.join(MOD, f"shotlist_{slug}{suffix}.lua"), "w") as f:
            f.write(lua(lst))
        manifest += [dict(file=s["name"], map=slug, layer=s["layer"], actor=s["actor"], actors=s["members"], x=s["x"], y=s["y"], z=s["z"],
                          list="lightning" if suffix else "normal") for s in lst]
        print(f"  {slug:7s} shotlist_{slug}{suffix}.lua: {len(lst)} shots")
    json.dump(manifest, open(os.path.join(MOD, f"shotlist_{slug}_manifest.json"), "w"), indent=0)
    for layer, name in skipped:
        print(f"  {slug}: skipped {layer} / {name}: no height in the data")


if not os.path.isdir(MOD):
    sys.exit(f"mod folder not found: {MOD}")
build("island")
build("prison")
