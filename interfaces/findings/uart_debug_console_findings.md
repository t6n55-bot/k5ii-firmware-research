# K-5 II 1.04 — internal factory UART / debug console (static findings)

Branch: externally accessible electrical interfaces. This file covers the
crosscutting question: *does the firmware contain a factory UART / serial debug
console, and is there ROM evidence it reaches an external contact?*

Image: `k5ii.rom`, SHA-256 `c551371f…2c66899c`. Runtime = file offset + 0x10000000.
Register-bank addresses like `0x60`/`0xA0` are **hardware absolute I/O addresses**
in the FR core's low internal-peripheral area, NOT firmware runtime addresses.
Raw evidence: `evidence/uart_evidence.txt`.

---

## Finding U1 — A complete UART transmit + console-output stack exists and is initialized at boot

1. **Interface/subsystem:** On-chip asynchronous serial (UART) in the FR internal
   I/O area, driving a text debug/panic console.
2. **Firmware addresses:**
   - `0x101f5a5c` — raw putchar / TX primitive.
   - `0x101f5a02` — UART init (called via wrapper `0x101f5a8c`).
   - `0x101f5a94` — line-oriented puts (expands to CR+LF on 0x0A/0x0D).
   - `0x101f5ac6` — `%`-format engine (vsnprintf into a 256-byte stack buffer via `0x106ee754`, then puts).
   - `0x101f5b10` — "Assertion Failed! --- " printer (string `0x106f167c`).
   - `0x101f5b76` — "Memory Dump %08X - %08X" hex dumper (strings `0x106f16e0/16fc/1704`).
   - `0x106bbc00` — public putchar wrapper around `0x101f5a5c`.
   - Boot init at `0x104821a8` unconditionally calls the console init wrapper
     `0x101f5a8c` and four sibling debug-module inits (`0x101f5d20`, `0x101f3f0e`,
     `0x101f4698`, `0x101f4720`).
3. **Hardware registers (base `0x60`):**
   - `0x64` — TX data register. putchar writes `char & 0x1FF` (9-bit) here (`sth`).
   - `0x66` — 16-bit baud/reload register; init writes `0x2BE` (=702).
   - `0x6C` — status register; putchar polls it, isolating bits 10–15 as a
     transmit-ready/empty indication, and spins until ready.
   - `0x60/0x61/0x62/0x63`, `0x6E` — mode/control bytes written during init.
4. **Call chain:** assert / memory-dump / task messages → `0x101f5ac6` format →
   `0x101f5a94` puts → `0x101f5a5c` putchar → poll `0x6C`, write `0x64`.
   Init: boot `0x104821a8` → `0x101f5a8c` → `0x101f5a02` (writes baud `0x2BE`@`0x66`, control bytes).
5. **Inferred external function:** a factory/engineering serial console emitting
   human-readable diagnostics (assertions, memory dumps, task/stack state).
6. **Direction:** output (TX) here; see U2 for the input side. The peripheral itself is bidirectional.
7. **Evidence level:** *statically established* — the TX register write + status
   poll + baud init + boot-time init call are all in the image. That the emitted
   bytes are ASCII diagnostics is statically established from the format/assert strings feeding this path.
8. **Unresolved:** exact peripheral part and full register semantics; the baud
   rate in bits/s (needs the peripheral input clock, which is not established —
   only the divisor `0x2BE` is known); whether output is additionally gated by a
   runtime debug flag at any higher layer (the init call itself is ungated).
9. **Next step:** trace the sibling inits (`0x101f5d20/3f0e/4698/4720`) and the
   INT 0x40 console-device registration to see if any global enable flag gates
   emission; identify the peripheral clock feeding `0x66` to convert `0x2BE` → baud.

---

## Finding U2 — An interactive receive path with terminal escape handling exists (bidirectional console)

