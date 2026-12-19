# K-5 II 1.04 — external electrical interfaces: synthesis

Parallel static-analysis branch. Question driving the branch: *what externally
accessible electrical interface gives the best opportunity for live observation
or reversible communication with the running firmware, using capabilities that
actually exist in the camera?*

All conclusions are from static analysis of `k5ii.rom` (SHA-256 `c551371f…2c66899c`,
runtime = file offset + 0x10000000). No camera was touched. Evidence levels are
marked throughout: **statically established / inferred / unknown**. No physical
proof exists in this branch. See `findings/` for per-interface detail and
`evidence/` for raw disassembly/xref dumps (auditable independently).

---

## 0. The single most important finding: a two-processor architecture

The firmware we hold is the **main FR/Milbeaut CPU** image. It does **not**
directly own the low-level electrical I/O of most external connectors. Across four
independent investigations the same pattern appeared:

- Grip switches, body/grip **battery ADC**, **flash / P-TTL**, and **lens
  communication** all reach the main CPU as **cached C++ data objects**, delivered
  by a `Set…InformationData` **software message bus** (dispatcher `0x10495462`,
  event-id table `0x1077bd84` holding ids `0x000a0001…`).
- That message bus is fed by **"CPUCOM"** — a framed, bidirectional
  **inter-processor serial link** (strings at `0x1077b8c4` etc.: direction
  In/Out, `Cmd:%02x`, `Size:%d`, `Code:%08x`; `Cmd DtoC`/`Cmd CtoD` at
  `0x1077f7d4/f7f0`). CPUCOM connects the main CPU to a **sub-CPU** ("sequence"/DPU)
  that owns the analog/mechanical/lens/flash front-end.
- Confirming this: the reachable switch, battery, strobe, and lens code issues
  **zero `0x40xxxxxx` MMIO**. It reads cached images (e.g. lens dump `0x10247ea0`
  reads a stack snapshot, not a register). *Statically established* across all
  four subsystems.

**Consequence:** the main-CPU firmware cannot directly observe or drive the
physical grip / hot-shoe / lens / PC-sync lines. What it can directly own are:
**USB**, the **display**, the **SD/file system**, and a **debug UART console**.
The CPUCOM link is the richest *source* of live state but is chip-to-chip internal.

---

## 1. Per-interface results (evidence-graded)

### A. USB / side (I-USB7 PC/AV) connector — *main-CPU owned; the practical channel*
- USB 2.0 **device** with two transport personalities: **Mass Storage BOT/SCSI**
  (CBW parser `0x105f219e`, signature `0x43425355` "USBC"; CSW builder `0x105f22ee`
  "USBS") and **PTP/MTP** (`PtpFileService` ctor `0x105f694c` with a ~0xDBC00
  transfer buffer; `MTPClassDriver` ctor `0x10601ef2`), assembled by
  `CUsbDeviceProtocolFactory` (`0x10605b42`). *Statically established.*
- Identity block at `0x10000014` = model **`0x00012f70`**, `0x1000001c` carries
  version **`0x0104`** — matches the model id host tools key on. *Statically established.*
- **`PC DEBUG`** (`0x105eaad8`, mask bit 25) and **`PC VENDOR`** (`0x105eab1a`,
  mask bit 26) are optional USB personalities gated by a bitmask (`0x105ea6ec`,
  dispatch `0x105ea7f6/802`). What they expose downstream is **unknown** — *not*
  promoted to a debug/JTAG claim.
- **Negative result (checked):** **no static path from the USB stack into the
  script engine `0x10609468` or the `$` handler `0x1060b03a`.** USB firmware-update
  is not present; the F/W-update strings are SD/file-driven.
- UDC hardware register block: **unknown** (a separate, unlocated lower layer; the
  protocol cluster touches no `0x40xxxxxx`).
- Characterization: bidirectional; protocol interface; accessible software command
  protocol (SCSI CDBs + PTP/MTP today); low passive-observation value; plausible
  future telemetry via PTP/vendor opcode (*inferred*). Detail: `findings/usb_findings.md`.

### B. Battery-grip (D-BG4) connector — *power + analog + shared discrete switches*
- **Battery sensing is analog (A/D):** `[GRIP NO LOAD A/D]`/`[GRIP LOAD A/D]`
  (labels `0x1078af00/af14`) via info-object accessor family `0x10492f90…`
  (selectors 8/9; body = 4/5), 16-bit values. Grip presence encoded in the battery
  **KIND** byte (accessor sel 0; `KIND==2 BODY`, `KIND==3 GRIP` at `0x10493062`ff). *Statically established.*
- **Grip controls have no firmware identity:** the only "GRIP" strings are battery
  labels. No string/code for grip shutter/dial/AF/AE-L/green. *Inferred:* grip
  controls are **discrete switch lines paralleled onto the body switch inputs**,
  seen as anonymous port bits.
