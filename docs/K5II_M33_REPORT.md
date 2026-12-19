# K5II — M33: the icon codec's hardware stage, the uncached RAM alias, and the first rendered shooting screen

PENTAX K-5 II v1.04, main image sha256 `c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c`. Offline only.
Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. 2026-11-10. Items 1–2 of `K5II_M33_RESEARCH_BACKLOG.md`.
Investigation notes: `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §19.

## 1. Result in one paragraph

The firmware now renders its own shooting screen in the emulator: mode letter "P", RAW / RAW+ icons, the green-button
assignment, "AF --" and the two dial icons with Tv / Av, in the palette the firmware itself loaded
(`K5II_M33_first_rendered_shooting_screen.png`).  Two things stood between M32's black boxes and this picture.  First,
the transfer unit `0x40090000` is the second stage of the UI icon codec — a JPEG-DC-style category code over pixel
deltas, with its code and length tables programmed into the unit's registers — and the M32 "copy" model left compressed
data in the icon cache; both stages are now reproduced in Python (`p3ntax_icon_codec.py`), verified bit-exactly against the
M18 battery-icon manifest and PNG, and used as the unit's model.  Second, the UI framework reads hardware-written buffers
through the `0x80000000` window while the CPU writes them at `0xc0000000`; the emulator had no alias, so every such read
returned zeros.  With the alias modelled (opt-in), icons and glyphs appear.  The palette in force is captured with each
snapshot.  The standard run is unchanged: every new model is opt-in.

## 2. What was established

| item | label | fact |
|---|---|---|
| unit `0x40090000` | STATIC+EXECUTED | icon codec stage 2: code table `+0x18..` (index 1.. = symbol 0..), lengths `+0x38..`, src `+0x10` (stage-1 stream), dst `+0x14`, count `+0x0c`; icon tables ROM `0x101b4f58`, glyph-atlas tables `0x101f3400`; 38 decodes per run |
| codec | RECONSTRUCTED → verified | stage 1 zero-run (`0x10405382`); stage 2 category/delta: symbol k, k extra bits, JPEG sign rule, pixel = prev + delta; descriptor `+4` = stage-1 length; battery icons 0x1A3..0x1A7: stored sizes and consumed bits identical to the M18 manifest, 0x1A3 identical to its PNG |
| the alias | EXECUTED+RECONSTRUCTED | blit B `0x10202a30` reads the icon at `0x8119f1c0` (decoded to physical `0x119f1c0`), blit A `0x1020190a` reads glyphs at `0x818033a0` (inside the decoded atlas); `fr_emu.Mem.ALIAS_80` maps `0x80000000..` onto the `0xc0000000..` RAM (`P3NTAX_RAM_ALIAS=1`); no fault, startup unchanged |
| the frame | EXECUTED `_m33c` | plane A at t 31 375 643: 31 719 px index 0, 10 240 px 0x7c, 5 041 / 3 001 / 1 126 px of 21 / 46 / 70, rest 0x7f; "P", RAW, RAW+, green button → P, AF --, Tv / Av dial icons |
| palette | EXECUTED | LUT bank `0x40040400` complete (256) before the first copy; 0x7f transparent (254,0,254,α0), 0 black, 0x7c (75,77,76), 21 (228,230,229), 46 (188,190,189), 70 (152,154,153) |
| draw path | EXECUTED | `icon_get_bitmap 0x1040512c` (49×): stage 1 into `0xc0fbc980`, job to mailbox 11 (task 15), wait flag (`0x104053cc`); widget drawer `0x101fbdf6` (137×) → blit B; text via blit A from the glyph atlas (`0xc17dd8a0..`, 437 760 bytes decoded) |
| screen 0x1b | UNKNOWN | at its copy (t 36 825 573) only the 398×48 black box — its text path not followed |

## 3. Host steps and models that changed

`fr_emu.py`: `Mem.ALIAS_80` (opt-in).  `p3ntax_hwmodels.py`: `DisplayUnitModel.perform_copy` decodes with the
programmed tables (copy fallback), logs mode/bits/first bytes.  `p3ntax_icon_codec.py` (new): both stages, descriptor
lookup, PNG export, CLI.  `p3ntax_m21.py`: `P3NTAX_RAM_ALIAS` host step.  `p3ntax_m32.py`: palette capture per snapshot,
over-black renders.  `p3ntax_m33.py` (new): blit / icon-lookup watch points with return-value capture and memory samples.
Tests: R28a (codec vs manifest and PNG), R28b (the rendered frame and the LUT).

## 4. What this does not prove

The alias is modelled from one kind of evidence (hardware buffers read through `0x81xxxxxx`); the real MB91 map may
treat the window differently for other ranges.  The codec's sign rule and the "previous starts at 0" convention are
verified on six icons and the atlas decode count only.  The icon ids drawn on the screen were not named from the
descriptor table.  Screen 0x1b's text is missing.  Run time grew to ~270 s.

## 5. Tests and files

`p3ntax_rtos_tests.py` **64/64**, `fr_emu_tests.py` 34/34, `p3ntax_atlas_tests.py` 91/91.  Runs: `_m33a` (decoder),
`_m33b` (blit sources), `_m33c` (alias: the frame).  Pictures: `K5II_M33_first_rendered_shooting_screen.png` (over black),
`…_rgba.png`, `…_indexmap.png`.  Next: `K5II_M34_RESEARCH_BACKLOG.md`.