> **CORRECTED 2026-09-30 — this finding is WRONG (see Addendum U6, verified).**
> `0x101f59c0` is not a console getchar, and the `0xDF`/`0xEF` bytes are not VT
> arrow-key escapes — they are signed error codes (`-33`/`-17`) being normalized
> inside a **generic file/device block-read primitive** (`0x101f596a`, reached only
> from the lock→single-read→unlock wrapper `0x101f57e8`, which has 79 block-read
> callers). The bank-`0x60` console has **no RX consumer**: it is **output-only**.
> The `int #0x40` calls are generic RTOS syscalls, and `0x6A014xxx` is a
> descriptor/transfer engine, not the UART RX. U2's text is kept below only for
> provenance; trust U6.

1. **Interface/subsystem:** console input side of the same serial console.
2. **Firmware addresses:**
   - `0x101f59c0` — getchar with terminal escape translation: input bytes
     `0xDF→0xFD`, `0xEF→0xFF`, others→`0xFE`, `0x00→0` (arrow-key / control-key
     mapping typical of a VT-style console).
   - `0x101f5944`, `0x101f596a` — input helpers; reach the kernel via `int #0x40`
     software-interrupt syscalls with handlers `0x100f924e`, `0x100f9356`, `0x100f9c28`.
   - `0x100f3a98` — a second serial channel driver (see U3).
3. **Hardware registers:** input is routed through the RTOS console device (INT
   0x40), so the raw RX data-register read is inside the kernel driver rather than
   this module; not yet pinned to a specific offset in bank `0x60`.
4. **Call chain:** getchar `0x101f59c0` → `int #0x40` (handler `0x100f924e`) →
   kernel console driver → serial RX. The getchar/helper routines have only
   pointer-based (not direct-call) references, consistent with registration as
   the RTOS stdin device rather than dead code.
5. **Inferred external function:** interactive input for a serial console/monitor.
6. **Direction:** input (RX). Combined with U1 the console is **bidirectional**.
7. **Evidence level:** *statically established* that a byte-input routine with
   terminal escape handling exists and is wired through the RTOS; *inferred* that
   it is fed by the same UART as U1.
8. **Unresolved:** whether a line-reader + command dispatcher (a "monitor" shell)
   consumes this input in production; the exact RX register/offset; whether RX is
   interrupt- or poll-driven.
9. **Next step:** disassemble INT 0x40 dispatch to reach the kernel console
   driver and its RX register read; search for a getline→command-parse loop.

---

## Finding U3 — A second serial channel (base ≈ `0xA0`) and an inter-processor "CPUCOM" link

1. **Interface/subsystem:** a second async-serial channel plus an inter-CPU
   command protocol (main FR CPU ↔ a sub-CPU / DSP).
2. **Firmware addresses:**
   - `0x100f3a98` — driver computing base `0x60 + 0x40 = 0xA0`; writes data at
     `0xA4` (`sth`), polls status at `0xA2` for bits 1–2 (TX ready), spins.
   - `0x10685cb4` — builds a serial device-object register-pointer table over a
     bank at base `0x60` (offsets +1,+2,+3,+4,+6,+12,+14) and a second bank
     computed from `0x510` (i.e. ~`0x540`/`0x570`) — a driver that manages several serial banks.
   - CPUCOM strings: `CPUCOM ERROR Out = Code:%08x, Cmd:%02x, Size:%d` (`0x1077b8c4`),
     `CPUCOM ERROR In = Cmd:%02x, Size:%d` (`0x1077b8f8`), `Cmd DtoC:%02xh-`
     (`0x1077f7d4`), `Cmd CtoD:%02xh-` (`0x1077f7f0`), `CMD = %x` (`0x1077b7bc`).
3. **Hardware registers:** second channel data `0xA4`, status `0xA2` (+baud at
   `+6` of its base, init writes `0x50` in the `0x100f3a60` sequence). Register
   *offset layout differs* from the `0x60` console channel (status at `+2` vs
   `+0xC`), so the two banks may be different serial peripheral types.
4. **Call chain:** not fully traced; CPUCOM packets carry a command byte + size
   (`Cmd:%02x, Size:%d`), i.e. a framed message protocol between processors.
