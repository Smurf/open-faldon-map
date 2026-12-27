#!/usr/bin/env python3
"""Extract map objects from legacy Faldon nm*.map files and validate spawns.

Format (decoded from mapdefrag.dll + cross-checked against portals.txt):
  Tile index [0,0x200000): 512x512 tiles x 8 bytes, COLUMN-MAJOR
    idx = (x*512 + y)*8
    u32@0 low28 = abs offset of first object record; u16@4/@6 = tile ids
  Object area [0x200000,EOF): 24-byte records chained per tile
    u32@0 = next record offset (0=end); byte@4 = type char
    'W' warp: u16@5=dest_x, u16@7=dest_y, byte@9=dest_map, byte@10=flag
    's' script trigger: name string at bytes 5.. (NUL-terminated)
    '&' placed object, 'x'/'!'/'B'/'G'/'L'/'H' assorted, 0 = art object

Monster/NPC spawns are NOT in these records (see MAP_SPAWNS_NOTES.md);
--check-spawns demonstrates that against monster-spawns-new.txt.

Usage:
  extract_map_objects.py FALDON_DIR [--warps-out extracted-warps.txt]
                           [--check-spawns monster-spawns-new.txt]
  extract_map_objects.py --self-test

FALDON_DIR may be the game root (uses Maps/nm*.map patched files where
present, else root nm*.map) or a directory of nm*.map files directly.
"""
import argparse, collections, csv, struct, sys
from pathlib import Path

W = H = 512
INDEX = 0x200000
REC = 24

def find_map(faldon_dir, mid):
    root = Path(faldon_dir)
    for cand in (root / "Maps" / f"nm{mid}.map", root / f"nm{mid}.map"):
        if cand.exists():
            return cand
    return None

def load_maps(faldon_dir):
    maps = {}
    for mid in range(1, 10):
        p = find_map(faldon_dir, mid)
        if p:
            maps[mid] = (p, p.read_bytes())
    return maps

def chain(data, off):
    out, seen = [], set()
    while off and off not in seen and INDEX <= off < len(data) - REC + 1:
        seen.add(off)
        out.append(data[off:off + REC])
        off = struct.unpack_from("<I", data, off)[0] & 0x0FFFFFFF
    return out

def tile_records(data, x, y):
    """Object records at tile (x,y); column-major idx = x*512+y."""
    t = struct.unpack_from("<I", data, (x * W + y) * 8)[0]
    return chain(data, t & 0x0FFFFFFF)

def parse_warp(rec):
    return (rec[9], struct.unpack_from("<H", rec, 5)[0],
            struct.unpack_from("<H", rec, 7)[0], rec[10])  # dest_map,dx,dy,flag

def extract_warps(maps):
    """Cluster contiguous 'W' tiles (same dest+flag, 4-neighbour) into warps.
    Representative tile = the tile closest to the cluster centroid."""
    rows = []
    for mid, (path, data) in sorted(maps.items()):
        wmap = {}
        for x in range(W):
            for y in range(H):
                for r in tile_records(data, x, y):
                    if r[4] == 0x57:  # 'W'
                        wmap[(x, y)] = parse_warp(r)
        seen, clusters = set(), []
        for pt, dest in wmap.items():
            if pt in seen:
                continue
            stack, comp = [pt], []
            seen.add(pt)
            while stack:
                cx, cy = stack.pop()
                comp.append((cx, cy))
                for nb in ((cx+1, cy), (cx-1, cy), (cx, cy+1), (cx, cy-1)):
                    if nb in wmap and nb not in seen and wmap[nb] == dest:
                        seen.add(nb); stack.append(nb)
            clusters.append((dest, sorted(comp)))
        for (dm, dx, dy, flag), pts in clusters:
            cx = sum(p[0] for p in pts) / len(pts)
            cy = sum(p[1] for p in pts) / len(pts)
            rx, ry = min(pts, key=lambda p: ((p[0]-cx)**2 + (p[1]-cy)**2, p))
            xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
            rows.append({
                "map": mid, "x": rx, "y": ry, "to_map": dm, "to_x": dx, "to_y": dy,
                "tiles": len(pts), "flag": flag,
                "bbox": f"x{min(xs)}-{max(xs)} y{min(ys)}-{max(ys)}",
                "file": path.name,
            })
    rows.sort(key=lambda r: (r["map"], r["x"], r["y"], r["to_map"], r["to_x"], r["to_y"]))
    return rows

