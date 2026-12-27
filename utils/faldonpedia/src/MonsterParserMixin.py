import struct


class MonsterParserMixin:
    """Schema-driven parser for monsters.dat records.

    Mirrors ItemParserMixin (see ItemParserMixin.py) but with the
    formats monsters.dat actually uses: little-endian scalars,
    fixed-size numeric/string arrays for the drop tables and
    variant names, and space-padded strings kept verbatim (no
    title-casing).
    """

    __abstract__ = True

    _SCALARS = {
        "uint8": "<B",
        "int8": "<b",
        "uint16": "<H",
        "uint32": "<I",
    }

    def read_field(self, spec):
        off = int(spec["address"], 16)
        length = int(spec["length"], 16)
        fmt = spec["format"]
        if fmt == "utf-8":
            return self.bin_data[off:off + length].decode("utf-8", "replace").rstrip()
        if fmt == "utf8_array":
            item_len = int(spec["item_length"], 16)
            return [self.bin_data[off + i * item_len:off + (i + 1) * item_len]
                    .decode("utf-8", "replace").rstrip()
                    for i in range(length // item_len)]
        if fmt in self._SCALARS:
            return struct.unpack_from(self._SCALARS[fmt], self.bin_data, off)[0]
        if fmt in ("uint16_array", "int16_array", "uint32_array"):
            code = {"uint16_array": "<H", "int16_array": "<h",
                    "uint32_array": "<I"}[fmt]
            size = struct.calcsize(code)
            return [struct.unpack_from(code, self.bin_data, off + i * size)[0]
                    for i in range(length // size)]
        raise ValueError(f"field format of {fmt} not defined...")

    def parse_per_schema(self, item_data, schema, schema_part):
        for field, spec in schema[schema_part].items():
            if "address" not in spec:
                item_data[field] = {}
                self.parse_per_schema(item_data[field], schema[schema_part], field)
            else:
                item_data[field] = self.read_field(spec)
