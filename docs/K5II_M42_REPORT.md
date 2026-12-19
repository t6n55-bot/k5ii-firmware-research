# K5II — M42: the hand-back is the manager handling the forwarded MENU record; the key logic's "listeners" are UI-stack elements

PENTAX K-5 II v1.04, main image sha256 `c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c`. Offline only.
Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. 2026-11-13. Items 1–2 of `K5II_M42_RESEARCH_BACKLOG.md`.
Investigation notes: `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §28.  Tool: `interfaces-branch/tools/p3ntax_m42.py` (hooks on
every virtual call site of the UI-stack key logic `0x10598210..0x10598700`, on the controllers' entry `0x105ac15c` and on the
manager's push `0x102aeff8`, on top of `p3ntax_m41.py`).

## 1. Result in one paragraph

> **Correction (M47 pass, 2026-11-14; `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §33–§34):** the hand-back and the forwarded record studied here were triggered by alarm 23 expiring under the idle fast-forward (M45); the virtual-call map and the push site stand.

**Item 1.**  The hand-back of the playback menu is the display manager handling the **MENU key record a second time**: when
the session requests mode 0x30012, the controller's transition consumer (task 59) delivers a *copy* of the key record
(`0x8023e334`, image byte 0 = 0x7f = MENU pressed) to the manager's push `0x102aeff8` at 50.19 M — before the menu exists —
and the manager processes it once its screen is up: the exit path runs at 53.367 M (code 0x18, in task 24's context, a
priority-14 queue worker), the owner flag is set because the mode came through a transition (M40), the getter returns
0x20000 and the menu is handed back.  Task 59 then resets the manager, wakes the session worker at 53.81 M, which
acknowledges (flag 106 bit 2) and redraws "No image" at 54.25 M.  The release record at 51.03 M goes to the push from the
input task 48 as usual.  So the session's MENU press reaches the manager twice: once through the session's transition (as a
forwarded record) and the manager treats that forwarded MENU as "MENU on the menu screen" = close.  Whether the camera's
session forwards the record this way or whether our session lacks a state that would make the manager keep the menu is
UNKNOWN; the mechanism is EXECUTED.  **Item 2.**  The objects the display server's key logic consults are not key
listeners: `0x10598426` iterates the UI stack's elements (vtables `0x1072ebc0` with slot +0x10 → `0x105957ac`, `0x1072eae8`
with slot +0x18 → `0x105954ee`, and `0x10794ec4 / 0x10794b44 / 0x10794a9c`); `0x105954ee` tests element state bits (2, 4, 8,
0x10, 0x20, 0x40), `0x105957ac` is a present routine (surface getters `0x104ac138/0x104ac13e`, apply `0x104a92d0`).  The key
specificity is one level deeper, in the elements' own handlers (the B elements' accept methods of M34), not in a
registration list.  MENU consults 51 virtual calls, DOWN 15 (the session-side objects `0xc04db370 / 0xc04d4680` appear in
both).  Tests R38a/R38b; suite 81/81.

## 2. What was established

| item | label | fact |
|---|---|---|
| forwarded record | EXECUTED (`_m42a`) | push `0x102aeff8(dm, record)` by **task 59** at 50 188 671 with record `0x8023e334` (a pool copy; image bytes 0x7f ff ff ff = MENU pressed), rp `0x105e66ca` (the transition consumer); the input task's own push for the release at 51 033 575 (record `0xc0455000`, all released) |
| the exit | EXECUTED | exit path `0x102b1572(dm, 0x18)` at 53 366 981 in task 24 (`body_0x101f523e`, priority 14, object `0xc0442fe8`): dm+0x75 = 0, levels 0, owner flag 1 → getter → dm+0x90 = 0x20000 → `exit_signal` → task 61 → task 59 (`0x105e4f30`): manager mode reset (`0x102aadf8`, `0x102afadc`), apply 0 at 53.375 M |
| the session's reaction | EXECUTED | task 59 wakes task 64 at 53 814 864; task 64 `set_flg 106, 4` (acknowledge) at 53 815 367; `set_flg 73, 0x80` at 54 248 188 → the "No image" redraw through the display server; no state change, no re-request |
| key-logic objects | EXECUTED | 198 virtual calls after 40 M; per key record: MENU 51, DOWN 15; vtables `0x1072ebc0` (+0x10 → `0x105957ac`, 9/12 calls), `0x1072eae8` (+0x18 → `0x105954ee`), `0x10794ec4`, `0x10794b44`, `0x10794a9c`; objects `0xc04d4680`, `0xc04db370`, `0xc04db430` iterated through `0x10594bd6`/`0x10594b7a` |
| `0x105954ee` | STATIC | tests element bits 2, 4, 8, 0x10, 0x20, 0x40 against `0x10594bd6` results, calls `0x105956b4`, `0x10595e46`, `0x10595df0`, `0x1059574c` — an element state machine step, no key codes |
| `0x105957ac` | STATIC | calls `0x104ac13e`, `0x104ac138` (the two surfaces), `0x1061b9b0`, `0x104ac088`, `0x104a92d0` (apply) — a present routine |
| the six controllers | EXECUTED | `0x102d20f4` calls `0x105ac15c` on 20 objects `0xc0012d94 … 0xc001743c` (stride 0x3b8); only the first has a vtable (`0x170280f` — a packed word, not a ROM vtable: these are records, not objects) — `0x105ac15c(record, 0, 1, 0x80246374)` is a list operation over a static table of 20 entries |

## 3. What this means

The playback menu does not stay because the manager is told "MENU" twice: by the input path and, through the session's own
request, by the transition consumer.  The second one lands on the menu screen and closes it.  The remaining question is
whether the camera's session forwards the record (then its menu controller must be the one that re-requests the menu, and
our session is missing that controller's state) or whether a condition we do not reproduce stops the forwarding.  The
forwarded record is built by the controller (`0x105e66ca` is inside the transition consumer); its source — the record the
session attached to its transition at `0x105e5e48` — is the next thing to read.  `K5II_M43_RESEARCH_BACKLOG.md`.

## 4. Runs

`_m42a` (session + MENU edge + DOWN edge; all hooks); ≈ 6 min; no model change; suite 81/81 (R38a/b new).
