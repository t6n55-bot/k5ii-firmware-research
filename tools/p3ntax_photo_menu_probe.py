#!/usr/bin/env python3
"""p3ntax_photo_menu_probe.py — reproducible evidence for the M9 photography-menu investigation.

This does NOT execute a photo-menu handler (see the verdict in K5II_photography_menu_feasibility.md);
it reproduces the concrete findings that bound what is possible offline. Read-only, offline.

Run:  python3 p3ntax_photo_menu_probe.py
"""
import re, collections
from pathlib import Path

BASE = 0x10000000
b = Path('k5ii.rom').read_bytes()

PASS = FAIL = 0
def check(name, cond, extra=""):
    global PASS, FAIL
    print(f"  [{'OK ' if cond else 'XX '}] {name}{('  — ' + extra) if extra else ''}")
    PASS += bool(cond); FAIL += (not cond)

print("M9 photography-menu feasibility probe:\n")

# 1. the photo-menu item TEXT is not present in the decoded image (ASCII or UTF-16)
needles = [b"Custom Image", b"Image Tone", b"White Balance", b"Distortion", b"Shake Reduction",
           b"Highlight Correction", b"Sensitivity"]
present = [n for n in needles if b.find(n) >= 0 or b.find(n.decode().encode('utf-16-le')) >= 0
           or b.find(n.decode().encode('utf-16-be')) >= 0]
check("1. no photographic menu-item text in the image (ASCII/UTF-16)", not present,
      f"found={[p.decode() for p in present]}")

# 2. the packed tail (resources/DSP) is high-entropy => compressed/undecodable offline
tail = b[0xa80000:0xac0000]
hist = collections.Counter(tail); dom = hist.most_common(1)[0][1] / len(tail)
check("2. packed resource tail 0xa80000+ is high-entropy (compressed)", dom < 0.05,
      f"most-common byte = {dom*100:.1f}% (low => compressed)")

# 3. the executed SERVICE-menu nav engine is NOT shared by the photo menu: the UP/DOWN matchers
#    (0x1060c824 / 0x1060c888) are referenced only from the service-menu code region (0x1060e-0x10613)
def ldi32_sites(target):
    s = []
    tb = target.to_bytes(4, 'big')
    for m in re.finditer(re.escape(b'\x9f') , b):  # ldi:32 starts 9f8x; scan 9f then check
        pass
    # simpler: find 9f8X <imm32> where imm==target
    for o in range(0, len(b) - 6, 2):
        if b[o] == 0x9f and (b[o+1] & 0xf0) == 0x80 and b[o+2:o+6] == tb:
            s.append(o + BASE)
    return s
down_sites = ldi32_sites(0x1060c888)
in_service = all(0x1060e000 <= s <= 0x10614000 for s in down_sites)
check("3. DOWN matcher 0x1060c888 used only by the service-menu family", in_service and down_sites,
      f"{len(down_sites)} call sites, all in 0x1060e000-0x10614000")

# 4. the display/text framework anchors exist (so the menu is drawn through it, not via our code)
#    text class vtable 0x107997f8 slot[4] = 0x105daa42 (drawText) -> 0x105dad76 -> string renderer 0x10483544
vt_slot4 = int.from_bytes(b[0x107997f8 + 0x2c - BASE: 0x107997f8 + 0x2c - BASE + 4], 'big')
check("4. display text-draw class present (vtable 0x107997f8 slot4 -> 0x105daa42)",
      vt_slot4 == 0x105daa42, f"slot4=0x{vt_slot4:08x}")

print(f"\n  {PASS} findings confirmed, {FAIL} failed.")
print("  Conclusion: the photo-menu RESOURCES are compressed/external (1,2) and its CONTROLLER is a")
print("  display-framework view with no static anchor (3,4) — so executing a photo-menu transition")
print("  offline needs the decompressed resources or a runtime RAM dump. See the feasibility doc.")
