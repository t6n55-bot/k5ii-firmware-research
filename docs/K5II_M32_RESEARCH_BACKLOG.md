# K5II — Ranked research backlog after M31

Scoring as before.  After M31 the normal branch runs with no host UI step, the display manager's settle loop ends when
two switch reports arrive, and the auto power-off is understood.  Screens are created; nothing is drawn.

| rank | item | why | first step | evidence to date |
|---|---|---|---|---|
| 1 | **What draws a created screen**: after the settle the manager idles on flag 91; the screen objects (0x12 vt?, 0x1b `0x107161b4`, 0xab) have draw methods never called; the device gets four requests (flag 61 bit 22) and starts no transfer | the first firmware-drawn frame | list the manager's post-settle actions (`0x102b0432..`, `0x102b0d44`), the device request ids (`_m31g`), the device's handlers for them, and the screens' vtable methods invoked by the manager (`vt+0xc8` at `0x102af95c`, `vt+0x1f0`, `vt+0x280/0x220/0x228`) | §17 |
| 2 | **Periodic switch-report model**: make the sub-CPU model report the switch image on a schedule (hypothesis: every poll round or every N ms) so key handling, the auto-off timer restart and the manager's settle happen without an experiment knob | removes `P3NTAX_EARLY_IMAGES` | add `SubCpuModel.switch_period`, verify the stage 0 → 1 → 2 and the timer restarts | §17 |
| 3 | **The display device after its go**: its sub-CPU messages (mailbox 6 at 29 140 578 …), its request handlers (`0x1078ecec`), the flag-61 bit-22 requests, and whether the first-start event (bit 2, still a host step) is produced by the manager's go | the last UI-related host step | `_m31g` device requests; disassemble the device's handler for each id | M28, §17 |
| 4 | Screen ids 0x12 / 0x1b / 0xab and alarm 23 (3 s, 30 s, 15 s): name them (guide display? status? LCD power save?) from the screen classes' resources | reading the UI | the factory's class per id; strings/icons referenced | §17 |
| 5 | Sub-CPU report contents (`0x46`, `0x4a`, `0x41`, `0x58`), console id `4653133`, the 60-s alarm's six dormant tasks | unchanged | | M30 backlog |

Recommended **M32**: items 1–2 — the first drawn frame, and the switch-report model that keeps the camera awake.