def write_warps(rows, out_path):
    with open(out_path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["map", "x", "y", "to_map", "to_x", "to_y", "note", "images"])
        for r in rows:
            note = f"Warp {r['file']} {r['bbox']} {r['tiles']}tiles"
            if r["flag"]:
                note += f" flag{r['flag']}"
            w.writerow([r["map"], r["x"], r["y"], r["to_map"], r["to_x"], r["to_y"],
                        note, "images/warp-tile.png"])
    print(f"wrote {len(rows)} warp clusters to {out_path}")

def check_spawns(maps, spawns_path):
    rows = [r for r in csv.reader(open(spawns_path)) if r]
    header, rows = rows[0], rows[1:]
    print(f"spawn table: {spawns_path} header={header} rows={len(rows)}")
    exact_dups = len(rows) - len({tuple(r) for r in rows})
    print(f"exact duplicate rows: {exact_dups}")
    print("map | tiles_with_objects(baseline) | spawn_tiles_with_objects | "
          "mob_id_in_record | script_name_exact_match")
    total_mob = total_script = 0
    for mid in range(1, 11):
        mrows = [s for s in rows if int(s[3]) == mid]
        if mid not in maps:
            print(f"{mid}: no nm{mid}.map ({len(mrows)} rows, cannot check)")
            continue
        data = maps[mid][1]
        baseline = sum(1 for x in range(W) for y in range(H)
                       if struct.unpack_from("<I", data, (x*W+y)*8)[0] & 0x0FFFFFFF)
        hit = mobmatch = smatch = 0
        for s in mrows:
            x, y, mob = int(s[0]), int(s[1]), int(s[4])
            script = s[5] if len(s) > 5 else ""
            recs = tile_records(data, x, y)
            if recs:
                hit += 1
            if any(mob in [struct.unpack_from("<H", r, o)[0] for o in range(4, 24, 2)]
                   for r in recs):
                mobmatch += 1
            if script and any(r[4] == 0x73 and
                              r[5:20].split(b"\x00")[0].decode("ascii", "replace") == script
                              for r in recs):
                smatch += 1
        total_mob += mobmatch; total_script += smatch
        print(f"{mid}: {baseline}/{W*H} ({baseline/(W*H):.1%}) | "
              f"{hit}/{len(mrows)} ({hit/max(1,len(mrows)):.1%}) | {mobmatch} | {smatch}")
    print(f"TOTAL mob_id matches: {total_mob}, script_name exact matches: {total_script}")
    print("Conclusion: spawn tiles behave like ordinary empty tiles and no")
    print("record field carries MobType/ScriptName -> spawns are server-side,")
    print("not stored in nm*.map. Keep monster-spawns-new.txt as the source.")

def self_test():
    data = bytearray(INDEX + 48)
    # tile (7,3): column-major offset (7*512+3)*8, warp record dest (5, 9, 10)
    struct.pack_into("<IHH", data, (7*W+3)*8, INDEX, 11, 0)
    r1 = bytearray(REC)
    struct.pack_into("<I", r1, 0, INDEX + 24)
    r1[4] = 0x57; struct.pack_into("<H", r1, 5, 9); struct.pack_into("<H", r1, 7, 10); r1[9] = 5
    data[INDEX:INDEX+24] = r1
    r2 = bytearray(REC); r2[4] = 0x73; r2[5:12] = b"spy9\x00\x00\x00"
    data[INDEX+24:INDEX+48] = r2
    recs = tile_records(bytes(data), 7, 3)
    assert len(recs) == 2 and parse_warp(recs[0]) == (5, 9, 10, 0), recs
    rows = extract_warps({1: (Path("nm1.map"), bytes(data))})
    assert len(rows) == 1 and rows[0]["x"] == 7 and rows[0]["y"] == 3, rows
    print("self-test OK: column-major tile (7,3) -> W warp to map5 (9,10)")

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("faldon_dir", nargs="?")
    ap.add_argument("--warps-out")
    ap.add_argument("--check-spawns")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test(); return
    if not a.faldon_dir:
        ap.error("FALDON_DIR required (or --self-test)")
    maps = load_maps(a.faldon_dir)
    if not maps:
        print(f"no nm*.map found under {a.faldon_dir}", file=sys.stderr); sys.exit(2)
    for mid, (p, data) in sorted(maps.items()):
        print(f"map{mid}: {p} ({len(data)} B)")
    if a.warps_out:
        write_warps(extract_warps(maps), a.warps_out)
    if a.check_spawns:
        check_spawns(maps, a.check_spawns)

if __name__ == "__main__":
    main()
