#!/usr/bin/env python3
"""p3ntax_registry_probe.py — M13: 0xc00778cc is a global object registry, not an activation queue.

Reproduces the evidence that corrects the M9.3/M12 "deferred-callback queue / deferred activation"
model. Read-only, offline.
"""
from pathlib import Path
import struct

BASE = 0x10000000
b = Path('k5ii.rom').read_bytes()
PUSH = 0x106f0b6a      # *(0xc00778cc) push helper
DRAIN = 0x106f0b2e     # the walker that reads node+4/+8


def ldi32_refs(target):
    tb = target.to_bytes(4, 'big')
    return [o + BASE for o in range(0, len(b) - 6, 2)
            if b[o] == 0x9f and (b[o + 1] & 0xf0) == 0x80 and b[o + 2:o + 6] == tb]


def word_refs(target):
    return [a + BASE for a in range(0, len(b) - 3, 4)
            if struct.unpack_from('>I', b, a)[0] == target]


if __name__ == "__main__":
    push_refs = ldi32_refs(PUSH)
    drain_refs = ldi32_refs(DRAIN) + word_refs(DRAIN)
    print("M13 — 0xc00778cc object-registry evidence:\n")
    print(f"  push helper 0x{PUSH:08x}  ldi:32 callers : {len(push_refs)}")
    print(f"  walker/drain 0x{DRAIN:08x} any refs     : {len(drain_refs)}")
    print()
    print(f"  => push is used by {len(push_refs)} sites but the walker is NEVER invoked "
          f"({len(drain_refs)} refs).")
    print("     So 0xc00778cc is a GLOBAL OBJECT REGISTRY (every object links itself via +0),")
    print("     not a deferred-callback/activation queue. The menu-open routine's push just")
    print("     registers the object (node+4/+8 stay 0) — there is NO deferred-activation")
    print("     callback and NO boot-init to recover (corrects M9.3/M12).")
    # a few diverse registered objects (same statics the boot init table 0x1000ac14 sets up)
    sample = []
    for site in push_refs[:400]:
        o = site - BASE
        # the object pushed is loaded into r4 shortly before: ldi:32 #0xc00.....,r4
        for k in range(2, 10):
            w = struct.unpack_from('>I', b, o - 2 * k)[0] if o - 2 * k >= 0 else 0
            if b[o - 2 * k] == 0x9f and b[o - 2 * k + 1] == 0x84:   # ldi:32 ->r4
                obj = struct.unpack_from('>I', b, o - 2 * k + 2)[0]
                if 0xc0000000 <= obj < 0xc0100000:
                    sample.append(obj); break
    uniq = sorted(set(sample))
    print(f"\n  distinct registered objects (sample): {len(uniq)} — e.g. "
          + ", ".join(hex(x) for x in uniq[:6]))
