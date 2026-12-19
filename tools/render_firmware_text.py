#!/usr/bin/env python3
"""render_firmware_text.py — render text as GENUINE firmware-rendered K-5 II pixels (M7).

For each character it EXECUTES the camera's own glyph decompressor (`0x104835ca`) in fr_emu.py,
reads the decompressed 24x48 2bpp glyph from emulated RAM, and composites the string into a PNG.
These are firmware-RENDERED pixels (the firmware's decompression ran), not an asset decoded by us.

Offline; reads the ROM + a private RAM overlay only. Usage:
  python3 render_firmware_text.py "PENTAX K-5 II" out.png
"""
import sys, struct
import numpy as np
from pathlib import Path
from PIL import Image
import fr_emu

BASE = 0x10000000
ROM = Path('k5ii.rom').read_bytes()
GTAB = 0x100f63b0 - BASE      # glyph offset table (per char, index = char-0x20)
GDATA = 0x100f654c            # glyph compressed-data base (runtime address)
GW, GH = 24, 48              # glyph cell: 24 wide x 48 tall, 2 bits/pixel
DECOMP = 0x104835ca          # firmware glyph decompressor

def glyph_offset(ch):
    return struct.unpack_from('>I', ROM, GTAB + (ch - 0x20) * 4)[0]

def decompress_glyph(ch):
    """Execute the firmware decompressor for one character; return the 24x48 2bpp level array."""
    if not (0x20 <= ch <= 0x86):
        return np.zeros((GH, GW), np.uint8)
    cpu = fr_emu.load()
    cpu.r[5] = GDATA + glyph_offset(ch)       # r5 = compressed glyph pointer
    cpu.r[15] = 0xc0020000                     # stack; after enter r14=0xc001fffc
    st = cpu.run(DECOMP, max_insns=300000)
    base = 0xc001fffc - 0x244                  # decompress buffer (frame local)
    buf = bytes(cpu.mem._rb(base + k) for k in range(0x240))
    img = np.zeros((GH, GW), np.uint8)
    for r in range(GH):
        for c in range(GW):
            bp = r * GW + c
            img[r, c] = (buf[bp // 4] >> ((3 - (bp % 4)) * 2)) & 3
    return img, st, cpu.icount

def render(text, out, scale=4, invert=True):
    cells = []
    log = []
    for ch in text:
        if ch == ' ':
            cells.append(np.zeros((GH, GW), np.uint8)); log.append((' ', 'space', 0)); continue
        g, st, n = decompress_glyph(ord(ch))
        cells.append(g); log.append((ch, st, n))
    # composite; 2bpp level 0 = background. black-on-white (invert=True) or white-on-dark.
    strip = np.concatenate(cells, axis=1)
    if invert:
        pal = np.array([255, 170, 85, 0], np.uint8)       # 0=white bg ... 3=black ink
    else:
        pal = np.array([20, 110, 180, 245], np.uint8)     # camera-OSD-like: dark bg, bright ink
    rgb = pal[strip]
    im = Image.fromarray(rgb).resize((strip.shape[1]*scale, strip.shape[0]*scale), Image.NEAREST)
    im.save(out)
    return im, log

def main():
    text = sys.argv[1] if len(sys.argv) > 1 else "PENTAX K-5 II"
    out = sys.argv[2] if len(sys.argv) > 2 else "firmware_text.png"
    im, log = render(text, out)
    print(f"rendered {len(text)} glyphs via firmware decompressor 0x{DECOMP:08x}")
    for ch, st, n in log:
        print(f"  {ch!r}: {n if isinstance(n,int) else '?'} insns")
    print(f"-> {out}  ({im.width}x{im.height})")
    print("These are FIRMWARE-RENDERED pixels (the firmware's decompression executed), not an asset we decoded.")

if __name__ == '__main__':
    main()
