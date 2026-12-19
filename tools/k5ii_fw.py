#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
# Derived from ptxfwtool.c (https://github.com/svenpeter42/pfwtool),
# Copyright 2014-2015 Sven Peter <sven@fail0verflow.com>, bootcoder;
# licensed under the GNU GPL, version 2. This Python port is distributed
# under the same license (see LICENSES/GPL-2.0.txt), not under MIT.
"""k5ii_fw.py — pure-Python K-5 II firmware container (de)obfuscation + header parse.

Port of ptxfwtool's 'Copyright @0x24' (big-endian) branch for fwdc216b.bin. The transform
is a symmetric XOR cipher keyed by an IV in the preserved header, so decode == encode (it is
its own inverse). This re-validates M1.1 without the compiled C tool and gives the M1.2
offline validator its decode + header-parse stage.

Usage:
    python3 k5ii_fw.py decode <in.bin>  <out.rom>
    python3 k5ii_fw.py encode <in.rom>  <out.bin>   # same op; reproduces the original
    python3 k5ii_fw.py header <file>                # parse + print header fields
    python3 k5ii_fw.py selftest <fwdc216b.bin>      # verify round-trip SHAs
"""
import sys, hashlib, struct

MASK = 0xffffffff
def u32(x): return x & MASK

def be32(buf, p):   return struct.unpack_from('>I', buf, p)[0]
def wbe32(buf, p, v): struct.pack_into('>I', buf, p, u32(v))

def calculate_key(iv):
    tmp = [0]*4
    tmp[0] = u32(iv[0] + u32(~iv[2]))
    tmp[1] = u32(iv[1] + u32(~iv[3]))
    tmp[2] = u32(~tmp[0])
    tmp[3] = u32(~tmp[1])
    key = [0]*32
    for i in range(4):
        for j in range(4):
            key[i + 8*j + 0] = u32(tmp[i] + iv[j] - 1)
            key[i + 8*j + 4] = u32(tmp[i] - iv[j] - 1)
    return key

