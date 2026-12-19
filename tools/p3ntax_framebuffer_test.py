#!/usr/bin/env python3
"""Verification suite for M7 Phase 2: prove the FIRMWARE drew the pixels. Run: python3 p3ntax_framebuffer_test.py"""
import numpy as np, subprocess, sys
import p3ntax_framebuffer as P
import fr_emu

PASS = FAIL = 0
def check(name, cond, extra=""):
    global PASS, FAIL
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}{('  — '+extra) if extra else ''}")
    PASS += cond; FAIL += (not cond)

def draw(ch, x, y):
    cpu = P.new_cpu(256, 64)
    empty = all(cpu.mem._rb(P.FB + k) == 0 for k in range(256 * 64))
    n, icount = P.firmware_draw_glyph(cpu, ch, x, y)
    return cpu, empty, n, icount

print("M7 Phase 2 — firmware framebuffer rendering verification:")

# 1. framebuffer empty before firmware runs
cpu, empty, n, icount = draw('A', 0, 0)
check("1. framebuffer EMPTY before execution", empty)

# 2. original firmware instructions executed
check("2. firmware instructions executed", icount > 11000, f"{icount} insns (decompress+blit)")

# 3. firmware modified the EXPECTED addresses (24x48 pixels at the draw origin)
addrs = [w[0] for w in cpu.fb_writes]
in_box = all(0 <= (a - P.FB) % 256 < 24 and 0 <= (a - P.FB) // 256 < 48 for a in addrs)
check("3. firmware wrote 1152 bytes in the 24x48 glyph box @ (0,0)", len(cpu.fb_writes) == 1152 and in_box)
# all writes are stb (1 byte) done by blit-loop instructions
pcs = set(w[3] for w in cpu.fb_writes)
check("3b. all pixel writes are 1-byte stb from the blit loop", all(w[1] == 1 for w in cpu.fb_writes)
      and all(0x104837b4 <= pc <= 0x10483900 for pc in pcs), f"{len(pcs)} distinct blit stb sites")

# 4. the pixels form the expected glyph (deterministic + distinct + structured)
imgA = P.fb_to_image(cpu)[:48, :24]
cpu2, _, _, _ = draw('A', 0, 0); imgA2 = P.fb_to_image(cpu2)[:48, :24]
cpuP, _, _, _ = draw('.', 0, 0); imgP = P.fb_to_image(cpuP)[:48, :24]
ink = lambda im: int((im == 0xff).sum())
check("4. deterministic ('A' renders identically twice)", np.array_equal(imgA, imgA2))
check("4b. distinct glyphs differ ('A' != '.')", not np.array_equal(imgA, imgP), f"inkA={ink(imgA)} ink.={ink(imgP)}")
crossbar = (imgA[26, 4:20] == 0xff).sum()   # 'A' crossbar row has a run of ink
check("4c. 'A' has structure (crossbar row is inked)", crossbar >= 10, f"{crossbar} ink px on row 26")

# 5. changing X/Y moves the glyph correctly
cx, cy = 40, 6
cpu3, _, _, _ = draw('A', cx, cy)
img3 = P.fb_to_image(cpu3)
moved = np.array_equal(img3[cy:cy+48, cx:cx+24], imgA)   # same glyph, shifted
origin_empty = (img3[0:48, 0:24] == 0).all()
check("5. coordinate (40,6) moves the glyph there (and origin stays empty)", moved and origin_empty)

# 6. no unexpected writes (no guard-band overruns on any draw)
check("6. no framebuffer overruns / stray writes", len(cpu.fb_overrun) == 0 and len(cpu3.fb_overrun) == 0)

# 7. existing emulator regression tests still pass
r = subprocess.run([sys.executable, "fr_emu_tests.py"], capture_output=True, text=True)
check("7. emulator regression suite still passes", "ALL PASS" in r.stdout, r.stdout.strip().splitlines()[-1])

# memory-write trace (evidence of the actual drawing)
print("\n  memory-write trace (first 6 firmware pixel writes drawing 'A'):")
for w in cpu.fb_writes[:6]:
    px = (w[0]-P.FB) % 256; py = (w[0]-P.FB)//256
    print(f"    FR @0x{w[3]:08x}:  stb 0x{w[2]:02x} -> FB[{py},{px}] (0x{w[0]:08x})")

print(f"\nRESULT: {PASS} passed, {FAIL} failed  —  {'ALL PASS' if FAIL==0 else 'FAILURES'}")
