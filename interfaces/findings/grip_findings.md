# Grip (D-BG4) connector — logical/control-line findings

Pentax K-5 II v1.04, `k5ii.rom`. Offline static analysis. runtime = fileoffset + 0x10000000.
Raw evidence: `evidence/grip_evidence.txt`. Battery-analog result was pre-established; this
branch adds the **control-line / detect / transport** characterization.

## Executive summary

The main FR SoC firmware contains **no grip-specific representation of any control**
(shutter, front/rear e-dial, AF, AE-L, green). The only grip-distinct signals it knows are
**battery** quantities: grip no-load A/D, grip load A/D (16-bit ADC values), grip STATE LEVEL
(byte), and a KIND byte that selects body(2) vs grip(3) as the active battery. All switch and
battery data reach the main CPU as **objects on a software event bus, fed by an internal
bidirectional inter-CPU protocol named "CPUCOM"** — never as raw GPIO/ADC reads in reachable
main-CPU code. This strongly supports: **grip controls are electrically paralleled onto the
body's own switch lines** (scanned by a sub/sequence CPU), and the grip connector's only
grip-unique electrical interface is the **analog battery sense** path plus power. No evidence
was found of a bidirectional digital data bus exposed on the grip connector itself.

---

## Finding G1 — Grip battery sensing (analog A/D) [verifies pre-established result]

1. Interface/subsystem: Grip battery voltage sense (no-load / load), via battery-info object.
2. Firmware addresses: accessors `0x10493026` (grip no-load, sel 8), `0x10493044` (grip load,
   sel 9), `0x10492fcc` (grip STATE LEVEL, sel 2), `0x10492f90` (KIND, sel 0); debug dump
   `0x104fde80-0x104fe060`; active-battery wrappers `0x10493062/0x1049308e/0x104930ba`.
3. Hardware registers: none reachable in this code. A/D values are delivered pre-digitized
   over CPUCOM; the ADC MMIO channel lives on the sub-CPU side and was not resolved.
4. Call chain: (sub-CPU ADC) -> CPUCOM -> `SetBatteryCheckInformationData` (`0x10492cc0`) ring
   push -> battery-info object -> accessors sel 8/9 return 16-bit value (`extuh`) -> debug dump
   / battery-state logic.
5. Inferred external function: measures the grip battery pack terminal voltage (unloaded and
   under load) through the grip connector.
6. Direction: **input** to camera (analog sense; digitized off-CPU).
7. Evidence level: **statically established** (labels, accessors, selector constants, 16-bit
   return width all proven from bytes).
8. Unresolved: exact ADC channel/register; whether no-load vs load uses a switched load
   resistor in body or grip.
9. Next step: locate the CPUCOM Cmd that carries battery A/D and trace its handler toward the
   ADC peripheral (likely requires the sub-CPU image / a 0x40xxxxxx ADC block).

## Finding G2 — Grip presence/selection is encoded in battery KIND, not a discrete detect line

1. Interface/subsystem: Grip attach / battery-source selection.
2. Firmware addresses: KIND accessor `0x10492f90` (sel 0); selector logic in wrappers
   `0x10493062` etc. (`cmp #2`=body, `cmp #3`=grip).
3. Hardware registers: none reachable.
4. Call chain: KIND byte arrives via CPUCOM battery message -> stored in battery-info object ->
   `KIND==3` routes STATE/A-D reads to the grip fields ("VALID" battery = grip).
5. Inferred external function: the camera distinguishes "grip battery in use" as a battery KIND,
   i.e. it knows a grip battery is present/selected. This is battery-domain, not a dedicated
   digital "grip attached" GPIO.
6. Direction: **input** (state reported to camera).
7. Evidence level: **inferred** (KIND=2/3 branch proven; that KIND alone == grip-detect is
   reasoned, not proven) + **negative**: no `attach/present/detect/D-BG` string or dedicated
   detect line was found anywhere in the image.
8. Unresolved: whether a separate hardware grip-detect contact exists that is consumed only by
   the sub-CPU (and thus invisible here). Cannot be excluded from this image.
9. Next step: enumerate CPUCOM command IDs and look for a "grip status"/"accessory" command
   distinct from the battery-KIND message.

## Finding G3 — Grip controls (shutter, dials, AF, AE-L, green) have NO firmware identity

1. Interface/subsystem: Grip duplicated controls.
2. Firmware addresses: switch pipeline `SetCpuSwitchInformationData` producer `0x104955f4`,
   dispatcher `0x10495340..`, notify IDs `0x01020001/0x01020002`; factory CPU-Port test
   action `0x105d2400-0x105d2600`, renderers `0x105d3296/0x105d32f0`.
3. Hardware registers: none reachable; switch state is a cached port-image word obtained
   through the object framework (no `0x40xxxxxx` literal in the reachable switch/test code).
