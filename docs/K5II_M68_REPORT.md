# K5II — M68: the KeyEvent → UI-event conversion (item 1), the report fields by consumer (item 2), the writers of record bytes 12–13 (item 3), the dial fields' readers (item 4), the histogram page (item 5)

PENTAX K-5 II v1.04, main image sha256 `c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c`. Offline only.
Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. 2026-11-21. Items 1–5 of `K5II_M68_RESEARCH_BACKLOG.md`.
Investigation notes: `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §55. Probes in `p3ntax_m62.py` (`P3NTAX_M68=1`); tests R66a–c.

## 0. Result in one paragraph

**The dial chain is read to its last link (item 1):** the UI task's input poller scans thirteen *virtual key ids* through the UI facade; ids **0x2d / 0x2e** are "front e-dial turned forward / backward" (KeyEvent key 0x2a's signed value > 0 / < 0) and **0x2f / 0x30** the same for the rear dial (key 0x2b), their value the **magnitude**; the page handler of M67 dispatches on exactly these ids.  EXECUTED with sub-CPU-encoded dial bytes, the two's-complement law of M65–M67 holds.  **The report fields (item 2)** are mapped to their consumers — the controller's two state decoders, some thirty UI wrappers (each one field, from the live report object or the setting that mirrors it), the record builder and the status formatter — and named where the key scripts of earlier milestones allow (button byte, INFO / playback bits, pad nibble, lever, mode-dial counter, a "-%03dm" distance word).  **Record bytes 12 / 13 (item 3)** are two enumerations derived from payload byte 4's low nibble by `0x104b8488` and the table `0x107812d4`, written at `0x104b8164` / `0x104b817c`.  **The field readers and the dial path read different messages (item 4):** the wrappers read the 0x46 report store, which the model's switch-image script never reaches, so the UI's nibble reading of bytes 9 / 10 (`0x103591c6`: a 3-way state + flag) and the KeyEvent's signed-count reading never meet in the model; which fits the real device stays UNKNOWN.  **The histogram page (item 5)** did not appear within 590 M instructions after the decode, nor within the 1.6 G run `_m68h2` (task 50 computed 1.58 G instructions, 79 s of camera time, no second flip).

## 1. Item 1 — the KeyEvent → UI-event conversion: the UI facade's virtual key ids (STATIC + EXECUTED `_m68a`)

* **The UI input poller** (task 2, `0x10596f80`, entered 4 ms after a report) scans **thirteen virtual key ids 0x2a..0x36** (`ldi:8
  #0xd,r10` loop from 0x2a): for each it asks the facade's thunk slot +0x30 → **`0x1059670a(this, id)` "is this virtual key active?"**
  and, when yes, appends an 8-byte entry {id, value} to the list at this+0x448 (count at this+0x600), the value coming from slot +0x38 →
  **`0x105969ae(this, id)`**.  The thunk table `0x10794da4` (8-byte entries, fn at +4): +0x08 `0x105964cc`, +0x10 `0x1059655c`, +0x18
  `0x10596598`, +0x20 `0x105965b2`, +0x28 `0x1059665e`, **+0x30 `0x1059670a`, +0x38 `0x105969ae`**, +0x40 `0x1059650e` (the KeyEvent
  copy), +0x48 `0x10596558`, +0x50 `0x10596b72`, +0x58 `0x10596bde`.
