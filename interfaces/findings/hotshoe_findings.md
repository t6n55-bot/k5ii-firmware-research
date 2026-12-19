# Hot Shoe / Flash P-TTL Interface — Findings

Pentax K-5 II v1.04, k5ii.rom. FR-family CPU. runtime = fileoffset + 0x10000000.
Offline static analysis only; no camera, no physical observation. Raw evidence:
`evidence/hotshoe_evidence.txt`. Grades per BRANCH_CONTEXT.md.

## Executive summary (read this first)

The flash / P-TTL interface, **as seen by the main FR CPU in this image, is a
message/event-driven software subsystem operating on a data object — not a set of
directly-driven hot-shoe pins.** Everything reachable from the confirmed strobe
strings is either (a) a debug printer that *reads* a strobe-info RAM object, or
(b) a command/event dispatcher that *mutates* that object. The entire strobe module
issues **zero MMIO register accesses**. Therefore:

- The **logical P-TTL layer is genuine structured bidirectional data** (per-channel
  A/B pre-flash metering values, status/mode/magnification, ~27 message types) — it is
  categorically NOT a single X-sync trigger bit. (statically established)
- The **physical electrical layer** (X-sync trigger contact, flash-detect input,
  charge/ready input, sync timer/interrupt) is **not present in the strobe module** and
  could not be located anywhere in the image from available anchors. It is either owned
  by a separate driver task or offloaded to a companion processor and reached through
  this messaging. (X-sync/detect/ready = **unknown**; offload = **inferred**)

A clear negative, per branch policy: from the strobe firmware alone we **cannot** name
a hot-shoe contact, its register, or its direction. Claims to the contrary would be
unfounded.

---

## Finding 1 — Strobe logical subsystem is a message/event dispatcher (the P-TTL "brain")

1. **Interface/subsystem:** Flash / P-TTL command + event handling (logical layer).
2. **Firmware addresses:** dispatcher entry `0x10495462` (bound-checks selector ≤ 0x21,
   walks subscriber list); `SetStrobeInformationData` handler `0x10495834`; parent switch
   that calls it at `0x10495332`/`0x1049534e`; event/id table `0x1077bd84`
   (ids `0x000a0001..0x000a001b`, 27 message types); assert string `0x1077df78`.
3. **Hardware registers:** none. MMIO-immediate scan of `0x10495000–0x10497000` = 0 hits.
4. **Call chain:** message arrives (selector in r5) → dispatcher `0x10495462` → per-id
   handler (e.g. `SetStrobeInformationData` `0x10495834`) → sets dirty flag at
   `obj+0x13C` (bit `0x8000`), indexes per-item sub-object array at `obj+0xAC`, calls
   sub-object vtable method (+0x28) → completion tail `0x1049544e` → reply via
   `0x101f4e18` (status r5=2). Observer callbacks via vtable +0x10 (getId) / +0x18 (handle).
5. **Inferred external function:** the state machine that negotiates P-TTL with a flash —
   receives/stores pre-flash results, sets mode/status, issues commands.
6. **Direction:** bidirectional at the *message* level (Set… inbound, events outbound).
7. **Evidence level:** statically established (dispatch structure, handler, id table all
   disassembled); the "P-TTL negotiation" naming is **inferred** from the labels.
8. **Unresolved:** the concrete meaning of each of the 27 event ids; which task posts them.
9. **Next step:** find the *producer* of `0x000a00xx` events (who constructs/posts them) —
   that task is the bridge to the physical driver.

## Finding 2 — Strobe info data object: per-channel A/B pre-flash TTL data (proves data, not trigger)

1. **Interface/subsystem:** P-TTL data model (strobe-info object + pre-flash buffers).
2. **Firmware addresses:** debug dumper `0x104fd480–0x104fda30`; strobe-info sub-object at
   `context+0x9C` (`0x104fd558`); pre-flash channel-A sub-object at `context+0x188`
   (`0x104fd9ba`), channel-B dumped right after (`0x1078ae20` label at `0x104fd98a`);
   shared accessor family `0x10492f90`.
3. **Hardware registers:** none in this path (RAM object read via vtable accessors).
4. **Call chain:** dump(context) → read `[ctx+0x9C]` → for each of
   STATUS/MODE/EXT MODE/MAG/TTLDA{Ach,Bch}{Up,Down}: `lduh` a signed 16-bit field via
   `obj->get(sel)` → format → console. Then loop over `[ctx+0x188]` (A-ch) and B-ch
   pre-flash sample arrays via `obj->get(i)`.
5. **Inferred external function:** `TTLDA Ach/Bch Up/Down` = per-wireless-group (A/B)
   pre-flash exposure-adjustment deltas ("Up"/"Down" correction terms); PRE-ACH/BCH
   RAMDUMP = raw pre-flash metering sample buffers. Confirms multi-field, per-channel
   data exchange characteristic of P-TTL pre-flash metering.
6. **Direction:** these are *received/computed* data values (input to the camera from the
   pre-flash exchange) plus camera-side correction state — data, bidirectional overall.
7. **Evidence level:** statically established (object offsets, 16-bit signed reads,
   loops all disassembled); the photometric meaning of each field is **inferred** from
   the labels, not proven.
8. **Unresolved:** absolute RAM addresses of the object (only `context+offset` known);
   who *writes* the pre-flash samples into `[ctx+0x188]` (that writer is the data source).
