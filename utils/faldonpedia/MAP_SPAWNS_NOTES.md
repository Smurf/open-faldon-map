# Monster spawns vs. the `.map` files — findings (2025 patched maps)

Question: can the spawns in `monster-spawns-new.txt` be extracted from, or
updated against, the client map files (`nm*.map`)?

## TL;DR

**No — monster/NPC spawns are not stored in `nm*.map`.** They are
server-side data. The map files contain, per tile, only ground/wall ids and
editor-placed objects (warps, script triggers, decorations, placed
objects). The existing spawn table was therefore *kept* as the source of
truth, validated against the current maps, and de-duplicated (see below).
What *is* newly extractable from the maps is the warp network:
`extracted-warps.txt` (178 clusters after de-duplication) — see "Warps" below.

## `.map` format used here

Decoded from `mapdefrag.dll`, then corrected/verified against known
`portals.txt` warps (a row-major reading gives transposed coordinates and
fails every cross-check):

- Tile index `[0, 0x200000)`: 512x512 tiles x 8 bytes, **column-major**,
  `idx = (x*512 + y)*8`. u32 @0 low 28 bits = offset of first object
  record; u16 @4/@6 = ground/wall ids (packed with flags on some tiles).
- Object area `[0x200000, EOF)`: 24-byte records chained per tile
  (u32 @0 = next offset, 0 = end). Byte @4 is a type char:
  - `'W'` warp: u16 @5 = dest x, u16 @7 = dest y, byte @9 = dest map,
    byte @10 = flag (0/1/2, unconfirmed)
  - `'s'` script trigger: name at bytes 5.. (e.g. `szcheck`, `sArena1`,
    `sdoor1`, `sspectre25` — zone/script areas, not NPC spawns)
  - `'&'` placed object, `'x'`/`'!'`/`'B'`/`'G'`/`'L'`/`'H'` assorted,
    `0` plain art object (art ids at u16 @20/@22)

Maps used: patched `Maps/nm2,4,5,7,8,9.map` (2025) preferred, root
`nm1,3,6.map` (2009) otherwise — exactly as the modern client loads them.

## Evidence that spawns are not in the maps

`utils/extract_map_objects.py --check-spawns monster-spawns-new.txt`
(reproducible; expected output is the table below):

| map | tiles with objects (baseline) | spawn tiles with objects | mob id found in a record | script name exact match |
|---|---|---|---|---|
| 1 | 50.6% | 168/316 (53.2%) | 1 | 0 |
| 2 | 14.8% | 29/277 (10.5%) | 0 | 0 |
| 3 | 11.7% | 4/6 (66.7%) | 0 | 0 |
| 4 | 64.3% | 58/451 (12.9%) | 5 | 0 |
| 5 | 23.6% | 85/252 (33.7%) | 0 | 0 |
| 6 | 17.7% | 109/364 (29.9%) | 4 | 0 |
| 7 | 29.2% | 283/651 (43.5%) | 3 | 0 |
| 8 | 72.3% | 86/713 (12.1%) | 0 | 0 |
| 9 | 36.5% | 17/851 (2.0%) | 0 | 0 |
| 10 | no `nm10.map` | 4 rows (tutorial NPCs) | — | — |

- No record field carries the spawn `MobType` (13 coincidental u16
  collisions in 3,885 rows) and **zero** script-named spawns match an
  `'s'` record at their tile. Only 3 of 261 named spawns (map 7: `spy13`,
  `zerxp4`, `zer1`) have a same-name script record within 3 tiles —
  adjacent script zones, not spawn records.
- Spawn tiles are, if anything, *emptier* than average (maps 4/8/9),
  consistent with creatures standing on bare ground tiles.
- No other client file contains the spawn table either: `Data/*.frc` and
  `Data/Tiles.dat` are art/sound/tile catalogues, and the spawn script
  names do not occur in them.

So updating spawns still requires server data (in-game observation /
server spawn DB), not client files. Do not regenerate
`monster-spawns-new.txt` from `.map`.

## Changes made to the spawn table

- De-duplicated 99 exact duplicate rows (3885 -> 3786 data rows).
  Rows sharing coords+mob but a different script name (23) were kept.
- Everything else kept as-is: `z` is 0 for most rows (47 rows z=1, 1 row
  z=2, 4 rows z=3), all coords are within 0..511, and every mob id used
  exists in `monsters.txt` (ids 9, 22, 65, ... are defined but currently
  have no spawns). The 4 map-10 rows have no map image and are not
  displayed by the viewer (maps 1-9), but are preserved here.

## Warps (bonus extraction)

`'W'` records *are* the warp tiles. Verified against the curated portal list (now `human-warps.txt`, formerly `portals.txt`):
e.g. map7 (147,88) -> map8 (90,446) and map7 (329,8) -> map4 (435,471)
match exactly; most other known warp-tile portals match within a few
tiles (the txt coordinates are the standing/landing tile, the `.map`
records cover the whole warp area). The 14 eth-gate portals in the map-4
portal room have no `'W'` record (eth gates are likewise server-side).

The warp data is kept in two separate files, both loaded by the
viewer (`loadPortals()` in `js/faldon-map.js` parses both into
`portalData`, tagged `.source` = `"human"` / `"extracted"`):

- `human-warps.txt` — the 38 curated portals (formerly `portals.txt`)
- `extracted-warps.txt` — extracted from the maps: 200 warp clusters
  (673 warp tiles: map1 22, map2 40, map3 0, map4 165, map5 47, map6 11,
  map7 145, map8 187, map9 56), clustered by contiguous tiles with
  identical destination, minus 22 clusters that duplicated a curated
  portal and were removed by `utils/cleanup_map_warps.py
  extracted-warps.txt --human human-warps.txt` (leaving 178).

Most extracted warps are not in `human-warps.txt` (intra-map
stairs/dungeon links and inter-map warps the curated table missed);
they carry machine notes instead of human labels, and `flag` 1/2
clusters may be one-way.

## Regenerating

```sh
python3 utils/extract_map_objects.py --self-test
python3 utils/extract_map_objects.py /path/to/Faldon \
    --warps-out extracted-warps.txt \
    --check-spawns monster-spawns-new.txt
python3 utils/cleanup_map_warps.py extracted-warps.txt --human human-warps.txt
```
