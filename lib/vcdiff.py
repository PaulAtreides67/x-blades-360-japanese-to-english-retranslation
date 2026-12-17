"""vcdiff.py: pure-Python VCDIFF decoder (RFC 3284), enough for xdelta3 output.

  python vcdiff.py <source> <patch> <out>
  decode(source_bytes, patch_bytes) -> target bytes

Supported: the default code table, source and target segments, the xdelta3
extensions VCD_APPHEADER (header bit 2, skipped) and VCD_ADLER32 (window bit 2,
checked). Not supported: secondary compression and custom code tables (make the
patch with xdelta3 -S none). Raises ValueError on any malformed input.
"""
import sys
import zlib

MAGIC = b"\xd6\xc3\xc4\x00"
VCD_DECOMPRESS = 0x01
VCD_CODETABLE = 0x02
VCD_APPHEADER = 0x04
VCD_SOURCE = 0x01
VCD_TARGET = 0x02
VCD_ADLER32 = 0x04

NOOP, ADD, RUN, COPY = 0, 1, 2, 3
S_NEAR = 4
S_SAME = 3


def _default_code_table():
    """RFC 3284 section 5.6: 256 entries of (type1, size1, mode1, type2, size2, mode2)."""
    t = [(RUN, 0, 0, NOOP, 0, 0)]
    t += [(ADD, s, 0, NOOP, 0, 0) for s in range(0, 18)]
    for mode in range(9):
        t.append((COPY, 0, mode, NOOP, 0, 0))
        t += [(COPY, s, mode, NOOP, 0, 0) for s in range(4, 19)]
    for mode in range(6):
        for add in range(1, 5):
            t += [(ADD, add, 0, COPY, s, mode) for s in range(4, 7)]
    for mode in range(6, 9):
        for add in range(1, 5):
            t.append((ADD, add, 0, COPY, 4, mode))
    for mode in range(9):
        t.append((COPY, 4, mode, ADD, 1, 0))
    assert len(t) == 256
    return t


CODE_TABLE = _default_code_table()


class _Reader:
    def __init__(self, data, pos=0, end=None):
        self.d = data
        self.p = pos
        self.end = len(data) if end is None else end

    def byte(self):
        if self.p >= self.end:
            raise ValueError("vcdiff: unexpected end of data")
        b = self.d[self.p]
        self.p += 1
        return b

    def varint(self):
        v = 0
        for _ in range(5):
            b = self.byte()
            v = (v << 7) | (b & 0x7f)
            if not b & 0x80:
                if v > 0xffffffff:
                    raise ValueError("vcdiff: integer too large")
                return v
        raise ValueError("vcdiff: integer too long")

    def take(self, n):
        if n < 0 or self.p + n > self.end:
            raise ValueError("vcdiff: section runs past end of data")
        s = self.d[self.p:self.p + n]
        self.p += n
        return s


