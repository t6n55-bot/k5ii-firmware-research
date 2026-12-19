# K5II — Ranked research backlog after M33

Scoring as before.  After M33 the pipeline renders the firmware's shooting screen (mode P guide display) with icons,
text and the firmware's palette, 31 M instructions after reset, with no host UI step.

| rank | item | why | first step | evidence to date |
|---|---|---|---|---|
| 1 | **Screen 0x1b's text and the later screens**: at its copy only a black box; find the text path (blit A after the copy? a second copy?) and snapshot plane A on every copy and at the 0xab screens; name the screen ids from their classes | the full power-on sequence as pictures | snapshots on every 2D copy to plane A and on the manager's screen events; longer auto-off (setting id 0x196) | §19 |
| 2 | **Key presses end to end**: a pressed switch image for one period (`P3NTAX_SWITCH_IMAGE`) → key handler → UI task stack (M30) → menu screens rendered | the menu system under the kernel, drawn by the firmware | MENU / INFO / OK keys from the key table `0x1077bf18` | §16, §19 |
| 3 | Make the M33 models the pipeline defaults (2D engine, unit decoder, alias, periodic reports) once R12/R13/R19 (legacy UI phase) have firmware-driven replacements; retire the device first-start event | one pipeline | | M28–M33 |
| 4 | The alias in general: survey `0x8xxxxxxx` accesses across the run (stacks `0x8020xxxx`, message buffers) and confirm no range is used in both views for different data | soundness of the memory map | trace reads/writes per 1 MB window in both views | §19 |
| 5 | Name the drawn icons (descriptor ids via `icon_get_bitmap` arguments) and dump the glyph atlas as a font sheet | documentation; a script-font comparison | `p3ntax_icon_codec.py` on the ids seen in `_m33c` | §19 |
| 6 | Sub-CPU report contents; console id 4653133; the 60-s alarm's dormant tasks | unchanged | | M30–M33 |

Recommended **M34**: items 1–2 — the whole power-on picture sequence, then the first key press drawn by the firmware.