5. **Inferred external function:** **internal** inter-processor communication
   (e.g. to a shutter/AF/power sub-CPU or the imaging DSP). Not an external
   connector by itself.
6. **Direction:** bidirectional (DtoC / CtoD = both directions), framed packets.
7. **Evidence level:** *statically established* that a second serial bank and a
   framed CPUCOM protocol exist; *inferred* that CPUCOM rides the `0xA0`-family
   channel and that it is board-internal (chip-to-chip), not a user connector.
8. **Unresolved:** which physical link is CPUCOM; whether any CPUCOM line is
   exposed on a test pad; the packet framing details.
9. **Next step:** xref the CPUCOM strings to the send/receive routines and map
   the packet builder/parser; determine which serial bank they use.

---

## Finding U4 — No serial-console *strings* exist; debug text targets SCREEN / FILE / PC as well

1. **Interface/subsystem:** debug-output routing context (rules out over-claiming).
2. **Firmware addresses / evidence:**
   - No `UART`/`USART`/`RS232`/`baud`/serial-console banner strings exist in the
     image (all apparent "uart/sio/tx/boot" string hits are decoded-code noise).
   - Alternate debug sinks are named: `SCREEN DEBUG` (`0x106fbddc`), `C:\Debug.txt`
     (`0x1078c06c`), `PC DEBUG`/`PC VENDOR` (`0x1079b098/0a1`, USB-side, analyst A).
   - The per-field service dumps (e.g. `[GRIP NO LOAD A/D]`, `[STROBE INFO]`) build
     text into a **RAM/screen buffer** via the C string library (`strlen`
     `0x106ee528` and neighbors), not via the UART putchar.
3. **Hardware registers:** n/a.
4. **Call chain:** service dump `0x104fde80` → label/format helpers → string-lib
   copy into buffer (screen), distinct from the UART path in U1.
5. **Inferred external function:** the camera has *multiple* debug channels; the
   UART is the low-level panic/console one, while rich service dumps go to screen
   or the USB "PC" debug/vendor protocol.
6. **Direction:** n/a.
7. **Evidence level:** *statically established* (absence of strings; string-lib sink of the service dump).
8. **Unresolved:** whether any of the screen/file dumps are ALSO mirrored to the UART.
9. **Next step:** check whether the RTOS stdout device (INT 0x40) fans out to both UART and another sink.

---

## Interface characterization — internal UART / debug console

| Property | Assessment | Evidence |
|---|---|---|
| Input only | no | — |
| Output only | **console: YES** (TX proven; the "RX path" was a mislabel — U6) | U1, U6 |
| Bidirectional | console: **NO** (TX-only, no RX consumer — U6); CPUCOM both directions | U6, U3 |
| GPIO | no — dedicated serial peripheral | U1 |
| Hardware peripheral | **yes** — FR internal async-serial banks (`0x60`, `~0xA0`) | U1, U3 |
| Dedicated protocol | yes for CPUCOM (framed cmd+size); console is byte-stream | U3 |
| Accessible software command protocol | unresolved (no monitor-shell dispatcher located yet) | U2 |
| Possible passive observation point | **strong candidate IF externally routed** — emits ASCII diagnostics at boot | U1 |
| Possible future telemetry channel | **strongest candidate of all interfaces IF a pad exists** — bidirectional, text-native, already driven by firmware | U1–U3 |
| Unknown / caveat | **external routing to a pad/test point is NOT provable from ROM** | see below |

## The external-routing boundary (do not overclaim)
The ROM proves the UART **peripheral and driver exist and run**. It does **not**
prove any TXD/RXD pin is bonded out or routed to an accessible pad. That is a
PCB/schematic fact. Two things would raise confidence without risking the camera:
1. **Static (next):** find the pin-mux / port alternate-function configuration
   that assigns the UART TXD/RXD pins, and any GPIO-vs-serial mux for bank `0x60`.
   If firmware routes the pins to a package ball, external access becomes plausible.
