# K5II — M56: the dial law and the editors, the second FR image's peripherals, the reset token through the service session

Scope: items 1–3 of `K5II_M56_RESEARCH_BACKLOG.md`, plus the first boot with the real footage card.  OFFLINE ONLY: original firmware
images, private emulated memory, no physical camera write, no flash, no installable modified firmware; observe-only on persistence.
Evidence labels: EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN.  Tools: `P3NTAX_DIAL_SCRIPT` (M55), `p3ntax_m53.py`
observers, the virtual card builder with **subdirectories** (`p3ntax_m39.build_sparse_fat16`: a key with `/` is placed under its
directories; the loader walks `P3NTAX_CARD_DIR` recursively), the region-2 smoke runners (scratch).  Tests: R53a–c.


> **Correction (M57, `K5II_M57_REPORT.md` §5):** the "software job in task 20" (§5c) is a busy poll of image unit `0x40030400`; the stills' missing completion (§5d) is the hash unit `0x400c0000` (enable/done bit 14); the second image has 14 interrupt vectors, not 100 (§3); the page dial's step is timing-independent (§1).

## 1. Result in one paragraph

Item 1: the dial law is derived — switch-image byte 9 is the **tab-group dial** (one group per click, both directions), byte 10 the
**page dial** over the 14-page ring (step size grew with consecutive clicks in our runs: UNKNOWN whether acceleration or an un-reset
reference); the editors reachable in the model are the menu pages only (the Date editor is not dial-driven; the status screen has no
exposure values yet).  Item 2: the second FR image reaches its main loop with four status registers read as ready and keeps time on
a reload timer; its serial block is an SPI master to a local chip, not the CPUCOM frame engine — the partner question stays open.
Item 3: the reset token is inert with the host UI session too; the service engine needs the direct handler call (an explicit decision).
Beyond the items: sweeps of all 35 unnamed switch codes found **the playback button (0x0a)**, a Custom Image overlay key (0x0b),
status-screen wake keys and a power-class position (0x22); the virtual card now serves subdirectories, and **the user's own footage
plays back up to the decoder boundary**: the firmware opens `DCIM/100_0220`, reads the newest file (the AVI's header and index; a
JPEG's or a PEF's head) and then either computes (video) or parks on a hardware completion (stills) — the decoder model is next.

## 2. Item 1 — the dial law and the numeric editors (EXECUTED)

**The law (EXECUTED, `_m56r1` +1 steps, `_m56r2` −1 steps, Rec menu open, one counter step every 2.5 s).**

| counter | +1 steps (0xff → 0 → 1 → … → 5) | −1 steps (0xff → 0xfe → … → 0xf9) | reading |
|---|---|---|---|
| switch-image byte 9 (code 0x2a) | Rec 1 → Playback → Set-up 1 → Custom 1 → Rec 1 → Playback → Set-up 1 | Rec 1 → Custom 1 → Set-up 1 → Playback → Rec 1 → Custom 1 → Set-up 1 | **the tab-group dial**: one group per step, forward Rec → Playback → Set-up → Custom, backward the reverse (M55's "regardless of sign" was an artefact of mixing both directions in one run); the first page of the group is shown |
| switch-image byte 10 (code 0x2b) | from Set-up 1: Set-up 3, Custom 2, Rec 2, Set-up 1, … (ring indexes 6 → 8 → 11 → 1 → 6: +2, +3, +4, +5) | from Set-up 1: Rec 5, Rec 2, Custom 2, Set-up 1, Rec 1, Set-up 2 (6 → 4 → 1 → 11 → 6 → 0 → 7: −2, −3, −4, −5, −6, −7) | **the page dial** over the 14-page ring (Rec 1–5, Playback, Set-up 1–4, Custom 1–4); the k-th consecutive step moved k + 1 pages in the step's direction — a step size that grows with each click in our model (an acceleration, or a reference the model's constant-interval steps never let reset: UNKNOWN which; a run with one click per 10 s will tell) |

The record carried every step (`00 01 02 03 04 05` then `05 00 … 05 05`; `fe … f9` then `f9 fe … f9 f9`).

**The Date editor (`_m56r3`).**  Editor open, DOWN to the Date line, then byte-9 and byte-10 steps: the record follows (`00 01 02 ff`,
`ff00 ff01 ff02`, `fe fd`) but **no redraw** — the editor's lines are not dial-driven in that state (the manual's path is ► to enter
the field, ▲▼ to change it; M48 saw ► draw nothing).  **The status screen (`_m56r4`).**  Woken with the AF key, then byte-9 and byte-10 steps: the record follows and the screen is
re-presented after each pair of steps (49.5, 55.5, 62.5, 68.5, 75.5 s), but the picture is identical before and after — the Tv/Av
boxes are empty, ISO 0, MF: the exposure values the dials would shift do not exist in the model (no lens / metering path), so the
dials' effect on the shooting side is invisible until the AE path is modelled.  The dials are confirmed as inputs; the numeric
editors reachable to them in this model are the menu tabs/pages only (`K5II_M56_status_screen_unchanged_by_dials.png`).

