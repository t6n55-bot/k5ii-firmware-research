# K5II RAM-dump feasibility (M10)

Can we get the camera's runtime RAM (specifically the UI object region `0xc0******` with a menu open)
off the device, to unblock M9.2/M9.3? Offline firmware analysis of the camera's own dump/debug
capabilities. **Verified vs hypothesis labelled.** 2026-10-21.

## Short answer
**There is no confirmed built-in, user-reachable path that dumps an *arbitrary* RAM range to a readable
medium.** The firmware *contains* a general memory-dump routine, but it is **unreferenced** (no trigger
in this image), and every *reachable* debug/dump path emits **firmware-decided** content, not a targeted
region. The practical options are ranked below — but the **recommended unblock is offline emulation of
the firmware's own activation path** (no hardware, in-scope), which reconstructs the same runtime state a
dump would give.

## What the firmware actually has (verified)
| capability | address | reachable? | output | arbitrary RAM? |
|---|---|---|---|---|
| **general hexdump** `Memory Dump %08X-%08X` | `0x101f5b76` | **NO** — 0 refs (unreferenced/dead) | UART (I/O 0x60) | yes (if it could be reached) |
| **debug print** | `0x101f5ac6` → sink `0x101f5a5c` | yes (firmware calls it) | **UART I/O bank 0x60** (output-only) | no — firmware picks what to print |
| **`C:\Debug.txt`** logger | writer `0x1050f0dc` | yes (DEBUG MODE) | **SD card** (hardware-free) | no — subsystem logs only |
| **AE/STROBE/EEPROM/DEBUG RAMDUMP** | `0x104fd794`… | yes (capture debug) | UART | no — specific subsystem state |
| **service dumps** (CPU/DSP/EEPROM/`KB###*.BIN`, recovery FW) | `0x104b****` | yes (service mode) | SD | no — flash/calibration regions |
| **AUTORUN script engine** (`$`-cmds) | dispatcher `0x10609c72`+ | yes (`SCRIPT_EN_MODE` via dev mode) | **returns query VALUES to the script** | **no** — `$`-cmds are specific forwarded-command queries (e.g. `$16` battery, `$0,9` state), not arbitrary memory, and do **not** write C:\ files |
| **SD file dumps** (AeDa/SYSPARAM/Ref) | logger `0x1050efda`, dispatcher `0x105145ba` (vt `0x1078c5bc` slot8) | service/factory sequences only | SD files | no — service-internal, specific content; **NOT script-reachable** |

Supporting facts: the UART sink `0x101f5a5c` writes I/O bank `0x60` (confirms the output-only console);
`C:\Out%04d.raw` (`0x1078a3ec`) is a raw **image** capture dump (capture region `0x104f9xxx`), not script
memory; the service/text commands (`CAM_LOG_DAT_READ`, `OPEN_DEBUG_MENU`, …) are a strcmp cascade with no
memory-dump verb; the `$`-command result dispatcher is a jump table at `0x1079e984`.

## Physical-dump options, ranked
1. **AUTORUN `$`-script queries** — hardware-free and **already confirmed working** ([[k5ii-sd-debug-channel]]),
   but it returns only **specific forwarded-command VALUES** (e.g. `$16` battery, `$0,9` state) — a fixed set
   of getters, **not** an arbitrary-address read, and it does **not** write C:\ files. The SD file dumps
   (AeDa/SYSPARAM/Ref) are a **service/factory-internal** virtual-dispatch op (logger `0x1050efda` via
   dispatcher `0x105145ba`), with **zero** refs from the script engine — so **scripts cannot produce a RAM
   dump.** (This refutes the earlier "FILEOUT could dump memory" hope.)
2. **UART debug capture** — needs hardware: locate the UART test pads (physical probing;
   [[k5ii-debug-uart-console]]) and a 3.3 V USB-UART adapter; the console is **output-only**, so you can
   only *capture* what the firmware autonomously prints (asserts, subsystem state) — **not** a targeted
   `0xc0******` dump, and the one routine that could (`0x101f5b76`) is unreferenced. Non-destructive but
   invasive (open the camera).
3. **`C:\Debug.txt` (DEBUG MODE)** — hardware-free, but only subsystem logs; unlikely to contain the UI
   object snapshot we need.

## Recommended unblock: reconstruct the state OFFLINE (no dump needed)
The RAM state M9.2/M9.3 need is **produced by firmware code we can already run**: the menu **activation
path** (`ctor 0x10611458 → base ctor 0x1060ca62 → onOpen 0x10611674`) builds the menu object (vtable at
obj+0x58, selection, flags) and performs the **registration** that M9.3 identified as the handler-caching
step. Executing that chain in `fr_emu` (with the alloc/RTOS services we've already partially modelled)
yields the **same object + registration state** a physical dump would show — **hardware-free, fully
offline, in-scope, reproducible**, and it directly targets the M9.3 question (how the handler pointer is
cached) rather than hoping a physical dump happens to capture it. We already executed the ctor-built
object in M8; the new step is to run **onOpen** and trace the registration.

## Verdict
- **Physical arbitrary-RAM dump:** **no reachable path.** The script engine only returns a fixed set of
  query values and can't write files (refuted); the SD file-logger is service-internal and not
  script-reachable; the hexdump is dead code; UART is output-only, needs hardware, and gives firmware-chosen
  content. A targeted `0xc0******` snapshot with a menu open is **not obtainable** from this firmware by the
  user without a code-execution path (which the project forbids).
- **Recommended:** pursue the **offline activation emulation** instead (run `onOpen 0x10611674` in `fr_emu`,
  trace the registration → cached handler). It needs **no dump at all** — it reconstructs the same runtime
  state from firmware we can already run, and directly targets the M9.3 question. This is the in-scope unblock.

## Boundary
Offline analysis only. Any physical path above would be run by the user on their own camera using
**existing firmware features** (no modified/flashed firmware, no persistent writes). Nothing here is a
camera modification.
