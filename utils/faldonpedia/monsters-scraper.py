#! env python3
"""Scrape monsters.dat into the monsters / monster_drops tables.

Records are 1072 bytes; record n (1-based) is monster n, matching
monsters.txt numbering. Field layout lives in
json/monster-schema.json; see monsters-dat-notes.md for how each
field was identified.
"""
import sys
sys.path.insert(0, "./src")

import json

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from AbstractBase import Base
from Monsters import Monster, MonsterDrops
# Importing Items registers the items table in the shared metadata,
# which the monster_drops.item_id foreign key needs to resolve
# (same imported-for-side-effect pattern as objects-scraper.py).
from Items import Item, ItemTypeTable, ItemType, Equipable, Weapon  # noqa: F401

RECORD_SIZE = 1072


def read_file(filename: str) -> bytes:
    with open(filename, "rb") as f:
        return f.read()


def chunkify(monster_data: bytes):
    if len(monster_data) % RECORD_SIZE:
        raise ValueError(
            f"monsters.dat size {len(monster_data)} is not a multiple of "
            f"the {RECORD_SIZE}-byte record size "
            f"({len(monster_data) % RECORD_SIZE} trailing bytes)")
    return [monster_data[i:i + RECORD_SIZE]
            for i in range(0, len(monster_data), RECORD_SIZE)]


def main():
    monsters_data = read_file("./data/monsters.dat")
    with open("./json/monster-schema.json") as f:
        schema = json.loads(f.read())

    engine = create_engine("sqlite:///./db/faldon-data.sqlite", echo=False)
    Base.metadata.create_all(engine)

    chunks = chunkify(monsters_data)
    monsters, drops = [], []
    for monster_id, chunk in enumerate(chunks, start=1):
        monster = Monster(monster_id, chunk, schema)
        monsters.append(monster)
        for item_id, amount, chance in monster.drops():
            drops.append(MonsterDrops(len(drops), monster_id,
                                      item_id, amount, chance))

    with Session(engine) as session:
        # Idempotent rebuild of just these tables (items tables and
        # any other tables in the DB are left alone).
        session.query(MonsterDrops).delete()
        session.query(Monster).delete()
        session.commit()
        session.add_all(monsters)
        session.add_all(drops)
        session.commit()
    print(f"wrote {len(monsters)} monsters and {len(drops)} drops "
          f"to {engine.url}")


if __name__ == "__main__":
    main()
