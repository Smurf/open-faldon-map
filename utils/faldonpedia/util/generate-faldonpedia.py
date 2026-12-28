#!/usr/bin/env python3
"""Generate the single-page Faldonpedia (repo-root faldonpedia.html).

Reads db/faldon-data.sqlite and embeds all monsters, items, drops
and NPC locations as JSON into util/faldonpedia-template.html.
Routes in the page are hash-based deep links: #/monster/<id>,
#/item/<id> and #/npc/<npc_locations.id>.
"""
import json
import sqlite3
from pathlib import Path

HERE = Path(__file__).resolve().parent                    # util/
ROOT = HERE.parents[2]                                    # repo root
PUBLIC = ROOT / "public"  # site root (served dir)
DB = HERE.parent / "db/faldon-data.sqlite"
TEMPLATE = HERE / "faldonpedia-template.html"
OUT = PUBLIC / "faldonpedia.html"
TOKEN = "/*__FALDONPEDIA_DATA__*/"

WEAPON_TYPES = {0: "unclassified", 1: "sword", 2: "mace", 3: "axe",
                4: "staff", 5: "bow"}


def main():
    db = sqlite3.connect(DB)
    db.row_factory = sqlite3.Row

    monsters = []
    drops_by_monster = {}
    for r in db.execute("SELECT * FROM monster_drops ORDER BY monster_id, id"):
        drops_by_monster.setdefault(r["monster_id"], []).append(
            {"item_id": r["item_id"], "amount": r["amount"], "chance": r["chance"]})
    for r in db.execute("SELECT * FROM monsters ORDER BY id"):
        monsters.append({
            "id": r["id"], "name": r["name"], "exp": r["exp"],
            "hit_points": r["hit_points"], "mana_points": r["mana_points"],
            "lore_min": r["lore_min"], "lore_max": r["lore_max"],
            "taming_min": r["taming_min"], "taming_max": r["taming_max"],
            "resistances": json.loads(r["resistances"]),
            "variant_names": json.loads(r["variant_names"]),
            "description": r["description"],
            "drops": drops_by_monster.get(r["id"], []),
        })

    dropped_by = {}
    for m in monsters:
        for d in m["drops"]:
            dropped_by.setdefault(d["item_id"], []).append(
                {"monster_id": m["id"], "amount": d["amount"], "chance": d["chance"]})

    items = []
    for r in db.execute("""
            SELECT i.*, e.block, e.requirements, e.stat_mods, e.resistances,
                   w.weapon_type, w.minimum_damage, w.maximum_damage,
                   w.attack_rating, w.type_attributes
            FROM items i JOIN equipable e USING (id)
            LEFT JOIN weapons w USING (id) ORDER BY i.id"""):
        weapon = None
        if r["weapon_type"] is not None:
            weapon = {
                "weapon_type_name": WEAPON_TYPES.get(r["weapon_type"], "unknown"),
                "minimum_damage": r["minimum_damage"],
                "maximum_damage": r["maximum_damage"],
                "attack_rating": r["attack_rating"],
                "type_attributes": json.loads(r["type_attributes"]),
            }
        items.append({
            "id": r["id"], "name": r["name"], "plural_name": r["plural_name"],
            "weight": r["weight"], "type_name": r["type"],
            "block": r["block"],
            "requirements": json.loads(r["requirements"]),
            "stat_mods": json.loads(r["stat_mods"]),
            "resistances": json.loads(r["resistances"]),
            "weapon": weapon,
            "dropped_by": dropped_by.get(r["id"], []),
        })
    # type column is the numeric enum in the DB; resolve names for display
    type_names = {r["id"]: r["type"] for r in db.execute("SELECT * FROM item_type")}
    for it in items:
        it["type_name"] = type_names.get(it["type_name"], "unknown")

    # One entry per npc_locations row: an NPC is a -vendor- spawn
    # at a place, named by script_name when the source provides one
    # (currently always NULL). monster_id is always the -vendor-
    # monster (10), kept per-row so the page can link back to it.
    npcs = [{"id": r["id"], "monster_id": r["monster_id"],
             "x": r["x"], "y": r["y"], "z": r["z"],
             "map_id": r["map_id"], "script_name": r["script_name"]}
            for r in db.execute("SELECT * FROM npc_locations ORDER BY id")]

    data = json.dumps({"monsters": monsters, "items": items, "npcs": npcs},
                      separators=(",", ":")).replace("</", "<\\/")
    html = TEMPLATE.read_text()
    assert TOKEN in html, f"template missing data token {TOKEN}"
    OUT.write_text(html.replace(TOKEN, data))
    print(f"wrote {OUT} ({len(monsters)} monsters, {len(items)} items, "
          f"{len(npcs)} npcs)")


if __name__ == "__main__":
    main()
