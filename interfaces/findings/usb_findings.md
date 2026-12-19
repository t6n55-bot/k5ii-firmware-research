# USB / proprietary side-connector stack — findings

Pentax K-5 II v1.04 firmware (`k5ii.rom`). Fujitsu FR CPU. runtime = fileoffset + 0x10000000.
Static, offline analysis only. No camera, no bus capture. Raw evidence:
`evidence/usb_evidence.txt`. Decoder is a conservative FR30 subset (see BRANCH_CONTEXT.md);
where a boundary could be wrong I say so.

Evidence labels used exactly as defined: **statically established / inferred / unknown**.
No physical-proof claims are made (no camera in this branch).

Scope note: this covers the USB device stack only. The AUTORUN shutdown/freeze problem was
not touched.

---

## Summary of what the USB side-connector is (and is not)

- The connector exposes a **USB 2.0 device** implementing (at least) **two data-transport
  personalities**: **USB Mass Storage Class Bulk-Only Transport (BOT/SCSI)** and a
  **still-image PTP/MTP** stack (`PtpFileService` + `MTPClassDriver`). Both are statically
  established from signatures and named-object registration.
- Descriptors and identity are **built at runtime by C++ objects**; they are **not** stored
  as static descriptor byte tables in the image (negative result, proven).
- The whole stack is **C++ with multiple-inheritance vtables**, so most call chains bottom
  out at an indirect `call @rN`; producer→consumer tracing past a vtable is not statically
  resolvable with the available tooling. This is the main limiter on depth below.
- **"PC DEBUG" and "PC VENDOR"** are NOT USB personalities — **CORRECTED (see Finding 5):**
  they are two **on-screen labels** (bits 9/10 of an 11-bit display-visibility mask) drawn by
  a C++ display-list object, with no USB command surface. The prior "USB personality / bit
  25/26" reading was an FR `lsl2` decode error.
- **No statically-established path** connects the USB stack to the on-camera **script engine**
  (`0x10609468`) or the **"$" command handler** (`0x1060b03a`). This is a deliberately-checked
  negative result, not an omission.
- The USB protocol cluster **does not touch 0x40xxxxxx peripheral MMIO** at all; the USB
  hardware device-controller driver is a separate, as-yet-unlocated lower layer.

---

## Finding 1 — USB device protocol/class framework (object graph)

1. **Interface/subsystem:** USB device stack top layer — `CUsbDeviceProtocolFactory`, the
   class/service objects it builds.
2. **Firmware addresses:** factory-naming sites `0x10605b42`/`0x10605b48` and
   `0x10605e32`/`0x10605e3a`; string `(CUsbDeviceProtocolFactory)` @`0x1079df80`.
   Common object helpers: allocator `0x1062e6a8`, named-object register `0x1062e6e0`.
3. **Hardware registers:** none in this layer (see Finding 7).
4. **Call chain:** `<vtable/init>` → allocator `0x1062e6a8` → `0x1062e6e0(name,…)` registers a
   named object → per-personality service objects constructed. Producer/consumer past the
   ctor is via vtable and not resolved.
5. **Inferred external function:** the object factory that instantiates the USB device
   personalities presented on the connector.
6. **Direction:** bidirectional (framework).
7. **Evidence level:** *statically established* that these named objects exist and are
   registered; *inferred* that this is the top of the device stack (from the class names).
8. **Unresolved:** the concrete list of personalities the factory can build; the vtable
   targets; which object owns the endpoint set.
9. **Next step:** build a vtable resolver (read the funcptr arrays at `0x1079e1xx–0x1079e2xx`)
   and label the virtual methods in `0x10607xxx`, then walk the factory's build list.

---

## Finding 2 — USB Mass Storage Class, Bulk-Only Transport (BOT/SCSI)

1. **Interface/subsystem:** USB MSC BOT transport (CBW/CSW), i.e. the camera's "card reader"
   USB mode.
2. **Firmware addresses:** CBW parser entry `0x105f219e` (body shown `0x105f21b0–0x105f2258`);
   CBW-signature compare `0x105f21d4` (`ldi:32 #0x43425355`); CSW builder `0x105f22ee`
   (`ldi:32 #0x53425355` @`0x105f22f8`). Field readers `0x105ef564`, `0x105ef3de`,
   `0x105ef5ae`.
