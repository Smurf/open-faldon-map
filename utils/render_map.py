#!/usr/bin/env python3
"""Render full-resolution (16384x8192) PNG maps from legacy Faldon .map files.

Port of the reference renderer in the supplied PC1Edit tool
(Manager.dll: PC1Manager + MapManager.GenerateMap), which is the
format's authoritative reader:

  * Default map set is ONLY <faldon-dir>/Maps/nm*.map (the patched
    maps 2,4,5,7,8,9). Maps with no patched version (1, 3, 6) are
    rendered by explicit request only: --map nm1 falls back to the
    2009 root-level <faldon-dir>/nm1.map, and says so.
  * Tile index: 512x512 tiles, column-major (x*512+y)*8; u32 = first
    object-record offset, u16@4/u16@6 = base icons (id = value &
    0x1FFF, frame = value >> 14). Object records are the 24-byte
    chains described in MAP_SPAWNS_NOTES.md; per record, u16@20 is
    item1 (ArtDir/3), u16@22 seeds the next layer's icon1
    (ArtDir/1), and '&' records carry item2 (u16@5, frame byte@7).
  * Tile/object sprites are PC1 files (ArtDir/1 for icons,
    ArtDir/3 for items) decoded by pc1_decode() below: a u16
    command stream (0x4000 literal palette-index pairs, 0x8000
    skip, 0xC000 end-of-row, 0x0000 end) against the generated
    256x256 colour palette from PC1Manager.GenerateColorPallete.
    Pure black is transparent (the reference MakeTransparent(Black)
    for icons; applied to items too, whose reference code path
    forgot it — visually required).
  * Geometry is the reference's: sectors of 32x32 tiles drawn
    layer by layer (10 layers, +96px raised each in sector space),
    composited at half scale into 16384x8192, i.e. tile step
    16x8px, ground sprites scaled to 32px wide, bottom-aligned to
    (x+y)*8 - layer*48. Sprites are downscaled with NEAREST (bilinear was tried
    and rejected: it fringes tile edges and muddies alpha) (the reference's sector downscale is
    equivalent geometry; interpolation differs slightly).

Usage:
  render_map.py [--faldon-dir ../Faldon] [--out-dir public/static/maps/huge]
                [--map nm7 ...] [--dzsave]
Defaults: every nm*.map under <faldon-dir>/Maps, PNGs named
<mapnumber>.png in the out dir. With --dzsave, each rendered PNG
is also tiled for OpenSeadragon via:
  vips dzsave <n>.png <n> --vips-concurrency=16 --overlap 16 --compression 9 --suffix .png
(requires libvips' vips on PATH; produces <n>.dzi + <n>_files/).
PNG tiles preserve transparency outside the diamond; JPEG tiles
would flatten it to opaque white.
"""
import argparse
import shutil
import struct
import subprocess
import sys
import time
from pathlib import Path

from PIL import Image

W = H = 512
INDEX = 0x200000
OUT_W, OUT_H = 16384, 8192

# ---------------------------------------------------------------- palette
def _generate_palette():
    cpal = [[None] * 256 for _ in range(256)]
    for i in range(256):
        for j in range(256):
            num = j // 2 * 2
            num2 = (j % 8) * 32
            num3 = i * 8
            num3 += i % 8
            while num3 > 255:
                num3 -= 256
                num2 += 4
            num2 += num2 % 2
            while num2 > 255:
                num2 -= 256
                num += 2
            num += num % 2
            while num > 255:
                num -= 256
            cpal[i][j] = (num, num2, num3)
    return cpal


CPAL = _generate_palette()

# ------------------------------------------------------------------- PC1
def decode_pc1(path):
    """Decode a PC1 file to an RGBA PIL image (black = transparent)."""
    d = Path(path).read_bytes()
    if len(d) < 32:
        return None
    magic, w, h = struct.unpack_from("<III", d, 0)
    if magic != 1714504528:  # 'PC1f'
        return None
    seek_extra = struct.unpack_from("<I", d, 24)[0]
    if struct.unpack_from("<I", d, 28)[0] != 0:
        return None
    data = d[32 + seek_extra:]
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    px = img.load()
    x = y = 0
    i = 0
    while i + 1 < len(data):
        cmd = struct.unpack_from("<H", data, i)[0]
        i += 2
        tag, n = cmd & 0xC000, cmd & 0x3FFF
        if tag == 0:
            break
        elif tag == 0x4000:
            for _ in range(n):
                if i + 1 >= len(data):
                    break
                rgb = CPAL[data[i]][data[i + 1]]
                i += 2
                if 0 <= x < w and 0 <= y < h and rgb != (0, 0, 0):
                    px[x, y] = rgb + (255,)
                x += 1
        elif tag == 0x8000:
            x += n
        else:  # 0xC000 end of row (reference resets x to 0)
            y += 1
            x = 0
    return img


