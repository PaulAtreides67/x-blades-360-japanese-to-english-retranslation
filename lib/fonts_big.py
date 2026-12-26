#!/usr/bin/env python3
"""fonts_big.py: add bigger copies of the "system" font to an X-Blades gui/fonts.*.bin (DFB v3).

  python fonts_big.py <in fonts.bin> <out fonts.bin>

Adds one font per entry of BIG ("subtitle_l" = 130 %, "subtitle_xl" = 150 %), made from "system":
same glyph images and texture coordinates, every pixel box, advance and line metric scaled.
They go after the last font record, before the texture entry; the font count at offset 4 grows.

DFB v3 layout (big-endian), worked out from the English bins:
  0x00 "DFB\\x03"   0x04 u32 font count   0x08 first record
  record at h: u32 size (bytes after this word; next record at h + 4 + size)
    b = h + 4; fields are listed from h, but the offsets stored in them count from b
    h+0x04 gt (glyph table)   h+0x08 glyph count   h+0x0c page table   h+0x10 page count - 1 (0xff)
    h+0x14 end-of-pages offset   h+0x18 texture count   h+0x1c u8 x4 + s16 x2 line metrics
    h+0x24 256 x u16 char -> glyph map (Latin-1)   h+0x224 8 bytes, unknown, copied   h+0x22c name, NUL, zero pad; gt = align8(0x228 + len + 1)
    glyph (0x18 bytes): f32 u0 v0 u1 v1, s8 x0 y0 x1 y1 (pixel box from the pen), s16 advance, s16 texture
    page table: (page count) x {u32 map offset or 0xffffffff, u16 first, u16 count}
  after the last font: the texture entry (u32 size, DDSx data), shared by every font.
"""
import struct
import sys

BIG = [("subtitle_l", 1.3), ("subtitle_xl", 1.5)]
GLYPH = 0x18


def u32(d, o):
    return struct.unpack_from(">I", d, o)[0]


def records(d):
    """[(name, start, end)] for each font, then the offset of the texture entry."""
    if d[:4] != b"DFB\x03":
        raise ValueError("not a DFB v3 font file")
    n = u32(d, 4)
    out = []
    h = 8
    for _ in range(n):
        size = u32(d, h)
        name = d[h + 0x22c:d.index(b"\0", h + 0x22c)].decode("ascii")
        out.append((name, h, h + 4 + size))
        h += 4 + size
    return out, h


def gt_for(name):
    return (0x228 + len(name) + 1 + 7) & ~7


def scaled_copy(d, h, end, name, k):
    rec = bytearray(d[h:end])
    old_gt = u32(rec, 4)
    new_gt = gt_for(name)
    delta = new_gt - old_gt
    # name area: from 0x22c up to the glyph table (b + gt = h + 4 + gt)
    name_area = name.encode("ascii") + b"\0"
    name_area += b"\0" * (4 + new_gt - 0x22c - len(name_area))
    rec = rec[:0x22c] + bytearray(name_area) + rec[4 + old_gt:]
    size, gt, cnt, pages, pmax, pend, tc = struct.unpack_from(">7I", rec, 0)
    struct.pack_into(">7I", rec, 0, size + delta, new_gt, cnt, pages + delta, pmax, pend + delta, tc)
    # line metrics
    m = list(struct.unpack_from(">4B2h", rec, 0x1c))
    m = [min(255, round(v * k)) for v in m[:4]] + [round(v * k) for v in m[4:]]
    struct.pack_into(">4B2h", rec, 0x1c, *m)
    # glyphs
    b = 4
    for i in range(cnt):
        o = b + new_gt + i * GLYPH
        box = struct.unpack_from(">4b", rec, o + 16)
        adv, tex = struct.unpack_from(">hh", rec, o + 20)
        nb = [round(v * k) for v in box]
        if any(not -128 <= v <= 127 for v in nb):
            raise ValueError("glyph %d box %r does not fit at x%.2f" % (i, box, k))
        struct.pack_into(">4b", rec, o + 16, *nb)
        struct.pack_into(">h", rec, o + 20, round(adv * k))
    # page table: map offsets are relative to b
    for p in range(pmax + 1):
        o = b + pages + delta + p * 8
        off = u32(rec, o)
        if off != 0xffffffff:
            struct.pack_into(">I", rec, o, off + delta)
    if len(rec) != 4 + size + delta:
        raise AssertionError("record length")
    return bytes(rec)


def add_big(d):
    """Returns d (a fonts.*.bin) with the BIG fonts added."""
    recs, tex = records(d)
    names = [r[0] for r in recs]
    if "system" not in names:
        raise SystemExit('no "system" font')
    for name, _ in BIG:
        if name in names:
            raise SystemExit("%s already present" % name)
    _, h, end = recs[names.index("system")]
    added = b"".join(scaled_copy(d, h, end, name, k) for name, k in BIG)
    out = bytearray(d[:tex] + added + d[tex:])
    struct.pack_into(">I", out, 4, len(recs) + len(BIG))
    # check: walk again, the new fonts must read back and the texture entry must be intact
    recs2, tex2 = records(bytes(out))
    if [r[0] for r in recs2] != names + [n for n, _ in BIG]:
        raise SystemExit("walk-back names differ")
    if bytes(out[tex2:]) != d[tex:]:
        raise SystemExit("texture entry changed")
    return bytes(out)


def main(src, dst):
    d = open(src, "rb").read()
    out = add_big(d)
    open(dst, "wb").write(out)
    print("%s: +%s, %d -> %d bytes" % (dst, ", ".join(n for n, _ in BIG), len(d), len(out)))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(sys.argv[1], sys.argv[2])
