# K5II LCD surface map (M16) — EXECUTED state after firmware bring-up and SHOW

> **Correction (M19, 2026-10-26):** the absolute buffer addresses in this document (`0x19c800`, `0x1f0e00`,
> `0xbb800/0x12c000`, `0x245400`) are offsets relative to a NULL RTOS pool block — M16 ran with the syscall model
> that returned no memory for `pget_mpl`. With the firmware's own pool table modelled (M19), the same surfaces are
> at main-pool `0xc0980000` + offset (OSD draw surface `0xc0b1c800`; LCD register `0xb1c800`). Pixels, geometry,
> writer PCs and write counts are unchanged. See `K5II_service_script_M19.md`.

Display object `0xc005ca18` (vtable `0x10780978`; table row `0x1000bc1c`; ctor `0x104afc9a` zeroes `+0x50`,
`+0xb8..+0xc4`). Fields:
| offset | content | set by (EXECUTED) |
|---|---|---|
| +0x2c | service-ID registry pointer `0xc00094e8` | slot1 `0x104a8b4c` via `0x101f3f0e` |
| +0x30/+0x34/+0x38/+0x3c/+0x40/+0x4c | services `0xb8` (LCD module), `0xb2`, `0xb3`, `0xb1`, `0xe2` (LCD driver objects), `0x29` | slot1 lookups `0x101f3f7a` |
| +0x50 | display-state object (service `0xe8`) | slot1 |
| +0x54 / +0x48 / +0x44 / +0x58 | `*(0xc005ccb0+4)`, `*(0xc005c284+0xc)`, `*(0xc006c644+4)`, `*(0xc005e164+0x20)` (event broker) | slot2 head; holders' slot1 inits create them |
| +0xb8, +0xbc, +0xc0, +0xc4 | surface objects | slot2 (`0x104a5e7a` family) |
| +0x268 | lock (semaphore `0x101f5500`) | slot1 |

## Surface objects (two 32-byte descriptors each; `+0x40` = current descriptor pointer)
Descriptor layout (STATIC from readers `0x1061b89a..0x1061b8f8`, writer `0x1061b908..0x1061b91a`):
`+0 type, +4 format (0x01000000), +8 buffer base, +0xc width<<16|height, +0x10 -1, +0x14 vt 0x107a0e84, +0x18 0, +0x1c vt 0x107a0e64`.
| display field | object | desc 0 | desc 1 | after SHOW |
|---|---|---|---|---|
| +0xb8 | `0xc005cc10` | type 0, base 0, 640×480 | type 3 (unused) | current = 2 |
| +0xbc | `0xc005cc50` | type 2, base `0x70800`, 640×480 | (unused) | — |
| +0xc0 | `0xc005cae0` | type 0, base `0xbb800`, 640×480 | type 0, base `0x12c000`, 640×480 | current = desc 0 (`session+0xb0 = 0xbb800`) |
| +0xc4 | `0xc005cb2c` | type 2, base `0x19c800`, 640×480 | type 2, base `0x1e7800`, 640×480 | **reprogrammed to 720×480: desc0 base `0x19c800`, desc1 base `0x1f0e00`** (`= 0x19c800 + 720·480`); current = desc 0 (`session+0xac = 0x19c800`) |
Buffer spacing before SHOW is `0x4b000 = 640·480` bytes → **1 byte per pixel** (confirmed by the renderer's byte
stores and the 720-pitch glyph rows). The OSD plane the menu draws into is `display+0xc4`'s current descriptor.

## The draw path (EXECUTED)
`0x1060c77c(row, …)`: `desc = *(*(display+0xc4)+0x40)`; `FB = desc+8`, `pitch = lduh desc+0xc (=720)`,
`height = lduh desc+0xe (=480)`; pushes `[sp]=FB, [sp+6]=pitch, [sp+0xa]=height, [sp+0xe]=fg 0xff, [sp+0x12]=bg 0x7f`
and calls the string renderer `0x10483544` → per-glyph blit `0x104835ca` → byte stores at
`0x104837da…0x10483866`. Pixel values observed: `0` (untouched), `127` (bg), `143`, `162` (highlight bar), `255` (fg).

## Pixel format
8 bpp, pitch 720, 480 rows, values are **indices into a 256-entry YCbCr+alpha LUT** programmed by the firmware
(M17, `K5II_LCD_LUT_M17.md`): banks `0x40040400/0x40040c00/0x40050400`, entry `alpha<<24 | Y<<16 | Cb<<8 | Cr`,
sourced from ROM colour records `0x107c0004..` through the `.data`-initialised pointer table `0xc000876c`.
Menu indices: 255 white, 162 blue, 143 red, 0 black, 127 transparent. PNG exports: index map (`lcd_*.png`),
RGBA (`lcd_*_rgba.png`), composited over black (`lcd_*_rgb.png`). Which hardware plane each of the five buffers feeds (`0x70800`, `0xbb800`, `0x12c000`,
`0x19c800`, `0x1f0e00`) and the composition/alpha rules are **UNKNOWN**; only `0x19c800` was written by the menu.

## Ownership
Surfaces are static objects inside the display object's RAM block (`0xc005cae0..0xc005cc70`); buffers are
fixed VRAM addresses in low memory programmed by the display module, not heap allocations.
