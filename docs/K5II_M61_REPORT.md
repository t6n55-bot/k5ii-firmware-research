# K5II — M61 report: the image unit's picture-ready events and input path (item 1), the verification result's consumers (item 2), the 0x45 reply and the dial record (item 3)

Offline only, original firmware images, private emulated memory.  Tools: `p3ntax_m61.py` (job-command and request-struct probes, opt-in
image-unit header/done model `P3NTAX_M61_IMG=1`, result-record / file-info / input-record read watches, link-completion probe), tests
R58a–c (static) and R59a–e (runs), suite **141/141**.  The rebuilt frame is also saved as `K5II_M61_playback_preview_frame_640x424.png`.

## 0. Result in one paragraph

The image unit's "picture ready" path is now executed end to end.  The unit has three interrupt pairs; the header-parse job (mode 2) is
answered by pair C bit 3 (dimensions and sampling class into +0x7..+0xa / +0x0) together with the done bits (B bit 7, C bit 6) whose tail
event carries the status code from +0x10 (0 = success); the descriptor's +0xf28 is the stream's **physical address** and +0xf24 its length in
512-byte sectors (the footage JPEG's preview, thumbnail and whole file).  Two firmware gates were found and satisfied: the playback consumer
`0x105b2c20` accepts code 0, and the decode validator `0x104cc644` accepts only sampling classes 1 (4:2:2) and 2 (4:2:0).  With the M61 model
(`P3NTAX_M61_IMG=1 P3NTAX_IMG_CODE=0 P3NTAX_IMG_HDR_CLASS=1`) **the firmware issued the decode job itself** (mode 1: source, three plane
addresses, 640×480, 36 025 bytes), the opt-in pixel model decoded the preview into the planes, and the firmware's **2D engine cropped them
into a 640×424 4:2:0 display frame** at physical 0x1013b120 — the preview picture, as the firmware assembles it, is
`m21_traces/m61_frame_m61i7_from_ops.png` (RECONSTRUCTED pixels from the model's decoder, EXECUTED geometry and addresses).  Whether the
display controller then shows that frame is M62 #1.  Item 2: the verification results are the file-info fields +0x108/+0x10c (2 = owner string
present, 1 = digest verified; both fields of the footage verify), copied word by word into the playback-info object (+0x250/+0x254).  Item 3:
M60's "republished switch image" blocks are the CPUCOM receive frame buffers — the dial bytes travel record → switch record → controller
copy → the controller task's handler, and the page law of four runs stands (0xff = no reading, the first value initialises, each later
change moves one page).  Tests R58a–c, R59a–e; suite **141/141**.

## 1. Item 1 — the image unit 0x40030000 (STATIC, confirmed by the M60 run data; model EXECUTED in `_m61i1`)

**Three interrupt pairs (STATIC, handler `0x1051fe2e`, accessors `0x1068f95c..0x1068fa2a`).**

| pair | registers | enable written per job | notification to the driver |
|---|---|---|---|
| A | `+0xff4` enable / `+0xff6` status, bits 12–15 | 0x4000 (bit 14) | `0x80000021` |
| B | the halfword `+0x402`: **high byte = enable, low byte = status** (mask 0xbd); acknowledged by writing the low bits back | 0x8100 → bits 7 and 0 | `0x80000020` |
| C | `+0xe` enable byte / `+0xf` status byte (cleared by writing 0) | 0xcc → bits 7, 6, 3, 2 | `0x80000022` |

M60 read pair B as "+0x402 status with enable +0x602": the accessor `0x1068f982` addresses `0x40030602 − 0x200` = `+0x402`; the pair is one halfword.

**The driver's branches (`0x10520542(obj, notification, bits)`, STATIC).**  A bit 14: mode 2 → event `0xe00004` with the constant 0x10 (M60's
result 16); mode 1 → signal 5 on the object's semaphore.  A bit 13 → `0xe00002`/12.  B bit 7: mode 0 → `0xe00001` with the 24-bit value
`+0xb..+0xd`; mode 1/2 → flag `obj+0x40` = 1.  C bit 2 → `0xe00004`/0x10; **C bit 3 = the header event**: `+0x7/+0x8` → `obj+0x3a`,
`+0x9/+0xa` → `obj+0x38`, `+0x0 & 7` → class table `0x107c2000` (0/1/2/3) → `obj+0x3c`, re-arm, event `0xe00005` (the callback `0x104cb830`
stores **result 0** for it); C bit 5 → `0xe00004`/0xd; C bits 6/7 → flags `obj+0x41`/`+0x42`; **tail**: `obj+0x40 && (+0x41 || +0x42)` →
disable, event `0xe00003` with the code `+0x10 & 0xf` (0..14 identity, else 0).  The callback routes `0xe00001/2` to `obj+0x24` and
`0xe00003/4/5` to `obj+0x28` and sets flag 32.  The caller `0x104cba32` maps `obj+0x28` (`0x104cc696`) into **record+0x1c**, copies
`obj+0x38/+0x3a` into **record+0x14/+0x16** and the class `obj+0x3c` into **record+0x18** (0x105212a8).  **Correction of M60:** the compare at
`0x104cbc80` classifies the format class 0/1/2/other into record+0x18; it is not the pass/fail decision.  The record goes out with event
`0xc00007`; the "cannot be displayed" decision is taken by the record's consumer (§1.3).

