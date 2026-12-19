# K5II — Ranked research backlog after M27

Scoring as before. After M27 the controller takes the firmware's **normal** power-on branch (classification result 0:
switch levers idle, link up, no console diagnostics) and requests the mode state `0x3000a`; the UI does not start because
that mode is the one the firmware chooses when the status object's three validity markers are not set.

| rank | item | why | first step | evidence to date |
|---|---|---|---|---|
| 1 | **Mode `0x3000a` and the validity markers** — the status object (`controller+4` → `+0x14`) words `+8/+0xc/+0x10` compared with `0xa55a5aa5` (`0x10488374/0x10488388/0x1048839c`); which settings they guard (backup/NVRAM validity: initial setup done?), who sets them (`0x104883b0..` setters via `0x1048d558/0x1048d56c/0x1048d580`), and what the normal mode code is when they are set (`0x105eb54a` → `0x105e8c58`) | decides whether the normal UI (or the initial-setup UI) starts | trace the setters' callers; model the markers as set (RECONSTRUCTED "camera already set up") and see which transition and UI follow | `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §10–§11 |
| 2 | **The dispatcher ↔ display manager stop handshake** in mode `0x3000a`: event `0x2000` on flag 91 re-posted every 10 ticks by the display manager (`0x102afd5c`), dispatcher waiting flag 89 bits 4/6 | releases the controller's first transition in the normal branch | find what the display manager's `0x2000` handler waits for (store records read through `0x1049457a/0x10496160`; UI-owner check `0x10597b0c`) | §10 |
| 3 | **Sub-CPU status reports' real content**: `0x46` (91 bytes, index 8), `0x4a` (77, index 9), `0x58` (cause); the lever/dial fields the input builder derives bytes 12..16 from | removes the RECONSTRUCTED zeros/ones behind the mode choice and dial positions | decode the index-8/9 record classes' getters used by the controller and the input builder | §9 |
| 4 | Retire the M23 host key record and the activation go signals (the real path exists) | fewer host steps | — | `host_steps` |
| 5 | Consumer-menu controller by runtime evidence (M9.x) | after #1–#2 | | `K5II_CONSUMER_MENU_INVESTIGATION.md` |
| 6 | Service-script path under the kernel; device-init task 44; cyclics | unchanged | | |

Recommended **M28**: items 1–2 — "the normal UI": model the validity markers as set, drive the resulting transition and the
display-manager handshake until the firmware's own shooting (or initial-setup) screen replaces the splash.
