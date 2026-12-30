#!/usr/bin/env python3
# Convert an FModel export (e.g. Boundary.json) into the simple positions format used by the viewer.
#   python3 -I extract_positions.py <in.json> <out.json> [--class REGEX] [--name REGEX]
# Output: [{"name": actor, "class": ActorClass, "x":..,"y":..,"z":..}, ...]   (UE units, X/Y world coordinates)
# Only the ROOT component of every actor is used (components attached to a parent of the same actor have relative-to-parent positions).
import json, re, sys
args = sys.argv[1:]
opt = {}
for k in ("--class", "--name"):
    if k in args:
        i = args.index(k); opt[k] = re.compile(args[i + 1]); del args[i:i + 2]
src, dst = args[0], args[1]
data = json.load(open(src))
# actor properties (tags, group string ...) by actor path "Level:PersistentLevel.Name"
actors = {}
for o in data:
    ob = (o.get("Outer") or {}).get("ObjectName", "")
    m0 = re.match(r"^Level'(.+)'$", ob)
    if m0 and o.get("Properties"): actors[m0.group(1) + "." + o["Name"]] = o["Properties"]
pts = []
for o in data:
    rl = (o.get("Properties") or {}).get("RelativeLocation")
    if not rl or "Outer" not in o: continue
    m = re.match(r"^(\w+)'(.+)'$", o["Outer"].get("ObjectName", ""))
    if not m: continue
    cls, path = m.groups()
    ap = ((o["Properties"].get("AttachParent") or {}).get("ObjectName") or "")
    pm = re.search(r"'(.+)'$", ap)
    if pm and re.sub(r"\.[^.]+$", "", pm.group(1)) == path: continue
    name = path.split(".")[-1]
    if "--class" in opt and not opt["--class"].search(cls): continue
    if "--name" in opt and not opt["--name"].search(name): continue
    pt = {"name": name, "class": cls, "x": rl.get("X", 0), "y": rl.get("Y", 0), "z": rl.get("Z", 0)}
    ap_ = actors.get(path, {})
    info = []
    tags = [t for t in ap_.get("Tags") or [] if str(t).strip(" (),")]   # the export has stray "(" entries in a few tag lists
    if tags: info.append("Tags: " + ", ".join(tags))
    if ap_.get("BalancedPlayerStartString"): info.append("Group: " + ap_["BalancedPlayerStartString"])
    if ap_.get("BalancedPlayerStartString"): pt["group"] = ap_["BalancedPlayerStartString"]
    if info: pt["info"] = " | ".join(info)
    yaw = (o["Properties"].get("RelativeRotation") or {}).get("Yaw")
    if yaw is not None: pt["yaw"] = yaw
    pts.append(pt)
json.dump(pts, open(dst, "w"), indent=0)
print(len(pts), "points ->", dst)
