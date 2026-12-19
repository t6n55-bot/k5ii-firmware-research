# K5II GUI rendering — Phase 2: the firmware draws into a framebuffer (M7)

**The original Pentax K-5 II firmware writes glyph pixels into an emulated framebuffer by executing
its own Fujitsu FR instructions** — Python only allocates RAM, sets registers, and exports. Offline;
ROM + private RAM overlay only. 2026-10-21. **VERIFIED** = read/executed.

## Output labels (not conflated)
- **FIRMWARE-RENDERED** — original Pentax instructions performed the pixel writes:
  `p3ntax_framebuffer_A.png`, `p3ntax_framebuffer_pentax.png`, `p3ntax_framebuffer_p3ntax.png`, and the
  **text** of `p3ntax_menu_fragment.png`.
- **RECONSTRUCTED** — Python recreated appearance from RE info: the background + highlight bar of the
  menu fragment; the per-character X advance in the strings (test-harness layout).
- (The glyph *bitmaps* were also firmware-decompressed; here the firmware additionally did the blit.)

## Task A — Complete text-rendering path (VERIFIED)
`0x104835ca(r5=glyph, r6=X, r7=Y; stack @(r14,4)=FB base, @(r14,10)=stride, @(r14,18)=fg,
@(r14,22)=bg)` does two phases: (1) RLE-decompress the glyph → frame-local 2bpp buffer; (2) **blit**
it to the destination as **8 bits/pixel (1 byte/pixel)** — the dest format is NOT the 2bpp glyph
format. Address math (quoted): `dest = FB + X + stride*Y`; per row `dest += stride`. Palette (stack
`r14-4..r14-1`) = `[bg, 0, fg, fg]` for 2bpp levels 0–3 (level 0 background is **written**, opaque).
Fixed **24×48**, no clipping/scaling (caller must keep X+24 ≤ stride). The string renderer
`0x10483544` loops a NUL-terminated string and advances X by 24/char. The physical LCD framebuffer
address comes from runtime display getters (`0x104ac144 = *(*(disp+0xc4)+0x40)`) — unavailable
offline — so we use a **controlled test buffer** (clearly distinguished from the camera's LCD).

## Task B — Emulator extended (`fr_emu.py`)
Added (existing semantics + 24/24 regression tests preserved): **configurable framebuffer region**
(`set_framebuffer(lo, size)` — zero-fills + bounds), **memory-write tracing** into the FB
(`fb_writes`), **16-byte guard-band overrun detection** (`fb_overrun`), **write watchpoints**
(`watchpoints`, run returns `watchpoint@…`), and instruction-count protection (existing). Also added
`muluh`/`mulh` (needed by the blit's `stride*Y`). **The firmware's drawing algorithm is unchanged** —
no Python equivalent; the pixels are written by FR instructions.

## Task C — First genuine framebuffer rendering ✅
Allocated an 8bpp test framebuffer (`0x60000000`, stride 256), set `r5`=glyph('A'), `r6`=X=0,
`r7`=Y=0, stack args FB/stride/fg(0xff)/bg(0x30), and executed `0x104835ca`. **The firmware wrote
1152 bytes (24×48) into the framebuffer** via `stb` instructions (`@0x104837da`…), forming a crisp
'A'. Framebuffer empty before; **0 overruns**. → `p3ntax_framebuffer_A.png`.

## Task D — Complete strings ✅
`p3ntax_framebuffer.py` draws each glyph via `0x104835ca` (firmware) at harness-controlled X (×24):
- `PENTAX K-5 II` — 11 glyphs, **12,672 firmware pixel writes**, 0 overruns → `p3ntax_framebuffer_pentax.png`
- `P3NTAX` — 6 glyphs, **6,912 firmware pixel writes**, 0 overruns → `p3ntax_framebuffer_p3ntax.png`
(Glyph pixels = firmware; string layout = test harness, as documented. The genuine string routine
`0x10483544` is identified for a future fully-firmware-laid-out string.)

## Task E — Menu rendering (stretch) → partial
Produced `p3ntax_menu_fragment.png`: three menu-style text lines (27,648 pixels) **firmware-rendered
into the framebuffer**, with a **reconstructed** dark background + highlight bar (clearly separate).
Honest limit: genuine menu backgrounds / highlight rectangles / plane composition / the real LCD
framebuffer format depend on the runtime display object (constructed at boot; getters `0x104ac144`
etc.) which isn't available offline — so only the **text** is firmware-rendered; the styling is
reconstructed and labeled. We did **not** recreate unknown behavior to look convincing.

## Task F — Verification (`p3ntax_framebuffer_test.py`, 10/10 PASS)
1. framebuffer **empty before** execution ✅
2. **original firmware instructions executed** (11,753 insns: decompress+blit) ✅
3. firmware wrote **1152 bytes in the 24×48 box** at the draw origin; (3b) all are 1-byte `stb` from
   the blit loop (12 distinct sites `0x104837b4–0x10483900`) ✅
4. pixels form the expected glyph — deterministic; (4b) distinct glyphs differ (`inkA=238` vs
   `ink.=16`); (4c) 'A' crossbar row inked ✅
5. **changing X/Y moves the glyph** (drawn at (40,6); origin stays empty) ✅
6. **no overruns / stray writes** ✅
7. **emulator regression suite still passes** (24/24) ✅
+ a **memory-write trace** of the first FR `stb` pixel writes is included (evidence of the drawing).

## Files
`p3ntax_framebuffer.py` (render), `p3ntax_framebuffer_test.py` (verification), `fr_emu.py` (extended),
PNGs: `p3ntax_framebuffer_{A,pentax,p3ntax}.png`, `p3ntax_menu_fragment.png`.

## Success criteria
- **Minimum (firmware writes 'A'): ✅ MET.** Full (firmware draws complete strings): ✅ MET.
- Bonus (authentic menu via firmware routines): partial — menu **text** is firmware-rendered;
  background/highlight are reconstructed (the plane composition / LCD fb need runtime display state).

## Boundary
Offline only. No camera writes, no modified installable firmware, no persistent calibration changes.
Original firmware image + private emulated RAM only.