4. Call chain: (sub-CPU key-scan) -> CPUCOM -> `SetCpuSwitchInformationData` ring ->
   CpuSwitch object -> event bus (0x0102xxxx) / factory test displays raw port hex.
5. Inferred external function: grip shutter/dials/buttons are presented to the main CPU as the
   **same anonymous switch/port bits as body controls** — no per-control, no grip-vs-body tag.
6. Direction: **input** to camera.
7. Evidence level: **inferred (strong)** from a **negative result**: zero grip-control strings;
   a single `[SWS-SWR Time]` shutter-switch pair; the factory "SWITCH TEST" and "CPU Port1/2"
   tests name no individual switch and show only raw port words.
8. Unresolved: whether grip controls parallel the body switches at the body connector or at the
   sub-CPU inputs — both yield the same (indistinguishable) firmware view; cannot be separated
   from this image.
9. Next step: obtain the sub-CPU firmware or the body wiring/service manual pin map to confirm
   the parallel-switch hypothesis at the electrical level.

## Finding G4 — The only bidirectional digital protocol (CPUCOM) is INTERNAL, not on the grip connector

1. Interface/subsystem: Inter-CPU comms transport ("CPUCOM").
2. Firmware addresses: strings `0x1077b8c4-0x1077b960`; error handler `0x10491ce0-0x10491da0`.
3. Hardware registers: not resolved (UART/SIO register of the link not reached from these
   strings).
4. Call chain: framed protocol {direction In/Out, Cmd:%02x, Size, Code:%08x, "Current
   Protocol=%d"} <-> event objects (CpuSwitch, BatteryCheck) <-> main-CPU task graph.
5. Inferred external function: carries switch, battery and other status between the main FR SoC
   and a sub/sequence CPU. It is the camera's real bidirectional digital status bus.
6. Direction: **bidirectional** (In and Out commands).
7. Evidence level: **statically established** that CPUCOM is bidirectional and framed;
   **inferred** that it is an internal main<->sub-CPU link (naming + payloads), and **negative**
   that it is routed to the grip connector (no grip/accessory framing, no evidence of exposure).
8. Unresolved: the physical peripheral and pins of CPUCOM; whether any accessory (flash hotshoe,
   grip) shares that bus — nothing in this image indicates the grip does.
9. Next step: find the CPUCOM driver's register block (search UART/SIO MMIO in 0x40xxxxxx and a
   dispatch table keyed by Cmd) to confirm it is internal-only.

---

## Interface characterization (per branch requirement)

- **Grip battery sense** — input; ADC/analog (resistor-and-voltage), digitized off the main CPU.
  Statically established as the grip's one confirmed unique electrical interface.
- **Grip battery KIND / STATE** — input; a status byte over CPUCOM. Serves as the de-facto
  grip-present/selected indicator (inferred). No dedicated digital detect line proven.
- **Grip controls (shutter/dials/AF/AE-L/green)** — input; GPIO-level discrete switch lines,
  paralleled with body switches (inferred, strong negative), seen only as anonymous port bits.
- **Dedicated grip serial protocol** — NOT found. No packet/timing/message structure specific
  to the grip; grip data rides the battery-info and switch objects like everything else.
- **Possible passive observation point** — the analog battery-sense line (a level/voltage tap),
  NOT a data bus. The switch lines are also passively observable as levels, but they are shared
  with the body and carry no grip-unique signalling.
- **Possible future telemetry channel (branch goal, #7)** — **Refuted (evidence: inferred /
  negative).** The grip connector, on all available firmware evidence, exposes only power +
  analog battery sense + paralleled discrete switch levels. The one bidirectional digital
  transport in the camera (CPUCOM) is an internal main<->sub-CPU link with no indication of being
  routed to the grip connector, and it is not reachable/injectable from RAM-loaded main-CPU code
  in any way exposed here. There is no proven externally accessible bidirectional digital signal
  on the grip connector that could be repurposed as a telemetry/debug transport. This is a
  negative result and should be treated as such unless a physical pin map or the sub-CPU image
  overturns it.
- **Unknown / not resolved:** the sub-CPU-side ADC channel and GPIO port registers; the CPUCOM
  physical peripheral and pinout; whether a hardware grip-detect contact exists that is consumed
  only by the sub-CPU; the exact D-BG4 connector pin assignments (no pin claim is made — no
  firmware or documented evidence for pin locations, per branch rules).

## Evidence-grade recap
- Statically established: grip battery A/D are 16-bit ADC values via named accessors (G1);
  KIND=2/3 body/grip branch (G2 mechanism); CPUCOM is framed + bidirectional (G4).
- Inferred: KIND == grip-detect (G2); grip controls parallel body switches (G3); CPUCOM is the
  internal sub-CPU link (G4).
- Negative (valuable): no grip-control strings; no grip-detect string; no grip serial protocol;
  no raw grip GPIO/ADC MMIO in reachable main-CPU code; no bidirectional digital line shown on
  the grip connector.
- Physical proof: none (no camera in this branch).
