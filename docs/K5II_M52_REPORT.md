# K5II — M52: where the settings really live (the flash settings sector), the 0x46 report's field map, the sub-CPU firmware decoded

> **Correction (M53, 2026-11-16):** the builder's five-slot loop and `0x104b863e` handle the four-way pad's edges, not the dials; record byte 15 = payload byte 1 >> 4 (not a clamp); the decoded FM3 image serves the main's power-on commands and 0x73/0x7d but not 0x70/0x45/0x50 — the K-5 II has a second link partner.  See `K5II_M53_REPORT.md`.


Scope: items 1–3 of `K5II_M52_RESEARCH_BACKLOG.md`.  OFFLINE ONLY: original firmware images, private emulated memory, no physical
camera write, no flash, no installable modified firmware.  Observe-only on persistence: the emulator's private ROM overlay receives
the firmware's own flash-program attempts; nothing is modelled as a successful device write.  Evidence labels: EXECUTED (original
firmware code ran in the emulator), STATIC (read from the ROM), RECONSTRUCTED (host-provided data or event), INFERRED, UNKNOWN.
Module: `interfaces-branch/tools/p3ntax_m52.py` (on top of `p3ntax_m50.py`; observers only).  Tests: R49a–c in `p3ntax_rtos_tests.py`.

## 1. Result in one paragraph

M51's reading was wrong in one decisive place and M52 corrects it.  The "ROM default block `0x10004000`" that the boot task copies
over the RAM master `0xc005a790` is not a default: it is the **settings sector of the firmware's NOR flash**, read back at every boot
(validity = the marker word `0xa55a5aa5`; if it is missing the true factory defaults at `0x10008a80` are copied instead).  The update
file carries factory defaults in that sector, so the emulated camera boots into Initial Setting (whether the updater rewrites that
sector on a real camera is UNKNOWN — not examined here).  The firmware
persists settings by rewriting flash: a staging copy of the flash block at `0xc003cf20` (8 KB in the observed save; the buffer takes up to 64 KB), the block written into it, and a commit that
compares, takes the kernel lock, and calls **RAM-resident erase/program primitives** (`0xc0000776 / 0xc0000794 / 0xc00008f8 /
0xc000094a`) with a write-protect pin on I/O port `0x3e3`.  72 further 0x20–0x6000-byte settings items load the same way from a second
region at `0x10070000` (blank in the update image: all 72 fell back to their ROM defaults at boot, EXECUTED).  At power-off the controller does save: it loads the 8 KB flash block into the staging RAM, writes the master over it and commits — in the emulator the erase's NOR command bytes land in the private ROM overlay, the data-poll fails and the program step is skipped (EXECUTED, §2.3).
The emulated power cycle works: the master block from a power-off run, placed in the emulator's flash sector, is read back by the next boot and the camera comes up in shooting mode with the changed setting, no host marker step (EXECUTED, §2.4).  For the 0x46 report, payload byte 0 must be 0 for the report to be accepted, and its eight non-switch fields are payload bytes 17–24 (unpacked by a field table into a sparse structure and republished to listeners); which of them are the e-dial counts is tested by pulsing them with the Date editor open (§3).  The last 256 KiB of the update file is the sub-CPU firmware, mangled with the container's own
offset-keyed XOR (IV at the section's `+0x3ff80`): decoded (STATIC) it is a Cortex-M image for the "KB536" sub-CPU (FM3-class
peripherals) with shake-reduction/hall services, EEPROM parameter strings and a 16-byte CSIO frame engine on MFS channel 4 — the
other end of the CPUCOM link.

## 2. Item 1 — the settings store manager and the two flash sectors (STATIC + EXECUTED)

### 2.1 The boot-time "reset" is a read-back from flash

