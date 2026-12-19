# K5II — M57: the still-image stall is a hash engine, the playback screen renders, the page-dial law, the second FR image's vectors

Scope: items 1–3 of `K5II_M57_RESEARCH_BACKLOG.md`.  OFFLINE ONLY: original firmware images, private emulated memory, no physical
camera write, no flash, no installable modified firmware; observe-only on persistence.  Evidence labels: EXECUTED / STATIC /
RECONSTRUCTED / INFERRED / UNKNOWN.  Tools: `p3ntax_m57.py` (chains m53; the two opt-in device models below and their observers),
`p3ntax_hwmodels.DisplayUnitModel` (per-unit `DONE` bits and an `ON_START` callback, backward compatible), the scratch runners
`r2_timer.py`–`r2_timer4.py` (second FR image with a timer tick and bare-metal interrupts).  Tests R54a–e, suite 125/125.

## 0. Result in one paragraph

Item 1: the stills did not wait for an image decoder — they waited for **unit 0x400c0000, a hash engine** (SHA-1 by its padding and its
five result words; RECONSTRUCTED), which the M26 model never completed because this unit's enable/done bit is bit 14, not 15.  With the
unit completing (and, in mode 2, answering the SHA-1 of the programmed block) the firmware hashes the image's 20-byte serial field and its
owner-name fields, then hands the picture to **unit 0x40030400 and polls it without yielding** — the "software job in task 20" of M56 was
this poll (AVI and stills alike).  With that poll answered too, the firmware draws the **real DCF playback screen** for PLAY, LEFT and
RIGHT on both the JPEG card and the PEF card: the info bar reads `JPEG 1/ F ISO` / `RAW 1/ F ISO`, the pad icon is drawn, and the message
is "This image cannot be displayed" because the image unit produces no data yet (the next model).  Item 2: the page dial's step does not
depend on click timing — the k-th report moves k pages at 10 s and at 0.5 s spacing alike; the step is the counter's distance from its
value at menu open (M56's "acceleration" withdrawn).  Item 3: the second FR image has **14 real vectors**, a 16-entry serial-channel table
and a byte-exchange sequencer on channel 0xb; with a timer tick and a status model its main loop runs 36 iterations and 216 serial
transactions and then calls into the first 256 bytes of the image, which the update file replaces with the packaging header — the
emulation boundary for that image.

## 1. The still-image stall: the card transfer unit 0x400c0000 (EXECUTED / STATIC)

**Where the stills parked (re-read of `_m56f4/_m56f5`).**  After the playback key the playback task 50 asks the controller task 5 for
a sequence of mode steps (flag 71 bits 10, 6, 19, 6, 7, 16, 1 — each answered by task 5 from `0x1059f0e8`), then **creates a worker
task (68, priority 20, 8 KB stack)**, posts to its mailbox 42 and waits for flag 71 **bit 9**.  Task 68 runs the file-system read path
(`fs_read` 0x106c1070 → FAT layer → `fat_volume_read_sectors`; its first 5–6 sector reads are the ones the virtual card served) and then
calls the **request object** `0xc006d05c` (class `0x107bbe8c`, built once by `0x10649236/0x106495b8` with its own semaphore at +8 and
mutex at +0x10): `0x10649268` packs a descriptor (`0x10649532` → `0x106494b6`, a 64-bit little-endian value = argument × 8, with a second
packing selected by the flag byte +0xac), hands it to the **hardware unit `0x400c0000`** through the register library `0x1051ddb0`, enables
the unit's interrupt (`0x1051e374` case 9 → `0x1068f0ae`: +0x04 := 0x4000) and **waits on the semaphore** (`w_sem_acquire`, rp
`0x106493f0`) — kernel semaphore 53, count 0, no producer.  No kernel event follows the submission: the completion is a hardware interrupt.

