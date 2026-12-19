# K5II — Ranked research backlog after M42

Re-evaluated after M42 (`K5II_M42_REPORT.md`): the playback menu closes because the manager receives the MENU record a
second time, forwarded with the session's own transition request.

| rank | item | why | first step | evidence to date |
|---|---|---|---|---|
| 1 | **The forwarded record**: where the transition consumer (`0x105e66ca`, task 59) takes the record it pushes to the manager — the record the session attaches at `0x105e5e48`, or the controller's last record — and whether a flag marks it "already handled" | decides whether the camera's menu would also be closed by its own MENU (then the session must re-request, and our session lacks that state) or whether we forward wrongly | hook `0x105e5e48` (request + record argument) and `0x105e66ca`'s source load; compare the editor request (host) with the session's | §28 |
| 2 | **The session's menu controller state**: what task 64 would do with the hand-back if it were "in menu" — the acknowledgement path (`set_flg 106, 4`) vs a re-request | the only way to a navigable menu | task-64 window 53.8–54.3 M; the objects it touches | §27, §28 |
| 3 | **A shooting-state consumer session** (values beyond 0x20008; the controller's own session start with a card) | the Rec Mode menu needs an owner | sweep; the class-2 builder `0x105e84b8` | §26 |
| 4 | Element handlers of the UI stack (`0x1072ebc0` / `0x1072eae8` classes): the per-key accept methods of the B elements | names the key → command mapping | hook their vtable slots during MENU/DOWN | §28 |
| 5 | Carried over: A0's present handler, the first card write, the remaining key codes, the font-job selector, display-controller semantics | — | — | §25–§27 |

Recommended **M43**: items 1–2.