* **The "active?" dispatcher `0x1059670a`** (jump table `0x10794e04`) and **the value dispatcher `0x105969ae`** (table `0x10794e38`)
  define the virtual ids:

  | virtual id | active when (`0x1059670a` case) | value (`0x105969ae` case) |
  |---|---|---|
  | 0x2a / 0x2b / 0x2c | key 0x24's value changed (store `0xc0006a20/24/28`, tables `0x10794cfc/d08/d14`) | the stored value |
  | **0x2d** | **key 0x2a (front e-dial) value > 0** (`asr2 #15` + 1 → sign > 0) | `\|value(0x2a)\|` |
  | **0x2e** | **key 0x2a value < 0** (`lsr2 #15`) | `\|value(0x2a)\|` |
  | **0x2f** | **key 0x2b (rear e-dial) value > 0** | **`\|value(0x2b)\|`** |
  | **0x30** | **key 0x2b value < 0** | **`\|value(0x2b)\|`** |
  | 0x31 | — (returns) | — |
  | 0x32 | key 0x2f's nibble changed (store `0xc0006a1c`) | the stored value |
  | 0x33 / 0x34 / 0x36 | keys 0x24 / 0x30 / … changed (stores `0xc0006a2c/30/44`) | the stored value |
  | 0x35 | a sysparam-gated key (`0x104f78c6`) | 0xffff |

  The value cases for 0x2d–0x30 (`0x10596ad8` / `0x10596aee`) read KeyEvent slot 6 for key 0x2a / 0x2b and return the value when it
  is ≥ 0, else its negation — the **magnitude**; the sign went into the choice of id.  This is the conversion M67 inferred: the
  switch-image byte, a signed count, becomes the UI event (0x2f, |count|) or (0x30, |count|) for the rear dial and (0x2d / 0x2e,
  |count|) for the front dial, and the page handler `0x102079ca` dispatches exactly on these ids (0x2f → forward, 0x30 → backward with
  count = value; 0x2d → the group branch; M67 §1).  The constants 0x2f / 0x30 that M67 found inside `0x1059650e`'s function are the
  *key ids* 0x2f / 0x30 of other detectors (0x32 / 0x34) — the numerical overlap of the two id spaces explains the earlier confusion.
* EXECUTED (`_m68a`, probe at both dispatchers): `0x1059670a` is entered from the poller (`rp 0x105970a6`, task 2) with ids 0x2a and
  0x2b at every report (4 702 ms, 39 004, 50 004, 60 004, 70 004 …), and the value dispatcher's dial cases run at the dial reports
  (`rp 0x105967d0 / 0x105967fc` for the rear dial at 50 004 / 60 004, `0x10596780 / 0x105967ac` for the front dial at 70 004).  Pages
  with the **sub-CPU-encoded bytes** of item 4 (10 = 0x06, 0x86; 9 = 0x20, 0x10): Rec 1 → Set-up 1 (+6), → Custom 1 (0x86 = −122:
  6 − (122 mod 14 = 10) = −4 + 14 = 10 ✓), → Rec 1 (group +, 0x20 > 0), → Playback (group +, 0x10 > 0): the two's-complement reading
  and the mod-14 stepper of M67 hold for these values too.

## 2. Item 2 — the report fields by consumer (STATIC; the names the code gives away)

> **Correction (M69, `K5II_M69_REPORT.md` §1):** the field table `0x1077c078` and its getter `0x10496462` decode the sub-CPU's **22-byte
> message 0x42** (the unpack `0x10494632` copies 22 bytes from store slot +0x84), not the 91-byte 0x46 report; the 0x46 report has its own
> table `0x1077c4a0` and getter `0x104968bc`.  The fields listed below are 0x42's; the "payload byte k" / KB536C-source column of M67 §3.1
> describes the 0x46 chunk and does not apply to them.  The mode-dial statement stands: record byte 15 is derived from the **0x46**
> table's id 1 (payload byte 1, the 5-bit position counter).

The 118 getter sites group into four kinds of consumers (`m68_getter_sites.txt`, `m68_field_names.txt`):