**The unit's registers (STATIC, setters `0x1068eb40–0x1068eda4`).**  +0x00 status/busy halfword (bit 15 read by `0x1068eb50`); +0x02
control: **bit 14 = start** (`0x1068eb66`), bit 7 and bit 0 mode bits; **+0x04 interrupt enable, kept in 0xc000** (`0x1068f0ae/be`);
**+0x06 status, bits 0xc000** (`0x1068f0d0/e2`, cleared by writing them back); +0x10 bit 0, +0x12, +0x14 (word), +0x18 (word),
+0x1c (20-bit), +0x20 bit 0, +0x22 bits 1–2; +0x28–0x38 read-only words; five words +0x3c–0x4c written when the descriptor's byte 1
is set.  The handler `0x1051f79c` (group status bit 21 of I/O `0x580`, shared vector 24) matches status & enable in 0xc000 and notifies the
driver `0x10520208` with code `0x80000009`; the driver calls the request's callback (`0x106f1598`), which releases the semaphore.

**Why the M26 model never completed it.**  `DisplayUnitModel` knew unit `0x400c0000` from the dispatcher table (enable +0x04, status +0x06,
group bit 21) but with no start bit, so it armed on "an enable write with **bit 15**"; this unit's enable is **bit 14** (`0x4000`, written
once per request at `0x1068f0bc`) and its done bit is bit 14 too.  `_m56f4` shows the unit with `enable = 0x4000, started = 0`.

