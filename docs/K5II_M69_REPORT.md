# K5II — M69: the dial bytes in the 0x46 store (item 1), the remaining virtual key ids (item 2), payload byte 4's nibble and record bytes 12–13 (item 3)

PENTAX K-5 II v1.04, main image sha256 `c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c`. Offline only.
Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. 2026-11-21. Items 1–3 of `K5II_M69_RESEARCH_BACKLOG.md`.
Investigation notes: `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §56. No new module (the M49 0x46 script and the M68 probes reused); tests R67a–b.

## 0. Result in one paragraph

**The field readers and the dial path read different messages (item 1):** the UI wrappers decode the sub-CPU's **22-byte status report 0x42** (the copy routine takes 22 bytes from the store's slot; 0x40 / 0x41 / 0x43 / 0x46 have their own copy routines and 0x46 its own field table `0x1077c4a0`), while the KeyEvent path decodes the 11-byte switch image 0x41 — a scripted 0x42 reached every reader with its bytes (field 1 = 10, 0xa = 0x29, 0x21 = 7), the 0x46 posts of the first run reached none; on the sub-CPU, 0x42's bytes 9 / 10 are variables only the init writes, so the "dial nibble" fields are reserved zeros in this firmware.  M67 §3.1 and M68 §2 are corrected accordingly.  **The UI event id space (item 2)** is one enumeration — physical keys 0x00–0x29 and virtual ids 0x2a–0x36, the latter "a position switch moved" (keys 0x1a, 0x1b, 0x24, 8, 0x33), "record byte 12 / 13 changed" (0x32 / 0x34) and "the mode dial moved" (0x35) — with 38 and 37 screens listening to 0x32 and 0x35.  **Payload byte 4 of the switch image (item 3)** is a lens-side code on the sub-CPU (a 54-case parameter table) and on the main CPU its low nibble is classified into record byte 12 (0–3 → 4, 9 → 8, else itself) and mapped into byte 13; EXECUTED through the switch image: nibble 1 → (4, 2), 9 → (8, 0xff), 5 → (5, 0x10), and the class change throws the menu back to the shooting status bar and, for class 8, switches the display off.

## 1. Item 1 — the dial bytes in the 0x46 store (EXECUTED `_m69a`)

* **The correction first (STATIC, then EXECUTED):** the UI wrappers and the field table `0x1077c078` do not read the 0x46 report at
  all.  The wrapper's copy routine `0x10494632(store, dst)` takes the message store's double-buffer index at store+0x11c, the block
  pointer at store+0x84 + 4·index and copies **22 bytes** — the length of **message 0x42**.  Its siblings copy the other reports:
  `0x1049457a` = 5 bytes (0x40, index +0x10c, slots +0xa4), `0x104945d6` = 11 bytes (**0x41, the switch image**, +0x114 / +0xd4),
  `0x10494632` = 22 (**0x42**, +0x11c / +0x84), `0x1049468e` = 25 (0x43, +0x124 / +0x34), `0x10494746` = 91 (**0x46**, +0x134 / +0x74).  The
  0x46 report has its own field table `0x1077c4a0` (bytes 3–45+, 16-bit pairs via `0x1077c4f0`) and getter `0x104968bc` (used by the
  status formatter `0x1054c29c` / `0x1054e414` and the builder's record bytes 15–16).  So M67 §3.1 and M68 §2 described **0x42's**
  fields with 0x46's chunk-0 sources — corrected in both reports.  Per reading function (`m69_fields_by_msg.txt`): the 0x42 fields 0,
  3, 6–0xa, 0x18–0x24, 0x2f, 0x30, 0x32–0x34, 0x36–0x39, 0x3d; fields 1, 3, 0x35 are read from 0x42 or 0x43 depending on the wrapper;
  the two controller decoders `0x105de4b0` / `0x105dff48` copy 0x41, 0x42, 0x43 and 0x46 and read all of them.
* **EXECUTED (`_m69a` then `_m69b`):** the first run posted 0x46 reports carrying bytes 9 / 10 and the readers still found 0 (the 0x46 store
  is not their source).  The second run posted a **scripted 0x42** (byte 1 = 0x0a, byte 4 = 0x29, byte 9 = 0x35, byte 10 = 0x47, byte 19 =
  3) at 45 s and the readers found exactly those bytes: field 1 = 10 (`0x104f5afe`, tasks 45 / 58), field 0xa = 0x29 (`0x104f706a`), field
  0x21 = 7 and 0x22 = 0 from raw 0x47 (`0x104f7b24`, `0x104b976c`).  The "dial nibble" fields 0x1f–0x23 are therefore **0x42's bytes 9–10**,
  and the dial counts the KeyEvent path reads are **0x41's bytes 9–10**: different messages, different sub-CPU variables — the tension
  of M67 / M68 dissolves.
* **What 0x42 carries on the sub-CPU (STATIC, KB536C TX handler `0xdab6a`):** chunk 0 ← `0x34500..0x34505` (byte 0 = a state code 0…0x11
  written by a family of one-line setters `0xde27c..0xde352`), byte 6 ← `0x34a46`, 7 ← `0x34506`, 8 ← `0x34a12`, **9 ← `0x34507`, 10 ←
  `0x34508`**, 11–12 ← the halfword `0x340dc`; chunk 1 ← `0x3450b`, `0x3450c`, `0x34a40`, `0x34a43`, `0x34a4c`, `0x3450e`, `0x3450d`, two
  call results, …; a third part ← `0x34527`, `0x34528`, `0x346c6`, `0x3450f..0x34512`.  **`0x34507` and `0x34508` are written only by the
  init `0xddf34` / `0xddf3c` (to 0)** — in this sub-CPU firmware the bytes behind the UI's fields 0x1f–0x23 are reserved zeros, so the
  3-way state of `0x103591c6` always takes its "other" branch on the camera as in the model.  Message 0x42 is the sub-CPU's **status
  report** (state code, lens / sensor bytes), not a switch message.

## 2. Item 2 — the remaining virtual key ids and their screens (STATIC)

* **The UI event id space** is one enumeration: the input poller `0x10596f80` first walks the **physical key ids 0x00–0x29** (the key
  table `0x1077bf18`, loop from 0x29 down) through the KeyEvent's pressed / released queries and then the **thirteen virtual ids 0x2a–0x36**
  through the facade (M68).  So the page handler's cases 0, 1, 4, 5, 7, 8, 11, 12, 14, 0x17, 0x1d (M67) are *physical* keys — byte 0 bits
  0 / 1 / 4 / 5 / 7 (7 = MENU), byte 1 bits 4–6 (key 8, a 3-bit position), byte 2 bits 2 / 3 / 5, byte 3 bit 6, byte 5 bit 1 — and the
  cases 0x2d–0x30, 0x32, 0x35 are virtual.
* **The detectors of `0x1059670a`** (jump table `0x10794e04`) for the ids M68 left open — all "the value of key X changed since the last
  poll", each with its own store:

  | virtual id | key queried (slot 6) | key = record byte / bits | store |
  |---|---|---|---|
  | 0x2a | 0x1a | byte 4 bits 4–5 | `0xc0006a20` |
  | 0x2b | 0x1b | byte 4 bits 6–7 | `0xc0006a24` |
  | 0x2c | 0x24 | byte 6 bits 0–1 | stack (r14−4) |
  | 0x31 | — | — (always inactive) | — |
  | 0x32 | **0x2f** | **record byte 12 & 0xf (the byte-4 enumeration, item 3)** | stack (r14−8) |
  | 0x33 | 0x08 | byte 1 bits 4–6 | stack (r14−12) |
  | 0x34 | **0x30** | **record byte 13 (the mapped enumeration)** | stack (r14−16) |
  | 0x35 | 0x32 (only when the sysparam `0x104f78c6` allows) | byte 15 & 0xf = the 5-bit position counter = the mode dial | `0xc0006a34` |
  | 0x36 | 0x33 | byte 16 bit 0 (derived) | r11 |

  Two-bit and three-bit fields and derived enumerations: these are the camera's **position switches** (levers / selectors), reported to
  the UI as "moved" events rather than presses.
* **Who listens** (every UI handler that compares the event id with a virtual id, `ldi:8 #id,r12; cmp r12,r9`): 0x2a → 2 handlers
  (`0x1026c5a4`, `0x10293056`); 0x2b → 2 (`0x1026c5a4`, `0x1026c79e`); **0x2d → 10, 0x2e → 7, 0x2f → 19, 0x30 → 13** (the dials, in the
  menu page handler `0x102079ca`, the playback screens `0x1037e47c` / `0x103be590` / `0x103ff17e` / `0x1040103a`, the editors
  `0x1021d686` / `0x10223950` / `0x10256dca` / `0x1025e42c`, the Live View `0x1041efa0`, …); 0x31 → 1; **0x32 → 38 and 0x35 → 37
  handlers** — nearly every screen reacts to "the byte-12 enumeration changed" and "the mode dial moved" (the two switches that change
  the shooting mode); 0x33 → 2; 0x36 → 2 (`0x102543cc`, `0x102a9b6e`).  The menu page handler's case 0x32 requests mode id 0x12 and
  0x35 / 0x1d request 0xad (M67 §1): the menu leaves when the mode dial or the byte-4 switch moves.