def mangle_blocks(buf, base, off_start, length, key):
    assert off_start % 0x80 == 0 and length % 0x80 == 0, "unaligned block op"
    offset = off_start
    for _ in range(length // 0x80):
        for i in range(0x20):
            p = base + offset + 4*i
            wbe32(buf, p, be32(buf, p) ^ u32(key[i] - offset))
        offset += 0x80

def deobfuscate(buf, off_base, off_iv, off_start, length):
    iv = [be32(buf, off_base + off_iv + 4*k) for k in range(4)]
    mangle_blocks(buf, off_base, off_start, length, calculate_key(iv))

def transform(data: bytes) -> bytes:
    """Apply the fwdc216b XOR transform (decode AND encode — it's an involution)."""
    if data[0x24:0x24+9] != b'Copyright':
        raise ValueError("not the fwdc216b 'Copyright@0x24' format")
    buf = bytearray(data)
    deobfuscate(buf, 0x000000, 0, 0x100, 0xa00000 - 0x100)   # main region
    deobfuscate(buf, 0xa00000, 0, 0x100, 0x80000  - 0x100)   # 2nd region
    return bytes(buf)

def parse_header(data: bytes) -> dict:
    """Preserved header fields (0x0-0x100). Offsets confirmed against fwdc216b."""
    return {
        'tag_raw'   : data[0x00:0x0f],
        'model_id'  : be32(bytearray(data), 0x14),       # 0x00012f70 for K-5 II
        'version'   : be32(bytearray(data), 0x1c) >> 16,  # 0x0104 = v1.04
        'version_str': f"{data[0x1c]:x}.{data[0x1d]:02x}",
        'copyright' : data[0x24:0x24+9] == b'Copyright',
        'size'      : len(data),
        'has_2nd_hdr': data[0xa00040:0xa00040+11] == b'PENTAX K-5I' if len(data) > 0xa00050 else None,
    }

# --- M1.2: the camera updater's PRE-FLASH acceptance checks (verified offsets) ---
# NOTE: there is NO additive/sum checksum in the pre-flash path ({SUM @0x108308e2 is an
# unreferenced data blob, a red herring). Pre-flash validation is purely STRUCTURAL:
# model/version fields + 0xa55a5aa5 region-end markers + region re-stamp. The only content
# integrity check is the POST-FLASH readback-verify, which can't be reproduced offline and
# only confirms the write succeeded — it does not vet legitimacy. Consequence: a tampered
# body with an intact header + markers PASSES every pre-flash check.
VALIDATE_CHECKS = [
    ("length == 0xac0000",                         lambda d: len(d) == 0xac0000),
    ("header model_id @0x14 == 0x00012f70",        lambda d: be32(d, 0x14) == 0x00012f70),
    ("header version  @0x1c == 0x0104",            lambda d: (be32(d, 0x1c) >> 16) == 0x0104),
    ("region marker  @0x7ffffc == 0xa55a5aa5",     lambda d: be32(d, 0x7ffffc) == 0xa55a5aa5),
    ("region marker  @0x9ffffc == 0xa55a5aa5",     lambda d: be32(d, 0x9ffffc) == 0xa55a5aa5),
    ("re-stamp model @0x800000 == 0x00012f70",     lambda d: be32(d, 0x800000) == 0x00012f70),
    ("re-stamp ver   @0x800004 == 0x0104150c",     lambda d: be32(d, 0x800004) == 0x0104150c),
]

def to_decoded(data: bytes) -> bytes:
    """Return the decoded image. Auto-detects: a raw update .bin gets XOR-decoded; an
    already-decoded .rom (marker present) is used as-is."""
    if len(data) > 0x800000 and be32(data, 0x7ffffc) == 0xa55a5aa5:
        return data
    return transform(data)

def validate(data: bytes):
    d = to_decoded(data)
    return d, [(name, bool(fn(d))) for name, fn in VALIDATE_CHECKS]

def boot_checksum(data: bytes):
    """M1.3: the main image carries a big-endian 32-bit SUM-TO-ZERO integrity checksum over
    0x0..0xa00000 (verified =0 on the genuine image). Non-crypto. The updater does NOT check
    this (M1.2 is structural-only) — it is the boot-time/self-test integrity value. Reports the
    residual; 0 == intact. (Verify/report only.)"""
    d = to_decoded(data)
    s = 0
    for p in range(0, 0xa00000, 4):
        s = (s + be32(d, p)) & 0xffffffff
    return s

def sha(b): return hashlib.sha256(b).hexdigest()

ORIG_SHA    = "897082d382906e391927afff5c0822392903a2f666f8dc114b28f47ef4574bb4"
DECODED_SHA = "c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c"

def main():
    if len(sys.argv) < 3:
        print(__doc__); return 1
    cmd = sys.argv[1]
    data = open(sys.argv[2], 'rb').read()
    if cmd in ('decode', 'encode'):
        out = transform(data)
        open(sys.argv[3], 'wb').write(out)
        print(f"{cmd}: {len(data)} bytes -> {sys.argv[3]}  sha={sha(out)[:16]}…")
    elif cmd == 'header':
        h = parse_header(data)
        for k, v in h.items():
            print(f"  {k:12} = {v if not isinstance(v,int) else hex(v)}")
    elif cmd == 'validate':
        d, results = validate(data)
        for name, ok in results:
            print(f"  [{'PASS' if ok else 'FAIL'}] {name}")
        verdict = all(ok for _, ok in results)
        print(f"==> camera would {'ACCEPT' if verdict else 'REJECT'} this image (pre-flash)")
        print("    (reminder: pre-flash has NO content checksum; post-flash readback-verify"
              " only confirms the write, not legitimacy)")
    elif cmd == 'checksum':
        r = boot_checksum(data)
        print(f"main-image BE sum-to-zero [0x0:0xa00000] residual = 0x{r:08x}  "
              f"{'INTACT (==0)' if r == 0 else 'BROKEN (tampered/modified)'}")
    elif cmd == 'tamper':
        # Demonstrate: flipping a body byte still passes every pre-flash check.
        d = to_decoded(data)
        t = bytearray(d); t[0x300000] ^= 0xFF           # flip a byte deep in the main region
        _, r0 = validate(bytes(d)); _, r1 = validate(bytes(t))
        print(f"original decoded sha={sha(bytes(d))[:16]}…  pre-flash: "
              f"{'ACCEPT' if all(o for _,o in r0) else 'REJECT'}")
        print(f"tampered @0x300000 sha={sha(bytes(t))[:16]}…  pre-flash: "
              f"{'ACCEPT' if all(o for _,o in r1) else 'REJECT'}")
        print("==> a modified body with intact header+markers passes pre-flash validation.")
    elif cmd == 'selftest':
        raw = data
        print(f"input         sha={sha(raw)[:16]}…  (orig expect {ORIG_SHA[:16]}…) "
              f"{'OK' if sha(raw)==ORIG_SHA else 'MISMATCH'}")
        dec = transform(raw)
        print(f"decode        sha={sha(dec)[:16]}…  (want {DECODED_SHA[:16]}…) "
              f"{'OK' if sha(dec)==DECODED_SHA else 'MISMATCH'}")
        rt = transform(dec)
        print(f"re-encode     sha={sha(rt)[:16]}…  (want {ORIG_SHA[:16]}…) "
              f"{'OK — byte-identical round-trip' if rt==raw else 'MISMATCH'}")
    else:
        print(__doc__); return 1

if __name__ == '__main__':
    sys.exit(main() or 0)