**Three job commands (STATIC) set the driver mode `obj+0x34`:**

| command | mode | programs | completion the driver expects |
|---|---|---|---|
| `0x10520d10` (event `0xc00004` path; the five PLAY jobs) | 2 | descriptor +0xf00 = 1, +0xf24 = sector count, +0xf28 = source, outputs 0; A 0x4000, B 0x81, C 0xcc | C bit 3 (header) → `0xe00005` → result 0 + dimensions |
| `0x10521008` (event `0xc00002` path) + `0x105219a2` | 1 | +0xf28 = request+0 (source), **+0xf10/+0xf14/+0xf18 = request+4/+8/+0xc (three output addresses)**, +0xf24 = (request+0x10 >> 9) + 1, bank bits +0xf00 bits 10/11, +0xf20 bit 10; scale/format bits of +0xf00 from request+0x18/+0x20 | B bit 7 (+0x40) and C bit 6/7 → tail `0xe00003`, code +0x10 & 0xf |
| `0x10520852` (callers `0x104cbcfe/0x104cbf4e/0x104cc0f0/0x104cc20c/0x104cc3e2`) | 0 | +0xf10/14/18 = request+0/+4/+8, +0xf28 = request+0xc, +0xf24 = request+0x18 >> 9, +0xf02 width (mask 0x7ff0), +0xf08 (width+1)/2, +0xf04 height (0x1ff0), +0xf06; A 0x2000, B 0x80 | B bit 7 → `0xe00001` with +0xb..+0xd |

**The input path (STATIC + M60 run data, test R58b).**  `+0xf28` is written by `0x106904a6` as **source & 0x3ffffff0 — the stream's physical
address**: the five PLAY jobs carry `0x10132450`, which is the card model's first 1 MB streaming destination `0xd0132450` (M57) under that
mask; the CPU's 0xc0/0xd0 windows map to the physical 0x00/0x10 banks (the converter `0x1051c728` and the bank bits 10/11 of +0xf00 carry
the bank).  `+0xf24` (`0x10690476`, mask 0x7ffff) is the **length in 512-byte sectors**: the sequence 0x47, 0x10, 0x5e03, 0x47, 0x10 of the
five jobs is exactly ⌈36 025/512⌉ (the MakerNote preview, 640×480), ⌈7 900/512⌉ (the EXIF thumbnail, 160×120) and ⌈12 322 198/512⌉
(the whole file, 4928×3264) of the newest footage JPEG, then preview and thumbnail again.  M60's "+0xf28 = ROM blob 0x10132450" is
withdrawn: the value is a RAM address in the unit's address space.  **The firmware streams the JPEG into RAM and hands the unit the
physical address and the sector count; the unit parses the header itself (mode 2) and, in a second job (mode 1), decodes into three output
buffers (request+4/+8/+0xc) — a planar output (three addresses; the mode-0 job programs a chroma width of (width+1)/2).**

### 1.3 The runs

