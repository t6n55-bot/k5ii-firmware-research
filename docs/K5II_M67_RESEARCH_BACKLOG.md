# K5II — Ranked research backlog after M66

Re-evaluated after M66 (`K5II_M66_REPORT.md`): the converter's descriptor is mapped field by field (no field explains the zoom strip),
the FM3 does not serve the sub-CPU's channel-3 command set (the MB95F698K is the inferred device), the record's bytes 12–16 are derived
and the mode-dial position is key id 0x32, and the menu's dial consumer is the mode-class key-record handler `0x102aeff8`.  Items 5–10 of the M66 backlog are carried as they were.

| rank | item | why | first step | evidence to date |
|---|---|---|---|---|
| 1 | **The page arithmetic inside `0x102aeff8`'s callees**: the handler (slot 13 / 7 of the mode-class vtables 0x10719a10 / 0x10719d78 / 0x1071a380 / 0x1071a6d8) is entered with the dial record 2 ms after the report; which callee adds the signed byte to the page index modulo 14 and which steps the group by sign | the law's code | a probe logging the targets of the handler's virtual calls at the flip time (`_m66c3` timing), then static on the hit | §52–§53 |
| 2 | **The zoom job on the hardware** — no offline oracle left: the descriptor carries only sizes, ratios, phases, pitches, addresses and the +0x54 nibble; a datasheet of this Milbeaut generation's resolution converter or a camera observation is needed | the zoom / navigation views' pixels | none offline; record the open question | §49–§53 |
| 3 | **The MB95F side of channel 3**: the protocol as seen from KB536C (commands 0x31–0x3b, 0x60–0x65, 0x6a/0x6d, 0x70–0x73, 0x78, 0x91/0x93, 0xc5/0xc7, 0xef; bulk 13 / 14 / 32-byte blocks; capability bits 0x34128 bit 8 / 0x34114 bit 4), the answer formats as KB536C consumes them (which bytes of the 8-byte 0x32 answer become report bytes 1–7; the 4-byte 0x3a answer's byte 3 = dial A) | the switch map's last readable hop | static on KB536C's consumers of 0x34100..0x3414f | §51–§53 |
| 4 | **The derived bytes 12–13 and the state objects at record + 0x10c / + 0x144**: what the ROM descriptor table 0x1077c068 derives (constant 0x0f / 0x08 in every run), which report fields build the two state objects (payload bytes 17–24, M52) and what their queries 0 / 1 / 5 / 0x38 / 0x39 return | the keys 0x2f–0x35 | static on the loop 0x104b7fb4 and the objects' classes | §53 |
| 5 | **The histogram page** (carried, M66 #5) | the last display mode without a picture | a run on the preview-size planes | §50 |
| 6 | **The warning icon's draw path** (carried, M66 #6) | completeness | static on the dirty-byte consumer | §49–§50 |
| 7 | **Playback navigation and deletion with the full model** (carried, M66 #7) | the playback session end to end | key / dial scripts with `P3NTAX_M62_RESIZE=1` | §39–§50 |
| 8 | **Block B's enable path and the Video Out setting id** (carried, M66 #8) | the external display | static on the settings bridge's jump table | §50 |
| 9 | **The JPEG encoder 0x40150000** (carried, M66 #9) | the write side of the image pipeline | static first | §49 |
| 10 | **Which package is the sub-CPU** (carried, M66 #10): the FR MCU with flash at 0x80000 — the PCB atlas's unmarked BGA? | the board map | the PCB atlas; no ROM step left | §51, pcb-atlas |
| 11 | The service engine's actions through the direct handler call — carried unchanged; not pursued | — | — | §39–§53 |
| 12 | Carried over: flash geometry; settings mapper's third id range; font-job selector; city editor's redraw timer; key 0x22; status-screen exposure values; switch codes 0x08 and 0x0c..0x20 in playback | — | — | §25–§53 |
