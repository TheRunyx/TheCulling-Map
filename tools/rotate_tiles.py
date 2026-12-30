# Rotate an existing tile pyramid by 90 degrees and update map.json, without re-rendering from the screenshots.
#   python3 -I tools/rotate_tiles.py --map island --dir cw      (run from the viewer folder; cw = old left edge becomes the top)
# Steps: stitch the max-zoom tiles back into one image (missing tiles = black), rotate it, cut a new pyramid into
# maps/<id>/tiles.new, swap it with maps/<id>/tiles (the old pyramid is kept as maps/<id>/tiles.before-rotate unless
# --no-keep), and rewrite the transform in map.json as an affine:  px = a[0]*X + a[1]*Y + a[2] ;  py = a[3]*X + a[4]*Y + a[5]
# "tilesVersion" is bumped so browsers do not show the 12 h-cached old tiles.
import argparse, json, math, os, shutil, time
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
ap = argparse.ArgumentParser(); ap.add_argument("--map", default="island"); ap.add_argument("--dir", choices=["cw", "ccw"], required=True)
ap.add_argument("--no-keep", action="store_true"); args = ap.parse_args()
md = os.path.join("maps", args.map); cfg = json.load(open(os.path.join(md, "map.json")))
T, Z, W, H, ext = cfg["tileSize"], cfg["maxZoom"], cfg["imageWidth"], cfg["imageHeight"], cfg["ext"]
t0 = time.time(); log = lambda *a: print(f"[{time.time()-t0:5.0f}s]", *a, flush=True)

img = Image.new("RGB", (W, H))
src = os.path.join(md, "tiles", str(Z))
for tx in os.listdir(src):
    for f in os.listdir(os.path.join(src, tx)):
        ty = int(f.split(".")[0]); img.paste(Image.open(os.path.join(src, tx, f)).convert("RGB"), (int(tx) * T, ty * T))
img = img.crop((0, 0, W, H)); log("stitched", W, "x", H)
img = img.transpose(Image.Transpose.ROTATE_270 if args.dir == "cw" else Image.Transpose.ROTATE_90); NW, NH = img.size
log("rotated", args.dir, "->", NW, "x", NH)

out = os.path.join(md, "tiles.new"); shutil.rmtree(out, ignore_errors=True); total = 0; cur = img
for z in range(Z, -1, -1):
    cw, ch = cur.size
    for ty in range(math.ceil(ch / T)):
        for tx in range(math.ceil(cw / T)):
            t = cur.crop((tx * T, ty * T, (tx + 1) * T, (ty + 1) * T))
            if t.getbbox() is None: continue
            d = os.path.join(out, str(z), str(tx)); os.makedirs(d, exist_ok=True)
            t.save(os.path.join(d, f"{ty}.{ext}"), quality=92, subsampling=0); total += 1
    log(f"zoom {z}: {cw}x{ch}")
    if z > 0: cur = cur.reduce(2)

k = cfg["pixelsPerUnit"]
a = cfg.get("affine") or [0, k, -k * cfg["originY"], -k, 0, k * cfg["originX"]]      # legacy: px=(Y-oY)k, py=(oX-X)k
if args.dir == "cw":  a = [-a[3], -a[4], H - a[5], a[0], a[1], a[2]]               # px' = H - py ; py' = px
else:                 a = [a[3], a[4], a[5], -a[0], -a[1], W - a[2]]               # px' = py     ; py' = W - px
cfg.update(imageWidth=NW, imageHeight=NH, affine=a, tilesVersion=cfg.get("tilesVersion", 0) + 1,
           note="px = affine[0]*X + affine[1]*Y + affine[2] ; py = affine[3]*X + affine[4]*Y + affine[5]  (pixels at maxZoom, origin top-left)")
for key in ("originX", "originY"): cfg.pop(key, None)

old = os.path.join(md, "tiles"); keep = os.path.join(md, "tiles.before-rotate")
shutil.rmtree(keep, ignore_errors=True); os.rename(old, keep); os.rename(out, old)
if args.no_keep: shutil.rmtree(keep)
json.dump(cfg, open(os.path.join(md, "map.json"), "w"), indent=1)
log("done:", total, "tiles; map.json updated (tilesVersion", cfg["tilesVersion"], ")")
