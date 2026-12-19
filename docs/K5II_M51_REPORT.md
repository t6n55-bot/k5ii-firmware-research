# K5II — M51: the power-off sequence to its end; the sealed settings block across a reset; the 0x46 report's decoder; the sub-CPU round trips

> **Correction (M52, 2026-11-15):** the "ROM default block `0x10004000`" copied over the RAM master at 0.8 M is the firmware's **flash settings sector**, read back at every boot (the update image carries factory defaults there); the retained-RAM hypothesis is withdrawn, the power-off *does* save (into flash, through RAM-resident NOR primitives — observed as command bytes in the emulator's private overlay), and the emulated power cycle works with the master image placed in the overlay at `0x10004000`.  See `K5II_M52_REPORT.md`.


PENTAX K-5 II v1.04, main image sha256 `c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c`. Offline only.
Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. 2026-11-15. Items 1–3 of `K5II_M51_RESEARCH_BACKLOG.md`.
Investigation notes: `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §38.  Tools: `p3ntax_m50.py` (slot 0x28 observer, master dump,
settings-image restore), `p3ntax_m49.py` (wider builder log), `p3ntax_hwmodels.py` (immediate-reply rules).  Observe-only; every
run's host steps checked; the only new host actions are RECONSTRUCTED device answers and, in the power-cycle run, a RAM block
restored before the boot task.

## 1. Result in one paragraph

**Item 1.**  The power-off sequence has no missing step after all: once the controller has requested the power-off it calls the
power manager's **command 0x70 wrapper every 8 ms in an endless loop** (`0x1061cf3e`: send `0x105d1b20 → 0x10498af4`, `dly_tsk(8)`,
branch back; callers `0x105e5cf4` / `0x105e6102` = the controller's power-off states) while driving GPIO port 0x5ae low — it is waiting
for the sub-CPU to cut the main CPU's power, and no reply content ends the loop (replies with payload 1 or 0xff change nothing but the
frame count).  The virtual card's slot 0x28 call is not a write: its buffer is a 64-byte descriptor (`a0000000 8023e374 c0458a80
00000001 …`, the controller's object and callbacks) — a power-off notification to the media service (INFERRED), answered 1 by the model
now.  So **nothing in the power-off sequence writes a storage device**; the settings master block is sealed in RAM (header words
+0x54 = 62483, +0x58 = 62476, +0x5c = 0x4000) and the camera waits for the power to vanish.  Persistence can therefore only be RAM
retention (the K-5 II's backup-powered static RAM), which the **power-cycle experiment** tests: the sealed block dumped from the
power-off run is restored before the boot task of a fresh power-on, with the host marker step disabled.  **The retained block does not survive the boot:** the firmware's boot task copies the ROM default block `0x10004000` over `0xc005a790`
(`0x104895bc`, 8 instructions, 0x1994 bytes, at 0.8 M, together with the per-id default initialisation `0x104886d0` — 689 writes), so at the
startup classification the three "set" flags read 0xffffffff again and the camera enters **Initial Setting** (mode 0x3000a, the language
page) exactly as every run without the host marker step does; the only validity test of the boot (`0x104880c0`: markers at the block's
head and at +0x1990) is applied to the **ROM image**, not to the RAM block.  Whether that reset is conditional on the power-on cause (the
sub-CPU's report 0x58, absent in the model; M27 probed causes 0/1/2/4) or on another signal is M52's first item; a 16 KB restore of the
region clobbered live objects and faulted the boot (`_m51pc3`), so the object header plus the 0x1994-byte block is the right unit.  The three
header words are **not a checksum**: the block's validity test (`0x104880c0`, STATIC) is only the pair of markers `0xa55a5aa5` at
the block's head and at +0x1990, and the words are plain arguments stored by the setters `0x104881e0/ee/fe` through `0x1048d2fc`
(18 instructions, called from the controller's `0x105e757a` / `0x105e760e`), written to both the working copy and the master; byte
sums, 16/32-bit sums and the common CRC-16s over every range of the block exactly as sealed match neither 62483 nor 62476 — their
meaning is the **card's statistics**: the controller obtains the values from the media service (`0x1055e1a4`, next to the slot 0x28 caller)
before calling the seal routine, and they fit the virtual card exactly — 62 483 and 62 476 free clusters out of its 62 498, and 16 384 =
the cluster size (32 sectors × 512) — so the firmware records the card state in the settings block at power-off (the next boot's
remaining-shots count), INFERRED from the numbers.  The backup object itself sits at `0xc005a770`: a 0x20-byte header copied from ROM
`0x100700a0` at every boot, then the 0x1994-byte block at +0x20 (`0xc005a790`); the ROM default block is at `0x10004000` and the
boot-time validity test runs on it (`0x1048959e`, task 1, 0.8 M), not on the RAM block.  **Item 3.**  The 1-byte acknowledgement does **not** complete the power manager's request:
with the model echoing the command byte in every 1-byte reply (`P3NTAX_SUB_ACK_ECHO=1`) and no message rule, the display manager still
blocks on semaphore 12 — the completion needs the **message 0x45** (the descriptor table `0x1077babc` = (command, reply size class);
M50's wording corrected).  With the message rule no task waits on any semaphore at the end of a menu-close or power-off run; before it,
only the display manager (semaphore 12) did — the census finds no second hidden round trip.  The 52 link command functions all carry
a descriptor table of the same shape (`0x1077e90c`, `0x1077e910`, `0x1077e914` … = (command, size class) pairs: 0x70 → class 4, 0x71
→ 0, 0x73 → 2, 0x74 → 3, 0x75 → 0xff, 0x76 → 4, 0x78–0x7b → 1, 0x7d/0x7e → 2, 0x80/0x81 → 0, 0x82/0x83 → 0xff).  **Item 2.**  The record
builder has two halves: `0x104b7cee..` reads the unpacked 0x46 block (offsets 0–2, 8–39) and the five pad pins, `0x104b7f40..0x104b8300`
writes record bytes 12–16 from ROM tables `0x1077c068/70/88`, `0x1077bf58` and a **three-deep record history** (`0xc0454f88`, `+0x11`,
`+0x22`); bytes 12–14 are constant here (15, 8, 0), 15–16 follow the payload as M50 found.  The dial fields are still not located
inside the 91 bytes; the data flow of the second half (or the sub-CPU firmware in the update file) is M52's first step.  Tests
R48a/b/c; suite 105/105.

## 2. What was established

| item | label | fact |
|---|---|---|
| the power-cut loop | STATIC + EXECUTED (`_m50cp4`, `_m51q1/q2`) | `0x1061cf3e` (11 instructions): call `0x105d1b20` (→ `0x10498af4`, command 0x70, reply class 4 = 48 bytes), `0x101f5780(8)` (8 ms delay), branch back; entered from the controller's power-off states `0x105e5cf4` / `0x105e6102`; 1 286–1 436 frames to the budget; replies 0x70 + payload 1 or 0xff: no change; GPIO 0x5ae driven low (0xf8/0xfc/0xfa/0xfe) by the controller through the hal pin writers |
| slot 0x28 | EXECUTED (`_m51p`) | `0x1055e1d4(card, 0, 1, 0x8023e34c)` once, at 71.51 M; the buffer begins `a0 00 00 00 80 23 e3 74 c0 45 8a 80 00 00 00 01 c0 45 8a 8c 00 00 00 03 …` (descriptor with the controller object `0xc0458a80` and callbacks `0x1055e1d4`, `0x105e78c8`, `0x105e6108`, `0x105e584c`, `0x105e510e`); no sector read or write follows; the model now answers 1 (RECONSTRUCTED) |
| what the sequence writes | EXECUTED | RAM only: the master block's header words by the settings module (`0x104881e0..fe` ← `0x1048d2fc`, task 59), id 0x47 cleared, allocator / display / kernel statics; I/O: the sub-CPU link and the LCD panel's serial line (port 0x3e3) |
| the sealed block | EXECUTED (`m50_master_m51q1.bin`) | words +0 / +8 / +0xc / +0x10 / +0x18 / +0x1c / +0x20 = `0xa55a5aa5`, +0x14 / +0x24..+0x34 = `0xffffffff`, +0x38 `IMGP`, +0x40 `_IGP` (folder / file-name prefixes), +0x54 62483, +0x58 62476, +0x5c 0x4000; 1 865 non-zero bytes of 0x1994 |
| power cycle | EXECUTED (`_m51pc`, `_m51pc4`, `_m51pc5`) | the sealed block (markers at +0, +8/+0xc/+0x10, +0x1990; the ★★ byte) restored before the boot task, host markers off: at 0.8 M task 1 writes the block from the ROM defaults (`0x104895bc` 182 writes, `0x104886d0` 483 writes, the flag words `+8/+0xc/+0x10` ← 0xffffffff at `0x104895bc`); classification at 29.75 M sees inline and backing flags 0xffffffff → mode 0x3000a, "Initial Setting / English" at 40.35 M; the 16 KB restore (`_m51pc3`) faulted the boot task (console: Handshake NG, Packet CMD Error) |
| 1-byte acknowledgement | EXECUTED (`_m51c7`) | `P3NTAX_SUB_ACK_ECHO=1` alone: no `sig_sem(12)`, the manager blocks at 44.05 M as before — the request completes on the message, not on the echo |
| census | EXECUTED (`_m50c6`, `_m50cp4`, `_m47z`) | tasks waiting on a semaphore at the end: none with the message rule; the display manager on semaphore 12 without it; the only other semaphore waits of a run (task 9 on 18 at 4.12 M, task 48 on 50 at 4.22 M) are satisfied at boot |
| descriptor tables | STATIC | 52 command functions, every one referencing a (command, size class) table in ROM 0x1077e90c–0x1077f031 (shared, overlapping windows); the power manager's own table `0x1077babc` = (0x45, 0), (0x50, 1) |
| builder, second half | EXECUTED (`_m51i`) | record bytes 12–17 written at `0x104b7f6e`, `0x104b7fe2`, `0x104b8164`, `0x104b817c`, `0x104b8270`, `0x104b8292`; reads: ROM `0x1077c068` (9), `0x1077c070` (10), `0x1077c088` (1), `0x1077bf58` (1), the record `0xc0454f88` and its two predecessors `+0x11`, `+0x22`, stack `0x8022dbxx` |

## 3. Runs

Literal environment `P3NTAX_EDGE_REPORTS=1 P3NTAX_CARD_DIR=virtual_card_clean P3NTAX_NO_UI_REQUEST=1`, `P3NTAX_SUB_REPLY_MSGS="0x45>0x45:0"`
unless stated; MENU at 39 000 ms, the JPEG Quality change at 43–49 s where the power-off is studied: `_m51p` (slot 0x28 observer, request
log from 70.5 M, I/O 70–82 M), `_m51q1` / `_m51q2` (replies to 0x70 with payload 1 / 0xff; master dump), `_m51q3` (16 KB dump), `_m51c7`
(menu close with the acknowledgement echo only), `_m51i` / `_m51i2` (payload i with the builder log over 0x104b7000–0x104b9000 / the RAM
region), `_m51pc` / `_m51pc4` / `_m51pc5` (power-on with the sealed block restored, `P3NTAX_MARKERS=` empty, MENU at 39 s; the watch excludes the
host's own restore writes from `_m51pc5` on), `_m51bt` (boot function trace of task 1 from 0.78 M: its 1 500-entry cap filled inside an
unrelated loop before the settings code at 0.80 M — the reset's trigger stays for M52).  5–11 min each, 0 tracebacks.
Changes outside the modules: `SubCpuModel` immediate-reply rules (`P3NTAX_SUB_REPLY_FRAMES`, `P3NTAX_SUB_ACK_ECHO`), the card's slot
0x28 observer (`P3NTAX_CARD_SLOT28`), all inert unless set; the runner's host steps record each.  RTOS suite 105/105,
emulator 34/34, atlas 91/91.