def decode(source, patch):
    r = _Reader(patch)
    if r.take(4) != MAGIC:
        raise ValueError("vcdiff: not a VCDIFF file")
    hdr = r.byte()
    if hdr & VCD_DECOMPRESS:
        raise ValueError("vcdiff: secondary compression is not supported")
    if hdr & VCD_CODETABLE:
        raise ValueError("vcdiff: custom code tables are not supported")
    if hdr & ~(VCD_DECOMPRESS | VCD_CODETABLE | VCD_APPHEADER):
        raise ValueError("vcdiff: unknown header bits %#x" % hdr)
    if hdr & VCD_APPHEADER:
        r.take(r.varint())

    out = bytearray()
    while r.p < r.end:
        win = r.byte()
        if win & ~(VCD_SOURCE | VCD_TARGET | VCD_ADLER32):
            raise ValueError("vcdiff: unknown window bits %#x" % win)
        if (win & VCD_SOURCE) and (win & VCD_TARGET):
            raise ValueError("vcdiff: window has both source and target segments")
        seg = b""
        if win & (VCD_SOURCE | VCD_TARGET):
            seg_len = r.varint()
            seg_pos = r.varint()
            base = source if win & VCD_SOURCE else out
            if seg_pos + seg_len > len(base):
                raise ValueError("vcdiff: segment past end of %s"
                                 % ("source" if win & VCD_SOURCE else "target"))
            seg = bytes(base[seg_pos:seg_pos + seg_len])
        enc_len = r.varint()
        enc_end = r.p + enc_len
        if enc_end > r.end:
            raise ValueError("vcdiff: window runs past end of file")
        tgt_len = r.varint()
        if r.byte() != 0:
            raise ValueError("vcdiff: compressed sections are not supported")
        data_len = r.varint()
        inst_len = r.varint()
        addr_len = r.varint()
        checksum = None
        if win & VCD_ADLER32:
            c = r.take(4)
            checksum = (c[0] << 24) | (c[1] << 16) | (c[2] << 8) | c[3]
        data = _Reader(patch, r.p, r.p + data_len)
        inst = _Reader(patch, data.end, data.end + inst_len)
        addr = _Reader(patch, inst.end, inst.end + addr_len)
        if addr.end != enc_end:
            raise ValueError("vcdiff: section lengths do not match the window length")

        near = [0] * S_NEAR
        next_slot = 0
        same = [0] * (S_SAME * 256)
        seg_len = len(seg)
        t = bytearray()

        def do_copy(size, mode):
            nonlocal next_slot
            here = seg_len + len(t)
            if mode == 0:
                a = addr.varint()
            elif mode == 1:
                a = here - addr.varint()
            elif mode < 2 + S_NEAR:
                a = near[mode - 2] + addr.varint()
            else:
                a = same[(mode - 2 - S_NEAR) * 256 + addr.byte()]
            if not 0 <= a < here:
                raise ValueError("vcdiff: copy address %d out of range" % a)
            near[next_slot] = a
            next_slot = (next_slot + 1) % S_NEAR
            same[a % (S_SAME * 256)] = a
            n = size
            if a < seg_len:
                take = min(n, seg_len - a)
                t.extend(seg[a:a + take])
                n -= take
                a = 0
            else:
                a -= seg_len
            # from the target window itself; may overlap what is being written
            while n > 0:
                avail = len(t) - a
                take = min(n, avail)
                t.extend(t[a:a + take])
                a += take
                n -= take

        while inst.p < inst.end:
            entry = CODE_TABLE[inst.byte()]
            for typ, size, mode in ((entry[0], entry[1], entry[2]),
                                    (entry[3], entry[4], entry[5])):
                if typ == NOOP:
                    continue
                if size == 0:
                    size = inst.varint()
                if typ == ADD:
                    t.extend(data.take(size))
                elif typ == RUN:
                    t.extend(data.take(1) * size)
                else:
                    do_copy(size, mode)
                if len(t) > tgt_len:
                    raise ValueError("vcdiff: window output longer than declared")
        if len(t) != tgt_len:
            raise ValueError("vcdiff: window output %d bytes, expected %d" % (len(t), tgt_len))
        if data.p != data.end or addr.p != addr.end:
            raise ValueError("vcdiff: unused data in window")
        if checksum is not None and zlib.adler32(bytes(t)) != checksum:
            raise ValueError("vcdiff: window checksum mismatch")
        out += t
        r.p = enc_end
    return bytes(out)


def main(argv):
    if len(argv) != 4:
        print("usage: vcdiff.py <source> <patch> <out>", file=sys.stderr)
        return 2
    with open(argv[1], "rb") as f:
        src = f.read()
    with open(argv[2], "rb") as f:
        patch = f.read()
    try:
        out = decode(src, patch)
    except ValueError as e:
        print("ERROR: %s" % e, file=sys.stderr)
        return 1
    with open(argv[3], "wb") as f:
        f.write(out)
    print("wrote %s (%d bytes)" % (argv[3], len(out)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