def get_image_width(pic):
    if pic in (282, 283, 285):
        return 112
    if pic == 284:
        return 104
    if pic in (27, 286, 288):
        return 96
    if pic in (287, 289):
        return 100
    if pic in (255, 266, 431, 432, 433, 434, 444, 445, 448, 449, 450,
               451, 452, 453, 454, 455, 456, 457, 458, 459, 460, 461,
               476, 477, 478, 479, 480, 481, 482, 483):
        return 128
    if pic == 441:
        return 192
    if pic == 487:
        return 92
    if pic == 488:
        return 176
    if pic == 489:
        return 220
    return 64


def get_image_height(pic):
    if 290 <= pic <= 298:
        return 32
    if pic in (442, 443):
        return 50
    if pic == 485:
        return 56
    if pic == 440:
        return 64
    if pic == 439:
        return 96
    if pic == 487:
        return 144
    if pic == 488:
        return 290
    if pic == 489:
        return 362
    if pic in (255, 553, 554):
        return 256
    if pic in (315, 316):
        return 224
    return 128


class SpriteCache:
    def __init__(self, artdir):
        self.artdir = Path(artdir)
        self.raw = {}    # path -> decoded image or None
        self.crops = {}  # (path, seq, kind_key) -> final-size image or None
        self.missing = 0

    def _load(self, path):
        if path not in self.raw:
            self.raw[path] = decode_pc1(path) if path.exists() else None
            if self.raw[path] is None:
                self.missing += 1
        return self.raw[path]

    def ground(self, icon, seq):
        """Icon sprite (ArtDir/1) cut to its frame, scaled to final size."""
        key = ("g", icon, seq)
        if key in self.crops:
            return self.crops[key]
        src = self._load(self.artdir / "1" / f"{icon}.pc1")
        result = None
        if src is not None:
            slice_w = 64 if src.width % 64 == 0 else src.width // 4
            crop_h = src.height if src.height <= 128 else get_image_height(icon)
            box = (slice_w * seq, 0, slice_w * seq + slice_w, min(crop_h, src.height))
            if box[0] < src.width:
                crop = src.crop(box)
                result = crop.resize((32, max(1, crop.height // 2)), Image.NEAREST)
        self.crops[key] = result
        return result

    def item(self, item, seq):
        """Item/wall sprite (ArtDir/3) cut to its frame, at final size."""
        key = ("i", item, seq)
        if key in self.crops:
            return self.crops[key]
        src = self._load(self.artdir / "3" / f"{item}.pc1")
        result = None
        if src is not None:
            w = get_image_width(item)
            crop_h = src.height if src.height <= 128 else 128
            box = (w * seq, 0, w * seq + w, min(crop_h, src.height))
            if box[0] < src.width:
                crop = src.crop(box)
                result = crop.resize((max(1, w // 2), max(1, crop.height // 2)),
                                     Image.NEAREST)
        self.crops[key] = result
        return result


# ------------------------------------------------------------------ .map
def parse_tiles(data):
    """Per-tile slot lists: [icon1, icon1idx, icon2, icon2idx,
    item1, item1idx, item2, item2idx] per layer slot."""
    tiles = []
    for idx in range(W * H):
        off, a, b = struct.unpack_from("<IHH", data, idx * 8)
        slots = [[a & 0x1FFF, a >> 14, b & 0x1FFF, b >> 14, 0, 0, 0, 0]]
        rec = off & 0x0FFFFFFF
        m = 0
        while rec and m < 8 and INDEX <= rec <= len(data) - 24:
            nxt = struct.unpack_from("<I", data, rec)[0] & 0x0FFFFFFF
            while len(slots) <= m:
                slots.append([0, 0, 0, 0, 0, 0, 0, 0])
            slot = slots[m]
            if data[rec + 4] == 38:  # '&' placed item
                slot[6] = struct.unpack_from("<H", data, rec + 5)[0]
                slot[7] = data[rec + 7]
            slot[5] = data[rec + 19]           # u16@18 >> 8
            slot[4] = struct.unpack_from("<H", data, rec + 20)[0] & 0x1FFF
            nxt_icon = struct.unpack_from("<H", data, rec + 22)[0]
            if nxt_icon:
                while len(slots) <= m + 1:
                    slots.append([0, 0, 0, 0, 0, 0, 0, 0])
                slots[m + 1][0] = nxt_icon & 0x1FFF
                slots[m + 1][1] = nxt_icon >> 14
            rec, m = nxt, m + 1
        tiles.append(slots)
    return tiles


def render_map(map_path, artdir, out_path):
    t0 = time.time()
    data = Path(map_path).read_bytes()
    tiles = parse_tiles(data)
    cache = SpriteCache(artdir)
    canvas = Image.new("RGBA", (OUT_W, OUT_H), (0, 0, 0, 0))
    drawn = 0

    for sr in range(16):
        for sc in range(16):
            for layer in range(10):
                for yy in range(32):
                    y = sr * 32 + yy
                    for xx in range(32):
                        x = sc * 32 + xx
                        slots = tiles[x * W + y]
                        if layer >= len(slots):
                            continue
                        s = slots[layer]
                        tile_x = OUT_W // 2 + (x - y) * 16
                        base_y = (x + y) * 8 - layer * 48

                        for icon, seq in ((s[0], s[1]), (s[2], s[3])):
                            if icon > 1:
                                spr = cache.ground(icon, seq)
                                if spr is not None:
                                    canvas.paste(spr, (tile_x, base_y - (spr.height - 16)),
                                                 spr)
                                    drawn += 1
                        for item, seq in ((s[4], s[5]), (s[6], s[7])):
                            if item:
                                spr = cache.item(item, seq)
                                if spr is not None:
                                    canvas.paste(
                                        spr,
                                        (tile_x - (spr.width - 32) // 2,
                                         base_y - (spr.height - 16)),
                                        spr)
                                    drawn += 1
        print(f"  sector row {sr + 1}/16 done ({time.time() - t0:.0f}s)", flush=True)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path)
    print(f"{map_path}: {drawn} sprites drawn, "
          f"{cache.missing} missing art files, "
          f"{time.time() - t0:.0f}s -> {out_path} ({out_path.stat().st_size/1e6:.1f} MB)")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--faldon-dir", default="../Faldon",
                    help="game directory containing Maps/ and ArtDir/ (default ../Faldon)")
    ap.add_argument("--out-dir", default="public/static/maps/huge")
    ap.add_argument("--dzsave", action="store_true",
                    help="also tile each PNG for OpenSeadragon with vips dzsave")
    ap.add_argument("--map", action="append", dest="maps",
                    help="map file stem to render (e.g. nm7); default: all in Maps/")
    a = ap.parse_args()

    faldon = Path(a.faldon_dir)
    maps_dir = faldon / "Maps"
    if not maps_dir.is_dir():
        print(f"no Maps directory at {maps_dir}", file=sys.stderr)
        return 2
    def resolve(m):
        stem = m[:-4] if m.endswith(".map") else m
        for cand in (maps_dir / f"{stem}.map", faldon / f"{stem}.map"):
            if cand.exists():
                if cand.parent != maps_dir:
                    print(f"note: {stem} has no patched Maps/ version, using {cand}")
                return cand
        return maps_dir / f"{stem}.map"

    if a.maps:
        paths = [resolve(m) for m in a.maps]
    else:
        paths = sorted(maps_dir.glob("nm*.map"))
    if not paths:
        print(f"no nm*.map files in {maps_dir}", file=sys.stderr)
        return 2
    for p in paths:
        if not p.exists():
            print(f"missing {p}", file=sys.stderr)
            return 2
        number = p.stem[2:] if p.stem.startswith("nm") else p.stem
        out_png = Path(a.out_dir) / f"{number}.png"
        render_map(p, faldon / "ArtDir", out_png)
        if a.dzsave:
            vips = shutil.which("vips")
            if not vips:
                print("error: --dzsave needs libvips (vips) on PATH", file=sys.stderr)
                return 2
            base = out_png.with_suffix("")
            print(f"dzsave {out_png} -> {base}.dzi", flush=True)
            subprocess.run([vips, "dzsave", out_png.name, base.name,
                            "--vips-concurrency=16", "--overlap", "16",
                            "--compression", "9", "--suffix", ".png"],
                           cwd=out_png.parent, check=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
