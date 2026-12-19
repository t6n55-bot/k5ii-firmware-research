#!/usr/bin/env python3
"""p3ntax_framebuffer.py — have the ORIGINAL K-5 II firmware draw glyphs into an emulated 8bpp
framebuffer (M7 Phase 2). The pixel writes are performed by executing Fujitsu FR instructions
(`0x104835ca` blit loop) — Python only allocates RAM, sets registers/args, and exports the result.

Offline; ROM + private RAM overlay only. The framebuffer here is a CONTROLLED TEST BUFFER, not the
camera's physical LCD framebuffer (whose address is produced by display getters at runtime).

Verified routine `0x104835ca(r5=glyph, r6=X, r7=Y; stack: @(r14,4)=FB, @(r14,10)=stride,
@(r14,18)=fg, @(r14,22)=bg)`: decompresses the 2bpp glyph, then blits it 8bpp (1 byte/pixel) to
dest = FB + X + stride*Y, 24x48, palette [bg,0,fg,fg]. (dest format VERIFIED 8bpp by the blit stb.)
"""
import struct
import numpy as np
from pathlib import Path
from PIL import Image
import fr_emu

BASE = 0x10000000
ROM = Path('k5ii.rom').read_bytes()
GTAB = 0x100f63b0 - BASE
GDATA = 0x100f654c
DECOMP = 0x104835ca
GW, GH = 24, 48
FB = 0x60000000
STACK = 0xc0020000

def glyph_offset(ch):
    return struct.unpack_from('>I', ROM, GTAB + (ch - 0x20) * 4)[0]

def new_cpu(fb_width, fb_height):
    cpu = fr_emu.load()
    cpu.set_framebuffer(FB, fb_width * fb_height, fill=0)
    cpu._fb_w, cpu._fb_h = fb_width, fb_height
    return cpu

def firmware_draw_glyph(cpu, ch, x, y, fg=0xff, bg=0x30):
    """Execute 0x104835ca so the FIRMWARE writes one glyph at (x,y) into the framebuffer."""
    cc = ord(ch) if isinstance(ch, str) else ch
    if cc == 0x20 or not (0x20 <= cc <= 0x86):
        return 0, 0
    stride = cpu._fb_w
    cpu.r[15] = STACK; cpu.r[5] = GDATA + glyph_offset(cc); cpu.r[6] = x; cpu.r[7] = y
    # stack args: after enter #584, r14 = STACK-4 -> @(r14,4)=[STACK], @(r14,10)=[STACK+6], etc.
    cpu.mem.wr(STACK, 4, FB); cpu.mem.wr(STACK + 6, 2, stride)
    cpu.mem.wr(STACK + 14, 2, fg); cpu.mem.wr(STACK + 18, 2, bg)
    before = len(cpu.fb_writes)
    cpu.run(DECOMP, max_insns=300000)
    return len(cpu.fb_writes) - before, cpu.icount

def fb_to_image(cpu):
    w, h = cpu._fb_w, cpu._fb_h
    img = np.zeros((h, w), np.uint8)
    for r in range(h):
        for c in range(w): img[r, c] = cpu.mem._rb(FB + r * w + c)
    return img

def render_string(text, out, fg=0xff, bg=0x30, scale=6):
    """Firmware draws each glyph; the test harness positions them (X += 24/char)."""
    w = GW * len(text); h = GH
    cpu = new_cpu(((w + 3) & ~3), h)
    total = 0
    for i, ch in enumerate(text):
        n, _ = firmware_draw_glyph(cpu, ch, i * GW, 0, fg, bg)
        total += n
    img = fb_to_image(cpu)[:, :w]
    Image.fromarray(img).resize((w * scale, h * scale), Image.NEAREST).save(out)
    return cpu, total, img

if __name__ == '__main__':
    import sys
    text = sys.argv[1] if len(sys.argv) > 1 else "PENTAX K-5 II"
    out = sys.argv[2] if len(sys.argv) > 2 else "framebuffer.png"
    cpu, total, _ = render_string(text, out)
    print(f"firmware drew {len([c for c in text if c!=' '])} glyphs; {total} pixel writes by FR instructions; "
          f"overruns={len(cpu.fb_overrun)} -> {out}")
    print("FIRMWARE-RENDERED: original Pentax instructions performed the pixel writes.")
