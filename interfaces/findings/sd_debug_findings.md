# K-5 II — the SD card as a debug / telemetry medium (static findings)

Compiled 2026-09-30. Question: *can the SD slot serve as a debug channel?* Answer:
**yes — the firmware already uses it as its primary service/debug I/O medium.** This
is the zero-hardware analogue of the UART console: telemetry lands in files on the
card, no pad/probe needed. ROM `k5ii.rom` sha `c551371f…`; runtime = fileoffset +
0x10000000.

## SD1 — "C:\" is the SD card. *[inferred — strong]*
The `C:\` drive holds, together: the **firmware-update images** (`C:\KB536.BIN`,
`C:\KB536C/S/B.BIN`, `C:\FWDC216D/C/S/B.BIN`, `C:\KBCHG.BIN` — K-5 II updates load
from the SD root), the **AUTORUN `.536` scripts** this project runs, and a large
family of **service/test output files** (below). A single-slot camera with no
internal user storage ⇒ `C:` = the inserted SD card. (`C:\KB536.BIN` referenced
twice, e.g. the update-file check.)

## SD2 — A service file-logging engine writes diagnostic files to the card. *[statically established]*
- **Filename dispatcher** ~`0x1050f0ac`: a jump table (`jmp @r12` at `0x1050f0aa`)
  that, per operation, loads one `C:\…` path into `r5` from fields of a large context
  object (`r8 + 0x21d8 / +0x104 / +0x1c4 / +0x108`) and branches to common code.
  `C:\Debug.txt` is selected at **`0x1050f0da`** (`ldi:32 #0x1078c06c,r5`); sibling
  filenames at `0x1078c07c/8c/9c…` are selected by adjacent cases.
- **Common file op** at `0x1050f1d4` → calls the stdio-like file layer **`0x106ee51a`**
  (same C-library neighborhood as printf `0x106ee182`, strlen `0x106ee528`).
- **`C:\SYSPARAM.TXT`** (system parameters, text) referenced at **`0x104a5eb4`**.

## SD3 — The diagnostic file family on the card. *[statically established: strings]*
Text/telemetry: `C:\Debug.txt`, `C:\SYSPARAM.TXT`, `C:\Ref%04d.txt`,
`C:\AeDa%04d.txt` (AE data), `C:\CAF%04d.txt` (contrast-AF data). Binary/raw:
`C:\Dfct_2/3/4.raw` (defect-pixel maps), `C:\AF%04d.srm`, `C:\Exp_%04d.raw`,
`C:\Dark%04d.raw`, `C:\Out%04d.raw`, `C:\Resu%04d.raw`, `C:\SR%04d.bin`,
`C:\Comp.raw`, `C:\Main.jpg`/`Sub.jpg`/`Thumb.jpg`. Also `C:\GPS`, `C:\FWLS000.BIN`.
These are the factory/service diagnostic dumps — exactly the kind of internal state
the UART console would have emitted, but as files.

## SD4 — A DEBUG MODE toggle exists. *[statically established] / [inferred] what it gates*
- **Menu handler `0x10245f40`**: builds the item via display-list child-getter
  `0x10594c34(mode=0x010b0001)`, reads a **state flag at global `0xc000468c`**, and
  names the item (`0x101f756e`) `DEBUG MODE` (`0x10710240`) or the enabled-variant
  string (`0x10710234`) accordingly.
- On-screen state strings: `DEBUG MODE       <EN>` (`0x1079fd34`) /
  `DEBUG MODE       <DIS>` (`0x1079fd4c`); confirm prompt `DISABLE DEBUG MODE ?`
  (`0x10760c50`); also `DEBUG MODE DISABLE` (`0x1070794c`), `DISABLE DEBUG MODE`
  (`0x10760c2c`), `DAC_DEBUG_MODE_BREAK` (`0x10780158`).
- *Inferred (not yet proven):* enabling DEBUG MODE (flag `0xc000468c`) is what arms
  the on-screen debug and/or the `C:\…` file dumps. The exact gate is unconfirmed.

## Why this matters
This is the **best hardware-free observation channel found so far**. Unlike the UART
(needs locating a pad + a logic analyzer), SD-card debug output needs no modification:
enable the mode / trigger the service path, operate the camera, pull the card, read
`Debug.txt` / `SYSPARAM.TXT`. It complements the AUTORUN `$`-script *input* channel
already in use — SD is both the command-in and the telemetry-out medium.

