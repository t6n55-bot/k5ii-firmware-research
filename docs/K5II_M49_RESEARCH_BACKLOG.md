# K5II — Ranked research backlog after M48

Re-evaluated after M48 (`K5II_M48_REPORT.md`): keys land on the camera clock, a dialog's OK writes one byte of a two-level settings
store, and the item kinds (sub-pages, toggles, editors) are mapped.

| rank | item | why | first step | evidence to date |
|---|---|---|---|---|
| 1 | **The settings store's shape and persistence**: the id → offset table behind `0x104884e4` (name JPEG Quality's id and the bytes of the other dialogs), the second object `0xc04079a0` and its own master pointer, and where a changed setting goes when the camera powers off (EEPROM / flash / card) — observe only, never model a write to a persistent store | the complete, reversible path from a menu confirm to what the camera keeps | write-watch on `*(0xc04079a0 + 0xc)` and on the power-off path after a confirm; the callers of `0x1048e52e` | §35 |
| 2 | **Numeric editors and the e-dials**: Date / Time fields, ISO, EV steps, Input Focal Length — which input moves them (the rear e-dial is not one of the five pad pins; find its switch code or GPIO among the unassigned codes) | the editing paths that the pad alone cannot drive | the M39 key census codes with no effect in the menu; the dial's record bits in the switch image | §25, §35 |
| 3 | **The return from the menu**: MENU closes the menu and nothing redraws (no session); the camera's return to the status screen and re-opening | a complete firmware-only shooting-mode loop | the class-2 transition after exit value 0; the status-screen trigger (mode 0x3000d) after a close | §33 |
| 4 | **The playback side**: the playback button (lever pins GPIO 0x5a3 / which key) and the playback menu from the firmware's own path | the session without host steps | keys 0x2c..0x2e; the controller's class-2 builder | §26, §32 |
| 5 | Carried over: A0's present handler, the first card write, the remaining key codes, the font-job selector, display-controller semantics (`0x400400c2` bit 7, per-frame words 0x1d1d / 0xe0e), the city editor's redraw timer | — | — | §25–§35 |
