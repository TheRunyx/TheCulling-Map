#!/usr/bin/env python3
"""Write crate spawn chances from TheCulling_CrateChances.csv into the crate layers.

Each crate point is matched to a CSV row by its X/Y position. Green crates get their chance from green_model() (per building,
see the comment above it); a green crate that can never spawn also gets "never": true (the viewer draws a red X on its icon)
and a "Never spawns: <reason>" info line. The point gets a "chance" field ({"normal": ..., "lightning": ...}, keyed by the
mode ids in maps.json) and one info line "Spawn Chance: {chance}" before the
"F.U.N.C. requirement" line (or at the end when a crate has none). The viewer
fills {chance} with the value for the selected mode. Running it again replaces
the old chance line.

The indoor green spawners (CrateSpawner_Bunkers) are not in the FModel layer
extract, so any CSV row of that class without a matching point is added to
crate_green.json. Yaw comes from TheCulling_CrateSpawns.csv next to the
chances CSV.

Exploding barrels and F.U.N.C. containers get their chances the same way from
TheCulling_BarrelChances.csv next to the crate CSV, when it exists. The three
Hazard_ExplodingBarrel53/67/75 actors on the Island have the F.U.N.C. spawner class, so they
are F.U.N.C. containers (containers_func.json), not barrels.

LootContainer_Bunkers43 (hotel) is listed as a green crate that never spawns, see NEVER_SPAWNS.
The green crate behind the red door (LootContainerParent_Bunkers2_462, level RedDoor) is a fixed container,
not a spawner. It is not in the CSV and was added to crate_green.json by hand; this script leaves it alone.

Usage: python3 -I tools/add_crate_chances.py <CrateChances.csv> [data_dir]
"""
import csv
import json
import sys
from pathlib import Path

PREFIXES = ("Normal Mode:", "Lightning Round:", "Spawn Chance:")


# Island, hotel (Dynamic_N_Hotel_v1): the export holds a red crate spawner class here, but the community map
# (tc.womble.ro) lists it as a green crate that can never spawn (a red crate placed with a green crate spawner; the red
# pass ignores it). It is kept in crate_green.json and shown as "never spawns".
NEVER_SPAWNS = "LootContainer_Bunkers43"


def pct(v):
    f = float(v)
    return f"{f:g} %"


# Green crates (read from the game's Blueprints, see TheCulling_CrateSpawner_Analysis.md):
#   * exterior spawners (CrateSpawner_Exterior): once at match start the game shuffles all of them and uses the first
#     GreenCratesToSpawn (12), so every one has 12 / M (M = exterior spawners in the mode: Island 65 = 18.5 %, Prison 29 = 41.4 %);
#   * indoor spawners (CrateSpawner_Bunkers): every building (= spawners sharing a building tag that the game's loot manager
#     knows) rolls once with ChanceOfAdditionalGreenCratesInBuildings (50 %) and, when it wins, spawns ONE crate at a random
#     spawner of the building: 50 % / n for each of the building's n spawners;
#   * a bunker spawner whose tag is not a building the manager knows is never picked: "never spawns".
# Blue, red, barrels and F.U.N.C. keep the plain value of the CSV.
GREEN_COUNT = 12
BUILDING_CHANCE = 50
NEVER_PREFIX = "Never spawns:"
NOT_A_TAG = {"bunkerbox", "none"}            # class default tag / FName None: no building
MODES = (("normal", "in_classic"), ("lightning", "in_lightning"))


def pct1(f):
    return f"{round(f, 1):g} %"


def chance(main, alt, used, cls):
    """plain value for blue / red / barrels / F.U.N.C. (green crates use green_model)"""
    if used != "yes" or not main:
        return "not used in this mode"
    return pct(main)


def green_model(rows, tags_of, unmatched=(), untagged_reason=""):
    """{id(row): {"normal": text, "lightning": text, "never": reason or ""}} for every green spawner row of one map.
    tags_of(row) = the row's tags; unmatched = building tags (lower case) the game's loot manager does not know;
    untagged_reason = why a spawner without a building tag never spawns."""
    green = [r for r in rows if r["spawner_class"] in ("CrateSpawner_Exterior", "CrateSpawner_Bunkers")]
    building, never = {}, {}
    for r in green:
        if r["spawner_class"] != "CrateSpawner_Bunkers":
            continue
        tags = [t for t in tags_of(r) if t.lower() not in NOT_A_TAG]
        ok = [t.lower() for t in tags if t.lower() not in unmatched]
        if ok:
            building[id(r)] = ok[0]
        elif tags:
            never[id(r)] = f"the game picks building crates by the building's tag, and this crate's tag (`{tags[0]}`) is not one of the buildings it rolls for, so it is never picked."
        else:
            never[id(r)] = untagged_reason
    out = {}
    for r in green:
        m = {"never": never.get(id(r), "")}
        for mode, flag in MODES:
            used = [q for q in green if q[flag] == "yes"]
            if id(r) in never:
                m[mode] = "never spawns"
            elif r[flag] != "yes":
                m[mode] = "not used in this mode"
            elif r["spawner_class"] == "CrateSpawner_Exterior":
                n = sum(1 for q in used if q["spawner_class"] == "CrateSpawner_Exterior")
                m[mode] = f"{pct1(100 * min(GREEN_COUNT, n) / n)} ({GREEN_COUNT} of the {n} outdoor spawners are picked)"
            else:
                n = sum(1 for q in used if building.get(id(q)) == building[id(r)])
                m[mode] = pct1(BUILDING_CHANCE / n) + (f" (the building gets one crate with {BUILDING_CHANCE} %, at one of its {n} spawners)" if n > 1 else "")
        out[id(r)] = m
    return out