## 3. Item 3 — payload byte 4's nibble, record bytes 12–13 and their consumers (STATIC + EXECUTED `_m69a`)

### 3.1 On the sub-CPU (STATIC, KB536C)

* `0x3410c` (payload byte 4, the 0x32 answer's byte 4) is read by `0xd1ada` as a **1-based index into a 54-case jump table `0xf1b4c`**
  (`0x3410c − 1 < 0x36`), each case choosing one of eight 16-byte parameter rows of `0xf3314` copied to `0x341b0` (a second table
  `0xf3294`, 66 cases, at `0xd1b74`); `0x91ed4` takes **bits 2–6** (`& 0x7c >> 1`) as a quantity summed with `0x3410d & 0x7f`, `0x34111 &
  0x1f`, `0x34112 & 0x7f` and `(0x34109 & 0xf) · 4 + 40` into `0x3f014` — arithmetic on a set of 7-bit values with offsets, not switch
  logic; `0x90af6`, `0x954d0`, `0xad522..` read it too.  A byte that indexes a 54-row parameter table and whose high bits enter a sum
  looks like a **lens-side code** (the lens type / aperture-ring data) rather than a camera switch: INFERRED.
* The main CPU's reading of the same byte: key 0x19 = bits 0–3 (→ the byte-12 enumeration), 0x1a = bits 4–5, 0x1b = bits 6–7 (→ virtual
  "changed" ids 0x2a / 0x2b); field ids 0xa (whole), 0xb (bits 0–2), 0xc / 0xd / 0xe (bits 0 / 1 / 2).

