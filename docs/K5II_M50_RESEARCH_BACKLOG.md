# K5II — Ranked research backlog after M49

Re-evaluated after M49 (`K5II_M49_REPORT.md`): the settings store is one RAM master with two working copies and named ids; the
power-off sequence stops at a semaphore the emulation never signals; the dial/lever report 0x46 is consumed per record.

| rank | item | why | first step | evidence to date |
|---|---|---|---|---|
| 1 | **The power-off sequence**: who signals semaphore 12 (the display manager blocks on it at the auto power-off alarm), what the controller's flag 89 bits 0x10/0x40 mean, and the store write that must follow (EEPROM / flash / card) — observe only, never model a write to a persistent store | the persistence of a changed setting, and the camera's own shutdown path (M29's power-off hang is the same door) | a function trace of task 58 around 57.14 M (`P3NTAX_FN_TRACE`), the semaphore's owner object (the wait site's r4), the controller's class-2 power-off state | §36 |
| 2 | **The 0x46 report's semantics**: which payload bytes are the e-dials (incremental counts consumed per record), which the levers / mode dial, and how record bytes 15–16 are decoded from it (the only two that follow the payload so far); then the numeric editors (Date / Time fields, ISO, EV steps) driven by the dial | the inputs the pad cannot give | the builder's table reads (`0x1077c000`, `0x1077dc00`) against the record bytes 11..16 = fb 0f 08 00 0f 01; one-byte sweeps of payload bytes 0–2 and 8–26 with the menu open | §36 |
| 3 | **The return from the menu**: MENU closes the menu and nothing redraws (no session); the camera's return to the status screen and re-opening | a complete firmware-only shooting-mode loop | the class-2 transition after exit value 0; the status-screen trigger (mode 0x3000d) after a close | §33 |
| 4 | **The playback side**: the playback button (lever pins GPIO 0x5a3 / which key) and the playback menu from the firmware's own path | the session without host steps | keys 0x2c..0x2e; the controller's class-2 builder | §26, §32 |
| 5 | Carried over: the mapper's third id range, A0's present handler, the first card write, the remaining key codes, the font-job selector, display-controller semantics, the city editor's redraw timer | — | — | §25–§36 |
