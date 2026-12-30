#!/usr/bin/env python3
"""FINISHED - the descriptions in maps/island/data/*.json are done and partly edited by hand. Running this again overwrites those
fields from tc.womble.ro and the rules below, so only run it to rebuild the data from scratch (after build_*_layers.py).

Write the location descriptions of tc.womble.ro into the info of the crates, exploding barrels and F.U.N.C. containers of the Island.

  python3 -I tools/build_descriptions.py [page.html]       (run from the viewer folder)

tc.womble.ro embeds all its pins (category, description, notes, position in percent of its map image) in the page. The
script downloads the page (or reads a saved copy), converts the pin positions with the Island's own map.json (its map image is
the same one; a small scale / offset left over is fitted), pairs every pin one-to-one with the nearest point of the
matching layer (Hungarian method, per category) and puts the text and the notes of each pin into the "info" of the paired point
(maps/island/data/<layer>.json), as lines after the title / Group and before "Spawn Chance:". The viewer shows them in
the info banner. Rerunning replaces the lines of an earlier run. Spelling and grammar mistakes of the original are corrected on the way: the
exact replacements are listed in CORRECTIONS / GENERIC below and printed on every run (original -> corrected, with the
number of pins). Pins that are not about an object (the joke pin about a gas pylon) are skipped. Our points without a pin
get nothing, except the barrels that stand right next to a pin of the same group (the three barrels in front of the red door).
"""
import json
import math
import os
import re
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
URL = "https://tc.womble.ro/"
MAP = "island"
LAYERS = {"green-crate": "crate_green", "red-crate": "crate_red", "red-barrel": "barrels_exploding", "func-barrel": "containers_func"}
SKIP = ("Not actually an explosive barrel",)       # a pin about a gas pylon that looks like a barrel
SHARE_RADIUS = 800                                  # unpaired barrel this close to a paired pin of the same layer shares its text

# Exact replacements (original text -> corrected text). Anything else is used as it is.
CORRECTIONS = {
    # descriptions
    "On the top of the gas station roof, you need to jump to this platform": "On top of the gas station roof. You need to jump to this platform.",
    "On top of the building, in the corner. This FUNC barrel and be collected from inside the building by looking up at the corner near the large lockers":
        "On top of the building, in the corner. This FUNC barrel can be collected from inside the building by looking up at the corner near the large lockers.",
    "On top of the building. You need to jump from the south cliffs to get this barrel": "On top of the building. You need to jump from the south cliffs to get this barrel.",
    "In front of the \"Red Door\" there are 3 spawns very close together, any number of these can spawn, or none at all!":
        "In front of the \"Red Door\" there are 3 spawns very close together. Any number of these can spawn, or none at all!",
    "In the middle of the the small strip of land between rivers": "In the middle of the small strip of land between rivers",
    "Of the edge of the cliff": "On the edge of the cliff",
    "Of the cliff above the cave": "On the cliff above the cave",
    "On a small rock jump over the river": "On a small rock; jump over the river",
    "On the top most level of the building": "On the topmost level of the building",
    "On the top most roof of the building closer to the front": "On the topmost roof of the building closer to the front",
    "On the top most roof up the extra stairs": "On the topmost roof up the extra stairs",
    "Top most floor inside the dome": "Topmost floor inside the dome",
    "Bottom most floor in the middle of the room": "Bottommost floor in the middle of the room",
    "By the rivers edge": "By the river's edge",
    "In a dirt patch on the rivers edge": "In a dirt patch on the river's edge",
    "In the 3rd smallest building in the bathroom stall.": "In the bathroom stall of the 3rd smallest building.",
    "On the 2nd from bottom floor, in the back corner": "On the 2nd floor from the bottom, in the back corner",
    "Near the lake, close to the yellow barrier laser and masked remains Easter egg": "Near the lake, close to the yellow barrier laser and the masked remains Easter egg",
    "Near the entrance to labs, close to the fence": "Near the entrance to Labs, close to the fence",
    "Near a rock between Recreation center and survival station": "Near a rock between Recreation Center and Survival Station",
    "On top of airport": "On top of the airport",
    "On the rock near arena": "On the rock near the arena",
    "On top, above the sell machine, on the passway": "On top, above the sell machine, on the passageway",
    "On the cliff nearby the drop pad": "On the cliff near the drop pad",
    "Nearby a tall tree close to the airdrop pad": "Near a tall tree close to the airdrop pad",
    "Nearby the barrier generator and a large rock": "Near the barrier generator and a large rock",
    "On the hill nearby a large rock formation": "On the hill near a large rock formation",
    "First floor in the corner closest the health machine": "First floor in the corner closest to the health machine",
    # the crate lies in the jungle between all three places (checked in game)
    "In the jungle between Labs and Survival Station": "In the jungle between Labs, North Survival Station and Medical Station",
    "In the mouth to the large cave": "In the mouth of the large cave",
    "Inside sewers tunnel": "Inside the sewer tunnels",
    # notes
    "The current map layout is old, this is aproximate location.": "The current map layout is old; this is an approximate location.",
    "This crate, as with all the crates in mini sewers have an absurdly low spawn rate. If you ever see it in game, you just wasted 10 years worth of good luck! "
    "Please take a screenshot and send it to @Edpon in the Revival Discord to feature your finding on this map!":
        "This crate, like all the crates in the Mini Sewers, has an absurdly low spawn rate. If you ever see it in game, you just wasted 10 years' worth of good luck!",
    "This crate can be opened by exploding the nearby fire extinguisher": "This crate can be opened by exploding the nearby fire extinguisher.",
    "This crate can by opened by exploding the nearby fire extinguisher": "This crate can be opened by exploding the nearby fire extinguisher.",
    "Any combination of these barrels can open the red door if they explode": "Any combination of these barrels can open the red door if they explode.",
    "This particular location is well hidden due to the rock's elevation": "This particular location is well hidden due to the rock's elevation.",
}
# Replacements that apply to every text (regex, replacement, what it fixes)
GENERIC = [
    (r"\bBesides\b", "Beside", "\"Besides\" (= in addition) used for \"next to\""),
    (r"\bbesides\b", "beside", "\"besides\" (= in addition) used for \"next to\""),
    (r"\bair ?p[oa]d\b", "airdrop pad", "\"airpod\" / \"airpad\" / \"air pad\" -> the game's name \"airdrop pad\""),
]

