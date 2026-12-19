# K5II — M59 report: the hash's purpose (item 2); the dial reruns with the edge-queue model (item 3)

Offline only, original firmware images, private emulated memory; the only files touched are the user's own footage, read-only.
Tools: `p3ntax_m59.py` (request/consumer trace on top of p3ntax_m57 mode 2; optional record-byte watch), `p3ntax_hwmodels.py`
(opt-in `P3NTAX_EDGE_QUEUE=1`).  Tests R56a–c, suite **130/130**.

## 0. Result in one paragraph

**The hash unit's digests are SHA-1 digests that the firmware verifies against a table stored in each image** (EXECUTED + offline
check on the user's own files).  Every still on the footage card (JPG, DNG, PEF) carries, inside its maker data, three records
`[16-bit id][2 zero bytes][20-byte digest]` with ids 2, 1, 0 and the count 3 after them; the id-0 digest is the SHA-1 of the 20-byte
zero-padded serial field, exactly the block M57 saw the firmware program into unit 0x400c0000, and ids 1/2 are the SHA-1 of the two
owner fields.  At playback the verification helper `0x1064673c` hashes each field through the unit, copies the result into a pool
buffer and byte-compares it (`0x106ed846`) with the digest stored in the image, storing a match flag in the item.  M57's reading of the
call chain ("the FS read slot") is corrected.  For the dial: the edge-queue model fix did **not** change any of the four page sequences, so
the M58 "queued reply blocks the edge reports" explanation is withdrawn as the cause and the reference law stays UNKNOWN (§2).

## 1. Item 2 — the hash's purpose (EXECUTED `_m59h2`, STATIC, offline file check)

| element | evidence | finding |
|---|---|---|
| the caller | EXECUTED (stack return addresses at the request entry) | `0x10649268` is called from the helper `0x1064673c(msg, len, expected, mode)`, reached from the per-item dispatcher `0x106465d0` (type table `0x107bbb80`: type 0 `0x10646638` serial field at item+0x150, type 1 `0x1064665e` field via getter `0x1048cc1e`, type 2 `0x106466c2` via `0x1048cc86`, types 3/4 empty) under the loop `0x1064657a` (four items from `0x1062df3c(ctx, i)`); callers of `0x1064657a`: `0x105729b2`, `0x10573918`, `0x10574914`, `0x1061fdca` (playback/information screens, STATIC); `0x106c0f3a`/`0x106c1070` (M57's "fs_read" chain) were hit only by task 4 at boot — M57 misread the stack |
| what is compared | STATIC | `0x1064672a` copies 20 bytes from item+4 (the stored digest) to a stack buffer; `0x1064673c` allocates 20 (mode 0) or 16 (mode 1) bytes from the pool, runs the hash request into it, then `0x106ed846(pool, stored, len)`; result 1 (equal) → `stb` into item+8 |
| the four requests | EXECUTED | task 68: messages at `0xc0066c2c` (20 B serial), `0xc0066c40` (14 B), `0xc0066c61` (15 B, twice); each digest copied to the pool buffer `0xc0312cb0`; the compare body `0x106ed84e` read that buffer 80 times (4 × 20) in task 68; the digests are `<serial-digest>`, `<artist-digest>`, `<copyright-digest>` |
| the files | offline check (hashlib, R56a) | all seven stills hold the three digests at fixed offsets (JPG 54408/54432/54456, DNG 103302/…, PEF 103222/…), ids 2/1/0, count 3; the AVI has the fields but no digests; MD5 never matches |
| the screen | EXECUTED | the playback page "This image cannot be displayed" as in M57 (the image unit's data model is still missing — M60 #1) |

What the match flags drive (an on-screen indicator? a filter in the information pages?) was not followed; the readers of item+8 are the
callers above (M60 #2).

## 2. Item 3 — the dial reruns with the edge-queue model (EXECUTED `_m59d2..d5`)

`SubCpuModel.periodic` gained `P3NTAX_EDGE_QUEUE=1`: a changed switch image is posted even while a reply message is queued.  The four
M58 scripts rerun with it give **exactly the M58 pages** (d2/d5: File Format, File Format, Cross Processing, Movie; d3: the first step after
the reopen silent, then +1, +2; d4: Cross Processing before the close, D-Range Setting and Slideshow after the reopen).  The outbox block
was therefore not the cause of the silent first step.  `_m59d5` added a watch on the input task's report block (`0xc0455108+10`): it saw
one change at boot only — that block is the 0x46 report's copy (M52), not the 0x41 switch image, so the watch was on the wrong bytes.
The law stays **UNKNOWN**; the next step is a watch on the switch-image working copy the input task refreshes per key (M48) and on the
menu's page index, both with camera time (M60 #3).

## 3. Corrections

* M57 §1: the hash request is not issued through the FS read slot `0x106c1070`; it is issued by `0x1064673c` (verification helper).
* M58 §1: "the queued reply blocks the edge reports" explained nothing — withdrawn as the cause of the silent first step.
* M57/M58 "SHA-1 hypothesis": confirmed by the files' stored digests.

## 4. Runs

| tag | purpose | knobs |
|---|---|---|
| `_m59h1` | consumer trace, PLAY at 43 s on the JPEG card | `p3ntax_m59.py` defaults (`P3NTAX_CARD_DMA=2 P3NTAX_UNIT_POLL=1 P3NTAX_CARD_DIR=../../test_footage_jpg`), `P3NTAX_SUB_REPLY_MSGS="0x45>0x45:0"`, budget 80 M — invalid: the destination pointer was the RAM alias and the watch missed it |
| `_m59h2` | the same with the alias converted | as above |
| `_m59d2..d4` | the M58 dial scripts | `P3NTAX_EDGE_QUEUE=1` + the M58 knobs |
| `_m59d5` | d2's script + the record-byte watch | `P3NTAX_M59_DIALWATCH=1` (p3ntax_m59 runner, card `virtual_card_clean`, no card DMA/poll models) |

All variables literal, `P3NTAX_NO_UI_REQUEST=1 P3NTAX_EDGE_REPORTS=1` on every run, 0 tracebacks.  Note on process hygiene: two
host wait loops ran all night because their `pgrep -f` pattern matched the loop's own command line — use a bracketed pattern (`[p]3ntax_m59`).
