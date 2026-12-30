#!/usr/bin/env python3
"""Build the Events layer of both maps from the event level files of the FModel export.

  python3 -I tools/build_event_layers.py [FModel Maps folder]      (run from the viewer folder)

Each event is a streaming sub-level (Maps/<map>/Event*.json) that the level script loads when the event is picked
(Gameplay6_C: one from EarlyEventLevelName, one from LateEventLevelName). The sub-levels have no level transform, so
the actor positions in them are world positions. Only actors you can see in the world become markers:
  * Loot Express      Event1_Rooftops   CrateSpawner_RandoAirDrop_C (rooftop crates)
  * Three Crate Monte Event1_TripleBox  CrateSpawner_RandoCenterRing_C
  * Loot Pinata       Event1_LootPinata LootPinata_C
  * The Chokening     Event1_GasButton  BP_KillSwitch_C (the button)
Grab My Package (Event1_Gameplay1) uses a random existing airdrop pad, Gold Rush (Event1_GoldBox) a manager at the
origin, 420 and Blood Moon have no placed objects, so they get no markers.
Writes one layer file per event (maps/<map>/data/events_<slug>.json), lists them in maps/<map>/data/index.json under
their own category "Events" (replacing the old single events.json layer; placed after Gas Pylon when new), and
copies the icon (HUD ObjectiveIcon.svg) and the event logos (Content/Logos, trimmed) to icons/.
"""
import json
import os
import sys

from PIL import Image

MAPS = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser(
    "~/.local/share/FModel/Output/Exports/Victory/Content/Maps")
CONTENT = os.path.dirname(MAPS)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# level file -> (title, actor class, logo file, slug)
EVENTS = {
    "Event1_Rooftops": ("Loot Express", "CrateSpawner_RandoAirDrop_C", "LootExpress", "loot_express"),
    "Event1_TripleBox": ("Three Crate Monte", "CrateSpawner_RandoCenterRing_C", "ThreeCrateMonte", "three_crate_monte"),
    "Event1_LootPinata": ("Loot Pinata", "LootPinata_C", "LootPinata", "loot_pinata"),
    "Event1_GasButton": ("The Chokening", "BP_KillSwitch_C", "TheChokening", "the_chokening"),
}
CATEGORY = "Events"          # own category in the layer panel; every event is its own layer in it


def entry(file, title):
    return {"file": file, "name": title, "single": True, "color": "#fff000", "category": CATEGORY,
            "icon": "icons/hud_objective.svg", "iconSize": 24}


def load(path):
    return json.load(open(path))


def logo(name, slug):
    """trim the transparent border, scale to 200 px wide"""
    dst = os.path.join(ROOT, "icons", f"event_{slug}.png")
    im = Image.open(os.path.join(CONTENT, "Logos", name + ".png")).convert("RGBA")
    im = im.crop(im.getchannel("A").getbbox())
    im.resize((200, round(im.height * 200 / im.width)), Image.LANCZOS).save(dst, optimize=True)
    return "icons/" + os.path.basename(dst)


def pools(folder):
    for o in load(os.path.join(MAPS, folder, "Gameplay.json")):
        if o.get("Name") == "Default__Gameplay6_C":
            p = o["Properties"]
            return p.get("EarlyEventLevelName", []), p.get("LateEventLevelName", [])
    return [], []


def actors(path, cls):
    """root component location/yaw of every actor of class cls"""
    d = load(path)
    out = []
    for a in d:
        if a.get("Type") != cls:
            continue
        ref = (a.get("Properties") or {}).get("RootComponent") or {}
        root = ref.get("ObjectName", "'.DefaultSceneRoot'").rstrip("'").rsplit(".", 1)[1]
        name = a["Name"]
        comp = next((o for o in d if o.get("Name") == root and
                     str((o.get("Outer") or {}).get("ObjectName", "")).endswith(f".{name}'")), None)
        if comp is None:
            comp = next((o for o in d if o.get("Name") == root and o.get("Outer") == name), {})
        rc = comp.get("Properties") or {}
        loc, rot = rc.get("RelativeLocation") or {}, rc.get("RelativeRotation") or {}
        q = {"name": name, "class": cls, "x": loc.get("X", 0.0), "y": loc.get("Y", 0.0), "z": loc.get("Z", 0.0)}
        if rot.get("Yaw"):
            q["yaw"] = rot["Yaw"]
        out.append(q)
    return out


def build(slug, folder):
    early, late = pools(folder)
    data = os.path.join(ROOT, "maps", slug, "data")
    ip = os.path.join(data, "index.json")
    idx = load(ip)
    entries = []                                  # one index entry per event, in EVENTS order
    for level, (title, cls, logo_name, lslug) in EVENTS.items():
        path = os.path.join(MAPS, folder, level + ".json")
        if not os.path.exists(path):
            continue
        pool = "early" if level in early else "late" if level in late else "not in the pool (debug)"
        lines = [title, "Level: " + level]
        img = logo(logo_name, lslug)
        found = actors(path, cls)
        for q in found:
            q.update(info=" | ".join(lines), logo=img)
        print(f"  {slug:7s} {title:18s} {len(found)} marker(s)  pool={pool}")
        if found:
            file = f"events_{lslug}.json"
            json.dump(found, open(os.path.join(data, file), "w"), indent=0)
            entries.append(entry(file, title))
    # replace every earlier events*.json entry (incl. the old single "Events" layer) by the per-event ones,
    # placed where the first of them was (default: after Gas Pylon)
    old = os.path.join(data, "events.json")
    if os.path.exists(old):
        os.remove(old)
    at = next((i for i, e in enumerate(idx) if e["file"].startswith("events")), None)
    if at is None:
        at = next((i + 1 for i, e in enumerate(idx) if e["name"] == "Gas Pylon"), len(idx))
    idx = [e for e in idx if not e["file"].startswith("events")]
    idx[at:at] = entries
    json.dump(idx, open(ip, "w"), indent=1)
    print("  Events category:", ", ".join(e["name"] for e in entries))


src = os.path.join(CONTENT, "uiresources/hud/images/ObjectiveIcon.svg")
open(os.path.join(ROOT, "icons/hud_objective.svg"), "w").write(open(src).read())
build("island", "Jungle")
build("prison", "Jungle2")
