#!/usr/bin/env python3
"""Function-level semantic diff of two decoded K-5 II firmware images (M5).

Byte-diff is dominated by relocation (recompiles shift addresses). This aligns FUNCTIONS by a
NORMALIZED body (ldi:32 absolute-address immediates zeroed) so merely-relocated functions match,
and only logically-changed/added/removed functions remain.

Usage: python3 diff_functions.py <decoded_a.rom> <decoded_b.rom>
"""
import sys, hashlib
sys.path.insert(0, '.')
from fr_subset import decode

BASE = 0x10000000
CODE_LO, CODE_HI = 0x100, 0xa00000          # main-image code/data range (file offsets)

def entries(buf):
    """Function entry file-offsets = targets of `ldi:32 #addr,r12 ; call @r12 / call:d @r12`."""
    ents = set()
    p = CODE_LO
    while p < CODE_HI - 8:
        if buf[p] == 0x9f and (buf[p+1] & 0xf0) == 0x80:
            if buf[p+6:p+8] in (b'\x97\x1c', b'\x9f\x1c'):     # call @r12 / call:d @r12
                imm = int.from_bytes(buf[p+2:p+6], 'big')
                if BASE + CODE_LO <= imm < BASE + CODE_HI:
                    ents.add(imm - BASE)
            p += 6; continue
        p += 1
    return ents

def norm_func(buf, start, maxlen=256):
    """Normalized prefix of the function: decode instrs, ZERO ldi:32 immediates (relocated
    addresses), stop at first `ret` (0x9720) or maxlen bytes."""
    out = bytearray(); p = start; end = min(start + maxlen, len(buf))
    while p < end:
        try:
            n, _ = decode(buf, p)
        except Exception:
            n = 2
        if n <= 0: n = 2
        raw = buf[p:p+n]
        if n == 6 and raw[0] == 0x9f and (raw[1] & 0xf0) == 0x80:   # ldi:32 -> zero imm
            out += raw[0:2] + b'\x00\x00\x00\x00'
        else:
            out += raw
        p += n
        if raw[:2] == b'\x97\x20':    # ret -> function end
            break
    return bytes(out)

def func_hashes(buf):
    """map normalized-hash -> list of entry file-offsets."""
    from collections import defaultdict
    h = defaultdict(list)
    for e in entries(buf):
        nf = norm_func(buf, e)
        if len(nf) >= 6:                      # skip trivial/garbage
            h[hashlib.sha1(nf).digest()].append(e)
    return h

def main():
    a = open(sys.argv[1], 'rb').read()
    b = open(sys.argv[2], 'rb').read()
    ha, hb = func_hashes(a), func_hashes(b)
    sa, sb = set(ha), set(hb)
    common = sa & sb
    only_b = sb - sa          # changed or new in version B (1.07)
    only_a = sa - sb          # changed or removed from version A (1.04)
    na = sum(len(v) for v in ha.values()); nb = sum(len(v) for v in hb.values())
    print(f"A functions: {na} ({len(sa)} unique normalized bodies)")
    print(f"B functions: {nb} ({len(sb)} unique normalized bodies)")
    print(f"UNCHANGED (matched body, relocated only): {len(common)} unique")
    print(f"CHANGED/ADDED in B (not in A): {len(only_b)} unique bodies")
    print(f"CHANGED/REMOVED from A (not in B): {len(only_a)} unique bodies")
    # list the B-side changed function entry addresses (runtime), sorted
    addrs = sorted(BASE + off for h in only_b for off in hb[h])
    print(f"\nChanged/added function entries in B ({len(addrs)}), by region:")
    from collections import Counter
    reg = Counter((x >> 16) << 16 for x in addrs)
    for base, c in sorted(reg.items()):
        print(f"  0x{base:08x}xxxx : {c}")
    print("\nFirst 60 changed/added B entries (runtime addr):")
    for x in addrs[:60]:
        print(f"  0x{x:08x}")

if __name__ == '__main__':
    main()
