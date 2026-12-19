# K5II — Ranked research backlog after M44

Re-evaluated after M44 (`K5II_M44_REPORT.md`): the playback menu is handed back because its mode class answers "finished"
with a constant right after the present, and the hand-back restarts the consumer session.

| rank | item | why | first step | evidence to date |
|---|---|---|---|---|
| 1 | **The event that reaches the finished-check** (`0x102b01b6`: event bits of the manager's flag 91 and dm+0x3ac == 0) after a present — who posts it (the display server's completion? the switch-report path? the presented step `0x102b1f40`?) and whether the camera would post it for a session-owned menu | the only place where the camera's behaviour can differ from ours on this path | write-watch dm+0x3ac; log `set_flg(91, …)` with the pattern and the poster around the present | §30 |
| 2 | **The mode object's +0x94 word** (`0x1021c0fa`) and the mode class vtables `0x1070aff8 … 0x1070c70c`: which mode id each class serves, which answers "finished" conditionally, and the layout of the object whose first word is `0x1070b30c` | names the classes and settles the layout question | dump the mode objects' first 0x100 bytes at the exit path; map vtables to mode ids through the set-mode table | §30 |
| 3 | **The consumer session's screen object** (A0+0x64) and its key dispatch (`0x10348cb0`): the per-key handlers of the playback screen and of a menu screen, if one exists | the pad's meaning per screen | hook the vtable call in `0x10348cb0` with the key record | §30 |
| 4 | A shooting-state consumer session; the Rec Mode menu's screens 1 / 4 / 6 | the Rec menu's owner | the state at dm+0x374 (`0x104fb72a` / `0x104fb73c`) | §30 |
| 5 | Carried over: A0's present handler, the first card write, the remaining key codes, the font-job selector, display-controller semantics | — | — | §25–§29 |

Recommended **M45**: items 1–2.