3. **Hardware registers:** none in this layer; operates on an SDRAM packet buffer.
4. **Call chain:** bulk-OUT endpoint delivers 31-byte packet → CBW parser validates
   `dCBWSignature==0x43425355`, `length==0x1f`, `bCBWCBLength<=0x10`, extracts
   `dCBWDataTransferLength`(off 8), `bmCBWFlags` dir bit 7 (off 0xc), `bCBWLUN`(off 0xd),
   stores CDB ptr at obj+0x10 → SCSI CDB consumer (not located) → CSW builder `0x105f22ee`
   emits `dCSWSignature==0x53425355` on bulk-IN.
5. **Inferred external function:** mass-storage access to the SD card over USB (host mounts
   the card). Standard, non-privileged.
6. **Direction:** bidirectional (bulk IN + bulk OUT).
7. **Evidence level:** *statically established* (the CBW/CSW signatures, the 31-byte and
   16-byte CDB checks, and the field offsets are exactly the BOT spec).
8. **Unresolved:** the SCSI opcode dispatch table (INQUIRY/READ10/WRITE10/…) — the CDB
   consumer that reads obj+0x10 was not located; whether any vendor-specific SCSI opcode
   exists.
9. **Next step:** find readers of obj+0x10 (the CDB pointer) to locate the SCSI opcode switch;
   inspect it for non-standard opcodes.

---

## Finding 3 — PTP / MTP still-image transport

1. **Interface/subsystem:** PTP (PIMA 15740) / MTP transport — `PtpFileService`,
   `MTPClassDriver`.
2. **Firmware addresses:** `PtpFileService` ctor `0x105f694c` (string @`0x1079c704`), allocates
   a `0xDBC00` (~900 KB) transfer buffer (`ldi:20 #0xdbc00` @`0x105f6952`/`0x105f6974`);
   `MTPClassDriver` ctor `0x10601ef2` (string @`0x1079d964`), sets flags at obj+0x148/0x149.
3. **Hardware registers:** none in this layer.
4. **Call chain:** device factory → construct `PtpFileService`/`MTPClassDriver` named objects →
   (vtable) bulk endpoints feed a PTP container parser → operation dispatch. The parser and
   op-dispatch are behind vtables and were not reached statically.
5. **Inferred external function:** tethered still-image transfer / MTP — this is the personality
   host tools (incl. PkTriggerCord) talk to. The model id below is what such tools read.
6. **Direction:** bidirectional.
7. **Evidence level:** *statically established* that a PTP file service and an MTP class driver
   are constructed and named; *inferred* that they back the connector's PTP/MTP mode.
8. **Unresolved:** the PTP operation-code dispatch and, critically, **whether any vendor PTP
   opcodes (0x9xxx) exist and what they reach** (see Finding 6). The 444-byte status buffer
   PkTriggerCord expects was not located as a static structure.
9. **Next step:** locate the PTP container header parser (containerType 1/2/3/4, then the
   opcode field) and dump its opcode dispatch table; specifically look for 0x9xxx entries.

---

## Finding 4 — Device identity / descriptors are runtime-built (NOT static tables)

1. **Interface/subsystem:** USB device/config/string descriptors and identity.
2. **Firmware addresses:** identity block @`0x10000014`: bytes `00 01 2f 70 | 01 04 | 15 0c`
   = **model 0x00012f70, firmware version 1.04**; strings @`0x10000024`+ =
   `PENTAX RICOH IMAGING…`, `PENTAX K-5 II`, `Version 1.04`, `PENTAX`, `K-5 II`,
   `DSC_K-5_II` (mirror copies at `0x10800000`, `0x109ffff0`, `0x10a00064`).
3. **Hardware registers:** n/a.
4. **Call chain:** descriptor builder objects (vtable) assemble descriptors from the identity
   strings at request time; not a static table lookup.
5. **Inferred external function:** enumeration identity — VID/PID/bcdDevice/strings and the
   PTP DeviceInfo model number `0x12f70` that host software keys on.
