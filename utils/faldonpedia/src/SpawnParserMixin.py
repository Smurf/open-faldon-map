import csv


class SpawnParserMixin:
    """Parser for monster-spawns.txt rows.

    Mirrors MonsterParserMixin / ItemParserMixin for the text spawn
    table instead of a binary .dat record. The source file is the one
    the map viewer loads (public/monster-spawns.txt, see
    js/faldon-map.js loadSpawns()): header X,Y,Z,MapID,MobType with an
    optional sixth ScriptName column (present in the old
    monster-spawns-new.txt, where it named individual -vendor- NPCs;
    absent -- i.e. all rows have 5 fields -- in the current file).

    parse_spawn_lines() yields one validated dict per data row:
    {"x", "y", "z", "map_id", "monster_id", "script_name"}, with
    script_name None when the column is missing or empty.
    """

    __abstract__ = True

    # DB field -> source header name (lower-cased, whitespace removed).
    _HEADER = {"x": "x", "y": "y", "z": "z",
               "map_id": "mapid", "monster_id": "mobtype",
               "script_name": "scriptname"}
    _FIELDS = ("x", "y", "z", "map_id", "monster_id", "script_name")
    _INT_FIELDS = ("x", "y", "z", "map_id", "monster_id")
    # Maps are 512x512 tiles (see MAP_SPAWNS_NOTES.md).
    _MAX_XY = 511

    @classmethod
    def parse_spawn_lines(cls, lines):
        """Yield validated spawn dicts from an iterable of text lines."""
        reader = csv.reader(lines)
        header = None  # db field per column, once the header row is seen
        for line_no, row in enumerate(reader, start=1):
            row = [field.strip() for field in row]
            if not row or all(not field for field in row):
                continue
            lowered = [field.lower().replace(" ", "") for field in row]
            if lowered[:5] == [cls._HEADER[f] for f in cls._FIELDS[:5]]:
                if len(row) > 6 or (len(row) == 6
                                    and lowered[5] != cls._HEADER["script_name"]):
                    raise ValueError(
                        f"line {line_no}: bad header {row!r} "
                        f"(expected X,Y,Z,MapID,MobType[,ScriptName])")
                header = list(cls._FIELDS[:len(row)])
                continue
            if header is None:
                # Headerless file: assume the canonical column order.
                header = list(cls._FIELDS)
            yield cls._parse_row(row, header, line_no)

    @classmethod
    def _parse_row(cls, row, header, line_no):
        if len(row) > len(header):
            raise ValueError(
                f"line {line_no}: {len(row)} columns, "
                f"expected at most {len(header)}")
        parsed = dict(zip(header, row))
        out = {}
        for field in cls._INT_FIELDS:
            if field not in parsed:
                raise ValueError(f"line {line_no}: missing {field} column")
            try:
                out[field] = int(parsed[field])
            except ValueError:
                raise ValueError(
                    f"line {line_no}: {field}={parsed[field]!r} "
                    f"is not an integer") from None
        for field in ("x", "y"):
            if not 0 <= out[field] <= cls._MAX_XY:
                raise ValueError(
                    f"line {line_no}: {field}={out[field]} "
                    f"outside 0..{cls._MAX_XY}")
        for field in ("z", "map_id", "monster_id"):
            if out[field] < 0:
                raise ValueError(
                    f"line {line_no}: {field}={out[field]} is negative")
        out["script_name"] = parsed.get("script_name") or None
        return out
