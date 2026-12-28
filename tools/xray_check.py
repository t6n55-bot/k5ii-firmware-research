#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""xray_check.py - re-derive the K-5 family layout facts quoted in contrib/xray/K-5_K-5II_verified_notes.md.

Contains no firmware data. Supply an official update file (still obfuscated):

    python3 -I tools/xray_check.py fwdc216b.bin [fwdc218b.bin fwdc209b.bin ...]
"""
import hashlib
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import k5ii_fw


def be32(b, p):
    return struct.unpack_from('>I', b, p)[0]


def pool_table(d):
    """Eight {attr,size,base,blksz} rows; rows 1 and 2 have known bases."""
    p = d.find(struct.pack('>I', 0xc0980000))
    while p >= 0:
        s = p - 24
        if s >= 0 and s % 4 == 0 and be32(d, s + 40) == 0xc0900000:
            return s, [struct.unpack_from('>4I', d, s + 16 * i) for i in range(8)]
        p = d.find(struct.pack('>I', 0xc0980000), p + 1)
    return None, []


def check(path):
    raw = Path(path).read_bytes()
    d = k5ii_fw.transform(raw)
    print(f"== {Path(path).name}  {len(raw)} bytes  sha256 {hashlib.sha256(raw).hexdigest()}")
    print("   strings :", [s.decode().strip() for s in raw[0x24:0x100].split(b'\0')
                         if len(s) > 3 and all(32 <= c < 127 for c in s)])
    print(f"   model id: 0x{be32(raw, 0x14):08x}")
    first = next(i for i in range(len(raw)) if raw[i] != d[i])
    print(f"   first obfuscated byte: 0x{first:x}")
    total = sum(struct.unpack_from('>%dI' % (0xa00000 // 4), d)) & 0xffffffff
    print(f"   32-bit word sum 0x0..0xa00000: 0x{total:x}")
    print(f"   main reset vector 0x10001ffc: 0x{be32(d, 0x1ffc):08x}")
    print(f"   second image header: {d[0xa00040:0xa0004e].split(bytes(1))[0].decode().strip()!r}"
          f"  reset vector 0x{be32(d, 0xa7fffc):08x} (link base 0x80000)")
    s, rows = pool_table(d)
    if s is None:
        print("   pool table: not found")
    else:
        print(f"   RTOS pool table at 0x{0x10000000 + s:08x}")
        for i, (_, size, base, _) in enumerate(rows):
            print(f"     {i}: 0x{base:08x}..0x{base + size:09x}  {size / 2**20:8.3f} MiB")
    if len(raw) > 0xa80000:
        t = bytearray(raw[0xa80000:0xac0000])
        # block key schedule: IV at +0x3ff80 of the region, body from +0
        k5ii_fw.deobfuscate(t, 0, 0x3ff80, 0, 0x3ff80)
        sp, rst = struct.unpack_from('<2I', t)
        print(f"   tail as Cortex-M (little-endian): SP 0x{sp:08x}  reset 0x{rst:08x}")
    else:
        print("   no tail after 0xa80000")


if len(sys.argv) < 2:
    sys.exit(__doc__)
for f in sys.argv[1:]:
    check(f)