9. **Next step:** resolve `context` to an absolute RAM address (trace the dumper's caller),
   then xref writers of `+0x9C`/`+0x188` to find the routine that fills pre-flash data.

## Finding 3 — Wireless P-TTL multi-channel feature confirmed

1. **Interface/subsystem:** P-TTL wireless flash (channel/group support).
2. **Firmware addresses:** string `0x107a0bc4` " WIRELESS CH: %6d", referenced from
   `0x10618b4a` and `0x10618c12` (inside the "CAMERA LOG DATA" dump).
3. **Hardware registers:** none (a logged setting value).
4. **Call chain:** camera-log dumper reads a stored wireless-channel value and prints it.
5. **Inferred external function:** the A-ch/B-ch pre-flash buffers of Finding 2 correspond
   to the two wireless flash groups; the camera stores a wireless channel number.
6. **Direction:** stored configuration/telemetry (output to log).
7. **Evidence level:** statically established (string + xrefs); linkage to A/B channels is
   **inferred**.
8. **Unresolved:** where the channel value is set and whether it is transmitted to flashes.
9. **Next step:** xref the RAM variable behind "WIRELESS CH" back to its setter.

## Finding 4 — Physical hot-shoe electrical layer: NOT LOCATED (deliberate negative)

1. **Interface/subsystem:** hot-shoe electrical contacts — X-sync trigger (out),
   flash-detect (in), flash-ready/charge (in), P-TTL clock/data line(s).
2. **Firmware addresses:** none identified.
3. **Hardware registers:** none identified. (MMIO map from BRANCH_CONTEXT lists candidate
   GPIO blocks 0x40000000/0x40060000/0x40100000/0x40120000 etc., but nothing ties any of
   them to a flash contact in this image.)
4. **Call chain:** not established.
5. **Inferred external function:** these contacts must exist physically, but the main-CPU
   firmware does not appear to drive them from the strobe module. Most consistent with the
   physical strobe I/O being owned by a separate driver task or a companion processor,
   reached via the message layer (Finding 1). (inferred)
6. **Direction:** X-sync = output; detect = input; ready/charge = input; P-TTL data =
   bidirectional — by their known electrical roles, **not** from this firmware.
7. **Evidence level:** **unknown** (physical roles are general knowledge, not from bytes);
   the "offloaded / separate task" explanation is **inferred** from the strobe module
   having zero MMIO and being purely message-driven.
8. **Unresolved:** everything concrete — which MMIO block, which bit, which direction,
   whether a synchronous-serial peripheral carries P-TTL clock+data, and the sync
   timer/interrupt. There is no descriptive string to anchor any of these.
9. **Next step:** two independent pivots — (a) find the event *producer* for group
   `0x000a` (Finding 1 step) and follow it toward a driver that does touch MMIO;
   (b) trace the mechanical-shutter / release-sequence driver (distinct from the CIS
   sensor readout code around `0x104a0000`) and look for a GPIO write co-timed with the
   exposure window — that write, if found, is the X-sync trigger candidate.

---

## Interface characterization (task points 1–6)

- **(1) Physical GPIO/MMIO block for the hot shoe:** UNKNOWN. Not derivable from the
  strobe firmware; the strobe module uses no MMIO. Do not attribute any specific
  0x40xxxxxx block to the shoe without a call-path.
- **(2) Flash DETECT / READY inputs and X-sync TRIGGER output:** UNKNOWN at the register
  level. Their *existence and logical roles* are standard; **not one is proven or located
  in this image.** No firmware evidence names a pin or a level — explicitly not claimed.
- **(3) P-TTL / dedicated data communication:** the **logical** protocol is confirmed as
  genuine structured data — per-channel A/B pre-flash metering values and ~27 message
  types (Findings 1–2, statically established). Whether the **physical** transport is a
  clocked serial line (clock+data) on the shoe vs. handled by a companion processor is
  **unknown**; no SIO/SPI-like flash-comms routine was located. So: **bidirectional
  dedicated-protocol data at the logical layer (established); physical transport
  unresolved.**
- **(4) Interrupts/timers for flash timing:** UNKNOWN. No flash-sync timer/interrupt
  handler identified; no anchor to pivot from.
- **(5) Trigger vs. bidirectional separation:** The K-5 II flash interface in firmware is
  **NOT** a bare X-sync trigger — the presence of multi-field, per-channel, signed pre-flash
  data and a 27-message protocol establishes **(b) genuine bidirectional dedicated
  protocol** at the logical level. The bare **(a) X-sync trigger** contact certainly also
  exists physically but was not located in code.
- **(6) A firmware-controlled contact usable as a passive observation / telemetry point:**
  **Not demonstrable from this evidence.** Because the strobe module touches no MMIO, no
  hot-shoe contact is shown here to be a firmware-set/read GPIO. The realistic
  RAM-loaded-code observation point is **software, not electrical**: the strobe-info data
  object (`context+0x9C`) and pre-flash buffers (`context+0x188`) are plain RAM structures
  that hobby code sharing the address space could read to observe P-TTL state
  (status/mode/pre-flash results) — a passive *software* telemetry channel. An externally
  observable *electrical* channel cannot be asserted without first completing Finding 4.

## Confidence and honesty notes

- Statically established: the message dispatcher, `SetStrobeInformationData`, the event-id
  table, the strobe-info object layout and 16-bit signed field reads, the pre-flash dump
  loops, the zero-MMIO result for the strobe module, and the WIRELESS CH string+xrefs.
- Inferred: photometric meaning of TTLDA fields; A/B = wireless groups; "physical I/O is
  offloaded to another task/processor."
- Unknown: all physical register/pin/level/timer details for X-sync, detect, ready, and
  the P-TTL electrical transport.
- No physical-proof claims are made (no camera in this branch).
