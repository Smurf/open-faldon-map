# AGENTS.md — open-faldon-map

Static site + data pipeline for the game **Faldon**: an interactive map
viewer and a single-page encyclopedia ("Faldonpedia"), both generated
from legacy game data files scraped into SQLite. There is no build
step for the site itself; the Python generators under
`utils/faldonpedia/` regenerate the DB and the HTML pages.

Sibling directories (not part of this repo, do not commit changes there):

- `../Faldon` — the game itself. **Treat as read-only.** Its data files
  (e.g. `objects.dat`, `monsters.dat`, `nm*.map`) are the reference
  source; repo copies of the `.dat` files live in
  `utils/faldonpedia/data/` and are byte-identical to the 2009 legacy
  files there.
- `../faldon-exp` — reverse-engineering workspace. Its
  `MAP_PORTALS_SPAWNS.md` records how the `.map` format and the
  spawns-not-in-map conclusion were established.

## Working conventions

- Work on branch `james` (the active development branch). Check
  `git status` first; the owner often has uncommitted edits in flight —
  stage only your own files explicitly (`git add <paths>`), never
  `git add -A` blindly.
- Commit in small, descriptive commits (see `git log` for style),
  usually one logical change at a time. Do not commit the SQLite DB:
  `*.sqlite` is gitignored; `db/faldon-data.sqlite` is a local
  artifact rebuilt by `create-db.sh`.
- Regenerated HTML (`faldonpedia.html`, root datatable pages) is
  committed; never hand-edit generated files — fix the generator
  or template and regenerate.
- Match the existing code style per area (vanilla JS in the viewer,
  schema-driven Python scrapers in faldonpedia). No new frameworks,
  no build tooling, no `npm` dependencies for site code.

## Running the site

```sh
./start.sh    # podman httpd on :8090, serves public/ as document root
# or, equivalently:
python3 -m http.server 8000 --directory public
```

The servable site lives entirely under `public/` (pages, js, css,
images, data .txt files, and generated map tiles under
`public/static/maps/huge/`). Everything else at the repo root is
tooling/docs (`utils/`, `AGENTS.md`, `MAP_SPAWNS_NOTES.md`,
`start.sh`). Moving the site into `public/` keeps all internal
relative URLs unchanged when `public/` is the document root.

- `index.html` — the map viewer (OpenSeadragon over pre-rendered
  `map/huge/*.dzi` tiles; imagery is screenshot-stitched, not decoded
  from game art).
- `faldonpedia.html` — the encyclopedia (generated, see below).
  Deep links: `#/monster/<id>`, `#/item/<id>`, `#/npc/<id>` (plural aliases work; NPC ids are `npc_locations.id` rows, labelled by script name or `-vendor- #<id>` + map/coords).

## Repo map

```
public/                     SERVABLE SITE ROOT (see above)
  index.html                map viewer page (links to faldonpedia.html)
  faldonpedia.html          GENERATED encyclopedia page (do not hand-edit)
  items.html weapons.html   GENERATED datatable pages (do not hand-edit;
  monsters.html drops.html  currently deleted in working tree)
  human-warps.txt           38 curated portals (formerly portals.txt)
  extracted-warps.txt       178 warps extracted from .map files (CRLF!)
  monster-spawns-new.txt    spawn table the viewer loads (server-side data)
  monster-spawns.txt        owner's updated spawn table (NOT loaded; see below)
  monsters.txt              id -> name list, ids 0-168; row index == id
  js/faldon-map.js          map viewer logic (only first-party JS)
  js/openseadragon*.js, jquery.js  vendored libraries — don't edit
  static/maps/huge/         GENERATED rendered maps + DZI tiles (gitignored)
  css/style.css             site styles (black theme, #00BFFF links)
  images/                   marker/mob art assets
MAP_SPAWNS_NOTES.md         why spawns are NOT in .map; warp extraction notes
utils/extract_map_objects.py    parse nm*.map -> warps / check spawns
utils/cleanup_map_warps.py      drop extracted warps duplicating curated ones
utils/faldonpedia/              objects/monsters .dat -> SQLite -> HTML pipeline
utils/render_map.py             render Maps/nm*.map -> full-res 16384x8192 PNGs
utils/monster-scraper/          legacy standalone scraper (superseded, ignore)
static/maps/huge/             GENERATED map PNGs + DZI tiles (gitignored via huge/)
notes/                          empty/legacy
```

## Map viewer (`js/faldon-map.js`)

