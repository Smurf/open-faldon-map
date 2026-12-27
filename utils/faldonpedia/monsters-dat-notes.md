# monsters.dat reverse engineering

How the fields below were identified: the old `drops.txt` pipeline's
output (stats + drop lists printed by the modern server, preserved in
the previously committed DB) was matched against the binary by
monster name. Most values agree exactly; disagreements are legacy
(2009, this file) vs modern server rebalancing — e.g. mouse HP
15 here vs 10 in drops.txt, wolf exp 110 vs 150. The binary is the
source of truth for what is stored; the modern values are not.

# Monsters

* Monsters are **1072 bytes (0x430)** long.
* `data/monsters.dat` is 180,096 bytes = **168 records**, no header.
* Record *n* (1-based) is monster *n*, matching `monsters.txt`
  numbering: record 1 `grass snake`, 2 `mouse`, 3 `snail`, 4 `wolf`.

All offsets are from the start of the 1072-byte record.

| Field | Offset | Size | Type | Note |
|:------|:------:|:----:|:-----|------|
| name | 0x00 | 14 | utf-8, space-padded | longest name fills all 14 bytes |
| hit_points | 0x0E | 4 | uint32 LE | immediately after name |
| mana_points | 0x10A | 2 | uint16 LE | high byte always 0 in this file |
| taming_min | 0x110 | 1 | uint8 | taming_max = min + 20 (invariant in drops.txt data) |
| field_0x111 | 0x111 | 1 | uint8 | unknown (e.g. 85 grass snake, 40 wolf); kept raw |
| drop_items | 0x113 | 40 | uint16 LE x20 | item ids (objects.dat numbering), 0 = empty slot |
| drop_amounts | 0x13B | 80 | uint32 LE x20 | parallel to drop_items; matches drops.txt amount column exactly |
| drop_chances | 0x18B | 40 | int16 LE x20 | parallel to drop_items; signed fraction, 32767 == 100% |
| variant_names | 0x1B6 | 100 | 5 x 20-char utf-8 | e.g. grass snake: `death snake`, `war snake`, `legendary snake`, `demon snake`, `grass snake o' death` |
| resistances | 0x223 | 6 x 1 | int8 | lightning, fire, magic, poison, holy, cold (in this order) |
| (padding) | 0x229 | 4 | - | always zero |
| exp | 0x22D | 4 | uint32 LE | |
| field_0x231 | 0x231 | 1 | uint8 | unknown small enum (0/1/2/4); kept raw |
| field_0x234 | 0x234 | 1 | uint8 | unknown flag (0/1); kept raw |
| field_0x236 | 0x236 | 1 | uint8 | unknown small enum (1-5); kept raw, is not religion |
| field_0x238 | 0x238 | 1 | uint8 | always 1; kept raw |
| description | 0x239 | 200 | utf-8, space-padded | may be empty (18 records) |
| lore_min | 0x301 | 2 | uint16 LE | lore_max = min + 20 (invariant in drops.txt data) |

## Drop tables

Yes — drops are in the file, as three parallel 20-slot arrays
(items / amounts / chances). 1,176 used slots across the 168
monsters; every item id is within the legacy objects.dat range
(1-438 of 454). Order and amounts reproduce drops.txt exactly
(grass snake: Snake Skin, Rodent Fur, Serpent Shield, Egg,
Gold Piece; wolf's 15 drops likewise, in order).

`drop_chances` are signed 16-bit fractions: 32767 == 100%
(`chance_percent = raw / 32767 * 100`, stored in
`monster_drops.chance`). No stored value exceeds 32767, and the
87 slots at exactly 32767 are the primary drops. Note the modern
server's old drops.txt printed percentages run at a median
~0.098x of this value (its primary drops print as 10%), so those
printed percentages are not the same quantity as the stored
fraction; the conversion here follows the stored int16 semantics.

One known divergence from drops.txt: snail's modern list has
Snail Shell twice (amounts 1 and 2); the binary has one slot.

## Fields not stored plainly

`armor_class`, `damage_min/max`, `critical_min/max`, `religion`
and `religion_exp` (columns kept from the old DB schema for
compatibility) have no plain field in this record — a full
offset/format scan against the old DB found no consistent match,
so they are derived server-side (skills/equipment) and are NULL
in scrapes of this file. Physical resistance is likewise not
among the six resistance bytes. Bytes 0x302+ after lore_min
contain further per-monster data (not yet identified) that the
schema does not read.