6. **Direction:** output (device→host during enumeration).
7. **Evidence level:** *statically established* negative result: no USB device descriptor
   (`12 01 …`), config descriptor (`09 02 …`), or Pentax VID `0x0A17` (`17 0a`) exists as a
   descriptor-shaped byte table anywhere in the image (searched; all `12 01`/`17 0a` hits are
   code/data noise). Model id `0x00012f70` **is** present, but in the firmware header, not a
   USB descriptor. *Inferred:* descriptors are constructed at runtime.
8. **Unresolved:** the actual VID/PID/bcdDevice values and endpoint descriptors (EP addresses,
   `wMaxPacketSize`) — these are computed at runtime and were not reconstructed; the 444-byte
   status buffer format.
9. **Next step:** find the GET_DESCRIPTOR handler (setup `bRequest==6`) and trace the buffer it
   fills to recover the assembled descriptor bytes, including endpoint numbers.

---

## Finding 5 — "PC DEBUG" / "PC VENDOR" are ON-SCREEN DISPLAY LABELS, not USB personalities

> **CORRECTED 2026-09-30 (verified in-session).** The original Finding 5 called
> `0x105ea6ec` a "USB personality selector." That is WRONG. `0x105ea6ec` is a
> **virtual method of a C++ display-list / OSD object** (a debug/service info
> *screen*), not a USB transport. "PC DEBUG"/"PC VENDOR" are two **on-screen items**,
> not USB wire modes, and their bit positions are **9 and 10**, not 25/26 — an FR
> `lsl2` decode error (`LSL2 #u4` shifts by *u4+16*, so `lsl2 #6`+`bp` tests bit
> `31-(6+16)=9`). This cluster calls no USB-stack function, touches no MMIO, and
> reads/writes no memory or flash — it has **no command surface of its own**.

1. **Interface/subsystem:** an on-screen display-list ("debug/service info screen")
   C++ object — NOT USB.
2. **Firmware addresses:** object method (true entry) `0x105ea6ea` (`st dr1,@-r15;
   enter #8`), installed as vtable words at `0x1079b0e0` and `0x1079b110` (**0 direct
   callers — reached only via vtable; verified**). Class ctor `0x105ea450` installs
   multiple-inheritance vtables `0x1079b0ac`→obj+0, `0x1079b0e4`→obj+4,
   `0x1079b0fc`→obj+0x18; visibility bitset at obj+0x1c (init `0x101f4dbe`;
   test/set/clear `0x101f4e50/4e30/4e18`). PC DEBUG item builder `0x105eaad8` (string
   `"PC DEBUG"`@`0x1079b098`), PC VENDOR item builder `0x105eab1a` (string
   `"PC VENDOR"`@`0x1079b0a1`).
3. **Hardware registers:** none.
4. **Call chain:** the method reads an **11-bit visibility mask** at obj+0x1c
   (`0x101f4e50`, mask `0x7ff`; verified), then runs a ladder of `lsl2 #N`+`bp` bit
   tests; each set bit adds one on-screen item. **bit 9 (`lsl2 #6`@`0x105ea7f2`) → PC
   DEBUG (`0x105eaad8`); bit 10 (`lsl2 #5`@`0x105ea7fe`) → PC VENDOR (`0x105eab1a`)**
   (verified; mask `0x7ff` = exactly 11 tests over bits 0–10). Sibling bits render
   version telemetry — `"DSP VER:%d.%02d.%02d.%02d"`@`0x1079b114`, `"CPU VER:…"`
   @`0x1079b13c` — via the shared OSD formatter `0x106ee182`. Each item builder calls
   `0x10594c34(*(obj+0x3c), mode=0x04000005)` to fetch a child list item, then
   `0x101f756e(child, name)` to label it, then a child vtable call at +0xc. PC DEBUG
   and PC VENDOR select the **same** child (mode `0x04000005`), differing only by
   name. Item-enable method `0x105ea530` maps event IDs `0x01150001..0x0115000b`
   through jump table `0x1079b168`, each setting a mask bit.
5. **External function:** draws a service/debug **information screen** listing version
   info and mode labels; "PC DEBUG"/"PC VENDOR" are captions on that screen. The menu
   string "DEBUG MODE" (@`0x10710240`, from menu code `0x10245f6c`) is a separate,
   unrelated on-screen item.
