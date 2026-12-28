#!/usr/bin/env python3
"""Independently verify a monster-spawns.txt scrape against the DB.

Re-parses public/monster-spawns.txt with the csv module (not
SpawnParserMixin), partitions the -vendor- rows (MobType 10) into
npc_locations and the rest into monster_spawns, and compares every
row in db/faldon-data.sqlite. Also checks monsters.dat record 10
really is "-vendor-". Exit non-zero on any mismatch.

Usage (from utils/faldonpedia/): python3 util/verify-spawns.py [db-path] [spawns-path]
"""
import csv, sqlite3, string, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REC = 1072
VENDOR_MONSTER_ID = 10
FIELDS = ("x", "y", "z", "map_id", "monster_id", "script_name")


def expected_rows(spawns_path):
    """Return (monster_spawns, npc_locations) as tuples in source order."""
    spawns, locations = [], []
    with open(spawns_path, newline="", encoding="utf-8-sig") as f:
        for row in csv.reader(f):
            row = [field.strip() for field in row]
            if not row or all(not field for field in row):
                continue
            if row[0].lower() == "x":  # header row
                continue
            got = (int(row[0]), int(row[1]), int(row[2]), int(row[3]),
                   int(row[4]), row[5] if len(row) > 5 and row[5] else None)
            (locations if got[4] == VENDOR_MONSTER_ID else spawns).append(got)
    return spawns, locations


def db_rows(db, table):
    cols = ", ".join(FIELDS)
    return [tuple(r) for r in db.execute(
        f"SELECT {cols} FROM {table} ORDER BY id")]


def main():
    db_path = sys.argv[1] if len(sys.argv) > 1 else ROOT / "db/faldon-data.sqlite"
    spawns_path = (Path(sys.argv[2]) if len(sys.argv) > 2
                   else ROOT.parent.parent / "public" / "monster-spawns.txt")
    errors = []

    # The partition hinges on MobType 10 being -vendor-: check the
    # monsters.dat record itself rather than trusting the constant.
    data = (ROOT / "data/monsters.dat").read_bytes()
    name10 = string.capwords(
        data[(VENDOR_MONSTER_ID - 1) * REC:VENDOR_MONSTER_ID * REC][0:14]
        .decode("utf-8", "replace").rstrip())
    if name10 != "-vendor-":
        errors.append(f"monsters.dat record {VENDOR_MONSTER_ID} is "
                      f"{name10!r}, expected '-vendor-'")

    db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    tables = {r[0] for r in db.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}
    for table in ("monster_spawns", "npc_locations"):
        if table not in tables:
            errors.append(f"table {table} missing")
    if errors:
        print(f"FAIL: {len(errors)} mismatch(es)")
        for e in errors:
            print(" ", e)
        return 1

    want_spawns, want_locations = expected_rows(spawns_path)
    for table, want in (("monster_spawns", want_spawns),
                        ("npc_locations", want_locations)):
        got = db_rows(db, table)
        if len(got) != len(want):
            errors.append(f"{table} count db={len(got)} source={len(want)}")
        for i, (g, w) in enumerate(zip(got, want), start=1):
            if g != w:
                errors.append(f"{table} id={i}: db={g} source={w}")
                break

    # Partition invariants + spawn monster_ids ahead of monsters.dat.
    if db.execute("SELECT COUNT(*) FROM npc_locations "
                  "WHERE monster_id != ?", (VENDOR_MONSTER_ID,)).fetchone()[0]:
        errors.append("npc_locations has rows that are not -vendor-")
    if db.execute("SELECT COUNT(*) FROM monster_spawns "
                  "WHERE monster_id = ?", (VENDOR_MONSTER_ID,)).fetchone()[0]:
        errors.append("monster_spawns has -vendor- rows (belongs in npc_locations)")
    orphans = db.execute(
        "SELECT COUNT(*), COUNT(DISTINCT monster_id) FROM monster_spawns "
        "WHERE monster_id NOT IN (SELECT id FROM monsters)").fetchone()

    if errors:
        print(f"FAIL: {len(errors)} mismatch(es)")
        for e in errors[:20]:
            print(" ", e)
        return 1
    print(f"OK: {len(want_spawns)} monster spawns, {len(want_locations)} "
          f"npc locations verified against {spawns_path}")
    if orphans[0]:
        print(f"note: {orphans[0]} spawn rows use {orphans[1]} monster id(s) "
              f"with no monsters.dat record (preserved verbatim)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
