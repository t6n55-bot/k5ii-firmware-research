# K5II — M40: the menus do not close; the manager hands session-owned screens back; the consumer session's key path

PENTAX K-5 II v1.04, main image sha256 `c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c`. Offline only.
Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. 2026-11-13. Items 1–4 of `K5II_M40_RESEARCH_BACKLOG.md`.
Investigation notes: `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §26.  Tool: `interfaces-branch/tools/p3ntax_m40.py` (on top of
`p3ntax_m39.py`).

## 1. Result in one paragraph

> **Correction (M47 pass, 2026-11-14; `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §33–§34):** the exit / hand-back mechanics mapped here are real code paths, but their trigger in these runs was the model: alarm 23 (the 3-minute screen timeout) expiring at once under the kernel's idle fast-forward (M45). With the camera clock (M46) the screens hold and the menu is navigable (M47).

Item 1 was a misreading: nothing closes the menu.  The Rec Mode menu opened by the MENU key in shooting mode is still on the
live plane at the end of the run (`K5II_M40_rec_menu_still_on_plane_A_at_run_end.png`); what looked like an exit was the
`create screen 0` call that follows every present, and the toggling seen in M39 was my own periodic report model
re-reporting the held key (each pressed image counts as a new press: MENU, MENU).  Edge-triggered reports
(`P3NTAX_SWITCH_STOP_T`; main-CPU pin edges now also produce one report) hold the menu open indefinitely.  What *does*
end a screen is the **owner flag dm+0x78**: the display manager's set-mode path sets it to 1 for modes entered through a
controller transition (the editor from the host request at `0x102aa1ae`, the playback menu from the session at
`0x102aa15e`), and the exit path then stores the hand-back value 0x20000 at dm+0x90 a few thousand instructions after the
present (`0x102b15be`) — the requester gets its screen back as soon as it is up, and is expected to drive the next step.
Item 2 therefore splits: in a manager-only menu the four-way pad does nothing (no owner to move a cursor); in the
session-owned playback menu the manager hands back immediately, the session redraws "No image", and on the following
DOWN record its worker (task 64) executes 251 instructions of idle loop — no key handler.  On MENU the same task runs a
10 000-instruction chain (`0x105ac15c` → `0x1059484e` message walk → … → the controller transition) — the session handles
MENU and ignores the pad in its base state.  A sweep of the class-2 request values 0x20000..0x20008 (the session's start
value) gives the same playback-type session for all of them ("No image"), with 0x20004/0x20005 opening the **Slideshow
settings** page (Start / Interval 3sec. / Screen Effect / Repeat Playback; `K5II_M40_slideshow_settings_session_mode_0x20005.png`);
no value yields a shooting-state session.  Item 3: the consumer session's A0 state handler (`0x1034b290`, whose tail holds
the apply call) never runs in any session run — the session never attempts its own present; its draws go to the display
server directly.  Item 4: media slots +0x30 (a reset notification whose return task 5 discards) and +0x80 (listener
registration) are implemented; no card write is reached (no capture path).  Tests R36a/R36b; suite 77/77.

## 2. What was established

