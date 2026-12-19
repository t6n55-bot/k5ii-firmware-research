# K5II — Display architecture (M20 consolidation of M16–M19)

Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. Database: `subsystem display`, `class`/`vtable`,
findings DSP-001..003; traces `ui_devmenu`, `script_path`, `boot`. Addresses use the M19-corrected pool-relative layout.

## 1. Components and who creates them (EXECUTED)

| component | object / code | created by | evidence |
|---|---|---|---|
| display manager | `0xc005ca18` (+0x30..+0x50 service lookups; +0xb8..+0xc4 surface objects) | slot1 `0x104a8b4c` (lookups 0xb8,0xb2,0xb3,0xb1,0xe2,0xe8,0x29), slot2 `0x104a8c44` (LCD bring-up + surfaces) — **called by the boot task's phase sequence** (trace `boot`) | M16, M20 |
| display state (service 0xe8) | init `0x10621852`; observers `0x10620d1c`/`0x106a9fc2` answer display notify `0x104a9486` | module init in boot phase | M16 |
| LCD module (0xb8) / drivers (0xb1,0xb2,0xb3,0xe2) | inits `0x10699d10` (registers via `0x1069947c`) / `0x1069f2d8` | boot phase | M16, M20 |
| LCD bring-up | slot2 bit-bangs GPIO `0x5a4/0x5ae`, polls I/O `0xa2` bit1 (`0x10685414`), programs three controller blocks and three LUT banks (`0x104af78c` → `0x1069b28c/0x1069e120/0x1061ad54`) | | M16–M18 |
| surfaces | four surface objects at display+0xb8..+0xc4, two 32-byte descriptors each (+8 base, +0xc W<<16|H); at SHOW the session reprograms the OSD descriptor to **720×480 8bpp at pool1+0x19c800 = 0xc0b1c800** (`0x1061b908`) | | M16, M19 |
| renderer | string renderer `0x10483544` (args [sp]=FB, pitch 720, height 480, fg 0xff, bg 0x7f), glyph blit loop `0x104837da`; text row front-end `0x1060c77c` | screens' onOpen/draw builders | M7, M16 |
| text framework (consumer side) | text widget vtable `0x107997f8` slot4 `0x105daa42` → adapter `0x105dad76` → `0x10483544`; view classes `0x1079a5c4..0x1079be80`; display events `0x80000026/27/28` | | M9 (STATIC) |

## 2. Planes and composition (EXECUTED registers, RECONSTRUCTED blend)

Three controller blocks `0x40040000` (A: LCD 640×480, panel timing +0x104), `0x40040800` (B: 720-wide), `0x40050000` (C).
Per block: **image plane** YCbCr 4:2:0 planar (+0x18/+0x1c/+0x20 Y/Cb/Cr bases, pitches +0x24/+0x26 = 640/320, double-
buffered and flipped per redraw by `0x1069b85c`) and an **8-bpp LUT-indexed OSD plane** (+0xc8 base, +0xc4/+0xc6 size,
+0xcc pitch, LUT at +0x400). Block B's OSD is the drawn buffer (`0xb1c800`); block A's OSD (`0xbc5400`) is **never
CPU-written** — the hardware copy/scale from the 720×480 render to the 640×480 panel is UNKNOWN (U-04).
Composite rule used for PNG export (OSD alpha over the image plane, BT.601 matrix, alpha mode 7/3/0 → 255/128/0) is
RECONSTRUCTED/INFERRED; the per-index colours and alpha come from the firmware-programmed LUT.

## 3. Colour (EXECUTED)

LUT entries `alpha<<24|Y<<16|Cb<<8|Cr` are built from 6-byte ROM records `0x107c0004..` `{Y,Cb,Cr,type,alpha-mode,remap}`
through the pointer table `0xc000876c` (part of `.data`) and the theme table `0xc0008b6c` (theme index from
`0x1048e632(display+0x48, 0x19e)`). Menu colours: 255 white, 162 blue bar, 143 red marker, 0 black, **127 transparent**.

## 4. Three kinds of pixels (keep apart)

1. **Firmware-rendered OSD pixels** — bytes the renderer stored into `0xc0b1c800..` (EXECUTED; hashes in
   `lcd_*.raw`, `script_path.json`).
2. **Host-composited preview** — `compose_rgb`/`write_colour_png` (RECONSTRUCTED).
3. **Physical LCD output** — not observed; depends on the A-block path (UNKNOWN).

## 5. Boundaries and open items

Display notify answers from a display task are host-acknowledged (RTOS-006); the display task is one of the 60 boot-created
tasks but never scheduled (U-02). Panel path U-04. `0x5c009000` window role STATIC/LOW.