**The M57 model (opt-in `P3NTAX_CARD_DMA`).**  `p3ntax_hwmodels.DisplayUnitModel` gained per-unit `DONE` bits and an `ON_START` callback;
`p3ntax_m57` sets start = (+0x02, 0x4000), done = 0x4000 for this unit, records every register write and a register/descriptor snapshot at
each start, and lets the existing completion (status bit, group bit, vector 24, the firmware's own handler → driver → callback → semaphore)
run.  Mode 1 completes with the destination buffer untouched; mode 2 adds the sector copy once the register law is read from the mode-1
capture.

**What the "card transfer" is (EXECUTED, `_m57j2`, mode 1).**  With the completing model the unit started **once** (task 68, t = 52.59 M) and
the firmware's own chain released semaphore 53 (sig_sem at 52.80 M; task 68 then set flag 71 bit 9, task 50 woke and continued).  The
registers at the start: +0x04 = 0x4000, +0x22 bit 0, **+0x18 = 0xc006d080 = the request object's 64-byte buffer**, **+0x1c = 1**, all
others 0 — and the buffer holds `34 35 34 37 30 33 38 00…` = the 20-byte zero-padded string **"4547038"**, then **0x80 at byte 20** and
**0xa0 (= 160 bits) at byte 63**: the firmware had padded the message itself (`0x10649532`: copy, 0x80, zeros to 56, 64-bit big-endian bit
length — the SHA/MD5 padding; flag +0xac selects the 64-byte block).  After the completion the firmware reads **five result words
+0x28..+0x38** (`0x1051df20` → `0x1068ed4a..0x1068ed72`).  Five words = 160 bits: **unit 0x400c0000 is a hash engine, SHA-1 by the padding
and the digest size (RECONSTRUCTED hypothesis)**.  The string "4547038" is the 20-byte field at offset 4608 of `K5II5942.JPG` (inside the
MakerNote — the body/internal serial), read in the 8-sector head read.  So the still playback hashes a serial field of the image before it
goes on — the "image taken by this body" decision (which edit / RAW-development functions are offered) is the natural reading; what the
digest is compared against is not yet located.  Mode 2 (`_m57j3`, `_m57p3`) writes the SHA-1 of the programmed block into the result
registers (`p3ntax_m57._law_sha1`, verified against hashlib on the captured block: `<serial-digest> 1d1cdabb 831cf3c0 9b7d8a55 29fd09d1`).

**After the hash: the second stall (EXECUTED, `_m57j2`).**  Task 50 posted to mailbox 16 and woke **task 20**, which then ran **139 M
instructions** without a kernel call: the driver `0x10520d10` starts **unit 0x40030400** (control/status halfword: `0x1068fdd0` clears bits
13:12, `0x1068fd88` sets **bit 14 = start**) and polls `0x1068fdb8` until **bits 15:14 == 11** — a busy wait that never yields, so the
playback workers (62, 66, 67, priorities 20–22) starve behind it.  This is the same job that ran for the whole budget in the AVI runs of
M56 (`_m56f2/f6`, "16-bit sample unpacking"): it was this poll, not a software decoder.  Opt-in `P3NTAX_UNIT_POLL=1` answers the first
poll after a start with bit 15 (the unit completes; no data), records every write to the 0x40030000 block.  The reads of the JPEG after the
hash: the EXIF head (lba 34123–34131), the **thumbnail** (file offset 11 776 = lba 34146–34147, 69 sectors from 34147) and the **embedded
preview** (offset 54 272 = lba 34229–34237, read six times in 8-sector pieces) — the DCF playback works from the embedded images.

**The playback screen (EXECUTED, `_m57j3` JPEG card, `_m57p3` PEF/DNG card; `P3NTAX_CARD_DMA=2 P3NTAX_UNIT_POLL=1`).**  PLAY at 43 s, LEFT
at 60 s, RIGHT at 70 s each produce a playback page (`K5II_M57_playback_jpeg_cannot_display.png`, `…_pef_…`): the message "This image
cannot be displayed" centred, the **info bar `JPEG 1/ F ISO` (JPEG card) / `RAW 1/ F ISO` (PEF card)** — the file type is parsed from the
file, the exposure values stay blank — and the four-way pad icon with its down-arrow.  Per image the firmware hashes four blocks (the
serial field, the 13-byte owner-name field, a 14-byte variant of it twice; 12 hash jobs on the JPEG card, 16 on the PEF card where LEFT
lands on a DNG), starts the image unit 45 times (register block `0x40030000`: bytes +0x0/+0x1/+0xe/+0x12, halfwords +0x400 (control:
0x1000, 0x5000, 0xd000), +0x402 (0x8100), +0x404 (0x800), +0x408, +0x40a (0x8000 pulse)), and on the JPEG card **streams the whole newest
file in 2048-sector (1 MB) reads** (lba 34123, 36171, … — the main image after the thumbnail and the preview); on the PEF card it reads the
PEF's head, a 1 808-sector block at lba 201169 and the previous/next files' heads.  Nothing of the picture reaches a plane because the image
unit's output is not modelled; the frame buffers hold the firmware's own screen composition.  Tests R54b, R54d, R54e.

**Evidence table.**

| claim | label | evidence |
|---|---|---|
| task 68 parks on semaphore 53 inside the request routine `0x10649268` (rp `0x106493f0`) | EXECUTED | `_m56f4` kernel dump: task 68 `twai_sem sid 53`, created by task 50 at t = 52.58 M |
| unit 0x400c0000: enable +0x04 bit 14, status +0x06 bit 14, start +0x02 bit 14 | STATIC | accessors `0x1068f0ae/be/d0/e2`, `0x1068eb66`; enable call `0x1051e4ac` (R54d) |
| the firmware pads the message (0x80, zeros, big-endian bit length) and reads five result words | EXECUTED + STATIC | `_m57j2` start snapshot; `0x10649532`, `0x1051df20` |
| the unit is a SHA-1 engine | RECONSTRUCTED (hypothesis) | padding + 160-bit digest; the comparison target is not located |
| the first message is the image's 20-byte serial field "4547038" | EXECUTED | block bytes = file offset 4608 of `K5II5942.JPG` |
| task 20's 139 M instructions were a busy poll of `0x40030400` bits 15:14 | EXECUTED + STATIC | `_m57j2` task table; `0x10520d10` / `0x1068fdb8` |
| the DCF playback screen renders with the info bar and the message | EXECUTED | `_m57j3/_m57p3` pages 5/7/9 |

## 2. The page dial's step size (EXECUTED, `_m57d3`, `_m57d4`)

Two Rec-menu runs (MENU at 39 s), byte 10 stepped 0, 1, 2, 3, 4 — one click every **10 s** (`_m57d3`) and three clicks **0.5 s apart**,
then two, then one (`_m57d4`, 0 … 5).  Both give the **same page sequence**: File Format → Cross Processing (+1) → Movie (+2) →
English (+3) → EV Steps (+4) → [Cross Processing (+5)].  The k-th report moves k pages whatever the spacing — the M56 "acceleration"
reading is withdrawn.  The firmware takes the page step as **the counter's distance from the value it held when the menu opened**
(0xff → 0 = 1, 0xff → 1 = 2, …): the reference is not refreshed after a step.  Whether the real sub-CPU refreshes it through a report the
model does not send (the 0x46 report, record bytes 15–16) or whether the group dial (byte 9, which moved exactly one group per click in
M56) uses a different handler is UNKNOWN; the next check is one byte-10 step *before* the menu opens (reference at power-on vs. at menu
open).  Test R54a.

## 3. The second FR image: timer model, vector map, the boundary (EXECUTED / STATIC)

Scratch runners `r2_timer.py` … `r2_timer4.py` (the M55 smoke runner plus: a tick on I/O `0x190` bit 7 every 20 000 instructions, a
bare-metal interrupt frame — PS and PC pushed on r15, `reti` popped by the host — and a poll breaker that flips the *tested bit* of a
status register the firmware itself wrote).

**Vector map (STATIC, table at TBR `0xffc00`).**  The image has **14 real vectors**, not the "100 handlers" claimed in M56: 0 (reset
`0x8b55c`), 17/18/19 (external-interrupt groups: I/O `0x110–0x111`, `0x114–0x115`, `0x118–0x119` request/enable pairs, channel handlers
`0xc675e(0x10/0x11/0x18–0x1b)`, `0xe2262`, `0xa6724`, `0xe219c`, `0xa6574/0xa6632`), 20 (the three **reload timers** `0x4e/0x4a/0x48`,
table `0xec5c8`: underflow flag = halfword bit 2, cleared by `0x87050`; channel 2's expiry calls the sequencer step `0xd154e`), 38 and 45
(serial channels 5/6/7 and 0/1 of the `0x84de6` family: RX handlers `0xbbcca`, `0xbbe2a`, `0xba1ba`, `0xba246`), 41 (two channel-0 devices
of the `0x849d4` / `0x87d68` families → `0x830ca`), 51/53/54 (channels 7, 0xb, 0xc of the `0x846d6` family, I/O blocks `0x140–0x170` /
`0xf40–0xfd0` → `0x8968c`, `0x899b2`), 56/57 (`reti` only), 58 (unit 1 of the `0x85b52` family → `0xc9e98/0xc9f0c/0xc9f14`).  The two
256-entry tables `0xef800` / `0xefc00` that M56 read as ISR tables are **phase-handler tables of a byte-exchange sequencer**
(`0xdfb6c` / `0xdfc4e`: phase byte `0x342d4` → `0xef804[phase]`, `0x342ce` → `0xefc04[phase]`; command bytes `0x34404[]`, replies
`0x34344[]`; the exchange sends and receives one byte at a time on serial channel 0xb (`0x851a8(0xb)` → unit base `0x100`; TX = base+4,
status = base+6) with a handshake line = port `0x4` bit 1 (`0x8a3ec`)).  The channel table `0xebe00` names 16 serial-unit bases:
`0x60 0x68 0x74 0x80 0x8c 0x98 0xa4 0xb0` (12-byte stride), `0xd0 0xe0 0xf0 0x100` (16-byte), `0x181 0x180 0x183 0x182`.

**Execution with the timer model (`r2_timer4.py v20`).**  The main loop runs **36 tick iterations** (writes `0x190/0x194` 40×, `0x1ac` 36×),
the SPI master on `0x74` does 125 two-byte transactions, UART channel 0 (`0x60`) sends `6b d2 6b d2` and reads four replies, then the
loop waits on serial unit `0x8c` (channel 4): bit 1 then bit 2 of status `0x8e` (`0xb41ea` / `0xb41e0`).  With both bits modelled the
image performs **216 transactions on unit 0x8c** (data `0x90`), returns into its early-area routine `0x80520` (clears a bit at `r8+0x1c`,
`orccr #0x10` = interrupts on, `call 0x801a6` → `call 0x80080` with r4 = 9) and **lands in the OIOSMUO packaging header**: the first
0x100 bytes of the update file's region are the header, not the flash contents, so this call target is lost (`stres` at `0x80086`
= UNSUPPORTED).  The reload-timer interrupt (vector 20) ran 1 000 times; only channel 0's object is initialised in this phase, so the
sequencer step on channel 2 never fires.  The role of the image (which board, which link partner) stays UNKNOWN; the 16-byte CPUCOM
frame engine is not in it (no 16-byte sum loop; the only multi-byte protocol is the channel-0xb byte exchange).

Corrections to M56: "100 real ISRs in tables 0xef800/0xefc00" → 14 vectors, the tables are sequencer phases; "0x60–0x66 = the other
serial unit" → channel 0 of 16, used once at init (`6b d2 6b d2`).

## 4. Runs

| tag | purpose | key knobs |
|---|---|---|
| `_m57j1` / `_m57d1` / `_m57d2` | first attempts — **invalid**: the host UI-session request was left on (missing `P3NTAX_NO_UI_REQUEST=1`), the keys went to the session (PLAY woke the status screen, LEFT opened the WB selector, MENU did nothing) | — |
| `_m57j2` | PLAY 43 s / LEFT 60 s / RIGHT 70 s on `test_footage_jpg`, hash unit completing with the result registers untouched | `P3NTAX_CARD_DMA=1`, `P3NTAX_NO_UI_REQUEST=1`, `P3NTAX_SUB_REPLY_MSGS="0x45>0x45:0"`, `P3NTAX_EDGE_REPORTS=1`, `P3NTAX_AUTO_OFF_OFF=1`, budget 150 M |
| `_m57j3` / `_m57p3` | the same on the JPEG card / the no-video card with the SHA-1 law and the image-unit poll model | `P3NTAX_CARD_DMA=2 P3NTAX_UNIT_POLL=1` + as above |
| `_m57d3` / `_m57d4` | Rec menu, byte 10 = 0…4 every 10 s / 0…5 in bursts 0.5 s apart | `P3NTAX_DIAL_SCRIPT`, `P3NTAX_NO_UI_REQUEST=1`, `P3NTAX_EDGE_REPORTS=1`, budgets 115 M / 100 M |
| `r2_timer*.py` | second FR image, 20 M instructions, tick + vector 20 + poll breaker | scratch |

All variables literal; 0 tracebacks; suite 125/125 (R54a dial timing, R54b hash unit, R54c second-image vectors, R54d accessors, R54e
playback screens).

## 5. Corrections to earlier reports

- M56 §5c: "task 20 … a long software job on the AVI" → a busy poll of image unit `0x40030400` (bits 15:14) that never yields.
- M56 §5d: "a completion the host does not provide (the image decoder / image unit)" → the hash unit `0x400c0000` first, then the image
  unit's poll.
- M56 §3: "100 real ISRs in tables 0xef800/0xefc00" → 14 vectors; the tables are sequencer phase handlers.  "0x60–0x66 = the other serial
  unit" → channel 0 of 16.
- M56 §1: the page dial's "acceleration or un-reset reference" → the step is timing-independent; reference not refreshed within the menu.

## 6. Boundary

No camera write, no flash image touched, no service command.  The two device models are opt-in and observe-first: mode 1 of the hash
unit and the poll model produce no data; mode 2 writes a digest into the unit's result registers only (private emulated memory).  The
second FR image runs in a private bare-metal harness.