**`_m61i1` (header model, code 0).**  All five mode-2 jobs completed through the firmware's ISR chain (vector 24, five flag-32 wakes by
`firmware-isr`): the model read the SOF of the stream at the descriptor's address — 640×480 (sectors 0x47), 160×120 (0x10), 4928×3264
(0x5e03), 640×480, 160×120, i.e. the three JPEG streams of the file, found at CPU `0xd0132450` for every job — and the driver delivered
result **0** with the dimensions (`res_writes`: `0x104cb85e` stores 0 at obj+0x28, the `0xe00005` path).  The caller's record (`0xc0233e54`:
+0 source `0xd0132450`, +0x10 stream length 36 025 / 7 900 / 12 322 198 bytes, +0x14/+0x16 dimensions, +0x18 class, +0x1c code) was read by
**task 50** (`0x105aa5d0..0x105aa5e4`, `0x105ac3b8`, `0x105ac156`, `0x105aa58a`) — and the page was still "This image cannot be displayed".
The consumer settles the decision (STATIC on those readers): `0x105aa59a` builds the request record on its stack (+0x18 = 1, +0x1c = 0, +0x20 = 1
initial), sends it as event `0xc00004` through `0x105ab64e`, waits on flag 4, copies the dimensions out (`0x104812d4`) and the class, and
**returns success only when record+0x1c == 1** (`0x105aa5e4..0x105aa5ea`; `0x105aa4ec` the same).  So the header event's result 0 is a
failure: **the unit's "header parsed" completion must carry code 1**, which only the tail event `0xe00003` (B bit 7 + C bit 6/7, code
`+0x10 & 0xf`) can deliver — in one interrupt together with C bit 3 (the handler walks pairs A, B, C and the driver tests C's bits 2, 3, 5, 6,
7 before the tail, so one interrupt sets the dimensions and then the code).  `0x105ac0ce`/`0x105ac26a` then size the output buffer for the
format the consumer asks for (`0x105b2d7a`: always 2 = 4:2:0): Y = w×h, Cb at +w×h, Cr at +(w/2)×(h/2), total w×h×3/2 (format 1 would be
4:2:2: Cb = Cr = (w/2)×h, total w×h×2), stored at `0x105ac36c..0x105ac37e` (→ request +0x20/+0x24/+0x28/+0x2c) after a check against the
available buffer (`0x1059e238`).  The validator's "format" (request +0x20 = the header class) is the INPUT sampling; the output layout is 4:2:0.

**The real consumer and its two gates (EXECUTED `_m61i1..i3`, task-pc traces).**  Neither atlas caller of `0x105aa59a` ran; the executed
caller is `0x105b2c20` (task 50).  Its acceptance test is `cmp #1, code; addc` — success when **code < 1, i.e. code 0** (the `== 1` reading
above was wrong; the header event's natural result 0 is the success value).  With code 0 (`_m61i1`) task 50 went on to the size check
`0x105ac0ce`, the plane layout `0x105ac26a` and the decode request `0x105aa4ec` (event `0xc00002`); task 20 ran the `0xc00002` path and the
**validator `0x104cc644`**, which rejected the request: it accepts only format class 1 (4:2:2: width multiple of 16, height multiple of 8) or
2 (4:2:0: both multiples of 16), width/height ≤ 0x2000 and a stream ≤ 0xfed260 bytes, returning 0xc / 0xf otherwise — class 0 (the unit's
`+0x0 & 7` left at 0) gave 0xf, the mode-1 job never started and `0x104811e2(obj, 2)` drew the page.  With code 1 (`_m61i2`, and `_m61i3`
with class 1) the consumer took its error exit `0x105b2e60` at once.  So the header completion must report **code 0 and the sampling class
in `+0x0` bits 0–2 (1 = 4:2:2 for the 0x21-sampled footage)** — `P3NTAX_IMG_CODE=0 P3NTAX_IMG_HDR_CLASS=1`.

**`_m61i5/_m61i6` (code 0, class 1, pixel model).**  The firmware issued the **decode job**: mode 1 (`0x10521008`), request `0xc020ff88` =
`d0132450 ce441020 ce48c020 ce49ec20 00008cb9 0280 01e0 00000002 00000000 00000001 …` — +0 source `0xd0132450`, **+4/+8/+0xc = Y / Cb / Cr
plane addresses `0xce441020` / `0xce48c020` / `0xce49ec20`** (Cb = Y + 640×480, Cr = Cb + 320×240: the 4:2:0 layout the consumer requests from `0x105ac26a` with
format 2, EXECUTED), +0x10 length 36 025, +0x14/+0x16 = 640 × 480, +0x18 = 2, +0x1c code 0, +0x20 format 1; descriptor `+0xf00 = 0x40c1`, outputs
`0xe441020/0xe48c020/0xe49ec20` (physical), source `0x10132450`, 71 sectors.  The pixel model decoded the 640×480 preview with PIL and wrote
307 200 + 153 600 + 153 600 bytes into the three planes (RECONSTRUCTED output format: planar, stride = width).  What the firmware does with
the planes next: §1.4.

### 1.4 The display path (EXECUTED `_m61i6` 2D-engine log; frame rendered in `_m61i7`)

Right after the decode job completed, the render worker's **2D engine** (DMA unit 0x40060000, M32 model) copied from the three planes:
`copy 640×424 src 0xe445620 → 0x1013b120`, `copy 320×212 src 0xe48d1a0 → 0x1017d520`, `copy 320×212 src 0xe49fda0 → 0x1018de20`, then
`fill 640×432 index 4 → 0x1019e730`, `fill 320×216 index 0x80 → 0x101e1f30`, `fill 320×216 index 0x80 → 0x101f2d30`.  Reading: the Y source
starts 28 rows into the plane (0x4600 = 28 × 640) and 424 rows are taken — the 3:2 image area of the 640×480 panel (28 rows cropped top and
bottom); the chroma sources start 14 rows in (0x1180 = 14 × 320) and take 212 rows — i.e. the firmware addresses the decoder's chroma planes
as **320 × 240 (4:2:0)**, not 320 × 480: the unit's output format is 4:2:0 planar (the plane layout of `0x105ac26a` only reserves the larger
4:2:2 size).  The destination is a **4:2:0 display frame** (Y 640×424 at 0x1013b120, Cb at +0x42400 = 640×424, Cr at +0x10900 = 320×212),
and a second frame (640×432 / 320×216) is cleared to Y = 4, Cb = Cr = 0x80 (black).  `_m61i7` (chroma model 4:2:0) recorded the same three copies and
the pixel model's planes; its in-run frame dump came out empty because the 2D model translated the destination 0x1013b120 into the wrong
window (it mapped only physical addresses below 0x10000000 into the 0xc0 window; fixed in `p3ntax_m21.py` for the next runs), so the frame
was rebuilt offline by applying the recorded operations (same sources, offsets, sizes) to the model's planes:
`m21_traces/m61_frame_m61i7_from_ops.png` (640×424).  Its pixels are the model's PIL decode of the file's preview — RECONSTRUCTED; what is
EXECUTED is everything the firmware decided: the stream it handed to the unit, the plane addresses, the 4:2:0 geometry, the 28/14-row crop
and the frame's address.

