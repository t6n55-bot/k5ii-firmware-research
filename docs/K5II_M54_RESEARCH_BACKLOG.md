# K5II — Ranked research backlog after M53

Re-evaluated after M53 (`K5II_M53_REPORT.md`): the e-dial input is not reachable through any report the sub-CPU model can post; the
decoded FM3 image is only one of (at least) two link partners; the 72 settings items are adjustment/service data.

| rank | item | why | first step | evidence to date |
|---|---|---|---|---|
| 1 | **The second link partner**: disassemble the update file's second region `0xa00000..0xa80000` (FR code linked near `0x00080000`, header "OIOSMUO … PENTAX K-5II"): find its reset vector, its serial/CSIO driver and a command dispatcher handling 0x70 / 0x45 / 0x50 and building the 91-byte 0x46 and 77-byte 0x4a reports; if absent, the partner is the MB95F (firmware not in the file) | the dial/lever source and the real 0x45/0x50/0x70 contents in one place | `fr_subset` sweep of the region for `ldi:32` constants and call targets; entropy and string map; compare with the main's CPUCOM assembler `0x106698b0` frame format | §40 |
| 2 | **The dial nibbles' tables**: the builder's second half reads ROM tables `0x1077c068/70/88`, `0x1077bf58` — identify their index registers statically (which block bytes), then post 0x46 reports varying switch bytes 8–12 with the Rec menu open | the last 0x46-only hypothesis | static read of `0x104b7f40..0x104b8300` around the table loads; one run | §40, M51 §38 |
| 3 | **The store-operations mask** (`0x105ec486`, object +0x9c): decode the bit positions from the callers (`0x105e6226`, power manager `0x105d1e96`) and find which menu action sets them (Reset / factory reset in the Set-up menu) | completes the settings picture (factory reset path = slot +0x30 → `0x10008a80`) | key path to Set-up → Reset, with the ops hook | §39–§40 |
| 4 | Carried over: the flash geometry and the enable/disable primitives; the playback side; the settings mapper's third id range; A0's present handler; the first card write; the font-job selector; the city editor's redraw timer | — | — | §25–§40 |
