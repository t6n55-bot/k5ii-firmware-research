# K5II — native screen transitions & reusable UI runtime (M15)

Offline: ROM + private emulated RAM; no camera, no flashing, no modified image. 2026-10-21.
Reproduce: `interfaces-branch/tools/p3ntax_ui_runtime.py` (`--ring` for the full evidence run),
`p3ntax_menu_transition_tests.py` (**36/36**), evidence `menu_transition_trace.txt` /
`menu_transition_state.json` (M14's `menu_show_*` files are untouched). Page details:
`K5II_menu_page_map.md`. Labels: **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**.

## Headline — ULTIMATE tier reached
Using only the original firmware's UI framework plus the documented boundaries, the runtime **opened the
Development menu, walked DOWN through all five pages and back to the first, walked UP through all five the
other way, changed selections, closed the menu with MENU, and reopened it**. Every one of the **10 page
transitions** was completed by the firmware — handler call `0x1060c350` → handler returns the destination →
`onClose(src)` at `0x1060c36c` → `onOpen(dst)` at `0x1060c388` (returned `dst`) → `session+0x50` written at
`0x1060c35a` — and passed `verify_transition()`, which rejects any record missing those steps.

## 1. M14 baseline (reproduced)
`p3ntax_menu_show_tests.py` 26/26 re-run; all ten baseline facts hold with the same PCs: session built by
firmware (vtable writer `0x1060bee2`), DevMenu1 constructed (`0x106114f8` from the factory), SHOW `0x1060c212`
halts in 2 276 979 insns, `onOpen` call at `0x1060c2c2`, active pointer by `0x1060c29c/0x1060c2cc`, dispatcher
`0x1060c332` → handler at `0x1060c350`, DOWN/UP via genuine `isKey` (`0x104b73f6`), selection stores
`0x106115a8/0x1061157a`, idle = no navigation. **One M14 label corrected:** the ring fields were labelled
`+8 next / +0xc prev`; execution shows **`+0xc` = next (DOWN past the bottom), `+8` = previous (UP past the top)**.

## 2. Page ring — see `K5II_menu_page_map.md`
Five pages (`0xc006c148 → 0xc006c1b8 → 0xc006c21c → 0xc006c280 → 0xc006c2e4 → …`), item ranges 2..8, 2..6,
2..6, 2..5, 2..8, all initial selection 2, each with its own vtable/handler/onOpen/onClose (table in the map).
Links written by the factory (`0x1060c510…0x1060c5ce`). EXECUTED traversal in both directions.

## 3–4. Transitions (EXECUTED, per transition in the map's lifecycle table)
Mechanism (STATIC, confirmed by execution): the source handler, at a boundary item, returns the ring
neighbour and pre-sets the neighbour's selection (`dest+0x54 = min` on DOWN at `0x10611668`, `= max` on UP at
`0x10611d44` etc.); the dispatcher stores it (`0x1060c35a`), sees `next != cur`, calls `cur->onClose` via
`*(cur+0x58)` slot2 (`0x1060c35e–0x1060c36c`), then `next->onOpen` via slot1 (`0x1060c37a–0x1060c388`), loops
until `onOpen` returns itself, and returns 1. Every destination `onOpen` **returned normally** and ran its
own draw (1.5–2.3 M instructions each); the framework reached a stable state (clean `halt`) each time.
Nothing was forced: Python never wrote `session+0x50`, never called `onOpen/onClose`, never touched the
ring (tests X, N3–N5).

