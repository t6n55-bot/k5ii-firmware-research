# K5II — Ranked research backlog after M68

Re-evaluated after M68 (`K5II_M68_REPORT.md`): the dial chain is read end to end (switch byte → KeyEvent key → virtual key id 0x2d–0x30 +
magnitude → page handler → ring stepper → display manager), the report fields are mapped to their consumers, record bytes 12–13 are
derived from payload byte 4's nibble, and the histogram page is bounded (not reached in 590 M instructions; a 1.6 G run in flight).  Items 6–10 of the M68 backlog are carried as they were.

| rank | item | why | first step | evidence to date |
|---|---|---|---|---|
| 1 | **The 0x46 store in the model**: route the switch-image script into the 0x46 report payload as well (chunk 0 = the switch bytes, M64) so the field readers (`0x104f6e56` … `0x103591c6`, the status screen's `0x104f7b24`) see the same bytes as the KeyEvent path — then read what the UI makes of byte 9's nibbles (3 / 5 states) and byte 10's fields | the second reading of the dials and the switch-image fields on screen | extend `SubCpuModel`'s 0x46 builder; probe the field getter for ids 0x1f–0x23 again | §51–§55 |
| 2 | **The virtual ids 0x2a–0x2c, 0x32–0x36**: which keys (0x24, 0x2f, 0x30 …) and which screens consume them (the page handler's cases 0x17, 0x1d, 0x2e, 0x32, 0x35, 14, 11, 12) | the rest of the UI's key vocabulary | static on the page handler's cases and the detectors' stores `0xc0006a1c..44` | §54–§55 |
| 3 | **Payload byte 4's nibble** (sub-CPU `0x3410c` bits 0–3 → key 0x19 → record bytes 12 / 13 enumerations {0,1,2,3,9} / {3,5,0xf,4,0x10,0xff,0xd,9,8}) — which physical switch; the consumers of record bytes 12 / 13 (keys 0x2f, 0x30 → virtual ids 0x32 / 0x34) | the derived bytes' meaning | static on the key-0x2f / 0x30 consumers; a 0x46 payload byte-4 sweep with the store fix of item 1 | §53–§55 |
| 4 | **The field names**: the UI wrappers' callers by screen (status `0x1022f042`, shooting `0x1024886e` / `0x1028081c` / `0x103591c6`, menu `0x1027b882`, playback `0x1034984a`) — read what each displays for its field (icon ids, settings mirrored) | the switch map from the main CPU's side | per screen, the icon-id tables the callers index | §55 |
| 5 | **The histogram page** (carried, M68 #5): read `_m68h2`'s result when it lands; if still unfinished, derive the sample loop's bounds (`0x105b396a`, the image-info object) and look for a hardware histogram unit the model lacks (the image unit 0x40030000's statistics registers? the resize units' coefficient block?) | the last display mode without a picture | static on the loop bounds; a unit-register sweep during the computation | §50, §55 |
| 6 | **The warning icon's draw path** (carried, M68 #6) | completeness | static on the dirty-byte consumer | §49–§50 |
| 7 | **Playback navigation and deletion with the full model** (carried, M68 #7) | the playback session end to end | key / dial scripts with `P3NTAX_M62_RESIZE=1` | §39–§50 |
| 8 | **Block B's enable path and the Video Out setting id** (carried, M68 #8) | the external display | static on the settings bridge's jump table | §50 |
| 9 | **The JPEG encoder 0x40150000** (carried, M68 #9) | the write side of the image pipeline | static first | §49 |
| 10 | **Which package is the sub-CPU** (carried, M68 #10) | the board map | the PCB atlas; no ROM step left | §51, pcb-atlas |
| 11 | The service engine's actions through the direct handler call — carried unchanged; not pursued | — | — | §39–§55 |
| 12 | Carried over: flash geometry; settings mapper's third id range; font-job selector; city editor's redraw timer; key 0x22; status-screen exposure values; switch codes 0x08 and 0x0c..0x20 in playback; the zoom job on the hardware (no offline oracle) | — | — | §25–§55 |
