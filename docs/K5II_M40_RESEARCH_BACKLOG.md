# K5II — Ranked research backlog after M39

Re-evaluated after M39 (`K5II_M39_REPORT.md`): the emulated camera has a card, the MENU key opens the Rec Mode and
playback menus, the four-way pad is named, the status screen is presented.  What blocks the next level is one rule of the
display manager.

| rank | item | why | first step | evidence to date |
|---|---|---|---|---|
| 1 | **The display manager's exit on the first switch report** (exit value 0x18 from `0x102b1572` → `0x102b1f84`): the Rec Mode menu, the playback menu, the editor and the direct-key screens all close 60 k instructions after their present, when the next all-released report arrives | with that rule understood (a key-level condition? a timer? a wrong byte in the all-0xff image, e.g. the mode dial / e-dial values 0x2a/0x2b or the lever byte 11) the menus stay up and can be walked with UP/DOWN/OK | disassemble `0x102b1572..0x102b1640` and `0x102b1f84` against the stored key levels (+0x380..); try switch images with plausible dial values (`P3NTAX_SWITCH_IMAGE`) and a longer report period | §24, §25 |
| 2 | **Walk the menus**: with item 1, DOWN/UP/RIGHT/OK (0x13/0x11/0x14/0x06) in the Rec Mode menu and the playback menu; read every page; enter a sub-page | the menu tree mapped from the emulated camera | `_m39menu` setup + `P3NTAX_KEY_SCRIPT` sequences; one PNG per presented frame | §25 |
| 3 | **The session's own present** (A0 `0x1034b92a..0x1034baf2`, apply at `0x1034baa2` behind state bytes): what state the consumer session needs to apply its "No image" / playback screens itself | the remaining gap of M39 item 2 | record the A0 object's bytes at the gated branches; compare with a run where the manager presents | §25 |
| 4 | **Media slots +0x30 and +0x80** (answered 0; FS wrapper `0x106c1aae` from task 5's reset handler; listener registration from `0x105f2756`) and the first write to the card (DCIM creation when a picture would be taken) | completes the card model; the sparse image is writable already | implement from the call sites; a run that reaches a capture | §25 |
| 5 | **The remaining key codes**: 0x22 (overlay 0x3000f / screen 0x1d, no text), the wake group 0x00/0x01/0x05/0x0a/0x18 (S1/S2/AF/AE-L/…), the 8-bit codes 0x2a/0x2b (e-dials) and 0x2f..0x35 (mode dial / levers) | names for the rest of the switch table | icon draws of screen 0x1d; dial values in `P3NTAX_SWITCH_IMAGE` | §25 |
| 6 | **The font job's three-level output**: a per-job dump of every unit register inside `DisplayUnitModel` (the m26 log is capped) to settle whether anything but the glyph table differs | the last RECONSTRUCTED step of the text path | one run, diff font vs 0x40a8 icon jobs | §23, §25 |
| 7 | Display controller semantics (present-on-base-write vs apply bit) | an UNKNOWN of the displayed-frame model | public Milbeaut documentation if any | §22 |

Recommended **M40**: items 1–2.
