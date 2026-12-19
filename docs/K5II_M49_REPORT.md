# K5II — M49: the settings store's shape; what the firmware does with a changed setting at power-off; the dials and the editors

PENTAX K-5 II v1.04, main image sha256 `c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c`. Offline only.
Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. 2026-11-15. Items 1–2 of `K5II_M49_RESEARCH_BACKLOG.md`.
Investigation notes: `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §36.  Tool: `interfaces-branch/tools/p3ntax_m49.py` (on top of
`p3ntax_m48.py`).  Observe-only throughout: no host write to any store, no card write, no flash; every run's host steps checked.

## 1. Result in one paragraph

**Item 1.**  The settings store has **one RAM master and two working copies**.  The objects `0xc0405fe0` (the menus' / input task's
copy, M48) and `0xc04079a0` (the dialogs' copy) share one class (vtable `0x1077a644`) and one master pointer at +0xc →
**`0xc005a790`**, a 0x1994-byte block in the firmware's statics that begins with the validity marker `0xa55a5aa5` (M28's markers are
the first word of the settings block).  A dialog's OK calls the **set-by-id entry `0x1048e52e(obj B, id, value)`**, which writes the
byte through `0x10488c32` **twice**: into B's working copy and into the master; the other object learns it at its next refresh
(M48).  The ids are now named: **JPEG Quality = id 0x50** (★★ = 1; master byte `0xc005ac00`), **Expanded Area AF = id 0x6b**
(master `0xc005ac1b`); ids below 0x100 live at **master + 0x420 + id**, ids from 0x100 at master + 0x108 + (id − 0x100) (the auto
power-off id 0x196 at +0x19e); the mapper `0x104884e4` has a multiply path for further ranges (STATIC, UNKNOWN meaning).  **Power-off:**
with the auto power-off enabled and JPEG Quality changed, alarm 22 fires 60 s after the last key, the input task raises the
controller's power-off transition (value 0, 57.19 M) — and the emulated camera stops there: the display manager had already
blocked on **semaphore 12** at the alarm (never signalled in any run; producer UNKNOWN), the controller waits on flag 89 bits
0x10|0x40, nothing is written to the master, to the card (call counters unchanged) or to any device in the watched statics
within 70 M further instructions.  So a changed setting lives in RAM only as far as the emulation goes; the persistence step is
behind the power-off sequence, which is M50's first item.  **Item 2.**  Record bytes 11..16 (dials and levers, keys 0x2c..0x35)
are derived by the input task's record builder from the sub-CPU's **91-byte report 0x46**, which the firmware keeps at
`0xc0455108..0xc0455162` and the builder reads (bytes 0–2 and 8–26) and **clears to zero after each record** — the signature of
incremental counts consumed per record.  A scripted report 0x46 (`P3NTAX_SUB46_SCRIPT`, posted at camera time; the idle fast-forward now stops at a pending report) shows that **record bytes 15 and 16 follow the payload** (all-ones → 0x0f, 0x01; all-zero → 0, 0) while bytes 11–14 (fb 0f 08 00) do not, that changing payload bytes 0–2 to 0xfe or any of bytes 8–26 to 1 leaves the record unchanged (the dials' bytes are elsewhere in the 91, UNKNOWN), and that **a report does not disturb the menu**: with a report posted at 43 s a RIGHT at 44.5 s still flips to Rec Mode 2.  (An earlier reading that "any report closes the menu" was the menu's own three-minute timeout: a key script that ends at 47 s lets the fast-forward run to 221.5 s, where alarm 23 closes the menu — the control run without any report does the same.)  The e-dials therefore remain to be located inside the report; that, with the numeric editors they drive, is M50 #2.  Tests R46a/b; suite 100/100.

## 2. What was established

| item | label | fact |
|---|---|---|
| objects | EXECUTED (`_m49s`) | A `0xc0405fe0` and B `0xc04079a0`: words +0 `0x1077a644`, +0x8 `0xc005c130`, +0xc `0xc005a790` (master), +0x10 `0x10008a80`, +0x14 `0xa55a5aa5` (first word of the working copy) |
| set-by-id | EXECUTED | `0x1048e52e(0xc04079a0, 0x50, 1)` at 53.20 M (task 2, from `0x104fbdbe`), `(…, 0x6b, 0)` at 60.44 M (RIGHT on the checkbox), `(…, 0x6b, 1)` at 63.31 M (OK); each → `0x10488c32(0xc04079b4, id, v)` then `0x10488c32(0xc005a790, id, v)` |
| master bytes | EXECUTED | `0xc005ac00` 0 → 1 (id 0x50), `0xc005ac1b` 0 → 1 (id 0x6b): master + 0x420 + id; the working copies follow at +0x470 / +0x48b (A at the next refresh, B at once) |
| id ranges | EXECUTED + STATIC | ids < 0x100 → +0x420 + id; ids ≥ 0x100 → +0x108 + (id − 0x100) (0x196 → +0x19e, M35); `0x104884e4` is 54 instructions of arithmetic with constants 0x108, 0x368, 0x1b8, 5, 0x12 and three multiplies — a third, indexed range (UNKNOWN) |
| power-off path | EXECUTED (`_m49p`, `_m49p2`) | alarm 22 armed with 60 000 ms at every key record, fires at 55.87 M (three firings 55.87 / 55.95 / 57.14 M); the display manager blocks on **semaphore 12** at 57.14 M (count 0, no `sig_sem(12)` in any run; no call site loads 12 as a constant — the id is an object field); the input task posts the controller's transition request (object `0xc0458a80`, value 0) at 57.19 M; the controller sets flag 91 bit 13 and flag 89 bit 3, then waits on flag 89 bits 0x10|0x40; 390 kernel events later the camera is idle to the budget |
| what did not happen | EXECUTED | no write to the master block after the confirm; card calls 120 = 116 + the four ready queries of the two OKs; the watched statics (0xc0000000..0xc0100000, 55–80 M) received 552 writes, 497 of them by the kernel's allocator region `0xc001e000`, none by a storage driver; the display controller untouched, the display never turned off |
| report 0x46 | EXECUTED (`_m49s`, builder window 42.9–43.1 M) | the record builder `0x104b7cee` reads the store block `0xc0455108..` (payload bytes 0–2, 8–26), ROM tables `0x1077bf18`/`0x1077c000`/`0x1077dc00`, the five pad pins through `0x1067d1d0`, writes the 11 image bytes to `0xc0455060..0xc045506a` and the record at `0xc0454f85+`, and **zeroes the 91-byte block and a 22-byte block `0xc045508c..0xc04550a1`** after use |
| report 0x46 → record | EXECUTED (`_m49g0b`, `_m49h1`, `_m49h2`) | all-ones payload → record bytes 11..16 = fb 0f 08 00 0f 01; all-zero → fb 0f 08 00 00 00; bytes 0–2 = 0xfe or any one of bytes 8–26 = 1 → unchanged; the posted report also makes the input task build extra records at once (three within 200 k instructions) |
| report 0x46 and the menu | EXECUTED (`_m49c0`, `_m49c1`) | a report at 43 s followed by RIGHT at 44.5 s → Rec Mode 2 drawn at 46.24 M; the menu closing seen at ~43.1 M in the report runs is alarm 23 (the three-minute screen timeout) reached by the fast-forward after the key script's last entry — the control run without a report closes at the same point |
| clock lesson | RECONSTRUCTED | a key script must carry an entry later than the window of interest (or the next alarm expires at once under the fast-forward); `P3NTAX_SUB46_SCRIPT` entries now bound the fast-forward like keys |

## 3. Runs

All with the literal environment `P3NTAX_EDGE_REPORTS=1 P3NTAX_CARD_DIR=virtual_card_clean P3NTAX_NO_UI_REQUEST=1` (+ `P3NTAX_AUTO_OFF_OFF=1`
except the power-off runs), MENU at 39 000 ms: `_m49s` 0x11, 0x11, OK, 0x12, OK, 0x12, OK, 0x12, 0x13 from 43 s in 1.5 s steps with
`P3NTAX_M49_BUILD=42900000:43100000`; `_m49p` / `_m49p2` 0x11, 0x11, OK, 0x12, OK then idle (auto power-off on; wide write-watch
0xc0400000..0xc0440000 / 0xc0000000..0xc0100000 from 54–55 M); `_m49g0b..g3b` / `_m49h1..h3` (MENU 39 s, idle entry 47 s, a 0x46 report at 43 s — all ones, bytes 8–13 / 14–19 / 20–26 = 1, bytes 0–2 = 0xfe, all zero, and all ones at 36 s), `_m49c0` (the same key script, no report), `_m49c1` (report at 43 s, 0x13 at 44.5 s); the first `_m49g0..g3` set ran before the report bounded the fast-forward and is superseded.  6–9 min each, 0 tracebacks.  The runner and kernel are
unchanged in M49 (the M48 regression std13 stands); RTOS suite 100/100 (R46a/b new), emulator 34/34, atlas 91/91.