2. **Physical (only if justified later, passive):** on a powered camera, look for
   a pad/test point that idles at the logic-high level of an async line and emits
   a burst at boot/on assert. **Do not assume 3.3 V** — measure the idle voltage
   first with a multimeter; derive baud empirically from the shortest bit width on
   a scope/logic analyzer (the divisor `0x2BE` alone does not give baud without
   the peripheral clock). Passive listen only; do not drive the RX line until the
   idle level and direction are confirmed.

## Why this matters for the branch goal
If a UART pad exists, it is the best live-observation channel in the camera: it is
already **bidirectional**, **text-native**, driven **at boot and on every
assertion**, and firmware-owned by an identified module (`0x101f5xxx`). A passive
listener would see firmware activity immediately, with zero camera modification.

---

## Addendum U5 (2026-09-30) — low on-chip I/O peripheral map, pin-mux boundary, and ungated emission

Follow-up to the U1 "next step" (pin-mux trace) and the external-routing boundary.
First **systematic scan of the low on-chip I/O space** (`<0x10000`), which the
prior `mmio_in_range` tool never covered (it only caught high MMIO `0x4xxxxxxx`).
Tools added: `tools/scan_lowio.py`, `tools/tracer.py`, `tools/xref_imm.py`.

### U5.1 — The console driver does NO pin-muxing (it assumes pins already routed)
Re-decoding `0x101f5a02` (the `.word UNKNOWN` entries are the bit-op RMW family the
subset disassembler lacks): the init writes **only** to bank `0x60` — control bytes
`0x60/0x61/0x63`, baud `0x2be`@`0x66`, and read-modify-write bit-ops on the mode
regs `0x6C`/`0x6E` (`ANDH`/`ORH` = opcodes `0x85`/`0x95`; `BORL` = `0x90` at
`0x101f5a56/58`). It touches **no** port-function / pin-mux register. *Statically
established.* ⇒ the UART pins, if firmware-muxed at all, are muxed elsewhere.

### U5.2 — Low on-chip I/O peripheral map (the banks firmware actually uses)
`ldi:32` loading a value `<0x10000` = an on-chip peripheral base (compiler uses
`ldi:8/20` for true small constants). Result:
| Bank base | What it is | Evidence |
|---|---|---|
| `0x60` | **debug-console UART** (this file, U1) | putchar `0x101f5a5c`, init `0x101f5a02` |
| `0xA0` (`0x60+0x40`) | **2nd serial / CPUCOM** (U3) | driver `0x100f3a98` |
| `0x90..0xa3`, `0xb0..0xc3` | **port-config register banks** (data/dir/func) | boot init `0x10481dc6+` |
| `0x100..0x109` | **GPIO bit-port controller** | driver `0x1061e4c0+` (see U5.4) |
| `0x510 / 0x540..0x564` | serial/peripheral bank (multi-channel) | builder `0x10685cb4`, boot init |
| `0x38`, `0x300/0x500/0x700`, `0x5a0..0x5b0` | other peripherals (unclassified) | scan_lowio |
*Statically established* (base-address use); bank *semantics* range from established
(`0x60`, `0x100`) to inferred (`0x90/0xb0` as port-config by init pattern).

### U5.3 — Boot board-init initializes the port-config banks right before console bring-up
`0x10481d00`–`0x104821a8` fills three parallel byte-register arrays — `0x90..0xa3`,
`0xb0..0xc3`, and `0x510..0x520`/`0x540..0x564` — with a table-driven `stb`/`sth`/`st`
loop, then falls through to the console-init call at `0x104821a8`. This is the
early port/peripheral configuration. **The UART TXD/RXD pins, IF software-muxed,
are configured in the `0x90`/`0xb0` port-function banks here** — but no instruction
ROM-provably ties a specific bit to the bank-`0x60` UART. *Inferred* (which bit) /
*statically established* (that these banks are configured at boot).

