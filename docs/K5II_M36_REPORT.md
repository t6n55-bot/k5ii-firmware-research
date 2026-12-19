# K5II — M36: the consumer menu found (display-manager mode 0x30011) and the status screen's page flip

PENTAX K-5 II v1.04, main image sha256 `c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c`. Offline only.
Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. 2026-11-12. Items 1–2 of `K5II_M36_RESEARCH_BACKLOG.md`.
Investigation notes: `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §22.

## 1. Result in one paragraph

> **Correction (M47 pass, 2026-11-14; `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §33–§34):** the apply-bit observer (`0x40040028` bit 31) records display-on / hold events, not presentations; a page is presented by task 2 writing the plane base registers after each redraw (this report's own §"live/standby pairs" mechanism). The `m36_display*` frames are display-on frames; the page flips are now recorded as `m36_flip*` frames (M47 pass).

A sweep of the controller's 34 class-3 mode codes (one M35 run per code, the information request `0x105e5504(ctrl,
0x50000, 0x3000x)` → `[1, 0x3000x]` → display manager) finds the consumer menu: **mode `0x30011`** makes the display
manager create screen `0x1` and draw the **Rec Mode menu** — camera tab, pages 1–5 with page 1 highlighted, playback /
setup / custom tabs, the current item's JPEG / 16M / ★★★ icons, the MENU hint — and present it on plane A
(`K5II_M36_consumer_menu_rec_page1.png`).  `0x30012/0x30013/0x3001c` draw the **Playback menu** (item or tab cursor),
`0x3000b` the **focal-length input** (30/35/40 mm — the prompt for a lens without contacts, which is what the emulated
camera has), `0x30007` a sub-menu frame, `0x3001e` an adjustment page, `0x30004/5/8/9` a drive-mode overlay; the other
modes end on the message screens 0x1b/0xab.  Item text is still drawn as boxes: the text path the Language screen used
(`0x101fb9ba → 0x101fbe58`) is never entered for these screens — the M37 item.  For the status screen, the timed,
uncapped controller log shows the mechanism: the firmware keeps a live and a standby buffer pair; a screen is shown by
2D-copying it into a pair and **programming the controller's base registers to that pair, then writing the apply
register**.  The status screen was copied into the standby pair and its bases were programmed at 36.2958 M — a page flip
— but the next apply write (36.3129 M) is 0 (blank) and the next present (36.81 M) points at the live pair with the 0xab
message.  M34/M35 missed this because the register record was capped and the plane A observer only watched copies.

## 2. What was established

| item | label | fact |
|---|---|---|
| sweep | EXECUTED (32 runs) | `p3ntax_m36.py sweep`; request at 32.2 M; the manager receives each mode at 36.65–36.71 M after finishing the status screen, shows screen 0 (its reaction to a transition while composing) and 0xab, then the mode's screen |
| consumer menu | EXECUTED | `0x30011` → screen `0x1`: created 36.65 M, composed, copied to the live pair 40.09 M (compose set → `0x1d5f200`, index buffer → `0x1e1aa00`); indexes 152/0/94/21/46 |
| playback menu | EXECUTED | `0x30012` (item cursor), `0x30013`, `0x3001c` (tab cursor) → screen `0x8` |
| other screens | EXECUTED | `0x30007` → `0x7d` (sub-menu frame), `0x3001e` → `0xa7` (adjust page), `0x3000b` → `0x4d` (focal length), `0x30004/5/8/9` → `0x1e` (drive overlay), `0x30010` → `0x12` (guide) |
| text gap | STATIC lead | menu runs execute `ui_set_text 0x101f756e` and the widget drawer `0x101fbdf6` but never `0x101fbe58` (text draw, called from `0x101fb9ba` at `0x101fbb32`); the Language run did |
| buffer pairs | EXECUTED | live: Y/Cb/Cr `0x1d5f200/0x1daa200/0x1dbce00`, plane A `0x1e1aa00`, block B `0x1bd5600..`, plane B `0x1c9a400`; standby: `0x1ceea00/0x1d39a00/0x1d4c600`, `0x1dcfa00`, `0x1b64e00..`, `0x1c45e00` |
| page flip | EXECUTED (`_m36n1/n2`) | 36.2958 M: display server programs the standby pair into layer 0 / plane A / block B / plane B bases; 36.3129 M: manager writes apply = 0; 36.81 M: live pair programmed back, apply `0x80000000` (0xab); 36.92 M: driver "on" sequence again |
| displayed frames | EXECUTED | apply observer (`h.on_apply`): guide at 31.37 M; blank at 36.31 M with the status screen's buffers programmed; 0xab at 36.81 M |
| runner corrections | RECONSTRUCTED | periodic reports must stay on for a new mode's settle loop; the idle clock jump also targets the next periodic report; controller log uncapped and timed, LUT banks excluded |
| not the blocker | EXECUTED/STATIC | display controller interrupt never enabled; task 60 is an event-loop service (`0x01150001..b`); device flag 62 bit 1 set only by never-executed proxy-module paths |

## 3. Host steps and models that changed

`p3ntax_m36.py` (sweep driver + collector), `p3ntax_m21.py` (idle clock jump to the next scripted key or periodic
report; `h.lcd_ctrl_log` timed controller writes; `h.on_apply` observer), `p3ntax_m35.py` (`lcd_ctrl_after`,
`displayed`, block A in the frame dumps).  All opt-in or observation-only; the standard run is unchanged (regression
re-run after the changes).  Tests R31, R31b.

## 4. What this does not prove

Menu text is not rendered (boxes).  Whether base-register programming presents a frame without the apply bit is
UNKNOWN.  0x1b/0xab as "no lens" warnings is INFERRED from the focal-length prompt and the black box; their text is not
rendered either.  Screen names for 0x7d, 0xa7, 0x1e, 0x28, 0x1d are INFERRED from layout.  Navigation inside the menu
(keys) was not exercised.

## 5. Tests and files

`p3ntax_rtos_tests.py` (R31 consumer menu, R31b displayed-frame sequence), `fr_emu_tests.py`, `p3ntax_atlas_tests.py`.
Runs: `_m36m00..21` (sweep), `_m36n0/n1/n2` (no request), `_m36m11b` (menu with the apply observer).  Images:
`K5II_M36_consumer_menu_rec_page1.png` (+ `_indexmap`), `K5II_M36_playback_menu_page1.png`,
`K5II_M36_focal_length_input_mode_0x3000b.png`, `K5II_M36_screen_0x7d_mode_0x30007.png`,
`K5II_M36_adjust_screen_0xa7_mode_0x3001e.png`, `K5II_M36_drive_overlay_mode_0x30008.png`.  Next:
`K5II_M37_RESEARCH_BACKLOG.md`.