Data flow: `loadPortals()` fetches **both** warp files
(`human-warps.txt`, `extracted-warps.txt`) and merges them into
`portalData` (each entry tagged `.source`); `loadMonsters()` +
`loadSpawns()` load `monsters.txt` / `monster-spawns-new.txt`;
`drawSpawns()` / `drawPortals()` project tile coords with
`sx = (x - y) * 16 + 8192`, `sy = (x + y) * 4` over a 16384x8192 image.

Gotchas learned the hard way:

- **Async load races are real.** All data loads are async `$.get`s.
  Never resolve cross-file references at load time (that's how spawn
  tooltips got permanently blanked to "No name for ID …"): resolve
  lazily at draw time (`monsterById` map in `drawSpawns`). If you add
  a loader, redraw/refresh once everything has arrived, like
  `loadPortals()` does.
- `monsters.txt` names are space-padded — always `.trim()` them.
  Its rows are 0-based with `index == id`, `0,-NONE-` first.
- `extracted-warps.txt` has CRLF line endings; split on `/\r?\n/` and
  trim the image field or URLs break.
- Selecting a monster (`selectMonster`) picks a map containing it
  (stays on the current map if possible), then centres the viewport
  on its spawn nearest the map centre via `centerOnClosestSpawn()`.
  "Centre" is the projected centre tile (256,256) → viewport
  (0.5, 0.25), **not** image centre (0.5, 0.5) (≈ tile 512,512 in iso).
  Marker projection must target the diamond *centre*
  (`tileToViewport`: `sx = (x-y)*16 + 8192 + 16`,
  `sy = (x+y)*8 + 8`) — the sprite's top-left offset by half a tile
  was another alignment bug. OSD sequence that works:
  `zoomTo(z, point, true)` then `panTo(point, true)`.
- Spawn markers are clickable (`MouseTracker` in `drawSpawns`, same
  pattern as portals): they open a same-origin `<iframe>` side panel
  (`#faldonpedia_panel`) loading `faldonpedia.html?embed=1#/monster/<id>`
  — static, no server code needed; `?embed=1` hides the Faldonpedia
  header. Panel close via its ✕ button or Escape. The panel header
  also has a **"Follow spawns"** checkbox (default on, persisted in
  `localStorage` key `faldonpedia_follow_spawns`): when on, navigating
  the panel to a monster selects it on the map like a combobox pick
  (`selectMonster` + centering); when off, panel navigation leaves
  the map selection alone. Either way the panel title and
  "Open full page" link track the iframe's current route, posted via
  `postMessage` (`faldonpedia-route`, validated by
  `event.source === frame.contentWindow`). The route the panel was
  opened with is ignored for selection purposes
  (`pendingPanelRoute`) so clicking a marker doesn't make the map jump.
- Stacking: `#faldon-map` must keep `position:relative; z-index:0`
  (css/style.css) so OpenSeadragon's huge internal z-indexes stay
  confined to the viewer; without it markers paint over the side
  panel/dropdowns. Panel is `z-index:1000`, toolbar `z-index:10`.
- Toolbar layout (`index.html`): blue 📖 Faldonpedia pill button first
  (link to the full encyclopedia), then the monster combobox (no
  visible "Monster" label — `aria-label` only), map pills (no visible
  "Map" label), portals switch, status line. Default map on load is
  `DEFAULT_MAP = "7"`. When changing `style.css`, bump the `?v=N`
  cache-buster on its `<link>` or browsers may keep the old sheet
  (that caused black-on-black dropdown text once).
- Portal markers/destinations are offset by `PORTAL_TILE_OFFSET_X = -1`
  tile in x in the JS only (warp file coords untouched) — they sat one
  tile down-right (+x axis) of their features. Spawns are not offset.
- Monster selection is a custom combobox (`#monster_search`), not a
  `<select>`: focus/browse button opens the full alphabetical list
  (discoverability), typing filters by name/id substring, and each
  option shows its spawn count/maps from `spawnCountByMonster`
  (built in `loadSpawns`). Keyboard: arrows + Enter + Esc. Map
  choice is pill buttons (`#map_pills`, rendered by
  `renderMapPills()`): A green outline marks maps containing the selected
  monster. There is no `monster_form`/`<select>` anymore — grep for
  `monster_select`/`map_select` before assuming old wiring.

## Rendering full-resolution maps (`utils/render_map.py`)