- No dedicated digital grip-detect line found; no reachable MMIO (switch/battery
  data arrive via CPUCOM). Characterization: power + analog battery-sense + discrete
  switch levels; **no externally accessible bidirectional digital signal** on the
  grip connector. Branch goal **refuted, not forced.** Detail: `findings/grip_findings.md`.

### C. Hot shoe / flash P-TTL — *bidirectional data protocol, but sub-CPU owned*
- Logically a **bidirectional dedicated protocol**, not a bare trigger: a 27-message
  strobe protocol (dispatcher `0x10495462`, `SetStrobeInformationData` `0x10495834`),
  per-channel signed **pre-flash metering** values (`TTLDA{Ach,Bch}{Up,Down}`) and
  sample buffers, plus optical multi-channel wireless (`WIRELESS CH:` `0x107a0bc4`). *Statically established.*
- **Physical X-sync trigger, flash-detect, ready/charge inputs, sync timer/IRQ:
  UNKNOWN** — the strobe module issues no MMIO; physical I/O is behind the message
  layer (sub-CPU, *inferred*). `WAIT_CLOSING_CURTAIN` (`0x107804cc`) is CIS
  sensor-readout timing, not the flash-sync contact (checked). Characterization:
  bidirectional protocol at the logical level; no main-CPU electrical observation
  point; a co-resident RAM tap of the strobe-info object is the realistic software
  observation point. Detail: `findings/hotshoe_findings.md`.

### D. PC-sync terminal, wired/IR remote, other test contacts — *simple trigger/contact lines*
- **No strings** for PC-sync/X-sync, IR remote, wired cable release, or "CS-205"
  anywhere — handled as low-level discrete GPIO with no string-bearing protocol.
  *Statically established (negative).*
- PC-sync *inferred* to be an **output-only X-sync trigger** wired in parallel with
  the hot-shoe center contact. Wired release *inferred* to be a **discrete
  contact-closure input**; IR a decoded pulse input. A switch-state debug screen
  (`0x10247bc0`) prints `SW00–SW13` from an input object `+0x54` (writer/register
  unresolved).
- A real factory **BOARD TEST** framework exists (menu `0x10797ef8+`: CPU Port1/2,
  DPU/SRIC, AUDIO IC, AFE, RTC…; executor `0x105d329c`) but rides the **USB vendor
  protocol** and targets internal ICs — no item tied to an external pad.
  Characterization: input/output trigger lines, no comms. Detail: `findings/pcsync_remote_findings.md`.

### E. Lens mount contacts — *most capable external bus, but sub-CPU owned*
- Bidirectional framed protocol; can even **read/write the lens CPU firmware**
  (`C:\LENSCPU.bin`, `LENS CPU F/W UPDATE`, `LENSROM_LOAD/STORE`, `LENS ROM DAT
  SD=>CAMERA`/`CAMERA=>SD`); `LENS_COMUNICATION_CHECK`; raw comm dump `LC00-`… (7
  bytes/row). *Statically established* that the capability exists.
- But reachable main-CPU code reads only a **cached image** (no MMIO); physical
  lens serial clocking is *inferred* sub-CPU-owned, bridged by CPUCOM. Detail: `findings/lens_mount_findings.md`.

### F. Internal factory UART / debug console — *main-CPU owned; best passive candidate IF routed*
- A **complete UART** in the FR core's low I/O area (bank base `0x60`: TX data
  `0x64`, status `0x6C`, baud reload `0x66`=`0x2BE`) drives a **text console**:
  putchar `0x101f5a5c`, init `0x101f5a02`, CRLF puts `0x101f5a94`, `%`-formatter
  `0x101f5ac6`, **assert printer** `0x101f5b10` ("Assertion Failed!"), **memory
  dump** `0x101f5b76`. **Init runs unconditionally at boot** (`0x104821a8`). A
  **receive path with terminal escape handling** exists (`0x101f59c0`, RTOS INT
  0x40 console device). *Statically established.* A second serial bank (~`0xA0`)
  and the CPUCOM link are the inter-CPU channels.
- Characterization: **bidirectional, text-native, hardware serial peripheral,
  firmware-owned by an identified module, active at boot and on every assert.**
  **External routing to a pad is NOT provable from ROM** — the honest boundary.
  Detail: `findings/uart_debug_console_findings.md`.

---

## 2. Consolidated characterization table

