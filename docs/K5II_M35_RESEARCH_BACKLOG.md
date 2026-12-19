# K5II — Ranked research backlog after M34

| rank | item | why | first step | evidence to date |
|---|---|---|---|---|
| 1 | **Issue the UI-session request and watch the firmware build the menu**: call the controller's information listener (`0x105e5504`, value 0x50000) as a host step at a kernel boundary inside the first minute, or post it the way UI task 66 did in `_m28p`; expect the type-3 transition, factory-B cases 0/1/2/4, tasks 62..73, the screen manager session and a menu frame on plane A | the menu drawn by the firmware under the kernel | a drive-loop boundary hook at t ≈ 32 M; then keys (arrows/OK) through `P3NTAX_KEY_SCRIPT` into the menu | §20 |
| 2 | **Where the shooting screen requests the menu**: the display manager's screens' key handling, the input task's UI base (`0x1022f2b8` → request `0x01120054`), or a listener created by an unmodelled subsystem (lens / card / AF reports) | the real MENU path | trace `0x01120054`'s handler with a key record; list listeners registered on the controller's interfaces at startup | §20 |
| 3 | Screen 0x1b's text and the names of screens 0x1b / 0xab; snapshot plane A on every copy and on every manager screen event | the complete picture sequence | | §19, §20 |
| 4 | Make the M33/M34 models the pipeline defaults; retire the device first-start event; the alias survey | one pipeline | | M33 backlog |
| 5 | A longer session: the auto power-off setting (id 0x196) as a host memory state, or periodic key activity | observation window | | §17, §20 |

Recommended **M35**: items 1–2 — the menu on screen, then its real trigger.
