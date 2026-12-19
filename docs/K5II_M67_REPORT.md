# K5II — M67: the page arithmetic in the mode handler's callees (item 1), the zoom job's open question (item 2), the channel-3 answers as KB536C consumes them (item 3), the derived record bytes and the report objects (item 4)

PENTAX K-5 II v1.04, main image sha256 `c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c`. Offline only.
Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. 2026-11-21. Items 1–4 of `K5II_M67_RESEARCH_BACKLOG.md`.
Investigation notes: `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §54. No new module (an indirect-call probe in `p3ntax_m62.py`); tests R65a–b.

## 0. Result in one paragraph

**The page arithmetic is read (item 1):** the dial record leaves the input task within 2 ms (the mode-class handler queues a UI event through the current page object), the UI task's page handler `0x102079ca` turns the event's sub-code (0x2f forward / 0x30 backward / 0x2d group) and value into a call of the **ring stepper `0x10230824`** — index of the current tab id in the 14-entry ring [1 2 3 4 5 8 9 a b c e f 10 11], ± (count mod 14), wrapped once by 14 — whose result goes to the display manager's slot 67 and from there to the mode transition in task 58 (posted ids 0xa, 0xe, 0x9, 0xe = the four pages seen); the group dial uses the stepper's hand-written next/previous-group table.  **The zoom job** is closed as an open question with what would settle it (item 2).  **The report field table `0x1077c078`** decodes every byte of the sub-CPU report into named fields (payload byte, mask, shift; 16-bit pairs), read through the report class `0x1077d9ec` (getter slot 5, 118 call sites): byte 1 bits 0–4 = the 5-bit position counter, byte 9 nibbles / byte 10 bit fields = the dials as the field readers see them, while the key table hands the same bytes whole to the KeyEvent path; KB536C's own consumers of the state bytes are tabulated and the MB95F keeps the physical map (item 3).  **The derived record bytes:** the two "state objects" are the current / previous report objects queried for fields 0 / 1 / 5 / 0x38 / 0x39 into record bytes 14–16 (key 0x32 = byte 15 & 0xf = the mode dial, confirmed); M66's loop attribution for bytes 12–13 is corrected (it merges pending edge bytes) and byte 12 is an enumeration read by `0x104b8488` whose writer stays unlocated (item 4).

## 1. Item 1 — the page arithmetic (EXECUTED call trace `_m67a` + STATIC)

### 1.1 The trace (`_m67a`, `_m67b`, `_m67c`: every indirect call of tasks 48 / 58 / 2 inside 400 ms of each report)

The dial record does **not** stay in the input task.  Within 4 ms of the report three tasks hand it on:

| ms after the report | task | what runs (EXECUTED call trace) |
|---|---|---|
| +2 | 48 (input) | the controller's listener dispatch (M66) → mode-class handler `0x102aeff8(dm, record)`; it copies key states 0 / 1 / 5 / 0x18 / 0x25 into dm+0x380.., asks the key classifier `0x10532cf4`, and calls the **current page object's slot `0x10230028(page = 0xc0459090 Rec 1, record)`**, which builds a KeyEvent copy and queues a UI event for the UI task (`0x10595466` → `0x1059650e`); the only dial-id queries of task 48 are the controller's auto-power-off reset (`0x105ec098`: slot 5 for 0x15 0x16 0x18 0x27 0xd **0x2a 0x2b** → `0x105d19f4(1, 0x2b)` → 60 000 ms timer) |
| +4 | 2 (UI) | the UI stack dispatches the event (`0x1059482c` over the elements → `0x10594b0c` → `0x102300e0` → `0x1020463e` → **the page handler `0x102079ca(page, sub-code, value)`**) → `0x10207dfc` → **the ring stepper `0x10230824`** → `0x10207e1a` → **display-manager slot 67 `0x102b1474(dm, new tab id)`** → `0x102b151c` → `0x102b2f12(dm, tab id, 0)`: the post into dm+0x3a8 / dm+0x3b4 |
| +6 | 58 (display manager) | the DM loop reads the post (`0x102b2f32` / `0x102b2f3a` → dm+0x3a4 / +0x3b0, cleared by `0x102b2f24`) and runs the transition `0x102b1c96(dm, tab id)` → chooser slot +0x180 (`0x102a8756` → `0x102a9d12`) → `0x102b2ddc` / `0x102b2e18` (tab id ↔ page object, table dm+0xa0) → the new page object's init (`0x102218b8(0xc0459ba0 Set-up 2, 0x28)` / `0x10213cbe(0xc045a0b0 Custom 1, 0x38)`) → redraw, flip at +150 ms |

Posted tab ids (EXECUTED, `_m67c`, the transition call's argument): **0xa, 0xe, 0x9, 0xe** for the four reports — Set-up 2, Custom 1,
Set-up 1, Custom 1 — exactly the pages the flips showed.

### 1.2 The arithmetic (STATIC, `0x10230824`, confirmed by the four posted ids)

* **The tab-id rings** (ROM `.data`, RAM `0xc00046b4..`): the 14-page ring `0x1000ad2c` = **[1, 2, 3, 4, 5, 8, 9, 0xa, 0xb, 0xc, 0xe, 0xf,
  0x10, 0x11]** (Rec 1–5, Playback, Set-up 1–4, Custom 1–4 as tab ids), a 15-page ring `0x1000ad80` with 0xd inserted (chosen when the
  caller's flag byte (r14+11) is set), and two movie-menu rings `0x1000ad64` (6, 7, 8, 9, 0xa, 0xb, 0xc) and `0x1000adbc` (… + 0xd).
* **`0x10230824(this, tab, dir, count; flags)`**: finds the index i of the current tab id in the ring (linear search), computes **step =
  count mod ring length** (`div0u` + 32 × `div1`, unsigned), then **new = i + step if dir else i − step**, and wraps once: **if new ≥
  len: new −= len; if new < 0: new += len**; returns ring[new].  With the executed inputs: Rec 1 (i = 0), count 7 backward → −7 + 14 =
  7 → 0xa Set-up 2 ✓; Set-up 2 (i = 7), count 115 mod 14 = 3 forward → 10 → 0xe Custom 1 ✓.  So the page dial moves by |count| mod 14 in
  the direction of the sign — the EXECUTED law of M65 and M66, now read in code (the magnitude is reduced modulo the ring, not clamped).
* **The group branch** (flag byte (r14+15) set, `0x102308f0..`): a hand-written next / previous table over tab ids — Rec 1–5 → 8
  (Playback) forward / 0xe (Custom 1) backward; 8 → 9 (Set-up 1) / 1 (Rec 1); Set-up 9–0xc → 0xe (or 0xd when the 15-ring flag is set)
  / 8; Custom 0xe.. → 1 / 9; the movie ids 6 / 7 / 13 have their own entries.  One group per call whatever the count: the group-dial
  law.  EXECUTED: 0xe → 0x9 (backward) and 0x9 → 0xe (forward) in the third and fourth windows.
* **Who supplies dir and count**: the page handler `0x102079ca(page, sub-code, value)` dispatches on the UI event's sub-code — **0x2f →
  forward (r6 = 1), 0x30 → backward (r6 = 0), both with count = the event value (`mov r11,r7` in the common tail `0x10207c62`); 0x2d →
  the group branch; 7 / 8 → one page forward / backward (the pad)** — after checking the page object's kind (`this+0x90` ∈ {0x01d80012,
  0x01d80023, 0x01d80036, 0x01d8004f, 0x01d80069, 0x01d8007a, 0x01d8008b, 0x01d8008f}: the eight menu page kinds) and reading the
  current tab id from `this+0x88`.  The sign of the switch-image byte therefore becomes the sub-code (0x2f / 0x30) and its magnitude
  the value when the KeyEvent is turned into the UI event — the conversion site (between `0x10230028`'s queueing and the UI stack's
  dispatch; the direction queries of `0x1059670a`, M66, belong to that family) was not isolated: INFERRED from the stepper's arguments
  and the posted ids.
* **Slot 67** of the mode-class vtables (`0x10719a10` / `0x1071a380`; slot 5 of `0x10719e40` / `0x1071a7a0`) = `0x102b1474(dm, tab id)`:
  validates (`0x102ab078`, `0x102b2e18`), posts the id with `0x102b2f12` and signals the DM (`0x101f4e18(dm+0x424 flags, 0x800)`) — the
  bit-11 message the DM loop decodes.

## 2. Item 2 — the zoom job on the hardware: the open question, recorded

Nothing offline can advance it (M66 §1): the descriptor is fully mapped, the two outside models add no field, and the destination
width register is 13 bits wide while the firmware's luma strip is 10240 pixels wide with ratios that make 3040 rows of a 3242-row
source.  What is needed, in order of usefulness: (a) a register-level description of this Milbeaut generation's resolution converter
(the Nikon Hacker and K10D material covers an older revision with 1:1 copies only); (b) a camera observation of the zoom view — the
panel shows either a 3 : 2 picture (the unit does something the descriptor does not say) or a squeezed strip (it does not); (c) a
third firmware of the same generation (K-5 / K-5 IIs / K-30 / K-01) whose zoom descriptors could be compared.  None of these is an
offline step on this image; the item is closed as "no oracle" and the M62 model's rendering of the zoom jobs stays marked wrong.

## 3. Item 3 — the channel-3 answers as KB536C consumes them (STATIC)

### 3.1 The report field table: every payload byte decoded by the main CPU

> **Correction (M69, `K5II_M69_REPORT.md` §1):** the field table `0x1077c078` and its getter `0x10496462` decode the sub-CPU's **22-byte
> message 0x42** (the unpack `0x10494632` copies 22 bytes from store slot +0x84), not the 91-byte 0x46 report; the 0x46 report has its own
> table `0x1077c4a0` and getter `0x104968bc`.  The fields listed below are 0x42's; the "payload byte k" / KB536C-source column of M67 §3.1
> describes the 0x46 chunk and does not apply to them.  The mode-dial statement stands: record byte 15 is derived from the **0x46**
> table's id 1 (payload byte 1, the 5-bit position counter).

The main CPU does not read the report bytes by hand: the report object (class vtable `0x1077d9ec`) answers **field queries** through
`0x10496462(this, id)` (slot 5) and the boolean form `0x104964ba` (slot 7), both indexing the **field table `0x1077c078`** (8 bytes per
id: payload byte, mask, shift; ids 10, 0x24, 0x3d are 16-bit little-endian pairs combined by `0x10493990`).  Decoded (STATIC):

| payload byte | KB536C source (M64/M65) | field ids → bits | key table (record = payload 0–11) |
|---|---|---|---|
| 0 | `0x34102` (must be 0) | 0x00 whole; 0x3e whole | ids 0x00–0x07 = bits 0–7 |
| 1 | `0x34108` (cmd 0x32 byte 0) | **0x01 = bits 0–4 (5-bit position counter)**, 0x02 = bits 5–7, 0x03/0x04/0x05 = bits 5/6/7; 0x3f whole | id 0x08 = bits 4–6 |
| 2 | `0x34109` (0x32 byte 1) | 0x06 low nibble, 0x07 high nibble; 0x40 whole | ids 0x09–0x10 = bits 0–7 |
| 3 | `0x3410b` (0x32 byte 3) | 0x08 low nibble, 0x09 high nibble; 0x41 | **ids 0x11–0x14 = bits 0–3 (four-way pad)**, 0x15–0x18 = bits 4–7 |
| 4 | `0x3410c` (0x32 byte 4) | 0x0a whole, 0x0b bits 0–2, 0x0c/0x0d/0x0e bits 0/1/2; 0x0a also low half of the 16-bit pair (4, 5); 0x42 | ids 0x19/0x1a/0x1b = bits 0–3 / 4–5 / 6–7 |
| 5 | `0x3410d` (0x32 byte 5) | 0x0f whole, 0x10–0x17 bits 0–7; 0x43 | ids 0x1c–0x23 = bits 0–7 (**0x1e = bit 2, the lever**) |
| 6 | `0x3410e` (0x32 byte 6) | 0x18 whole; 0x44/0x45 bits 0/1, 0x46 bits 3–7 | ids 0x24/0x25/0x26 = bits 0–1 / 2 / 3 |
| 7 | `0x34111` | 0x19 bits 0–1, 0x1a bits 2–3, 0x1b bits 4–5, 0x1c bit 6, 0x1d bit 7; 0x47 bit 0 | ids 0x27/0x28/0x29 = bits 0/1/2 |
| 8 | `0x34118` (cmd 0x39 byte 3) | 0x1e whole | — |
| 9 | **`0x3411e` (cmd 0x3a byte 3) = dial A** | 0x1f low nibble, 0x20 high nibble | **id 0x2a = whole byte** |
| 10 | **`0x34144` (14-byte block byte 4) = dial B** | 0x21 bits 0–3, 0x22 bits 4–5, 0x23 bit 6 | **id 0x2b = whole byte** |
| 11 | `0x3414a` (block byte 10) | 0x24 = 16-bit pair (11, 12) | ids 0x2c–0x2e = bits 0–2 (derived keys, M66) |
| 12 | constant 0 (chunk 0) | high half of pair 0x24 | — |
| 13 | chunk 1 (`0x3410c..` copies) | 0x25 whole, 0x26–0x2c bits 0–6 | — |
| 14 | chunk 1 | 0x2d/0x2e/0x2f bits 0/1/2, 0x30 bits 3–4, 0x31/0x32/0x33 bits 5/6/7 | — |
| 15, 16, 17, 18 | chunk 1 | 0x34, 0x35, 0x36, 0x37 whole bytes | — |
| 19 | chunk 1 | 0x38/0x39/0x3a/0x3b bits 0–3, 0x3c bits 4–7 | — |
| 20 (+21) | chunk 1 | 0x3d = 16-bit pair | — |

So the e-dials are **two different things to the two readers**: the key table hands the whole byte to the KeyEvent path (the menu's
signed count, M65), while the field table splits byte 9 into nibbles and byte 10 into a 4-bit field + 2 bits + 1 bit — the same
split the sub-CPU itself applies (`0x92086`: `0x3411e` bits 4–5 as a count; `0x90522`: `0x34144` bits 1–6 with sign bit 7).  The
model runs never populated those fields with the sub-CPU's encoding, so what the main CPU's field readers (118 call sites of the getter)
make of them stays untested.

### 3.2 KB536C's own consumers of the state bytes (STATIC, every reference 0x34100–0x3414f: `m67_subrefs.txt`)

* **Written only by the channel-3 answers and the resets**: `0x34100..0x3410e` (sth/stb at `0x9f288..0x9f2ce` = the zeroing of M65, the
  answer copies), `0x34110..0x3411e` (`0x9e6a6..0x9e6f6`, the link-state reset).  No other writer: the bytes are pure images of the
  device's answers.
* **Read by the sub-CPU's own logic**: `0x34102` (the type byte: 24 readers — the state machine `0xb6552..`, `0xd1caa..0xd296a`, the
  TX builder); `0x34104..0x34107` (`0xb6xxx` sequencer: compared with switch codes); `0x34108` (11 readers: `0x90526` → the dial-B sum,
  `0xb655e/0xb6600`, `0xd1bfe..0xd28c8` state machine); `0x34109` (`0x91efa`, `0x92096` → `0x346d5`, `0x9f08e`); `0x3410b..0x3410e`
  (`0x91eb2..0x91f9e`, `0xad516..0xad8d0`, `0x9227e`, `0x92b6e`, `0x92ba4`: ADC-like field readers); `0x3410f` (`0x9f866` ORs 0x78 into
  it when `0x3412a` == 8; `0x9e770` takes its low 3 bits); `0x34114` (18 bit tests: bit 2 selects the bulk-read variant, bit 4 enables
  the 0x38–0x3b class, bits 0/3 elsewhere); `0x3411f` (`0xbedf6..0xbee5a`: bit tests).
* **Not read by the sub-CPU at all except for the report**: `0x34119..0x3411d` (the 0x64 / 0x3a answers' first bytes) and `0x3411e`
  beyond `0x92086` — the dial-A byte travels to the main CPU essentially untouched.
* The physical meaning of each answer byte stays with the MB95F (UNKNOWN); what is now fixed is the **routing**: which answer byte
  becomes which payload byte, which field id and which key id.

## 4. Item 4 — the derived record bytes and the two report objects (STATIC, M51/M52 values)

* **The two "state objects"** of M66 are **report objects**: the builder's third loop (`0x104b8196..0x104b825c`) calls vtable slot
  +0x10-thunk → `0x10496462` (the field getter, slot 5 of `0x1077d9ec`) on the current and the previous report with **field ids 0, 1,
  5, 0x38, 0x39** — payload byte 0, byte 1 bits 0–4 (the position counter), byte 1 bit 7, byte 19 bits 0 and 1 — and writes the answers
  through the key-table entries of ids 0x31, 0x32, 0x33 into **record bytes 14, 15, 16** (`0x104b7280(0x31..0x33)` → byte, then the
  XOR of current and previous as the changed flag).  M51's measured byte 15 = clamp(payload byte 1, 0, 15) is field 1 through a clamp;
  **key id 0x32 (byte 15 & 0xf) = the 5-bit position counter = the mode dial** (M66 confirmed).
* **Record bytes 12–13** (`0x0f`, `0x08` in every run): M66's attribution of the loop `0x104b7fb4..0x104b8044` was wrong — that loop merges
  the five pending edge bytes (this+0x228.., flags this+0x22d..) into the records' edge images (offsets +0x39 / +0x4a / +0x5b, cleared
  afterwards).  The bytes' consumer is known: `0x104b8488` reads key 0x2f (byte 12 & 0xf, mask from the key entry 0x19) and compares it
  with **0, 1, 2, 3 and 9** (and derives 4), an enumeration in which 0x0f means "none" — the writer of byte 12 was not isolated (UNKNOWN).
* The first part of the builder (`0x104b7cee..0x104b7f40`) computes the four 17-byte images of the KeyEvent (current / previous /
  pressed-edge / released-edge: `(new ^ 0xff) & old` and `new & (old ^ 0xff)` per byte, 11 bytes per record) from the record history
  (`this+0x214` = the current record's offset; records at +0x28 / +0x39 / +0x4a / +0x5b).

## 5. What this does not prove

The KeyEvent → UI-event conversion (where the sign becomes the sub-code and the magnitude the value) is inferred from the stepper's arguments, not read.  The flag bytes of the stepper (15-page ring, group branch) are read from the callers' stores, their meaning in the page handler's other cases is not followed.  The field names are structural (byte / mask / shift), not semantic — which field is the shutter release, the lens contacts or
the battery door is not read here.  Byte 12's writer is not located.  Nothing of the sub-CPU or the MB95F was executed.

## 6. Host steps, tests and files

* `p3ntax_m62.py`: `P3NTAX_M67_CALLS=1` — logs every indirect call (`call @ri` / `call:d @ri`) executed in tasks 48 / 58 / 2 / 5 inside
  400 ms after each scripted dial time (pc, target, r4, r5) and dumps the input task's two report-object arrays (record base + 0x10c /
  + 0x144) once per window; host observation only.
* Runs: `_m67a` (tasks 48/58/2/5, cap 6 000 — the cap fell inside the first window), `_m67b` (tasks 48/58, cap 40 000), `_m67c` (as b, with the argument registers captured after the delay slot; for `call:d` with a delay-slot `mov` the capture is still one instruction early — read with the code); all Rec menu, dial script 10=0xf9 @50 s, 10=0x73 @60 s, 9=0x8b @70 s, 9=0x75 @80 s, edge reports, budget 130 M.  The report-object arrays at record + 0x10c / + 0x144 held null pointers in these runs (`stateobj_dump`): the builder's queries went to objects that do not exist in the model's input path — their class is read statically (§4).
* Tests R65a (STATIC: the field table's first entries and the 16-bit pairs, the getter / boolean slots 5 / 7 of `0x1077d9ec`, the
  consumer `0x104b8488`'s comparisons, the sub-CPU's `0x3410f` OR and `0x34114` gates) R65b (`_m67a`: the law for the four bytes, the UI task's stepper and slot-67 calls inside the first window) and R65c (STATIC: the ring tables, the stepper's division / wrap / lookup, the page handler's sub-code tail, slot 67 of the mode-class vtables, the post).  Suite 156/156.
* Scratch: `m67_subrefs.txt`, `dis_m67_*.txt`.  Next: `K5II_M68_RESEARCH_BACKLOG.md`.
