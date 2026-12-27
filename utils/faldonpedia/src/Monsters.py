import string

from MonsterParserMixin import MonsterParserMixin

from sqlalchemy import Boolean, Float, Integer, String, Text

from sqlalchemy import ForeignKey
from sqlalchemy import String, Integer, JSON
from sqlalchemy.orm import Mapped
from sqlalchemy.orm import mapped_column

from AbstractBase import Base


class Monster(MonsterParserMixin, Base):
    """One monsters.dat record (1072 bytes).

    id is the 1-based record index, matching monsters.txt /
    monster-spawns MobType numbering (record 1 = grass snake).

    Columns the binary does not store as plain fields --
    armor_class, damage_min/max, critical_min/max, religion,
    religion_exp -- are left NULL: on the server they are derived
    from skill/equipment data, not read from this record (see
    monsters-dat-notes.md). lore_max/taming_max are derived as
    min + 20, an invariant of every row in the old drops.txt data.
    """

    __tablename__ = "monsters"

    id: Mapped[int] = mapped_column(Integer(), primary_key=True, unique=True)
    name: Mapped[str] = mapped_column(String(14))
    exp: Mapped[int] = mapped_column(Integer())
    hit_points: Mapped[int] = mapped_column(Integer())
    mana_points: Mapped[int] = mapped_column(Integer())
    armor_class: Mapped[int] = mapped_column(Integer(), nullable=True)
    lore_min: Mapped[int] = mapped_column(Integer())
    lore_max: Mapped[int] = mapped_column(Integer())
    taming_min: Mapped[int] = mapped_column(Integer())
    taming_max: Mapped[int] = mapped_column(Integer())
    damage_min: Mapped[int] = mapped_column(Integer(), nullable=True)
    damage_max: Mapped[int] = mapped_column(Integer(), nullable=True)
    critical_min: Mapped[int] = mapped_column(Integer(), nullable=True)
    critical_max: Mapped[int] = mapped_column(Integer(), nullable=True)
    resistances: Mapped[dict] = mapped_column(JSON)
    religion: Mapped[int] = mapped_column(Integer(), nullable=True)
    religion_exp: Mapped[int] = mapped_column(Integer(), nullable=True)
    variant_names: Mapped[list] = mapped_column(JSON)
    description: Mapped[str] = mapped_column(Text())
    raw: Mapped[dict] = mapped_column(JSON)

    DROP_SLOTS = 20

    def __init__(self, monster_id: int, bin_data: bytes, schema: dict):
        self.monster_data = {}
        self.bin_data = bin_data
        self.schema = schema
        self.parse_per_schema(self.monster_data, self.schema, "monster")

        d = self.monster_data
        self.id = monster_id
        self.name = string.capwords(d["name"])
        self.exp = d["exp"]
        self.hit_points = d["hit_points"]
        self.mana_points = d["mana_points"]
        self.lore_min = d["lore_min"]
        self.lore_max = d["lore_min"] + 20
        self.taming_min = d["taming_min"]
        self.taming_max = d["taming_min"] + 20
        self.resistances = d["resistances"]
        self.variant_names = [string.capwords(v) for v in d["variant_names"] if v]
        self.description = d["description"]
        self.raw = {k: d[k] for k in ("field_0x111", "field_0x231",
                                     "field_0x234", "field_0x236",
                                     "field_0x238")}

    # Drop chances are signed 16-bit fractions: 32767 == 100%.
    CHANCE_MAX = 32767

    def drops(self):
        """Yield (item_id, amount, chance_percent) for each used slot.

        Drop slots are three parallel 20-slot arrays in the record:
        item ids (u16 @0x113), amounts (u32 @0x13B) and chances
        (int16 @0x18B, 32767 == 100%). A slot is used iff its item
        id != 0. item_id indexes items.id in the objects.dat scrape.
        """
        d = self.monster_data
        for item_id, amount, chance in zip(d["drop_items"],
                                           d["drop_amounts"],
                                           d["drop_chances"]):
            if item_id:
                yield item_id, amount, round(chance / self.CHANCE_MAX * 100, 4)


class MonsterDrops(Base):
    __tablename__ = "monster_drops"

    id: Mapped[int] = mapped_column(Integer(), primary_key=True)
    monster_id: Mapped[int] = mapped_column(Integer(), ForeignKey("monsters.id"))
    item_id: Mapped[int] = mapped_column(Integer(), ForeignKey("items.id"))
    amount: Mapped[int] = mapped_column(Integer())
    # Chance percent: the record's signed int16 @0x18B divided by
    # 32767 (32767 == 100%). See monsters-dat-notes.md.
    chance: Mapped[float] = mapped_column(Float())

    def __init__(self, drop_id: int, monster_id: int, item_id: int,
                 amount: int, chance: float):
        self.id = drop_id
        self.monster_id = monster_id
        self.item_id = item_id
        self.amount = amount
        self.chance = chance
