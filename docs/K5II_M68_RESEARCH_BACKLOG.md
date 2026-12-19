# K5II — Ranked research backlog after M67

Re-evaluated after M67 (`K5II_M67_REPORT.md`): the page arithmetic is read (ring stepper `0x10230824`, UI task, DM slot 67); the zoom job is closed as "no offline oracle"; the sub-CPU report is
decoded field by field (table `0x1077c078`) and the mode dial is key id 0x32.  Items 5–10 of the M67 backlog are carried as they were.

| rank | item | why | first step | evidence to date |
|---|---|---|---|---|
| 1 | **The KeyEvent → UI-event conversion**: where the dial byte's sign becomes the UI sub-code 0x2f / 0x30 (0x2d for the group dial) and its magnitude the event value, between the page object's queueing slot `0x10230028` / `0x10595466` and the UI stack's dispatch `0x1059482c` (the direction queries `0x1059670a`, slot 146 of `0x10794b90`, belong to it) | the last unread link of the dial chain | a probe on the UI-event constructor (the 0x0112xxxx codes) at the flip time; static on `0x10595466..0x10596110` | §52–§54 |
| 2 | **The report fields' meaning**: the 118 call sites of the field getter `0x10496462` name the fields by use (which id is the shutter, the lens contacts, the card door, the battery, the flash) — the switch map from the main CPU's side, replacing the physical map the MB95F withholds | the switch map | group the call sites by field id and read the surrounding code (the controller 0x105d6xxx–0x105e0xxx, the UI 0x104f4xxx–0x104fbxxx, the status screen 0x1054c3xx) | §54 |
| 3 | **Record byte 12's writer** (the enumeration 0, 1, 2, 3, 9, 0x0f read by `0x104b8488` through key 0x2f) and byte 13 (0x08) | the last two record bytes | a write watch on record + 12 / + 13 in a menu run | §53–§54 |
| 4 | **The field readers' dial nibbles**: what the main CPU's field ids 0x1f–0x23 (byte 9 nibbles, byte 10 bit fields) feed, with the sub-CPU's sign-magnitude encoding (`0x90522`) modelled in the switch image | the second reading of the dials | a dial script writing the sub-CPU encoding (bits 1–6 magnitude, bit 7 sign, bit 0 ×4) and a probe on the getter with ids 0x1f–0x23 | §51–§54 |
| 5 | **The histogram page** (carried, M67 #5) | the last display mode without a picture | a run on the preview-size planes | §50 |
| 6 | **The warning icon's draw path** (carried, M67 #6) | completeness | static on the dirty-byte consumer | §49–§50 |
| 7 | **Playback navigation and deletion with the full model** (carried, M67 #7) | the playback session end to end | key / dial scripts with `P3NTAX_M62_RESIZE=1` | §39–§50 |
| 8 | **Block B's enable path and the Video Out setting id** (carried, M67 #8) | the external display | static on the settings bridge's jump table | §50 |
| 9 | **The JPEG encoder 0x40150000** (carried, M67 #9) | the write side of the image pipeline | static first | §49 |
| 10 | **Which package is the sub-CPU** (carried, M67 #10) | the board map | the PCB atlas; no ROM step left | §51, pcb-atlas |
| 11 | The service engine's actions through the direct handler call — carried unchanged; not pursued | — | — | §39–§54 |
| 12 | Carried over: flash geometry; settings mapper's third id range; font-job selector; city editor's redraw timer; key 0x22; status-screen exposure values; switch codes 0x08 and 0x0c..0x20 in playback; the zoom job on the hardware (no offline oracle) | — | — | §25–§54 |
