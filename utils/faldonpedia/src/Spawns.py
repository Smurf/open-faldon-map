from SpawnParserMixin import SpawnParserMixin

from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from AbstractBase import Base

# monsters.dat record 10 is "-vendor-" (monsters.txt id 10): every
# shopkeeper / town NPC is a spawn of this one monster type, told
# apart only by its script name when the source file provides one.
VENDOR_MONSTER_ID = 10


class MonsterSpawn(SpawnParserMixin, Base):
    """One non-vendor row of monster-spawns.txt.

    Source columns X/Y/Z/MapID/MobType[,ScriptName] map to
    x/y/z/map_id/monster_id/script_name (see SpawnParserMixin).
    Rows are kept verbatim, duplicates included: the source file is
    server-side spawn data and stacked/duplicate spawns may be
    intentional.

    monster_id deliberately has no FK to monsters.id: the spawn file
    runs ahead of the 2009 monsters.dat scrape (ids up to 182 vs the
    168 records in the DB), and those rows must not be dropped.
    Ids with no monsters row are currently 169-182.
    """

    __tablename__ = "monster_spawns"

    id: Mapped[int] = mapped_column(Integer(), primary_key=True, unique=True)
    monster_id: Mapped[int] = mapped_column(Integer(), index=True)
    x: Mapped[int] = mapped_column(Integer())
    y: Mapped[int] = mapped_column(Integer())
    z: Mapped[int] = mapped_column(Integer())
    map_id: Mapped[int] = mapped_column(Integer(), index=True)
    script_name: Mapped[str] = mapped_column(String(), nullable=True)

    def __init__(self, spawn_id: int, parsed: dict):
        self.id = spawn_id
        self.monster_id = parsed["monster_id"]
        self.x = parsed["x"]
        self.y = parsed["y"]
        self.z = parsed["z"]
        self.map_id = parsed["map_id"]
        self.script_name = parsed["script_name"]


class NpcLocation(SpawnParserMixin, Base):
    """One -vendor- (monster_id 10) row of monster-spawns.txt.

    NPCs are not a separate monster type in the data: each one is a
    spawn of the -vendor- monster, distinguished when present by
    script_name (e.g. "tanks", "ballard" in the old
    monster-spawns-new.txt). The current monster-spawns.txt carries
    no ScriptName values, so script_name is NULL there.
    """

    __tablename__ = "npc_locations"

    id: Mapped[int] = mapped_column(Integer(), primary_key=True, unique=True)
    monster_id: Mapped[int] = mapped_column(
        Integer(), ForeignKey("monsters.id"), index=True)
    x: Mapped[int] = mapped_column(Integer())
    y: Mapped[int] = mapped_column(Integer())
    z: Mapped[int] = mapped_column(Integer())
    map_id: Mapped[int] = mapped_column(Integer(), index=True)
    script_name: Mapped[str] = mapped_column(String(), nullable=True)

    def __init__(self, location_id: int, parsed: dict):
        self.id = location_id
        self.monster_id = parsed["monster_id"]
        self.x = parsed["x"]
        self.y = parsed["y"]
        self.z = parsed["z"]
        self.map_id = parsed["map_id"]
        self.script_name = parsed["script_name"]
