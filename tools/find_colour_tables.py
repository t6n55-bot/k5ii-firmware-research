#!/usr/bin/env python3
"""Find the Custom Image colour tables in a decoded Pentax FR main image, by structure only (no firmware data here).

  python3 find_colour_tables.py IMAGE

Reports:
  * runs of 3x3 signed 16-bit big-endian matrices in Q13 (every row sums to 8192, positive diagonal)
  * runs of monotone 256-entry 16-bit tone curves (start 0, end just under 0x4000)
  * the instructions (LDI:32) and pointer words that refer to either
Runtime address = file offset + 0x10000000. Read-only."""
import struct
import sys

BASE = 0x10000000
LIMIT = 0xA00000


def matrices(d):
    n = LIMIT // 2
    a = struct.unpack(">%dh" % n, d[:LIMIT])
    out, i = [], 0
    while i < n - 9:
        if (a[i] + a[i + 1] + a[i + 2] == 8192 and a[i + 3] + a[i + 4] + a[i + 5] == 8192
                and a[i + 6] + a[i + 7] + a[i + 8] == 8192 and min(a[i], a[i + 4], a[i + 8]) > 2048):
            out.append((BASE + 2 * i, a[i:i + 9]))
            i += 9
        else:
            i += 1
    return out


def curves(d):
    n = LIMIT // 2
    a = struct.unpack(">%dH" % n, d[:LIMIT])
    out, i = [], 0
    while i < n - 256:
        if a[i] == 0 and a[i + 1] > 0 and 0x3E00 <= a[i + 255] < 0x4000:
            c = a[i:i + 256]
            if all(x <= y for x, y in zip(c, c[1:])):
                out.append(BASE + 2 * i)
                i += 256
                continue
        i += 1
    return out


def references(d, targets):
    code, words = {}, {}
    for o in range(2, LIMIT - 4, 2):
        v = struct.unpack_from(">I", d, o)[0]
        if v in targets:
            if d[o - 2] == 0x9F and d[o - 1] >> 4 == 8:
                code.setdefault(v, []).append(o - 2 + BASE)
            elif o % 4 == 0:
                words.setdefault(v, []).append(o + BASE)
    return code, words


def main():
    d = open(sys.argv[1], "rb").read()
    if len(d) < LIMIT:
        sys.exit("image is shorter than the main region (0xa00000 bytes)")
    ms, cs = matrices(d), curves(d)
    code, words = references(d, {a for a, _ in ms} | set(cs))
    show = lambda t, a: ",".join("%08x" % x for x in t.get(a, [])[:4]) or "-"
    print("%d Q13 matrices" % len(ms))
    for a, m in ms:
        kind = "identity" if m == (8192, 0, 0, 0, 8192, 0, 0, 0, 8192) else "colour"
        print("  %08x  %-8s  code %s  pointer %s" % (a, kind, show(code, a), show(words, a)))
    print("%d tone curves (256 x u16)" % len(cs))
    for a in cs:
        print("  %08x  code %s  pointer %s" % (a, show(code, a), show(words, a)))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main()
