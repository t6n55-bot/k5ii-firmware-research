# K5II — Ranked research backlog after M26

Scoring as before. After M26 the controller completes its power-on, issues its own go commands and answers key events
with transition requests; the screen is still the version splash and the firmware's console says the UI is used before
"UI start-up".

| rank | item | why | first step | evidence to date |
|---|---|---|---|---|
| 1 | **UI start-up** — what ends the version splash and starts the consumer UI (the transition(s) after `[3, 0x50000]`; the UI-owner manager `0x10598210` and its "before UI start-up" condition `obj+0x21/+0x3c`) | the normal screen; keys would change it | trace the controller's command mailbox 39 after the first transition; find who posts the next command (timer? sub-CPU report `0xd0004`? the `0x4a` message contents?) | `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §8 |
| 2 | **Why the version screen** (item 2 of M26, still open): the session opened in mode 0; relate it to the UI-owner state and to the sub-CPU report contents (zeros) | tells which screen the camera would show | compare the screen manager's open-routine selection with the information block and the `0x4a` report | frame `m25_frame_poweron.png` |
| 3 | The sub-CPU's real report contents (`0x4a` 77 bytes: dial/switch/power states?) and the id `0xd0004` source (module 0xd, `0x106f4xxx`) | removes two RECONSTRUCTED gaps in the handshake | decode the store's index-9 handler and its listeners | §4 |
| 4 | Retire the remaining host go signals and the M23 host-posted key record (the real path exists now) | fewer host steps | let the controller's go commands cover the two activation tasks; drop the M23 injection phase | `host_steps` |
| 5 | Consumer-menu controller by runtime evidence (M9.x) | after #1 | intercept key-method virtual calls on the firmware's own screens | `K5II_CONSUMER_MENU_INVESTIGATION.md` |
| 6 | Service-script path under the kernel; device-init task 44; cyclics | unchanged | | |

Recommended **M27**: items 1–2 — "UI start-up": find and drive the transition that ends the splash so a key from the
sub-CPU model changes the firmware's own screen.
