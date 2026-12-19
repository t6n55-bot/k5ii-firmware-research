# K5II — M34: the power-on picture sequence, scripted key presses, and the MENU boundary

PENTAX K-5 II v1.04, main image sha256 `c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c`. Offline only.
Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. 2026-11-11. Items 1–2 of `K5II_M34_RESEARCH_BACKLOG.md`
plus the requested MENU press after the first screen.  Investigation notes: `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §20.

## 1. Result in one paragraph

The power-on sequence on plane A is: the mode-P guide display (screen 0x12, drawn) at 31.4 M, a message screen (0x1b) at
36.8 M whose text never reaches the compose buffer, screen 0xab without a redraw, then the camera's own power-off at 37 M
because the idle clock makes its minute pass in seconds.  Key presses now travel the whole way: a corrected sub-CPU model
announces a queued report immediately (before, presses waited for a firmware exchange and arrived seconds late), the input
task rebuilds the switch image, the controller's key handler accepts the record, restarts the auto power-off timer and
hands it to the display manager; keys 0x00 and 0x05 wake the display.  None of the 21 button codes opens the menu, and
the reason is structural: in shooting mode the record is also offered to UI-stack element B3, which exists only once the
UI session (the menu system, tasks 62..73 in the initial-setup branch) has been created, and that creation is a type-3
transition requested through the controller's information listener — a request the shooting screen never made in the
emulator.  MENU is therefore not a key-code problem but a missing request path; M35 is to issue that request and watch
the firmware draw the menu.

## 2. What was established

| item | label | fact |
|---|---|---|
| picture sequence | EXECUTED | plane A copies: 31 375 643 (0x12, rendered), 36.8 M (0x1b: 398×48 black box only); 0xab at 36.4 M / 36.9 M without a copy; power-off at ≈ 37 M (idle-clock minute) |
| sub-CPU model | RECONSTRUCTED fix | `post()` raises attention at once when the link is idle; per run 71 reports delivered (was 10), 231 exchanges, 0 errors; `switch_script` / `P3NTAX_KEY_SCRIPT` for scripted presses (codes ≥ 0x2c rejected: GPIO) |
| key path | EXECUTED (21 codes) | image → store 18 → input task record → `0x105e562e`: gate open, switch 0x1e released, alarm 22 restarted, record → A[1] display manager (`0x102aeff8` stores levels of keys 0/1/5/0x18|0x25) and → B[3] (absent) |
| display wake | EXECUTED | keys 0x00 and 0x05: screen 0x1b re-opened after 0xab, no second plane-A copy (shutter half-press / AF, INFERRED) |
| B3 | STATIC+EXECUTED | factory-B case 3 `0x105e3ca8` returns the existing object at `stack+0x14+12`; B objects are created by cases 0/1/2/4 (`0x105e3bd8`, the UI session) — never in the normal branch |
| menu start | STATIC+EXECUTED (`_m28p`) | type-3 transition `[3, 0x50000]` ← controller information listener `0x105e5504` → mapper `0x105e83a2` (0x40000/2/3, 0x50000/1/2); made by UI task 66 in the result-0 branch; nobody makes it in the normal branch on a key |
| controller key logic | STATIC | `0x105e8da0..` tests only code 0x2d (play lever, GPIO pin) |
| idle clock | EXECUTED | the virtual clock jumps to the next deadline when all tasks wait: the 60-s auto power-off arrives ≈ 5 M instructions after the last activity |

## 3. Host steps and models that changed

`p3ntax_hwmodels.py`: immediate attention for queued reports; `switch_script`, `key_log`.  `p3ntax_m21.py`:
`P3NTAX_KEY_SCRIPT` (host step "scripted key presses", RECONSTRUCTED).  `p3ntax_m33.py`: dispatch watch points (element
getters/accept/push, interface +4, mapper) with the UI-stack slot state and the B index.  Test R29.  All opt-in; the
standard run is unchanged.

## 4. What this does not prove

The MENU key code remains UNKNOWN (only the GPIO lever 0x2d was not tried).  Screen 0x1b's text path and the identity of
screens 0x1b/0xab are not established.  "Display wake" for keys 0 and 5 is read from the screen sequence only.  Whether
the real camera's shooting screen requests the UI session itself or a subsystem we do not model (lens, card, AF) must
report first is open.

## 5. Tests and files

`p3ntax_rtos_tests.py` **65/65** (R29), `p3ntax_atlas_tests.py` 91/91.  Runs: `_m34k*` (8 keys, old delivery), `_m34l*`
(4 keys, long press), `_m34s*` (9 keys, attention fix), `_m34t0x12` (slot state).  Next: `K5II_M35_RESEARCH_BACKLOG.md`.
