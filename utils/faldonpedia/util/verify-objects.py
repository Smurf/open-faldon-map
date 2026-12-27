#!/usr/bin/env python3
"""Independently verify an objects.dat scrape against the SQLite DB.

Re-parses data/objects.dat with struct (not ItemParserMixin) driven by
json/object-schema.json, then compares every field of every row in
db/faldon-data.sqlite. Exits non-zero on any mismatch.

Usage (from utils/faldonpedia/): python3 util/verify-objects.py [db-path]
"""
import json, sqlite3, string, struct, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REC = 499

def fields(schema_part):
    for name, spec in schema_part.items():
        if "address" in spec:
            yield name, spec
        else:
            yield from ((f"{name}.{n}", s) for n, s in fields(spec))

def expected(rec, spec):
    off, ln, fmt = int(spec["address"], 16), int(spec["length"], 16), spec["format"]
    if fmt == "utf-8":
        return string.capwords(rec[off:off+ln].decode().rstrip()).replace("'", "")
    if fmt == "uint8":
        return rec[off]
    if fmt == "int8":      # stat mods: 127 == 0
        return rec[off] - 127
    if fmt == "sint8":     # resistances: signed byte
        return struct.unpack_from("<b", rec, off)[0]
    if fmt == "uint16":    # little-endian unsigned
        return struct.unpack_from("<H", rec, off)[0]
    raise ValueError(fmt)

def main():
    db_path = sys.argv[1] if len(sys.argv) > 1 else ROOT / "db/faldon-data.sqlite"
    data = (ROOT / "data/objects.dat").read_bytes()
    assert len(data) % REC == 0, f"size {len(data)} not multiple of {REC}"
    schema = json.loads((ROOT / "json/object-schema.json").read_text())
    db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    errors = []

    def check(table, row, want):
        for k, v in want.items():
            if row[k] != v:
                errors.append(f"{table} id={row['id']} {k}: db={row[k]!r} expected={v!r}")

    items = {r["id"]: r for r in db.execute("SELECT * FROM items")}
    equip = {r["id"]: r for r in db.execute("SELECT * FROM equipable")}
    weps = {r["id"]: r for r in db.execute("SELECT * FROM weapons")}
    n = len(data) // REC
    if len(items) != n:
        errors.append(f"items count db={len(items)} expected={n}")

    for i in range(n):
        rec, oid = data[i*REC:(i+1)*REC], i + 1
        if oid not in items:
            errors.append(f"items id={oid} missing"); continue
        check("items", items[oid], {"name": expected(rec, schema["item"]["name"]),
              "plural_name": expected(rec, schema["item"]["plural_name"]),
              "weight": expected(rec, schema["item"]["weight"]),
              "type": expected(rec, schema["item"]["item_type"])})
        if oid not in equip:
            errors.append(f"equipable id={oid} missing"); continue
        e = equip[oid]
        check("equipable", e, {
            "unique": 1 if rec[0x64] == 255 else 0,
            "lost_artifact": 1 if rec[0xAD] == 1 else 0,
            "block": expected(rec, schema["equipable"]["block"])})
        for group in ("requirements", "stat_mods", "resistances"):
            got = json.loads(e[group])
            for fname, fspec in fields(schema["equipable"][group]):
                if got[fname] != expected(rec, fspec):
                    errors.append(f"equipable id={oid} {group}.{fname}: db={got[fname]!r} "
                                  f"expected={expected(rec, fspec)!r}")
        if items[oid]["type"] == 1:
            if oid not in weps:
                errors.append(f"weapons id={oid} missing"); continue
            check("weapons", weps[oid], {
                "weapon_type": expected(rec, schema["weapon"]["weapon_type"]),
                "minimum_damage": expected(rec, schema["weapon"]["minimum_damage"]),
                "maximum_damage": expected(rec, schema["weapon"]["maximum_damage"]),
                "attack_rating": expected(rec, schema["weapon"]["attack_rating"])})
            got = json.loads(weps[oid]["type_attributes"])
            for fname, fspec in fields(schema["weapon"]["type_attributes"]):
                if got[fname] != expected(rec, fspec):
                    errors.append(f"weapons id={oid} type_attributes.{fname}: db={got[fname]!r} "
                                  f"expected={expected(rec, fspec)!r}")
        elif oid in weps:
            errors.append(f"weapons id={oid} present but item_type={items[oid]['type']}")

    if errors:
        print(f"FAIL: {len(errors)} mismatch(es)")
        for e in errors[:20]:
            print(" ", e)
        return 1
    print(f"OK: {n} items, {len(equip)} equipable, {len(weps)} weapons verified against {db_path}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