| step | evidence | finding |
|---|---|---|
| who calls `0x104895bc` | EXECUTED (`_m52a`, `_m52b`) | no direct call site exists (atlas); the address sits in the vtable `0x1077a2e0` (8-byte slots: this-adjust halfword + function) of a store class; at 0.8 M the boot task (`0x10481cf8 → 0x10482800 → 0x104821f6 → 0x1048a862 → 0x1048b25e`, the settings manager's init) calls `0x1048b41a` on the manager `0xc0405e60`, which calls the manager's first store (`0xc005c130`) slot +0x10 (validity, `0x1048958e → 0x104880b2`: word at `0x10004000` == `0xa55a5aa5` and the word at +0x1990) and then slot +0x38 (`0x104895bc`: copy `0x10004000 → 0xc005a790`, 0x1994 bytes) or, if invalid, slot +0x30 (`0x104895a2`: copy `0x10008a80 → 0xc005a790`).  Flag byte manager+0x178 records which. |
| the store class | STATIC | slots: +0x10 validity, +0x30 factory-default copy, +0x38 **flash read-back**, +0x40 RAM address (`0xc005a790`), +0x48 **flash address (`0x10004000`)**, +0x50 size in halfwords (`0xcca` = 0x1994 / 2) — the triple used by the save routine below.  The two source blocks `0x10004000` and `0x10008a80` are byte-identical in the update image (factory state). |
| the other two stores | EXECUTED (`_m52b`) | manager +0xc (vtable `0x107a2c64`): `0x10002000 → 0xc006c774` (0x90 bytes); manager +0x10 (vtable `0x107ca634`): `0x10003000 → 0xc006e36c` (0x7f4 bytes); same validity/read-back/fallback pattern (fallbacks at `0x1062d7a0` / `0x106c85e0` read the same ROM blocks: both were "valid" in the image). |
| the 72 items | EXECUTED (`_m52c`) | `0x1048bb36` walks the manager's item table (+0x14, 89 slots, via `0x1048b8b0`; index 0x38 skipped): per item slot +0x18 (validity of the flash copy at `0x10070000 + …`) → +0x38 (read back) else +0x30 (ROM default `0x10008000 + …`).  **All 72 took the default branch**: their flash words are `0xffffffff` in the update image (table in the appendix; sizes 0x20–0x6000, two 64 KB items at `0x10090000 → 0xc00f0000` and `0x10040000 → 0xc01669c0`). |

### 2.2 The save path (STATIC; EXECUTED where stated)

| routine | role |
|---|---|
| `0x1048b478` | **save the master block**: store-1 slots +0x48/+0x40/+0x50 → `0x10482f5c(dev, 0x10004000, 0xc005a790, 0xcca)` under the manager lock `0x104b8ec4` and the write-protect helper `0x1048cbd6` |
| `0x1048bd6e` / `0x1048c82c` | save all items (0..0x2e, 0x4d, 0x4e, 0x55, 0x39 …) / save one item: `0x10483078` begin (sector `0x10070000` → staging), per item `0x10483148(dev, flash, ram, size)`, `0x104830a8` end → commit |
| `0x10482f5c` | begin+write+commit for one block: `0x104831f6` copies the sector base into the staging buffer `0xc003cf20` (halfwords), the block is written at its offset, `0x10483240` commits |
| `0x10483240` | commit: `0x104832bc` compares staging and flash (returns 3 = differs); kernel lock pair `0x100fd6c8/0x100fc4f0` (INT #0x40); `0xc00008f8` → `0xc0000776` (erase) → `0xc0000794(flash, staging, size)` (program) → `0xc000094a` — **RAM-resident flash primitives** (the NOR command sequences `0x555/0x2aa` live in the boot ROM `0x100f0aa8–0x100f0ad6`, `0x100f262c–0x100f26cc`, callable only from RAM while the flash is being programmed) |
| `0x1048cbd6` | I/O port `0x3e3`: bit 2 set, bit 0 set (r5 = 1) or bits 0/1 cleared (r5 = 0) around every save — the flash write-protect / enable pin (INFERRED) |
| `0x105ec486` | the controller's **store-operations dispatcher** (object +0x9c, a bit mask): bit → `0x1048b3e2` (factory reset: slot +0x30), `0x1048b3fe` (re-read flash), `0x1048b41a` (init), `0x1048bd6e` (save all items), `0x1048fb18 + 0x1048b478` (**save master**), `0x1048c810`, `0x1048c5ee`, `0x1048c746`, …; called from the controller's transition code `0x105e6226` and from the power manager `0x105d1e96`; the service script / dev menu reach `0x1048c82c` |

### 2.3 What the emulator saw at power-off (EXECUTED, `_m52e`)

The M51 power-off scenario (MENU → LEFT ×2 → OK → DOWN → OK = JPEG Quality changed, then the 1-minute auto power-off; sub-CPU
message rule `0x45>0x45:0`, frame rule `0x70>1`) re-run with the save-chain observers (`_m52e`, `_m52e2`):

| step | evidence | finding |
|---|---|---|
| the save runs | EXECUTED | at 71.56 M, in the controller task 59, inside the power-off transition: `0x10482f5c(dev 0xc0405600, 0x10004000, 0xc005a790, 0xcca)` → `0x104831f6` loads the 8 KB flash block `0x10004000` (0x1000 halfwords) into the staging RAM `0xc003cf20` (writers `0x1048320e/16/24`, 4 000 halfword stores), the master block is written over it, `0x10483240` commits; then (71.61 M) the two small stores: begin `0x10483078(dev, 0x10002000)`, write-item `0x10002000 ← 0xc006c774` (0x48 halfwords) and `0x10003000 ← 0xc006e36c` (0x3fa halfwords), end, commit `0x10002000` |
| what the commit did | EXECUTED (sector dump `m52_sector0_m52e2.bin`) | the compare found the RAM master different from the flash copy (the changed quality byte); the RAM-resident primitives are present (`0xc0000776` = `17 81 17 08 …`, installed by `0x100f253c` at the end of the manager init: 0x34c bytes from ROM `0x100f259c`); the erase routine wrote the NOR command sequence **into the emulator's private ROM overlay**: `0x10000aaa ← 0xaa, 0x10000554 ← 0x55, 0x10000aaa ← 0x80, 0xaa, 0x10000554 ← 0x55`, then the sector-erase command `0x30` at `0x10004000` — the dump shows `+0xaaa = 00f0` (the final reset command `0xf0`), `+0x554 = 0055`, `+0x4000 = 0030 5aa5 …` (the command byte over the marker's upper half) |
| how it ended | EXECUTED | the data-poll `0x100f2676` read back `0x0030` (DQ7 ≠ expected, DQ5 set → "timeout"), issued the reset command and returned failure; `0xc0000776` returned 1, the commit skipped the program step (`0xc0000794` never ran — no data words in the ROM space), returned the error, and the controller went on: stores 2/3 (same outcome), card slot 0x28 notification, the endless command-0x70 loop (1 273 frames, as M51) |
| boundary | — | nothing left the emulator: a real camera at this point erases and re-programs the 8 KB block (`0x10004000–0x10005fff`) with the master; the host never models a successful erase (the overlay keeps the command byte, which is why a run cannot "save and reboot" by itself — the power cycle below uses a host-placed image instead) |

### 2.4 The emulated power cycle (EXECUTED, `_m52g`)

| step | evidence | finding |
|---|---|---|
| the image | RECONSTRUCTED | M51's master block dumped at the end of a power-off run (`m51_image_q3_from770.bin` +0x20, 0x1994 bytes: markers at +0/+8/+0xc/+0x10/+0x1990, JPEG Quality byte +0x470 = 1; 534 bytes differ from the update image's sector) written into the emulator's ROM overlay at `0x10004000` before the boot task (`P3NTAX_M52_FLASH_IMAGE`, host step "settings sector image (emulated flash)"); **no host marker step** (`P3NTAX_MARKERS=` empty) |
| the boot | EXECUTED (`_m52g`, `_m52g2`) | 0.8 M: the validity slot reads `0xa55a5aa5` at `0x10004000` and `+0x1990`, the read-back slot copies the image into the RAM master; 29.3 M: the controller's classification sees the three "set" flags valid (inline and backing) → mode `0x30001`; 34 M: the guide display "Program / Automatic Exposure" (`K5II_M52_power_cycle_guide_display_from_flash_image.png`); the RAM master's +0x470 = 1 (the quality chosen in the previous life); the auto-off-off path differs in instruction count from a defaults boot (3 754 445 vs 4 193 814 at the same host step) because the Initial-Setting branch is skipped |
| meaning | — | the **emulated power cycle** is complete: power-off dumps the master the firmware tried to commit, the next power-on reads it from the (host-placed) flash image through the firmware's own path.  What is not emulated is the flash chip's erase/program behaviour — by design (observe-only) |

