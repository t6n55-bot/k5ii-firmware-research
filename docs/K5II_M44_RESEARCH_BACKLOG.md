# K5II — Ranked research backlog after M43

Re-evaluated after M43 (`K5II_M43_REPORT.md`): the display manager hands a session-owned screen back on the first switch
record after its present, whatever the record says; keeping a menu up is the session's job, and ours is not in a menu
state after its own MENU request.

| rank | item | why | first step | evidence to date |
|---|---|---|---|---|
| 1 | **The session's menu state**: the objects behind `0x1059e3f4` (state word at +8, tested against 6), `0x106ee528` (≥ 3, ≤ 8) and `0x1059e238` (== 1) — what they mean, who sets them, and what the MENU chain (`0x102d20f4` over 20 static records) would have to set | the one thing between us and a menu that stays and navigates | dump the objects at the three decisions in a MENU run and in the base state; find the writers of the state word (write-watch) | §29 |
| 2 | **Re-request on hand-back**: with the state known, check whether the session's handler has a branch that re-requests the screen (`0x105e5e48` from task 64 after a hand-back) and what it needs | confirms the design (stateless manager, session re-requests) | static on the branches of `0x105a0b3a` / `0x105a9bf8` not taken here | §29 |
| 3 | A shooting-state consumer session (values beyond 0x20008; the controller's own session start with a card) | the Rec Mode menu needs an owner | sweep; `0x105e84b8` | §26 |
| 4 | The B elements' per-key accept methods (`0x1072ebc0` / `0x1072eae8` classes) | names the key → command mapping per state | hook their slots during MENU/DOWN | §28 |
| 5 | Carried over: A0's present handler, the first card write, the remaining key codes, the font-job selector, display-controller semantics | — | — | §25–§28 |

Recommended **M44**: items 1–2.
