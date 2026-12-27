#!/usr/bin/env python3
"""Render the site's datatable HTML pages from db/faldon-data.sqlite.

Uses the Python sqlite3 module directly (the previous version
shellled out to the sqlite3 CLI) and writes items.html,
weapons.html, monsters.html and drops.html to public/.
"""
import html
import sqlite3
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

HERE = Path(__file__).resolve().parent            # util/
ROOT = HERE.parents[2]                            # repo root
PUBLIC = ROOT / "public"  # site root (served dir)
DB = HERE.parent / "db/faldon-data.sqlite"

ITEM_COLS = """
i.id, i.name,
json_extract(e.requirements, '$.str') AS str_req,
json_extract(e.requirements, '$.def') AS def_req,
json_extract(e.requirements, '$.con') AS con_req,
json_extract(e.requirements, '$.int') AS int_req,
json_extract(e.requirements, '$.stam') AS stam_req,
json_extract(e.requirements, '$.mag') AS mag_req,
json_extract(e.requirements, '$.level') AS level_req,
json_extract(e.stat_mods, '$.str') AS str_mod,
json_extract(e.stat_mods, '$.def') AS def_mod,
json_extract(e.stat_mods, '$.con') AS con_mod,
json_extract(e.stat_mods, '$.int') AS int_mod,
json_extract(e.stat_mods, '$.stam') AS stam_mod,
json_extract(e.stat_mods, '$.mag') AS mag_mod,
e.block,
json_extract(e.resistances, '$.lightning') AS lightning_res,
json_extract(e.resistances, '$.fire') AS fire_res,
json_extract(e.resistances, '$.poison') AS poison_res,
json_extract(e.resistances, '$.holy') AS holy_res,
json_extract(e.resistances, '$.magic') AS magic_res,
json_extract(e.resistances, '$.paralysis') AS paralysis_res,
i.weight"""

QUERIES = [
    ("drops.html", """
SELECT m.id, m.name, m.hit_points, m.mana_points, m.exp, i.name,
       m_d.amount, m_d.chance
FROM monster_drops m_d
INNER JOIN monsters m ON m_d.monster_id = m.id
INNER JOIN items i ON m_d.item_id = i.id;"""),
    ("items.html", f"""
SELECT {ITEM_COLS}
FROM items i JOIN equipable e USING (id) WHERE i.type != 1;"""),
    ("weapons.html", """
SELECT i.id, i.name, w.minimum_damage, w.maximum_damage,
       json_extract(e.requirements, '$.str') AS str_req,
       json_extract(e.requirements, '$.def') AS def_req,
       json_extract(e.requirements, '$.con') AS con_req,
       json_extract(e.requirements, '$.int') AS int_req,
       json_extract(e.requirements, '$.stam') AS stam_req,
       json_extract(e.requirements, '$.mag') AS mag_req,
       json_extract(e.requirements, '$.level') AS level_req,
       json_extract(e.stat_mods, '$.str') AS str_mod,
       json_extract(e.stat_mods, '$.def') AS def_mod,
       json_extract(e.stat_mods, '$.con') AS con_mod,
       json_extract(e.stat_mods, '$.int') AS int_mod,
       json_extract(e.stat_mods, '$.stam') AS stam_mod,
       json_extract(e.stat_mods, '$.mag') AS mag_mod,
       e.block,
       json_extract(e.resistances, '$.lightning') AS lightning_res,
       json_extract(e.resistances, '$.fire') AS fire_res,
       json_extract(e.resistances, '$.poison') AS poison_res,
       json_extract(e.resistances, '$.holy') AS holy_res,
       json_extract(e.resistances, '$.magic') AS magic_res,
       json_extract(e.resistances, '$.paralysis') AS paralysis_res,
       i.weight
FROM items i JOIN equipable e USING (id) JOIN weapons w USING (id)
WHERE i.type = 1;"""),
    ("monsters.html", "SELECT * FROM monsters;"),
]


def query_html(conn, sql):
    """Render a query result in sqlite3 CLI `.mode html` format."""
    cur = conn.execute(sql)
    cols = [d[0] for d in cur.description]
    out = ["<TR>" + "\n".join(f"<TH>{html.escape(c)}</TH>" for c in cols) + "\n</TR>"]
    for row in cur:
        cells = ["<TD></TD>" if v is None else f"<TD>{html.escape(str(v))}</TD>"
                 for v in row]
        out.append("<TR>" + "\n".join(cells) + "\n</TR>")
    return "\n".join(out) + "\n"


def main():
    env = Environment(loader=FileSystemLoader(str(HERE)))
    template = env.get_template("datatable-template.html.j2")
    conn = sqlite3.connect(DB)
    for filename, sql in QUERIES:
        rendered = template.render(sqlite_data=query_html(conn, sql))
        (PUBLIC / filename).write_text(rendered)
        print(f"wrote {PUBLIC / filename}")


if __name__ == "__main__":
    main()