### U5.4 — Bank `0x100..0x109` is a general-purpose I/O bit-port
Driver `0x1061e4c0+` does only `BTSTH/BTSTL` (test pin), `BORL/BORH` (set pin),
`BANDL/BANDH` (clear pin) on individual byte regs `0x100/0x101/0x102/0x103/0x104/
0x106/0x109` — the textbook GPIO read/set/clear pattern. *Statically established*
that it is a bit-addressed I/O port; the specific signals on each bit are unknown.

### U5.5 — Emission is UNGATED at the driver layer (the channel is worth probing)
- The console `%`-formatter `0x101f5ac6` has **225 `ldi:32` call sites** across the
  firmware (RTOS `0x101fxxxx`, CPUCOM logging `0x1049xxxx`, service code). It ends
  `call:d 0x101f5a94` (`puts`) at `0x101f5b02` ⇒ every caller reaches `putchar`
  → UART TX reg `0x64`.
- The assert printer `0x101f5b10` formats then calls `puts` **unconditionally**
  (`call:d 0x101f5a94` at `0x101f5b64`/`0x101f5b68`) — no debug-enable flag.
- Boot console-init `0x104821a8` is unconditional (U1).
*Statically established:* there is **no debug-flag gate at the emit layer**; boot
banner, asserts, and CPUCOM errors emit regardless. Higher-layer verbosity gating
(a caller choosing not to call `printf`) is not ruled out, but the always-on
sources alone make a passive listener see traffic. ⇒ IF the TX pin is routed, a
retail K-5 II emits continuous ASCII diagnostics with zero modification.

### U5.6 — RX uses a DIFFERENT peripheral region than TX (new thread)
The INT-0x40 console-read handler `0x100f924e` reads MMIO at `0x6A0142C8` /
`0x6A014618/619` (region `0x6A014xxx`), **not** bank `0x60`. So the low-level
bank-`0x60` putchar (panic/console TX) and the RTOS console-device RX may be
different peripherals/paths. *Statically established* (the RX handler's register
region); *unresolved* whether they are the same physical UART.

### What U5 changes vs the prior boundary
Before: "external routing not provable from ROM" (full stop). Now the unprovable
part is narrowed to exactly **one datasheet/PCB fact** — *which* port-function bit
in bank `0x90`/`0xb0` (if any) routes the bank-`0x60` TXD/RXD pin. Everything around
it is now pinned: driver self-muxes nothing (U5.1), the mux (if any) lives in the
boot port-config banks we located (U5.3), the output is continuous and ungated so
the channel is worth the effort (U5.5), and there is a separate GPIO bank (U5.4)
and a separate RX register region (U5.6) to chase.

### Remaining uncertainty / next static step
- *Unknown:* the physical pin/pad (needs SoC datasheet + PCB); the peripheral input
  clock (→ convert divisor `0x2be` to bit/s); whether an interactive **monitor
  shell** consumes RX.
- *Next static step (tractable, observation-side):* trace INT-0x40 handlers
  `0x100f924e / 0x100f9356 / 0x100f9c28` and the `0x6A014xxx` region to determine
  whether RX feeds a `getline` + command dispatcher (interactive monitor) or is
  output-only console echo. This characterizes the channel; it does not attempt to
  drive it.

---

## Addendum U6 (2026-09-30) — the console is OUTPUT-ONLY; no interactive monitor exists

Resolves the U2/U5.6 open question ("is the console interactive?"). Answer: **no.**
Investigated, then key claims independently re-verified
(V1/V2/V3 below). Raw dump: `evidence/uart_rx_monitor_evidence.txt`.

### U6.1 — There is no getchar/getline/command-dispatch anywhere for bank `0x60`
- **TX is the only data path to bank `0x60`.** putchar `0x101f5a5c` writes `0x64`
  and polls `0x6C`; a tracer over `0x101f5a02`–`0x101f5b10` shows the *only*
  data-register touches are write-`0x64` + read-`0x6C` + init. **No RX-data read of
  bank `0x60` exists in any located path.** *[statically established]*
