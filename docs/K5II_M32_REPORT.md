# K5II — M32: the render pipeline, the first firmware-composed frames, and the periodic switch report

PENTAX K-5 II v1.04, main image sha256 `c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c`. Offline only.
Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. 2026-11-10. Items 1–2 of `K5II_M32_RESEARCH_BACKLOG.md`.
Investigation notes: `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §18.

## 1. Result in one paragraph

The screens were being drawn all along — through hardware the pipeline only pretended to run.  After the display
manager's go, a display server task configures the display controller and hands jobs to a 2D engine (unit
`0x40060100`, worker task 26) and a transfer unit (`0x40090000`, task 15); the M22/M26 models signalled completion
without moving a byte, and the plane the firmware shows (`0xc1e1aa00`) was not even tracked.  With the 2D engine's job
format decoded from the driver (fill index in the control word's low byte, op in bits 8–10, pitches, size, source,
destination) and two opt-in models that execute fills, copies and the unit's block copies, every operation runs and
**plane A receives the composed screens**: the 3-second power-on screen 0x12 (a layout of boxes and two strips) and
then screen 0x1b (a message box).  The boxes are solid index 0: the icon bitmaps the firmware decodes and copies into
its icon cache arrive at the compose buffer as zeros — the next boundary.  Item 2 is done: the sub-CPU model can report
its switch image every 500 ms; the startup is unchanged, the settle step never loops, idle reports do not restart the
auto power-off timer, and the camera powers itself off after its virtual minute, as it should.

## 2. What was established

| item | label | fact |
|---|---|---|
| render pipeline | EXECUTED | manager → mailbox 1 → display server task 2 (8.5 M insns) → mailbox 22 → 2D-engine task 26 (52 jobs) and mailbox 11 → transfer task 15 (38 jobs); task 2 programs the display controller (block A/B buffers, plane A `0x400400c8` = `0xc1e1aa00`, plane B `0xc1c9a400`, palette, LCD panel registers `0x5c0030xx`) |
| 2D engine registers | STATIC+EXECUTED | driver `0x10526b3c` (descriptor → setters `0x106963ea..0x10696656`): `+0x100` op bits 8–10 (7 fill / 6 copy) + fill index bits 0–7 + start bit 14; `+0x102` mode 0x808; `+0x10c` src pitch (0 = fill), `+0x10e` dst pitch, `+0x110` width, `+0x112` height, `+0x114` src, `+0x118` dst (physical) |
| operations | EXECUTED `_m32b` | 60: fills of the compose sets (640×480 + 2×320×240 at `0xc1b64e00`, `0xc1aa9600`, `0xc1ceea00`), the OSD planes (720×480, index 0x7f), strips (640×8, index 0x7c), boxes (640×96 index 0x40, 320×48 index 0x82/0x7f); copies compose set → block-A buffer and compose buffer `0xc1b19e00` → plane A (t 31.30 M, 40.21 M) |
| transfer unit | EXECUTED | 38 copies of decoded icons from the staging area `0xc0fbc980` (written by the run-length decoder `0x10405382` ← `icon_get_bitmap 0x1040512c`) to the icon cache (`0xc110f6c0`, `0xc11bcec0`, …; `+0x10` src, `+0x14` dst, `+0x0c` count) |
| models | RECONSTRUCTED (opt-in) | `DmaIrqModel.perform` (`P3NTAX_2D_MODEL=1`), `DisplayUnitModel.perform_copy` (`P3NTAX_UNIT_COPY=1`); 63 ops, 11.4 MB written in `_m32f` |
| CPU drawing | EXECUTED | the UI framework writes the compose buffer itself: `0x10202a30` 304 128, `0x1020190a` 43 968, `0x101fd1fa` 112 pixels |
| frames | EXECUTED `_m32f` | plane A after the copies: t 31 390 734 (screen 0x12) boxes 64×48 … 368×48 of index 0 (58 656 px) on 0x7f + strips of 0x7c at y 272/400; t 36 905 478 (screen 0x1b) one 398×48 box at (120,128) — `m21_traces/m32_planeA_m32f_{0,1}.png` |
| boundary | UNKNOWN | why the icon/text regions are index 0: cache content vs the CPU blit's source, the transfer unit's tables (`+0x18..+0x54`: 0x8000, 0x8800 … — conversion rather than copy?), or a LUT-dependent index |
| periodic report | EXECUTED `_m32a2` | `SubCpuModel.periodic` 500 ms: 71 reports; result 1, mode `0x30001`, 231 exchanges / 0 errors; settle step 0 re-posts (pushes 31.52/31.56/32.53 M); idle reports do not restart alarm 22 → camera powers off at t 37.02 M |
| runner fix | — | the drive loop counts its budget cumulatively while the periodic model is on (each injected interrupt used to restart it; with reports every 500 ms the activation never ended — the first M32 run's hang) |

## 3. Host steps and models that changed

`p3ntax_m21.py`: `DmaIrqModel(model_2d=…)` with `perform()` and an `on_op` observer; `h.sub/h.lcd/h.dma` and
`h.dma_on_op` for early instrumentation; `P3NTAX_2D_MODEL`, `P3NTAX_UNIT_COPY`, `P3NTAX_SWITCH_PERIOD_MS` host steps;
cumulative drive budget with the periodic model.  `p3ntax_hwmodels.py`: `SubCpuModel.periodic` (`switch_period_ms`,
`switch_image`), `DisplayUnitModel.perform_copy` (unit `0x40090000`).  `p3ntax_m32.py` (new): register dumps of
tasks 2/15/26, the 2D operation list, tracking of the 21 buffers the pipeline names, frame capture of every plane with
content, plane-A snapshots after each copy, pipeline defaults (M30 pipeline + 500 ms reports).  The standard run is
unchanged (all models opt-in).

## 4. What this does not prove

The 2D engine's mode word, colour words and the meaning of the control bits beyond op/index/start are not decoded; the
transfer unit is modelled as a plain copy although its register tables suggest a conversion; the icon pixels' absence is
not explained; the palette (LUT) in force for these indexes was not captured, so the pictures are index maps; the real
sub-CPU's report schedule is a hypothesis (500 ms).

## 5. Tests and files

`p3ntax_rtos_tests.py` **62/62** (R27a periodic model; R27b render pipeline and plane A), `p3ntax_atlas_tests.py` 91/91.
Runs: `_m32b` (register dump), `_m32a2` (periodic model), `_m32c/d/e/f` (models, frames; `_m32f` with snapshots).
Next: `K5II_M33_RESEARCH_BACKLOG.md`.
