# Findings — PC-sync terminal, remote/cable release, IR remote, accessory/test contacts

Pentax K-5 II v1.04 firmware (`k5ii.rom`), offline static analysis, FR CPU.
Runtime = fileoffset + 0x10000000. Raw evidence: `evidence/pcsync_remote_evidence.txt`.
Scope: PC-sync (X flash) terminal, wired remote/cable release, IR remote, and any other
externally exposed accessory/test electrical contacts. Excludes USB, battery grip,
hot shoe, and the AUTORUN problem.

## Headline
The firmware contains **no descriptive strings** for a PC-sync terminal, X-sync, IR
remote, wired cable release, "CS-205", or "remocon" anywhere in `all_strings.txt`
(case-insensitive sweep of sync/xsync/remote/release-line/IR/cable/CS-205/wireless/
receiver/jig/terminal/accessory + more). These interfaces, to the extent the camera has
them, are handled as **low-level discrete GPIO/hardware lines with no string-bearing
protocol** — consistent with them being simple trigger/contact lines rather than comms
channels. The only string-named test infrastructure is a **factory BOARD TEST menu**
reached over the (out-of-scope) USB vendor/debug protocol. This negative result is a
primary deliverable.

---

## Finding A — PC-sync (X flash) terminal

1. **Interface/subsystem:** PC-sync screw terminal = external flash X-sync trigger
   output, driven by the strobe/exposure-timing subsystem.
2. **Firmware addresses:** No dedicated code/string located. Strobe-state debug dumper
   at 0x104fd500-0x104fd560 (consumes strings 0x1078ad58 "--- <STROBE INFO> ---" etc.);
   this is a RAM/state dump, not the fire path.
3. **Hardware registers:** Not resolved. No 0x40xxxxxx MMIO immediate found in the
   inspected strobe windows. The X-sync fire pulse is emitted by the shutter/exposure
   timing engine; its specific register was not isolated.
4. **Call chain:** exposure/shutter timing engine -> (X-sync pulse asserted at flash
   moment) -> hardware output line -> hot-shoe center contact **and** PC terminal in
   parallel. Producer/consumer of the pulse not pinned to a named routine.
5. **Inferred external function:** Fires an external flash. On Pentax bodies the PC
   terminal and the hot-shoe center (X) contact are the **same X-sync signal wired to
   two connectors**; firmware issues one X-sync, with no way to distinguish which
   connector is loaded.
6. **Direction:** Output-only (trigger). No return/handshake on this line (any flash
   metering/data handshake is on the hot-shoe dedicated pins = out of scope).
7. **Evidence level:**
   - "No PC-sync/X-sync string exists" — **statically established** (full string sweep).
   - "Strobe/flash control subsystem exists" — **statically established** (strings+code).
   - "PC terminal shares one output-only X-sync line with hot-shoe center; output-only" —
     **inferred** (camera design + absence of any bidirectional artifact for a PC line).
8. **Unresolved:** The exact GPIO/timer register that toggles X-sync; whether firmware
   has any separate enable bit for the PC terminal vs the shoe (design says no; not
   proven from bytes).
9. **Next step:** Trace the shutter-release/exposure state machine (via `RELEASE COUNT`
   0x1078af28 / release-timing debug 0x10780204) forward to the instant of flash sync,
   watching for a write to a 0x40xxxxxx bit near the "curtain open" event; correlate with
   the SR/mechanical timing engine. This is the only path to the actual register.

**Bottom line: PC-sync is best characterized as an output-only flash-trigger line,
almost certainly the same X-sync signal as the hot-shoe center contact — no comms, not a
telemetry/observation channel.** Per branch guidance, not over-invested further.

---

## Finding B — Remote / cable release (wired) and IR remote

1. **Interface/subsystem:** User-release inputs (wired 2.5mm cable switch and IR remote
   receiver) feeding the shutter-release state machine.
2. **Firmware addresses:** Switch/port-state aggregation is surfaced by the debug dump at
   0x10247bc0-0x10247d40 (formats bytes SW00..SW13 read from an object at `+0x54`,
   strings 0x10710a30/0x10710a60; release counter "RLS %5d(D)" at 0x10710a14).
   Release-sequence debug flags: ENABLE_DUMMY_RELEASE (0x1078029c),
   ENABLE_RELEASE_LAP_TIME_DISPLAY (0x10780204).
3. **Hardware registers:** Not resolved. The debug screen is a printf consumer of a
   pre-collected switch/state block; the GPIO/timer-capture that fills `obj+0x54` was not
   traced to a 0x40xxxxxx register.
4. **Call chain:** (unresolved GPIO scan / IR decode) -> writes switch-state bytes into
   the input object (`+0x54`) -> release state machine consumes -> debug screen prints.
   Only the consumer/printf end is statically established.
5. **Inferred external function:**
   - Wired cable release (2.5mm): two-stage momentary contact closures (half-press focus,
     full-press release) — a **discrete contact-closure input**, no data protocol.
   - IR remote (Pentax Remote F): a modulated IR burst decoded by an on-chip
     timer/capture or a dedicated receiver, producing a release/2s-delay event.
6. **Direction:** Input (both). No evidence of any output/response on either.
7. **Evidence level:**
   - Switch-state aggregation + debug dump exists — **statically established**.
   - "Wired release is a discrete contact-closure input, no comms" — **inferred**
     (mechanism of a 2.5mm cable switch; consistent with the byte-per-switch model).
   - "IR remote is a decoded pulse input" — **inferred** (no string, no decoder located).
   - Any mapping of a specific SW byte to remote vs IR vs body button — **unknown**.
