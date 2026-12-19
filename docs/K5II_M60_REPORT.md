# K5II — M60 report: the image unit's job model (item 1), the digest match flag's consumers (item 2), the dial watch (item 3)

Offline only, original firmware images, private emulated memory.  Tools: `p3ntax_m60.py` (register snapshots + full write log of the
image unit, opt-in completion model `P3NTAX_IMG_UNIT=1` with the variants `P3NTAX_IMG_F00` / `P3NTAX_IMG_402`, result-struct flag watch,
switch-image change watch, result-code probe).  Tests R57a–c, suite **133/133**.

## 0. Result in one paragraph

The image unit 0x40030000 is now mapped as a register block of four groups and its decode job is modelled end to end through the
firmware's own interrupt chain (group bit 9, handler `0x1051fe2e`, flag 32): without the model every job ends in the firmware's own
**1 000 ms watchdog** (alarm 3), result code **9**, and the page "This image cannot be displayed"; with the model all five jobs complete
through vector 24 within the budget, but the driver reports result code **16** for the bit-14 interrupt (a constant in its mode-2 branch)
and the caller accepts only codes 0, 1 or 2 — so the same page is drawn.  The decision point is located (`0x104cbc80`), the completion
event that yields a "display" code is not the bit-14 interrupt (§1).  The digest match flag lives in the verifier's result struct and is
consumed only inside the verifier (the owner-field checks are gated by the serial-field match); its external reader is the caller of the
verification loop (§2).  For the dial, the change-watch on the republished switch image shows the scripted step arriving on time and
every MENU exchange under the reply knob driving byte 10 through 00 and back, whatever the scripted reply payload — the close/reopen
runs cannot test the reference; the law from the clean runs stands (§3).

## 1. Item 1 — the image unit 0x40030000 (EXECUTED `_m60i3..i9`, STATIC)

