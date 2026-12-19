# K5II — M64: the dial chain's consumer and the 0x45 reply (item 7), the second FR image's chip and its 0x46/0x48 report (item 8); item 9 left out

PENTAX K-5 II v1.04, main image sha256 `c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c`. Offline only.
Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. 2026-11-20. Items 7–9 of `K5II_M64_RESEARCH_BACKLOG.md`.
Investigation notes: `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §51. No new module; test R62a; everything in this report is read
from the ROM image and the recorded run summaries (STATIC unless marked).

## 0. Result in one paragraph

M61's "dial consumer" `0x105e7536` is not one: it is `KeyEvent::is_key_level(event, 0x1e)`, a lever test.  The dials are two **key ids
of the KeyEvent class**, 0x2a and 0x2b, which the key descriptor table maps to the switch image's bytes 9 and 10 with mask 0xff, and
the class exposes them like any key (level / pressed / value, the value slot returning the signed byte).  The 0x45 reply's payload is
never read: the completion routes it to the power manager's slot-7 callback, which only records "reply received" and forwards an
event — a neutral payload is anything (EXECUTED since M50).  The second FR image is **KB536C.BIN**: the updater writes that file to a
device whose flash begins at 0x80000, the image's link address, while KB536S.BIN is the 256 KB XOR-coded FM3 image and KB536B.BIN the
tail — so the FR image is the **sub-CPU** of the two-processor architecture, an FR-family MCU with 512 KB of flash at 0x80000 and the
other end of the CPUCOM link (its RX table holds the main's commands, its TX table the main's reports), separate from the Milbeaut and
from the FM3 "KB536S" shake-reduction controller.  Its 0x46/0x48 TX handler builds the 91-byte report in seven 13-byte chunks; chunk 0
carries the switch image: payload byte 0 ← 0x34102 (the acceptance byte), bytes 1–11 ← eleven scattered state bytes of the block
0x34100.., among them **byte 9 ← 0x3411e (dial A) and byte 10 ← 0x34144 (dial B)**, the remaining chunks block-copies of 0x3410c.. and
0x34140...  Item 9, the service engine's actions through the direct handler call, stays out (§4).

## 1. Item 7 — the dial consumer and the dial law (STATIC)

* **Correction of M61 §3.**  `0x105e7536(this, event)` tests `event == 0`, reads `*(this+0x20)` and calls the event's virtual slot at
  vtable+0x14 with id **0x1e**: that slot is `0x104b734a` = *is_key_level* — "is the lever 0x1e (switch-image byte 5, bit 2) set".  It
  is the controller's lever check (callers `0x105e6d94`, task 59's handler, and `0x105e562e`), not the dial path.  The read watches of
  M61 fired on it because the lever test reads the same image bytes.
* **The KeyEvent class** (vtable `0x107810d4`, name from the atlas; constructor `0x104b71b2`: vptr, then four 17-byte switch images at
  +4 / +0x15 / +0x26 / +0x37 initialised to 0xff / 0 / 0 / 0): slot 1 `0x104b734a` is_key_level(id), slot 2 `0x104b739e` is_key_…(id)
  (the same read against the previous image, inverted), slot 3 `0x104b73f6` is_key_pressed (image +0x15), slots 4/5 `0x104b7424` /
  `0x104b7452` (images +0x26 / +0x37: the two older images), slot 6 `0x104b7480` the **value**: for ids ≥ 8 a jump table `0x10781114`
  returns the masked, shifted, sign-extended byte (`extsb`).  Every slot goes through the **key descriptor table** `0x1077bf18`
  (`0x104b7280(id)`: ids < 0x2c, 8 bytes each: switch-image byte index, mask; ids 0x2c–0x35 in `0x10781084`):

  | id | byte | mask | id | byte | mask |
  |---|---|---|---|---|---|
  | 0x00–0x07 | 0 | bits 0–7 | 0x19 / 0x1a / 0x1b | 4 | 0x0f / 0x30 / 0xc0 |
  | 0x08 | 1 | 0x70 | 0x1c–0x23 | 5 | bits 0–7 (0x1e = bit 2) |
  | 0x09–0x10 | 2 | bits 0–7 | 0x24 / 0x25 / 0x26 | 6 | 0x03 / 0x04 / 0x08 |
  | 0x11–0x18 | 3 | bits 0–7 (0x11 UP, 0x12 DOWN, 0x13 RIGHT, 0x14 LEFT) | 0x27–0x29 | 7 | bits 0–2 |
  | **0x2a** | **9** | **0xff** | **0x2b** | **10** | **0xff** |
  | 0x2c–0x2e | 11 | bits 0–2 | 0x2f | 12 | 0x0f |
  | 0x30 / 0x31 | 13 / 14 | 0xff | 0x32 | 15 | 0x0f; 0x33–0x35: byte 16 bits 0–2 |

  So the e-dials are keys 0x2a / 0x2b whose "value" is the whole byte 9 / 10 (M54/M56's counters), and the input task registers
  listeners for them like for the pad (`0x104b752e`: ids 0x29, 0x2b, 0x2a, 0x11 … through `0x101f3f7a`).  The UI consumers are the
  listeners that ask slot 6 for the value (sites with `ldi:8 #0x2a/#0x2b,r5` in `0x102a8978..0x102a9b6e`, `0x102b0568`, `0x102dedfc`,
  `0x1050125a`, `0x105376a2`, `0x1054bc7a`, `0x105ae1da`, `0x106149d2` …) — the page step is taken from the value's change by the
  listener that owns the screen; which arithmetic it applies (sign of the change, or the change itself) is not settled here: the dial
  scripts only ever stepped by one (M55–M61), so **the empirical law — the first value after 0xff initialises, each later change moves
  one page — stands as the observed law, its generalisation to multi-click deltas UNKNOWN** (M65 #1).
* **The dial bytes at the source (STATIC, the second FR image):** the 0x46 report's payload bytes 9 / 10 are the sub-CPU's RAM
  `0x3411e` / `0x34144` (§2.3); `0x90522` reads 0x34144 as a bit field (bits 1–6 a value, bits 0 and 7 flags) and `0x9e6f2` clears
  0x3411e as a halfword at reset — the counters are not plain 8-bit click counters on the sub-CPU side either; their quadrature
  writers were not followed.

## 2. Item 7, second half — the 0x45 reply's payload (STATIC)

* `0x10492b4a` (the completion) matches the reply's command byte against the descriptor table `0x1077babc` and calls `0x10492cc0(req,
  reply)`, which toggles the index `req+0x74`, takes the listener object at `req+0x34 + 32·idx` and calls its **vtable slot at +0x44
  (slot 7)** with the reply as argument; the unlisted-code receive handler `0x1049575c` dispatches the same way.
* The power manager's request is embedded in its object (`0x105d16c0`: request = pm+8, sent by `0x104929e8(link, pm+8, 0)` after
  `0x101f4e30` arms the event at pm+0x14; then `0x101f4ea6(pm+0x14, 1, 0, 1000)` waits with a 1 000 ms timeout).  Its listener is the
  manager itself (vtable `0x10797c80`, interface vtables `0x10797cc8/ce8/d00` with adjustors −4/−8/−12), and **slot 7 = `0x105d1b84`**:
  `pm+0x18 = 1` ("reply received"), then the listener stored at `pm+0x3c` gets its slot (vtable+0x18) called with the event id
  **0xd0003** and 0 — the 26 bytes of the reply are not touched.  No other reader of the request's reply area was found in the
  manager's methods (`0x105d172e..0x105d1e62`).  **A neutral payload is any 26 bytes** — M50's `0x45>0x45:0` was already exact; the
  "payload semantics" question of M61 is closed by absence.

## 3. Item 8 — which chip runs the second FR image, and its 0x46/0x48 report (STATIC)

### 3.1 The update file's regions and the chip

| updater map `0x104b6814` (index → file, target) | file region in the ROM dump | content |
|---|---|---|
| 0 → `C:\KB536.BIN` | 0x000000–0x7fffff (end markers 0xa55a5aa5) | the main Milbeaut firmware |
| 1 → `C:\KB536C.BIN`, target base **0x80000** | 0xa00000–0xa7ffff (header `OIOSMUO`, copyright string at +0x10) | the **second FR image, linked at 0x80000** (M54–M58) |
| 4 → `C:\KB536S.BIN`, target 0x540000, size **0x40000** | 0x540000–0x57ffff | the XOR-coded **FM3 Cortex-M image** (M52: "KB536-CPU", SR / hall / gyro) |
| 2 → `C:\KB536B.BIN`, target 0xa80000; 5 → the same file, 0xac0000 | 0xa80000–0xabffff | the preserved tail (bootloader / recovery, M52) |

So the FR image is the file the camera calls **C** — the "CPU" of the service engine's own `C:\KB%03dCPU.BIN` (`0x10610068`) — and it
goes to a device whose flash starts at 0x80000: an FR-family microcontroller with 512 KB of flash mapped at 0x80000–0xfffff (the
FR60 / MB91F46x class maps its flash there; INFERRED from the link address and the I/O map of M56: ports 0x0–0x1f, clock 0x510–0x51a,
timers 0x190–0x1ac, two serial blocks 0x60 / 0x74), physically distinct from the Milbeaut (whose own firmware is file 0) and from the
FM3 (file S).  Together with M58's protocol finding (its RX table holds the main's command codes 0x01, 0x50, 0x70, 0x7x…, its TX table
all 26 report codes) this makes the second FR image **the sub-CPU of the two-processor architecture** — the CPUCOM partner that owns
the switches, the dials, the power sequencing (0x45 / 0x50 / 0x70) and the 91-byte 0x46 report.  The FM3 "KB536S" is the shake-reduction
controller on its own handshake ("MSHS"), and M53's "the FM3 answers 0x73/0x7d" means those pass through the sub-CPU (INFERRED).  Which
package on the T101 board is the FR MCU is not resolvable from the ROM (the atlas names an "unmarked mid BGA" and an MB95F 8-bit MCU
beside the FM3; UNKNOWN).

### 3.2 The 0x46 / 0x48 TX handler `0xdaf92` (STATIC, `p3ntax_m58.sequencer_tables`)

The two codes share the handler.  It dispatches on the chunk index `0x342d5` (0–6) through `0xf63a4`; a chunk is the 13 data bytes
of one 16-byte CPUCOM frame (`[cmd][seq][13 bytes][sum]`, M25), seven chunks = the 91-byte report the main firmware unpacks (M50 §2:
payload i → record offsets 1..12, 15, 21, 22, 24).

| chunk | handler | payload bytes ← sub-CPU RAM |
|---|---|---|
| 0, normal (`0x342d9` = 0) | `0xdb00c` | 0 ← `0x34102` (the main accepts the report only when it is 0, M52), 1 ← `0x34108`, 2 ← `0x34109`, 3 ← `0x3410b`, 4 ← `0x3410c`, 5 ← `0x3410d`, 6 ← `0x3410e`, 7 ← `0x34111`, 8 ← `0x34118`, **9 ← `0x3411e` (dial A)**, **10 ← `0x34144` (dial B)**, 11 ← `0x3414a`, 12 ← 0 |
| 0, status variant (`0x342d9` ≠ 0) | `0xdafb4` | 0 ← `0x342d9`, 1 ← `0x3451c`, 2 ← `0x3451d`, 3–4 ← the halfword `0x3451e`, 5 ← `0x34129`, 6–12 ← 0 (`0xdd814(6)`) |
| 1 | `0xdb0f8` | a loop copying `0x3410c..` (pairs) into bytes 0–11 |
| 2 | `0xdb158` | a loop from `0x34118..` and `0x34140..0x34143` |
| 3 | `0xdb1de` | a loop from `0x34144..` (`0x34140` + 4) |
| 4 / 5 | `0xdb24c` / `0xdb29c` | continuation blocks (pointer-relative copies, offsets 0xc–0xf) |
| 6 | `0xdb2c8` | end |

Payload bytes 1–11 are therefore the main's **11-byte switch image** (record bytes 1–11 ← payload 1–11, M50), and the two dial bytes are
the sub-CPU's `0x3411e` / `0x34144`.  The 0x41 periodic report's handler `0xdaaba` packs the block `0x3452b..` after gating on
`0x34052` bit 4 / `0x34059` bit 8 / `0x342e8` bit 2.  The meaning of the state bytes behind each payload byte (which port, which
sensor) is the sub-CPU's own business and was not followed (M65 #2).

## 4. Item 9 — not re-attempted

The service engine's actions through the direct handler call ([USR_DAT_CLEAR], [CPU_ADJ_DAT_READ]; M58 #5) were left out after two
safety stops, with the agreement that they stay out unless re-raised explicitly by name.  A range request ("items 7–9") is not taken
as that re-raise; the item is carried in the M65 backlog unchanged and nothing of it was run or prepared.

## 5. What this does not prove

The dial law's arithmetic (one page per click, or per unit of the byte's change) is not derived from the consumer's code; the
sub-CPU's quadrature writers of `0x3411e` / `0x34144` were not read.  The chip identity is INFERRED from the updater map and the link
address, not from a part number.  The FM3 "passes through" reading of M53 is INFERRED.  Nothing of the second image was executed in
this pass.

## 6. Host steps, tests and files

No models or host steps changed.  Test R62a (STATIC: the key table entries, the KeyEvent vtable, the lever test's id, the power
manager's callback reading no payload, the updater map's targets, the chunk-0 layout, the copyright string of the second region);
suite 149/149.  Scratch listings: `dis_m64_*.txt`.  Next: `K5II_M65_RESEARCH_BACKLOG.md`.
