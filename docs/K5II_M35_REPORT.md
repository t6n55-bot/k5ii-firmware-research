# K5II — M35: the UI-session request, the version screen, the status screen, and the mode-code table

PENTAX K-5 II v1.04, main image sha256 `c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c`. Offline only.
Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. 2026-11-12. Items 1–2 of `K5II_M35_RESEARCH_BACKLOG.md`.
Investigation notes: `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §21.

## 1. Result in one paragraph

> **Correction (M47 pass, 2026-11-14; `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §33–§34):** `0xc1dcfa00` is the second buffer of plane A's live/standby pair, not a block that is "never on plane A"; the firmware alternates the pair at every redraw and a fixed-address read of plane A shows every second frame.

A single host call of the controller's information listener (`0x105e5504(ctrl, 0x50000, value)`, at a kernel boundary
after screen 0x1b) is enough: the firmware turns it into the type-3 transition `[3, 0x50000]`, blanks the display, opens
the screen manager, creates the UI session (tasks 62..73) and — after the runner's go signal for the session task — runs
SHOW with mode 0, which **draws the version screen** ("PENTAX K-5 II / VER:1.04", `K5II_M35_version_screen_ui_session.png`).
But that session is the **service UI** (SHOW knows modes 0 = version, 1 = service command, 2, 3 = Development menu;
its "B element" `0x106098f8` is in the autorun/service-script module), not the consumer menu; a key in it returns the
camera to shooting mode.  Two things came out of the runs that the backlog did not ask for.  First, the firmware composes
the complete **shooting status screen** (P, SR off, MF, ISO, EV scale, flash/drive/AWB/custom-image, JPEG 16M ★★★, AF
AUTO 11; `K5II_M35_status_screen_block_A.png`) into block A `0xc1dcfa00` about 1.2 M instructions after the guide
display — in every run since M33; it was never copied to plane A and I had not dumped that buffer (the user spotted it in
the per-buffer dumps).  Second, the ROM holds the **mode-code table** the controller's mapper works with: class 2
(`0x2000x`, the display-manager screens' exit values → type-0 transitions), class 3 (`0x3000x`, display-manager modes →
type-1), classes 4/5 (→ type-3 / stop); the low half of a class-4 value is discarded, so the request value cannot pick a
session mode.  The consumer menu is therefore on the display-manager side (a `0x3000x` mode or a type-0 transition);
M36 is the sweep.

## 2. What was established

| item | label | fact |
|---|---|---|
| host request → session | EXECUTED (`_m35a..h2`) | `[3, 0x50000]` consumed by task 59 at 32.37 M; screen 0 at 36.31 M; screen manager open 36.60 M; tasks 62..73; SHOW mode 0 by task 66 at 37.47 M (after the runner's go signal, RECONSTRUCTED) |
| version screen | EXECUTED (`_m35h`) | session clears plane B, draws "PENTAX K-5 II / VER:1.04" with the glyph renderer `0x104837da..` (5 262 black, 4 466 white pixels), copies compose set `0xc1aa9600 → 0xc1b64e00`, waits on flag 113 |
| session modes | STATIC | SHOW `0x1060c25c..0x1060c296`: 0 → `0x1060d1b4` (version), 1 → `0x1060f4d8`, 2 → `0x10614224`, 3 → `0x106114f8` (Dev menu); no consumer menu; closes the M26/M27 item "why the version screen" (mode word 0 from the ctor, never set) |
| key in the session | EXECUTED (`_m35h2`) | key 0x12 at 46.0 M → key handler → controller requests `[1, 0x30001]`; screens 0x12 (52.6 M) and 0x1b (55.7 M) re-composed |
| status screen | EXECUTED (`_m35h`), same traffic in `_m34t0x12` | display manager → display server at 32.50 M; 27 icon-unit transfers to 36.13 M; 2D copy compose → block A `0xc1dcfa00` at 36.25 M; block A dump = the full status screen; never copied to plane A in any run |
| mode-code table | STATIC | ROM `0x1071a860..0x1071a9b0`: `0x20000..0x20020`, `0x30000..0x30021`, `0x40000..0x40006`, `0x50000..0x50005`, mask `0xffff0000` |
| mapper | STATIC | class 2 → type 0 (`0x105e84b8`), class 3 → type 1 (`0x105e8616`), class 4 → `[3, 0x50000]` (`0x105e87d4`, value low half dropped; the 0x40002/0x40003 compares are on the masked class and never match), class 5 → type 3 with `+0x2c = 1` for 0x50002/0x50003 → `0x105e5f1c(ctrl, 1)` → stop record `[1, 0]` |
| display manager's exit path | EXECUTED (`_m35f`) + STATIC | `0x102b1572` (vt slot 33) → exit value `0x102b1f84` → `dm+0x90` → bit 7 → `exit_signal 0x101f37f4(dm, value)` → listener; Language screen posts 0x50002 → `[1, 0]` → result-0 branch creates the service session itself |
| stop record in the normal branch | EXECUTED (`_m35i`) | host value 0x50002 → `[1, 0]` → screen 0 → nothing else for 66 M instructions (no session): mode 0 = idle |
| auto power-off | EXECUTED | `0x105d1a3c` returns 0 when the timeout ≤ 0; `P3NTAX_AUTO_OFF_OFF` (setting 0x196 = off, byte at `obj+0x1b2`) keeps the camera on; the 33.8 M stop in the Language branch was the display manager's exit, not the timer |

## 3. Host steps and models that changed

`p3ntax_m35.py`: boundary action "UI-session request" (`P3NTAX_UI_REQUEST_T/ID/VALUE`), `P3NTAX_AUTO_OFF_OFF`,
`P3NTAX_PHASE_BUDGET`, block A in the frame dumps.  `p3ntax_hwmodels.py`: `switch_stop_t` (`P3NTAX_SWITCH_STOP_T`: no
periodic switch image after t; scripted changes reported once).  `p3ntax_m21.py`: `h.boundary_actions` in the drive loop,
the round cap 200 → 2000, and an idle clock jump to the next scripted key (recorded as a host step).  All opt-in; the
standard run is unchanged.  Tests R30 and R30b.

## 4. What this does not prove

The session task's SHOW still follows the runner's go signal (flag 112 bit 2), not a firmware go.  The consumer-menu mode
is UNKNOWN; the 34 class-3 modes and 33 class-2 values are not mapped to screens.  Why block A is never copied to plane A
(the status screen's hand-over to the display device, task 45's request `0x01110002` at 36.33 M is the candidate) is
open.  The 0x12 key's name is still unknown.  In the result-0 branch the firmware creates the service session after the
Language screen; in the normal branch the same stop record leads to idle — the branch difference (start-all `0x105e46fa`)
is INFERRED as the reason.

## 5. Tests and files

`p3ntax_rtos_tests.py` **67/67** (R30, R30b), `fr_emu_tests.py` 34/34, `p3ntax_atlas_tests.py` 91/91.  Runs: `_m35a..e`
(request values, Language DOWN), `_m35f` (Language, auto-off off), `_m35g` (request + periodic reports), `_m35h` (request,
reports stopped: version screen, status screen), `_m35h2` (idle jump, key at 46 M), `_m35i` (value 0x50002).  Images:
`K5II_M35_version_screen_ui_session.png`, `K5II_M35_status_screen_block_A.png` (+ `_indexmap`),
`K5II_M35_language_screen_initial_setup.png`.  Next: `K5II_M36_RESEARCH_BACKLOG.md`.
