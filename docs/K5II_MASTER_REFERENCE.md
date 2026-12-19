# Pentax K-5 II (firmware 1.04) — master reverse-engineering reference

Single consolidated reference for the K-5 II firmware-archaeology project (owner's
own camera; static analysis + reversible SD-card AUTORUN experiments). It pulls
together every sub-investigation into one place and points to the detailed files.
Compiled 2026-10-20.

**Evidence labels** used throughout: *physically-verified* (confirmed on the camera),
*statically-established* (proven in the ROM), *inferred* (supported but not proven),
*still-unknown*. Where a later finding overturned an earlier one, the **correction**
is marked.

---

## 0. Scope boundary (project stance)

This project is observation and understanding of the owner's own device. It does
**not** build an arbitrary-native-code-execution / RAM-loader chain (find
writable+executable memory → write chosen bytes → transfer control → return clean),
and does not assemble that chain piece-by-piece. Reading debug/telemetry the firmware
itself produces, mapping interfaces, and running reversible AUTORUN scripts are all in
bounds. The firmware-update (`C:\KB536.BIN`/`FWDC216*.BIN`) code-loading path is
documented only as *existing*; custom-firmware construction is out of scope.

---

## 1. ROM identity & how to reproduce

| Fact | Value |
|---|---|
| Model/version text | `PENTAX K-5 II` @ file `0x55`, `Version 1.04` @ `0x63` |
| Raw update file | `fwdc216b.bin`, 11,272,192 bytes, SHA-256 `897082d382906e391927afff5c0822392903a2f666f8dc114b28f47ef4574bb4` |
| Analysis image (decoded) | SHA-256 `c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c`, size `0xac0000` |
| **Runtime address = file offset + `0x10000000`** | for the decoded main region |

Reproduce: `python3 k5ii_decode.py fwdc216b.bin out.rom` (decoder accepts only the
exact input hash, verifies 9 landmarks + the 25 command names). Disassemble:
`python3 fr_subset.py out.rom <start> <end>`.

**Package regions** (file offsets, exclusive end): `0x0–0x100` preserved header
(model/version text); `0x100–0xa00000` transformed main region (the code we analyze);
`0xa00000–0xa00100` preserved 2nd header (`PENTAX K-5II` @ `0xa00040`);
`0xa00100–0xa80000` transformed 2nd region (role unresolved); `0xa80000–0xac0000`
preserved tail, byte-identical before/after decode (*role still unknown*). "Decoder
regions," not a verified flash-partition table. Detail:
`outputs/K5II_firmware_reference.md`.

---

## 2. Hardware

### 2.1 SoC — Fujitsu Milbeaut, FR control core *[statically established core; inferred part]*
The ROM decodes cleanly as **Fujitsu FR-family** (FR30/FR60-class): `ldi:32`=`0x9f8x`,
delayed slots, memory bit-op RMW family, `int #0x40` syscalls — not ARM. The main
imaging SoC is a Fujitsu **Milbeaut** LSI; the control core running this firmware is
its FR core, and it owns the debug UART. Most likely generation: **Milbeaut M-5**
(pre-ARM, FR control core), the K-7's PRIME II family. The memory map and image units
match the K10D's MB91683 (M-4) and are later revisions of them. **Exact part number
unknown**; the die is hidden under a "PENTAX" lid (code approx `0005-A00`, a Pentax
number). The older guess **MB91696AM is ruled out**: it is the 6th-gen part with two ARM
control cores (PRIME M, K-30/K-01), samples shipped April 2011, after the K-5's release.
**No public datasheet for the exact part** (NDA); general FR-family manuals (MB91F109, FR60
MB91460-series) give the register *conventions* but not the pin-ball map. Detail:
`interfaces/findings/soc_identity_findings.md`.