## 3. Item 2 — the second FR image's peripherals (EXECUTED smoke runs, STATIC)

| step | evidence | finding |
|---|---|---|
| main loop | EXECUTED (`r2_smoke3.py`: status registers `0x511`, `0xf2`, `0x62`, `0x76` read as ready — RECONSTRUCTED) | 30 M instructions, 6 387 distinct pcs; the main loop spends its time in `0x83ffc`, a wait on bit 7 of the register at I/O **`0x190`** (a reload-timer tick, 2.3 M polls) — the firmware's time base; with a timer model the loop would advance |
| the serial block `0x74–0x7b` | EXECUTED + STATIC | `0x8828c` configures it (`0x74 ← 0x83`, `0x75 ← 0x43`, baud `0x7a ← 9`), `0x88304` moves **one byte** (write `0x78`, wait bit 4 of `0x76`, read `0x78` → RAM `0x340ea`), `0x882e0` reads one; the callers (`0x87eb0`, `0x87ee4`, `0x88022`, `0x88068`) assert a select line (`0x11`/`0x411` bits 2–3) around **two-byte transactions with interrupts masked** (`andccr #0xef`) — an SPI master reading / writing registers of a local chip, **not** a 16-byte frame engine.  The CPUCOM partner role stays UNKNOWN; this block is not it |
| interrupt handlers | STATIC | two runtime vector tables: `0xef800` (53 real handlers: vectors 252, 190–160, 140–129 → `0xda75a…0xdcbf8`) and `0xefc00` (47: vectors 253–248, 225–221, 174, 158–105 → `0xd7d2c…0xd9486`) — the two interrupt controllers' handler sets; the next step is to map vector numbers to the FR60 peripheral list (serial RX vectors) |
| I/O map | EXECUTED (write census) | ports `0x0–0x1f`, `0x400–0x4d8`, `0x4a0–0x4b4`, `0x4c0–0x4ce`; clock `0x510–0x51a`; timers `0x190–0x198`, `0x1a8/0x1ac`; two serial blocks `0x60–0x66` and `0x74–0x7a`; `0xd0–0xd3`, `0xf0–0xf6`, `0xf52–0xfd2` (high I/O) — consistent with an FR60 single-chip MCU (INFERRED) |

## 4. Item 3 — `[USR_DAT_CLEAR]` with the host UI session (EXECUTED, `_m56q2`)

