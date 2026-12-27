#!/usr/bin/env python3
"""Independently verify a monsters.dat scrape against the SQLite DB.

Re-parses data/monsters.dat with struct (not MonsterParserMixin)
and compares every monster row and drop row in the DB. Also checks
the drop lists of grass snake / mouse / wolf against the item
order recorded in the old drops.txt pipeline.

Usage (from utils/faldonpedia/): python3 util/verify-monsters.py [db-path]
"""
import json, sqlite3, string, struct, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REC = 1072

def parse(rec):
    u32 = lambda o: struct.unpack_from("<I", rec, o)[0]
    u16 = lambda o: struct.unpack_from("<H", rec, o)[0]
    i8 = lambda o: struct.unpack_from("<b", rec, o)[0]
    i16 = lambda o: struct.unpack_from("<h", rec, o)[0]
    return {
        "name": string.capwords(rec[0:14].decode("utf-8", "replace").rstrip()),
        "hit_points": u32(14), "mana_points": u16(266),
        "taming_min": rec[272], "exp": u32(557), "lore_min": u16(769),
        "resistances": {"lightning": i8(547), "fire": i8(548), "magic": i8(549),
                        "poison": i8(550), "holy": i8(551), "cold": i8(552)},
        "variant_names": [string.capwords(rec[438 + 20*k:438 + 20*(k+1)].decode("utf-8", "replace").rstrip())
                          for k in range(5)],
        "description": rec[569:769].decode("utf-8", "replace").rstrip(),
        "drops": [(u16(275 + 2*i), u32(315 + 4*i),
                   round(i16(395 + 2*i) / 32767 * 100, 4))
                  for i in range(20) if u16(275 + 2*i)],
    }

def main():
    db_path = sys.argv[1] if len(sys.argv) > 1 else ROOT / "db/faldon-data.sqlite"
    data = (ROOT / "data/monsters.dat").read_bytes()
    assert len(data) % REC == 0, f"size {len(data)} not multiple of {REC}"
    db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    errors = []
    mons = {r["id"]: r for r in db.execute("SELECT * FROM monsters")}
    drops = {}
    for r in db.execute("SELECT * FROM monster_drops ORDER BY id"):
        drops.setdefault(r["monster_id"], []).append(
            (r["item_id"], r["amount"], r["chance"]))
    n = len(data) // REC
    if len(mons) != n:
        errors.append(f"monsters count db={len(mons)} expected={n}")
    for i in range(n):
        mid, exp = i + 1, parse(data[i*REC:(i+1)*REC])
        row = mons.get(mid)
        if row is None:
            errors.append(f"monster id={mid} missing"); continue
        want = {"name": exp["name"], "hit_points": exp["hit_points"],
                "mana_points": exp["mana_points"], "exp": exp["exp"],
                "lore_min": exp["lore_min"], "lore_max": exp["lore_min"] + 20,
                "taming_min": exp["taming_min"], "taming_max": exp["taming_min"] + 20,
                "description": exp["description"]}
        for k, v in want.items():
            if row[k] != v:
                errors.append(f"monster id={mid} {k}: db={row[k]!r} expected={v!r}")
        if json.loads(row["resistances"]) != exp["resistances"]:
            errors.append(f"monster id={mid} resistances: db={row['resistances']} expected={exp['resistances']}")
        if json.loads(row["variant_names"]) != [v for v in exp["variant_names"] if v]:
            errors.append(f"monster id={mid} variant_names mismatch")
        if drops.get(mid, []) != exp["drops"]:
            errors.append(f"monster id={mid} drops: db={drops.get(mid, [])} expected={exp['drops']}")
    # drops.txt order spot-checks (legacy item ids, objects.dat numbering)
    spot = {1: [212, 211, 15, 81, 13], 2: [211, 13, 226, 227, 229, 241],
            4: [1, 2, 3, 4, 6, 7, 10, 31, 32, 13, 90, 139, 253, 241, 149]}
    for mid, item_ids in spot.items():
        got = [d[0] for d in drops.get(mid, [])]
        if got != item_ids:
            errors.append(f"spot-check monster {mid}: db items={got} expected={item_ids}")
    if errors:
        print(f"FAIL: {len(errors)} mismatch(es)")
        for e in errors[:20]:
            print(" ", e)
        return 1
    total_drops = sum(len(v) for v in drops.values())
    print(f"OK: {n} monsters, {total_drops} drops verified against {db_path}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
