# K5II — Ranked research backlog after M54

Re-evaluated after M54 (`K5II_M54_REPORT.md`): the e-dial counters are switch-image bytes 9/10; the second FR image is mapped
structurally but not functionally; the Set-up Reset is a RAM operation.

| rank | item | why | first step | evidence to date |
|---|---|---|---|---|
| 1 | **Drive the e-dials through the key script's own image**: extend `P3NTAX_KEY_SCRIPT` (or the edge-report model) so the periodic switch image carries bytes 9/10 (e.g. `Nms:dial9=0xfe`), then watch the Rec menu tabs and the record (`P3NTAX_M52_BLOCKS=1`, last 300 kept) | the inputs the pad cannot give; numeric editors; the Date editor | one knob in `p3ntax_m21.py`'s periodic report image, one run | §41 |
| 2 | **The second FR firmware, functionally**: run the atlas method on `0xa00000..0xa80000` at link base `0x80000` (functions, strings, I/O references; its serial units and GPIO lines), find the frame assembler (byte-sum over 15 bytes, idle 0xee) and the command dispatcher; decide whether it is the CPUCOM partner (0x70 / 0x45 / 0x50, the 91-byte 0x46) — then it becomes a candidate for `fr_emu` (same ISA) | the real sub-CPU replies; the dial source | `p3ntax_atlas`-style sweep on the region; a RAM/ROM map; `fr_emu` smoke run of `0x8b55c` | §41 |
| 3 | **The store-operations mask**: exercise the service paths that call `0x105ec486` (the script tokens `USR_DAT_CLEAR`, `CPU_ADJ_DAT_READ`, `DSP_USR_DAT_READ` on the virtual card, M19's script engine) with the ops hook; decode the bits (factory reset `0x1048b3e2`, re-read `0x1048b3fe`, save-items `0x1048bd6e`, save-master `0x1048fb18+0x1048b478`) | completes the settings picture; the factory-reset path to `0x10008a80` | virtual card with a `[USR_DAT_CLEAR]` script, observers only (no persistence modelled) | §39–§41 |
| 4 | Carried over: the flash geometry and enable/disable primitives; the playback side; the settings mapper's third id range; A0's present handler; the first card write; the font-job selector; the city editor's redraw timer; the Format path's card activity | — | — | §25–§41 |
