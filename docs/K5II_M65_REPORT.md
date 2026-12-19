# K5II — M65: the dial law (item 1), the sub-CPU's switch-image source (item 2), the resize unit's +0x2c/+0x2e fields against the K10D / Nikon readings (item 3)

PENTAX K-5 II v1.04, main image sha256 `c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c`. Offline only.
Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. 2026-11-21. Items 1–3 of `K5II_M65_RESEARCH_BACKLOG.md`.
Investigation notes: `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §52. No new module (probes added to `p3ntax_m62.py`); tests R63a–b.
Outside readings used: the Nikon Hacker emulator's `FrResolutionConverter.java` / `Expeed4002IoListener.java` (mirror
`simeonpilgrim/nikon-firmware-tools`) and the Penth4x `k10d-firmware-c` tree (`K5II_RELATED_WORK_K10D_REPOS.md`), read from scratch
clones — nothing of them built or run.

## 0. Result in one paragraph

**The dial law is arithmetic on the byte, not on its change (EXECUTED, five runs):** switch-image byte 10 (the rear e-dial, key id
0x2b) is read as a **signed count of detents** and the menu's page index moves by that count on the 14-page ring (+2, +1, +5, +3, +2
and −2, −7 forward / backward), byte 9 (the front e-dial, 0x2a) moves **one tab group per report in the sign's direction** whatever
the magnitude, and a byte of 0 moves nothing.  M56's "acceleration" was the script's growing values read as growing counts.  The
menu reacts about 150 ms after the report; the KeyEvent slot-6 readers caught by the probe run in task 2 two seconds later and are the
status / information readers, not the menu's consumer (§1).  **The sub-CPU does not sample the switches itself (STATIC):** every byte
of the switch image is *received* over its serial channel 3 (I/O 0x80) from a further device — single-byte commands 0x31/0x33 (→
0x34100), 0x39/0x3a/0x3b/0x64 (→ 0x34115.., 0x3411b.. — the last byte of the 0x3a answer is **dial A = image byte 9**), and bulk
exchanges of 13 and 14 bytes into 0x34113 / 0x34140 (byte 4 of the latter is **dial B = image byte 10**) — with a handshake line
driven through a port expander on channel 2.  The physical switch map is therefore one hop further out, in a chip whose firmware is
not in the update file (§2).  **The resize unit's +0x2c/+0x2e are the low four bits of the source / destination addresses**, exactly
what the Nikon Hacker model says and what the K-5 II's accessors (mask 0xf) and executed jobs show (the OSD job's unaligned
destination …1a4 → +0x2e = 4; the zoom jobs' source x-offset 4 for luma, 2 for chroma); M63's "expanded output mode" is withdrawn.
The zoom builder derives that offset from a width ratio, the canvas geometry is now read from the descriptors (a 10240 × 7680 luma
canvas reduced by four 2:1 passes), but the destination-width register is 13 bits wide and receives 2048 for the firmware's 10240 —
what the hardware draws for that job stays UNKNOWN (§3).

## 1. Item 1 — the dial law (EXECUTED) and its consumer (partly UNKNOWN)

### 1.1 The runs

Rec menu opened by MENU (0x07) at 39 s, the edge-report model on, scripted switch-image bytes (`P3NTAX_DIAL_SCRIPT`), the model's
image otherwise 0xff (byte 9) / 0 (byte 10).  Pages read from the plane-A page flips (`p3ntax_m58.dial_pages`); ring indices
0 Rec 1 … 4 Rec 5, 5 Playback, 6–9 Set-up 1–4, 10–13 Custom 1–4 (M47).

| run | script (byte = value at s) | pages (ring index at flip time) | reading |
|---|---|---|---|
| `_m65d1` | 10=0 @50, 10=2 @60, 10=1 @70, 10=5 @80, 9=1 @90, 9=3 @100, 9=2 @110 | — ; Rec 3 (2) @60.17; Rec 4 (3) @70.14; Set-up 3 (8) @80.12; Custom 1 (10) @90.18; Rec 1 (0) @100.14; Playback (5) @110.14 | page +2, +1, +5; group +1, +1, +1 |
| `_m65d2` | 10=0 @50, 10=3 @60, 10=2 @70, 9=0 @80, 9=2 @90, 9=1 @100 | — ; Rec 4 (3) @60.14; Playback (5) @70.14; — ; Set-up 1 (6) @90.15; Custom 1 (10) @100.18 | page +3, +2; nothing for 0; group +1, +1 |
| `_m65d3` | 10=2 @50, 10=0xfe @60, 10=0xf9 @70, 9=0xfe @80, 9=5 @90, 10=0 @100 | Rec 3 (2) @50.17; Rec 1 (0) @60.14; Set-up 2 (7) @70.16; Playback (5) @80.14; Set-up 1 (6) @90.15; — | page +2, −2, −7 (0 − 7 ≡ 7 mod 14); group −1, +1; nothing for 0 |

* **Page dial (byte 10):** new index = (index + signed byte) mod 14 — +2 from Rec 1 lands on Rec 3, +1 on Rec 4, +5 on Set-up 3;
  +3 then +2 on Rec 4 then Playback.  M56's forward run (values 1, 2, 3, 4, 5 → ring 6 → 8 → 11 → 1 → 6) is the same law (+2, +3,
  +4, +5), and its backward run (6 → 4 → 1 → 11 → 6 → 0 → 7) is 0xfe, 0xfd, … read as −2, −3, −4, −5, −6, −7: the "step growing with
  consecutive clicks" was the script, not the firmware.
* **Group dial (byte 9):** one group in the sign's direction per report with a non-zero byte, the magnitude ignored (1, 3, 2 → three
  forward steps Set-up → Custom → Rec → Playback; 2, 1 → Playback → Set-up → Custom).  A byte of 0 (10=0 at 50 s; 9: 0xff → 0 at 80 s
  of d2) moves nothing.  So the byte is **the number of detents since the previous report, two's complement**, and the firmware
  consumes it whole: the page dial by count, the group dial by sign.
* **Timing:** the flips land 120–180 ms after the scripted report (60 138 / 60 165 / 70 137 … ms for reports at 60 000 / 70 000 …),
  the edge-report path of M46, not the 2.4 s key latency.

### 1.2 The consumer

* The backlog's candidate listeners (`0x102a8978..0x102a9b6e` and the others "reading key values 0x2a / 0x2b through KeyEvent
  slot 6") are withdrawn: their helper `0x104a5a76` is the **system-parameter getter** (jump table `0x107805d4`, ids < 0x59), and the
  0x2b they pass is a parameter id, not a key.
* Probe on KeyEvent slot 6 (`0x104b7480`, ids 0x2a/0x2b, `dialval_log`): the only callers are in **task 2** at report + 2 371 ms —
  `0x105967d0` / `0x105967fc` / `0x10596afa` for 0x2b and `0x10596780` / `0x105967ac` / `0x10596ae4` for 0x2a — three reads each per
  report, two seconds after the page had already flipped: the status / information readers, not the menu.
* Probe on every other KeyEvent slot (`dialslot_log`, `_m65d3`): only **slot 5** (`0x104b7452`, the fourth image at +0x37) is ever
  asked for 0x2a / 0x2b — by task 48 (`0x105ec09c`) and task 2 (`0x10596c5c`, plus slot 1 `0x104b734a` from `0x10596c6e` for 0x2b),
  again at report + 2 369 ms.  That fourth image holds the **changed bits** (current XOR previous: byte 10 = 0xfd for 2 after the
  initial 0xff, 0xfc for 0xfe after 2, 0x07 for 0xf9 after 0xfe).  So the menu's consumer, which acts within 150 ms, **does not go
  through the KeyEvent query slots** with the dial ids — it reads the record's bytes another way; its code is not located (UNKNOWN,
  M66 #2: a read watch on the record copy around the flip).

## 2. Item 2 — where the sub-CPU's switch image comes from (STATIC, second FR image KB536C)

### 2.1 No port sampling: a serial request / response chain

* **The transfer primitive `0x9f8d0(cmd, dst, n)`** (callers: the poll loop `0x9e478`, the state entry `0x9e556`, `0x9f130..`,
  `0x80416`, `0x83c70`): gates on the link flag `0x34127` bit 2 and, for the command classes 0x38–0x3b, 0x65–0x6c (and 0x90–0x9b in
  the sibling `0x9f974`), on `0x34128` bit 8 / `0x34114` bit 4; then `0x9fa92` (saves the interrupt mask word `0x3f008`, drives a
  handshake line: port 0x18 bits 2 / 4 through `0x88022` / `0x88068` / `0x880a6`, which write the port shadow `0x3401c[port]` out
  through **serial channel 2 at I/O 0x74** in `0x88304` — a port expander), `0x9fae8(cmd)` (stores the command at `0x34121`, timing
  by `0xc4930`, transmits it with `0x9fdf8` → `0x853e6` = data register +4 of **serial channel 3**), then n × `0x9fcf8` (poll the
  status bit at +2 through `0x85362`, read the data register +4 through `0x853ec` into `0x341ab`, store to dst), `0x9f2fe` restores.
  The channel table `0xebe00` (`0x851a8(n)` = entry n) holds 0x60, 0x68, 0x74, **0x80**, 0x8c, 0x98, 0xa4, 0xb0, 0xd0, 0xe0, 0xf0,
  0x100, 0x181, 0x180, 0x183, 0x182 — channel 3 = I/O **0x80** (a UART-style block: control +0 bits 0/1 via `0x85252` / `0x8523c`,
  status +2, data +4; the bit meanings are INFERRED from use).
* **The poll loop `0x9e478`** (when `0x34127` bit 2 is set): `0x9f826` (command **0x33 → 0x34100**, 16 bytes), **0x64 → 0x34119**
  (2), **0x39 → 0x34115** (4), **0x3a → 0x3411b** (4: its last byte `0x3411e` = **dial A = image byte 9**), **0x3b → 0x3411f** (1);
  the state entry `0x9e556` asks **0x31 → 0x34100** (8) + 0x3b; `0x9f140..0x9f1ba` ask for `0x34128`, `0x34137`, **0x38 → 0x34114**,
  `0x34119`; `0xc2f3a` asks 0x93 → `0x3413c` (1).  `0x9f846` is the 8-byte variant (0x32 → 0x34108).
* **Bulk reads on the same channel:** `0x9ed08` (13 bytes → `0x34113`), `0x9ed34` (**14 bytes → `0x34140`**: byte 4 = `0x34144` =
  **dial B = image byte 10**), `0x9ed1e` (32 → `0x34100`), each after the wait `0x9f4b0(0x1b76)` and byte by byte through the 0xff
  exchange `0x9ef2a` (write 0xff to +4, poll, read +4).  `0x9e7a2..0x9e826` chooses between them on the state word (== 8), `0x34107`
  bit 2, `0x34114` bit 2 and a list of codes in `0x34113` (0xf4 0xf3 0xee 0xe7 0xe1 0xec 0xe9 0xe6 0xe5 0xdf 0x39 → `0xa0fae(0x22,
  0xc)` instead of the 14-byte read).  `0xa0e0a` reads two bytes into `0x34140` / `0x34141` with the port-0x18 line toggled
  (bit 2 low … bit 4 high) — a chip-select pattern.
* So **KB536C has no quadrature decoders and no switch ports**: the switch image is assembled from the answers of a further device
  (the one behind channel 3 — the FM3 or the MB95F of the PCB atlas; its firmware is not in the update file).  Which physical switch
  is which image bit cannot be read from this image: UNKNOWN, one hop further out.

### 2.2 The dial bytes on the sub-CPU side

* `0x9e5fa` zeroes `0x34114`, `0x34115..0x34117`, **`0x34118..0x3411f`** and `0x34142` (halfword stores) when the state word & 0x11ff
  is not 8 — a reset on link state, not a per-report clear (M64's "clears 0x3411e" re-read).
* The sub-CPU's own readers: `0x92086` sets `0x346d5` = ((`0x34109` & 0xf0) >> 2) + 0x44, then if `0x34118` bit 5: ± ((`0x3411e` & 0x30)
  >> 4) by `0x34118` bit 4, else 0x53 / 0x52 by `0x34702` bits 1 / 2; `0x90522` sums ((`0x34108` >> 2) · 5) << ((`0x34108` & 3) · 2)
  with `0x34144` / `0x34145` / `0x34146` each decoded as (byte & 0x7e) >> 1, × 4 when bit 0, negated when bit 7 (bit 7 of `0x34126`
  gating), table `0xec748[0x34102 & 7]`.  These are sign-magnitude readings for the sub-CPU's own purposes; the **main CPU receives
  the raw bytes** (chunk 0 of the 0x46 report, M64) and the executed law reads them as two's complement — which encoding the real
  device sends is UNKNOWN (model bytes in every run).
* The **status variant** of the report (`0x342d9` ≠ 0) carries at payload bytes 3–5 the halfword `0x3451e` (high, low) and `0x34129`
  (writers `0xa708c`, `0xdd340`, `0xde21a`, `0xe334c`, `0xeba44` — a 16-bit quantity updated by several routines; not followed).
* Open point: the key table reads the **mode dial** (id 0x2f) from image byte 12, low nibble, but chunk 0's payload byte 12 is a
  constant 0 in the plain variant — either the image is not payload-aligned or the mode dial travels elsewhere (UNKNOWN).

## 3. Item 3 — the resize unit's +0x2c / +0x2e fields, cross-checked (STATIC + EXECUTED, outside readings)

### 3.1 The Nikon Hacker model and the K10D tree

* `FrResolutionConverter` (two channels, 0x40020000 / 0x400f0000; interrupt 29 + channel): **+0x02 command** (start bit 0x4000, op
  0x410 implemented as a copy, anything else "unsupported"), **+0x0c interrupt status** (0x8000, write-to-clear), **+0x10 / +0x12
  "scale factor 0 / 1"** (0 in their trace), **+0x14 / +0x16 "scale factor 2 / 3"** (0x100; "we still do not know what they mean"),
  **+0x18 / +0x1a destination image width / height**, **+0x20 / +0x22 source / destination buffer width**, **+0x2c / +0x2e = the low
  4 bits of the source / destination address**, **+0x30 / +0x40 = their upper 28 bits**; the copy walks destinationImageHeight rows
  of destinationImageWidth bytes with the two buffer widths as strides.  Their use case (D5100-class Expeed: 576 × 2 strips of a
  YUV422 frame into screen memory) never leaves 1:1.
* The K10D tree knows the two units as four objects (`cls_105a2820` / `cls_105a28b4` × bases 0x40020000 / 0x400f0000, created in
  `initialize_camera_subsystem_objects.c`) and their interrupt helpers (`rescon0/1_irq_status/clear/enable`: status +0x1ffe bit 15 /
  +0x0e bit 3, enable +0x1ffc / +0x10) — the older register revision; no writer of +0x2c was found in the C tree.
* Agreement with M62/M63 on every field we had: command / op, the 8.8 ratios in +0x14 / +0x16 (our "ratio", their "scale factor
  2 / 3": source = destination × ratio / 256, 0x100 = 1:1), destination size +0x18 / +0x1a, pitches +0x20 / +0x22, aligned addresses
  +0x30 / +0x40.  New from the K-5 II accessors: **+0x10 / +0x12 take descriptor +0x2c / +0x2e (9 bits)** — the initial phases (0x5c
  vertical for the 424 → 420 job, 0x80 / 0x80 for every 2:1 halving, 0x8e / 0x6e for the compose → block-B job): their "scale factor
  0 / 1".

### 3.2 +0x2c / +0x2e on the K-5 II: the sub-16-byte offsets (M63 corrected)

* The driver `0x105259ac` writes descriptor **+0x54 → register +0x2c** (`0x1069551e`) and **+0x56 → +0x2e** (`0x1069553c`), both
  **masked to 4 bits**; +0x30 / +0x32 → +0x18 / +0x1a masked to **13 bits** (`0x1069545e` / `0x10695480`), +0x34 / +0x36 → +0x14 /
  +0x16 (12 bits), +0x2c / +0x2e → +0x10 / +0x12 (9 bits), +4 / +6 → +0x20 / +0x24, +8 / +0xa → +0x22 / +0x26, +0x1c → +0x40 (M62).
* EXECUTED (`_m65z2`, the descriptor at every driver entry, `desc_log`): the display chain has +0x54 = +0x56 = 0 with 16-byte-aligned
  addresses; the **OSD job for block B** has destination `0xc1c4a1a4` in the descriptor (the compose offset (32, 24) in a 720-pitch
  plane = 0x43a4) and **+0x56 = 4 = its low nibble**, +0x54 = 1; the **zoom jobs** have aligned addresses and **+0x54 = 4 (luma) /
  2 (chroma)** — a source x-offset of 4 luma pixels is 2 chroma pixels.  Three independent confirmations of the Nikon reading; the
  "expanded output mode" of M63 §2 is withdrawn.
* **Correction of the M65 backlog's reading of `0x1059d3ea`** (EXECUTED, `_m65z3`, probes at its entry and at the operands): the
  structure it fills is **not the transfer descriptor** but the playback *view request* — r4 = the request (its +0x2c / +0x2e = the
  output size, **640 × 432 for the letterboxed view, 640 × 480 for the zoom view**; +0x30 the orientation; +0x36 the **zoom percent**,
  also passed in r5: **100 → 120 → 170 for the first two rear-dial detents**) — and its +0x54 = (A << 8) / B is an 8.8 ratio with B =
  the output width 640 and A = S × 100 / percent, S a width of 13 120 units in the main-view calls (670 in the first call): 0x1480 =
  20.5 at 100 %, **0x1114 at 120 %, 0xc0e at 170 %** (what S measures is UNKNOWN).  So the 4 / 2 in the transfer descriptors' +0x54 /
  +0x56 are written by another builder (not located) and the ratio and the nibble never meet — the apparent conflict of M63 is gone.
  `0x1059c98e` / `0x1059c4a4` return the Size structs (req+0xc or +0x14 by orientation, scaled by 100 / percent; req+0x2c / +0x2e,
  swapped for orientations 1 / 3); `0x104812e0` / `0x104812ea` are the Size accessors .w / .h.

### 3.3 The zoom canvas (EXECUTED from the descriptors; the hardware's rendering UNKNOWN)

* Step 1 (byte 10 = 1 at 50 s; jobs at 52 383–52 385 ms): the luma job reads the full-size Y plane (4928 × 3264 — the footage's
  size; M62's 4672 × 3104 was wrong) from (x 4, row 11) with ratios 0x7b / 0x111 (4920 × 3242 → symmetric 4-pixel / 11-row margins)
  into a **10240 × 3040** destination at `0x117da450` = row 2320 of a **10240-pitch canvas at `0x10132450`**; the two chroma jobs
  5120 × 1520 at `0x151dc450` / `0x1649c450` from (2, 5); then **four 2:1 passes** (ratio 0x200, phase 0x80 / 0x80) 10240 × 7680 →
  5120 × 3840 → 2560 × 1920 → 1280 × 960 → 640 × 480 (luma) and 5120 × 3840 → … → 320 × 240 (chroma), ping-ponging between
  `0x10132450`, `0x171b2460`, `0x1083a460`, `0x109fc470`; then the compose → block B jobs.  15 + 4 jobs per step.
* Step 2 (byte 10 = 2 at 58 s; 60 368 ms): canvas 5120 × 3840 (pitch 5120), the picture 5120 × 2160 at row 840 (from (?, 7), ratios
  0xf6 / 0x181), three 2:1 passes.
* The canvas is 16× (step 1) / 8× (step 2) the 640 × 480 frame and the picture sits vertically centred in it (2320 + 3040 + 2320 =
  7680; 840 + 2160 + 840 = 3840).  But the picture rows (3040 for 3242 source rows while the width doubles) give a 3.37 : 1 picture,
  and the destination-width register receives **2048** for the descriptor's 10240 (13-bit mask) — M63's "2048 × 3040" register log
  explained.  What the hardware draws for these two jobs — the zoom view's pixels — is **UNKNOWN**; the M62 model's rendering of them
  stays wrong and is not changed.  The view request's output size switches from 640 × 432 to **640 × 480** for the zoom view and the
  zoom percentages are **120 % and 170 %** for the first two detents (EXECUTED, `_m65z3`).

## 4. What this does not prove

The law is executed on the model's bytes; the device that produces them on the camera (behind the sub-CPU's channel 3) and its
encoding are not in any image we have.  The menu's dial consumer is not identified by code (no KeyEvent slot call carries the dial ids at the flip time).  The channel-3 register bits are
INFERRED from use.  The zoom view's pixels are not rendered; the +0x18 truncation is read from the accessor, not observed on hardware.
Nothing of the second image was executed.

## 5. Host steps, models that changed, tests and files

* `p3ntax_m62.py`: probes only — `desc_log` (driver entry `0x105259ac`: the 0x70-byte descriptor), `dialval_log` (slot 6),
  `dialslot_log` (slots 1–5), `zoomab_log` (`0x1059d3ea` entry: r4 = the view request, r5 = percent; the result).  No model changed.
* Runs: `_m65d1`, `_m65d2`, `_m65d3` (Rec menu, `P3NTAX_DIAL_SCRIPT`, edge reports, budget 150 M), `_m65z2`, `_m65z3` (playback zoom,
  footage card, `P3NTAX_M62_MMIO/RESIZE=1`, budget 60 M).
* Tests R63a (STATIC: accessor masks and offsets, the driver's field routing, the view request's division and copy, the Size accessors,
  the sub-CPU transfer primitive, channel table entry 3 = 0x80, the poll loop's commands and destinations, the bulk readers, the
  sub-CPU's dial readers, the port-expander write) and R63b (the dial law replayed over the three runs' scripts against the flipped
  pages); suite 151/151.
* Scratch listings: `dis_m65_*.txt`, the Java / C excerpts under `ext/`.  Next: `K5II_M66_RESEARCH_BACKLOG.md`.
