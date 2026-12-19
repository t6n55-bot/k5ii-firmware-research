# K5II — M46: one clock for keys and alarms, and the firmware walks its own Rec Mode menu

PENTAX K-5 II v1.04, main image sha256 `c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c`. Offline only.
Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. 2026-11-14. Items 1–2 of `K5II_M46_RESEARCH_BACKLOG.md`.
Constraint for item 2 (from the request): **no host-triggered screen changes during the navigation test** — the runs use the
card and the key script only (`P3NTAX_NO_UI_REQUEST=1`); every screen is the firmware's own reaction to a key.
Investigation notes: `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §32.  Tools: `p3ntax_rtos.py` (monotonic camera clock),
`p3ntax_m21.py` (millisecond keys, camera-time idle jumps, busy-task parking rule), `p3ntax_hwmodels.py` (edge reports),
`p3ntax_m45.py` (probes).

## 1. Result in one paragraph

> **Correction (M47 pass, 2026-11-14; `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §33–§34):** the frame at 7.8 s is the **status screen** (109 shots), not a blank, and 37.8 s is the **LCD turning off** (screen 0xab = LCD-off state, display_off 30 s after the status screen); +0x7e is the display ON state; the per-key invisibility was the fixed-address plane read (pages alternate a buffer pair); the M46 runs were clean (host steps: no UI-session request, auto power-off setting = off).

**Item 1.**  The kernel now keeps a **monotonic camera clock** (`Kernel.mono` = executed instructions ÷ 20 000 + the
milliseconds skipped while idle), unaffected by the firmware's own RTC set (which moves `time_base`).  Key scripts can be
written in camera milliseconds (`P3NTAX_KEY_SCRIPT="39000ms:0x07;39100ms:idle;…"`, counted from the power-on completion point
at 32 M instructions), the kernel's idle fast-forward never passes the next millisecond key (`Kernel.idle_limit`), the
runner jumps to a key only when no modelled transfer is armed and lets the sub-CPU model post a due edge before moving
on, the model reports key changes at once besides its 500 ms images (`P3NTAX_EDGE_REPORTS=1`), and the runner's parking rule
counts instructions **since a task's last block** (it had parked the display server in the middle of drawing the menu —
3 M instructions in total, 400 k since its last block).  Validation, firmware-only: a DOWN 1.5 s after power-on completion
reaches the record as key 0x13 and the camera draws and presents the Custom Image screen (`K5II_M46_custom_image_bright_camera_time_key.png`);
instruction-timed scripts and the standard regression are unchanged.  **Item 2.**  With the camera clock the power-on
sequence has its real shape: guide display at 3.0 s (its own alarm 23 of 3 000 ms), blank at 7.8 s, a 30 000 ms alarm, the
status screen at 37.8 s.  MENU at 39 s opens the **Rec Mode menu, presented at 42.9 M** (`K5II_M46_rec_menu_camera_time_MENU_at_39s.png`),
and it stays: its alarm 23 of 180 000 ms is not reached.  Then DOWN, DOWN, RIGHT and OK, one second apart, each reach the
records, produce **no new apply** — and change the live plane in place: at the end of the run plane A shows **Rec Mode
menu page 3** (D-Range Setting / ISO AUTO Setting / High-ISO NR / Slow Shutter Speed NR / Program Line / Color Space / RAW File
Format; `K5II_M46_rec_menu_plane_A_after_pad_keys.png`).  The display controller scans that buffer continuously, so the
camera's LCD shows the redraws; the apply observer, which only logs page flips, had hidden every in-place navigation
since M40.  The per-key attribution is in §2.  MENU earlier than 37.8 s is ignored (guide-display state) or cannot be
presented (a flip of the guide display still pending in the display server, byte +0x7e), MENU after a blank with the
30 000 ms alarm running is ignored — all firmware behaviour, EXECUTED.  Tests R42a/R42b/R42c; suite 91/91.

## 2. What was established

