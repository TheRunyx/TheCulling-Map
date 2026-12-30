#!/usr/bin/env python3
"""Write crate spawn chances from TheCulling_CrateChances.csv into the crate layers.

Each crate point is matched to a CSV row by its X/Y position. The point gets a "chance" field ({"normal": ..., "lightning": ...}, keyed by the
mode ids in maps.json) and one info line "Spawn Chance: {chance}" before the
"F.U.N.C. requirement" line (or before "Level:" when a crate has none). The viewer
fills {chance} with the value for the selected mode. Running it again replaces
the old chance line.

The indoor green spawners (CrateSpawner_Bunkers) are not in the FModel layer
extract, so any CSV row of that class without a matching point is added to
crate_green.json. Yaw and tags come from TheCulling_CrateSpawns.csv next to the
chances CSV.

Exploding barrels and F.U.N.C. containers get their chances the same way from
TheCulling_BarrelChances.csv next to the crate CSV, when it exists. The three
exploding-barrel markers with the F.U.N.C. spawner class show "never spawns"
(nothing appears there in the game).

Usage: python3 -I tools/add_crate_chances.py <CrateChances.csv> [data_dir]
"""
import csv
import json
import sys
from pathlib import Path

PREFIXES = ("Normal Mode:", "Lightning Round:", "Spawn Chance:")


def pct(v):
    f = float(v)
    return f"{f:g} %"


ALT_NOTE = {
    "CrateSpawner_Exterior": "if only exterior spawners count",
    "CrateSpawner_Bunkers": "if indoor crates use the 50 % extra-crate chance",
}


def chance(main, alt, used, cls):
    if used != "yes" or not main:
        return "not used in this mode"
    s = pct(main)
    if alt and float(alt) != float(main):
        s += f" ({pct(alt)} {ALT_NOTE.get(cls, 'alternative estimate')})"
    return s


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
        if s.get("tags"):
            info.append("Tags: " + s["tags"])
        info.append("Level: " + r["level"])
        points.append({
            "name": r["name"],
            "class": "CrateSpawner_Bunkers_C",
            "x": x, "y": y, "z": float(r["z_cm"]),
            "yaw": float(s["yaw"]) if s.get("yaw") else 0.0,
            "info": " | ".join(info),
        })
        added += 1
    return added


def main():
    csv_path = Path(sys.argv[1])
    data = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).resolve().parent.parent / "maps/island/data"
    rows = list(csv.DictReader(csv_path.open(newline="")))

    jobs = [(rows, ("crate_blue.json", "crate_green.json", "crate_red.json"))]
    barrel_csv = csv_path.with_name("TheCulling_BarrelChances.csv")
    if barrel_csv.exists():
        jobs.append((list(csv.DictReader(barrel_csv.open(newline=""))), ("barrels_exploding.json", "containers_func.json")))

    for job_rows, names in jobs:
        for name in names:
            path = data / name
            points = json.loads(path.read_text())
            if name == "crate_green.json":
                added = add_indoor_green(points, job_rows, csv_path.with_name("TheCulling_CrateSpawns.csv"))
                print(f"{name}: added {added} indoor spawners")
            missing = 0
            for p in points:
                row = find(job_rows, p["x"], p["y"])
                if row is None:
                    missing += 1
                    continue
                lines = [l.strip() for l in p.get("info", "").split("|")]
                lines = [l for l in lines if l and not l.startswith(PREFIXES)]
                # the export has one broken tag list ("Tags: (, HotelV1"); drop stray "(" / "," / ")" around the tags
                lines = [("Tags: " + l[5:].strip(" (),")) if l.startswith("Tags:") else l for l in lines]
                cls = row["spawner_class"]
                p["chance"] = {
                    "normal": chance(row["classic_pct"], row.get("classic_pct_alt_green"), row["in_classic"], cls),
                    "lightning": chance(row["lightning_pct_if_same_count"], row.get("lightning_pct_alt_green"), row["in_lightning"], cls),
                }
                if name == "barrels_exploding.json" and p.get("class") == "CrateSpawner_FUNC_C":
                    # three Hazard_ExplodingBarrel actors with the F.U.N.C. spawner class: nothing appears there in the game
                    p["chance"] = {"normal": "never spawns", "lightning": "never spawns"}
                at = next((i for i, l in enumerate(lines) if l.startswith(("F.U.N.C.", "Level:"))), len(lines))
                p["info"] = " | ".join(lines[:at] + ["Spawn Chance: {chance}"] + lines[at:])
            path.write_text(json.dumps(points, indent=0))
            print(f"{name}: {len(points) - missing}/{len(points)} matched")

if __name__ == "__main__":
    main()
