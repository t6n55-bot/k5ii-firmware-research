# K5II — Ranked research backlog after M41

Re-evaluated after M41 (`K5II_M41_REPORT.md`): the pad is unlistened, not unmapped — the consumer session installs key
listeners per state, and its base state accepts MENU and the shooting group only.

| rank | item | why | first step | evidence to date |
|---|---|---|---|---|
| 1 | **The session's reaction to the hand-back**: what task 64 expects after the manager returns 0x20000 (it idles 400 k instructions, then redraws "No image"); which of the six controllers (`0xc0012d94 … 0xc001402c`) owns the playback-menu state and installs the pad listeners | the only way to a navigable menu | task-64 window 53.4–54.4 M with the flag/mailbox traffic; the six controllers' vtables (`0x105ac15c` is their common entry) and the listener registration they perform on MENU | §26, §27 |
| 2 | **The listener objects**: the list `0x10598426` iterates (vtables `0x10794ec4..0x10794fbc`), who registers them and for which keys | names the key → command mapping per state without guessing | hook the registration (the list insert used by the UI stack, `0x10594bc6` family) with the registering task and object | §27 |
| 3 | **A shooting-state consumer session** (class-2 values beyond 0x20008, or the controller's own power-on path to the session with a card) | the Rec Mode menu needs an owner | sweep 0x20009..0x20020; the controller's class-2 builder `0x105e84b8` | §26 |
| 4 | **Tasks 66/67's jobs**: their bodies (vtable of `0xc04bf664`/`0xc04bffa8`) and who would post mailboxes 40/41 (a card with images?) | settles their role | read the objects' vtables in a run; a card image with one JPEG in DCIM | §27 |
| 5 | A0's state handler `0x1034b290`; the first card write; the remaining key codes; the font-job selector; display-controller semantics | carried over | — | §25, §26 |

Recommended **M42**: items 1–2.
