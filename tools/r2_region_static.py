#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""r2_region_static.py — static pass over the SECOND FR region of a decoded
Pentax K-5-family firmware image (the sub-CPU / CPUCOM-partner image).

Contains no firmware data. Supply your own decoded image (see the repo README:
decode the official update with tools/k5ii_fw.py). Works on any body whose update
file carries the "OIOSMUO ... PENTAX K-5*" second region at file 0xa00000, link
base 0x80000 (confirmed on K-5 II 1.04 in M54-M58 and on K-5 1.16 here).

    python3 -I r2_region_static.py <decoded.rom>

It reports: the region header, the FR reset vector (default TBR 0xffc00), the reset
path's init entry, and the command-handler table (default = ret) whose non-default
entries cover the CPUCOM message codes 0x40-0x5e — the sub-CPU's end of the link.
"""
import sys, struct
from collections import Counter
from pathlib import Path

# the FR-subset decoder lives beside this file
sys.path.insert(0, str(Path(__file__).resolve().parent))
import fr_subset

FILE_R2 = 0xa00000      # file offset of the 2nd region header
R2_END  = 0xa80000      # file offset of its end (512 KiB region)
LINK    = 0x00080000    # link base: file 0xa00000 == runtime 0x80000
TBR     = 0x000ffc00    # FR default vector-table base (vector n at TBR+0x3fc-4n)

# the 27 CPUCOM message codes of the main FR image (K5II_CPUCOM_LINK_INVESTIGATION.md)
CPUCOM = {0x40,0x41,0x42,0x43,0x44,0x45,0x46,0x47,0x4a,0x4b,0x4c,0x4d,0x4e,0x4f,0x50,
          0x51,0x53,0x54,0x56,0x57,0x58,0x59,0x5a,0x5b,0x5c,0x5d,0x5e}


def be32(b, p): return struct.unpack_from('>I', b, p)[0]


def main(argv):
    if len(argv) != 2:
        print(__doc__); return 1
    rom = Path(argv[1]).read_bytes()
    if len(rom) < R2_END:
        print(f"image too small (0x{len(rom):x}); not a K-5-family update image"); return 1
    reg = rom[FILE_R2:R2_END]
    fr_subset.BASE = LINK                      # make the decoder print link-base PCs

    def rt_off(rt): return rt - LINK
    def rd32(rt):   return be32(reg, rt_off(rt))
    def op0(rt):
        o = rt_off(rt)
        return fr_subset.decode(reg, o)[1] if 0 <= o < len(reg) - 1 else '?'

    print(f"second region: file 0x{FILE_R2:x}..0x{R2_END:x}  link 0x{LINK:x}..0x{LINK+len(reg):x}")
    hdr = reg[:0x50]
    print("  header:", bytes(c if 32 <= c < 127 else 0x2e for c in hdr[:0x50]).decode('latin1'))

    # reset vector + non-default vector count
    reset = rd32(TBR + 0x3fc)
    cnt = Counter(rd32(TBR + 0x3fc - 4*n) for n in range(256))
    print(f"\n  reset vector (TBR 0x{TBR:x} +0x3fc) = 0x{reset:08x}  {op0(reset)}")
    print(f"  vector table: {256 - cnt.most_common(1)[0][1]} non-default of 256")

    # reset path: first indirect-call target (init/main)
    p = rt_off(reset); last_r12 = None
    for _ in range(200):
        ln, t = fr_subset.decode(reg, p)
        if ',r12' in t and t.split()[0].startswith('ldi'):
            last_r12 = t
        if t.startswith('call') and '@r12' in t:
            print(f"  reset -> init/main via {last_r12}  (target = that immediate)")
            break
        p += ln

    # command-handler table: 256 words, default decodes to ret, non-default covers CPUCOM
    print(f"\n  command-handler tables (default = ret), CPUCOM 0x40-0x5e coverage:")
    best = []
    o = 0
    while o + 256*4 <= len(reg):
        w = [be32(reg, o + 4*k) for k in range(256)]
        if sum(1 for x in w if LINK <= x < LINK + len(reg)) >= 230:
            d, dc = Counter(w).most_common(1)[0]
            if op0(d).startswith('ret') and dc >= 100:
                codes = {n for n in range(256) if w[n] != d}
                best.append((len(CPUCOM & codes), LINK + o, d, dc, sorted(codes)))
        o += 4
    best.sort(reverse=True)
    seen = []
    for cov, rt, d, dc, codes in best:
        if any(abs(rt - s) < 0x40 for s in seen):
            continue
        seen.append(rt)
        print(f"    @0x{rt:06x}  default 0x{d:08x}({dc}/256)  CPUCOM {cov}/{len(CPUCOM)}  "
              f"codes={len(codes)}")
        print(f"       {' '.join(f'{c:02x}' for c in codes)}")
        if len(seen) >= 3:
            break
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
