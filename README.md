# The Culling – Leaflet map

Run `./serve.sh` and open http://localhost:8000 (a web server is needed; `file://` cannot `fetch()` the JSON).
`./serve-prod.sh` serves the production build (what GitHub Pages gets) at http://localhost:8001.

## Where things are
* `…/TheCulling/Victory/Binaries/Win64/ue4ss/Mods/MapExporter/` ("the mod folder") – the UE4SS mod (`Scripts/main.lua`,
  `variants.lua` for F10, `redo.txt` for F4, `mask.txt`), the tile tools (`make_tiles.py`, `stitch*.py`, `jumbo_patch.py`,
  `make_mask.py`) and the tour shots (`output/` = Island, `output_prison/` = Prison). `make_tiles.py` writes into this
  viewer (`--viewer`, default `~/Documents/TheCulling/Map`). Commands below marked "(mod folder)" run there.

## Contents
| Path | What |
|---|---|
| `index.html` | viewer (Leaflet `CRS.Simple`, vendored in `vendor/`, no internet needed) |
| `script.js` | the viewer's code (map, layers, panel) |
| `style.css`, `tokens.css` | the viewer's styles; colours, fonts and sizes are tokens in `tokens.css` |
| `ui/free/` | Bebas Neue, the display font (SIL Open Font License, licence text next to it); body text uses the system's Segoe UI / Arial |
| `maps.json` | the Map and Mode lists shown in the selectors |
| `maps/<id>/map.json` | world <-> pixel transform + zoom range (written by `make_tiles.py` in the mod folder) |
| `maps/<id>/tiles/{z}/{x}/{y}.jpg` | 256 px tile pyramid. Island: zoom 0–7, zoom 7 = native resolution (1 px = 5.75 uu), 18599 × 22177 px |
| `maps/<id>/data/` | position files + `index.json` (layer list) of that map |
| `maps/<id>/boundary_polygon.json`, `patch.json` | optional inputs of `make_tiles.py` (black outside / high-camera patch) |
| `tools/extract_positions.py` | FModel export -> simple format |
| `tools/build_prison_layers.py` | all Prison layers + `index.json` from the FModel `Maps/Jungle2` export |
| `tools/add_crate_chances.py` | spawn chances (crates, barrels, F.U.N.C.) + indoor green spawners from the CSVs |
| `tools/build_event_layers.py` | Events category of both maps (one `events_<slug>.json` layer per event) from the FModel `Maps/<map>/Event*.json` level files, plus the event logos |

## Maps and modes
The selectors (top right) are filled from `maps.json`; the choice is kept in the URL (`#island/lightning`) and remembered.
* **Map** = its own tiles, `map.json` and `data/` folder. A map without `maps/<id>/map.json` shows "No map tiles yet".
  **The Prison** has tiles (tour shots in the mod folder's `output_prison/`, rotated north-up like the Island) cropped to `maps/prison/boundary_polygon.json` (the 16 `FenceJunction_C` + 25 `Shield_Relay` static meshes of FModel `Maps/Jungle2/Boundary.json`, sorted by angle; written by `tools/build_prison_layers.py`). Its layers are built by `python3 -I tools/build_prison_layers.py` from the FModel `Maps/Jungle2` export (same layer set, icons and colours as the Island; Place Names from the map's region markers, some moved by hand in `REGION_POS`; spawn chances from `Docs/TheCulling_Jungle2_SpawnChances.csv`; no Weapon Spawns).
* **Mode** = which data layers are shown. In `maps/<id>/data/index.json` give an entry `"modes": ["normal"]` or `["lightning"]` to show it only in those modes; no `modes` = all modes.
  (Right now the Boundary is shown in both modes - I do not know whether Lightning Round changes it.)
