# K5II — Ranked research backlog after M57

Re-evaluated after M57 (`K5II_M57_REPORT.md`): the playback screen renders; the remaining gap to a picture is the image unit's output.

| rank | item | why | first step | evidence to date |
|---|---|---|---|---|
| 1 | **The image unit 0x40030000 data model**: what the 45 starts program (source/destination/size registers in the block; the 2048-sector streaming reads of the JPEG and the 1 808-sector PEF block are its input), what it writes (decoded thumbnail/preview → a plane buffer or an intermediate buffer), and the "cannot be displayed" decision point | the picture and the metadata pages | dump the block's registers at each start (extend `P3NTAX_UNIT_POLL` with a snapshot like the hash unit's), map the accessors `0x1068f95c`/`0x1068fe60`/`0x1068fe9a`/`0x1068fec8`/`0x1068ff40`/`0x10690550..0x10690872`, find where the firmware tests the decode result before the message screen | §44 |
| 2 | **The hash's purpose**: where the five digest words go after `0x1051df20` (compare against a MakerNote field? a stored body hash?) and what differs when they match — the owner-name fields suggest the Copyright-information / "shot by this body" logic | authenticity logic of the camera; whether SHA-1 is right | follow `0x106c0f3a` after the request, watch the result words' consumers (RAM write-watch on the request object +0x18..+0x28) | §44 |
| 3 | **The page dial's reference**: one byte-10 step before the menu opens (reference at power-on vs. menu open); the 0x46 report's fields 17–24 as the refresh candidate | completes the dial law | two short runs | §44 |
| 4 | The second FR image beyond the header boundary: reconstruct the first 256 bytes? (not possible from the update file); instead map the channel-0xb sequencer's command table `0x34404` and its handshake (which chip answers) from the code alone | the image's role | static | §41–§44 |
| 5 | The service engine's actions (`[USR_DAT_CLEAR]` / `[CPU_ADJ_DAT_READ]` through the direct handler call) — **needs the user's explicit go-ahead** | decodes the store-ops bits | port `p3ntax_script.py`'s call | §39–§44 |
| 6 | Carried over: the flash geometry; the settings mapper's third id range; the font-job selector; the city editor's redraw timer; key 0x22; the status screen's exposure values (no lens/AE model) | — | — | §25–§44 |
