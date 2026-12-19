# K5II — Ranked research backlog after M62

Re-evaluated after M62 (`K5II_M62_REPORT.md`): the playback picture now reaches the panel under the models (decoder → resize unit → 2D
compose → display controller); what remains on the display side is fidelity (filter semantics, the second output) and the parts of the
UI that key presses open.

| rank | item | why | first step | evidence to date |
|---|---|---|---|---|
| 1 | **The information pages and the INFO key**: which switch code cycles the playback display mode (`0x102de020` acts on key records with code 6 — a UI key id, not a switch code), the histogram page (mode 1, `0x102de542`) and the no-info page (mode 3); the owner mark on a tampered file (set fileinfo+0x108 = 2 by a modified owner string in a copy of the footage — the digest fails, the triangle shows) | closes the digest story on the screen with a negative case | the mode preset `P3NTAX_PLAY_INFO_MODE` for modes 1 and 3; a footage copy with one owner byte changed | §46–§49 |
| 2 | **Resize-unit fidelity**: the filter phase / coefficient registers (+0x10/+0x12, +0x50.., +0x70..), the per-channel mode fields of +0x04/+0x06, op codes other than 0x410 / 0 (table `0x1078df90`: 0x200, 0x630, 0x820.., 0x1041.., 0x1273..) — which jobs use them (zoom, index screens, thumbnails) | correctness of what the panel shows; the zoom / index paths | static on the descriptor builders that call `0x1052594e`; a PLAY + zoom / index run with the register snapshots | §49 |
| 3 | **Block B**: the second output (576×432 at (32, 24), OSD pitch 720) — the video-out / HDMI path, its timing registers 0x40040906.. and when the firmware enables it | the external display | static on the 0x4004090x writers; the display-on sequence | §49 |
| 4 | **Playback navigation with the picture**: RIGHT / LEFT to the next file (the chain restarts: header job → decode → resize), DELETE's confirmation, the zoom key — all with the full model (`P3NTAX_M62_RESIZE=1`) | the playback session end to end | key scripts after 46 s with the M62 model; watch the file reads and the chain | §39–§49 |
| 5 | **The JPEG encoder 0x40150000** (group bit 10): the capture-side job (`0x10521ece`, quantisation tables, quality factor `0x10522418`) — only reachable through a capture / resave path (Digital Filter save, RAW development) | the write side of the image pipeline | static first (descriptor and tables); a RAW-development run later | §49 |
| 6 | **The dial consumer** `0x105e7536` and the dial law statically; **the 0x45 reply payload** (carried from M62) | model fidelity | static | §44–§49 |
| 7 | Which chip runs the second FR image; the TX 0x46/0x48 payload layout (carried) | the image's role | static | §43–§49 |
| 8 | The service engine's actions through the direct handler call — carried unchanged; not pursued | — | — | §39–§49 |
| 9 | Carried over: flash geometry; settings mapper's third id range; font-job selector; city editor's redraw timer; key 0x22; status-screen exposure values; emulator speed (the LITE switches cut the post-decode slowdown; the remaining cost is the kernel idle rounds — 20 000 instructions per 1 ms when a periodic report is overdue) | — | — | §25–§49 |
