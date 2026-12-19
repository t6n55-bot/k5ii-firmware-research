# K5II — Ranked research backlog after M58

Re-evaluated after M58 (`K5II_M58_REPORT.md`): items 3 and 4 of the M58 list were worked; the dial reference stays open because of a model artefact; the second image's protocol role is now INFERRED.

| rank | item | why | first step | evidence to date |
|---|---|---|---|---|
| 1 | **The image unit 0x40030000 data model** (carried from M58 #1): what the 45 starts program, what it writes, the "cannot be displayed" decision point | the picture and the metadata pages | register snapshot at each start (extend `P3NTAX_UNIT_POLL`), map the accessors `0x1068f95c`/`0x1068fe60`/`0x1068fe9a`/`0x1068fec8`/`0x1068ff40`/`0x10690550..0x10690872` | §44 |
| 2 | **The hash's purpose** (carried from M58 #2): the consumers of the five digest words after `0x1051df20` | authenticity logic; whether SHA-1 is right | RAM write-watch on the request object +0x18..+0x28 after `0x106c0f3a` | §44 |
| 3 | **Sub-CPU model: a queued reply must not block edge reports**, then repeat the dial runs d2–d4 | the dial reference law (M58 §1 left it UNKNOWN) | `p3ntax_hwmodels.SubCpuModel.periodic`: post the edge image even with a non-empty outbox (or queue it behind the reply); rerun `_m58d2..d4` | §45 |
| 4 | **Which chip runs the second FR image**: reconcile the three images of the update file (main FR, this FR partner, the Cortex-M image of M52) with the board atlas (FM3 + MB95F); decode the TX 0x46/0x48 payload layout against the main firmware's switch image | the image's role | static: the 0x46 handler `0xdaf92` + sub-code table `0xf63a4`, the RX 0x01 handler `0xd7d2c`; the Cortex-M image's link tables `0x14b94/0x14bd4` | §43–§45 |
| 5 | The service engine's actions through the direct handler call — carried unchanged; not pursued in M58 | decodes the store-ops bits | — | §39–§45 |
| 6 | Carried over: the flash geometry; the settings mapper's third id range; the font-job selector; the city editor's redraw timer; key 0x22; the status screen's exposure values | — | — | §25–§45 |
