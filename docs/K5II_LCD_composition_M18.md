# K5II — display plane composition & other SHOW modes (M18)

Offline: ROM + private emulated RAM; no camera, no flashing, no modified image. 2026-10-24.
Reproduce: `p3ntax_lcd.py` (`LCD.plane_registers()`, `LCD.compose_rgb()`), `p3ntax_lcd_tests.py` (**46/46**;
M18 section P1–P4, S0, S2). Labels: **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**.

> **Correction (M19, 2026-10-26):** the absolute buffer addresses in this document (`0x19c800`, `0x1f0e00`,
> `0xbb800/0x12c000`, `0x245400`) are offsets relative to a NULL RTOS pool block — M16 ran with the syscall model
> that returned no memory for `pget_mpl`. With the firmware's own pool table modelled (M19), the same surfaces are
> at main-pool `0xc0980000` + offset (OSD draw surface `0xc0b1c800`; LCD register `0xb1c800`). Pixels, geometry,
> writer PCs and write counts are unchanged. See `K5II_service_script_M19.md`.

## Headline
- **Plane model recovered from the firmware's own controller writes (EXECUTED).** Three identical controller
  blocks (`A 0x40040000`, `B 0x40040800`, `C 0x40050000`, driven by `0x1069b85c`, `0x1069e516`, `0x1061e866`),
  each with an **image plane** (YCbCr 4:2:0 planar: `+0x18/+0x1c/+0x20` Y/Cb/Cr bases, `+0x24/+0x26` pitches
  640/320, `+0x14/+0x16` 640×480) and an **OSD plane** (`+0xc8` base, `+0xc4/+0xc6` size, `+0xcc` pitch,
  8-bpp through the block's LUT at `+0x400`, per-index alpha — M17).
- **Which buffer is shown:** block **B** (720-wide: `+0xc4=+0xcc=720`) presents **`0x19c800` — the very buffer
  the menu renderer drew into**. Block **A** (640×480 — the LCD panel timing: `+0x11c/+0x11e` = 480/640,
  `+0x112` = 900 total) presents OSD `0x245400`, a buffer **no CPU instruction wrote** in any run: in the camera
  it is filled by a hardware path (copy/scale from the 720-wide surface, or the controller's own conversion) —
  **UNKNOWN, not modelled**. INFERRED: B is the video/TV output (720×480), A the LCD; both show the same UI.
- The image plane is **double-buffered** (`0xbb800 ↔ 0x12c000`, flipped on every redraw by `0x1069b85c`) and is
  **empty** here (no live view / playback), so the correct composite is "OSD over black" — exactly M17's
  `_rgb.png`. `compose_rgb()` implements the general case (OSD alpha-blended over a decoded YCbCr image plane;
  blend rule RECONSTRUCTED).

## Register map (block A, final values after SHOW — EXECUTED; writer PCs in `lcd_render_state.json`/tests)
| offset | value | meaning (INFERRED from value/usage) |
|---|---|---|
| +0x014/+0x016 | 640 / 480 | image plane width/height |
| +0x018/+0x01c/+0x020 | Y / Cb / Cr bases (`0x12c000/0x177000/0x189c00` or the `0xbb800` set) | YCbCr 4:2:0 planar buffers (Cb = Y+640·480, Cr = Cb+320·240) |
| +0x024/+0x026 | 640 / 320 | luma / chroma pitch |
| +0x028 | 0x80000000 | enable/flip strobe (written on every redraw) |
| +0x0c4/+0x0c6 | 640 / 480 | OSD window |
| +0x0c8 | 0x245400 | OSD base (block B: 0x19c800) |
| +0x0cc | 640 (block B: 720) | OSD pitch |
| +0x0d0..+0x0ee | 0xffff ×16 | OSD per-window mask/enable (set at SHOW) |
| +0x030..+0x03a, +0x132..+0x13c | 0xff00/0x8000/0x8080 | colour-key / background YCbCr constants |
| +0x104..+0x122 | 0x8d, 0x808, 0x81f4, 900, 0x8002, 3, 83, 480, 640 | panel timing (900 clocks/line, 640 active, 480 lines) |
| +0x400..+0x7ff | 256 entries | LUT (M17) |

## Other SHOW modes on the full display stack (EXECUTED)
| mode | open routine | screen | result |
|---|---|---|---|
| 0 | `0x1060d1b4` | `0xc006bcf0` (vt `0x1079f138`, onOpen `0x1060d254`, handler `0x1060d1e6`) | opens (halt, 484 638 insns), **draws nothing**, handles idle events — a root/idle screen |
| 1 | `0x1060f4d8` | service-command screen `0xc006c090` | `onOpen` returns 0 (no pending text command) → not opened; the `OPEN_DEBUG_MENU` text path (M14) is the way in |
| 2 | `0x10614224` | `0xc006c4ec` (vt `0x107a069c`, onOpen `0x1061427c`) | **stop**: `0x1049de88` (via `0x104b905a/0x104bb6c0`) calls through a NULL object — an unmodelled service; reported, not stubbed |
| 3 | `0x106114f8` | Development menu | M16/M17 |

## Tests
P1 image-plane registers (either buffer, derived Cb/Cr offsets, pitches); P2 block B OSD = drawn buffer, 720;
P3 block A OSD = `0x245400` with zero CPU writes; P4 `compose_rgb` with an empty image plane equals the
over-black export byte for byte; S0/S2 as above. Earlier suites unchanged.

## Still UNKNOWN
The hardware path that fills `0x245400` (LCD OSD) from the 720-wide surface; block C's role (`0x40050000`,
720-wide too — HDMI?); the mode-2 screen's missing service; whether the LCD applies extra gamma.