## 3. Item 2 — the 0x46 report's field map (EXECUTED, `_m52d`, `_m52f`)

Runs `_m52d`, `_m52f`, `_m52h` open the Date Adjustment editor by the M48 key path (MENU, RIGHT ×6, DOWN ×2, OK; the editor is on
plane A at 57.5 s: `K5II_M52_date_editor_open_during_0x46_sweep.png`) and post sub-CPU reports 0x46 while it is open (RECONSTRUCTED
reports; everything that happens to them is original code).

| step | evidence | finding |
|---|---|---|
| a report with payload byte 0 = 0xff | EXECUTED (`_m52d`, `_m52f`: bytes 0–16 = 0xff, 17–90 = i) | **rejected**: nothing but the 11-byte switch image (offsets 0–10) is written; the builder's copy of the report stays zero beyond offset 10 — byte 0 of the 0x46 payload is a type/index field that must be 0 (M50's sweep had byte 0 = 0 by chance) |
| a report with byte 0 = 0 | EXECUTED (`_m52h`: 0=0, 1–16 = 0xff, 17–90 = i; then all zero; then byte 0 = 1) | **accepted**: the input task's builder copies the whole payload into its block `0xc0455108` (offset = payload index, writer `0x104b7ea6`), and the message handler unpacks **eight fields = payload bytes 17–24** through its field table into a sparse structure (`0xc0413b8e` +0/+1/+2/+5/+13/+19/+26/+32 — the same shape appears inside the block at offsets 26/27/28/31/39/45/52/58, writers `0x10496866/6c/72`) and republishes them as a 13-byte image at `0xc0424202` / `0xc04044d6` (order: bytes 26–29 then 17–25 of the payload; a 0xff-interleaved copy at `0xc04242ad`); payload bytes 25–90 reach the block copy only — no listener |
| what the builder reads | STATIC (M51) + EXECUTED | the builder's first half reads block offsets 0–2 and 8–39 — i.e. the switch bytes 1–12 and the eight unpacked fields — and the second half derives record bytes 12–16 from them (byte 15 = clamp(payload byte 1, 0, 15), byte 16 = a 0xff test; M51) |
| byte 0 = 1 | EXECUTED (`_m52h`, 64 s) | accepted like 0 (the fields were unpacked again); the meaning of the index is UNKNOWN |

