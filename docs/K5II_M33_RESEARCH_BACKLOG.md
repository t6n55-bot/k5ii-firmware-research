# K5II — Ranked research backlog after M32

Scoring as before.  After M32 the firmware composes its screens through the modelled 2D engine, plane A shows the
layouts of screens 0x12 and 0x1b, and the sub-CPU model keeps the input path alive with periodic switch reports.

| rank | item | why | first step | evidence to date |
|---|---|---|---|---|
| 1 | **Why the icon/text regions are index 0**: the decoder fills the staging area with literal bytes, the transfer unit copies 38 blocks, yet the blits into the compose buffer are solid; candidates: the unit converts (tables `+0x18..+0x54`) rather than copies; the CPU blit (`0x1020190a`, `0x10202a30`) reads another cache; index 0 is the icon background and the glyph indexes are lost | real icons and text on the frame | compare a decoded icon in the staging area with its M18 PNG (same icon id); trace the CPU blit's source pointer; dump the cache block after a copy | §18 |
| 2 | **The palette in force**: task 2 writes `0x400400d0..` and `0x400408d0..` (0xffff) and `0x400500a0..`; capture the LUT banks (M17 `0x40040400`) at snapshot time and render plane A in colour | readable frames | extend the snapshot with `lcd.palette()` and the controller's palette registers | §18 |
| 3 | 2D engine mode word 0x808 and control bits 0x80/0x03/0x7c/0x40 (transparency key? plane mask?); the two colour words | correctness of the composition | descriptor fields `+0x1e/+0x20` of the job vs the screens that request them | §18 |
| 4 | The screen sequence 0x12 (3 s) → 0x1b → 0xab (30 s / 15 s) and the auto power-off at 1 min: name the screens from their classes/resources; make the auto-off setting selectable in the pipeline (setting id 0x196) to study longer sessions | longer observation window | | §17, §18 |
| 5 | Key presses through the periodic report (a pressed switch image for one period) — the on-demand UI task stack of M30 | menus | `P3NTAX_SWITCH_IMAGE` sequences | §16 |
| 6 | Retire the device first-start event; sub-CPU report contents; console id 4653133 | unchanged | | M30–M32 backlogs |

Recommended **M33**: items 1–2 — icon and text pixels on the composed frame, in colour.