### 2.2 Two-processor architecture *[statically established]*
Main FR CPU + a sub-CPU, bridged by a framed serial protocol called **CPUCOM**
(`CPUCOM ERROR …` strings; `Cmd DtoC`/`CtoD`). Switches (power, GREEN button, mode
dial, flash/lens/door/card detect) are **sub-CPU-owned** and reach the main CPU as
cached "InformationData" (dispatcher `0x10495462`, table `0x1077BD84`, ids
`0x000A00xx`). Board has a Fujitsu **FM3** (ARM Cortex-M3) and an **MB95F698K** (8-bit)
— one of them is the CPUCOM sub-CPU (photos can't say which). Detail: memory
`k5ii-two-processor-cpucom.md`.

### 2.3 PCB / test pads *[physically-sourced from teardown photos]*
K-5 and K-5 II share the "T101" mainboard. Main CPU = ~17–19 mm PENTAX-lidded BGA (estimated from photos, not measured). Test-
pad candidates mapped from teardown photos; **TP-CAND-01** (5 gold pads, closest to
the CPU) is the top candidate for main-CPU signals. No K-5 IIs board photo exists
publicly. Full atlas + annotated images: `pcb-atlas/ATLAS.md`.

### 2.4 FR ABI conventions *[statically established, local]*
r15 stack, r14 frame, r4–r7 args, r4 result. **Delayed transfers** (`call:d`/`jmp:d`/
`bra:d`) execute the next instruction before transfer — ignoring it reverses meaning.
**C++ vtables**: 8-byte entries `[signed-16-bit this-adjustor @+0][fnptr @+4]`,
preceded by a `[offset-to-top][rtti]` header; MI secondaries carry ±4 adjustors.

---

## 3. RTOS & controller state model *[statically established]*

**RTOS primitives:** set-flag `0x101F4E18`, wait-flag `0x101F4E50`, clear-flag
`0x101F4E30`, mutex acq/rel `0x101F5510`/`0x101F5524`, sem acq/rel
`0x101F56A0`/`0x101F5688`, create-eventflag `0x101F4D98`, task-stop+wait `0x101F429C`
(`0x101F422A` = the wait). `int #0x40` is the generic syscall gate (dispatch tables at
`0x100fe12c`/`0x100fe22c`).

**Controller model:** primary tasks 0–3 + secondary tasks 0–4 (index 2 = the AUTORUN
script controller). Transitions built by `0x105E42EA`, applied via queue worker
`0x101F523E` → dispatcher `0x105E4E0C` → consumer `0x105E4F30` (ordinary) or
`0x105E5072` (stop). Selector `$0,9,<param>,…` maps param→primary: 1→primary3,
2/4→primary1, 3→primary0. Detail across `outputs/K5II_*transition*`,
`*shutdown*`, `*controller_lock*`, `*primary*` files.

---

## 4. AUTORUN `$` script engine *[statically established]*

The reversible experiment vector. The camera reads `C:\AUTORUN.%03d` (`.536` for K-5 II)
from the SD card.

**Loading** (`0x10609468`): reads script file → length-checks vs `0x4e20` (20000) →
allocates (`0x101f55f0`) length+1 at controller `+0x70` → reads file-to-buffer
(`0x10609f60`) → interpreter `+0x08`/`+0x0c` = buffer/length → label-scan + init.
*The script text is loaded into RAM; no jump-to-buffer exists in this path — loading
is not native execution.*

**Dispatch** (`0x10609522`): command index bounds-checked vs 25, indexed into pointer
table `0x1079e73c` (names at `0x1079e7d0`, 9 bytes/entry), jump to stub. Full map:
`outputs/script_commands.csv`.

| Command | Handler | Role |
|---|---|---|
| PAUSE | `0x10609632` | input — the **only** way a script reads keys (via obj `+0x5c`); enables input `+0x48/+0x49`, reads key `+0x4C`, flag `+0x4A` |
| WAIT | `0x106096a0` | counter delay |
| PRINT | `0x10609700` | formatting |
| `$` | `0x1060975e` → `0x1060b03a` | builds a numeric request, submits to internal command interface (25 families, table `0x1079E73C`) |
| `%` | `0x10609770` | numeric variable assignment |

**Key `$` families:** `$11` = display/draw (family 0x0b), `$16` = battery (0x10),
`$0,9,…` = controller state transition. **Text draw** `$11,2,<count>,<X>,<Y>,<fg>,<bg>,
<bgbehav>,<len>,<chars…>` where count = 6+len; font is fixed **24×48**, 8 colors.
Input is **observe-not-consume** (both script and camera see keys). Redraw-loops
(persistence) and PAUSE (input) are mutually exclusive. Grammar:
`outputs/K5II_dollar_literal_grammar.md`; engine: `outputs/K5II_script_engine_findings.md`.

---

## 5. Display & graphics *[statically established]*

- **Buffers:** getter A `0x104ac144` = `*(*(disp+0xc4)+0x40)`, getter B `0x104ac14e` =
  `*(*(disp+0xc0)+0x40)`; text adapter `0x105dad76` → draw routine `0x10483544`.
  Detail: `outputs/K5II_display_layout.md`, `_presentation.md`, `_events_and_planes.md`.
- **Completion events:** display `+0x260` bitmask (`0x80000027`→val 0x4, etc.); listener
  `0x104A8E3C`. (Correction history in `outputs/K5II_display_completion_shutdown_refutation_findings.md`.)
- **Font:** glyph table `0x100F63B0` (index char−0x20), data `0x100F654C`, blitter
  `0x104835CA`; **24 wide × 48 tall, 2-bit/px MSB**, 4 gray levels; chars 0x20–0x86,
  codes **0x7F–0x86 (127–134) = 8 symbol glyphs** (corner brackets, dots, a fill block)
  the script can draw. Size is hardcoded.
- **Icons:** descriptor table `0x10100008` (20 B/entry), source `0x10103E78`; 2-stage
  decode. **794 icons, native-UI only — NOT script-drawable.**
- Both decoded to PNG; decoders `outputs/render_k5ii_font.py`, `render_k5ii_icons.py`.
  Detail: memory `k5ii-graphics-font-icons.md`.

---

## 6. External interfaces *(interfaces-branch)*

Headline per connector — full writeups in `interfaces-branch/findings/`,
`README_SYNTHESIS.md`, raw dumps in `evidence/`.

- **USB** *[statically established]*: standard device — Mass-Storage BOT/SCSI (CBW
  "USBC", parser `0x105f219e`) + PTP/MTP (`PtpFileService 0x105f694c`,
  `MTPClassDriver 0x10601ef2`). Model id `0x00012f70` @ `0x10000014`. **CORRECTION
  (Finding 5):** "PC DEBUG"/"PC VENDOR" are **not** USB personalities — they are two
  **on-screen display labels** (bits 9/10 of an 11-bit visibility mask) drawn by a C++
  display-list object at `0x105ea6ea`; the "bit 25/26 / USB mode" reading was an FR
  `lsl2` decode error (`LSL2 #u4` shifts by *u4+16*). No USB command surface there.
  **NEGATIVE (verified):** no USB path into the script engine (`0x10609468`) or `$`
  handler (`0x1060b03a`). The real USB vendor surface, if any, = SCSI CDB + PTP/MTP op
  dispatch (vtable-blocked). Main-CPU owned; practical comms channel today
  (PkTriggerCord / libgphoto2 PTP). `findings/usb_findings.md`.
- **Debug UART console** *[statically established]*: a real async UART at FR I/O bank
  `0x60` (TX data `0x64`, status `0x6C`, baud reload `0x66`=`0x2BE`); putchar
  `0x101f5a5c`, init `0x101f5a02`, printf `0x101f5ac6` (225 callers), assert printer
  `0x101f5b10`. Console-init unconditional at boot (`0x104821a8`); **emission ungated
  at the driver**. **CORRECTION (U6):** the console is **OUTPUT-ONLY — no RX consumer,
  no monitor/command shell** (the old "interactive getchar" U2 was a generic block-read
  primitive; `0xDF`/`0xEF` were error codes −33/−17; `0x6A014xxx` is a separate
  transfer engine, not UART RX). **Pin-mux:** driver self-muxes nothing; port-config
  banks are `0x90`/`0xb0` (boot init `0x10481d00`); which bit is the TXD pin is a
  datasheet/PCB fact, not in ROM → a **physical probe** question (try TP-CAND-01;
  baud hypothesis ~9600 if PCLK≈108 MHz). `findings/uart_debug_console_findings.md`.
- **Battery grip** *[statically established]*: power + analog battery A/D (accessors
  `0x10492f90…`) + discrete switches paralleled onto body inputs. No bidirectional
  digital line. `findings/grip_findings.md`.
- **Hot shoe / P-TTL** *[statically established / physical unresolved]*: 27-message
  protocol logically, but sub-CPU-owned (no main-CPU MMIO). `findings/hotshoe_findings.md`.
- **PC-sync / wired+IR remote**: simple trigger/contact lines, no comms (negative).
  `findings/pcsync_remote_findings.md`.
- **Lens mount** *[statically established]*: capable bidirectional bus (can R/W lens-CPU
  firmware), sub-CPU-owned; main CPU reads cached image only. `findings/lens_mount_findings.md`.

---

## 7. Observation channels (practical "how to watch the camera")

Ranked by how usable they are, all read-only:

1. **SD card** *[statically established machinery; trigger inferred]* — **best
   hardware-free channel.** `C:` = the SD card. A service logging engine (`0x1050fxxx`;
   filename dispatcher `0x1050f0ac`; stdio-like layer `0x106ee51a`) writes diagnostic
   files to the card: `C:\Debug.txt`, `C:\SYSPARAM.TXT` (text), defect maps, AF/AE
   calibration data, reference frames, raw sensor dumps. A **DEBUG MODE** toggle exists
   (menu `0x10245f40`, state flag `0xc000468c`, shown `<EN>`/`<DIS>`). **Open:** what
   triggers/gates the writes and whether an AUTORUN `$` command can reach the logger
   (that would be telemetry today). `findings/sd_debug_findings.md`.
2. **PTP/MTP over USB** *[statically established service; capability standard]* —
   `GetDeviceInfo`/`GetStorageInfo`/`GetDevicePropValue` via libgphoto2 return device/
   firmware/property telemetry today, no gate, no hardware.
3. **AUTORUN `$` script** — make the camera draw/act (battery dashboards, state queries).
   Already in use.
4. **UART console** — richest payload (boot + asserts + all printf) but needs locating/
   probing TP-CAND-01 physically; output-only so nothing to drive and nothing to hang.

---

## 8. The power-off hang *[physically-verified + root-caused]*

Turning the power switch OFF while an AUTORUN script that issued `$0,9,1,3` (→ primary0
+ secondary2, Live View active) is running **deterministically hangs** — frozen frame,
battery-pull to recover. Full battery, reproducible, no drawing needed.

**Root cause:** power-off force-stops primary0 mid-display-present; the present
(`0x10348974` → `0x102D2306` → `0x104A96E4`) holds `display+0x268` across an **infinite**
completion wait (`display+0x260` bit `0x10`; `*0x106F1438 = -1`) that never arrives
while primary0 is being stopped, so the stop wait (`0x101F422A`, ∞) hangs. secondary2
(the script) displaces the stock display-coordination secondary (`0x105EC648`) that
normally drains the present safely. A/B tested: A (primary3, no LV) = clean; B
(primary0 LV) = hang.

**Workaround (confirmed):** always clean-**EXIT** the script before flipping the power
switch. The non-`$0,9` primary3 path is power-off-safe but has no Live View. Detail:
`outputs/K5II_deterministic_shutdown_hang_status.md`, memory
`k5ii-poweroff-hang-primary0-liveview.md`.

---

## 9. Established vs open

**Established:** ROM decode + identity; FR ISA/ABI + C++ vtable layout; the AUTORUN `$`
engine (25 commands, loading, dispatch, draw/text format); display buffers/events; font
+ icons decoded; all six external interfaces characterized (with the USB + UART
corrections); SoC family; two-processor + CPUCOM; the power-off hang root cause +
workaround; the SD-card debug machinery.

**Open / next static steps:** (a) what triggers/gates the SD logger — is it `$`-reachable?
(b) the recurring **C++ vtable resolver** (would unblock USB SCSI/PTP dispatch, display
child methods, and the `0x6A014xxx` transfer engine at once — layout is characterized,
tool not yet built); (c) identity of the `0x6A014xxx` transfer engine + device table
`0x6a012758` (SD/flash vs inter-CPU F/W loader); (d) the 2nd package region + tail role.

**Open physical:** which package ball is the UART TXD pin (probe TP-CAND-01); real baud.

---

## 10. File & tool index

- **This file** — master synthesis.
- **interfaces-branch/** — `README_SYNTHESIS.md`, `findings/*.md` (usb, uart, soc, sd,
  grip, hotshoe, lens, pcsync), `evidence/*.txt`, `tools/` (`fr_subset.py`, `dis.py`,
  `tracer.py`, `scan_lowio.py`, `xref_imm.py`, `rcall.py`, etc.; `k5ii.rom` symlink).
- **pcb-atlas/** — `ATLAS.md` + notes with source links (third-party photos are not included).
- **Analysis ROM (not included):** decode your own copy of the official update file to `tools/k5ii.rom` (runtime = offset + `0x10000000`).
