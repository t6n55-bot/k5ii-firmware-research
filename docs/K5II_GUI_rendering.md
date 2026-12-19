# K5II GUI rendering — first genuine firmware-rendered pixels (M7)

Produced PNGs of genuine Pentax K-5 II graphical content by **executing the camera's own firmware
glyph routine** in `fr_emu.py`. Offline; ROM + private RAM overlay only. 2026-10-21.

## Result (visual proof)
- **`firmware_pentax.png`** — "PENTAX K-5 II" in the camera's font, **every glyph produced by running
  the firmware glyph decompressor** `0x104835ca` (~11,000 instructions per character) and reading the
  decompressed 24×48 bitmap from emulated RAM. **Firmware-RENDERED pixels**, not an asset we decoded.
- **`firmware_menu_fragment.png`** — a 3-line OSD-style menu fragment; all text glyphs are genuine
  firmware-decompressor output; colors/spacing are our documented layout (no invented graphics).

## Phase A — Easiest authentic asset: the font glyphs
The 24×48 font glyphs (chars `0x20–0x86`) are **compressed** in ROM: offset table `0x100f63b0`
(index = char−0x20) into data base `0x100f654c`, decompressed via a routine with an internal opcode
jump table `0x100f8af0`. Because they're compressed, the authentic way to get the pixels is to run
the firmware decompressor (Phase C) — which also *is* the "firmware-rendered" goal. (The 794 UI icons
were already decoded in prior work; the font is the cleanest executable path here.)

## Phase B — The drawing routine + framebuffer format
**`0x104835ca`** (the glyph decompressor): `enter #584`; reads the compressed glyph via `r5`; a
byte-at-a-time loop dispatches through the **internal jump table `0x100f8af0`** (`0x1048364e` = copy,
`0x1048362e`/`0x10483612` = zero-runs, `0x10483790` = literal) and RLE-decodes the glyph into a
**frame-local buffer at `r14-0x244`** (576 bytes = 24×48 at **2 bits/pixel**, 4 gray levels). It is
**fully self-contained** — pure arithmetic + memory, no HW/MMIO/RTOS → **`fr_emu.py` can execute it**.
(One missing instruction surfaced and was added: `muluh`/`mulh` — 16×16 multiply, used at `0x104835d2`.)

## Phase C — Executed the genuine routine → PNG (`render_firmware_text.py`)
For each character: `fr_emu.load()`, set `r5 =` glyph pointer, `r15 =` a RAM stack (so `r14` is known),
`run(0x104835ca)` to completion (~11k instructions, clean halt), read the 576-byte buffer at
`r14-0x244`, unpack 2bpp (MSB-first, 24 wide) → the glyph. **Verification:** the decompressed 'A'
is unmistakably the letter (triangular apex, crossbar, two legs — see the ASCII proof in the trace),
confirming the emulator ran the real decompression correctly. Composited the string into a PNG.
**These are firmware-rendered pixels** (the firmware's decompression executed), clearly distinct from
assets decoded by our own code.

## Phase D — Menu fragment from authentic assets + verified layout
Composited three lines of firmware-rendered text (`PENTAX K-5 II` / `FIRMWARE 1.04` / `P3NTAX RENDER`)
on an OSD-style background using the verified 24×48 cell layout. **Every glyph is genuine firmware
output; the color palette + spacing are our documented layout.** No missing graphics were invented.

## Verification evidence
- Decompressor executes deterministically: ~10,600–11,900 instructions per glyph, clean halt, no
  stubs, no unsupported ops.
- Rendered glyphs are human-recognizable letters (the 'A' ASCII render), i.e. the firmware
  decompression produced correct pixels — not noise.
- The emulator remains validated (M6 `fr_emu_tests.py` 24/24 pass; `muluh`/`mulh` addition didn't
  regress).

## Honesty / scope
- **Firmware-rendered:** the per-glyph 24×48 bitmaps (the firmware decompressor ran).
- **Our layout:** string composition, OSD colors, and line spacing (documented, not from firmware).
- Not attempted: the on-screen blit to the real display framebuffer with the actual overlay color
  mapping (that part of `0x104835ca`/`0x10483544` writes to a dest address computed from caller args;
  reading the decompressed glyph buffer is the clean, verified extraction and already yields the
  pixels). Full on-screen compositing would need the display-framebuffer address/format setup.

## Files
- `interfaces-branch/tools/render_firmware_text.py` — renders a string via the firmware decompressor.
- `interfaces-branch/tools/fr_emu.py` — the FR interpreter (now with `muluh`/`mulh`).
- Outputs: `firmware_pentax.png`, `firmware_menu_fragment.png`.

## Boundary
Offline only. No camera writes, no modified installable firmware, no persistent calibration changes.