| item | label | fact |
|---|---|---|
| menus stay | EXECUTED (`_m40c`, `_m40f`) | the Rec Mode menu presented at 48.8/44.3 M is on plane A at the run's end (index histogram with text pixels); the exit path `0x102b1572` runs with code 0x18 right after the present, owner flag 0 → the getter stores 0 at dm+0x90 → no exit; `0x102b01d0` with id 0 follows every present |
| the toggle | EXECUTED (`_m40b`) | with periodic reports a held MENU is re-reported (records at 45.49, 48.84, 49.04, 53.75 M): the second pressed record 27 k instructions after the present closes the menu — a press/press pair, not a rule |
| edge-triggered reports | RECONSTRUCTED | `P3NTAX_SWITCH_STOP_T=t`: one report per image change; M40 adds one report per GPIO 0x5a0 key edge (hypothesis: the main-CPU pins raise their own interrupt in the camera; the sub-CPU report stands in) |
| owner flag | EXECUTED | dm+0x78 := 1 at `0x102aa1ae` (rp `0x102aff3c`, the set-mode routine, editor 0x3001e at 35.0 M) and at `0x102aa15e` (rp `0x102aa150`, playback menu 0x30012 at 50.5 M); cleared at `0x102ad914` after the exit; the exit-value getter `0x102b1f84`, code 0x18: owner flag set → table `0x1071a864` value 0x20000; owner flag clear → the mode object's slot +0x1f0 (a next screen) |
| hand-back timing | EXECUTED | editor: present 38.44 M → exit 38.50 M; playback menu: present 53.364 M → exit 53.367 M → apply 0 at 53.375 M → the session redraws "No image" at 54.3 M |
| session keys | EXECUTED (`_m40l`, `_m40m`) | task 64 on the DOWN record (56.0 M): 251 instructions in `0x10348974 / 0x10348e20 / 0x10348cb0` (flag wait / clear); on MENU (50.0 M): 10 041 instructions through `0x105ac15c`, `0x1059484e` (message walk), `0x10597942`, `0x1059e23e`, `0x102d20f4`, `0x105e41b4`, `0x105e5e48` (transition request) |
| manager-only menu + pad | EXECUTED (`_m40h`) | DOWN, DOWN, OK edges after the Rec Mode menu: no draw, no present, no transition (the direct-key screens of M39 needed the repeated-report quirk) |
| session start values | EXECUTED (`_m40v0..v8`) | `P3NTAX_UI_REQUEST_VALUE` 0x20000..0x20008 → type-0 transition → the six-task session (62..65 by task 59, 66/67 by task 64 seven million instructions later); "No image" for all; 0x20004/0x20005 draw the Slideshow settings page (0x20005 presents it at 43.85 M after a 0x3000d wake) |
| the service session | EXECUTED (M35 vs M40) | M35's `[3, 0x50000]` session is twelve tasks (62..73, the screen manager, SHOW modes 0..3 = version / script / switch test / Dev menu); the consumer session is the six-task one — different objects |
| A0 present | EXECUTED | `0x1034b290` (the atlas splits its tail into `0x1034b92a` / `0x1034baf2`; no static or relative callers found — a vtable method) is never entered in any session run; `0x1034baa2` (apply) never reached |
| media slots | RECONSTRUCTED | +0x30 → 1 (task 5's reset handler discards the result: `ldi:8 #1,r4; ret` follows the call — EXECUTED), +0x80 → 1 (listener registration from `0x105f2702`, INFERRED); the card runs have no unimplemented slot left; no write reached |

## 3. What this means

The display manager is a renderer with one courtesy: it tells the requester when the screen is up.  Walking a menu needs a
requester that re-requests on every key — in the camera that is the consumer session, whose key path for the four-way pad
is not active in its base state (and the session never gets past that state here: tasks 66/67 wait on mailboxes 40/41
that nobody posts).  The next lever is the session's message walk (`0x1059484e`, ids compared against a list) and the
sender of mailboxes 40/41: `K5II_M41_RESEARCH_BACKLOG.md`.

## 4. Runs

`_m40a/b/c` (editor+card, menu−card, menu+card: exit path data), `_m40d/e` (edge reports, GPIO edges not yet reported),
`_m40f` (MENU held), `_m40h` (pad edges in the manager menu), `_m40i/j` (session playback menu + DOWN), `_m40k` (editor,
writers), `_m40l/m` (task-64 windows), `_m40v0..v8` (start-value sweep).  Each 5–11 min.  Standard regression (`python3 p3ntax_m21.py`,
no card, no key script) after the model change: exit 0, 0 tracebacks, 60 tasks / 220 services; RTOS suite 77/77 (R36a/b new),
emulator 34/34, atlas 91/91.