| consumer | fields read | what it is |
|---|---|---|
| the two state decoders `0x105de4b0` and `0x105dff48` (controller) | 0, 1, 2, 3, 5, 6, 7, 8, 9, 0x18–0x1c, 0x1e–0x20, 0x22, 0x2e, 0x2f (bool), 0x33, 0x34, 0x37 — nearly everything | the controller's current / previous state images of the sub-CPU report |
| UI-side wrappers `0x104f4b82 … 0x104fbf0e` (one or two per field; `0x104f6e56` = field 0x1f, `0x104f6f92` = 0x20, `0x104f6eb6` = 0x23, `0x104f7af2` = 0x21, `0x104f7a4a` = 0x1d, `0x104f8f84` = 0x24, `0x104faeb2` = 0x3d, `0x104fbf0e/ebe` = 0x38/0x39 …) | each wrapper reads one field from the live report object (`this+0xc` → `0x10494632`) or, when its flag argument is set, the setting that mirrors it (`0x104fbdc2`, e.g. setting 0x4a for field 0x1f) | the screens' accessors; callers are the status screen (`0x1022f042`: 9, 0xa, 0x1d, 0x21), the shooting screens (`0x1024886e`, `0x1028081c`, `0x103591c6`: 0x1c, 0x1f, 0x20, 0x23), the menu (`0x1027b882`: 0, 0x18, 0xa, 0x2f), the playback / info screens (`0x1034984a`: 0, 0x33, 0x39) |
| the record builder's derived part `0x104b96ee` | 0x19, 0x1a, 0x1b, 0x1c, 0x22 (byte 7 fields, byte 10 bits 4–5) | the virtual keys 0x27–0x29 and the derived bytes |
| the status-screen formatter `0x1054c29c` / `0x1054e414` | 0, 6, 8, 9, 0xa | the status screen's switch icons |

What the code names (no strings in the UI code; the names come from the key table and the executed key scripts of M39–M56): field 0
= byte 0 = the button byte (bits: 6 OK, 7 MENU, 0 / 1 / 5 the shutter-side keys of M39); field 6 / 7 = byte 2 (bit 0 INFO, bit 1
playback); **field 8 = byte 3 low nibble = the four-way pad**; field 0x12 = byte 5 bit 2 = the lever; byte 5 bit 6 = key 0x22
(display off); **field 1 = byte 1 bits 0–4 = the 5-bit position counter = the mode dial**; field 0x3d (bytes 20–21) is formatted
with "-%03dm" by `0x104626ba`'s caller — a distance in metres (INFERRED: the lens's focus-distance word).  Fields 0x1f / 0x20 / 0x23
(byte 9 nibbles, byte 10 bit 6) are read by the shooting-screen state function `0x103591c6` as a **3-way state (low nibble 3 / 5 /
other) plus a flag**, not as counts — see item 4.  Everything else stays a byte / mask / shift with a consumer address.

## 3. Item 3 — record bytes 12 and 13: writers located (EXECUTED write watch `_m68a` + STATIC)

* **Byte 12 ← `0x104b8164` (task 48), byte 13 ← `0x104b817c`**, copied into the record copy `0xc0455004` by `0x104b74fc`; 100 writes each
  in the run, value 0x0f / 0x08 every time.
