# K5II — Ranked research backlog after M30

Scoring as before.  After M30 the pipeline runs the normal branch with no host UI step: the firmware gives its own go
signals, enters `0x30001`, and the display manager creates screen 0x12 (then 0x1b, 0xab) — but draws nothing and ends
in a re-post loop.

| rank | item | why | first step | evidence to date |
|---|---|---|---|---|
| 1 | **The display manager's event-0x8000 loop** (`0x102b041c` in handler `0x102afd5c`: `set_flg(91, 0x8000)` + `dly_tsk`, 56 588 times in `_m30d`), gated by the display device (`0x10533296(dev)`, byte `dev+0x416`) | the shooting screen is created but not drawn | disassemble `0x102afd5c` around `0x102b03ee..0x102b0432`; watch the condition and the device's `+0x414..+0x41c` bytes; compare with the device loop (M28) | §16 |
| 2 | **Screen 0x12's draw path**: which screen object/task writes the OSD plane in the normal branch (in `_m30d` task 58 ran ~22 k new pcs, mostly in `0x102824a2`, `0x1027bdc0`, `0x10277946`) | the first firmware-drawn shooting frame | per-function instruction counts for task 58 after t 29.3 M; the display units model's completions | §16 |
| 3 | **Retire the device first-start event** (flag 61 bit 2; still RECONSTRUCTED) — with the firmware's own go chain in place (58 → 45) re-check whether the manager's go to the device makes the event unnecessary, or find the producer | the last UI-related host step | run the M30 pipeline without `P3NTAX_DEVICE_GO` | M28, §16 |
| 4 | **Screen 0x1b and request `0x01120053` with state 0** (screen class `0x107161b4` slot `0xb4` during the pending open) — why a screen posts state 0 right after 0x12 | may be the reason 0x12 never draws | watch `0x1027778a`'s caller and the manager's `+0x3bc`/`+8` after it | §16 |
| 5 | The on-demand UI-stack start: inject one key through the real receive path (M26 step 2) in the M30 pipeline and watch the key handler `0x105e562e` create/start elements | menu UI in the normal branch | `P3NTAX_SKIP_STEP2` unset + M30 watch points | §16 |
| 6 | Sub-CPU replies with content (`0x05` table, `0x1e`, `0x73`, `0x03`); the 60-s alarm 22 and its six dormant tasks; console id `4653133` | unchanged | | M30 backlog #4/#6 |

Recommended **M31**: items 1–2 — "the first firmware-drawn shooting frame": understand and, if a model is missing, model
the condition the display manager polls, then follow screen 0x12 to the OSD plane.
