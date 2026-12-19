# K5II — Ranked research backlog after M69

Re-evaluated after M69 (`K5II_M69_REPORT.md`): the UI field table decodes the sub-CPU's status report 0x42 (not 0x46) and the dial path the switch image 0x41 — the two readings never meet; the UI event id space is one enumeration (physical keys 0x00–0x29, virtual
position-switch and dial ids 0x2a–0x36) with its listeners counted; payload byte 4 is read as a lens-side code by the sub-CPU and
classified into record bytes 12 / 13 by the main CPU.  Items 4–5 of the M69 backlog are carried (the histogram run `_m68h2` finished after M69: 1.64 G instructions, task 50 alone 1.58 G, no histogram page — the loop does not terminate on the model's planes).

| rank | item | why | first step | evidence to date |
|---|---|---|---|---|
| 1 | **Message 0x42 — the sub-CPU's status report**: its state code byte 0 (values 0..0x11 set by `0xde27c..0xde352`), the lens / sensor bytes (`0x34a12`, `0x34a40..4c`, `0x3450b..0x34512`, `0x340dc`) and the 0x43 report (25 B, the three shared wrappers) — what each byte means from the main CPU's 57 reading functions (fields 0x18–0x24, 0x2f–0x3d) | the status half of the two-processor protocol, newly separated from the switch half | script 0x42 bytes one at a time with the status screen open; static on the 0x42 wrappers' callers | §56 |
| 2 | **The controller's mode set-up on key 0x2f** (`0x105e6194` / `0x105e6226` → `0x105e5b92(1 / 2)` …): what the byte-12 classes 4 / 8 / other select — the exposure-mode / lens-class decision the 38 listeners of virtual id 0x32 react to | the meaning of the most-listened switch | static on `0x105e5b92` and the handlers' tables; a byte-4 sweep with the controller's mode object watched | §56 |
| 3 | **The sub-CPU's lens tables** (`0xf1b4c` 54 cases → rows of `0xf3314`; `0xf1c20` 66 cases → `0xf3294`) and the sum at `0x3f014`: which lens codes exist and what the parameter rows hold (focal length / aperture tables?) | the lens side of the sub-CPU | static: dump the rows; correlate with the K-mount lens codes | §56 |
| 4 | **The field names by screen** (carried, M69 #4) | the switch map from the main CPU's side | per screen, the icon-id tables the callers index | §55 |
| 5 | **The histogram page** (carried, M69 #5; `_m68h2` 1.6 G run finished: no page, task 50 computed 1.58 G instructions over 79 s of camera time) | the last display mode without a picture; a longer run is pointless, the loop's input must differ on the camera | derive the loop bounds of `0x105b396a` from the image-info object (planes, stride, sample count); look for a reduced plane or a hardware histogram / sample unit | §50, §55 |
| 6 | **The warning icon's draw path** (carried) | completeness | static on the dirty-byte consumer | §49–§50 |
| 7 | **Playback navigation and deletion with the full model** (carried) | the playback session end to end | key / dial scripts with `P3NTAX_M62_RESIZE=1` | §39–§50 |
| 8 | **Block B's enable path and the Video Out setting id** (carried) | the external display | static on the settings bridge's jump table | §50 |
| 9 | **The JPEG encoder 0x40150000** (carried) | the write side of the image pipeline | static first | §49 |
| 10 | **Which package is the sub-CPU** (carried) | the board map | the PCB atlas; no ROM step left | §51, pcb-atlas |
| 11 | The service engine's actions through the direct handler call — carried unchanged; not pursued | — | — | §39–§56 |
| 12 | Carried over: flash geometry; settings mapper's third id range; font-job selector; city editor's redraw timer; key 0x22; status-screen exposure values; switch codes 0x08 and 0x0c..0x20 in playback; the zoom job on the hardware (no offline oracle) | — | — | §25–§56 |
