# K5II — Ranked research backlog after M20

Scoring (stored in `backlog`, `python3 p3ntax_atlas.py backlog`): each candidate is rated 1–5 on architectural importance
(×2), number of dependent subsystems, quality of existing evidence, likelihood of success (×2), relevance to future
extension work (×2) and expected effort (divisor). Foundational unknowns rank first; visual impressiveness is not a factor.

| rank | id | investigation | why now | first step | boundary to remove |
|---|---|---|---|---|---|
| 1 | U-02 | **Two-task scheduler** over the 60 boot-created tasks (display and input tasks first) | unblocks the 21 foreign acknowledgements, `DEBUG_MODE EN` (handshake `ctx+0x39`), text-drawing commands and the key-record producer | identify the display task by its object vtable in `tasks`; run its body under a cooperative scheduler keyed on the M19 flag model | "task scheduler" (RECONSTRUCTED) |
| 2 | U-01 | **Peripheral at MMIO `0x67000000`** (status bit `0x20000` the boot task polls) | the firmware boot stops there; one static reference (`0x100f0f18`, kernel timer-like driver) | disassemble `0x100f0f18/0x100f0efe/0x100f0ee4` and the IRQ stubs `0x1069f628+`; find which ISR writes the driver object; model the tick | "stop: hardware poll" |
| 3 | U-03 | **Consumer menu controller** from the boot-built object graph | M9.x blocker; M20 registers every static object and 220 services without a RAM dump | scan the 227 registry objects / 60 task objects for a class whose slot0 reads key events (`0x104b73f6`) and whose onOpen draws through `0x105daa42` | none (static + traces) |
| 4 | U-06 | SD host controller driver + card detect | removes the host virtual-card object; makes mount happen in firmware | from service `0xb0`'s provider object (registered at boot): its vtable's read-sector slot → hardware registers | "SD card" |
| 5 | U-13 | Name the implementation-specific service calls (`−0xa2/−0xa3/−0xa6/−0xa8/−0xab/−0xac/−0x81/−0x83/−0x87`, `0x100f9356`) | cheap; completes the RTOS map | read each kernel entry's first instructions / compare with the behaviour already modelled | — |
| 6 | U-14 | Second code bank `0x10800000..0x10980000` linkage | inventory completeness (dense code, few references) | follow the 29 `ldi:32` references from the main bank; check whether the bank is reached through a jump table or a separate task | — |
| 7 | U-12 | Input task producer of key records | end-to-end button path | depends on #1; the producer consumes CPUCOM InformationData (`0x10495462`) | "key-state record" |
| 8 | U-04 | 720×480 → 640×480 panel path (block A OSD never CPU-written) | display fidelity | register-level diff of block A/B during bring-up; look for a copy/scale enable bit | — |
| 9 | U-07 | Movie `[modeconfig+0x18]` runtime value and gate state | video research | execute the state query `0x1048a186` on the boot-built graph | needs the movie task (#1) |
| 10 | U-05 | Physical mapping of the `0x80000000` / `0xe0000000` pool windows | memory-map completeness | hardware documentation / DMA descriptor analysis | hardware |
| 11 | U-08 | Capture → Digital Filter linkage | M4 follow-up | needs the capture task (#1) | — |
| 12 | U-09 | Kernel vendor/version, task-definition word roles (0x44/0x440/0x3f4), priority word | documentation | compare the config block with public µITRON kernels for FR (Softune REALOS/FR layout) | — |
| 13 | U-10 | DSP firmware format (`0x10a80000..`) | Custom Image colour science | entropy/structure analysis; outside FR scope | — |
| 14 | U-11 | Bootloader integrity posture | brick posture | bootloader not in this ROM | — |

Recommended **M21**: items 1–3 together — "the firmware runs its own tasks": a cooperative two/three-task scheduler on the
executed boot state (display + UI session + input), the `0x67000000` tick model, and the consumer-menu controller search
over the registered object graph. Success criteria: foreign acknowledgements produced by the display task's own code;
`DEBUG_MODE EN` completes; a consumer screen class identified by execution, not by name.