## Open questions / next static steps
1. **Trigger & gate:** what invokes the `0x1050fxxx` logger — is it gated by DEBUG
   MODE (`0xc000468c`), by a separate service/factory mode, or reachable from an
   AUTORUN `$` command? (If a `$` command reaches it, telemetry is available *today*
   with tools already in hand.) Next: find the function containing `0x1050f0ac` and
   xref its callers; check the `$`-command table for any file/debug op.
2. **DEBUG MODE reachability:** is menu item `0x10245f40` in the normal UI or a
   service menu? What else does `0xc000468c` gate? xref `0xc000468c` readers.
3. **Content:** what values are written into `C:\Debug.txt` / `C:\SYSPARAM.TXT`
   (trace the writers that select those names → the data they serialize).

## Boundary note
Reading service/debug files the firmware writes to the card = pure observation, in
bounds. The `C:\KB536.BIN` firmware-update path is the code-*loading* side and is out
of scope for weaponization (custom-firmware construction); this file documents only
the read/telemetry use of the card.

## SD-logger trigger/gate — RESOLVED (2026-10-20): NOT reachable from AUTORUN `$`
Direct answer to "can a `$` command make the camera write C:\Debug.txt / the service
dumps?" **No.** *[statically established]*
- The logger `0x1050efda` has a single, airtight path up: `0x10515c24` (one caller) →
  `0x10515c0a` (one caller) → `0x10514b7a`, i.e. it is invoked ONLY as one operation
  (file-selector case) inside the **service state-machine dispatcher** (~`0x105145bc`),
  which steps an operation list held in a service object (fields +0x34/+0x38/+0x80).
- **The AUTORUN script engine (`0x1060xxxx`) makes ZERO references into the service
  subsystem (`0x10514xxx`/`0x10515xxx`)** (whole-image ldi:32 scan). The service
  dispatcher has no ldi:32 callers and appears in no vtable — it is driven by
  PC-relative calls *inside* the service/test subsystem's own flow (factory/service
  sequencer), not by scripts or the forwarded-command interface.
- The only bridges from the `$`/forwarded-command region (`0x105cxxxx`, 7 refs) into
  the service subsystem target **read-only query getters** (`0x10514dea`, `0x10514f46`,
  `0x10514f5c` — return pointers/fields at service obj +0x2a8/+0x2b8), NOT the logger.

### What IS script-reachable (the real telemetry path)
`$`/forwarded commands can **query** service data (the getters above) and return values
into the script response / `%` variables — this is the same mechanism the existing
`$16` battery and `$0,9` state queries already use. So scripted telemetry returns
VALUES to the script; it does **not** make the camera write diagnostic FILES to the
card. The file-dump logger is a service/factory-internal operation.

### Still open (bounded)
The exact service-mode/factory entry that drives the logger sequencer is reached via
PC-relative short calls within `0x10514xxx` and is not resolved here (needs short-call
xref tooling / the C++ vtable resolver). It is confirmed NOT the script path. Whether
the DEBUG MODE flag `0xc000468c` enables that sequencer is unproven.

## SD-logger trigger — RESOLVED via the new resolver (2026-10-20)
Built `tools/resolve.py` (vtable + fn-table + short-call resolver; validated on the
display vtable `0x1079b0ac`). It broke the "reached via calls we can't see" wall and
traced the full chain the logger hangs off:

```
logger 0x1050efda  (writes C:\Debug.txt / dumps)
  <- 0x10515c24 / 0x10515c0a / 0x10514b7a   (single short-call chain)
  <- service dispatcher 0x105145ba = VIRTUAL METHOD, slot[8] (+0x4c) of vtable 0x1078c5bc
  <- service object ctor 0x10513a0c  (installs MI vtables 0x1078c5bc/0x1078c614/0x1078c62c)
  <- factory 0x10516f0e  (allocates 0x358 bytes + constructs the service object)
  <- service-manager vtable 0x1078c864 (factory is a method; methods 0x105171a0/16ff0/17062/17102)
```
**Conclusion:** the logger belongs to a layered **C++ service-subsystem object**,
invoked entirely through virtual dispatch (why it was invisible to ldi:32 xref). The
dispatcher (slot[8]) steps an operation list and calls the logger when an op is a
file-write. The subsystem is created by a factory/registration pattern (manager vtable
`0x1078c864`), i.e. constructed as part of subsystem init — not reached from the AUTORUN
script or a trivial menu action. The file dumps fire when this service object is handed
an operation sequence containing a file-write op (service/factory operations). *[statically
established chain; the specific operation-sequence source is the service/factory layer.]*

Tool: `tools/resolve.py` — `vtdump <vt>`, `vtof <func>`, `vtfind`, `table <addr>`,
`rcall <addr>`. Reusable for the USB SCSI/PTP dispatch and any other vtable-blocked trace.
