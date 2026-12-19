# K5II — M58 report: the page dial's reference (item 3), the second FR image's byte-exchange sequencer (item 4)

Offline only, original firmware images, private emulated memory.  Evidence labels EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN.
Items 3 and 4 of `K5II_M58_RESEARCH_BACKLOG.md` were worked; **item 5 (the service engine's actions) was left out** of this milestone
(see §3).  Tools: `p3ntax_m58.py` (static table decoder + run reader), tests R55a/R55b, suite **127/127**.

## 0. Result in one paragraph

Four Rec-menu runs with the page dial (switch-image byte 10) stepped before the menu opened, across a menu close and reopen, and after a
reopen do **not** settle the dial's reference: one run supports "the counter value held when the menu opened" (a pre-menu step
0xff→0, then steps to 1 and 2 moved +1 and +2 pages), but the close/reopen runs show the first step after a reopen moving no page and the
later steps counting from that first value, and one reopen run walks a different page set.  A model artefact confounds three of the runs
(the queued 0x45 reply blocks the edge reports until the firmware polls), so the law stays **UNKNOWN** with the data recorded (§1).  The
second FR image's channel-0xb engine is a negotiated-length, full-duplex, 13-data-byte frame exchange driven by two 256-entry handler
tables indexed by the command code sent and the reply code received; the set of codes it transmits contains every one of the main
firmware's 26 sub-CPU message codes (§2, STATIC).  A correction: the trigger-file runs of M55/M56 never read the file's own sector (§4).

## 1. Item 3 — the page dial's reference (EXECUTED, `_m58d1..d4`)

All runs: `P3NTAX_NO_UI_REQUEST=1 P3NTAX_EDGE_REPORTS=1`, MENU (key 0x07) at 39 s, `P3NTAX_DIAL_SCRIPT` on byte 10; d2–d4 add
`P3NTAX_SUB_REPLY_MSGS="0x45>0x45:0"` so that the menu can be closed and reopened (M50).  Times are camera seconds after the
power-on anchor; pages are the first text row of each page flip (`p3ntax_m58.dial_pages`).

| run | script | pages (time → first row) | reading |
|---|---|---|---|
| `_m58d1` | 10=0 at 20 s (before the menu), MENU 39 s, 10=1 at 50 s, 10=2 at 60 s | 39 File Format → 50 Cross Processing (+1) → 60 Movie (+2) | the pre-menu step drew nothing on the status screen; steps 1 and 2 counted from **0** (the value at menu open), not from the power-on 0xff (which would give +2, +3) |
| `_m58d2` | MENU 39, 10=0 at 45, MENU 55 (close), MENU 65 (reopen), 10=1 at 75, 10=2 at 85 | 39 File Format → 56 status → 65 File Format → 75 Cross Processing → 85 Movie | the step at 45 s moved no page (artefact, below); after the reopen the steps to 1 and 2 moved +1 and +2 |
| `_m58d3` | MENU 39, close 55, reopen 65, 10=0 at 75, 10=1 at 85, 10=2 at 95 | 39 File Format → 56 status → 65 File Format → 85 Cross Processing → 95 Movie | the **first step after the reopen moved no page**; the next two moved +1 and +2 from it |
| `_m58d4` | MENU 39, 10=0 at 45, 10=1 at 50, close 60, reopen 70, 10=2 at 80, 10=3 at 90 | 39 File Format → 50 Cross Processing → 61 status → 70 File Format → 80 **D-Range Setting** → 90 **Slideshow** | the two pre-close steps produced one flip (+1) at 50 s; after the reopen the pages are not those of the +1/+2 sequence |

**Model artefact (RECONSTRUCTED, read from the kernel trace of `_m58d2`).**  The kernel stopped at the dial time (camera 45 s) and then
idled to the MENU time (55 s) with no exchange in between: the sub-CPU model's outbox held the queued 0x45 reply, and the edge-report
code posts a changed image only when the outbox is empty.  The dial change therefore reached the firmware together with the MENU
record.  Runs without the reply knob (`_m58d1`, M57 `_m57d3/d4`) do not have this blocking.  Fixing the model (a queued reply must not
block an edge report) and repeating d2–d4 is the first step of the M59 backlog; until then the reference law is UNKNOWN.

## 2. Item 4 — the second FR image's channel-0xb sequencer (STATIC)

Read from the code alone (`disw.disr2`, scratch listings `dis_m58_r2*.txt`); nothing of this image was executed in M58.

