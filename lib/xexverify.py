"""xexverify.py: verify a loaded XEX2 image against the page-descriptor hash chain in its header.

  python xexverify.py <header.bin or .xex> <image.bin>

Chain (the scheme written by xsdk tools/elf2xex.py page_descriptors(), which boots on a real
console; see also xenia src/xenia/kernel/util/xex2_info.h xex2_page_descriptor / xex2_security_info):
  Descriptors are 24-byte records at security_info + 0x184: be32 value (page_count << 4 | info) and
  a 20-byte digest. Block i is the page_count(i) pages of the loaded image, in order, followed by its
  own 24-byte descriptor. The digest of block i is SHA1(block i data || descriptor i bytes).
  Block 0's digest is the security info image digest (0x114). Block i>0's digest is the digest field
  stored in descriptor i-1. The last descriptor's stored digest is all zeros.
  Page size is 64 KB unless image_flags has XEX_IMAGE_PAGE_SIZE_4KB (0x10000000).

The image is zero-padded to the page-count total, because the loaded memory beyond the last
basic-compression block is zero (xex_module.cc ReadImageBasicCompressed zero-fills the pages).

Also reported (informational): the header digest at security info + 0x164, computed as elf2xex does
(SHA1 of header[sec+0x17C:] followed by header[:sec+8]).
"""
import hashlib
import sys

from xexcommon import IMAGE_FLAG_PAGE_SIZE_4KB, Xex2


def verify(header_bytes, image):
    x = Xex2(bytes(header_bytes))
    s = x.security()
    ps = 0x1000 if s['image_flags'] & IMAGE_FLAG_PAGE_SIZE_4KB else 0x10000
    descs = x.page_descriptors()
    if not descs:
        raise ValueError('header has no page descriptors')
    total = sum(pc for pc, _, _, _ in descs) * ps
    img = bytes(image)
    if len(img) > total:
        raise ValueError('image (%d bytes) is larger than the %d bytes its descriptors cover'
                         % (len(img), total))
    img += bytes(total - len(img))
    expected = s['image_digest']
    ok = 0
    first_bad = None
    off = 0
    for i, (pc, info, digest, raw) in enumerate(descs):
        n = pc * ps
        block = img[off:off + n]
        if hashlib.sha1(block + raw).digest() == expected:
            ok += 1
        elif first_bad is None:
            first_bad = (i, off, pc)
        expected = digest
        off += n
    tail_zero = expected == bytes(20)
    h_calc = hashlib.sha1(bytes(x.header[x.security_offset + 0x17C:])
                          + bytes(x.header[:x.security_offset + 8])).digest()
    return {
        'blocks': len(descs),
        'matched': ok,
        'page_size': ps,
        'image_bytes_in': len(image),
        'image_bytes_padded': total,
        'first_mismatch': first_bad,
        'last_digest_zero': tail_zero,
        'header_digest_ok': h_calc == s['header_digest'],
        'header_size_field': s['header_size'],
        'header_len': len(header_bytes),
        'image_size_field': s['image_size'],
    }


def main(hdr_path, img_path):
    header = open(hdr_path, 'rb').read()
    image = open(img_path, 'rb').read()
    r = verify(header, image)
    print('header %s (%d bytes, security info size 0x%X), image %s (%d bytes, image_size 0x%X)'
          % (hdr_path, r['header_len'], r['header_size_field'], img_path, r['image_bytes_in'],
             r['image_size_field']))
    print('page size 0x%X, padded image %d bytes' % (r['page_size'], r['image_bytes_padded']))
    print('blocks: %d, matching: %d/%d' % (r['blocks'], r['matched'], r['blocks']))
    if r['first_mismatch']:
        i, off, pc = r['first_mismatch']
        print('first mismatch: block %d at image offset 0x%X (%d pages)' % (i, off, pc))
    print('last stored digest zero: %s' % r['last_digest_zero'])
    print('header digest (informational): %s' % ('match' if r['header_digest_ok'] else 'no match'))
    ok = r['matched'] == r['blocks'] and r['last_digest_zero']
    print('RESULT: %s' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:3]))