| Interface | Dir | Kind | SW cmd protocol | Passive obs. point | Future telemetry | Main-CPU owned? | Evidence |
|---|---|---|---|---|---|---|---|
| USB (MSC + PTP/MTP) | bidir | protocol | yes (SCSI, PTP/MTP; PC VENDOR/DEBUG gated) | low | plausible (PTP/vendor) | **yes** | established (reach into script engine: none) |
| USB `PC DEBUG`/`PC VENDOR` | bidir | protocol personalities | mask-gated | unknown | unknown | yes | exist; downstream unknown |
| Debug UART console (`0x60`) | bidir | HW serial peripheral | not yet (no shell found) | **strong IF routed** | **strongest IF routed** | **yes** | established; external routing unknown |
| CPUCOM inter-CPU link | bidir | framed serial | inter-CPU cmd/size | rich source IF tappable | rich IF tappable | main↔sub bridge | established (logging); transport reg unknown |
| Lens mount | bidir | framed protocol (+FW R/W) | yes (service menu) | at contacts (protocol unknown) | sub-CPU owned | no (inferred) | capability established; phys layer unknown |
| Hot shoe / P-TTL | bidir (logical) | dedicated protocol | message bus | software (RAM object) | sub-CPU owned | no (inferred) | logical protocol established; phys I/O unknown |
| Battery grip | in + analog | discrete switch + ADC | none | analog/level taps | no | no | established (negative) |
| PC-sync | out | trigger GPIO | none | n/a | no | inferred | negative established |
| Wired/IR remote | in | contact / pulse | none | n/a | no | inferred | negative established |

---

## 3. Answer to the eventual question

**For live observation or reversible communication using capabilities that
actually exist, two interfaces stand out, for different reasons:**

1. **USB (PTP/MTP + Mass Storage)** — the best *communication* channel that works
   **today** with off-the-shelf host tools and **zero camera modification**. It is
   externally accessible, main-CPU-owned, and bidirectional. Caveats, all
   statically grounded: it exposes only standard MSC/PTP command surfaces; there is
   **no path from USB into the script engine or `$` handler** (proven negative), so
   it is not a route to run RAM-loaded hobby code; the `PC VENDOR`/`PC DEBUG`
   personalities exist but their reach is unresolved. Highest-leverage next step: a
   **C++ vtable resolver** to open the control-request and PTP/vendor-opcode
   dispatch (unblocks whether any vendor opcode reaches diagnostics).

2. **The internal debug UART console (`0x60` bank)** — the best *passive
   observation* candidate **if** a TXD pad exists. It is bidirectional, text-native,
   firmware-owned by an identified module, and **already emits human-readable
   diagnostics at boot and on every assertion**. A passive listener would see
   firmware activity immediately. The blocker is purely physical routing, which the
   ROM cannot settle. Highest-leverage next step: **statically** find the pin-mux /
   port alternate-function config that assigns the UART pins before any probing.

**Runner-up as a telemetry *source*:** the **CPUCOM** inter-CPU link carries live
switch, battery, lens, and flash state continuously. It is internal (chip-to-chip),
but if a test point exists, a passive tap would reveal enormous live state. Its
physical register/peripheral is unresolved.

**Interfaces that are NOT useful for this goal (a valuable negative):** the battery
grip (power + analog + shared discrete switches), PC-sync (output-only trigger), and
wired/IR remote (simple inputs) carry no bidirectional data channel. The hot shoe
and lens mount carry real bidirectional protocols but are **sub-CPU owned**, so the
main-CPU firmware we can modify does not directly control or observe their lines.

---

## 4. Ranked next static steps (no physical action required)
1. Build a **C++ vtable resolver** for the tooling. It is the shared blocker behind
   USB dispatch, the strobe/lens/battery accessors, and CPUCOM transport.
2. **UART pin-mux trace:** find the port alternate-function config routing the
   `0x60`-bank UART pins; determine if firmware routes them to a package ball.
3. **CPUCOM transport:** locate the send/receive routine that clocks the physical
   inter-CPU serial FIFO (start from the loggers `0x10491xxx`/`0x1049fxxx` callers)
   and identify its register block and which serial bank it uses.
4. **PC VENDOR / PC DEBUG arming:** resolve who sets mask bits 25/26 (`0x105ea6ec`)
   and what the personalities expose — the one place USB might reach diagnostics.
5. Only if a UART pad is later justified: **passive** measurement only — measure the
   idle voltage first (do **not** assume 3.3 V), derive baud from the shortest bit
   width, listen before ever driving RX.

## 5. File index
- `BRANCH_CONTEXT.md` — shared rules, tooling, MMIO map.
- `findings/usb_findings.md`, `grip_findings.md`, `hotshoe_findings.md`,
  `pcsync_remote_findings.md`, `lens_mount_findings.md`, `uart_debug_console_findings.md`.
- `evidence/*.txt` — raw disassembly/xref/byte-search dumps per area (audit source).
- `tools/` — offline read-only scripts + ROM symlink.
