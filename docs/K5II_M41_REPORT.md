# K5II — M41: the key record's road to the consumer session, and why the pad stops at its door

PENTAX K-5 II v1.04, main image sha256 `c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c`. Offline only.
Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. 2026-11-13. Items 1–2 of `K5II_M41_RESEARCH_BACKLOG.md`.
Investigation notes: `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §27.  Tool: `interfaces-branch/tools/p3ntax_m41.py` (per-task
function histograms inside an instruction window, on top of `p3ntax_m40.py`).

## 1. Result in one paragraph

> **Correction (M47 pass, 2026-11-14; `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §33–§34):** the hand-back studied here was triggered by alarm 23 expiring under the idle fast-forward (M45), not by the camera's key handling; the listener / UI-stack findings stand.

Every key record takes the same road (EXECUTED, runs `_m41a` MENU and `_m41b` DOWN): the input task 48 builds the record and
runs the controller's key handler, which posts it to **mailbox 1 — the display server, task 2**; the display server runs the
UI-stack key logic (`0x1059650e`, `0x10596d9c`, `0x10597108`, `0x10598426` with the listener iteration `0x10594bc6/0x10594bd6`
and the key-level getter `0x104b734a`) and **sets flag 109 bit 0 for the session's worker, task 64, in both cases**.  The
difference is what it leaves behind: for MENU a command sits in the session's queue (the list `0xc005e65c` walked by
`0x1059484e`), for DOWN nothing — so task 64 runs 251 instructions of flag wait and goes back to sleep, while on MENU it runs
10 000 instructions: `0x105ac15c` → the walk → `0x10597942` → `0x1059e23e` → `0x102d20f4` (which visits six controller objects
`0xc0012d94 … 0xc001402c`) → the controller transition `0x30012` (the playback menu).  There is no key table: `0x10598426`
compares no key codes; which keys produce a command is decided by the listener objects the session has registered, and in
its base state those accept MENU and nothing of the pad.  After the manager hands the playback menu back (M40), task 59's
transition consumer resets the manager's mode and task 64 does nothing for 400 k instructions, then redraws "No image" —
the session never enters a state that listens to the pad.  Item 2: tasks 66 and 67 (priorities 20/21, objects
`0xc04bf664` / `0xc04bffa8`, created by task 64 at 45.9 M, right before its first draw) are not the menu controllers: M35's
screen-session task is a different object (priority 14, created by task 59 with eleven siblings); 66/67 wait on mailboxes
40/41 that nothing posts in any run up to 118 M — INFERRED: on-demand workers of the playback session (image/file jobs)
that have no work on an empty card.  Tests R37a/R37b; suite 79/79.

## 2. What was established

| item | label | fact |
|---|---|---|
| record road | EXECUTED | task 48: `0x1048d0d6` (26 k), builder `0x104b7cee`, handler `0x105e562e`, `0x104b74ee` → `snd_mbx` 1 at 50.006 M; task 2 wakes, runs the UI-stack key logic (≈ 20–24 k instructions) → `set_flg 109, 1` at 50.040 M (MENU) / 56.039 M (DOWN) |
| task 64 on MENU | EXECUTED (`_m41a`, `_m40m`) | 10 004 instructions: `0x101f52fc` 1192, `0x105ac15c` 1040, `0x1059484e` 950, `0x10597942` 826, `0x1059e23e` 517, `0x106f0a60` 324, `0x10595906` 314, `0x102d20f4` 268 …, `0x105e5e48` 57 (transition request); `snd_mbx` 39 → task 61 → `[1, 0x30012]` |
| task 64 on DOWN | EXECUTED (`_m41b`, `_m40l`) | 251 instructions: `0x10348974` 57, `0x10348e20` 55, `0x10348cb0` 43, `wai_flg`/`clr_flg` — no handler |
| the deciding function | EXECUTED + STATIC | `0x10598426` (task 2): 1254 instructions for MENU, 418 for DOWN; no key-code immediates (only `cmp #0` and one `0xe8`); it iterates listener objects (`0x10594bc6/0x10594bd6`, vtables `0x10794ec4..0x10794fbc`) — the mapping is per listener, virtual |
| the walk | EXECUTED | `0x1059484e(list 0xc005e65c, item, flags)` is called by task 58 and task 64 alike (item = a queued object or 0) — a generic command queue of the UI stack |
| `0x102d20f4` | EXECUTED | MENU only: six calls of `0x105ac15c` on objects `0xc0012d94, 0xc001314c, 0xc0013504, 0xc00138bc, 0xc0013c74, 0xc001402c` (stride 0x3b8) with argument `0x80246374` — the session's controller set |
| hand-back | EXECUTED (`_m41c`) | after `0x20000`: task 58 78 k instructions (`0x106ed846` 14 k, `0x102b2ddc`, the walk), task 59 809 (`0x105e4f30` → `0x102aadf8`/`0x102afadc`: manager mode reset), task 61 1.8 k; task 64: nothing until the "No image" redraw at 54.3 M |
| tasks 66/67 | EXECUTED + INFERRED | created by task 64 (`create_task` at 45 921 829, priorities 20/21, objects `0xc04bf664`/`0xc04bffa8`, stacks 0x80247400/0x80249400), immediately `trcv_mbx` 40/41; no `snd_mbx` 40/41 in any run (to 118 M); M35's `screen_session_task` (66, pri 14, `0xc0473edc`, by task 59 with 67..73) is a different object |

## 3. What this means

The pad is not "unmapped"; it is unlistened.  The session installs key listeners per state, and its base state (playback,
empty card) listens to MENU and the shooting group only.  A session that listens to the pad is one that has entered a
menu or dialog state — which, after the manager's hand-back, ours never does.  The next question is the session's reaction
to the hand-back: what task 64 expects between 53.4 M and 54.3 M (it is idle) and which of the six controllers owns the
playback-menu state.  `K5II_M42_RESEARCH_BACKLOG.md`.

## 4. Runs

`_m41a` (MENU window 50.0–50.1 M, tasks 48/2/64/61/59), `_m41b` (DOWN window 56.0–56.1 M), `_m41c` (hand-back window
53.3–53.7 M, tasks 64/58/59/61/2); each ≈ 6 min.  No model change in M41 (instrumentation only); suite 79/79 (R37a/b new).
