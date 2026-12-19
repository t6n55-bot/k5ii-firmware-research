# K5II — Ranked research backlog after M45

Re-evaluated after M45 (`K5II_M45_REPORT.md`): the hand-backs were the three-minute screen timeout (alarm 23) expiring
instantly under the kernel's idle fast-forward; the firmware's menus behave like the camera's.

| rank | item | why | first step | evidence to date |
|---|---|---|---|---|
| 1 | **One clock for keys and alarms**: scripted keys expressed in camera time that survive the firmware's RTC set (track `time_base` changes: anchor keys to the kernel's own tick count, not to `now`), with the fast-forward stopping at the next key while the session's timers still run | the prerequisite for walking a menu: a key 500 ms after the menu, not three minutes | add a monotonic tick counter to the kernel (ticks elapsed, independent of `time_base`), schedule 'ms' keys on it, bound `_advance_time` by it; verify the session state at the MENU key equals the unbounded runs' | §31 |
| 2 | **Walk the playback menu and the Rec Mode menu** with item 1: MENU, DOWN, DOWN, OK within the three minutes; read pages and sub-pages | the menu tree from the emulated camera | `_m45c` setup with the new timing; one PNG per presented frame | §31 |
| 3 | The screen factory's class choice (`cmp #0x18` before the `0x1070c70c` constructor) and the other seven mode classes' "finished" methods — which screens time out, which wait for keys | names the manager's screen policies | static on `0x102a5e70`; the +0xe8 methods of the eight vtables | §31 |
| 4 | A shooting-state consumer session; the Rec Mode menu's screens 1 / 4 / 6 | the Rec menu's owner | the state at dm+0x374 | §30 |
| 5 | Carried over: A0's present handler, the first card write, the remaining key codes, the font-job selector, display-controller semantics | — | — | §25–§30 |

Recommended **M46**: items 1–2.