## 5–6. Reusable runtime + button API (`p3ntax_ui_runtime.py`)
`UIRuntime(mode)`: `init_session()`, `open()`, `press("DOWN")` / `press("UP","OK")`, `hold("DOWN")`,
`idle()`, `phase1()`, `advance()`, `active_screen`, `selection`, `page_name()`, `screen_fields(obj)`,
`state()`, `trace`, `verify_transition(ev)`, `dump(trace, json)`, `reset()`. Built on
`p3ntax_menu_show.Harness` — no second emulator, no duplicated stage code. Button names map to keycodes
through the firmware's own table (`0x104b7280` → `0x1077bf18/0x10781084`): UP/DOWN/LEFT/RIGHT = 0x11–0x14
(byte 3, bits 1/2/4/8), OK = 6, MENU = 7 (byte 0, bits 0x40/0x80 — INFERRED names from handler use).
**Key semantics (EXECUTED through the firmware's event methods):**
- a pressed-edge bit alone fires (`0x104b73f6` tests `ev[0x15+idx] & mask`; the level byte is irrelevant);
- consecutive press records each fire — no intervening release needed (the record is a snapshot);
- a held key (level cleared, no edge) does **not** repeat for 4 dispatches after a press; the firmware's
  counter `obj+0x40` climbs to 5, then auto-repeat fires every second dispatch (`0x1060c888` slot1 path);
- keys are not identical: 0x2a/0x2b (e-dials) are signed delta bytes (slot6 `0x104b7480`), and a record with
  those bytes nonzero pages immediately — the idle record keeps them 0.

## 7. Closing (EXECUTED)
MENU → handler returns `0` → `onClose(cur)` at `0x1060c36c` → `session+0x50 = 0` at `0x1060c35a` → exit
signal `0x101f37f4(session,0)` at `0x1060c3a0`. `session+0xa9` is left as is (the task body clears it only
around dispatch); the Dev open-routine guard `0xc006c1b4` stays 1 (object persists). After closing, events
reach no handler. **Reopen works**: SHOW mode 3 → `onOpen` at `0x1060c2c2` again, selection preserved.
**RECONSTRUCTED gap:** the exit signal's receiver `*(session+0x3c)` (registered by the command layer at
`0x105e3b6e` via `0x101f3740`) is NULL here, so the signal has no consumer; `0x101f435c` is an RTOS query
(`int #0x40`, modelled → 0). Reopen landing on DevMenu1 is by construction: mode 3 names that page.

## 8. Display / rendering — NOT achieved; specific missing dependency
Each page's `onOpen` genuinely runs its draw (string renderer `0x10483544`, EXECUTED), but with the
display's surface objects absent (`display+0xc0/+0xc4 = 0`) the renderer targets base 0 with 0×0 geometry,
so the pixels are not capturable. Supplying only surface descriptors (base/width/height at `holder+0x40`)
drove the display layer further into its driver (`0x104af2fa…0x104b04de`) and ended at the same
boot-registered observer call `call @0` at `0x10621268` (via `0x1062122e`). **Missing dependency:** the
display driver's surface objects and the state observer `*(state+4)` are boot-initialised; modelling them
is a display-layer task, not done here (and would still be RECONSTRUCTED state). No host-rendered pixels
were presented as firmware output.

## 9. Tests — `p3ntax_menu_transition_tests.py` 36/36
Positive 1–12 as required (session, open, DOWN, UP, forward, reverse, dst onOpen, src onClose, pointer by
firmware, return to origin, idle, MENU) plus ring order, key semantics, UP-wrap to page5 and back; negative
N1–N7 (idle no-switch; non-boundary DOWN no-switch; verifier rejects records with onClose bypassed, onOpen
bypassed, non-ROM pointer writer, non-halt status; OK press reported as `limit`, never success; mis-encoded
record inert). All earlier suites preserved: FR 24/24, M8 14/14, M11 12/12, M12 9/9, M14 26/26. No emulator
instruction changes were needed in M15.

## Boundaries (RECONSTRUCTED — explicit)
Allocator `0x101f55ae`; `int #0x40 → 0`; display notify `0x104a9486 → 0` (boot observer NULL); the key-state
record. **Not modelled, hit and reported:** settings service `*(obj+0x14)` (OK key → `0x10615fc0`), display
surfaces/observer (`0x10621268`), exit receiver `*(session+0x3c)`.

## Corrections made in M15
- M14 ring-direction labels (swapped) — fixed in the M14 doc.
- Nothing else from M13/M14 was contradicted; the dispatch model (layered, dynamic, handler return = next
  screen) is now exercised across five different handler/onOpen/onClose implementations.

## Still UNKNOWN
Captions of pages 2–5; the per-page draw routines; the settings-service provider; the input-task producer;
the display driver's boot state.
