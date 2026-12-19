# K5II full-system emulation feasibility (M8 Phase G)

What would it take to make the *original* firmware's menus/settings/navigation run inside our
emulator? Below, three paths are classified by effort and by how authentic a result they yield.
Do not read any of this as "the firmware boots" — it does not (yet). 2026-10-21.

## Findings against the Phase-G questions

1. **Reset / startup entry point present?** PARTIAL. The decoded image is the main application image
   (runtime base `0x10000000`); the **boot/secure-boot loader is outside this image**
   ([[k5ii-firmware-auth]]). There is no verified reset vector we can enter cold here.
2. **Startup deps on unavailable on-chip ROM?** LIKELY YES. Milbeaut-class parts bring up clocks/PLL,
   DRAM and the boot path from on-chip boot ROM not contained in this image. Those steps are not
   emulatable from this file alone.
3. **MMIO touched during init?** HEAVY. Low on-chip I/O (`scan_lowio.py`, `tracer.py`), display regs
   (e.g. `0x400400C8/0x400408C8`), CPUCOM, timers, DMA. A cold boot would need many peripheral models;
   today the emulator *raises* on unmodelled MMIO rather than guessing.
4. **RTOS init under emulation?** UNPROVEN. The RTOS is present (wait-flags such as `0x101f4e50`,
   syscall gate `int #0x40`, allocator `0x101f55f0`). Task creation/scheduling would need the syscall
   layer modelled; we currently *stub* individual RTOS calls, not run the scheduler.
5. **Main CPU ↔ secondary processors?** Via **CPUCOM** serial; the sub-CPU owns switches/lens/flash
   ([[k5ii-two-processor-cpucom]]). Full boot implies emulating or faithfully stubbing CPUCOM
   transactions (incl. `SetCpuSwitchInformationData`).
6. **Display subsystem independent init?** NO (offline). The LCD framebuffer address comes from a
   runtime display object built at boot (getter `0x104ac144`); plane composition needs that object
   ([[k5ii-fr-emulator]], GUI phase 2/3).

## Feasibility classes

**A. Selective original-menu execution — DEMONSTRATED (low effort).**
Reconstruct just the state a specific handler needs (a menu object + an event object in emulated RAM),
stub the hardware leaf, and execute the genuine handler. We did this for the Development-menu
navigation (`p3ntax_menu_runtime.py`, 13/13). Scales to: value-change (LEFT/RIGHT) handlers, the
toggle (`<EN>/<DIS>`) handlers, onOpen/onClose state init — all reachable the same way. Best
effort-to-authenticity ratio; **the recommended near-term path.**

**B. Original menu *task* with emulated RTOS services — MEDIUM/LARGE effort.**
Run the menu task's event pump (construct event objects, virtual-dispatch the handler, run the
redraw into a captured buffer) atop a modelled RTOS (tasks, queues, wait-flags, timers) and a stubbed
CPUCOM feeding synthetic switch events. This would let *real* navigation run continuously (press →
dispatch → handler → redraw) without us calling the handler directly. The blockers are the event-object
constructor + dispatch call site (the named missing link in [[K5II_button_event_path]]) and enough
RTOS/queue modelling to pump events. Highest authenticity for *interactive* menus short of full boot.

**C. Full firmware boot with emulated hardware — LARGE/UNCERTAIN.**
Requires the external boot ROM, clock/DRAM bring-up, broad MMIO models, the RTOS scheduler, CPUCOM,
and the display stack — several of which are not in this image. Not advisable as a near-term goal;
revisit only if a reset path and the missing boot ROM become available.

## Recommendation
Pursue **A** now (it already yields authentic, verifiable menu behaviour) and grow it toward **B** by
closing the two upstream unknowns (event-object construction and the dispatch call site) and adding a
minimal event pump. Treat **C** as a research track gated on external artifacts, not a milestone.

Guiding rule (unchanged): prefer genuine CPU semantics over special-casing addresses; every hardware
or RTOS stub is documented with inputs/outputs and must never manufacture the state result under test.
