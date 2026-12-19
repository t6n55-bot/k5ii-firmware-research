# K5II — Ranked research backlog after M46

Re-evaluated after M46 (`K5II_M46_REPORT.md`): with a camera clock the firmware's timeline is the camera's, and the display
manager walks its own Rec Mode menu in place on the pad.

| rank | item | why | first step | evidence to date |
|---|---|---|---|---|
| 1 | **The flip-done event of a flag-0 apply, then read the menu through the plane buffer**: the display server's +0x7e latch stays 1 after the Rec Mode menu's present, so the walk's page flips (46.1/49.5/52.4 M) are refused and only every second redraw is visible on plane A; find what clears the latch on the camera (the `0x104a9180` path in `0x104a8ff4`; unit `0x40040000` completion = vector 18 group bit?) and model it (RECONSTRUCTED, hardware completion — not a host screen change); then a plane-A snapshot after each key and the glyph decoder on it, to read every page and sub-page the pad reaches; map the Rec Mode menu tree (pages 1–5, the playback / setup / custom tabs via RIGHT/LEFT) | the menu tree from the emulated camera, firmware-only | a per-record plane-A snapshot in the runner (observer on the key record + N instructions); scripted walks: RIGHT ×4, DOWN ×n, OK | §32 |
| 2 | **OK on an item**: which items open a sub-page, which toggle in place; the sub-page's keys | the editing paths of the menu | OK on each item of page 1 in camera time; read the plane | §32 |
| 3 | **The playback side**: the playback button (0x2d lever / which key) and the playback menu from the firmware's own path — the session appears only after a host request so far; find the firmware's own trigger of factory-B case 0 with a card | the session without host steps | the controller's class-2 builder; keys 0x2c..0x2e (levers, GPIO 0x5a3) | §26, §32 |
| 4 | A shooting-state consumer session; the Rec Mode menu's screens 1 / 4 / 6 | the Rec menu's owner in the session branch | the state at dm+0x374 | §30 |
| 5 | Carried over: A0's present handler, the first card write, the remaining key codes, the font-job selector, display-controller semantics | — | — | §25–§31 |

Recommended **M47**: items 1–2.
