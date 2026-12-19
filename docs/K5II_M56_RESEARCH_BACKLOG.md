# K5II — Ranked research backlog after M55

Re-evaluated after M55 (`K5II_M55_REPORT.md`): the e-dials are usable inputs; the second FR image is emulable; the service-script
actions need the M19 handshake.

| rank | item | why | first step | evidence to date |
|---|---|---|---|---|
| 1 | **The dial law and the numeric editors**: one run per dial with single +1 steps (byte 9 then byte 10) against the M47 page map to derive delta → tab-group / page; then the Date editor (M48 path) with dial steps on the Date and Time lines, and the exposure values on the status screen | the inputs the pad cannot give, now reachable; the editors M48 left untouched | two runs with `P3NTAX_DIAL_SCRIPT`, pages read from the flip frames | §42 |
| 2 | **The second FR image, functionally**: atlas pass at link base `0x80000` (functions, I/O references, the UART block `0x70–0x7b`, the event table `0xec658`), a minimal I/O model (clock-ready `0x511`, status `0xf2`) so the smoke run reaches its main loop, then look for the CPUCOM frame engine (16-byte buffer, byte-sum, idle 0xee) | the sub-CPU's real replies; which MCU answers 0x70 / 0x45 / 0x50 | `r2_smoke2.py` + an I/O model table; a region-2 function list | §41–§42 |
| 3 | **The store-operations mask via the service engine**: with the user's go-ahead, the M19 service-session host step + a `[USR_DAT_CLEAR]` / `[CPU_ADJ_DAT_READ]` card and the ops hook (observe-only; the firmware's flash attempt lands in the private overlay as in M52) | decodes `0x105ec486`'s bits and the factory-reset slot path | `p3ntax_script.py` path + `p3ntax_m53` observers | §39–§42 |
| 4 | Carried over: the flash geometry; the playback side; the settings mapper's third id range; A0's present handler; the first card write; the font-job selector; the city editor's redraw timer; the Format path's card activity | — | — | §25–§42 |