## 2. Item 2 — the verification result's consumers (STATIC + `_m61i1`)

The loop `0x1064657a(out, ctx, obj)` fills `out+0 = obj+0x124` (the **file-info object**), `out+4 = *(obj+0x2cc)`, `out+8 = 0` (the serial
match flag, M60), skips everything when `*(fileinfo+0x80)` ∈ {0x14, 0x15, 0x16} (`0x106467f4`: those file types clear `fileinfo+0x108/+0x10c`
and return), otherwise `0x106467b0` marks `fileinfo+0x108 = 2` when the string at `fileinfo+0x164` is non-empty and `fileinfo+0x10c = 2` when
the string at `fileinfo+0x185` is non-empty (`0x106ee528` = strlen), then runs the four items.  The owner-field handlers (`0x1064665e`,
`0x106466c2`) write **`fileinfo+0x108` / `+0x10c` = 1 when the stored digest matches the file's own string (and the serial flag was 1),
else 2**.  So the verification results are two 3-state fields of the file-info object: 0 = not applicable, 2 = present, 1 = verified.
The callers (`0x105729b2`, `0x10573918`, `0x10574914`, `0x1061fdca`) allocate the out struct (`0x1062ddf6`), copy a name into it (`0x1062e0ba`)
and store it at `record+0x10` of their own request record.

**Run `_m61i1` (EXECUTED).**  One verification for the playback file (type `*(fileinfo+0x80)` = 5, task 68): `fileinfo+0x108` and `+0x10c`
were first set to **2** (both owner strings present, `0x106467d0/0x106467ec`) and then to **1** by the owner-field handlers (`0x106466b8`,
`0x1064671c` twice) — **both owner fields of the footage file verify against their stored digests** (the serial flag was 1, M60).  The only
readers outside the verifier are in **task 50**: `0x105a6254`/`0x105a6268` in `0x105a611c`, which copies the file-info object word by word
(80 words from fileinfo+0, setter `0x105a8f90` → playback-info object + 0x148 + 4·index: the two flags land at **+0x250 / +0x254**) into the
playback information object; the out struct's fields +0x10..+0x20 are read by the information-screen builders `0x10573xxx`/`0x10576xxx`
(task 68).  The renderer that turns +0x250/+0x254 into a display element is the next level (M62).

## 3. Item 3 — the 0x45 reply, the receive buffers and the dial record (STATIC + `_m61d1`)