* Byte 12 = **`0x104b8488(this, record byte 4 & 0x0f)`** (the previous value of key 0x19 = byte 4 low nibble = payload byte 4 = sub-CPU
  `0x3410c` bits 0–3): the function compares the nibble with 0, 1, 2, 3, 9 and returns an enumeration (4, 9, 0xf …; **0xf = "none" for
  the model's 0**) — the mode-dial-class / switch-position class.  Byte 13 = **`0x104b7b04(byte 12)`** = the jump table `0x107812d4`
  over byte 12 − 5 ∈ 0..10 → {3, 5, 0xf, 4, 0x10, 0xff, 0xd, 9, 8} (else 2): for 0xf → **8**.  So bytes 12 / 13 are two
  enumerations derived from payload byte 4's low nibble; with the model's zero report they read 0x0f / 0x08 (M51's constants
  explained).  The payload nibble's meaning (which physical switch) stays with the MB95F.

## 4. Item 4 — the dial fields' readers (EXECUTED `_m68a` + STATIC)

* The field readers see **a different message than the dial path**: the wrappers read the **0x46 report store** (the report object
  copies at `0x8023d308 / d310 / d320` in the run), the KeyEvent path reads the **switch record** built from the switch frames.  With
  the dial script in the switch image, field 0x21 (byte 10 bits 0–3) was read by the status-screen wrapper `0x104f7b24` at every page
  change (task 58, +6 ms) and found **0** — the 0x46 store never carried the scripted bytes.  So the two readings of bytes 9 / 10 never
  meet in the model; on the camera the 0x46 chunk 0 carries the same bytes (M64), and which reading is right for the real device's
  encoding stays **UNKNOWN**: the sub-CPU's own readers split them into nibbles / sign-magnitude (M67 §3), the UI's `0x103591c6` reads
  the low nibble of byte 9 as a 3-way state, and the KeyEvent path reads the whole byte as a signed count.
* The sub-CPU-encoded script bytes (0x06 = +3 × 1, 0x86 = −3, 0x20 = count 2 in bits 4–5, 0x10 = count 1) moved the menu as two's-
  complement counts (+6, −122, +32, +16 → pages as in §1): the model's KeyEvent path is indifferent to the encoding question.

## 5. Item 5 — the histogram page (`_m68h1`)

* EXECUTED (`_m68h1`, playback with settings id 0x120 preset to 1, budget 600 M): the dispatcher saw **mode 1** at 45 883 ms, the first
  frame (the picture with the info bar) flipped at 45 899 ms, and then **task 50 computed for the rest of the budget — about 590 M
  instructions after the decode — without producing the histogram page**: at the end task 50 is still READY, the display shows the first
  frame, no second flip.  M63's 140 M run gave the same picture; the bound is now 4× larger.
* STATIC: the hot path is `0x105b39ec`, called per sample from the loop at `0x105b396a`: two float conversions (`0x105b38e2` →
  `0x106ecb5e`) per sample, then `0x104811bc` / `0x104811e2`.  The sample count (which planes, which stride) is not derived — the loop's
  bounds come from the image-info object at run time.
* A 1.6 G-instruction run (`_m68h2`) was launched to see whether the page appears at all.  **Result (`_m68h2`, 1.64 G instructions, read 2026-11-21):** the page did **not** appear. Task 50 alone executed 1.58 G instructions (3 998 slices) and is still READY at the end; camera time advanced from the first frame at 45.9 s to 124.7 s with no second flip (2 frames in total, the picture with the info bar). The software histogram does not terminate on the model's full-size planes within 79 s of camera time, which is two orders of magnitude beyond the real camera's response, so the loop's input on the camera must differ from the model's (a reduced plane, a hardware-produced sample table, or a unit the model does not know). Backlog M70 #5 now starts from the loop bounds, not from a longer run.
  Whether the firmware's software histogram terminates on the model's full-size planes stays **UNKNOWN** (the real camera draws the
  histogram within a second: either the hardware helps — a unit the model does not know — or the firmware samples a reduced plane the
  model does not provide).

## 6. What this does not prove

The histogram page is not reached (item 5), not within 590 M and not within 1.6 G instructions: the software loop does not terminate on the model's planes in any budget tried; why it does on the camera is UNKNOWN.  The field names of item 2 are structural except where a key script or a format string names them.  The 0x46 store never carried the scripted bytes, so item 4's question is answered only for the model's routing, not for the real encoding.  The virtual ids 0x2a–0x2c and 0x31–0x36 are listed, not followed into their screens.

## 7. Host steps, tests and files

* `p3ntax_m62.py`: `P3NTAX_M68=1` — probes on the two facade dispatchers (ids 0x2a / 0x2b), the key-id sites inside `0x1059650e`'s
  function, a write watch on record bytes 12 / 13 (`0xc0454f88`, `0xc0455004`), the field getter with ids 1 / 0x1f–0x23 (value recomputed
  from the table); host observation only.
* Runs: `_m68a` (Rec menu, dial script 10=0x06 @50 s, 10=0x86 @60 s, 9=0x20 @70 s, 9=0x10 @80 s, edge reports, budget 130 M);
  `_m68h1` (playback with display mode 1 preset, budget 600 M).
* Tests R66a (STATIC: the thunk table, the two dispatch tables' dial cases, the poller's 13-id loop, the byte-13 jump table, the
  byte-12 call), R66b (`_m68a`: the law with the sub-CPU-encoded bytes, the dispatcher entries from the poller, the byte 12 / 13
  writers), R66c (`_m68h1`: mode 1 seen, one frame, task 50 READY at the end of the 600 M budget — the bound, not a result).  Suite 159/159.
* Scratch: `dis_m68_*.txt`, `m68_getter_sites.txt`, `m68_field_names.txt`, `m68_consumers.txt`.  Next: `K5II_M69_RESEARCH_BACKLOG.md`.
