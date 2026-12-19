# K5II — M43: the forwarded record is the controller's own snapshot, and the hand-back ignores its content

PENTAX K-5 II v1.04, main image sha256 `c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c`. Offline only.
Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. 2026-11-13. Items 1–2 of `K5II_M43_RESEARCH_BACKLOG.md`.
Investigation notes: `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §29.  Tool: `interfaces-branch/tools/p3ntax_m43.py` (hooks on the
record constructor `0x104b71b2` and release `0x104b724c`, a write-watch on the manager's gate byte dm+0x75, state probes in the
session's hand-back handler; on top of `p3ntax_m42.py`).

## 1. Result in one paragraph

> **Correction (M47 pass, 2026-11-14; `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §33–§34):** the hand-back studied here was triggered by alarm 23 expiring under the idle fast-forward (M45); the record snapshot and the dm+0x75 latch findings stand.

**Item 1.**  The record the transition consumer pushes to the display manager is not the session's: task 59 builds a
**fresh record from the input module's current switch state** (`0x104b71b2` constructor at `0x105e61ee` and `0x105e66aa`, filled
by `0x105e5ade`, pushed at `0x105e66ca`, released by `0x104b724c` at `0x105e66d6`) while consuming every transition — the
same when it later consumes the hand-back transition (records with all keys released).  Its content does not matter: with a
MENU press short enough that the release is processed before the consumer runs (press 50.000 M, release 50.050 M, consumer
at 50.249 M, forwarded image all released), the playback menu is still handed back at 53.38 M.  The hand-back of an
owner-flagged mode is unconditional on the first switch record the manager processes after its present.  The exit path's
first gate, the byte **dm+0x75**, is the manager's own latch, not a session hook: set to 1 by the consumer's mode-reset
routine at every transition (`0x102afb02`, task 59), cleared at mode entry by the manager's event handler (`0x102b05a0`,
task 58, two to three million instructions later), set to 1 again by the exit path after a hand-back (`0x102b15ca`); in the
manager-only MENU run it is never written and the exit path returns 0.  **Item 2.**  On the hand-back the session's worker
(task 64) spends 412 k instructions rebuilding its base screen — 397 k of them in two fill/copy routines (`0x106ed860`,
`0x106ed846`) — after three state decisions: `0x105a0b3a` compares a state word (`*(obj+8)` from `0x1059e3f4`) with 6,
`0x105a9bf8` clamps the value of `0x106ee528` to ≤ 8 and tests ≥ 3, `0x105ac26a` tests the result of `0x1059e238` against 1;
it acknowledges (`set_flg 106, 4`) and requests "No image" (`set_flg 73, 0x80`).  At the decision that fires (`_m43e`),
`0x1059e238` returns 2 for the records `0xc0012d94`, `0xc0018600`, `0xc00189b8` both at the session's first draw and after the
hand-back — the `== 1` branch, the active state of a record, is never taken.  The menu state is never entered because the session's MENU chain only
*requests* the screen; the state that would make it re-request on hand-back is set by something the chain did not run.
Tests R39a/R39b; suite 83/83.

## 2. What was established

| item | label | fact |
|---|---|---|
| forwarded record | EXECUTED (`_m43a`) | records built by task 59 at 50 079 839 (`0x8023e2ec` at `0x105e61ee`, `0x8023e1c8` at `0x104ba86a`) and 50 188 671 (`0x8023e334` at `0x105e66aa`), image bytes 0x7f ff ff ff (MENU still held); the last is pushed (`0x105e66ca`) and released (`0x105e66d6`); at 53.7 M the same pattern with all-released images for the hand-back transition |
| content irrelevant | EXECUTED (`_m43b`) | press 50.000 M / release 50.050 M (records at 50.006 M and 50.065 M): the forwarded record at 50.249 M reads ff ff ff ff; the menu is presented at 53.380 M and handed back at 53.382 M (`0x20000`), blank at 53.391 M |
| gate byte dm+0x75 | EXECUTED (`_m43c`, `_m43d`) | writers: `0x102afb02` (task 59, transition consumer, := 1) at 32.25 / 38.50 / 53.39 M, `0x102b05a0` (task 58, mode entry, := 0) at 34.56 / 38.91 / 53.72 M, `0x102b15ca` (exit path, := 1) at 38.50 / 53.38 M; the manager-only menu run writes it never |
| session on hand-back | EXECUTED (`_m43a` window 53.8–54.3 M) | task 64: 412 588 instructions — `0x106ed860` 305 394, `0x106ed846` 91 684, `0x105a0b3a` 1 222, `0x1059484e` 950, `0x104974d2` 848, `0x105a9bf8` 592, `0x105ac26a` 297 …; task 59: 30 764 (the consumer, `0x105e7dd0`, `0x105e4dca`) |
| the three decisions | STATIC + EXECUTED | `0x105a0b3a`: `*(0x1059e3f4(obj+0x9dc …)+8) == 6`; `0x105a9bf8`: `v = 0x106ee528(…)`, `v > 8 → 8`, `v ≥ 3`; `0x105ac26a`: `0x1059e238(item) == 1` then `0x1059e22a` and three list operations (`0x104812e0/0x104812ea`) — values at the decisions in §29 |

## 3. What this means

The display manager is stateless about session-owned screens: it shows them and hands them back on the first switch
record afterwards, whatever the record says.  Keeping a menu up is entirely the session's job — re-request on every
hand-back — and ours does not because its state machine is not in the menu state after its own MENU request.  That state
is set somewhere between the request (`0x102d20f4` over 20 static records) and the hand-back; finding it means reading the
session's state objects (`0x1059e3f4`, `0x106ee528`, `0x1059e238` and the fields they return).  `K5II_M44_RESEARCH_BACKLOG.md`.

## 4. Runs

`_m43a` (hand-back window, record hooks), `_m43b` (short MENU + DOWN/DOWN/OK), `_m43c` (gate-byte watch, session menu),
`_m43d` (gate-byte watch, manager menu), `_m43e` (state values at the three decisions); 6–7 min each; no model change.
