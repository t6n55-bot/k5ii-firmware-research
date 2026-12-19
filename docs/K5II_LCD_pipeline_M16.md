# K5II — original LCD pipeline & firmware framebuffer capture (M16)

Offline: ROM + private emulated RAM; no camera, no flashing, no modified image. 2026-10-22.
Reproduce: `interfaces-branch/tools/p3ntax_lcd.py` (evidence run), `p3ntax_lcd_tests.py` (**32/32**),
`p3ntax_lcd_viewer.py` (optional viewer). Evidence: `lcd_render_trace.txt`, `lcd_render_state.json`,
`lcd_devmenu1_initial|idle|down.raw/.png`, `lcd_devmenu2.raw/.png`, `lcd_devmenu1_return|reopen.raw/.png`
(M14/M15 evidence files untouched). Companion docs: `K5II_LCD_surface_map.md`, `K5II_LCD_observer_analysis.md`.
Labels: **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**.

> **Correction (M19, 2026-10-26):** the absolute buffer addresses in this document (`0x19c800`, `0x1f0e00`,
> `0xbb800/0x12c000`, `0x245400`) are offsets relative to a NULL RTOS pool block — M16 ran with the syscall model
> that returned no memory for `pget_mpl`. With the firmware's own pool table modelled (M19), the same surfaces are
> at main-pool `0xc0980000` + offset (OSD draw surface `0xc0b1c800`; LCD register `0xb1c800`). Pixels, geometry,
> writer PCs and write counts are unchanged. See `K5II_service_script_M19.md`.

## Headline — FULL + STRETCH reached; ULTIMATE built but not interactively verified
- **Genuine firmware pixels captured.** The original renderer (`0x10483544`, blit loop `0x104837da…0x10483866`)
  wrote the Development menu into emulated VRAM at **`0x19c800`, pitch 720, 480 rows, 8 bpp** — the geometry
  and buffer the firmware itself programmed (`0x1061b908..0x1061b91a`) and passed on the stack. Frame hashes,
  write counts, writer PCs and dirty boxes are recorded per frame.
- **Different menu states → different firmware pixels.** idle: 0 bytes changed; DOWN: 34 632 bytes in rows
  96–191 (the two highlight rows); page 2: 68 421 bytes; return: differs from the initial frame only in the
  selection rows; close+reopen: identical to the pre-close frame.
- **Pixel format established as 8-bit per pixel** (values `0,127,143,162,255`; fg `0xff`, bg `0x7f` passed by
  `0x1060c77c`); the LCD controller's LUT is **UNKNOWN**, so PNGs are **index maps** (value → gray), labelled as such.
- **No display stub remains**: the M14 `0x104a9486` stub was removed — with the display state object present the
  notify path executes and the former NULL sites call real observers (`0x10620d1c`, `0x106a9fc2`).

## 1. Baseline
M15 suite 36/36, FR 24/24 (+2 ISA additions), M8 14/14, M11 12/12, M12 9/9, M14 26/26 all re-run after the
changes. M15 runtime kept as the foundation (`UIRuntime` gained only an optional `prepare` hook).

## 2. The display failure, reproduced and explained (EXECUTED)
The chain was: SHOW → `0x104a9486` → … `0x104af704` → `0x1062122e(*(display+0x50), 1)` → `call @0` at
`0x10621268`. The NULL was not an "observer": **`display+0x50` itself was NULL** — the display's slot1
`0x104a8b4c` fills `+0x30…+0x50` by **service-ID lookups** (`0x101f3f7a(registry, id)`; ids `0xb8,0xb2,0xb3,
0xb1,0xe2,0xe8,0x29`) in a global registry `0xc00094e8` (256×12 `{used,id,obj}`; create `0x101f3f0e`,
register `0x101f3f40` via wrappers `0x101f3daa/0x101f3eaa`). Nothing had registered, so every lookup returned 0.
Supplying surface descriptors by hand (M15) only moved the failure deeper (`0x104af2fa…0x104b04de`): the real
dependency was the provider modules, not the observer.