6. **Direction:** n/a (display output).
7. **Evidence level:** *statically established (verified)* that this is a display-list
   object with an 11-bit visibility mask and that PC DEBUG/VENDOR are bits 9/10 items;
   *inferred* (naming + coordinate-like immediates `0x240/0x90/0xc0/0xf0`) that the
   screen is specifically the PC-connection / debug-info display.
8. **Not USB (proven):** a distinct-target scan of `[0x105ea400,0x105eae00)` finds
   NONE of the USB anchors (CBW `0x105f219e`, CSW `0x105f22ee`, PtpFileService
   `0x105f694c`, MTPClassDriver `0x10601ef2`, factory `0x10605b42`) and zero
   `0x40xxxxxx`/`0x0c00xxxx`/low-I/O immediates; vtable `0x1079b0ac` is referenced
   only by this class's own methods. **No USB command surface here, nothing to expose.**
9. **Unresolved:** what fires the `0x0115000X` enable events (menu action / service
   jig / USB-connect state) — producer not traced; the child vtable target at +0xc for
   mode `0x04000005` (needs a vtable resolver). **The real USB vendor-command surface,
   if any, is NOT here** — it would be the MSC SCSI CDB dispatch and the PTP/MTP
   operation dispatch (Findings 2/3/6), both still behind unresolved vtables.

---

## Finding 6 — Vendor / service / diagnostic opcodes over USB

1. **Interface/subsystem:** vendor-specific command surface (PTP 0x9xxx and/or vendor SCSI and/or
   USB vendor control requests).
2. **Firmware addresses:** none proven. Candidate anchors only: PTP stack (Finding 3), MSC CDB
   consumer (Finding 2). (NOT the PC VENDOR/PC DEBUG handlers — Finding 5 is corrected: those are
   display-list items, not a USB command surface.)
3. **Hardware registers:** n/a.
4. **Call chain:** not established.
5. **Inferred external function:** possible vendor command channel (this is exactly what
   PkTriggerCord-style tethering and any service tooling would use).
6. **Direction:** would be bidirectional.
7. **Evidence level:** **unknown.** No vendor opcode dispatch table was located; the relevant
   dispatch lives behind vtables not resolved in this pass.
8. **Unresolved:** everything about the vendor opcode set and whether it reaches diagnostics,
   memory read/write, logging, or the script engine.
9. **Next step:** recover the PTP opcode table (Finding 3 step) and the SCSI opcode table
   (Finding 2 step); enumerate any 0x9xxx / vendor entries and trace each target.

---

## Finding 7 — USB hardware controller MMIO is NOT in the protocol cluster

1. **Interface/subsystem:** USB device-controller (UDC) hardware driver — the layer that would
   own the 0x40xxxxxx MMIO.
2. **Firmware addresses:** the protocol cluster `0x105e0000–0x10608000` uses **only** SDRAM state
   (blocks `0xC0000000` ×70, `0xC0060000` ×84; e.g. `0xC0006bc4`, `0xC006aacc`) plus one magic
   `0x43425355` (@`0x105f21d4`, the BOT signature). No `0x40xxxxxx` immediate appears in it.
3. **Hardware registers:** **unresolved.** No USB controller MMIO block identified. (The
   BRANCH_CONTEXT MMIO map lists candidate peripheral blocks but none is tied to USB here.)
4. **Call chain:** protocol layer → (vtable) → HAL/UDC driver (separate module) → MMIO. The HAL
   was not located.
5. **Inferred external function:** the electrical USB device controller behind the connector.
6. **Direction:** bidirectional.
7. **Evidence level:** *statically established* negative result — the identified USB cluster does
   not access peripheral MMIO. *Unknown* — the UDC register block.
8. **Unresolved:** which 0x40-block is the UDC; the register-level init/enumeration sequence;
   endpoint FIFO registers; VBUS/connect sensing.
9. **Next step:** resolve the endpoint object's vtable methods (`0x10607xxx`) down to the leaf
   that writes `0x40xxxxxx`, or scan the whole image for functions that both write a single
   0x40-block and are called from the USB init path; that block is the UDC.