- **What U2 mistook for a console reader is a generic block-read primitive.** The fn
  `0x101f596a` (U2's `0x101f59c0` is an internal branch target inside it) is called
  only from the wrapper `0x101f57e8`, which is **lock (`0x101f5282`/`0x101f52b4`) →
  one `call:d 0x101f596a` → unlock → return** — no loop, no newline test, no buffer.
  *Verified V1/V2.* The wrapper has **79 call sites** across imaging/service code
  passing `(handle, buf, size=0x400/0x1000)` — 1 KB/4 KB block reads (filesystem/
  device I/O), not console input. *[statically established]*
- **The `0xDF`/`0xEF` "escapes" are error codes.** After the `int #0x40` at
  `0x101f59c8`, the code maps `r4 == -33 (0xDF)` and `-17 (0xEF)` and `0` to a local
  errno convention — the exact codes the kernel handlers return. Not VT/key handling.
  *[statically established]*

### U6.2 — `int #0x40` is a generic RTOS syscall gate (verified)
The trap loads `r12 = kernel fn ptr` then `int #0x40`; handlers are entries in kernel
dispatch tables of `{code-ptr, selector}`: **`0x100fe12c → (0x100f9c28, 0xffffff3f)`**
and **`0x100fe22c → (0x100f924e, 0xfffffffb)`** *(verified V3)*. These are file/device
services, unrelated to the UART:
- `0x100f924e` = transfer **submit**: validates a handle vs HW reg `[0x6A0142C8]`,
  `BTSTH`-tests status at `0x6A014618/619`, then copies **6 descriptor words** into
  HW block `0x6A0142D0`.
- `0x100f9356` = **kick** side of the same engine: decrements a pending count, writes
  control bit `0x8000` to `[0x6A014618]`.
- `0x100f9c28` = device-table **open/read**: scans a 68-byte-stride (`0x44`)
  descriptor table at `0x6a012758` (`cmp2 #-2` = free-slot marker) → read impl
  `0x100fd3a8`. *[statically established]*

### U6.3 — Refines U5.6
`0x6A014xxx` is **not** the RX side of the bank-`0x60` UART; it is a descriptor/
DMA-style **transfer engine** (submit `0x100f924e` / kick `0x100f9356`) plus a device
table at `0x6a012758` — a separate file/device subsystem (neighbors include a
"DETECTED … F/W FILE" string, so likely the SD/flash or inter-CPU firmware-file
path). So bank-`0x60` (TX console) and `0x6A014xxx` (transfer engine) are **different
peripherals**, and the console has **no** paired RX. *[statically established] that
it is a transfer/device subsystem; [inferred] its exact identity (storage vs IPC).*

### What U6 changes
- **Overturns U2** (the "bidirectional interactive console" premise) — corrected in
  place above and in the characterization table.
- **Confirms U1/U5.5:** the console is an **ungated, TX-only** panic/printf/assert/
  memory-dump emitter. For a passive listener this is actually the *good* case — the
  channel only ever talks; nothing waits for input, so there is nothing to drive and
  nothing that could hang waiting for RX.

### Remaining uncertainty
- *[inferred — strong, not a provable negative]* "No monitor anywhere in the ROM":
  no prompt/command strings, no getline, console TX-only, read path is generic I/O.
  A string-less single-char dispatcher can't be excluded by absence-of-strings alone,
  but nothing feeds bank-`0x60` RX, so nothing *could* dispatch console input.
- *[still-unknown]* Whether the mode-bit RMWs on `0x6C`/`0x6E` enable an RX interrupt
  (needs SoC UART bit definitions — see `soc_identity_findings.md`, no public map);
  no bank-`0x60` RX ISR was found, but every interrupt vector was not exhaustively
  scanned.

### Next static step
Characterize the `0x6A014xxx` transfer engine + device table `0x6a012758` (enumerate
the 68-byte entries; xref read impls `0x100f9d40`/`0x100fd3a8` and the "DETECTED …
F/W FILE" strings) to confirm whether it is the SD/flash path or the inter-CPU
firmware-file loader. Read-only characterization; no drive attempt.