**Single-field pulses (EXECUTED, `_m52i`):** with the editor open, each of the payload bytes 17–24 was set to 1 for 2 s and back to 0,
then bytes 17 and 18 to 0xff (20 reports, 58–96 s, all delivered with byte 0 = 0).  **No page flip followed any of them**: the editor
did not redraw, so none of the eight fields is read as a dial *event* by the editor.  Together with M51 (record byte 15 =
clamp(payload byte 1, 0, 15), byte 16 = a 0xff test of a second field) this points at the dial counters being **payload byte 1** (a
4-bit position counter) and a second switch-image byte, both inside bytes 1–16, with a dial event = a change of the counter between
two consecutive reports (the three-record history of the builder's second half).  **Counter stepping (EXECUTED, `_m52j`):** 16 reports with byte 0 = 0 stepped payload byte 1 through 0 → 1 → 2 → 3 → 2 → 1 → 0, then byte 2
through 0 → 1 → 2 → 1 → 0, then the high nibbles (byte 1 = 0x10, 0x20; byte 2 = 0x10), every 2 s from 58 s with the editor open.
**Again no page flip**: the Date editor did not react.  So within M52 the e-dial events are **not reproduced** by changing any single
0x46 field while the Date Adjustment editor shows its first line; the field map above is established, the dial identity is not (it
may require a different editor state — M48 found RIGHT drew nothing and UP showed a "Cancel OK" hint — or the dial may travel in the
periodic 0x41 switch image rather than in 0x46).  Carried to M53 #1 with these two tests as the first steps.

## 4. Item 3 — the sub-CPU firmware (STATIC)

| step | finding |
|---|---|
| where | the update file's last 256 KiB (`0xa80000..0xac0000`), left untouched by the container tool (`ptxfwtool` demangles only up to `0xa80000`); entropy 7.9 bits/byte, no strings |
| the mangling | the container's own scheme (`mangle_blocks`: 32-word key from a 16-byte IV, XOR with `key[i] − offset` per 128-byte block, big-endian) — recognisable from the "AaTOOu / BaTOPu / …" ladders every 0x100 bytes (the key's byte 1 decrementing over constant 0xff padding); the IV is the 16 bytes at the section's `+0x3ff80` (`53576161 544b6f75 48490000 00000000`), data from `+0`, length `0x3ff80`; the plaintext footer carries "Copyright (C) PENTAX RICOH IMAGING COMPANY,LTD. PENTAX K-5 II" |
| the image | a Cortex-M vector table (initial SP `0x200037b8`, reset `0x231`, Keil-style startup: SystemInit then main), 0x17000 bytes of code and data, 0xff beyond, one more code block at `+0x30000`; literal pool: SRAM `0x1fffxxxx`/`0x2000xxxx`, peripherals `0x4002xxxx–0x4003xxxx`, bit-band `0x427xxxxx` — an FM3-class (Fujitsu MB9x) MCU, consistent with the PCB atlas |
| what it is | debug strings: "KB536-CPU. FW-Ver %02d.%02d.%02d.%02d", "MSHS:Lo in TxRx", "TxRx %02X R", "PH-ON." / "PH-OFF !!!", "CPU-VER", SrService / AhService (shake reduction, hall sensors), "ee_*" EEPROM parameters (gyro/hall offsets, "ee_anaswofftime"), accelerometer, GPS data, dust removal — the sub-CPU owns SR, sensors and the EEPROM |
| the link | `0x9e2`: a polled CSIO block transfer on MFS channel 4 (data register `0x40038408`, status via bit-band `0x42708xxx`), always called with length 0x10 — the 16-byte CPUCOM frame; its callers (`0xae2 … 0x1464`) form the frame engine, whose immediates include the message bytes `0x41 0x4e 0x53 0x59 0x5b` and the command `0x70` (power cut) |
| the reply contents | UNKNOWN still: the message-length table (`0x40`:5 … `0x5e`:11) is not stored as a plain array; the `0x45` / `0x50` builders were not isolated in this pass (the format strings are reached through tables, not literals) — M53 |