---

## Finding 8 — SD-card firmware update path is separate from USB

1. **Interface/subsystem:** firmware-update flow (relevance: it is a plausible "privileged"
   path; confirming it is card-based, not USB, bounds the USB attack surface).
2. **Firmware addresses:** update UI/state strings @`0x106f17bc–0x106f19fc`
   (`DETECTED CPU/DSP/BOTH/ETC/SR F/W FILE`, `PROGRAM UPDATE`, `UPDATING CPU FIRMWARE`,
   `ERASE/PROGRAM`, `EJECT CARD`); also `UPDATING DSP/CPU/SR FIRMWARE` @`0x106f1210`+.
3. **Hardware registers:** not examined (out of scope for this pass).
4. **Call chain:** "DETECTED … F/W FILE" (file found on card) → version compare/UI → erase/program.
   Driven from the card/file layer, not the USB endpoints.
5. **Inferred external function:** firmware update from an SD-card file (`fwdc216b.bin`-style).
6. **Direction:** input (file → flash).
7. **Evidence level:** *statically established* that these are card/file-oriented update strings;
   *inferred* that the primary update path is the SD card, not USB.
8. **Unresolved:** whether any USB/PTP vendor opcode can also push firmware (not found, not
   disproven). (Not "PC VENDOR" — that is a display label, not a USB opcode; see Finding 5.)
9. **Next step:** after recovering the PTP/vendor opcode tables (Findings 3/6), check whether any
   opcode reaches the same erase/program routine these strings annotate.

---

## Interface characterization (as requested)

- **Input / output / bidirectional:** **bidirectional** — a USB 2.0 device endpoint set (control
  EP0 + bulk IN/OUT, plus interrupt for MTP events). Statically established that bulk IN/OUT
  carry both BOT (CBW/CSW) and PTP/MTP containers.
- **GPIO / peripheral / protocol:** **protocol interface** (a full USB device stack), riding on an
  on-chip **USB device controller peripheral** whose MMIO block is **unresolved** (Finding 7).
  It is not a bare GPIO/discrete line.
- **Accessible software command protocol:** **yes** — two established command surfaces:
  (a) SCSI CDBs over MSC BOT, (b) PTP/MTP operations. Consumer/host software can drive both
  today. (There is no "PC VENDOR/PC DEBUG USB personality" — that was a misread; see Finding 5.)
- **Possible passive observation point:** low value. Nothing here logs to the connector passively;
  it is a request/response device. A host-side USB capture (physical, out of scope) would be the
  observation method, not a firmware tap.
- **Possible future telemetry channel:** **plausible via PTP/MTP or a vendor opcode**, since the
  PTP service already owns a ~900 KB transfer buffer and a bidirectional container protocol. This
  is *inferred* potential, not a demonstrated channel; it depends on Finding 6.
- **Unknown:** the UDC MMIO/registers; concrete descriptor bytes incl. VID/PID and endpoint
  numbers; PTP/SCSI/vendor opcode tables; any USB→firmware-update or USB→script-engine bridge
  (the script-engine bridge was specifically checked and **not** found). ("PC VENDOR/PC DEBUG"
  is resolved — a display screen, not a USB mode; see Finding 5.)

## Honest unresolved-items list

1. USB device-controller MMIO block and register-level init — **unknown**.
2. Assembled descriptor bytes (VID/PID/bcdDevice, endpoints) — not reconstructed.
3. SCSI opcode table and any vendor SCSI opcode — not located.
4. PTP operation dispatch and any 0x9xxx vendor opcodes — not located; 444-byte status buffer
   not found as a static structure.
5. "PC VENDOR" / "PC DEBUG" — **RESOLVED (not a USB item):** they are two on-screen labels in a
   display-list object (bits 9/10 of a visibility mask), no USB command surface. See Finding 5.
6. USB → script engine / "$" handler bridge — **checked, not found** (negative result).

All depth limits trace to one cause: the stack is C++ vtable-dispatched and the tooling does not
yet resolve vtable targets. Building a small vtable resolver is the single highest-leverage next
step and unblocks Findings 1, 3, 5, 6, and 7.