| element | address | finding |
|---|---|---|
| first exchange | `0xdfacc` | own frame length = `0xef7f4[code]` when code>>4 == 15, else 13 (`0xdfcec`); sent on channel 0xb (`0x851a8(0xb)` → unit base 0x100; `0x853e6` send, `0x853ec` receive) under the handshake line `0x8a3ec(1/0)` = port 0x4 bit 1; the partner's length comes back (0xff = none); N = min(own, partner) → `0x342c0`; N = 0 aborts |
| byte loop | `0xdfb6c` | for i < N: send `0x34404[i]` (0 beyond the own length), receive into `0x34344[i]` (within the partner length), handshake per byte; then the reply-code handler `0xefc04[0x342ce]`; the command-code handler `0xef804[0x342d4]` prepared the TX bytes first |
| loop variant | `0xdfc4e` | the same without the per-byte handshake (`0xdfcb4`) |
| frame pad | `0xdd814(n)` | zero-fills `0x34404[n..12]`: the data part of a frame is **13 bytes** |
| TX table | `0xef804` | 256 words; 52 real handlers for codes 0x02, 0x40–0x54 (0x55 absent), 0x56–0x5e, 0x72–0x75, 0x77–0x79, 0x7d/0x7e, 0x82–0x87, 0x90–0x92, 0x94/0x95, 0x9f; default `0xd5386` (a bare `ret`) |
| RX table | `0xefc04` | 256 words; 46 real handlers incl. 0x01–0x06, 0x1d–0x21, 0x50, 0x60/0x61, 0x67/0x68, 0x70, 0x72–0x74, 0x76, 0x78–0x7b, 0x7d/0x7e, 0x82–0x87, 0x90–0x95, 0x9a–0x9f, 0xe0; default `0xd7d2a` (`ret`) |
| length table | `0xef7f4..0xef803` | all zero: a code 0xf0–0xff would negotiate length 0 and abort |
| driver | `0xa6860 / 0xa68cc / 0xa69a6` | three entry points that take the command code, run the exchange, copy `0x342ce`/`0x34344[0]` to `0x3f354/5`, then `0xdfdca` (post-exchange checks, flags `0x342cd` = 3 on failure) |
| state | RAM | `0x342c0` N, `0x342c4` partner length, `0x342c8` own length, `0x342cd` abort flag, `0x342ce` reply code, `0x342d4` command code, `0x342d5..d9` sub-codes, `0x34404` TX bytes, `0x34344` RX bytes |

**Comparison with the main firmware's link (STATIC).**  The main firmware's sub-CPU messages are codes 0x40–0x47, 0x4a–0x4f, 0x50,
0x51, 0x53, 0x54, 0x56–0x5e (26 codes, fixed lengths, `K5II_CPUCOM_LINK_INVESTIGATION.md`), its message chunk is `[cmd][seq][13
bytes][sum]`, and 0x55 is unused on both sides.  The second image's TX table contains all 26 (plus 0x48/0x49, which share the 0x46/0x47
handlers, and 0x52), its data part is 13 bytes, and its RX table has handlers for the poll 0x01 and for 0x70.  INFERRED: this image
implements the **other end** of the main CPU's message protocol.  Which chip runs it stays UNKNOWN — the K-5 board atlas names an FM3
(Cortex-M) and an MB95F sub-MCU and M52 decoded a Cortex-M image from the update file; reconciling the three images is backlog item 4.
The command and reply handlers' payload layouts were not decoded in M58 (two were sampled: the 0x46/0x48 TX handler packs bytes
from a state block `0x34100..0x3414a` through a sub-code dispatch `0xf63a4[0x342d5]`; the RX 0x01 handler unpacks 10 bytes into
`0x34560..0x34567` and `0x34aa2`).

## 3. Item 5 — not done

The service engine's actions through the direct handler call were **not exercised** in M58.  Static reading done before stopping:
the token cascade `0x1060f9aa` maps each of the 56 names to one request byte (`stb r0,@(r13,r8)` via `0x1061005a`; OPEN_DEBUG_MENU
= req[35], as M19 found); the executor `0x10610068` tests 44 request bytes by the `ldi:8 #n,r13 / ldub @(r13,r9)` pattern.  Nothing
was run; the item is carried in the M59 backlog unchanged.

## 4. Corrections

* **M55 §4 / M56 §5 ("the trigger file is read")** — wrong.  In `_m55q` and `_m56q2` the card read list is lba 0, 1, 65, 129, 193,
  246, 491, 555; the file `00077680.536` sits in cluster 2 = lba **523** (32 sectors per cluster, data start 523), which is **not read**.
  The 32-sector read at 555 is cluster 3.  The only reader of the script path is the service screen's onOpen, which the normal branch
  never opens.  Test R52b's condition (`any lba > 523`) accepted the 555 read; it now asserts 523 absent and 555 present.
* **M57 §2 "the reference is not refreshed after a step"** — stands for a single open; the close/reopen behaviour is open (§1).
* **M57 §3 "sequencer … command bytes `0x34404[]`"** — the tables are indexed by the command code sent and the reply code received,
  not by a "phase"; the lengths table for codes 0xf0–0xff is zero.

## 5. Runs

| tag | purpose | knobs |
|---|---|---|
| `_m58d1` | pre-menu dial step, then two steps in the menu | `P3NTAX_DIAL_SCRIPT="20000ms:10=0;50000ms:10=1;60000ms:10=2"`, key script MENU 39 s, budget 100 M |
| `_m58d2` | step, close, reopen, two steps | `P3NTAX_SUB_REPLY_MSGS="0x45>0x45:0"`, dial `45000ms:10=0;75000ms:10=1;85000ms:10=2`, MENU 39/55/65 s, budget 125 M |
| `_m58d3` | close, reopen, three steps | dial `75000ms:10=0;85000ms:10=1;95000ms:10=2`, MENU 39/55/65 s, budget 130 M |
| `_m58d4` | two steps, close, reopen, two steps | dial `45000ms:10=0;50000ms:10=1;80000ms:10=2;90000ms:10=3`, MENU 39/60/70 s, budget 130 M |

All variables literal (`env … nohup python3 p3ntax_m57.py`), `P3NTAX_NO_UI_REQUEST=1 P3NTAX_EDGE_REPORTS=1` on every run, 0 tracebacks.
Tests: R55a (the four page sequences as recorded), R55b (the sequencer tables, length table, pad routine, code-set comparison);
R52b corrected.  Suite 127/127.
