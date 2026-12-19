#!/usr/bin/env python3
"""p3ntax_firmware_strings.py — M7 Phase 3 Task A.

Render whole strings with the ORIGINAL K-5 II firmware's own string renderer `0x10483544`
(NOT Python per-glyph layout). The firmware:
  * reads the NUL-terminated string from RAM (r5),
  * for each character looks up the glyph, calls the glyph blitter `0x104835ca`,
  * and ADVANCES the X cursor by 24 px per character ITSELF (0x104835b0: X += 0x18).

So the character positions in the output are chosen by firmware code, not by this harness.

Calling convention of `0x10483544` (recovered by tracing, see K5II_GUI_rendering_phase3.md):
    r4 = display context (unused offline -> 0)
    r5 = pointer to NUL-terminated ASCII string (chars 0x20..0x86)
    r6 = X position in CHARACTER CELLS (firmware multiplies by 24)
    r7 = Y position in CHARACTER CELLS (firmware multiplies by 48)
    incoming stack (at entry r15): [r15]=FB base, [r15+6]=stride(u16),
                                   [r15+14]=fg(u16), [r15+18]=bg(u16)

Offline; ROM + private RAM overlay only. The framebuffer is a CONTROLLED TEST BUFFER, not the
camera's physical LCD (whose address comes from runtime display getters). 2026-10-21.
"""
import numpy as np
from pathlib import Path
from PIL import Image
import fr_emu

STRROUTINE = 0x10483544     # genuine firmware string renderer
FB = 0x60000000             # controlled test framebuffer base
STACK = 0xc0020000          # private stack
STRBUF = 0xc0030000         # where we place the ASCII string in RAM
GH = 48                     # glyph cell height (px)
GW = 24                     # glyph cell width (px)


def firmware_render_string(cpu, text, x_cell=0, y_cell=0, fg=0xff, bg=0x30, stride=None):
    """Execute 0x10483544 so the FIRMWARE lays out and draws the whole string.

    Returns (pixel_writes, insns, status). The framebuffer in `cpu` holds the result.
    """
    stride = stride if stride is not None else cpu._fb_w
    # place the NUL-terminated string in RAM
    data = text.encode('latin-1', 'replace') + b'\x00'
    for k, ch in enumerate(data):
        cpu.mem.wr(STRBUF + k, 1, ch)
    cpu.r[15] = STACK
    cpu.r[4] = 0                 # display context (unused offline)
    cpu.r[5] = STRBUF            # string pointer
    cpu.r[6] = x_cell            # X in character cells
    cpu.r[7] = y_cell            # Y in character cells
    cpu.mem.wr(STACK, 4, FB)             # [r15]      = framebuffer base
    cpu.mem.wr(STACK + 6, 2, stride)     # [r15+6]    = stride
    cpu.mem.wr(STACK + 14, 2, fg)        # [r15+14]   = foreground palette index
    cpu.mem.wr(STACK + 18, 2, bg)        # [r15+18]   = background palette index
    before = len(cpu.fb_writes)
    ic0 = cpu.icount
    status = cpu.run(STRROUTINE, max_insns=3_000_000)
    return len(cpu.fb_writes) - before, cpu.icount - ic0, status


def new_cpu(width, height):
    cpu = fr_emu.load()
    cpu.set_framebuffer(FB, width * height, fill=0)
    cpu._fb_w, cpu._fb_h = width, height
    return cpu


def fb_to_array(cpu):
    w, h = cpu._fb_w, cpu._fb_h
    img = np.zeros((h, w), np.uint8)
    for r in range(h):
        base = FB + r * w
        for c in range(w):
            img[r, c] = cpu.mem._rb(base + c)
    return img


def render_panel(lines, out, scale=4, pad=8):
    """Render several strings (each via the firmware string routine) stacked into one PNG."""
    maxlen = max(len(s) for s in lines)
    stride = ((maxlen * GW + 3) & ~3)          # framebuffer stride (glyph area only)
    panel_w = stride + pad * 2
    row_h = GH + pad
    panel = np.full((row_h * len(lines) + pad, panel_w), 0x18, np.uint8)  # dark background (reconstructed)
    report = []
    for i, text in enumerate(lines):
        cpu = new_cpu(stride, GH)
        writes, insns, status = firmware_render_string(cpu, text, x_cell=0, y_cell=0)
        arr = fb_to_array(cpu)
        # composite: wherever the firmware wrote a non-background glyph pixel, copy it in
        y0 = pad + i * row_h
        glyph = arr
        # overlay onto the dark panel at (pad, y0); the firmware's bg (0x30) and ink (0xff) both show
        panel[y0:y0 + GH, pad:pad + stride] = np.where(glyph > 0, glyph, panel[y0:y0 + GH, pad:pad + stride])
        report.append((text, writes, insns, status))
    big = Image.fromarray(panel).resize((panel.shape[1] * scale, panel.shape[0] * scale), Image.NEAREST)
    big.save(out)
    return report


if __name__ == '__main__':
    lines = ["PENTAX K-5 II", "P3NTAX", "IMAGE TONE", "ISO 100"]
    out = "p3ntax_firmware_strings.png"
    report = render_panel(lines, out)
    print("Firmware string renderer 0x10483544 — the firmware laid out and drew each line:")
    for text, writes, insns, status in report:
        nglyph = len([c for c in text if c != ' '])
        print(f"  {text!r:16} -> {writes:5d} pixel writes ({nglyph} glyphs), {insns:7d} insns, status={status}")
    print(f"\nFIRMWARE-RENDERED + FIRMWARE-LAID-OUT: both the glyph pixels and the per-character X")
    print(f"advance were produced by original Pentax FR instructions. -> {out}")