# Old community names of places -> the names of the game (Region Name of the MapRegionMarker_C actors in Jungle_P.json, see
# maps/island/data/place_names.json). Applied after the corrections above.
PLACES = [
    (r"\bSwamp House\b", "Old Barracks"),
    (r"\bBath House\b", "North Survival Station"),
    (r"\bOutpost\b", "New Barracks"),
    (r"\blong corridor\b", "Mountain Pass"),
    (r"\bWater Treatment (North|South)\b", r"\1 Water Treatment"),
    (r"\bnear Radio Station\b", "near the Radio Tower"),
    (r"\bthe radio station\b", "the Radio Tower"),
    (r"\bmedical station\b", "Medical Station"),
    (r"\bRecreation Center\b", "Culcast Recreation"),
]
# "Survival Station" alone is one of three places in the game; the nearest one to the pin is meant
STATIONS = {"North Survival Station": (-32180, -26240), "South Survival Station": (5705, 11955), "Medical Station": (-11805, -4230)}
SURVIVAL = r"(?<!North )(?<!South )\bSurvival Station\b"
# "between <place> and Survival Station": the station whose line from <place> passes closest to the pin
BETWEEN = {"Labs": (-40206, -6667), "Culcast Recreation": (-45415, -24400)}


def seg_dist(pt, a, b):
    ax, ay, bx, by = a[0], a[1], b[0], b[1]
    dx, dy = bx - ax, by - ay
    k = max(0, min(1, ((pt[0] - ax) * dx + (pt[1] - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(pt[0] - (ax + k * dx), pt[1] - (ay + k * dy))


def base(text):
    """text of a pin after the exact corrections and the generic ones (no place names)"""
    text = text.strip()
    fixed = CORRECTIONS.get(text, text)
    for rx, rep, _ in GENERIC:
        fixed = re.sub(rx, rep, fixed)
    return fixed


def fetch(path):
    if path:
        return open(path, encoding="utf-8").read()
    req = urllib.request.Request(URL, headers={"User-Agent": "culling-map-build/1.0"})
    return urllib.request.urlopen(req, timeout=60).read().decode("utf-8")


def hungarian(cost):
    """min-cost assignment, rows <= columns; returns {row: column}"""
    n, m = len(cost), len(cost[0])
    INF = float("inf")
    u, v, p, way = [0.0] * (n + 1), [0.0] * (m + 1), [0] * (m + 1), [0] * (m + 1)
    for i in range(1, n + 1):
        p[0], j0 = i, 0
        minv, used = [INF] * (m + 1), [False] * (m + 1)
        while True:
            used[j0] = True
            i0, delta, j1 = p[j0], INF, 0
            for j in range(1, m + 1):
                if not used[j]:
                    cur = cost[i0 - 1][j - 1] - u[i0] - v[j]
                    if cur < minv[j]:
                        minv[j], way[j] = cur, j0
                    if minv[j] < delta:
                        delta, j1 = minv[j], j
            for j in range(m + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while j0:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
    return {p[j] - 1: j - 1 for j in range(1, m + 1) if p[j]}


def main():
    html = fetch(sys.argv[1] if len(sys.argv) > 1 else None)
    m = re.search(r'<script data-page="app" type="application/json">(.*?)</script>', html, re.S)
    pins = [p for p in json.loads(m.group(1))["props"]["pins"] if p["category"] in LAYERS and not p["description"].startswith(SKIP)]
    cfg = json.load(open(os.path.join(ROOT, "maps", MAP, "map.json")))
    W, H, a = cfg["imageWidth"], cfg["imageHeight"], cfg["affine"]
    data = {c: json.load(open(os.path.join(ROOT, "maps", MAP, "data", f + ".json"))) for c, f in LAYERS.items()}

    def raw_world(p):                                   # pin percent -> world with the map image of this viewer
        return (p["x"] / 100 * W - a[2]) / a[0], (p["y"] / 100 * H - a[5]) / a[4]

    # fit  world = s * raw + t  (per axis) by repeated nearest-neighbour pairing
    sx = sy = 1.0
    tx = ty = 0.0
    for _ in range(8):
        xs, ys, X, Y = [], [], [], []
        for c in LAYERS:
            pts = data[c]
            for p in (q for q in pins if q["category"] == c):
                rx, ry = raw_world(p)
                px, py = rx * sx + tx, ry * sy + ty
                b = min(pts, key=lambda q: (q["x"] - px) ** 2 + (q["y"] - py) ** 2)
                if math.hypot(b["x"] - px, b["y"] - py) < 2500:
                    xs.append(rx), ys.append(ry), X.append(b["x"]), Y.append(b["y"])

        def fit(u, v):
            mu, mv = sum(u) / len(u), sum(v) / len(v)
            s = sum((p - mu) * (q - mv) for p, q in zip(u, v)) / sum((p - mu) ** 2 for p in u)
            return s, mv - s * mu
        (sx, tx), (sy, ty) = fit(xs, X), fit(ys, Y)
    print(f"map fit: x scale {sx:.4f}, offset {tx:.0f}; y scale {sy:.4f}, offset {ty:.0f} (from {len(xs)} pairs)")

    used = {}                                           # correction -> number of pins
    generic = {}

    places = {}                                         # (text before, text after) -> number of pins
    variants = set()                                    # every text a run may have written (all three stations), so a rerun removes the lines of older runs

    def clean(text, xy):
        text = text.strip()
        variants.update(re.sub(r"\bSurvival Station\b", s, text) for s in STATIONS)       # what older runs may have written for this text
        fixed = CORRECTIONS.get(text, text)
        if fixed != text:
            used[text] = used.get(text, 0) + 1
        for rx, rep, why in GENERIC:
            new = re.sub(rx, rep, fixed)
            if new != fixed:
                generic[why] = generic.get(why, 0) + 1
                fixed = new
        before = fixed
        for rx, rep in PLACES:
            fixed = re.sub(rx, rep, fixed)
        if re.search(SURVIVAL, fixed):
            variants.update(re.sub(SURVIVAL, s, fixed) for s in STATIONS)
            m = re.search(r"between (Labs|Culcast Recreation) and " + SURVIVAL, fixed)
            if m:
                near = min(STATIONS, key=lambda s: seg_dist(xy, BETWEEN[m.group(1)], STATIONS[s]))
            else:
                near = min(STATIONS, key=lambda s: math.hypot(STATIONS[s][0] - xy[0], STATIONS[s][1] - xy[1]))
            fixed = re.sub(SURVIVAL, near, fixed)
        if fixed != before:
            places[(before, fixed)] = places.get((before, fixed), 0) + 1
        return fixed

    out = {}
    layers = {}

    def key(layer, q):                                  # same key as script.js / build_shots.py: name, plus "@X,Y" when the layer has more points of that name
        dup = sum(1 for r in data[next(k for k, v in LAYERS.items() if v == layer)] if r["name"] == q["name"]) > 1
        return f"{layer}/{q['name']}" + (f"@{math.floor(q['x'] + 0.5)},{math.floor(q['y'] + 0.5)}" if dup else "")

    for c, layer in LAYERS.items():
        pts = data[c]
        ps = [p for p in pins if p["category"] == c]
        wp = lambda p: (raw_world(p)[0] * sx + tx, raw_world(p)[1] * sy + ty)
        if len(ps) <= len(pts):
            cost = [[math.hypot(wp(p)[0] - q["x"], wp(p)[1] - q["y"]) for q in pts] for p in ps]
            pairs = [(ps[i], pts[j], cost[i][j]) for i, j in hungarian(cost).items()]
        else:
            cost = [[math.hypot(wp(p)[0] - q["x"], wp(p)[1] - q["y"]) for p in ps] for q in pts]
            pairs = [(ps[j], pts[i], cost[i][j]) for i, j in hungarian(cost).items()]
        pairs = [x for x in pairs if x[2] < 2500]
        paired = {id(q) for _, q, _ in pairs}
        for p, q, d in pairs:
            notes = []
            for n in p.get("notes") or []:
                notes += [clean(part, wp(p)) for part in re.split(r"(?:\r?\n){2,}", n) if part.strip()]
            out[key(layer, q)] = {"text": clean(p["description"], wp(p)), "notes": notes}
        shared = 0
        for q in pts:                                   # unpaired points right next to a paired one share its text (barrels in front of the red door)
            if id(q) in paired:
                continue
            near = min(pairs, key=lambda x: math.hypot(x[1]["x"] - q["x"], x[1]["y"] - q["y"]), default=None)
            if near and math.hypot(near[1]["x"] - q["x"], near[1]["y"] - q["y"]) < SHARE_RADIUS and "spawns very close together" in near[0]["description"]:
                out[key(layer, q)] = dict(out[key(layer, near[1])])
                shared += 1
        none = [q["name"] for q in pts if key(layer, q) not in out]
        layers[layer] = pts
        print(f"{layer}: {len(ps)} pins, {len(pts)} points, {len(pairs)} paired, {shared} shared, no text for {len(none)} {none[:4]}")
    # every text of this run (also the originals) is a line an earlier run may have written: those are removed before the new ones go in
    known = {x for pin in pins for x in [pin["description"].strip()] + [s.strip() for n in pin.get("notes") or [] for s in re.split(r"(?:\r?\n){2,}", n)]}
    known |= variants | {base(x) for x in known} | {line for v in out.values() for line in [v["text"]] + v["notes"]}
    for c, layer in LAYERS.items():
        for q in layers[layer]:
            d = out.get(key(layer, q))
            lines = [l for l in (q.get("info") or "").split(" | ") if l and l not in known]
            if d:
                at = next((i for i, l in enumerate(lines) if l.startswith(("Spawn Chance:", "F.U.N.C."))), len(lines))
                lines[at:at] = [d["text"]] + d["notes"]
            if lines:
                q["info"] = " | ".join(lines)
            else:
                q.pop("info", None)
        with open(os.path.join(ROOT, "maps", MAP, "data", layer + ".json"), "w", encoding="utf-8") as f:
            json.dump(layers[layer], f, indent=0)
    print(f"{len(out)} descriptions written into the info of maps/{MAP}/data/*.json")
    print("\ncorrections (original -> corrected, pins):")
    for k, n in sorted(used.items()):
        print(f"  [{n}] {k!r}\n       -> {CORRECTIONS[k]!r}")
    for why, n in sorted(generic.items()):
        print(f"  [{n}] generic: {why}")
    print("\nplace names (before -> after, pins):")
    for (a, b), n in sorted(places.items()):
        print(f"  [{n}] {a!r}\n       -> {b!r}")
    unused = [k for k in CORRECTIONS if k not in used and CORRECTIONS[k] != k]
    if unused:
        print("\nunused corrections (the original no longer matches):", unused)


if __name__ == "__main__":
    main()
