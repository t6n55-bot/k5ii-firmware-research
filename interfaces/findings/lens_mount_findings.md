# K-5 II 1.04 — lens mount contacts (static findings)

The KAF-mount lens contacts are an externally accessible electrical interface with
a bidirectional digital protocol. Not assigned to one of the four tasked analysts;
covered here because it is the most *capable* external bus in the camera.

Image `k5ii.rom`, runtime = file offset + 0x10000000. Evidence: `evidence/uart_evidence.txt` (shared) and this file's inline listings.

## Finding L1 — Lens communication is a rich bidirectional protocol, but is NOT directly driven by the main CPU

1. **Interface/subsystem:** lens-mount contact serial communication (aperture,
   AF/MTF/distance data, and lens-CPU firmware read/write).
2. **Firmware addresses:**
   - Lens service/debug-menu commands cluster at `0x1060db10` (`C:\LENSCPU.bin`),
     `0x1060fb56` (`LENS_COMUNICATION_CHECK`), `0x1060fe16` (`VLENS_CTRL`),
     `0x1060fe36` (`LENS_CPU_FIRMUP`), `0x1060fe56` (`LENSROM_LOAD`), `0x1060fe76`
     (`LENSROM_STORE`).
   - Lens info message handlers `SetLensInformationData` `0x1049578c`,
     `SetLensCpuInformationData` `0x10495e20` — in the SAME message-dispatcher
     module (`0x10495xxx`) as strobe/battery/switch data.
   - Raw lens-comm-byte debug dump at `0x10247ea0`ff (labels `LC00-`/`LC07-`/`LC21-`/`LC28-`, 7 bytes/row).
3. **Hardware registers:** NONE in the reachable lens code. The lens service
   region `0x1060da00-0x10610000` issues no `0x40xxxxxx` MMIO; the `0x10247exx`
   dump reads a **cached stack snapshot** (`ldub @(r14,-45)`…`-32`), not a live
   serial register.
4. **Call chain:** low-level lens contact clocking → (sub-CPU) → CPUCOM →
   `Set{Lens,LensCpu}InformationData` message → cached lens-info object → debug
   dump / service commands. The main-CPU side only consumes the cached image.
5. **Inferred external function:** lens identification, aperture/AF control, MTF
   and distance data, and — notably — **lens-CPU firmware read/write** over the
   mount (`LENS ROM DAT SD=>CAMERA` / `CAMERA=>SD`, `LENS CPU F/W UPDATE`).
6. **Direction:** bidirectional (both info in and control/firmware out), framed.
7. **Evidence level:** *statically established* that the protocol and its
   read/write capability exist; *statically established* that the reachable
   main-CPU code accesses only a cached image, not MMIO; *inferred* that the
   physical lens serial clocking is owned by the sub-CPU and bridged via CPUCOM.
8. **Unresolved:** the physical lens-comm peripheral/register block and its
   owner (sub-CPU vs an unlocated main-CPU driver); the LENSROM transport.
9. **Next step:** determine whether `LENSROM_LOAD/STORE` clocks the mount directly
   from the main CPU (search their sub-handlers for MMIO / a serial FIFO) or
   issues CPUCOM commands to the sub-CPU. That decides whether the mount is a
   main-CPU-owned bus.

## Characterization — lens mount
Bidirectional; dedicated framed protocol; NOT a main-CPU GPIO/peripheral in
reachable code (data is CPUCOM-bridged cached image). Externally accessible
(contacts are exposed), but firmware ownership of the physical layer is the
sub-CPU (inferred), so it is not a main-CPU observation point. Possible passive
observation point at the physical mount contacts (protocol unknown without a
probe); not a controllable telemetry channel from main-CPU firmware.