**Correction of M60 §3 (test R58c).**  The two blocks watched in M60 as "republished switch images", `0xc0424202` and `0xc04044d6`, are the
**CPUCOM serial unit's receive frame buffers**: their writer `0x106858c4` is in `0x1068589c`, which copies the data register `*(obj+0x2c)`
byte by byte into `*(obj+0x50)` and `obj+0x54..` and is called only by the serial interrupt handler `0x106850ac` (the register object
`0xc0404480`: `0xc04044d6` = obj+0x56).  What M60 saw as "the image driven through 00 and back" was the 0x45 reply frame (zero payload)
followed by the next 0x41 frame (0xff payload); the "dial step at 45.0 s" was the MENU exchange at camera 39.1 s.  The e-dial counters
live in the input task's record `0xc0454f88` bytes 9/10 (M52/M54).

**The 0x45 reply (STATIC).**  The message-to-store table `0x1077bd52` (25 codes: 0x40–0x44, 0x46, 0x47, 0x4a–0x4f, 0x51, 0x53, 0x54, 0x56–0x5e)
does **not** contain 0x45: a message 0x45 is routed by `0x104950e2` to the handler of index 25 (`0x10495286` → `0x1049575c`, the
"unlisted code" path), and the request completion `0x10492b4a` (descriptor table `0x1077babc`: 0x45 class 0, 0x50 class 1) hands the reply
to the requester's own listener (`0x10492cc0`: the entry at `req+0x34 + 32·i`, slot +0x40).  The 26-byte length is the firmware's own
table (`MSG_LEN`, M25); the payload's meaning is the power manager's listener — UNKNOWN, and irrelevant to the dial (the frame buffers are
not the dial's input).

**The dial record (`_m61d1`, EXECUTED).**  With d3's script and the read watch on `0xc0454f88`: byte 10 of the record changed 0xff→0 at camera
77.4 s, 0→1 at 87.4 s and 1→2 at 97.4 s (writer `0x104b7f3a`, the record builder, task 48), i.e. every scripted step reached the record ~2.4 s
after the script time (the periodic report cadence), and the pages were File Format (39 s), File Format (65 s, reopen), Cross Processing
(85 s), Movie (95 s): the first value after 0xff moved nothing, the next two moved one page each.  The record bytes are read only by the
input task itself (`0x104b74ee`/`0x104b74f8`: the copy of four 17-byte images into the switch record at +4/+0x15/+0x26/+0x37, `0x104b810a`,
`0x104b813e`, `0x104b831c`, `0x104b83b4`) — the UI consumes the **copy**, watched in `_m61d2` (filled).

## 4. Runs

| tag | purpose | knobs (all literal; every playback run: `P3NTAX_NO_UI_REQUEST=1 P3NTAX_EDGE_REPORTS=1 P3NTAX_SUB_REPLY_MSGS="0x45>0x45:0"`, `p3ntax_m61.py` defaults = JPEG footage card, `P3NTAX_CARD_DMA=2 P3NTAX_UNIT_POLL=1`, PLAY `43000ms:0x0a;43150ms:idle;60000ms:idle`) |
|---|---|---|
| `_m61i1` | header model, code 0, class 0 | `P3NTAX_M61_IMG=1`, budget 90 M |
| `_m61i2` | code 1, header + done bits in one interrupt, pixel model | `P3NTAX_IMG_PIXELS=1` (code default was 1), budget 100 M |
| `_m61i3` | code 1, class 1 | `P3NTAX_IMG_HDR_CLASS=1`, budget 100 M |
| `_m61i4` | code 0, class 1 — stopped after 31 min without a summary (slow post-decode phase) | `P3NTAX_IMG_CODE=0`, budget 110 M |
| `_m61i5` | the same with the stall detector — decode job + pixel model ran; stopped after 25 min | budget 70 M |
| `_m61i6` | the same with `P3NTAX_UNIT_DEBUG=1` (unit-copy and 2D-op prints): the 2D crop into the 4:2:0 frame observed; summary after 26 min | budget 62 M |
| `_m61i7` | chroma 4:2:0 + frame dump | `P3NTAX_IMG_CHROMA=420`, budget 56 M |
| `_m61d1` | d3's dial script, read watch on the input record | `P3NTAX_M61_DIAL=1 P3NTAX_CARD_DIR=virtual_card_clean P3NTAX_CARD_DMA= P3NTAX_UNIT_POLL=`, MENU 39/55/65 s, `P3NTAX_DIAL_SCRIPT="75000ms:10=0;85000ms:10=1;95000ms:10=2"`, budget 130 M |
| `_m61d2` | + the switch-record copy watch | as d1 |
| `_m61d3` | + the controller-copy watch | as d1 |

0 tracebacks; waiters file-based with bounded timeouts; two runs stopped by hand (`_m61i4`, `_m61i5`) because the emulator slows ~10×
once the decoded planes exist (every memory access crosses the chained observer wrappers) — M62 #8.
