# K5II — M44: the session restarts on the hand-back; the menu mode declares itself finished right after its present

PENTAX K-5 II v1.04, main image sha256 `c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c`. Offline only.
Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. 2026-11-13. Items 1–2 of `K5II_M44_RESEARCH_BACKLOG.md`.
Investigation notes: `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §30.  Tool: `interfaces-branch/tools/p3ntax_m44.py` (an ordered
trace of the functions one task enters inside an instruction window, on top of `p3ntax_m43.py`).

## 1. Result in one paragraph

> **Correction (M47 pass, 2026-11-14; `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §33–§34):** the session restart studied here followed a hand-back that the model triggered (alarm 23 under the idle fast-forward, M45); the A0 init path and the constant "finished" answer stand.

**Item 1 corrects M43**: the three "state decisions" were a pool-block header read (`0x1059e238` returns the block's first
word minus 15), a size rounding (`0x1059e22a`) and a string length (`0x106ee528` is `strlen`), not session states.  What the
session's worker does on the hand-back is simpler and more radical: **it restarts**.  The ordered trace of task 64 after the
hand-back begins with the session's A0 **initialiser** (`0x10348952`: clears its +0x61/+0x62 bytes and its flag), runs the
main loop entry `0x10348974`, builds the base screen (`0x10348b62`: screen surface `0x102d2306`, buffer clears
`0x102e672e/676a/67a0` → `0x106ed846`, state bytes +0xd9/+0xda/+0x60/+0x6c), starts the playback controller `0x1050054e` /
`0x10500b34`, scans the card (`0x104962cc … 0x104984fa`) and draws "No image".  The hand-back value 0x20000 becomes a
type-0 transition `[0, 0x20000]` that re-enters the session from scratch; whatever menu state existed in its screen object
(+0x64) is gone.  The MENU path itself is short: A0's loop entry → `0x10348cb0` (dispatch to the current screen object at
+0x64) → `0x10348e90` → `0x103488ce` → `exit_signal(dm, 0x30012)` (`0x101f37f4`) → the controller's listener and the
transition request — the session asks the manager for the playback menu with the manager's own exit mechanism and
registers nothing that would survive a restart.  **Item 2**: the manager's side after the present is now traced
instruction-ordered (task 58): apply (`0x104a92d0` → `0x1069cd32`) → the "presented" step `0x102b1f40` (calls the mode
object's slot +0xb8 and `0x101f4b78`) → the mode-entry step `0x102b0568` (owner latch cleared, +0x9c set) → the
finished-check `0x102b1e4c`, which asks the current mode object "active?" (slot +0xb0 → `0x1022ffd6`: constant 1) and
"finished?" (slot +0xe8 → `0x1021c102`: **constant 1**) → the exit path `0x102b1572` → the getter → `exit_signal(dm,
0x20000)` → the controller.  The playback-menu mode class (vtable `0x1070c70c` by the method references; the object's
first word read at the exit path is `0x1070b30c`, a layout question left UNKNOWN) answers "finished" unconditionally, so the
manager hands the menu back the moment it is up; a mode that stays would have to answer 0 there, and nothing in this
firmware path consults the session for that answer.  The owner flag is set by a mode table: 0x30012..0x3001c
(`0x1071a934..`), with 0x30011 (the Rec Mode menu) classified separately into screens 1/4/6 by the camera state.  Tests
R40a/R40b/R40c; suite 86/86.

## 2. What was established

| item | label | fact |
|---|---|---|
| the accessors | STATIC | `0x1059e238(rec) = *(rec) − 15`, `0x1059e22a(rec) = (*(rec+4) + 15) & ~15` (pool block header/size), `0x1059e3f4` indexes a 7 × 0x37c table by a flag at +5, `0x106ee528` = `strlen` — the M43 "decisions" are pool and string helpers |
| session on hand-back | EXECUTED (`_m44a`) | task 64's ordered entries: `0x10348952` (A0 init) → `0x101f434a/0x101f435c` (flag) → `0x10348974` → `0x101f5d20` → `0x10348b62` → `0x102d2306` → display server surfaces (`0x104ac1b4`, `0x104ac19a`) → `0x102d242e` … `0x102e672e/676a/67a0` → `0x106ed846` ×3 → `0x102d2588/2594` → A0 message checks ×4 → `0x1034879e` → `0x1050054e` → `0x10500b34` → `0x10514e06` → `0x10512c02` → `0x102d259e` → `0x105aca44` → `0x104d0814` → file manager scan `0x104963de … 0x104984fa` → `0x106ed860` fills → draw |
| the MENU path | EXECUTED (`_m44b`) | `0x10348e20/e84` (loop) → `0x10348cb0` → `0x102d00d4` → `0x102d4276` → `0x10348e90` → `0x103488ce` → `0x101f37f4` → `0x105e5504` → `0x105e66fa` … `0x105e8616` → `0x105e5e48` (request) → `0x10348c6e` → `0x102d20c8/01fe/0310` → `0x103486ca` → UI-stack list ops → `0x10598140/0x1059815e` → wait |
| A0 fields | STATIC | +0x61/+0x62/+0x63 request bytes (+0x62 → `exit_signal(dm, *0x1071a920)`), +0x64 current screen object (dispatch target of `0x10348cb0`), +0x68/+0x6c/+0x70 controller handles, +0xd9/+0xda state bytes |
| manager after present | EXECUTED (`_m44e`) | task 58: `0x10595862` → `0x104a92d0` → `0x1069cd32` (apply) → `0x1069edae` → `0x1022ffe0` → `0x10594dea` → `0x102b2e24/2e18` (mode compares) → `0x1021c0fa` → `0x101f4b78` → `0x10533188` → `0x101f4e18` → `0x102b0568` (mode entry) … `0x102afd5c` (loop) → `0x102b1f40` → `0x1021c0fa` → `0x102b0568` … → `0x102b1e4c` → `0x1022ffd6` → `0x1021c102` → `0x102b1572` → `0x102b1f84` → `0x102b22d4` → `0x104a8b14` → `0x104a97c8` → `0x101f4e18` → … → `0x101f37f4` → `0x105e5504` → `0x105e84b8` (class-2 builder) → `0x105e5e48` |
| finished-check | STATIC | `0x102b1e4c`: `mode = dm+0x9c; if mode->slot(+0xb0)() && mode->slot(+0xe8)() == 1 → manager->slot(+0x110)(0x18)` (the exit path); called from the manager's event handler at `0x102b01b6` when dm+0x3ac == 0 |
| the mode's answers | STATIC | `0x1022ffd6`: `ret 1` (slot +0xb0 of vtables `0x1070aff8`, `0x1070b5d8`, `0x1070b9cc`, `0x1070bec4`, `0x1070c0cc`, `0x1070c2e4`, `0x1070c4ec`, `0x1070c70c` — the mode classes); `0x1021c102`: `ret 1` (slot +0xe8 of `0x1070c70c`); `0x1021c0fa`: returns the object's +0x94 word |
| owner-flag modes | STATIC + EXECUTED | set-mode `0x102a9efc`: 0x30011 → screen 1 / 4 / 6 by the state at dm+0x374 (`0x102b1bf2`, `0x104fb72a`, `0x104fb73c`), no owner flag; 0x30012..0x3001c (`0x1071a934..`) → owner flag := 1 (`0x102aa15e`, `0x102aa16e`, …) |
| mode object at the exit | EXECUTED | dm+0x9c = `0xc0459910`, first word `0x1070b30c` (layout vs the 8-byte-entry classes above UNKNOWN) |

## 3. What this means

The menu is handed back not because of a key, a record or a session state, but because the playback-menu mode class
answers "finished" with a constant, and the hand-back re-enters the session from its initialiser.  In the camera the same
code runs; the difference must be upstream of this check — the event that reaches `0x102b01b6` (its condition dm+0x3ac ==
0 and the event bits of the manager's flag 91) or the mode object that is current at that moment.  Reading what posts that
event after a present, and whether a client of the menu (the session's screen object) is supposed to replace the constant
answer through the +0x94 word read by `0x1021c0fa`, is M45.  `K5II_M45_RESEARCH_BACKLOG.md`.

## 4. Runs

`_m44a` (task 64 after the hand-back), `_m44b` (task 64 at MENU), `_m44c/d` (window misses), `_m44e` (task 58 before the
exit), `_m44f` (mode object at the exit); 6 min each; no model change; suite 86/86 (R40a/b/c new).
