"""xex_patch.py: X-Blades JP default.xex with V-SYNC and SUBTITLE SIZE options.

  python xex_patch.py <orig default.xex> <cave.bin> <syms.txt> <out default.xex>

cave.bin = data/options_cave.bin, data/options_cave.s linked at 0x825fb820 (see NOTES below); syms.txt = data/options_cave.syms, `nm` of the
linked elf (entry points cave1..cave4).
Patches four call sites to the cave entries, writes the cave into the zero tail of .text,
rebuilds the xex (xexbuild: encryption NONE, compression BASIC) and checks the hash chain.

NOTES: assemble with PowerPC big-endian binutils:
  as -mregnames -a32 -mppc64 -mbig; ld -EB -m elf32ppc -Ttext=0x825fb820
  --defsym=SETBOOL=0x8225efc0 --defsym=GETBOOL=0x82263fd0 --defsym=GETREAL=0x82264080
  --defsym=SETREAL=0x8225f1f0 --defsym=GETBLK=0x82263c50 --defsym=FONTID=0x821da1b0
  --defsym=VSTR=0x820784f8 --defsym=GSTR=0x8204e74c --defsym=ROOTPTR=0x8268046c
  --defsym=DEVPTR=0x82703168; objcopy -O binary
"""
import struct
import sys

from xexcommon import IMAGE_FLAG_PAGE_SIZE_4KB, Xex2, be32, unpack_basic
from xexbuild import build_xex
from xexverify import verify

BASE = 0x82000000
CAVE = 0x825fb820
CAVE_END_LIMIT = 0x825fba00          # .embsec_ starts here; .text raw data ends here
TEXT_VEND = 0x825fb814               # end of .text virtual size
SETBOOL = 0x8225efc0
GETREAL = 0x82264080
FONTID = 0x821da1b0
# (site, original target, cave entry name)
SITES = [
    (0x820e8bb4, SETBOOL, 'cave1'),   # hd_video setBool, global -> flat copy
    (0x820e8f7c, SETBOOL, 'cave2'),   # hd_video setBool, flat -> global copy
    (0x820e9190, GETREAL, 'cave3'),   # gamma getReal in settings apply
    (0x8235d3cc, FONTID, 'cave4'),    # video subtitle font name -> id
]


def load_syms(path):
    syms = {}
    for line in open(path):
        p = line.split()
        if len(p) == 3:
            syms[p[2]] = int(p[0], 16)
    return syms


def b_target(word, at):
    if (word & 0xfc000003) != 0x48000000:
        return None
    d = word & 0x03fffffc
    if d & 0x02000000:
        d -= 0x04000000
    return (at + d) & 0xffffffff
VSTR = 0x820784f8


def bl_target(word, at):
    if (word & 0xfc000003) != 0x48000001:
        return None
    d = word & 0x03fffffc
    if d & 0x02000000:
        d -= 0x04000000
    return (at + d) & 0xffffffff


def make_bl(at, to):
    d = to - at
    if not -0x2000000 <= d < 0x2000000:
        raise ValueError('bl out of range %08x -> %08x' % (at, to))
    return 0x48000001 | (d & 0x03fffffc)


def main(src, cave_path, syms_path, dst):
    xex = open(src, 'rb').read()
    image, x = unpack_basic(xex)
    img = bytearray(image)
    cave = open(cave_path, 'rb').read()
    syms = load_syms(syms_path)

    if img[VSTR - BASE:VSTR - BASE + 6] != b'vsync\0':
        raise SystemExit('"vsync" string not at %08x' % VSTR)
    if CAVE + len(cave) > CAVE_END_LIMIT or CAVE < TEXT_VEND:
        raise SystemExit('cave does not fit')
    if any(img[TEXT_VEND - BASE:CAVE_END_LIMIT - BASE]):
        raise SystemExit('cave area not zero')
    if syms.get('cave1') != CAVE:
        raise SystemExit('cave1 not at the cave start')
    img[CAVE - BASE:CAVE - BASE + len(cave)] = cave

    for at, orig, name in SITES:
        entry = syms[name]
        if not CAVE <= entry < CAVE + len(cave):
            raise SystemExit('%s outside the cave' % name)
        w = struct.unpack_from('>I', img, at - BASE)[0]
        if bl_target(w, at) != orig:
            raise SystemExit('site %08x: %08x is not bl %08x' % (at, w, orig))
        struct.pack_into('>I', img, at - BASE, make_bl(at, entry))
        if name == 'cave4':
            # cave4 ends in a tail branch to the original target
            words = [struct.unpack_from('>I', img, a - BASE)[0] for a in range(entry, CAVE + len(cave), 4)]
            if not any(b_target(x, entry + 4 * i) == orig for i, x in enumerate(words)):
                raise SystemExit('cave4 never branches to %08x' % orig)
        else:
            # the cave entry must call the original target first
            first_bl = struct.unpack_from('>I', img, entry + 0xc - BASE)[0]
            if bl_target(first_bl, entry + 0xc) != orig:
                raise SystemExit('cave entry %08x does not call %08x first' % (entry, orig))

    diff = [i for i in range(len(image)) if image[i] != img[i]]
    words = sorted({(i & ~3) + BASE for i in diff})
    outside = [a for a in words if not (CAVE <= a < CAVE + len(cave)) and a not in [s[0] for s in SITES]]
    if outside:
        raise SystemExit('stray changes: %s' % [hex(a) for a in outside])

    hsize = be32(xex, 8)
    out = build_xex(xex[:hsize], bytes(img))
    with open(dst, 'wb') as f:
        f.write(out)

    back, _ = unpack_basic(out)
    if bytes(back[:len(img)]) != bytes(img):
        raise SystemExit('rebuilt image differs')
    v = verify(out[:be32(out, 8)], back)
    print('changed words: %d (%d sites + %d cave)' % (len(words), len(SITES), len(words) - len(SITES)))
    print('verify:', v)
    if v['matched'] != v['blocks'] or not v['header_digest_ok']:
        raise SystemExit('hash chain FAIL')
    # page flags of the cave page (info low bits: 1 = code?) for the log
    s = x.security()
    ps = 0x1000 if s['image_flags'] & IMAGE_FLAG_PAGE_SIZE_4KB else 0x10000
    off = 0
    for pc, info, _, _ in x.page_descriptors():
        if off <= CAVE - BASE < off + pc * ps:
            print('cave page block: start %08x pages %d info %#x' % (BASE + off, pc, info))
        if off <= 0x820e9190 - BASE < off + pc * ps:
            print('site page block: start %08x pages %d info %#x' % (BASE + off, pc, info))
        off += pc * ps
    print('wrote', dst, 'PASS')


if __name__ == '__main__':
    main(*sys.argv[1:5])