* **Categories**: the layer panel groups layers under category headlines. Set it per entry in
  `index.json` with `"category": "Containers"`; entries without one land in "Other", layers you drop in by hand in "Imported".
  `"icon"` is the marker/panel image (white shape with a black outline); an optional `"iconColor"` is its coloured twin
  (`icons/<name>_color.svg`). The **ICONS** selector in the menu (WHITE / COLORED, remembered) switches between them for
  every layer that has an `iconColor`; the others keep their `icon`. The info banner shows the same icon in its upper right.
  Other entry options: `"fixed": true` (always shown: no checkbox, not affected by SHOW/HIDE ALL; set on the Map category), `"single": true` (whole file = one layer), `"off": true` (layer starts switched off; once you switch it on that is remembered), `"color"`, `"linkBy": "group"` (hover draws a striped line to points with the same value). A point may carry `"box": [width, height]` (map units, centred on the point, axis-aligned): the outline is drawn only while the pointer is over its marker (the spawn areas of the F.U.N.C. (former contestants) layer).
* Add a map/mode: add it to `maps.json`; for a map also create `maps/<id>/` (see below).
* Layers you drop in manually are discarded when you switch the map (coordinates differ), and kept when you only change the mode.

### Making tiles for a new map (e.g. The Prison)
Run the MapExporter tour in that map, copy/rename its `output/` folder **before the next tour** (the tour writes `output/shots/shot_rRRR_cCCC.png` and overwrites shots of the same name) (e.g. `output_prison/` with `params.txt` and `shots/`), then
`python3 -I make_tiles.py --map prison --shots output_prison` (mod folder) and `python3 -I tools/rotate_tiles.py --map prison --dir cw --no-keep`
(add `maps/prison/boundary_polygon.json` for black outside + crop, and `patch.json` for a high-camera patch, if wanted).
`patch.json` is one patch or a list of them: `{"cx","cy","radius","feather","shots":"glob of *_x<X>_y<Y>.png"}`; the shots are
blended in a circle round (cx, cy), full inside `radius - feather`. Tall things that lean or show twice (Prison guard towers,
water tower) are fixed this way: `variants.lua` in the mod folder (in game: F10) shoots straight above each spot at the tour's height and FOV
into `output/test/top_x*_y*.png`; move them to `output_prison/top/` (mod folder) and rerun `make_tiles.py` + `rotate_tiles.py`.
The Island's jumbotron list is kept in the mod folder as `variants_island_jumbo.lua`.

## Coordinates
UE units (cm). The Island is shown north-up: image up = -Y, right = +X (tiles rotated with `tools/rotate_tiles.py --dir cw`).
`map.json` holds an affine `px = a0*X + a1*Y + a2`, `py = a3*X + a4*Y + a5` (pixels at `maxZoom`). A `map.json` without `affine`
(as written by `make_tiles.py`) uses `px = (Y - originY) * pixelsPerUnit`, `py = (originX - X) * pixelsPerUnit` (up = +X).
In the page: `gameToLatLng(X, Y)` and `latLngToGame(latlng)`. The start view puts world (0, 0) where the compass lines N–S and W–E cross (centre of the map area beside the menu). The bottom-right box shows the cursor's X/Y; a right click copies "X, Y".
Plotted positions are the actor's X/Y; the map is a top-down view of the ground, so Z is ignored.

## Adding position data
Three ways:
1. **Drop** a JSON file onto the page, or use *Add JSON…* (dev build).
2. Put the file in `maps/<id>/data/` and add it to that `index.json` (loaded on start).
3. In the console: `addLayer("name", [{name:"x", cls:"y", x:1, y:2, z:0}])`.

