# K5II — Ranked research backlog after M65

Re-evaluated after M65 (`K5II_M65_REPORT.md`): the dial law is settled (signed count / sign), the sub-CPU's switch image is received over
its serial channel 3, and the resize unit's +0x2c/+0x2e are address nibbles.  Items 4–8 of the M65 backlog are carried as they were.

| rank | item | why | first step | evidence to date |
|---|---|---|---|---|
| 1 | **The zoom job's real geometry**: the descriptor asks for a 10240 × 3040 luma strip (row 2320 of a 10240 × 7680 canvas) with ratios 0x7b / 0x111, the +0x18 register takes 13 bits (2048) and the rows do not make a 3:2 picture — what does the unit draw (a wider +0x18 through another register? a per-row expansion the model does not know?) | the zoom / navigation views' pixels; the M62 model renders them wrongly | static on the remaining descriptor fields (+0x3c = 0xfff, +0x4c = 0x200, +0x62..+0x68 mode bits) and the K10D converter driver (not yet located in the C tree); no hardware oracle | §49–§52 |
| 2 | **The menu's dial consumer** — no KeyEvent slot call carries the dial ids at the flip time (slots 5 / 1 are asked 2.4 s later by tasks 48 / 2), so the menu reads the record's bytes 9 / 10 another way — the code that adds the signed byte to the page index and steps the group by its sign | the law's code, not only its behaviour | a read watch on the key-record copies (0xc0455000.., the forwarded record) in the 150 ms after a scripted dial report; then static on the hit | §52 |
| 3 | **The device behind the sub-CPU's channel 3**: its command set (0x31–0x3b, 0x60/0x61, 0x64, 0x70, 0x90–0x9b, 0xc0–0xce), the bulk formats (13 / 14 / 32 bytes), the status halfword 0x3451e, which chip it is (MB95F? FM3?) and whether its firmware exists anywhere | the physical switch → bit map | static on KB536C's other channel-3 users and the chip-select pattern of 0xa0e0a; the PCB atlas | §51–§52, pcb-atlas |
| 4 | **Image byte 12 vs chunk-0 payload 12**: the mode dial (id 0x2f) reads byte 12 low nibble, the plain chunk 0 puts a constant 0 there — the main CPU's assembly of the 17-byte image from the 91-byte 0x46 report | the image's true layout | static on the 0x46 RX consumer (M52's "byte0 = 0 + fields 17–24") | §51–§52 |
| 5 | **The histogram page** (carried, M65 #4) | the last display mode without a picture | a run on the preview-size planes | §50 |
| 6 | **The warning icon's draw path** (carried, M65 #5) | completeness | static on the dirty-byte consumer | §49–§50 |
| 7 | **Playback navigation and deletion with the full model** (carried, M65 #6) | the playback session end to end | key / dial scripts with `P3NTAX_M62_RESIZE=1` | §39–§50 |
| 8 | **Block B's enable path and the Video Out setting id** (carried, M65 #7) | the external display | static on the settings bridge's jump table | §50 |
| 9 | **The JPEG encoder 0x40150000** (carried, M65 #8) | the write side of the image pipeline | static first | §49 |
| 10 | **Which package is the sub-CPU** (carried, M65 #9) | the board map | the PCB atlas; no ROM step left | §51, pcb-atlas |
| 11 | The service engine's actions through the direct handler call — carried unchanged; not pursued | — | — | §39–§52 |
| 12 | Carried over: flash geometry; settings mapper's third id range; font-job selector; city editor's redraw timer; key 0x22; status-screen exposure values; switch codes 0x08 and 0x0c..0x20 in playback | — | — | §25–§52 |
