# K5II — M39: a card in the emulated camera; the MENU key found; the status screen presented

PENTAX K-5 II v1.04, main image sha256 `c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c`. Offline only.
Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. 2026-11-13. Items 1, 2 and 4 of
`K5II_M39_RESEARCH_BACKLOG.md`.  Investigation notes: `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §25.
Tool: `interfaces-branch/tools/p3ntax_m39.py` (on top of `p3ntax_m38.py`; the virtual card from `p3ntax_vcard.py`).

## 1. Result in one paragraph

> **Correction (M47 pass, 2026-11-14; `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §33–§34):** "presented" below means the display was turned on (display_on_impl); screen 0xab is the LCD-off state; the menu's and the editor's exits "on the next switch report" were the idle fast-forward expiring alarm 23 at once (M45/M46), not a manager rule — with the camera clock the screens hold.

> **Correction (M47, 2026-11-14):** the four-way names below follow the K-30 layout; the K-5 layout and the menu itself
> (`K5II_M47_REPORT.md`) give **0x11 UP (Drive), 0x12 DOWN (Flash), 0x13 RIGHT (Custom Image), 0x14 LEFT (WB)**.  The screens
> and codes are unchanged; the PNG file names keep the old labels.

The emulated camera now has a card, and with it the firmware behaves like a camera.  M19's host-side card (a FAT16
image served through the media-service object, registry id 0xb0) is registered **before the boot task** with the
firmware's own registry wrapper (one RECONSTRUCTED host step, standing for the card-mount module's registration after SD
identification); everything after it is firmware: the storage init finds and attaches the object, task 5's mount command
reads the boot sector, both FATs and the root directory (through two read slots and three status/prepare slots whose
contracts were taken from their call sites), the power-on shows the mode-P guide display, and the firmware-created UI
session (M38) no longer says "No card in the camera" — it says **"No image"** (empty card).  An 8 MB card gives
**"Memory card full"** at power-on; the default is a sparse 1 GB card.  With the session alive, the sub-CPU switch
codes were pressed one by one: **key 0x07 is MENU** — in the session's playback state it signals 0x30012 and the display
manager draws and presents the **playback menu** (Slideshow / Quick Zoom / Bright/Dark Area / Auto Image Rotation /
Delete All Images / MENU Exit; `K5II_M39_playback_menu_via_MENU_key_0x07.png`); **keys 0x00, 0x01 and 0x05** (the
shutter half-press group / AF) wake the shooting display: mode 0x3000d, and the **status screen is presented on the live
plane for the first time**, with the camera's own count of **109 remaining shots** for the 1 GB card at 16M ★★★
(`K5II_M39_status_screen_presented_109_shots.png`); keys 0x0a and 0x18 do the same, key 0x22 opens a shooting overlay
(mode 0x3000f, screen 0x1d, no text).  The four-way pad, OK and the other codes do nothing in the "No image" state
(nothing to navigate).  **In shooting mode, without any editor request and without a session, the same key 0x07 opens
the Rec Mode menu** (mode 0x30011, presented at 51.6 M: `K5II_M39_rec_menu_via_MENU_key_shooting_mode.png`) — the
firmware's own MENU path, which closes M38's backlog item 5.  Pressed afterwards in shooting mode, the four-way pad
opens the camera's direct-key screens, which names the pad: **0x11 = UP (Drive Mode: "Single Frame Shooting")**,
**0x12 = LEFT (Flash Mode: "Flash On")**, **0x13 = DOWN (Custom Image: "Bright")**, **0x14 = RIGHT (White Balance:
"Auto")**, each presented with its icon row and "OK / Check / MENU Cancel" hints (`K5II_M39_drive_mode_key_0x11_UP.png`
and the three siblings); **0x06**, the fifth pin, is the OK button (INFERRED: the pad's centre; no effect without a
dialog).  What still blocks walking *inside* a menu is the display manager's rule that exits any screen on the first
switch report after its present (exit value 0x18, M38): the menu opened by MENU closes 60 k instructions later when the
next all-released report arrives.  Item 3 (the hardware selector of the three-level font output) was bounded: every
register the unit model reads (control 0x40a8, +0x04/+0x06 = 0x8000, +0x08/+0x0a = 0, +0x58/+0x5c/+0x60 = 0) is identical
for the font job and the thirteen 0x40a8 icon jobs; the only per-job difference the driver programs is the glyph-code
table itself, so the hypothesis "a table with three used symbols makes the unit emit 0x00/0x7f/0xff" is the simplest
reading of the hardware; a selector register, if any, is UNKNOWN (the uncapped per-job register dump is the next step).  The session's own "No image" screen is composed and programmed but not applied
(item 2): the apply bit is written by the display manager (and by the service session's screens through
`0x1060c730/0x1060c742`), while the consumer session's present path (A0 `0x1034b92a..`) did not run it — it is
presented as soon as any manager screen applies (the S1 press shows it).  Tests R35a/R35b; suite 75/75.