Derived material (scratch, not in the repository): `subcpu_section_demangled.bin`, `subcpu_dis.txt` (llvm-objdump, thumbv7m), `subcpu_strings.txt`.  The decode is reproducible from `demangle.py` (IV offset `0x3ff80`).

## 5. Corrections to earlier milestones

* M51 §2 / `K5II_M51_REPORT.md`: "the boot task copies the ROM default block over the retained block" → the copy is the **read-back of the settings sector** `0x10004000`; the retained-RAM hypothesis is withdrawn (RAM is not the persistence medium; flash is).  The "backup object header" `0xc005a770` is settings item 4 (flash `0x100700a0`, 0x20 bytes).
* M51 "no storage device write anywhere at power-off": true for I/O-space writes; the flash path writes **through the ROM address space** and the RAM staging buffer — see §2.3.
* M49/M51 "ROM default block `0x10004000`" → "settings sector (factory defaults in the update image)"; "`0x10008a80` second block" = the factory defaults.

## 6. Runs

| tag | purpose | key knobs |
|---|---|---|
| `_m52a`, `_m52b`, `_m52c` | boot capture: store-class slots, manager init, item loop | `P3NTAX_PHASE_BUDGET=2000000/300000`, `P3NTAX_NO_UI_REQUEST=1 P3NTAX_EDGE_REPORTS=1 P3NTAX_AUTO_OFF_OFF=1` |
| `_m52d`, `_m52f` | Date editor + 0x46 sweep (byte 0 = 0xff) | M48 i4 key script to OK at 55 s, idle to 75 s; `P3NTAX_SUB46_SCRIPT` 58 s / 61 s; `P3NTAX_M52_BLOCKS=1` |
| `_m52h` | Date editor + 0x46 sweep (byte 0 = 0 / 0 / 1) + wide write watch | `P3NTAX_M48_WIDE=0xc0400000:0xc0500000:68700000:69300000` |
| `_m52i` | Date editor + single-field pulses (bytes 17–24 = 1, then 17/18 = 0xff) | key script idle to 98 s, budget 110 M |
| `_m52e`, `_m52e2` | M51 power-off scenario + save-chain / ROM-space observers | `P3NTAX_SUB_REPLY_FRAMES="0x70>1" P3NTAX_SUB_REPLY_MSGS="0x45>0x45:0"`, budget 90 M |
| `_m52g`, `_m52g2` | emulated power cycle | `P3NTAX_M52_FLASH_IMAGE=m21_traces/m51_image_q3_from770.bin P3NTAX_MARKERS=` (empty) `P3NTAX_AUTO_OFF_OFF=1`, budget 45 M |