| step | evidence | finding |
|---|---|---|
| with the host UI-session request | EXECUTED | the legacy host step creates the screen session (task 66, `session_by_firmware` after the request) and the trigger file is read as in M55, but **still no store operation, slot, save, item write or ROM-space write**; the shooting guide is drawn twice (34 M and 49.8 M, the session's re-presentation) and the session ends waiting on its flag 113 |
| reading | INFERRED | the ModeSet action dispatch is not reached by either the normal branch or the host UI session: M19's path ran the script engine by calling the service command's handler directly (`p3ntax_script.py`, a pre-kernel harness).  Exercising `[USR_DAT_CLEAR]` therefore needs that direct call inside the kernel pipeline (a host step on the service command object) — a persistence-writing action by the atlas' tag, observe-only in the private overlay; prepared but not run in M56 |
| the mask bits | STATIC (unchanged) | `0x105ec486`'s bit positions stay undecoded |

## 5. The footage card (EXECUTED, `_m56f1`)

The eight files from the camera (`DCIM/100_0220/K5II5938.JPG … K5II5944.AVI`, 151 MB) are served from a 1 GB FAT16 card built by the
extended builder (directory clusters for `DCIM` and `100_0220`, 296 323 sectors held, every chain verified by an independent FAT walk).

| step | evidence | finding |
|---|---|---|
| power-on with images present | EXECUTED (`_m56f1`) | the firmware reads the boot sector, both FATs (lba 1, 65, 129, 193 — the FAT's used part, 53 sectors at the end), the root directory (491) and the **`DCIM` directory cluster (523)**; it does **not** open `100_0220` nor any image at power-on (60 M budget); the guide display "Program / Automatic Exposure" appears as with an empty card |
| what this means | INFERRED | the image enumeration happens on entry to playback (or on the status screen's remaining-shots count); both need the playback key or the status-screen wake — found by the sweeps (§5b) and tested with the footage (§5c) |

## 5b. The unnamed switch codes (EXECUTED, `_m56k1`–`_m56k3`, clean card)

35 sub-CPU switch codes had never been pressed.  Three sweeps pressed them one at a time (150 ms, every 3 s from 43 s, shooting
mode, display asleep) with the page-flip observer:

| sweep | codes (time) | screen effect |
|---|---|---|
| `_m56k1` | 0x02 (43 s), 0x03, 0x04, 0x08, 0x09, 0x0a (58 s), 0x0b (61 s), 0x0c … 0x10 | nothing until 58 s: display off at 58.1 s, on at 60.5 s, **"No image"** drawn at 61.0 s — the playback screen on an empty card; the press at 58 s is **0x0a** (0x0b follows at 61.0 s, coincident with the draw) — resolved with the footage card (§5c) |
| `_m56k2` | 0x15 (43 s), 0x16 (46 s), 0x17, 0x18, 0x19 (55 s), 0x1a, 0x1b (61 s) … 0x20 (76 s) | 0x16: display off at 46.1 s, status screen at 48.7 s and 51.7 s; 0x19: off at 55.2 s, status screen at 57.7 / 58.0 s; 0x1b–0x20: the status screen re-presented 3 s after each press (60.5 … 72.5 s) — status-screen wake / refresh keys (INFO-class), no new screen |
| `_m56k3` | 0x21 (43 s), 0x22 (46 s), 0x23 … 0x2b (73 s) | **0x22: display off at 46.1 s and it stays off**; no later key draws anything — a main-switch / power-class position (the camera parks), UNKNOWN which |

## 5c. Playback with the footage (EXECUTED, `_m56f3`, `_m56f2`)

| run | key | result |
|---|---|---|
| `_m56f3` | **0x0b** at 43 s, RIGHT at 52 / 58 s | not playback: a "Bright / Cancel Check OK" overlay (the Custom Image selector) at 55–61 s; the card is not touched beyond the DCIM cluster — so the "No image" screen of sweep 1 belongs to **0x0a** |
| `_m56f2` | **0x0a** at 43 s, RIGHT at 52 / 58 s, LEFT at 64 s, DOWN at 70 / 76 s | **the playback path runs on the real files**: the firmware reads the `100_0220` directory cluster (lba 555), then the **newest file, `K5II5944.AVI`** — its first sectors (202987–202994: the RIFF header), a 756-sector block from 203120 (the first frames / thumbnail) and the sectors at its end (296900–296902: the `idx1` index) — 45 sector reads in all, no trap; **nothing is drawn** within 100 M instructions (987 s of host time) — not a hardware wait: at the end task 20 (priority 14, `0x10689bd8` / `0x105217e2`: unpacking 16-bit samples with masks and shifts, table building with hal calls) is still computing in full time slices while the playback workers 66/67 sit READY behind it — a long software job on the AVI (its first frame or index) that the interpreter has not finished; a 260 M run (`_m56f6`) is left running.  The DCF rule (show the last file) is visible; the JPEG/RAW path is tested with cards whose newest file is a still (`_m56f4`, `_m56f5`, §5d) | |

### 5d. Stills (EXECUTED, `_m56f4` JPEG-only card, `_m56f5` card without the video)

| run | newest file | reads | screen | end state |
|---|---|---|---|---|
| `_m56f4` (PLAY, then LEFT 60 s, RIGHT 70 s) | `K5II5942.JPG` (12.3 MB) | the folder, then **6 sector reads inside the JPEG** (its EXIF / thumbnail head); no other image | nothing drawn | every task waiting: the display manager 58 on flag 89 bit 1, task 45 on flag 62 bit 1 (the display device event of M28/M29's family), task 50 on flag 71 bit 9, the session workers 62/63 on flags 104/105 — a **completion the host does not provide** (the image decoder / image unit), not a software job |
| `_m56f5` (PLAY) | `K5II5943.PEF` (22.5 MB) | the folder, then **5 sector reads inside the PEF** (its TIFF header) | nothing drawn | identical waits |

So the still path differs from the video path: the video keeps task 20 computing, the stills park on a hardware completion.  The
flags 62 / 71 are the handle for the decoder model (M57 #1): their producers are ROM sites the atlas lists, and the data the firmware
read (the JPEG's APP1 / thumbnail region, the PEF's IFDs) is what the model has to "decode" — in the observe-only spirit the model can
signal completion with the buffer untouched and let the firmware draw the metadata pages.

## 6. Runs

| tag | purpose | key knobs |
|---|---|---|
| `_m56r1` | Rec menu; byte 9 then byte 10 stepped +1 six times each (0xff → 0 → 1 … 5) | `P3NTAX_DIAL_SCRIPT`, `P3NTAX_EDGE_REPORTS=1`, `P3NTAX_M52_BLOCKS=1`, budget 85 M |
| `_m56r2` | the same with −1 steps (0xfe … 0xf9) | as above |
| `_m56r3` | Date Adjustment editor (M48 path), DOWN to the Date line, then byte 9 / byte 10 steps | key script to 57.5 s, dial script 60–82.5 s, budget 95 M |
| `_m56q2` | `[USR_DAT_CLEAR]` card with the host UI-session request enabled (no `P3NTAX_NO_UI_REQUEST`) | `P3NTAX_CARD_DIR=virtual_card_usrclr`, budget 60 M |
| `_m56f1` | boot with the footage card (`test_footage/DCIM/100_0220`: 3 JPG, 2 DNG, 1 PEF, 1 AVI, 151 MB) | `P3NTAX_CARD_DIR=…/test_footage`, budget 60 M |

All variables literal; 0 tracebacks; suite 120/120 (R53a dial law, R53b reset token with the UI session, R53c footage boot, R53d switch-code sweeps, R53e AVI playback reads, R53f still playback waits).
