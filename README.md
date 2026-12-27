# open-faldon-map

Interactive map viewer and encyclopedia ("Faldonpedia") for the MMORPG
**Faldon**, built from the legacy game data files (`objects.dat`,
`monsters.dat`, `nm*.map`) scraped into SQLite and rendered to
full-resolution map images.

The servable site lives entirely under [`public/`](public/) and is
plain static files (HTML/CSS/vanilla JS plus vendored
OpenSeadragon/jQuery) — no build step, no server-side code.

## Quick start

```sh
./start.sh                                  # podman httpd on :8090 (serves public/)
# or equivalently:
python3 -m http.server 8000 --directory public
```

Then open <http://localhost:8090> (or :8000).

## Features

**Map viewer** (`public/index.html`)

- Full-resolution world maps (16384×8192) for maps 1–9, tiled for
  OpenSeadragon (`public/static/maps/huge/<n>.dzi`)
- Monster search combobox — type to filter, or focus/▾ to browse the
  full alphabetical list; each entry shows its spawn count and maps.
  Selecting a monster jumps to a map containing it and centres the
  viewport on the spawn nearest the map centre. Maps containing the
  selected monster get a green pill outline.
- Spawn markers and portal/warp markers (human-curated +
  map-extracted, toggled by “Show portals”)
- Clicking a spawn marker opens the monster in a Faldonpedia side
  panel (with a “Follow spawns” toggle controlling whether panel
  navigation also drives the map selection)

**Faldonpedia** (`public/faldonpedia.html`)

- Single-page encyclopedia for all 168 monsters and 454 items:
  stats, resistances, variants, descriptions, mob art, drop tables
  (monster → drops → item → “Dropped by”, all clickable)
- Deep links: `#/monster/<id>` and `#/item/<id>`
  (e.g. `faldonpedia.html#/monster/4`)

## Layout

```
public/                  servable site root
  index.html               map viewer
  faldonpedia.html         GENERATED encyclopedia (do not hand-edit)
  js/ css/ images/         viewer assets (images/mob-art/ per-monster art)
  static/maps/huge/        GENERATED rendered maps + DZI tiles (gitignored)
  monsters.txt             monster id -> name (viewer)
  monster-spawns-new.txt   spawn table the viewer loads (server-side data)
  human-warps.txt          curated portals
  extracted-warps.txt      warps extracted from .map files
utils/faldonpedia/         .dat -> SQLite -> HTML pipeline (below)
utils/render_map.py        .map + PC1 art -> full-res PNG maps (+ vips dzsave)
utils/extract_map_objects.py / cleanup_map_warps.py   warp extraction/dedupe
AGENTS.md                  contributor guide: conventions, gotchas, workflows
```

## Regenerating data and pages

Everything below is generated from the `.dat`/`.map` files in
`utils/faldonpedia/data/` and the game install. Generated outputs
(the SQLite DB, rendered PNGs, DZI tiles) are gitignored; the
generated HTML pages are committed.

```sh
# Items + monsters DB and all HTML pages (datatables + Faldonpedia)
cd utils/faldonpedia
pip install -r requirements.txt     # SQLAlchemy
bash util/create-db.sh
python3 util/verify-objects.py      # must pass
python3 util/verify-monsters.py     # must pass

# Full-resolution map PNGs (+ OpenSeadragon tiles)
cd ../..                            # repo root
python3 utils/render_map.py --dzsave --map nm1 --map nm3 --map nm6   # base-dir maps
python3 utils/render_map.py --dzsave                                  # patched Maps/ maps
# requires Pillow and, for --dzsave, libvips (`vips`) on PATH
```

Notes:

- In-game monster/NPC **spawns are server-side** — they are not stored
  in the `.map` files, so the spawn table cannot be regenerated from
  game files (see `utils/faldonpedia/MAP_SPAWNS_NOTES.md`).
- Drop chances in the DB are percents: the record's signed int16
  fraction ÷ 32767 (32767 = 100%).
- Before changing scrapers, schemas or templates, read `AGENTS.md` —
  it documents the format quirks (column-major map tiles, halved-Y
  viewer projection, PC1 palette/RLE, async-load races, …) that are
  easy to get wrong.

## Background

The original site served screenshot-stitched map images with
hand-maintained portal/spawn tables over a bare OpenSeadragon page.
The current version adds a searchable/centring map viewer, a
Faldonpedia generated from the game's own data files, and
programmatically rendered full-resolution maps (porting the
reference PC1Edit/MapManager renderer) tiled with libvips.