### 3.2 On the main CPU: byte 12 = `0x104b8488(nibble)`, byte 13 = `0x104b7b04(byte 12)`

* `0x104b8488(this, v)`: with the key-0x19 mask (0x0f) applied, the nibble is classified — **0, 1, 2, 3 → 4; 9 → 8; anything else →
  itself** (when the second argument, the previous record's nibble, differs it re-reads the current nibble from record+0x28 and
  classifies that).  The model's sub-CPU 0x46 payload is all-ones, so the nibble was 0xf and byte 12 = 0xf (M68's constant explained),
  byte 13 = table[0xf − 5] = 8.  Predicted for the sweep: nibble 1 / 2 / 3 → (4, 2), 9 → (8, 4), 5 → (5, 3) — EXECUTED in `_m69b` through the **switch image** (message 0x41, the record's source): byte 4 nibble 1 at 55 s → record bytes 12 / 13 = **4 / 2**, nibble 9 at 65 s → **8 / 0xff**, nibble 5 at 75 s → **5 / 0x10** (the 0x46 byte-4 sweep of `_m69a` changed nothing: the record's byte 4 is 0x41's).  The byte-13 table resolved by its targets: 5 → 0x10, 6 → 0xf, 7 → 9, 8 / 9 / 0xd → 0xff, 0xa → 5, 0xb → 0xd, 0xc → 3, 0xe → 4, 0xf → 8, others → 2.  **And the camera reacts:** the first class change (0xf → 4 at 55 s) made the Rec menu leave — the next frames (55.9 s, 59.6 s, 60.1 s, 65.6 s) are the **shooting status bar** (RAW / RAW+ icons, the green indicator, "AF --" and the dial symbol on a black background, `m47_page_m69b_5..8_black.png`) — and the class 8 (nibble 9 at 65 s) switched the **display off** at 68.7 s (frames 9 / 10, display_on = 0): the virtual id 0x32 listeners at work.
* `0x104b7b04(byte 12)`: jump table `0x107812d4` over byte 12 − 5 ∈ 0..10 → 3, 5, 0xf, 4, 0x10, 0xff, 0xd, 9, 8 (else 2); for 0xf → 8.
* **Consumers of the two bytes**: key 0x2f (byte 12 & 0xf) is read by the **controller's shooting-mode handlers `0x105e6194` and
  `0x105e6226`** (slot 6 → then `0x105e5b92(1)` / `(2)` and a chain of mode set-up calls) and by `0x104ba83c` (a settings reader that
  reads key 0x2f first, then settings 0x42, 0x47, 0x46, 0x7b–0x7d, 0x74, 0x7a, 8, 0xdd, 0xc9, 9, 0xa); key 0x30 (byte 13) by
  `0x104b7616` (a KeyEvent helper); both feed the virtual "changed" ids 0x32 / 0x34 that 38 UI handlers listen to.  So the byte-4 nibble
  is the switch whose change re-runs the controller's mode set-up and makes every screen re-evaluate — on the camera most plausibly
  the **lens-mount / aperture-ring state** (with the sub-CPU's lens-table reading) or a mode-class selector: INFERRED, not named.

## 4. What this does not prove

What the 0x42 state code and the lens-side bytes mean is read from their routing, not named.  The byte-4 nibble's physical switch stays with the MB95F.  The display-off reaction to class 8 is EXECUTED, its reason (a lens / aperture-ring state the camera refuses to shoot in?) INFERRED.  The 0x43 message's fields were not separated from 0x42's for the three shared wrappers.

## 5. Host steps, tests and files

* Models unchanged; the M49 `P3NTAX_SUB46_SCRIPT` (RECONSTRUCTED reports: all-ones payload except the given bytes, byte 0 = 0 for
  acceptance) and the M68 probes (`P3NTAX_M68=1`, getter ids extended to 0xa–0xe) reused.
* Runs: `_m69a` — Rec menu; dial script 10 = 2 @50 s, 9 = 1 @60 s (switch image); 0x46 reports at 52 / 62 s with bytes 9 = 1, 10 = 2 and
  with payload byte 4 = 1, 2, 3, 9, 5 at 72–112 s (budget 170 M): readers unchanged, record bytes 12 / 13 unchanged.  `_m69b` — Rec menu;
  `P3NTAX_SUB_MSG_SCRIPT` 0x42 at 45 s (bytes 1 = 0x0a, 4 = 0x29, 9 = 0x35, 10 = 0x47, 19 = 3) and 95 s; switch-image byte 4 = 0x21 / 0x29 /
  0x25 at 55 / 65 / 75 s, byte 10 = 2 at 85 s (budget 150 M).
* Tests R67a (STATIC: the five copy routines' lengths and slots, the 0x42 TX handler's byte sources and the init-only writers of
  `0x34507` / `0x34508`, the detectors' key ids and stores, the poller's physical-key loop bound 0x29, the sub-CPU's 54-case table on
  `0x3410c`, the byte-12 classifier, the byte-13 table targets) and R67b (`_m69a`: the scripted 0x42's bytes read by the field wrappers, the 0x46 posts unseen, the record bytes 12 / 13 through the switch-image byte-4 sweep, the display-off reaction).  Suite 162/162.
* Scratch: `dis_m69_*.txt`.  Next: `K5II_M70_RESEARCH_BACKLOG.md`.