## 3. Original display initialisation — recovered and EXECUTED
Uniform module pattern (STATIC, confirmed by execution): every module class has **slot0 = installer/ctor** and
**slot1 = init**; static instances sit in table rows `{rec,0,0,obj,installer}` (`0x1000bxxx…0x1000fxxx`); inits
register services by id. The display's providers and the order that satisfies their dependencies
(found by logging NULL lookups — the firmware's own boot driver that calls these inits was **not located**):
```
hal-factory 0x1067d4c4 (ids 0x11..0x93, GPIO/pin objects: I/O regs 0x5a4/0x5c4/0x5e4 ...)   [scratch instance]
0x10683122 (0..0x10) 0x10681a1a (0xa7..0xae) 0x10685c6a (0xc3..0xc7) 0x10686654 (0xe7) 0x106844dc (0x9b..0xa6)
0x106804fe (0x95..0x9a) 0x10680dc6 (0xb5) 0x1068262c (0xbf) 0x10698272 (drivers 0xcb..0xe1) [scratch]
0x1061e242 (0xe5,0xe6) 0x1061c8a4 (0xe3)
0x10699d10 → LCD module 0xb8 ; 0x1069f2d8 → LCD driver objects 0xb1,0xb2,0xb3,0xe2 ; 0x10621852 → display state 0xe8
service holders (getter then slot1 init): 0xc005ccb0, 0xc005c284, 0xc005e164, 0xc006c644 (order matters)
display slot1 0x104a8b4c (lookups) ; display slot2 0x104a8c44 (driver + LCD bring-up + surfaces)
```
All 40 steps halt (7.3 s). `display slot2` performs the **LCD bring-up through GPIO bit-banging** (I/O regs
`0x5a4`/`0x5ae`, ~75 command cycles) and polls the handshake input **I/O byte `0xa2` bit 1** (`0x10685414`);
it then installs four surface objects (`display+0xb8..+0xc4`) with 640×480 descriptors. At SHOW time the
firmware reprograms the OSD surface to **720×480** with buffers `0x19c800` / `0x1f0e00`.
Classification: **firmware-executable:** everything above. **RECONSTRUCTED:** module-init order; two scratch
instances; I/O model (0xa2 toggles, other I/O reads 0); RTOS `int #0x40`→0; allocator. **Hardware-supplied in
the camera, modelled here:** the handshake pin, the external-bus window `0x4004xxxx` and LCD window
`0x5c009000` (reads return 0, writes logged). **UNKNOWN:** the boot driver that orders the inits; the LUT.

## 4. Observer — see `K5II_LCD_observer_analysis.md`
Notification-only calls on the display-state object's listener; executed genuinely once the state object exists.

## 5. Surfaces — see `K5II_LCD_surface_map.md`
Text is rendered into **a single 8-bpp OSD plane** (option B/C: separate overlay plane, host-side composition
unknown), base `0x19c800`, pitch 720 (`[sp+6]`), height 480 (`[sp+0xa]`).

## 6. Backend `p3ntax_lcd.py`
`LCD(h)`: I/O model + VRAM write watch (writer PCs, dirty bbox, host-write marker), `bring_up()`, `read_surfaces()`,
`capture()` (hash, counts, geometry), `write_raw()`, `write_indexmap_png()`, `diff()`, `verify_frame()`.
`LCDRuntime` = `UIRuntime` with the display brought up before the session. Python draws nothing.

## 7–8. Execution and captures (EXECUTED) — `lcd_render_trace.txt`
| frame | after | fw writes | nonzero | sha256 | changed vs initial |
|---|---|---|---|---|---|
| devmenu1_initial | SHOW halt 2 481 127 insns | 235 008 | 188 303 | `050d05ba57fc…` | — |
| devmenu1_idle | idle | 0 | 188 303 | same | 0 |
| devmenu1_down | DOWN sel 3 | 235 008 | 188 303 | `64ce00ffa3c6…` | 34 632 (rows 96–191) |
| devmenu2 | verified transition | 1 354 752 | 194 618 | `6e11801e988a…` | 68 421 |
| devmenu1_return | verified transition, sel 8 | 235 008 | 188 303 | `f9aa1e200916…` | 36 458 (rows 96–431) |
| devmenu1_reopen | MENU close + SHOW | 235 008 | 188 303 | `f9aa1e200916…` | = return |
Synchronisation: the draw is synchronous inside `onOpen`/the handler redraw (the renderer runs to completion
before the dispatcher returns; no deferred draw was observed — writes stop when the run halts).

## 9. Provenance (every frame)
Writer PCs are exclusively the renderer's blit loop (`0x104837da…0x10483866`, 12 PCs); text glyphs, the
selection bar and the `*` marker all come from that path via `0x1060c77c` (row primitive) and the page's draw
builder. **Not separately attributed:** background/border fills (none observed beyond the renderer's bg byte
`0x7f`); icons (none on these pages).

## 10. Frame-difference tests — A–E in `p3ntax_lcd_tests.py` (all pass; raw comparisons, then PNG).
Observation (EXECUTED, interpretation UNKNOWN): page 2 shows a second highlight bar on the "REGION CODE" row
left from Menu 1's selection-8 state; the firmware did not repaint it in this execution.

## 11. Negative controls N1–N10 — implemented against `verify_frame()` (host screenshot, all-zero buffer,
Python-initialised buffer, stop/limit runs, zero geometry, non-ROM writers, unlabelled conversion, hidden stub,
unchanged frame).

## 12. Performance (EXECUTED timings)
bring-up 7.3–7.8 s; SHOW 9.8 s (2.48 M insns); idle 0.0 s; key redraw 8.9 s; page transition 6.8–8.9 s;
frame export ≈0.3 s; peak RSS ≈ 0.5 GB; full evidence run 97 s. No firmware drawing was bypassed.

## 13. Viewer `p3ntax_lcd_viewer.py` — built (Tk 9 venv), keys → firmware events, displays the index map;
**not interactively verified in this session** (headless), so ULTIMATE is "built, unverified".

## Emulator changes (with tests)
`fr_emu.py`: FR step-division group `div0s/div0u/div1/div2/div3/div4s` (`0x974x/0x975x/0x976x/0x977x/0x9f60/0x9f70`;
exact for the canonical sequences used throughout the ROM — 1000+ sites) and `mov dr4/dr5` halves. Tests I1/I2
(600 random cases) + FR regression 24/24.

## Still UNKNOWN
The LUT/palette; the boot driver that sequences module inits; composition of the five planes (`0x70800`,
`0xbb800`, `0x12c000`, `0x19c800`, `0x1e7800`/`0x1f0e00`); why page 2 keeps the stale highlight bar.
