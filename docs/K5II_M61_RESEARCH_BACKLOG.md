# K5II — Ranked research backlog after M60

| rank | item | why | first step | evidence to date |
|---|---|---|---|---|
| 1 | **The image unit's "picture ready" event and input path**: which event yields result codes 0/1/2 at `0x104cbc80` (the bit-13 branch 0xe00002/12? the second status pair +0x402/+0x602? the DMA engine 0x40060000 completing an output transfer?); where the JPEG bytes streamed to RAM are handed to the unit (the descriptor's address words are zero; +0xf28 = ROM blob 0x10132450) | the picture | map the driver family `0x10520542..0x10520d10` branch by branch (events, obj+0x34 modes); watch the DMA engine's programming in the same run; try the bit-13 completion variant | §44–§47 |
| 2 | **The verification result's consumer**: the fields of the result struct (+0, +4) after `0x1064657a` and the readers in `0x105729b2`/`0x10573918`/`0x10574914`/`0x1061fdca` | closes the digest story | watch the struct after the loop; the DNG/PEF path | §46–§47 |
| 3 | **The 0x45 reply's content**: the MENU exchange's reply rewrites the switch image through `0x106858c4`; find the message layout the handler expects (length 26) and give the model a neutral payload, then redo the close/reopen dial scripts | the dial reference across menu opens | static on `0x106858c4` and the 0x45 message consumer | §45–§47 |
| 4 | Which chip runs the second FR image; the TX 0x46/0x48 payload layout (carried) | the image's role | static | §43–§47 |
| 5 | The service engine's actions through the direct handler call — carried unchanged; not pursued | — | — | §39–§47 |
| 6 | Carried over: flash geometry; settings mapper's third id range; font-job selector; city editor's redraw timer; key 0x22; status-screen exposure values | — | — | §25–§47 |
