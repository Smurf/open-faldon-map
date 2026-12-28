#! env python3
"""Scrape monster-spawns.txt into monster_spawns / npc_locations.

The source is the spawn table the map viewer loads
(public/monster-spawns.txt; js/faldon-map.js loadSpawns()), not a
.dat file -- spawns are server-side data, not in nm*.map (see
MAP_SPAWNS_NOTES.md). Rows whose MobType is the -vendor- monster
(VENDOR_MONSTER_ID) go to npc_locations; every other row goes to
monster_spawns. Ids are sequential within each table, in source
order, like MonsterDrops ids in monsters-scraper.py.

Usage: python3 spawns-scraper.py [monster-spawns.txt path]
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from AbstractBase import Base
from Spawns import MonsterSpawn, NpcLocation, VENDOR_MONSTER_ID
# Importing Monsters registers the monsters table the
# npc_locations.monster_id foreign key needs to resolve, and Items
# registers items for monster_drops' FK (same imported-for-side-effect
# pattern as monsters-scraper.py).
from Monsters import Monster  # noqa: F401
from Items import Item, ItemTypeTable, ItemType, Equipable, Weapon  # noqa: F401

DEFAULT_SOURCE = ROOT.parent.parent / "public" / "monster-spawns.txt"


def main():
    source = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_SOURCE
    with open(source, newline="", encoding="utf-8-sig") as f:
        parsed = list(MonsterSpawn.parse_spawn_lines(f))

    spawns, locations = [], []
    for row in parsed:
        if row["monster_id"] == VENDOR_MONSTER_ID:
            locations.append(NpcLocation(len(locations) + 1, row))
        else:
            spawns.append(MonsterSpawn(len(spawns) + 1, row))

    engine = create_engine(f"sqlite:///{ROOT / 'db/faldon-data.sqlite'}",
                           echo=False)
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        # Idempotent rebuild of just these tables (the items/monsters
        # tables and any other tables in the DB are left alone).
        session.query(NpcLocation).delete()
        session.query(MonsterSpawn).delete()
        session.commit()
        session.add_all(spawns)
        session.add_all(locations)
        session.commit()
    print(f"wrote {len(spawns)} monster spawns and {len(locations)} "
          f"npc locations (-vendor-, monster {VENDOR_MONSTER_ID}) "
          f"from {source} to {engine.url}")


if __name__ == "__main__":
    main()