8. **Unresolved:** Which routine reads the physical lines into `obj+0x54`; whether the
   wired release is polled GPIO vs an ADC divider (some bodies encode multi-button
   remotes on one ADC line); the IR decode routine and its timer/capture register.
9. **Next step:** Find the writer of `obj+0x54`: xref the input-object base (returned near
   the debug dump) and look for a periodic task that does `ldub` from a 0x40xxxxxx port
   register then stores into `+0x54`. Separately, scan the interrupt/timer-capture
   configuration (0x40xxxxxx blocks with capture regs) for an IR-demodulation candidate.

**Bottom line: the wired cable release is, on the evidence, a discrete contact-closure
input (no comms); the IR remote is an input-only decoded trigger. Neither presents as a
bidirectional or telemetry channel.** Register-level confirmation remains open.

---

## Finding C — Factory / service BOARD TEST (jig test infrastructure)

1. **Interface/subsystem:** Manufacturing/service board-test executor and its item menu.
2. **Firmware addresses:** Menu strings 0x10797ef8-0x10798164 (BOARD TEST START; items
   incl. "15 : CPU Port1"/"16 : CPU Port2", DPU In 1-8, DPU Out 1/2, DPU Analog,
   SRIC In/Out 1/2, AUDIO IC 1/2, AFE, "O300 & SDLED", RTC1/2, SDRAM, SD CARD, Flash
   Memory, FLASH INIT, CPU ADJ INIT). CPU Port test emit at 0x105d329c-0x105d3320;
   report helper 0x105d26ec.
3. **Hardware registers:** No direct 0x40xxxxxx immediate in the emit/report windows
   inspected; test descriptors carry {id=0x14, mask=0x7f, name}. The 0x7f mask implies a
   7-bit CPU GPIO port is exercised, but the register is dereferenced through an object
   (base via 0x104ac144, fields +0x58/+0xc/+0xe), not an inline address.
4. **Call chain:** USB vendor/debug command (`PC VENDOR`/`PC DEBUG`,
   `CUsbDeviceProtocolFactory`) -> test dispatcher -> per-item executor (CPU Port1/2 etc.)
   -> report helper 0x105d26ec formats pass/fail -> returned to host jig.
5. **Inferred external function:** Production/service self-test of internal buses and CPU
   port bits. "CPU Port1/2" toggles/reads internal CPU GPIO bits for continuity.
6. **Direction:** Bidirectional as a *test harness* (host commands in, results out) — but
   the **transport is USB (out of scope)**; the tested "ports" are largely internal ICs.
7. **Evidence level:**
   - Menu + executor + report code exist — **statically established**.
   - "CPU Port test toggles 7 internal GPIO bits" — **inferred** (mask 0x7f + naming).
   - "Any of these map to an externally exposed accessory contact" — **unknown**
     (nothing in these strings ties a test item to a physical external pad/connector).
8. **Unresolved:** Whether any BOARD TEST item drives an externally exposed test pad; the
   concrete port register behind "CPU Port1/2"; the dispatcher entry from the USB layer.
9. **Next step:** From 0x105d26ec, resolve the object at 0x104ac144 base and follow the
   worker 0x1061b89a / 0x10483512 to the actual port read/write to obtain the 0x40xxxxxx
   register; then check that register's pin group against known external test pads (would
   need documented board evidence, which this branch lacks).

**Bottom line: a real factory/service test framework exists (BOARD TEST), but it is
driven over USB and targets internal ICs/CPU ports. No string ties it to an externally
exposed accessory contact.** This is the closest thing to a "jig/test" interface.

---

## Finding D — "WIRELESS CH" is a flash feature, not a terminal (exclusion)

- 0x107a0bc4 " WIRELESS CH: %6d", code 0x10618b4a/0x10618c12, is the **P-TTL optical
  wireless flash channel** (1-4) within the strobe subsystem. It is **not** a radio, and
  **not** an externally exposed electrical accessory contact. Evidence level: **inferred**
  (string + flash-code region). Excluded from the interface set; recorded so it is not
  mistaken for a wireless-remote terminal.

---

## Interface characterization summary

| Interface | I/O | GPIO vs peripheral vs protocol | Observation/telemetry potential | Evidence |
|---|---|---|---|---|
| PC-sync (X flash) terminal | Output only | Discrete GPIO/timing pulse (shared with hot-shoe X) | None — pure trigger line | strobe subsystem established; shared/output-only inferred; register unknown |
| Wired cable release (2.5mm) | Input | Discrete contact-closure GPIO (poss. ADC-encoded) | None — trigger only | switch-state path established; mechanism inferred; register unknown |
| IR remote (Remote F) | Input | Decoded pulse via timer/capture or receiver | None — trigger only | inferred; decoder not located |
| BOARD TEST (factory/service) | Bidir (host↔camera) | Command protocol over **USB (out of scope)**; targets internal CPU ports/ICs | Rich, but gated by USB transport (not this scope) | menu+executor established; external-pad mapping unknown |
| "WIRELESS CH" | n/a | Flash P-TTL optical channel setting | Not a terminal | inferred (exclusion) |

**Net conclusion for the branch's telemetry/observability question:** none of the in-scope
externally exposed contacts (PC-sync, wired release, IR remote) present as a
bidirectional or data-bearing channel — they are output/input trigger lines with no comms
found. The only rich service surface (BOARD TEST) rides the USB transport, which another
analyst owns. Register-level confirmation for each line remains the open item, with the
`obj+0x54` switch-state writer and the shutter-timing X-sync emit as the two highest-value
next traces.
