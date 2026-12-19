# K5II — LCD LUT recovery & colour export (M17)

Offline: ROM + private emulated RAM; no camera, no flashing, no modified image. 2026-10-24.
Reproduce: `interfaces-branch/tools/p3ntax_lcd.py` (evidence run → `lcd_*_rgba.png`, `lcd_*_rgb.png`,
`lcd_render_trace.txt` `[LUT programmed by firmware]`, `lcd_render_state.json` `lut`/`data_image`),
`p3ntax_lcd_tests.py` (**40/40**, M17 section D1–D2, L1–L3, E3–E4, N11).
Labels: **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**.

## Headline
- **The LUT is recovered from the firmware's own register writes.** During display bring-up the LCD driver
  routines (`0x1069b28c`, `0x1069e120`, `0x1061ad54`, called 256× by `0x104af78c`) program **three 256-entry
  banks** at `0x40040400`, `0x40040c00`, `0x40050400`; each 32-bit entry is
  `bit27 flag | bits24-26 alpha-mode | Y<<16 | Cb<<8 | Cr` (field assembly at `0x1069b298..0x1069b304`, EXECUTED).
- The source colours are **ROM YCbCr records** at `0x107c0004..` (6 bytes `{Y, Cb, Cr, type, alpha-mode, remap}`),
  reached through a RAM pointer table `0xc000876c` and a theme table `0xc0008b6c` (theme index from the settings
  query `0x1048e632(display+0x48, 0x19e)` = 0 here).
- **Menu colours:** `255` → white (255,255,253) opaque, `162` → blue (0,0,126) opaque (highlight bar),
  `143` → red (254,0,0) opaque (`*` marker), `0` → black opaque, **`127` (the menu "background") → alpha-mode 0 =
  transparent** — the service menu is an overlay with a see-through background. Colour PNGs now exist for every
  frame (`_rgba` with the LUT alpha, `_rgb` composited over black).

## Why the tables were empty — the `.data` image (the real "boot driver" finding)
`0xc000876c`/`0xc0008b6c` are initialised data. The ROM region **`0x1000ac00..0x1000f800`** is the initial
image of RAM **`0xc0004588..0xc0009188`** (`RAM = ROM + 0xafff9988`). Evidence (STATIC, verified against
EXECUTED state): the image of every registry record is `{0, 0, obj, installer, self}` — exactly what M13/M16
observed the firmware writing (`0xc0006ea4`, `0xc0005594`, `0xc0006e90` checked, test D1) — and the image of
`0xc000876c` is the 256-pointer table into the colour records (test D2). The copier is the **bootloader outside
this ROM** (which is why M13 found no bulk `.data` copy). The host now performs that copy before bring-up
(`restore_data_image`, RECONSTRUCTED boundary; extent inferred from image-likeness and stopped before the
registry/guard area so `0x101f3f0e` still initialises the registry itself). With the image in place the firmware's
`0x104af78c` resolves all 256 entries (237 direct, 19 remapped into theme records `0x107c0604+`) and programs the LUT.

## Verification chain (tests)
L1 every bank has 256 entries written by ROM PCs; L2 each direct entry's Y/Cb/Cr equals the ROM record the
firmware's pointer table names; L3 alpha-mode field values as above (EXECUTED); E3/E4 colour export through the
LUT; N11 colour export is refused without a firmware-programmed LUT. The frame hash with the `.data` restore is
identical to M16's (`050d05ba57fc…`): the restore changes colours, not pixels.

## What is reconstructed in the colour conversion
YCbCr→RGB uses the BT.601 full-range matrix (RECONSTRUCTED choice); alpha-mode 7/3/0 → 255/128/0 is INFERRED
from the field's three observed values (`0x104af872..0x104af88e` maps record byte 4 ∈ {0,1,2} → {7,3,0}).
The LCD controller's exact matrix/gamma and the composition of the five VRAM planes remain **UNKNOWN**.

## Also answered from M16's open list
- "Boot driver that orders module inits": the data image explains the *state*, not the *order*; the init order
  is still reconstructed (M16 `CHAIN`/`HOLDERS`).
- Plane composition: not attempted (M18).