Accepted formats (the page auto-detects):
* **FModel export** (like `Boundary.json`): one marker per actor (its root component's `RelativeLocation`), grouped into one layer per actor class.
* **Simple**: `[{"name":"Foo","class":"Bar","x":123,"y":456,"z":0,"color":"#ff0000"}, ...]` (also `{"points":[...]}`, `X`/`Y`/`Z` upper case ok, or a nested `"location":{"x":..,"y":..}`). Objects with a `class` are grouped per class.

**Line layers** (e.g. the boundary): in `data/index.json` use
`{"file":"boundary.json","name":"Boundary","type":"line","closed":true,"maxGap":9000,"dots":"Junction","color":"#2979ff"}`.
Points are connected in file order (so order the file along the path), the line is cut where neighbours are further apart than `maxGap` uu
(openings), and dots are drawn only for points whose class matches the `dots` regex (omit for no dots). `data/boundary.json` is already in ring order.

Convert big FModel files to the small format (optionally filtering):
`python3 -I tools/extract_positions.py in.json data/out.json --class '^Fence' --name 'regex'`

**Info banner**: it opens when you click a marker (not on hover) and closes with its ✕, a click on the map or another marker. A point's `info` is split at every `|` and every line break (`\n`); every part is its own section, set apart by a blank line; empty parts, such as after a trailing pipe, are skipped. A line containing `{chance}` is filled from the point's
`"chance": {"normal": "...", "lightning": "..."}` for the selected mode (keys = mode ids in `maps.json`); without a value the line is hidden.

Crate spawn chances (and the 116 indoor green spawners, which the FModel layer extract lacks) come from the crate CSV:
`python3 -I tools/add_crate_chances.py ".../Docs/TheCulling_CrateChances.csv"` (reads `TheCulling_CrateSpawns.csv` next to it for yaw/tags and `TheCulling_BarrelChances.csv` for exploding barrels and F.U.N.C. containers;
safe to rerun; rerun after re-extracting `crate_*.json`).

How the green chances are worked out (`green_model()` in that script; the Prison goes through the same function in `build_prison_layers.py`; source: the game's Blueprints, `TheCulling_CrateSpawner_Analysis.md`): **outdoor** spawners (`CrateSpawner_Exterior`) share the 12 green crates of a match, so each has 12 ÷ (outdoor spawners in the mode) (Island 18.5 %, Prison 41.4 %). **Indoor** spawners (`CrateSpawner_Bunkers`) are grouped into buildings by their tag; every building rolls once (50 %) for ONE crate, placed at one of its spawners, so each has 50 % ÷ (spawners of its building in the mode). A bunker spawner whose tag is not a building the game's loot manager knows (Island: the 3 of Mini Sewers, tag typo `s`; Prison: 23 with `CellBlock_E`, `CellBlock_W`, `PowerRelay` or no tag) can never be picked, just like the hotel crate `LootContainer_Bunkers43`. Such a point gets `"never": true`: the viewer draws a red X over its icon, and its info has a `Never spawns: <reason>` line. The per-spawner shuffle bias (a few points either way) and the Lightning counts (assumed equal to Classic) are not modelled.

**Events** (`python3 -I tools/build_event_layers.py`, safe to rerun; `build_prison_layers.py` keeps the entries). They have
their own category "Events" in the layer panel, one layer per event (`events_<slug>.json`). Each
event is a streaming sub-level without a level transform, so its actor positions are world positions. Markers: Loot
Express rooftop crates (5), Three Crate Monte crates (3), the Loot Piñata and The Chokening button. The button sits at
the origin on both maps (Island Z −1078; the Prison file has no location at all). Grab My Package (a random existing
airdrop pad), Gold Rush (a manager at the origin), 420 and Blood Moon have no placed objects, so they get no markers.
The banner shows the event name and its level file. An optional `"logo"` field
(a relative image path) on a point is drawn at the top of its banner.

**Pictures in the banner.** A point's `"shots"` field in `maps/<map>/data/<layer>.json` lists its pictures
(`["shots/<file>.webp", ...]`, files in `maps/<map>/shots/`); the banner shows them as small previews and a click opens one over the
whole page (← → switch between the pictures of one object, Esc, ✕ or a click closes it). The pictures are in-game close-ups taken with
the MapExporter mod (`tools/build_object_shotlist.py` writes its shot lists; F3 = automatic run, F1 = by hand). After more shots:
`python3 -I tools/build_shots.py` converts the PNGs of the mod (1600 px WebP, about 65 kB each) and rewrites the `shots` fields (set
`MAPEXPORTER_DIR` if the mod is not in the default Steam folder). Objects without a picture simply show none. Only crates, F.U.N.C.
containers and exploding barrels get pictures (`LAYERS` in `build_shots.py`). Run it after `build_*_layers.py` /
`add_crate_chances.py`, which rewrite the data files.

**Descriptions** (finished: rerunning the script overwrites hand edits, so only use it to rebuild from scratch). The location text (and notes) of every green / red crate, exploding barrel and F.U.N.C. barrel of the Island is part
of the point's `info` in `maps/island/data/*.json` (after the title, before `Spawn Chance:`), taken from the pins of
[tc.womble.ro](https://tc.womble.ro/). `python3 -I tools/build_descriptions.py [saved page.html]` downloads the page, pairs every pin
with the nearest point of its layer (one-to-one, Hungarian method), corrects spelling and grammar mistakes of the original (the
corrections are listed in the script, `CORRECTIONS` / `GENERIC`, and printed on every run) and replaces the description lines of an
earlier run. Run it after `build_*_layers.py` / `add_crate_chances.py`, which rewrite the info lines. Old community place names in the texts are replaced by the names of the game (`PLACES` in the script; a bare "Survival Station" becomes the North / South Survival Station or the Medical Station, whichever is nearest to the pin or to the line to the other place named). Blue crates are not on that site,
so they get no text. The `info` lines no longer contain a `Level:` line.

Note: FModel *level* exports where an actor's position sits in a parent-attached component are not resolved
(only components without a same-actor parent are used).

**News.** The `! NEWS` button next to the coordinates opens a "What's new" dialog built from the commit history: every
commit subject is an entry, grouped by date, newest first. `tools/build_news.py` writes it to `news.json` (run by
`tools/build_site.sh` and `serve.sh`; the copy in this folder is git-ignored). To keep a commit out, put `[skip news]` anywhere in
its message, or add its hash to `news-skip.txt` (for commits already made). The dialog opens by itself while the newest entry is
unread (remembered in `localStorage`), and new entries get an accent bullet.

**Credits.** The `© CREDITS` button next to the coordinates opens a dialog (`<dialog id="credits">` in `index.html`) with who did what; edit the text there.

## Rebuilding the tiles
`python3 -I make_tiles.py --map island [--margin 3500] [--feather 700]` (mod folder) (~1 minute, ~12 GB RAM). It reads `output/shots/*.png` + the jumbotron patch shots,
so any later re-shot tiles are picked up by simply re-running it.
`make_tiles.py` writes the unrotated (+X up) pyramid; afterwards run `python3 -I tools/rotate_tiles.py --map island --dir cw`
(from this folder, ~15 s) to turn it north-up again. It keeps the previous pyramid as `maps/<id>/tiles.before-rotate`
(delete it, or pass `--no-keep`) and bumps `tilesVersion` in `map.json` so browsers skip their 12 h-cached tiles (locally; the
production build replaces it with a hash of the tiles, see Publishing).

## Look
The viewer tries to match the game's menus as exactly as possible.

## Publishing (GitHub Pages)
`.github/workflows/pages.yml` deploys on every push to `main` (or by hand: Actions → Deploy to GitHub Pages → Run workflow).
The repository root is this folder; in the repository settings set Pages → Source = "GitHub Actions".
The job runs `tools/check_site.py` (JSON parses, every map has tiles, every layer file and icon exists) and uploads only what the
page needs via `tools/build_site.sh` (no `tools/`, `serve.*`, README, `patch.json`); about 213 MB / 10 600 files.
`tilesVersion` in each `maps/<id>/map.json` of the copy is set to a hash of that map's tiles (`tools/tiles_version.py`); the page
appends it to every tile URL (`?v=…`), so cached tiles are fetched again exactly when a tile changed, without bumping anything by hand.
All its `.json` files are minified (`tools/minify_json.py`; the sources stay readable and the content is checked to be identical).
That copy is the **production build**: `index.html` gets `data-build="production"`, which removes everything marked `data-dev`
(IMPORT LAYER, drag and drop, the go-to X/Y fields). `./serve-prod.sh [port]` builds the same copy into `_site/` and serves it
at http://localhost:8001 (plain static server, like Pages) — use it to check the deployed version before pushing.
Pages caches, but its headers can't be configured: every file gets `Cache-Control: max-age=600` plus an `ETag`/`Last-Modified`
(after 10 min the browser revalidates and gets a bodiless 304 if nothing changed). So the 12 h tile cache of `serve.py`
only applies locally (`tilesVersion` still busts caches after a rebuild).
