"""xexcommon.py: XEX2 header, key and image helpers shared by xexunpack.py, xexverify.py and peinfo.py.

Offsets follow xenia-project/xenia src/xenia/kernel/util/xex2_info.h (xex2_header, xex2_security_info,
xex2_opt_file_format_info, xex2_page_descriptor) and src/xenia/cpu/xex_module.cc:
  GetOptHeader (line ~69): key low byte 0x00 or 0x01 -> the 32-bit value stored in the optional header
  entry; any other low byte -> the entry value is an offset from the start of the header.
  ReadImage (line ~469): session key = AES-ECB-decrypt(retail key, security info aes_key at 0x150).
  ReadImageCompressed (line 654): the block chain of compression 2, see unblock_normal().
"""

import hashlib
import os as _os
import struct
import sys

sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))  # -I drops the script dir; lzx lives here

# AES comes from pycryptodome, the one package outside the standard library these tools need. pip installs it in
# the user site folder, which python -I leaves off the path, so that folder is added back.
import site  # noqa: E402
sys.path.append(site.getusersitepackages())
try:
    from Crypto.Cipher import AES  # noqa: E402
except ImportError:
    try:
        from Cryptodome.Cipher import AES  # noqa: E402  (Debian's python3-pycryptodome, used by the build image)
    except ImportError:
        sys.exit('xexcommon: pycryptodome is missing; install it with: python -m pip install --user pycryptodome')

import lzx  # noqa: E402  (LZX decoder for compression 2, sits beside this file)

RETAIL_KEY = bytes.fromhex('20B185A59D28FDC340583FBB0896BF91')
DEVKIT_KEY = bytes(16)

OPT_FILE_FORMAT_INFO = 0x000003FF
OPT_DELTA_PATCH_DESCRIPTOR = 0x000005FF
OPT_EXECUTION_INFO = 0x00040006
OPT_ENTRY_POINT = 0x00010100
OPT_IMAGE_BASE = 0x00010201

ENC_NONE = 0
ENC_NORMAL = 1
COMP_NONE = 0
COMP_BASIC = 1
COMP_NORMAL = 2
COMP_DELTA = 3

IMAGE_FLAG_PAGE_SIZE_4KB = 0x10000000


def be32(b, o=0):
    return struct.unpack_from('>I', b, o)[0]


def aes_ecb_decrypt(key, data):
    """xex_module.cc aes_decrypt_buffer with a zero IV on one block is plain ECB decryption."""
    return AES.new(key, AES.MODE_ECB).decrypt(data)


def aes_cbc_decrypt_zero_iv(key, data):
    """xex_module.cc aes_decrypt_buffer: CBC decryption with a zero IV, whole buffer in one call."""
    if len(data) % 16:
        raise ValueError('CBC data length %d is not a multiple of 16' % len(data))
    return AES.new(key, AES.MODE_CBC, bytes(16)).decrypt(data)


class Xex2:
    """Parsed XEX2 header (the first header_size bytes of the file)."""

    def __init__(self, data):
        if data[:4] != b'XEX2':
            raise ValueError('not an XEX2 file (magic %r)' % data[:4])
        self.data = data
        self.module_flags = be32(data, 4)
        self.header_size = be32(data, 8)
        self.security_offset = be32(data, 0x10)
        self.header_count = be32(data, 0x14)
        self.header = bytearray(data[:self.header_size])
        self.opts = {}
        for i in range(self.header_count):
            key, val = struct.unpack_from('>II', data, 0x18 + 8 * i)
            self.opts[key] = val

    def opt(self, key):
        """GetOptHeader: the 32-bit entry value. For pointer-type keys (low byte not 0x00/0x01) this is
        an offset from the start of the header; for value-type keys it is the value itself."""
        return self.opts.get(key)

    def file_format(self, header=None):
        """xex2_opt_file_format_info at its header offset."""
        header = self.header if header is None else header
        off = self.opt(OPT_FILE_FORMAT_INFO)
        if off is None:
            return None
        info_size, enc, comp = struct.unpack_from('>IHH', header, off)
        ff = {'offset': off, 'info_size': info_size, 'encryption': enc, 'compression': comp}
        if comp == COMP_BASIC:
            n = (info_size - 8) // 8
            ff['basic_blocks'] = [struct.unpack_from('>II', header, off + 8 + 8 * i) for i in range(n)]
        elif comp in (COMP_NORMAL, COMP_DELTA):
            ff['window_size'] = be32(header, off + 8)
            ff['first_block'] = (be32(header, off + 12), bytes(header[off + 16:off + 36]))
        return ff

    def sec(self, header=None):
        """Offsets into xex2_security_info (xex2_info.h); header defaults to the parsed header."""
        return self.security_offset if header is None else be32(header, 0x10)

    def security(self, header=None):
        header = self.header if header is None else header
        s = be32(header, 0x10)
        return {
            'offset': s,
            'header_size': be32(header, s),
            'image_size': be32(header, s + 4),
            'rsa_signature': bytes(header[s + 8:s + 0x108]),
            'image_flags': be32(header, s + 0x10C),
            'load_address': be32(header, s + 0x110),
            'image_digest': bytes(header[s + 0x114:s + 0x128]),
            'header_digest': bytes(header[s + 0x164:s + 0x178]),
            'aes_key': bytes(header[s + 0x150:s + 0x160]),
            'page_descriptor_count': be32(header, s + 0x180),
        }

    def page_descriptors(self, header=None):
        """List of (page_count, info, digest, raw24) from the security info."""
        header = self.header if header is None else header
        s = be32(header, 0x10)
        n = be32(header, s + 0x180)
        out = []
        for i in range(n):
            o = s + 0x184 + 24 * i
            raw = bytes(header[o:o + 24])
            v = be32(raw, 0)
            out.append((v >> 4, v & 0xF, raw[4:24], raw))
        return out

    def session_key(self, header=None):
        """Retail session key: AES-ECB decrypt of the security info aes_key with the retail key."""
        return aes_ecb_decrypt(RETAIL_KEY, self.security(header)['aes_key'])