All variables written literally in the launch commands (runner guard active); 0 tracebacks; suite 108/108 (R49a boot read-back + item fallbacks, R49b emulated power cycle, R49c power-off save chain and the command bytes in the overlay).

## Appendix — the 72 settings items (STATIC from the vtables reached in `_m52c`; "first word" = the update image's content at the flash address)

| # | item vtable | RAM object | backup source (flash sector) | size | ROM default | first word in the update image |
|---|---|---|---|---|---|---|
| 0 | `0x107793d8` | `0xc005a310` | `0x10070000` | 0x20 | `0x10008000` | `0xffffffff` |
| 1 | `0x10779308` | `0xc005a2d0` | `0x10070020` | 0x20 | `0x10008020` | `0xffffffff` |
| 2 | `0x1077a140` | `0xc005a730` | `0x10070040` | 0x20 | `0x10008040` | `0xffffffff` |
| 3 | `0x10778fc8` | `0xc004d1e0` | `0x10070060` | 0x40 | `0x10008060` | `0xffffffff` |
| 4 | `0x1077a210` | `0xc005a770` | `0x100700a0` | 0x20 | `0x100080a0` | `0xffffffff` |
| 5 | `0x10779100` | `0xc004d280` | `0x100700c0` | 0x40 | `0x100080c0` | `0xffffffff` |
| 6 | `0x10779168` | `0xc004d2c0` | `0x10070100` | 0x40 | `0x10008100` | `0xffffffff` |
| 7 | `0x10779370` | `0xc005a2f0` | `0x10070140` | 0x20 | `0x10008140` | `0xffffffff` |
| 8 | `0x10779098` | `0xc004d240` | `0x10070160` | 0x40 | `0x10008160` | `0xffffffff` |
| 9 | `0x10778ef8` | `0xc004d180` | `0x100701a0` | 0x20 | `0x100081a0` | `0xffffffff` |
| 10 | `0x107791d0` | `0xc004d300` | `0x100701c0` | 0x180 | `0x100081c0` | `0xffffffff` |
| 11 | `0x10779030` | `0xc004d220` | `0x10070340` | 0x20 | `0x10008340` | `0xffffffff` |
| 12 | `0x10779440` | `0xc005a330` | `0x10070360` | 0x20 | `0x10008360` | `0xffffffff` |
| 13 | `0x107794a8` | `0xc005a350` | `0x10070380` | 0x20 | `0x10008380` | `0xffffffff` |
| 14 | `0x10779510` | `0xc005a370` | `0x100703a0` | 0x20 | `0x100083a0` | `0xffffffff` |
| 15 | `0x10779578` | `0xc005a390` | `0x100703c0` | 0x20 | `0x100083c0` | `0xffffffff` |
| 16 | `0x107795e0` | `0xc005a3b0` | `0x100703e0` | 0x20 | `0x100083e0` | `0xffffffff` |
| 17 | `0x10779648` | `0xc005a3d0` | `0x10070400` | 0x20 | `0x10008400` | `0xffffffff` |
| 18 | `0x107796b0` | `0xc005a3f0` | `0x10070420` | 0x20 | `0x10008420` | `0xffffffff` |
| 19 | `0x10779718` | `0xc005a410` | `0x10070440` | 0x20 | `0x10008440` | `0xffffffff` |
| 20 | `0x10779780` | `0xc005a430` | `0x10070460` | 0x20 | `0x10008460` | `0xffffffff` |
| 21 | `0x107797e8` | `0xc005a450` | `0x10070480` | 0x20 | `0x10008480` | `0xffffffff` |
| 22 | `0x10779850` | `0xc005a470` | `0x100704a0` | 0x20 | `0x100084a0` | `0xffffffff` |
| 23 | `0x107798b8` | `0xc005a490` | `0x100704c0` | 0x20 | `0x100084c0` | `0xffffffff` |
| 24 | `0x10779920` | `0xc005a4b0` | `0x100704e0` | 0x20 | `0x100084e0` | `0xffffffff` |
| 25 | `0x10779988` | `0xc005a4d0` | `0x10070500` | 0x20 | `0x10008500` | `0xffffffff` |
| 26 | `0x107799f0` | `0xc005a4f0` | `0x10070520` | 0x20 | `0x10008520` | `0xffffffff` |
| 27 | `0x10779a58` | `0xc005a510` | `0x10070540` | 0x20 | `0x10008540` | `0xffffffff` |
| 28 | `0x10779ac0` | `0xc005a530` | `0x10070560` | 0x20 | `0x10008560` | `0xffffffff` |
| 29 | `0x10779b28` | `0xc005a550` | `0x10070580` | 0x20 | `0x10008580` | `0xffffffff` |
| 30 | `0x10779b90` | `0xc005a570` | `0x100705a0` | 0x20 | `0x100085a0` | `0xffffffff` |
| 31 | `0x10779bf8` | `0xc005a590` | `0x100705c0` | 0x20 | `0x100085c0` | `0xffffffff` |
| 32 | `0x10779c60` | `0xc005a5b0` | `0x100705e0` | 0x20 | `0x100085e0` | `0xffffffff` |
| 33 | `0x10779cc8` | `0xc005a5d0` | `0x10070600` | 0x20 | `0x10008600` | `0xffffffff` |
| 34 | `0x10779d30` | `0xc005a5f0` | `0x10070620` | 0x20 | `0x10008620` | `0xffffffff` |
| 35 | `0x10779d98` | `0xc005a610` | `0x10070640` | 0x20 | `0x10008640` | `0xffffffff` |
| 36 | `0x10779e00` | `0xc005a630` | `0x10070660` | 0x20 | `0x10008660` | `0xffffffff` |
| 37 | `0x10779e68` | `0xc005a650` | `0x10070680` | 0x20 | `0x10008680` | `0xffffffff` |
| 38 | `0x10779ed0` | `0xc005a670` | `0x100706a0` | 0x20 | `0x100086a0` | `0xffffffff` |
| 39 | `0x10779f38` | `0xc005a690` | `0x100706c0` | 0x20 | `0x100086c0` | `0xffffffff` |
| 40 | `0x10779fa0` | `0xc005a6b0` | `0x100706e0` | 0x20 | `0x100086e0` | `0xffffffff` |
| 41 | `0x1077a008` | `0xc005a6d0` | `0x10070700` | 0x20 | `0x10008700` | `0xffffffff` |
| 42 | `0x1077a070` | `0xc005a6f0` | `0x10070720` | 0x20 | `0x10008720` | `0xffffffff` |
| 43 | `0x1077a0d8` | `0xc005a710` | `0x10070740` | 0x20 | `0x10008740` | `0xffffffff` |
| 44 | `0x1077a1a8` | `0xc005a750` | `0x10070760` | 0x20 | `0x10008760` | `0xffffffff` |
| 45 | `0x10778f60` | `0xc004d1a0` | `0x10070780` | 0x40 | `0x10008780` | `0xffffffff` |
| 46 | `0x107c7bdc` | `0xc006da98` | `0x10077180` | 0x880 | `0x87` | `0xffffffff` |
| 47 | `0x107ca6c4` | `0xc006eb60` | `0x10077a00` | 0x20 | `0x10008800` | `0xffffffff` |
| 48 | `0x107ca72c` | `0xc006eb80` | `0x10077a20` | 0x20 | `0x10008820` | `0xffffffff` |
| 49 | `0x107ca794` | `0xc006eba0` | `0x10077a40` | 0x20 | `0x10008840` | `0xffffffff` |
| 50 | `0x107ca7fc` | `0xc006ebc0` | `0x10077a60` | 0x20 | `0x10008860` | `0xffffffff` |
| 51 | `0x107ca864` | `0xc006ebe0` | `0x10077a80` | 0x20 | `0x10008880` | `0xffffffff` |
| 52 | `0x107ca8cc` | `0xc006ec00` | `0x10077aa0` | 0x20 | `0x100088a0` | `0xffffffff` |
| 53 | `0x107ca934` | `0xc006ec20` | `0x10077ac0` | 0x20 | `0x100088c0` | `0xffffffff` |
| 54 | `0x107ca99c` | `0xc006ec40` | `0x10077ae0` | 0x20 | `0x100088e0` | `0xffffffff` |
| 55 | `0x107caa04` | `0xc006ec60` | `0x10077b00` | 0x20 | `0x10008900` | `0xffffffff` |
| 56 | `0x107caa6c` | `0xc006ec80` | `0x10077b20` | 0x20 | `0x10008920` | `0xffffffff` |
| 57 | `0x107caad4` | `0xc006eca0` | `0x10077b40` | 0x20 | `0x10008940` | `0xffffffff` |
| 58 | `0x107cab3c` | `0xc006ecc0` | `0x10077b60` | 0x20 | `0x10008960` | `0xffffffff` |
| 59 | `0x107caba4` | `0xc006ece0` | `0x10077b80` | 0x20 | `0x10008980` | `0xffffffff` |
| 60 | `0x107cac0c` | `0xc006ed00` | `0x10077ba0` | 0x20 | `0x100089a0` | `0xffffffff` |
| 61 | `0x107cac74` | `0xc006ed20` | `0x10077bc0` | 0x20 | `0x100089c0` | `0xffffffff` |
| 62 | `0x107cacdc` | `0xc006ed40` | `0x10077be0` | 0x20 | `0x100089e0` | `0xffffffff` |
| 63 | `0x107cad44` | `0xc006ed60` | `0x10077c00` | 0x20 | `0x10008a00` | `0xffffffff` |
| 64 | `0x107cadac` | `0xc006ed80` | `0x10077c20` | 0x20 | `0x10008a20` | `0xffffffff` |
| 65 | `0x107cae14` | `0xc006eda0` | `0x10077c40` | 0x20 | `0x10008a40` | `0xffffffff` |
| 66 | `0x107cae7c` | `0xc006edc0` | `0x10077c60` | 0x20 | `0x10008a60` | `0xffffffff` |
| 67 | `0x107c4640` | `0xc0100000` | `0x100707c0` | 0x6000 | `0x5ff` | `0xffffffff` |
| 68 | `0x107c46a8` | `0xc0106000` | `0x100767c0` | 0x980 | `0x97` | `0xffffffff` |
| 69 | `0x107c4710` | `0xc0106980` | `0x10077140` | 0x40 | `0x100087c0` | `0xffffffff` |
| 70 | `0x107792a0` | `0xc00f0000` | `0x10090000` | 0x10000 | `0x10080000` | `0xffffffff` |
| 71 | `0x107ca24c` | `0xc01669c0` | `0x10040000` | 0x10000 | `0x10030000` | `0xffffffff` |