def apply_chance(p, row, model):
    """Write "chance" (+ "never", the "Never spawns:" line, "Spawn Chance: {chance}") into the point p of the CSV row."""
    m = model.get(id(row))
    cls = row["spawner_class"]
    if m:
        p["chance"] = {"normal": m["normal"], "lightning": m["lightning"]}
    else:
        p["chance"] = {
            "normal": chance(row["classic_pct"], None, row["in_classic"], cls),
            "lightning": chance(row["lightning_pct_if_same_count"], None, row["in_lightning"], cls),
        }
    p.pop("never", None)
    if p["name"] == NEVER_SPAWNS:                     # its own text already explains why
        p["chance"] = {"normal": "never spawns", "lightning": "never spawns"}
        p["never"] = True
    lines = [l.strip() for l in p.get("info", "").split("|")]
    lines = [l for l in lines if l and not l.startswith(PREFIXES + (NEVER_PREFIX,))]
    if m and m["never"]:
        p["never"] = True
        # older community texts call these crates rare or maybe impossible; they are impossible
        lines = [l for l in lines if "absurdly low spawn rate" not in l and "may be impossible to spawn" not in l]
        at = next((i for i, l in enumerate(lines) if l.startswith("F.U.N.C.")), len(lines))
        lines.insert(at, f"{NEVER_PREFIX} {m['never']}")
    at = next((i for i, l in enumerate(lines) if l.startswith("F.U.N.C.")), len(lines))
    p["info"] = " | ".join(lines[:at] + ["Spawn Chance: {chance}"] + lines[at:])


def find(rows, x, y):
    return next((r for r in rows
                 if abs(float(r["x_cm"]) - x) < 1 and abs(float(r["y_cm"]) - y) < 1), None)


def add_indoor_green(points, rows, spawns_path):
    spawns = list(csv.DictReader(spawns_path.open(newline=""))) if spawns_path.exists() else []
    added = 0
    for r in rows:
        if r["spawner_class"] != "CrateSpawner_Bunkers":
            continue
        x, y = float(r["x_cm"]), float(r["y_cm"])
        if any(abs(p["x"] - x) < 1 and abs(p["y"] - y) < 1 for p in points):
            continue
        s = find(spawns, x, y) or {}
        info = ["Green Crate"]
        points.append({
            "name": r["name"],
            "class": "CrateSpawner_Bunkers_C",
            "x": x, "y": y, "z": float(r["z_cm"]),
            "yaw": float(s["yaw"]) if s.get("yaw") else 0.0,
            "info": " | ".join(info),
        })
        added += 1
    return added


# Island: the three bunker spawners of Dynamic_SW3 carry the tag `s`, the manager expects `SW3` (they show no tag in the CSV)
ISLAND_UNTAGGED = "the game picks building crates by the building's tag, and this crate's tag is a typo (`s` instead of `SW3`), so it is never picked."


def main():
    csv_path = Path(sys.argv[1])
    data = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).resolve().parent.parent / "maps/island/data"
    rows = list(csv.DictReader(csv_path.open(newline="")))
    spawns_path = csv_path.with_name("TheCulling_CrateSpawns.csv")
    spawns = list(csv.DictReader(spawns_path.open(newline=""))) if spawns_path.exists() else []
    model = green_model(rows, lambda r: (find(spawns, float(r["x_cm"]), float(r["y_cm"])) or {}).get("tags", "").split(),
                        untagged_reason=ISLAND_UNTAGGED)

    jobs = [(rows, ("crate_blue.json", "crate_green.json", "crate_red.json"), model)]
    barrel_csv = csv_path.with_name("TheCulling_BarrelChances.csv")
    if barrel_csv.exists():
        jobs.append((list(csv.DictReader(barrel_csv.open(newline=""))), ("barrels_exploding.json", "containers_func.json"), {}))

    for job_rows, names, job_model in jobs:
        for name in names:
            path = data / name
            points = json.loads(path.read_text())
            if name == "crate_green.json":
                added = add_indoor_green(points, job_rows, spawns_path)
                print(f"{name}: added {added} indoor spawners")
            missing = 0
            for p in points:
                row = find(job_rows, p["x"], p["y"])
                if row is None:
                    missing += 1
                    continue
                apply_chance(p, row, job_model)
            path.write_text(json.dumps(points, indent=0))
            print(f"{name}: {len(points) - missing}/{len(points)} matched")


if __name__ == "__main__":
    main()