`python3 utils/render_map.py [--map nm7 ...] [--dzsave]` renders every patched
map in `../Faldon/Maps/` to
`public/static/maps/huge/<N>.png` at 16384x8192 (with `--dzsave` also
running `vips dzsave <N>.png <N> --vips-concurrency=16 --overlap 16
--compression 9 --suffix .png` (PNG tiles keep transparency
outside the diamond; JPEG tiles would flatten it to white) to produce the `<N>.dzi` + `<N>_files/` tiles the
viewer loads — `tileSources` in `js/faldon-map.js` point there;
the old stitched `map/huge/` dir is no longer referenced),
porting the reference
`Manager.dll` renderer (PC1Manager/MapManager from the supplied
PC1Edit): PC1 u16-command sprites with the generated colour
palette, tile icons from ArtDir/1, items from ArtDir/3, sector/
layer draw order, tile step sx=16/sy=8 (diamond 32x16). **The
viewer's marker projection currently **halves Y** (`tileHeight = 4` in
`js/faldon-map.js`, markers at diamond centres +16/+4) — the
owner found spawns/portals aligned that way in the browser
(step-8 Y put them 2x too far down). If markers ever look
compressed again after a fresh hard refresh, re-measure against
a landmark tile before changing this back.
Rendered PNGs/DZI tiles are gitignored outputs, not committed. Maps with no
patched version (1, 3, 6) render only on explicit `--map nm1`
etc., falling back to the 2009 root file (with a printed note).
Note `rendered-maps/nm1.png` vs the stitched `map/huge/1.png`:
overall layout and most crops match closely, but lava extent and
some props (torches/barrels) differ in cave regions — the
stitched image was made from a different nm1 version than the
2009 root file (verified at tile level: where the old image
shows lava, the root file's tile header says dark floor).

## Warps and spawns (map data)

- **Monster/NPC spawns are server-side; they are not in `nm*.map`**
  (proven in `MAP_SPAWNS_NOTES.md`). Do not try to regenerate
  either spawn file from map files. `monster-spawns-new.txt` (the
  file the viewer loads) was de-duplicated (3,786 data rows;
  4 map-10 tutorial rows kept though map 10 has no image).
  **Open discrepancy (2026-12-27, commit `44228e3`):** the owner
  updated `monster-spawns.txt` (4,133 rows, no script names,
  151 exact duplicates, mob ids to 182) and truncated
  `monsters.txt` to ids 0-168, but the viewer still loads
  `monster-spawns-new.txt` — whose 398 rows with mob ids 169-197
  are now nameless in the viewer (not in the combobox; tooltip
  "No name for ID …" under -ALL-). Which spawns file is canonical,
  and whether to merge script names from `-new` into the updated
  file before switching, is **unresolved — confirm with the owner**
  before changing `loadSpawns()`' source. Note the faldonpedia
  DB/HTML pipeline reads neither text file (sources are the
  `.dat` files), so regenerating them does not reflect txt edits.
- `.map` tile index is **column-major**: `idx = (x*512 + y)*8`
  (row-major transposes everything and fails every cross-check).
  Object records are 24 bytes chained per tile; `'W'` records are
  warps (u16@5 dest x, u16@7 dest y, byte@9 dest map, byte@10 flag),
  `'s'` records are script triggers, not spawns.
- `utils/extract_map_objects.py` prefers patched `Maps/nm*.map`
  (2025) over root `nm*.map` (2009). It has `--self-test` and
  `--check-spawns` (the evidence generator for the table above).
- Keep warp files separate: humans curate `human-warps.txt`;
  machines regenerate `extracted-warps.txt`. After regenerating,
  de-duplicate with
  `utils/cleanup_map_warps.py extracted-warps.txt --human human-warps.txt`
  (source within 5 tiles **and** same destination within 5 tiles;
  idempotent, `--dry-run` available, `--self-test` must pass).

## Faldonpedia pipeline (`utils/faldonpedia/`)

```
data/objects.dat  (499-byte records, 454 items)     json/object-schema.json
data/monsters.dat (1072-byte records, 168 monsters) json/monster-schema.json
public/monster-spawns.txt (viewer spawn table, server-side data)
        |                                                   |
src/Items.py + ItemParserMixin        src/Monsters.py + MonsterParserMixin
        |                                                   |
objects-scraper.py                  monsters-scraper.py
        +-------------------+-------------------------------+
src/Spawns.py + SpawnParserMixin <- public/monster-spawns.txt
        |                        spawns-scraper.py (monster_spawns /
        |                        npc_locations for -vendor- id 10)
        +-------------------+-------------------------------+
                            v
                  db/faldon-data.sqlite   (gitignored, local artifact)
                            |
        util/generate-datatables.py  -> items/weapons/monsters/drops.html
        util/generate-faldonpedia.py -> faldonpedia.html (template-driven)
```

Rebuild everything (the normal workflow after touching a scraper,
schema, template, or a `.dat`):

```sh
cd utils/faldonpedia
pip install -r requirements.txt   # SQLAlchemy>=2.0.36,<2.1
bash util/create-db.sh            # scrapers + both HTML generators
python3 util/verify-objects.py    # independent re-parse vs DB; must pass
python3 util/verify-monsters.py   # independent re-parse vs DB; must pass
python3 util/verify-spawns.py     # independent re-parse vs DB; must pass
```

Semantics that are easy to get wrong (full detail in
`objects-dat-notes.md` / `monsters-dat-notes.md` — read before editing):

- IDs are 1-based record indexes in both files (objects: 1 = dagger;
  monsters: 1 = grass snake, matching `monsters.txt`).
- Objects: name/plural are **25-byte** fields; requirements/block are
  LE unsigned u16; stat mods are offset-127 (`raw-127`); resistances
  are signed bytes. Names are title-cased and apostrophes stripped
  (existing behaviour the drop matching was written against).
- Monsters: drop chances are **signed int16 fractions, 32767 = 100%**;
  `monster_drops.chance` stores percent (`raw/32767*100`). Drops are
  three parallel 20-slot arrays (items u16@0x113, amounts u32@0x13B,
  chances int16@0x18B); a slot is used iff item id != 0.
  `lore_max`/`taming_max` are derived as min+20 (verified invariant).
  Names and variant names are title-cased in the scraper
  (`string.capwords`: `grass snake` -> `Grass Snake`,
  `-vendor-` unchanged; `verify-monsters.py` expects this).
  The Faldonpedia monster page shows `images/mob-art/<id>.png`
  (130 of 168 monsters have art; `onerror` hides missing ones)
  under the name, on a light neutral backdrop (`#d9d9d9`).
  `armor_class`, `damage_*`, `critical_*`, `religion*` are **not**
  stored in the record and are NULL in scrapes; unidentified bytes
  are preserved in the `raw` JSON column. Some binary values differ
  from the modern server's (2009 legacy file) — the binary wins.
- Scrapers must stay idempotent: they clear their own tables before
  inserting (re-running must not fail on PKs). `chunkify()` rejects
  files whose size isn't a multiple of the record size.
- SQLAlchemy gotcha: `monsters-scraper.py` imports `Items` for side
  effects so the `monster_drops.item_id` FK target (`items`) resolves
  in the shared metadata. Keep that import.
- The old `drops.txt`/`drops-scraper.py` pipeline was deliberately
  deleted (commit `43dfedb`); don't resurrect it or the
  server-downloaded 682-item dataset. Repo `.dat` files are the only
  data source. (`util/pull-objects-dat.sh` is legacy — don't use it.)

## Testing

There is no test suite; verification is per-change:

- Python scrapers/utils: built-in `--self-test` where present
  (`extract_map_objects.py`, `cleanup_map_warps.py`), plus the two
  `verify-*.py` scripts after any DB rebuild (they re-parse the
  `.dat` files independently of the scrapers and compare every field).
- JS: `node --check js/faldon-map.js`, then drive the real functions
  in Node with stubbed `document`/`$`/`viewer`/`OpenSeadragon`
  (capture `$.get` callbacks so you control load order — that's how
  the spawn-name race and the centre-tile bug were caught). Stubs
  must include `OpenSeadragon.MouseTracker` (spawn/portal clicks).
  For page-level behaviour, jsdom harnesses (kept in `/tmp/domtest`,
  not committed) load the real `index.html`/`faldonpedia.html` DOM,
  stub OpenSeadragon/jQuery, feed real data files, and dispatch
  real `focus`/`input`/`keydown`/`click`/`hashchange`/`message`
  events. `faldonpedia.html`'s script can also be tested by
  extracting its `<script>` block and firing `hashchange`.
- Serve-and-smoke: `python3 -m http.server` + `curl` the touched
  pages/data files for 200s. No sqlite3 CLI or pip needed beyond
  `requirements.txt`; the repo `.venv` may be stale (py311) — prefer
  system python3 + `pip install --user -r requirements.txt`.

## Key commands

```sh
# serve (document root is public/)
./start.sh                                     # podman, :8090
python3 -m http.server 8000 --directory public # alternative

# rebuild DB + all pages from repo .dat files, then verify
cd utils/faldonpedia && bash util/create-db.sh
python3 util/verify-objects.py && python3 util/verify-monsters.py && python3 util/verify-spawns.py

# regenerate only the encyclopedia page
python3 util/generate-faldonpedia.py

# refresh extracted warps from game maps, de-dupe vs curated, re-check spawns
python3 ../utils/extract_map_objects.py ../../Faldon \
    --warps-out ../extracted-warps.txt --check-spawns ../monster-spawns-new.txt
python3 ../utils/cleanup_map_warps.py ../extracted-warps.txt --human ../human-warps.txt
```