def unblock_normal(body, first_size, first_hash):
    """ReadImageCompressed's de-block step: walk the block chain and return (concatenated LZX chunk data,
    number of blocks, bytes consumed). Each block is announced by the one before it (size, SHA-1 of its
    bytes); its first 24 bytes are the next block's size and SHA-1, then u16 BE chunk lengths, each chunk
    followed by its data, ended by a zero length. The chain ends at a block whose announced size is 0.
    Raises ValueError at the first SHA-1 mismatch or truncated block."""
    out = bytearray()
    p = 0
    size, want = first_size, first_hash
    nblocks = 0
    while size:
        if p + size > len(body):
            raise ValueError('block %d runs past the end of the image body' % nblocks)
        block = body[p:p + size]
        got = hashlib.sha1(block).digest()
        if got != want:
            raise ValueError('block %d SHA-1 mismatch: announced %s, computed %s'
                             % (nblocks, want.hex(), got.hex()))
        next_size = be32(block, 0)
        next_hash = bytes(block[4:24])
        q = 24
        while True:
            if q + 2 > len(block):
                raise ValueError('block %d: chunk header runs past the block' % nblocks)
            n = (block[q] << 8) | block[q + 1]
            q += 2
            if n == 0:
                break
            if q + n > len(block):
                raise ValueError('block %d: chunk of %d bytes runs past the block' % (nblocks, n))
            out += block[q:q + n]
            q += n
        p += size
        size, want = next_size, next_hash
        nblocks += 1
    return bytes(out), nblocks, p


def unpack_basic(data):
    """xexunpack's job: decrypt and decompress the image of an XEX2 file into the loaded image.
    Returns (image bytes, the parsed Xex2). Handles encryption NONE/NORMAL and compression
    NONE/BASIC/NORMAL (the LZX block chain, no reference data). Delta patches are not handled."""
    x = Xex2(data)
    ff = x.file_format()
    if ff is None:
        raise ValueError('no file format info')
    session = x.session_key()
    body = data[x.header_size:]
    if ff['encryption'] == ENC_NORMAL:
        body = aes_cbc_decrypt_zero_iv(session, body[:len(body) // 16 * 16])
    elif ff['encryption'] != ENC_NONE:
        raise ValueError('unsupported encryption %d' % ff['encryption'])
    if ff['compression'] == COMP_NONE:
        return bytes(body), x
    if ff['compression'] == COMP_NORMAL:
        image_size = x.security()['image_size']
        first_size, first_hash = ff['first_block']
        comp, _, _ = unblock_normal(body, first_size, first_hash)
        return lzx.lzx_decompress(comp, image_size, ff['window_size']), x
    if ff['compression'] != COMP_BASIC:
        raise ValueError('unsupported compression %d (only NONE, BASIC and NORMAL here)' % ff['compression'])
    out = bytearray()
    p = 0
    for dsz, zsz in ff['basic_blocks']:
        out += body[p:p + dsz]
        out += bytes(zsz)
        p += dsz
    # ReadImageBasicCompressed allocates the page-descriptor total and zero-fills it; do the same
    ps = 0x1000 if x.security()['image_flags'] & IMAGE_FLAG_PAGE_SIZE_4KB else 0x10000
    total = sum(pc for pc, _, _, _ in x.page_descriptors()) * ps
    out += bytes(max(0, total - len(out)))
    return bytes(out), x
