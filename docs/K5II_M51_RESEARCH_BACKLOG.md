# K5II — Ranked research backlog after M50

Re-evaluated after M50 (`K5II_M50_REPORT.md`): the power manager's sub-CPU round trip (command 0x45 → message 0x45) was the door behind
the menu's return and the power-off; with it modelled the status screen returns, the menu reopens, and the power-off sequence runs to the
sub-CPU power-cut handshake.

| rank | item | why | first step | evidence to date |
|---|---|---|---|---|
| 1 | **The power-cut handshake**: command 0x70, sent repeatedly after the controller's power-off transition; its expected reply (the completion's code table, as for 0x45) and what the firmware does between the header seal of the settings master and the cut — the card slot 0x28 call (a write or flush? its buffer `0x8023e34c`) and any storage write | the persistence of a changed setting, and a complete emulated power cycle (then a power-on that reads the saved settings back) | the link command function that sends 0x70 (its completion's ROM table), implement slot 0x28 in the virtual card as an observer (log the buffer, answer success), the header words' meaning (checksum over the block?) | §37 |
| 2 | **The 0x46 report's dial fields**: which block offsets carry the e-dial counts (consumed per record), bytes 0–2 (levers / mode dial), how the builder turns them into record bytes 11–16 (tables `0x1077c000` / `0x1077dc00`); then the numeric editors driven by the dial | the inputs the pad cannot give | one-byte sweeps of block offsets outside 1–24 with the menu open; the builder's table reads | §36, §37 |
| 3 | **The power-on LCD-off and the other 0x45 round trips**: the sub-CPU's real reply contents for 0x45 / 0x50 (status words the firmware stores), and whether other command functions (52 in the link driver) hang the same way elsewhere (M24's "waits forever for a reply") | fidelity of every synchronous sub-CPU exchange | the completion tables of the 52 command functions; a census of pending synchronous requests at the end of a run | §37, M24–M26 |
| 4 | **The playback side**: the playback button (lever pins GPIO 0x5a3 / which key) and the playback menu from the firmware's own path | the session without host steps | keys 0x2c..0x2e; the controller's class-2 builder | §26, §32 |
| 5 | Carried over: the settings mapper's third id range, A0's present handler, the first card write, the remaining key codes, the font-job selector, display-controller semantics, the city editor's redraw timer | — | — | §25–§37 |