| item | label | fact |
|---|---|---|
| camera clock | RECONSTRUCTED | `Kernel.mono`; `idle_ms` accrues at every deadline jump and every scripted-key jump; `time` trace events carry `mono` |
| ms keys | RECONSTRUCTED | `('ms', v)` entries due when `mono ≥ anchor + v`; anchor = `mono` at `P3NTAX_MS_ANCHOR_T` (32 M); `Kernel.idle_limit` bounds `_advance_time`; the runner's idle branch jumps `time_base/now/idle_ms` together, only when no DMA/unit transfer is armed, after giving `periodic()` one evaluation |
| edge reports | RECONSTRUCTED | `P3NTAX_EDGE_REPORTS=1`: one message 0x41 per sub-CPU image change or GPIO 0x5a0 key edge, besides the 500 ms images (hypothesis: the sub-CPU reports switch changes at once) |
| parking rule | RECONSTRUCTED | `t.insns_at_block` marked when a task enters WAITING; a task is parked only after 3 M instructions since that mark (`_m46k`: task 2 parked at 42.07 M while drawing the menu, 400 k after its last block — the draw stopped after two strings) |
| validation | EXECUTED (`_m46v2`) | DOWN at 1500 ms: edge at 34.518 M (`mono` 3868), record byte 3 = 0xfb at 34.52 M, "Bright / Check / OK / Cancel" drawn 37.8 M, presented 43.1 M |
| power-on in camera time | EXECUTED (`_m46i`, `_m46g`) | guide display presented at 3.02 s with alarm 23 = 3 000 ms; `create screen 0` at 6.02 s; blank (apply 0) at 7.78 s with alarm 23 = 30 000 ms; status screen 0xab created at 37.78 s, presented 37.83 s |
| apply guard | EXECUTED + STATIC | display server +0x7e = flip pending (:= 1 by task 2 after an apply at `0x104a8fe2`, := 0 at `0x104a9180` when the controller confirms); the apply method `0x104a92d0(server, flag)` with flag 0 presents only when +0x7e == 0, with flag 1 only when +0x7e != 0 (the blank/immediate path); MENU at 2.25 s drew the menu but its flag-0 apply was refused (+0x7e = 1 since the guide display) |
| MENU timing | EXECUTED | 2.25 s: drawn, not presented; 4.0 s and 8.25 s (after the blank): ignored, the 30 000 ms alarm path (`create screen 0x7530`) runs instead; 39 s: menu presented at 42.906 M, 1.4 M after the record |
| the walk | EXECUTED (`_m46l`) | records: MENU 39.54 M, DOWN 42.94 M, DOWN 46.14 M, RIGHT 49.46 M, OK 52.43 M (all pressed images), `create screen 0` after each; no apply after 42.906 M; plane A at the end = page 3 of the Rec Mode menu (difference box (18, 16, 566, 410) against the presented page 1) |
| per key | EXECUTED (`_m46n1..n4`) | one DOWN (`_m46n1`), one RIGHT (`_m46n3`) and OK (`_m46n4`) leave plane A unchanged after the Rec Mode menu's present; two DOWNs (`_m46n2`) leave **page 3** on plane A (changed box (18,16)–(566,410)).  The reason is the display server's flip-pending latch (+0x7e, M45): the menu's present at 42.906 M is a flag-0 apply with the latch clear, and nothing in the run clears the latch afterwards (no completion is modelled for a flag-0 apply); every later page-flip apply of the walk (46.12 M, 49.45 M, 52.42 M, all flag 0 with the latch at 1) is refused by the guard of `0x104a92d0`.  The pages still reach plane A through buffer alternation: the manager draws each page into the other buffer of the live/standby pair, so an even number of redraws lands in the buffer the controller is showing (page 3 after two DOWNs), an odd number in the standby buffer (invisible on plane A).  The flip-done event that clears the latch (`0x104a9180` in `0x104a8ff4`; the display controller unit `0x40040000`, model entry (0x04, 0x06, 18, `0x10520038`)) is UNKNOWN for flag-0 applies and is M47 item 1 — it is a hardware completion, not a host screen change, and it was not modelled inside M46 to keep the navigation test free of host-triggered screen changes |
| no host screen changes | EXECUTED | all item-2 runs: `P3NTAX_NO_UI_REQUEST=1`, no UI-session request host step, no session; the only host steps are the card registration, the clock/key script and the models |

## 3. What this means

The display manager does navigate its own menu; what hid it was the observer (page flips only) and the model clock (the
3-minute timeout and the LCD-off sequence collapsed to microseconds, the busy drawing task parked as a spinner, keys landing
inside a present).  With the camera clock the firmware's timeline is the camera's: guide 3 s, LCD off, status after 30 s,
menu on MENU, pages on the pad.  The remaining questions are the per-key semantics (one table) and reading the pages'
*content* through the plane buffer rather than through applies.  `K5II_M47_RESEARCH_BACKLOG.md`.

## 4. Runs

`_m46a..d` (edge-only reports: keys lost or landing inside the present), `_m46v/v2`, `_m46dbg/dbg2` (edge delivery),
`_m46e..g` (MENU after the blank), `_m46h/i` (MENU in the guide display), `_m46j/k` (parking), `_m46l/m` (the walk and its
base), `_m46n1..n4` (one key each), `_m46p1/p2` (apply guard), `_m46t1/t2` (manager traces).  Standard regression after
the kernel/runner changes: std10 1209 s and std11 1220 s (no key script: the clock, the parking mark and the edge reports are
inert) — exit 0, 0 tracebacks, 60 tasks / 220 services; RTOS suite 91/91, emulator 34/34, atlas 91/91.
