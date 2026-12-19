# K5II — M48: keys on the camera clock; the settings store behind a dialog's OK; sub-pages, toggles and editors

PENTAX K-5 II v1.04, main image sha256 `c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c`. Offline only.
Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. 2026-11-15. Items 1–3 of `K5II_M48_RESEARCH_BACKLOG.md`.
Investigation notes: `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §35.  Tool: `interfaces-branch/tools/p3ntax_m48.py` (on top of
`p3ntax_m47.py`).  No host-triggered screen changes; every run's host steps were checked (no UI-session request; auto power-off
setting = off).  Settings changed by the dialogs live in the emulated RAM only; no card write, no flash.

## 1. Result in one paragraph

**Item 1 dissolves.**  With a clean environment the key records land exactly on their scripted camera times (MENU 39.0 s, then
43.0 s and 44.5 s after the power-on anchor), a page costs about 160 ms of instruction time, and the kernel never had to hold
its idle fast-forward for an armed transfer (the new guard counted 0 holds in every run).  M47's "keys pile up during draws,
frame times inflated" was two misreadings: the frames' `mono_ms` is absolute camera time (anchor 2.37 s + script time + draw), and the
runs that showed piled-up keys were the contaminated ones of the M47 pass.  **Item 2.**  A dialog's confirming OK writes **one
byte of a two-level settings store**: 38 k instructions after the OK record the display server (task 2) runs the set-by-id path
`0x1048e52e → 0x10488c32` and changes the byte `0xc0407e24` 0 → 1 (JPEG Quality ★★★ → ★★); at the next key record the input task
(task 48, `0x105ebfcc`) refreshes the settings object `0xc0405fe0` by copying the whole 0x1994-byte block behind its pointer +0xc
into its working copy at +0x14 (`0x1048d0d6`, a byte loop), which is when `0xc0406464` (= working copy + 0x470) turns 0 → 1 — the
working copy the getter `0x1048e632` serves the menus from.  Cancel (MENU in the dialog) writes nothing; a checkbox toggled by
RIGHT or by OK writes its one byte at once (Expanded Area AF `0xc040647f`, Electronic Level `0xc04064a4`); no card call and no
write outside RAM followed within the watched window.  This also explains the auto power-off override: the firmware's refresh
copies the master's 0 ("1 min") over the patched byte at every key, the M35 hook re-patches it at every getter call, so the menu
reads "Off" and alarm 22 is never armed.  **Item 3.**  OK on an item opens whatever the item is: a **sub-page** (AF Settings: AUTO AF
Point Setting, Expanded Area AF with a help text; Button Customization: RAW/Fx Button, AF Button, Preview Dial, Shutter Button Half
Press, and OK on AF Button opens a third level), a **checkbox** toggled in place by RIGHT/LEFT or OK, a **date editor** (Date Format
mm/dd/yy 24h / Date / Time / Settings complete, "MENU Cancel"), or the **World Time page** whose Destination entry opens the city
editor with the world map, New York and a DST box — and that editor redraws itself every 0.5–0.6 s while idle (three frames for
one key: the blinking city marker, INFERRED).  MENU climbs back one level at a time.  Tests R45a/b/c; suite 98/98.

## 2. What was established

| item | label | fact |
|---|---|---|
| key timing | EXECUTED (`_m48t`, `_m48s`) | record script times MENU 39 000, RIGHT 43 000, 44 500 ms; UP 43 000, UP 44 500, OK 46 000, DOWN 47 500, OK 49 000 ms (anchor `now0` = 2 367 ms at 32 M instructions); `time_holds` = 0 |
| hold guard | RECONSTRUCTED | `Kernel.hold_time` (set by the runner: a DMA or display-unit transfer armed) makes `_advance_time` return without moving the clock; host step "idle fast-forward held while a transfer is armed"; never triggered in the M48 runs — the runner's own stop condition already delivers completions first |
| M47 limitation | withdrawn | the "piled-up keys / inflated ms" row of `K5II_M47_REPORT.md` §2 came from the contaminated runs and from reading absolute `mono_ms` as script time |
| setter path | EXECUTED (`_m48s2`) | OK record at 53.16 M → at 53.20 M task 2 writes `0xc0407e24` 0 → 1 (pc `0x10488c4c` in `0x10488c32`, called from `0x1048e52e` — the set-by-id entry beside the getter; its callers are the `0x102e6xxx` dialog classes and `0x104fbdae`) |
| settings object | EXECUTED + STATIC | `0xc0405fe0`: +0xc → master block (0x1994 bytes), +0x14 = working copy (0x1994 bytes); `0x1048d0d6(obj, …)` copies master → working copy byte by byte, then calls `0x1048d0f2`; called by `0x105ebfcc` (task 48) at every key record and at power-on; ids ≥ 0x100 read through `0x104884e4(obj + 0x14, id − 0x100)` (table, STATIC) — the id of JPEG Quality is UNKNOWN, its bytes are: master `0xc0407e24`, working copy `0xc0406464` (= +0x14 + 0x470) |
| the master | INFERRED | `0xc0407e24 − 0x470 = 0xc04079b4` = `0xc04079a0 + 0x14`: the master is the working copy of a second object of the same class at `0xc04079a0` (that object is passed to the same byte writer by tasks 45 and 58); its own master pointer and the persistence path (EEPROM / flash / card) are UNKNOWN — nothing left RAM within 2.3 M instructions of the confirm |
| card after a dialog OK | EXECUTED | every OK that opens or confirms a value dialog adds exactly two card calls, both the ready query (slot +0x58, from `0x106bf2a4` and `0x106bf4ae`): no sector read or write (`_m48s`/`_m48s2` +2 pairs for two OKs, `_m48i6` +4 pairs for four; toggles and sub-pages add none) — INFERRED: the remaining-shots recount (109 → 192) asks the card's state |
| propagation | EXECUTED | the working copy changes only at the next refresh: `0xc0406464` 0 → 1 at 55.33 M (next key record), 2.17 M instructions after the master write |
| toggles | EXECUTED (`_m48i1`, `_m48i2`) | Expanded Area AF: RIGHT → `0xc040647f` 0 → 1, OK → 1 → 0 (OK toggles a checkbox too); Electronic Level: OK → `0xc04064a4` 0 → 1; each at the next key record |
| cancel | EXECUTED (`_m48i6`) | File Format dialog: DOWN (RAW highlighted) then MENU: no settings write; OK reopens the dialog, MENU closes it again |
| auto power-off override | EXECUTED | the refresh writes the auto-off byte `0xc0406192` 5 → 0 at every key, the M35 hook writes 0 → 5 at every getter call for id 0x196: Set-up 3 shows "Off" and alarm 22 is never armed (R44a) |
| sub-pages | EXECUTED (`_m48i1`, `_m48i3`) | AF Settings (`K5II_M48_af_settings_subpage.png`), Button Customization (`K5II_M48_button_customization_subpage.png`) → AF Button: "Enable AF / AF is performed when the AF button is pressed" (`K5II_M48_af_button_subsubpage.png`); MENU returns one level |
| editors | EXECUTED (`_m48i4`, `_m48i5`) | Date Adjustment (`K5II_M48_date_adjustment_editor.png`; RIGHT drew nothing, UP → "Cancel OK" hint, MENU cancels); World Time (`K5II_M48_world_time_page.png`) → Destination city editor (`K5II_M48_destination_city_editor.png`) redrawn at 62.06 / 62.71 / 63.21 s for one key |
| 3-minute timeout | EXECUTED (`_m48t`) | with no key after 44.5 s the clock runs to 221.5 s and the menu's alarm 23 closes it (the camera's own screen timeout, seen for the first time at its real time) |

## 3. Runs

All with `P3NTAX_EDGE_REPORTS=1 P3NTAX_CARD_DIR=virtual_card_clean P3NTAX_NO_UI_REQUEST=1 P3NTAX_AUTO_OFF_OFF=1` (literal), MENU at
39 000 ms, keys from 43 s in 1.5 s steps: `_m48t` 0x13 ×2; `_m48s` 0x11, 0x11, OK, 0x12, OK; `_m48s2` the same with the wide write-watch
`P3NTAX_M48_WIDE=0xc0400000:0xc0440000:53100000:55400000`; `_m48i1` 0x12 ×4, OK, 0x12, 0x13, OK, MENU, MENU; `_m48i2` 0x13 ×3, 0x12 ×3,
OK, 0x12, MENU, OK, MENU; `_m48i3` 0x13 ×4, 0x12 ×4, OK, 0x12, OK, MENU, MENU; `_m48i4` 0x13 ×6, 0x12 ×2, OK, 0x13, 0x11, MENU, MENU;
`_m48i5` 0x13 ×6, 0x12 ×3, OK, 0x12, OK, MENU, MENU; `_m48i6` 0x12, OK, 0x12, MENU, OK, MENU, MENU.  6–9 min each, 0 tracebacks.
Standard regression after the kernel/runner change (`python3 p3ntax_m21.py`, std13): 1297 s, exit 0, 0 tracebacks, 60 tasks / 220 services.  RTOS suite 98/98
(R45a/b/c new), emulator 34/34, atlas 91/91.