**Register groups (STATIC, every setter in `0x1068fd88..0x10690872` mapped to its offsets):** bytes +0x00/+0x01/+0x0e/+0x0f/+0x10..+0x12
(unit configuration); the control group +0x400 (bit 14 = reset/init pulse, bit 15 = busy — the M57 poll), +0x402 (status, mask 0xbd00,
the handler's second pair with enable +0x602), +0x404, +0x406, +0x408, +0x40a (0x8000 pulse), +0x480; single words +0x4c0, +0x500, +0x700;
the **job descriptor** +0xf00 (bit 0 run, bit 14 irq-enable via `0x1068ff78`, bits 15:14 = done test `0x1068ffa8`), +0xf02..+0xf0e,
+0xf10/+0xf14/+0xf18 (32-bit, zero in every job), +0xf1c, **+0xf20 (bit 14 = start)**, +0xf24 (0x47), **+0xf28 = ROM `0x10132450`** (a
high-entropy blob, UNKNOWN content — a unit program or table), +0xf2c; the interrupt pair **+0xff4 enable / +0xff6 status** (bits 12–15).

**A PLAY on the JPEG card (EXECUTED).**  Task 20's driver `0x10520d10` runs five jobs: reset (+0x400 0x1000/0x5000/0xd000, +0x404 0x800),
descriptor (+0xf00 = 1, +0xf20 = 1, +0xf24 = 0x47, +0xf28 = 0x10132450, address words 0), +0xff4 = 0x4000, +0x402 = 0x8100, +0xe = 0xcc,
**+0xf20 = 0x4001 (start)**, +0x1 = 1; then `sta_alm 3, 1000 ms` and `twai_flg 32` without timeout (the caller `0x104cba32`).  The 15
bit-14 writes to +0x400 M57 counted as "starts" are the resets around these five jobs.  Without a completion model the alarm expires
(the kernel's idle fast-forward), its handler writes +0xf00 = 1, +0xf20 = 1, +0x1 = 0x80, +0x400 = 0x1000, +0x40a 0x8000/0 and the result
field obj+0x28 gets **9**; the mapper `0x104cc696` (identity for 0..15, 16 otherwise) feeds `0x104cbc80`, which accepts **0, 1 or 2** and
otherwise takes the error path → "This image cannot be displayed" at 51 s.

**The completion model (RECONSTRUCTED, `P3NTAX_IMG_UNIT=1`).**  `DisplayUnitModel.UNITS[0x40030000] = (0xff4, 0xff6, 9, 0x1051fe2e)`,
start (+0xf20, 0x4000), done bit 0x4000: the firmware's ISR chain runs (handler reads +0xff6 & 0xf000, clears it, matches +0xff4, notifies
the driver with code 0x80000021 and the matched bits; the driver's bit-14 branch `0x1052055e` reads obj+0x34 == 2, zeroes +0x40..+0x42,
re-arms (`0x105212bc`: +0xf00 irq-enable off, +0x11 byte, `0x1068fd88`) and emits event 0xe00004 with the **constant 0x10**; the callback
`0x104cb830` stores it at obj+0x28 and sets flag 32).  All five jobs then complete through vector 24 at 45.9 s instead of the watchdog —
but the code is 16, outside {0, 1, 2}, and the same page is drawn (`_m60i5`; `_m60i7` with +0xf00 reading 0xc000 and `_m60i9` with +0x402
reading back 0 after the write-1-to-clear change nothing).  Reading: **the bit-14 interrupt is an acknowledged stop/abort or a stage
event, not the "picture ready" event**; the display codes 0/1/2 come from another event (the bit-13 branch emits 0xe00002 with value 12
to obj+0x24; the bits 2/5 branches of the second pair are untested) or from a data path (the DMA engine 0x40060000 or the second status
pair +0x402/+0x602, whose enable is never written in this run).  The job's address words being zero and the only pointer being a ROM blob
say the image data does not flow through this descriptor — the unit's input path is still UNKNOWN (M61 #1).

## 2. Item 2 — the digest match flag (EXECUTED `_m60i4`)

The flag is **not** in the item: the serial-field handler `0x10646638` stores the compare result at **+8 of the verifier's result struct**
(`0x1064657a`'s first argument, one struct `0xc04cbf40` reused for the four items; write at `0x10646654`, value 1 = match).  The two
owner-field handlers read it first (`0x10646682`, `0x106466e6`) and skip their hash when it is 0 — the serial check gates the owner checks.
No code outside the verifier read the flag within the run; the external consumer is the caller of `0x1064657a` (the playback/information
screens `0x105729b2`/`0x10573918`/`0x10574914`/`0x1061fdca`, STATIC) through the struct's other fields — M61 #2.

## 3. Item 3 — the dial with the republished-image watch (EXECUTED `_m60d1`, `_m60d6`)

A change-watch on the three switch-image blocks (`0xc0455108` report block, `0xc0424202`/`0xc04044d6` republished images) with camera
time: the scripted byte-10 step appears at `0xc042420c` **exactly at camera 45.0 s** (ff→00), so delivery is not the problem.  But every
MENU exchange under `P3NTAX_SUB_REPLY_MSGS` drives the whole image through 00 and back to ff within ~100 ms (writer `0x106858c4`, the
message handler) — also with a 0xff-filled 0x45 reply payload (`_m60d6`): the model's 0x45 reply (content UNKNOWN) perturbs the very bytes
the dial logic reads.  The close/reopen scripts therefore cannot test the reference law; the clean runs (M57 `_m57d3/d4`, M58 `_m58d1`)
stand: **the step is the counter's distance from the value held when the menu opened**.  What the real 0x45 reply carries is M61 #3.

## 4. Corrections

* M57 §1 / M58 backlog: the 45 "starts" of the image unit were resets (+0x400 bit 14); the job start is +0xf20 bit 14, five per PLAY.
* M59 §2: the dial steps are delivered on time; the perturbation is the MENU exchange's reply, not the edge-report queue.

## 5. Runs

| tag | purpose | knobs |
|---|---|---|
| `_m60i1/i2` | first snapshots (capture range too small: +0x1100 excluded; superseded) | — |
| `_m60i3` | full write log 0x40030000..0x40032000, PLAY at 43 s | `p3ntax_m60.py` defaults (JPEG footage card, `P3NTAX_CARD_DMA=2 P3NTAX_UNIT_POLL=1`), budget 80 M |
| `_m60i4` | result-struct flag watch | as i3 |
| `_m60i5` | completion model | `P3NTAX_IMG_UNIT=1`, budget 90 M |
| `_m60i6/i7` | + +0xf00 reads 0xc000 / + +0x402 bit 15, result-code probe | `P3NTAX_IMG_F00=0xc000`, `P3NTAX_IMG_402=0x8000` |
| `_m60i8` | result-field writer watch + post-start register read log | as i6 |
| `_m60i9` | +0x402 write-1-to-clear variant | `P3NTAX_IMG_402=w1c` |
| `_m60d1` | d2's dial script + the switch-image change watch | `P3NTAX_M60_DIAL=1`, card `virtual_card_clean`, no card models |
| `_m60d6` | the same with a 0xff-filled 0x45 reply | `P3NTAX_SUB_REPLY_MSGS="0x45>0x45:0,0xff,…"` |

All variables literal, `P3NTAX_NO_UI_REQUEST=1 P3NTAX_EDGE_REPORTS=1 P3NTAX_SUB_REPLY_MSGS="0x45>0x45:0"` on the playback runs,
0 tracebacks; waiters file-based with bounded timeouts.
