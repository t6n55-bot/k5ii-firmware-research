# K5II — Ranked research backlog after M40

Re-evaluated after M40 (`K5II_M40_REPORT.md`): the menus stay up, the manager hands session-owned screens back through the
owner flag, and the consumer session ignores the four-way pad in its base state.

| rank | item | why | first step | evidence to date |
|---|---|---|---|---|
| 1 | **The consumer session's message walk** `0x1059484e` (ids compared against a list) and its MENU chain `0x105ac15c` → `0x10597942` → `0x1059e23e` → `0x102d20f4`: which message ids exist, which one the pad would produce, and what state the session must be in | the only path that can walk a menu is the requester re-requesting on each key; task 64 does not react to the pad in its base state | static: the id list walked by `0x1059484e`; dynamic: task-64 pc windows around MENU with the message ids logged | §26 |
| 2 | **Who posts mailboxes 40/41** (tasks 66/67, created by task 64 seven million instructions after the session) | the session's init stalls there; the posters are probably the session's screen/menu controllers | `snd_mbx` sites with those mailbox objects; the kernel trace's `cre_mbx` by task 66/67 | §24, §26 |
| 3 | **A shooting-state consumer session**: the start values 0x20000..0x20008 all give the playback-type session; the shooting UI (status/guide overlays owned by the session) must start from another value or another transition type | without it the Rec Mode menu has no owner | the class-2 table `0x1071a860..` beyond 0x20008 (0x20010..0x20020); the controller's type-0 consumer at `0x105e4f30` | §22, §26 |
| 4 | **The manager's hand-back contract**: what the requester is expected to do with 0x20000 (re-request with cursor state? acknowledge?) — the session's handler of the class-2 value | explains the immediate redraw of "No image" after the playback menu | the controller's class-2 builder `0x105e84b8` and the session's listener | §26 |
| 5 | **A0's state handler** `0x1034b290`: its vtable and the state that makes the session present by itself | the remaining M39 item 2 gap | find the vtable (data search for the slot table that holds 0x1034b290 through a thunk) | §25, §26 |
| 6 | The first card write (DCIM creation on capture): needs a capture path; the remaining key codes (0x22, the wake group, dials) | completes the card model and the switch table | after items 1–3 | §25 |
| 7 | The font job's three-level output selector; display-controller semantics | UNKNOWNs of the models | per-job register dump; documentation | §23, §22 |

Recommended **M41**: items 1–2.