## 2. What was established

| item | label | fact |
|---|---|---|
| registration | RECONSTRUCTED host step + EXECUTED | `p3ntax_m21` pre-boot hook: after the 40 init routines, before the boot task, `0x101f3daa(obj, 0xb0)` → the registry lookup `0x101f3f7a(0xc00094e8, 0xb0)` returns the object; the storage init `0x106c1d32` (one hit, inside the boot task) looks it up and calls its attach slot (interface 3, +0x18) |
| card object | RECONSTRUCTED | `RtosVirtualCard`: M19's object (three interfaces of 48 trap slots) placed at 0xc3ff0000 (M19's host heap 0xc0400000 lies inside the firmware's statics); a sparse FAT16 image (`build_sparse_fat16`: boot sector, two FATs, root directory, data; default 2 000 000 sectors × 512 = 0.95 GB, 32 sectors per cluster, 62 498 clusters), writable; `P3NTAX_CARD_DIR` / `P3NTAX_CARD_SECTORS` / `P3NTAX_CARD_SPC`, `P3NTAX_NO_CARD=1` |
| the alias | EXECUTED | the firmware hands sector buffers in the uncached window 0x80000000..; the copy must land at +0x40000000 (the first run read LBA 0 twenty-one times: the data never arrived) |
| media slots used | EXECUTED | interface 2: +0x18 present, +0x48 read(lba, count, buf), +0x58 ready(name), +0x60/+0x68 status queries (volume driver `0x106bf0e2` aborts on nonzero), +0x90 prepare (nonzero = proceed), **+0x40 second read entry (lba, count, buf)** used after the prepare slot, +0x30 (FS wrapper `0x106c1aae`, from task 5's reset handler; answered 0, UNKNOWN), +0x80 (listener registration from `0x105f2756`; answered 0, UNKNOWN); interface 3: +0x18 attach |
| sector traffic | EXECUTED | 1 GB card: LBA 0, 1 (FAT 1: 64 sectors), 65 (FAT 2), 129/193/246 (root directory), 491, 523 (first data cluster) — 23 reads, no writes; 8 MB card: 0, 1, 65, 129, 161/162 (the M19 script file is read by the firmware) |
| power-on with 8 MB card | EXECUTED | screen 0x1a in mode 0x30001 at 31.09 M: **"Memory card full"** (`K5II_M39_memory_card_full_8MB_card.png`) — 16 384 sectors, one sector per cluster: no room for a 16M JPEG |
| power-on with 1 GB card | EXECUTED | screen 0x12 (guide display "Program / Automatic Exposure") at 32.56 M (`K5II_M39_power_on_guide_with_card.png`), the editor request, the editor's exit (0x18 → 0x20000), the session (tasks 62..67), **"No image"** at 48.04 M |
| MENU | EXECUTED (`_m39k07`) | key 0x07 (sub-CPU image byte 0 bit 7) held across the 56.9 M report: the session (task 64) signals `0x30012` → display manager mode 0x30012, screen 0x8 drawn (strings at 59.0–59.8 M) and **presented at 60.2 M**; the manager exits on the next report (0x18) and the session returns to "No image" |
| S1 / AF group | EXECUTED (`_m39k00/01/05`) | keys 0x00, 0x01, 0x05 (byte 0 bits 0, 1, 5): the display server signals `0x3000d` at 56.92 M → presents at 57.47 M (the compose surface still holding "No image"), screen 0x0/0x20 → the **status screen** presented at 71.26 M (P, MF, ISO 0, EV scale, AWB, JPEG 16M ★★★, AUTO 11, **[ 109 ]**) |
| other wake keys | EXECUTED (`_m39k0a`, `_m39k18`) | keys 0x0a (byte 2 bit 1) and 0x18 (byte 3 bit 7): the same `0x3000d` wake (screen 0x1b, then the status screen) |
| key 0x22 | EXECUTED (`_m39k22`) | byte 5 bit 6: `0x3000f`, screen 0x1d presented at 58.68 M (no glyph text; content UNKNOWN — a shooting overlay) |
| no-ops in "No image" | EXECUTED | GPIO keys 0x06, 0x11..0x14 and sub-CPU 0x09, 0x15, 0x16, 0x17, 0x21, 0x25, 0x26, 0x28, 0x29: task 64 wakes and nothing changes |
| four-way pad | EXECUTED (`_m39n11..n14`) | after MENU (menu presented 51.57 M, exited on the 51.63 M report) the pad keys held across the 57.0 M report in shooting mode: 0x11 → "Drive Mode / Single Frame Shooting" (presented 59.76 M), 0x12 → "Flash Mode / Flash On" (60.06 M), 0x13 → Custom Image "Bright" (60.92 M), 0x14 → "White Balance / Auto" (59.56 M); each followed by screen 0xab; 0x06 (OK) → nothing |
| the menu's exit | EXECUTED | the Rec Mode menu presented at 51.57 M is exited at 51.63 M (exit value 0x18 on the next switch report) — the same rule that closed the editor in M38; walking the menu needs that rule understood (M40) |
| font-job selector (item 3) | EXECUTED + UNKNOWN | all unit registers the model reads are identical between the font job and the 0x40a8 icon jobs; the glyph-code table is the only programmed difference; selector register UNKNOWN |
| MENU in shooting mode | EXECUTED (`_m39menu`) | `P3NTAX_NO_UI_REQUEST=1`, card, key 0x07 held 41–56 M: records at 48.2/51.6/52.0 M pressed; the manager's exit value 0 at 48.29 M, screen 0 at 48.32 M, the Rec Mode menu strings at 50.3–51.4 M, **presented at 51.57 M** (apply by the display server, `0x104a8f0e`); no session task exists in this run |
| the apply | EXECUTED + STATIC | the apply write (`0x40040028` bit 31) is one routine `0x1069cd32`, reached from the display server's methods `0x104a8f0e/0x104a8ff4/0x104ad4a6`; the display manager calls `0x104ad4a6` after each present; the service session's screens call `0x1060c730/0x1060c742`; the consumer session's A0 (`0x1034b92a..0x1034baf2`) has the call behind state bytes that did not hold here — the "No image" compose (2D fills + copies at 48.03 M, base registers at 48.17 M by task 2) therefore waits for the next manager apply |
| session tasks | EXECUTED | 62/63/65 wait on flags 104/105/110, 64 on flag 109 (0x7b; 106 after the S1 press), 66/67 on mailboxes 40/41 (never posted within 92 M) |

## 3. Runs

`_m39a` (M19 card, aliased copy wrong), `_m39b` (empty 8 MB card), `_m39c` (alias fixed: LBA 0/1/129 read, slots 0x60/0x68/0x90
unimplemented), `_m39d` (status/prepare slots: the second read slot 0x40 appears), `_m39e`/`_m39f` (8 MB cards mounted:
"Memory card full", "No image"), `_m39g` (1 GB sparse card: normal power-on), `_m39k00..k29` (21 switch codes held
across the 56.9 M report in the session's "No image" state), `_m39menu` (MENU in shooting mode, no editor request),
`_m39long` (session alone to 118 M), `_m39n06..n14` (four-way pad after MENU in shooting mode).  Each ≈ 5–7 min.
Standard regression (`python3 p3ntax_m21.py`, no card, no key script — the pre-boot hook is inert) after the runner
changes: 1206 s, exit 0, 0 tracebacks, 60 tasks / 220 services; RTOS suite 75/75 (R35a/b new), emulator 34/34, atlas 91/91.
