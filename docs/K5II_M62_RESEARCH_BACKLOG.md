# K5II — Ranked research backlog after M61

Re-evaluated after M61 (`K5II_M61_REPORT.md`): the image unit's job sequence (header parse → decode into planar YCbCr → 2D crop into a
4:2:0 display frame) runs end to end under the M61 model; what remains for a faithful playback picture is the unit's true output format
and the display controller's video plane.

| rank | item | why | first step | evidence to date |
|---|---|---|---|---|
| 1 | **The display frame to the panel**: which display-controller registers take the 4:2:0 frame at physical 0x1013b120 (block B base 0x40040818? a video plane in the 0x400408xx group?), its colour conversion / scaling, and the compose with plane A (OSD) — and whether the frame is shown or the "cannot be displayed" page persists for another reason (`_m61i6/i7` summaries) | the picture on the panel | diff the `lcd_ctrl_after` writes of `_m61i6` against `_m61i3`; model the video plane's base/apply; render the composed output | §48 |
| 2 | **The unit's real output format**: 4:2:0 planar is inferred from the firmware's 2D copies; the chroma plane stride, the Y-plane stride (= width?), the scale bits 4–5 of +0xf00 for the main image (the 4928×3264 job: 1/4 or 1/8?), and the meaning of +0x0 bits 0–2 beyond class 1 | correctness of the rendered picture; the thumbnail/index screens | run the thumbnail (160×120) and main-image jobs through the model; compare the 2D copy geometry | §47–§48 |
| 3 | **The verified-owner indicator**: the playback-info object's words +0x250/+0x254 (copies of fileinfo+0x108/+0x10c) — which information-screen element reads them and how 1 / 2 are rendered (verified / unverified owner lines) | closes the digest story on the screen | watch reads of info+0x250/+0x254 (needs the INFO key / detailed-information screen) | §46–§48 |
| 4 | **The dial consumer**: the controller task's handler `0x105e7536` (fed by the third copy of the switch images, task 59) → the key-record producer → the menu's page handler; confirm statically the empirical law (0xff = no reading; the first value initialises; each later change moves one page per unit) | the dial law | static from `0x105e7536`; a read watch on the controller's third copy | §44–§48 |
| 5 | **The 0x45 reply payload**: the power manager's listener (`req+0x34 + 32·i`, slot +0x40) and what the 26 bytes mean; a neutral payload for the model | model fidelity | static on the listener found via the completion `0x10492b4a` | §45–§48 |
| 6 | Which chip runs the second FR image; the TX 0x46/0x48 payload layout (carried) | the image's role | static | §43–§48 |
| 7 | The service engine's actions through the direct handler call — carried unchanged; not pursued | — | — | §39–§48 |
| 8 | Carried over: flash geometry; settings mapper's third id range; font-job selector; city editor's redraw timer; key 0x22; status-screen exposure values; emulator speed (the memory-wrapper chain makes the post-decode phase ~10× slower — a consolidated observer layer) | — | — | §25–§48 |
