# K5II — Ranked research backlog after M64

Re-evaluated after M64 (`K5II_M64_REPORT.md`): the dial path is now a key id of the KeyEvent class, the 0x45 reply is a bare event, and
the second FR image is the sub-CPU's firmware (KB536C.BIN).  Items 1–6 of the M64 backlog (the resize unit's expanded output mode,
the histogram page, the warning icon's draw path, playback navigation, block B's enable, the JPEG encoder) are carried as they were.

| rank | item | why | first step | evidence to date |
|---|---|---|---|---|
| 1 | **The dial law's arithmetic**: the screen listeners that read key values 0x2a / 0x2b through KeyEvent slot 6 (`0x102a8978..0x102a9b6e`, `0x102b0568`, `0x102dedfc`, `0x1050125a`, `0x105376a2`, `0x1054bc7a`, `0x105ae1da`) — does a page step follow the sign of the byte's change or its magnitude; a dial script stepping by 2 and by −1 | the empirical law generalised | static on the listeners; `P3NTAX_DIAL_SCRIPT` with steps of 2 / −1 on the menu | §44–§51 |
| 2 | **The sub-CPU's switch image at the source**: the writers of `0x34108..0x3414a` in KB536C (port samplers, the quadrature decoders of `0x3411e` / `0x34144`, the bit fields `0x90522` reads) → which physical switch is which image bit; the status variant (`0x342d9` ≠ 0) | the switch map from the other end; the dial counters' real encoding | static on the second image (`disw.disr2`), the port map of M56 | §51 |
| 3 | **The resize unit's expanded output mode** (carried, M64 #1) — now with two outside readings of the same IP to cross-check: the K10D qemu-frn resolution-converter notes (0x40020000/0x400f0000, `Penth4x/qemu` branch `frn-publish`) and the Nikon Hacker `FrResolutionConverter` they cite (`K5II_RELATED_WORK_K10D_REPOS.md`) | the zoom / navigation views' pixels | static on the zoom descriptor builders; compare register fields with the K10D / Nikon models | §49–§50 |
| 4 | **The histogram page** (carried, M64 #2) | the last display mode without a picture | a run on the preview-size planes | §50 |
| 5 | **The warning icon's draw path** between the dirty byte and the compose (carried, M64 #3) — the result is executed, the path is not | completeness | static on the dirty-byte consumer | §49–§50 |
| 6 | **Playback navigation and deletion with the full model** (carried, M64 #4) | the playback session end to end | key / dial scripts with `P3NTAX_M62_RESIZE=1` | §39–§50 |
| 7 | **Block B's enable path and the Video Out setting id** (carried, M64 #5) | the external display | static on the settings bridge's jump table | §50 |
| 8 | **The JPEG encoder 0x40150000** (carried, M64 #6) | the write side of the image pipeline | static first | §49 |
| 9 | **Which package is the sub-CPU**: the FR MCU with flash at 0x80000 on the T101 board (the unmarked mid BGA? beside the FM3 and the MB95F) — a physical / photo question; the FM3's "pass-through" of 0x73/0x7d | the board map | the PCB atlas; no ROM step left | §51, pcb-atlas |
| 10 | The service engine's actions through the direct handler call — carried unchanged; not pursued | — | — | §39–§51 |
| 11 | Carried over: flash geometry; settings mapper's third id range; font-job selector; city editor's redraw timer; key 0x22; status-screen exposure values; switch codes 0x08 and 0x0c..0x20 in playback | — | — | §25–§51 |
