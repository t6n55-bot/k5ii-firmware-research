# K5II — Ranked research backlog after M56

Re-evaluated after M56 (`K5II_M56_REPORT.md`): the dials and the playback button are usable inputs; the real footage is on the virtual
card; the second FR image runs to its main loop in the emulator.

| rank | item | why | first step | evidence to date |
|---|---|---|---|---|
| 1 | **Playback with the footage**: the playback button (0x0a) with `test_footage` — which files the firmware opens (EXIF, thumbnails), which screens it draws (file info pages via INFO-class keys 0x16/0x19?), where the image decode stalls (hardware decoders are completion-only models) | the user's own shots as end-to-end test data; the metadata screens | the stills park on flags 62 bit 1 (task 45) and 71 bit 9 (task 50) after reading the JPEG's / PEF's head (`_m56f4/f5`); find the producers of those flags (image unit completion), model the completion with the buffer untouched, then watch the metadata pages; the AVI keeps task 20 computing (`_m56f6`, 260 M, left running) | §43 |
| 2 | **The page dial's step size**: one click per 10 s, then two clicks 0.5 s apart — acceleration or reference? then the dials in the numeric editors that exist in the model (none with exposure values yet) | the law of the second dial | two short runs with `P3NTAX_DIAL_SCRIPT` | §43 |
| 3 | **The second FR image to its main loop**: a timer model for I/O `0x190` (bit 7 ticks), the FR60 vector map for the 100 real handlers (serial RX?), and the search for the 16-byte frame engine beyond the SPI block (`0x60–0x66` is the other serial unit) | the CPUCOM partner question | extend `r2_smoke3.py`; map `0x60–0x66`'s users | §41–§43 |
| 4 | **The service engine's actions**: a host step that calls the service command handler directly inside the kernel pipeline (M19's path) with `[USR_DAT_CLEAR]` / `[CPU_ADJ_DAT_READ]` and the ops hook — persistence-writing tokens, observe-only in the private overlay; **needs the user's explicit go-ahead** | decodes `0x105ec486`'s bits and the factory-reset slot | port `p3ntax_script.py`'s call into `p3ntax_m53` | §39–§43 |
| 5 | Carried over: the flash geometry; the settings mapper's third id range; A0's present handler; the first card write; the font-job selector; the city editor's redraw timer; the Format path's card activity; key 0x22's meaning | — | — | §25–§43 |
