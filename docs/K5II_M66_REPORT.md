# K5II — M66: the zoom job's descriptor (item 1), the menu's dial consumer (item 2), the device behind the sub-CPU's channel 3 (item 3), the record's derived bytes 12–16 (item 4)

PENTAX K-5 II v1.04, main image sha256 `c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c`. Offline only.
Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. 2026-11-21. Items 1–4 of `K5II_M66_RESEARCH_BACKLOG.md`.
Investigation notes: `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §53. No new module (a read-watch probe in `p3ntax_m62.py`); tests R64a–b.

## 0. Result in one paragraph

**The zoom descriptor holds nothing beyond sizes, ratios, phases, pitches, addresses and the +0x54 nibble** (the driver's 40 accessors mapped field by field; the Nikon and K10D readings add no field) — the hardware's rendering of the 10240 × 3040 strip has no offline oracle (§1).  **The menu's dial consumer is located (EXECUTED read watch):** 1 ms after a report the serial task copies the byte out of the receive frame, 2 ms after it the input task builds the record and the controller's per-state listener dispatch (`0x105e5796..0x105e5804`, slots +0x28 / +0x30) hands it to the **mode object's key-record handler `0x102aeff8`** (a vtable slot of four display-manager mode classes), 6 ms after it the display manager picks the next mode object and the page is redrawn 150 ms later; the page arithmetic sits in that handler's callees (§2).  **The device behind the sub-CPU's channel 3 is not the FM3:** its image, decoded again, compares none of the 24 command codes and uses one serial channel (MFS 4, the 16-byte CPUCOM frame), so the **MB95F698K** is the inferred switch / dial / mode-dial controller — its firmware is not in the update file (§3).  **The record's bytes 12–16 are derived by the builder, not copied from the report:** bytes 12–13 from a ROM descriptor table over the record history, bytes 14–16 from two state objects queried with ids 0 / 1 / 5 / 0x38 / 0x39 and written through key ids 0x31–0x33; the 4-bit position counter (payload byte 1) is **key id 0x32 = byte 15 & 0xf, the mode dial**, and M64's 0x2f label is withdrawn (§4).

## 1. Item 1 — the zoom job's descriptor, field by field (STATIC; no new oracle)

The transfer-unit driver `0x105259ac` forwards every field of the 0x70-byte descriptor through one accessor each; the complete map
(desc offset → accessor → register, mask) read from the driver and the accessor bodies:

| descriptor | accessor | register | width / note |
|---|---|---|---|
| +0x02 op | `0x106950a6` (+ table `0x1078df90`) | +0x02 | op code \| start 0x4000 |
| +0x04 / +0x06 | `0x106954a2` | +0x20 / +0x24 | source pitch (mask 0x7ff0) / second source pitch |
| +0x08 / +0x0a | `0x106954e0` | +0x22 / +0x26 | destination pitch (0x7ff0) / second |
| +0x0c, +0x10, +0x14, +0x18 | `0x1069555a..0x10695590` | +0x30, +0x34, +0x38, +0x3c | four source addresses (& 0x3ffffff0) |
| +0x1c, +0x20, +0x24, +0x28 | `0x106955a2..0x106955d8` | +0x40, +0x44, +0x48, +0x4c | four destination addresses |
| +0x2c / +0x2e | `0x106953da` / `0x106953f8` | +0x10 / +0x12 | initial phases, 9 bits |
| +0x30 / +0x32 | `0x1069545e` / `0x10695480` | +0x18 / +0x1a | destination width / height, **13 bits** |
| +0x34 / +0x36 | `0x1069541a` / `0x1069543c` | +0x14 / +0x16 | ratios 8.8, 12 bits |
| +0x38..+0x43 | `0x106950d6..0x10695198` | +0x04 | per-channel mode fields |
| +0x44, +0x48, +0x4c, +0x50 | `0x10695b1e..0x10695b42` (table `0x107c2640`) | — | 32-bit parameter words |
| +0x54 / +0x56 | `0x1069551e` / `0x1069553c` | +0x2c / +0x2e | **address low nibbles, 4 bits** (M65) |
| +0x58..+0x60 | `0x106956cc` / `0x106955ea` / `0x10695a60` / `0x10695a90` (0x3f) / `0x10695ac4` | +0x50..+0x56, +0x70, +0x74, +0x78 | coefficient / window block |
| +0x62..+0x68 | `0x106952e0` | +0x06 | four 3-bit fields (bits 9 / 6 / 3 / 0) |
| +0x6c | `0x10695798` | +0x50.. | coefficient table select |

In the zoom descriptors (`_m65z2/z3`) every field other than the sizes, ratios, phases, pitches, addresses and the +0x54 nibble is
zero or the template constant — the descriptor carries **nothing** that would turn the 10240 × 3040 luma strip into a 3:2 picture.
The outside readings add no field either: the Nikon Hacker model implements op 0x410 as a plain copy, and the K10D C tree holds only
the converters' objects and interrupt helpers (`rescon0/1_irq_post`: status read, clear, enable, event 0x80000011) — no register-level
driver.  So the question "what does the unit draw for +0x18 = 2048 (the 13-bit image of 10240), ratios 0x7b / 0x111, +0x2c = 4" has
**no offline oracle**: it needs the camera or a datasheet of this Milbeaut generation's resolution converter.  Facts restated: the
firmware chooses the 16× canvas for 120 % and 8× for 170 % (so it does not avoid widths above 8191 itself), the chroma widths 5120 fit
the register, only the luma width is truncated; the rendering stays UNKNOWN and the M62 model is left as it is.

## 2. Item 2 — the menu's dial consumer (EXECUTED read watch, `_m66c1`)

* **The run** (`_m66c3`; `_m66c1/c2` logged nothing because the watch windows were in script time while the kernel clock carries the
  2 367 ms anchor, and because later set-up stages replace the memory read function — both fixed): dial bytes 10 = 0xf9 (−7) at 50 s,
  10 = 0x73 (+115 ≡ +3 mod 14) at 60 s, 9 = 0x8b (−117) at 70 s, 9 = 0x75 (+117) at 80 s.  Pages: Rec 1 → Set-up 2 (−7) → Custom 1 (+3,
  so the byte is taken modulo the ring) → Set-up 1 (group −1) → Custom 1 (group +1), flips 150–180 ms after each report — the law of M65
  with large magnitudes and the wrap confirmed.  The watch logged 2 960 reads carrying the scripted values (values 0x73 / 0x75 also sit
  in code pointers and are excluded below).
* **The chain of readers of the dial byte, in order (EXECUTED, first window, byte 10 = 0xf9):**
  1. 1 ms after the report, **task 10** (the CPUCOM serial task) reads it from the receive frame buffer `0xc042420c` (`0x104911d8`,
     `0x10491214`, `0x10491314`), copies it through `0xc04242b6/b7` and `0xc0424482` (`0x1066996c`, `0x10669a76`, `0x1049f09a`, `0x10490778`);
  2. 2 ms: **task 48** (the input task): the message layer `0x1049461c` (`0xc0413dae`), the builder's block `0xc045505a` (`0x104963a8`) and
     its stack temporaries (`0x104b7f32`, `0x104b7f8a`), the KeyEvent copy of the record `0xc0454f92` = record byte 10 (`0x104b74ee` /
     `0x104b74f8`), then the **controller's handler `0x105e562e`** on the record copy at `0xc0455004` (+10 = `0xc045500e`): `0x105e562e`,
     `0x105e5a94` (the copy helper `0x105e5a64`), the lever test `0x105e7536` (M64), KeyEvent slot 5 `0x104b7452`, and the **listener
     dispatch `0x105e5796..0x105e5804`**: the two listener objects returned by `0x105e4b84(this+0xb8)` / `0x105e4bb8(this+0xb8)` are asked
     through their vtable slot +0x28 ("accepts?") and, when they answer non-zero, slot +0x30 ("handle") with the record — the per-state
     listeners of M41/M42, no key table;
  3. still 2 ms, task 48: **`0x102aeff8` is entered with the record** (the watch catches the word `0xc045500c` = 0xfffff9fb at its entry):
     it is **slot 13 of the display-manager mode-class vtables `0x10719a10` / `0x1071a380` and slot 7 of `0x10719d78` / `0x1071a6d8`** (the
     mode-class table region of M35), a 0x470-byte key-record handler that first copies key states 0, 1, 5, 0x18 / 0x25 into this+0x380..
     and then walks a long chain of virtual calls on the mode object; the KeyEvent copy constructor `0x1059650e` (four 17-byte images) runs
     inside it (`0x1059651c`);
  4. 6 ms: **task 58** (the display manager) resolves the next mode object in its table (`0x102b2ddc`: this+0xa0.., 168 entries) and the
     UI stack rebuilds the page (`0x101fb9ba..`, `0x10222xxx`, `0x1048xxxx`); 21–164 ms: tasks 5 / 58 / 2 redraw and flip.
* So the menu's dial consumer is the **mode object's key-record handler `0x102aeff8`** (reached through the controller's per-state
  listener dispatch), not the KeyEvent query slots, and the page-index arithmetic (index + signed byte modulo 14, the group step by
  sign) lives in that handler's callees, which were not followed in this pass (its virtual-call chain needs a target probe — M67 #1).
  The task-2 readers of M65 (`0x1059670a(this, id)`: ids 0x2a–0x36 through the jump table `0x10794e04`, case 0x2a returning "turned
  forward" = sign(value) > 0 and the next case "turned backward" = value < 0 from slot 6) are the status screen's dial-direction queries.

## 3. Item 3 — the device behind the sub-CPU's channel 3 (STATIC on KB536C and on the FM3 image)

### 3.1 The command set KB536C sends (STATIC, every call site of the transfer primitives)

| command | answer → | bytes | sent from | note |
|---|---|---|---|---|
| 0x31 | 0x34100 | 8 | `0x9e572` (state entry), `0x9f73a` | short state block |
| 0x32 | 0x34108 | 8 | `0x9f858` (`0x9f846`) | switch bytes 1–7 of the report |
| 0x33 | 0x34100 | 16 | `0x9f838` (`0x9f826`, poll loop) | long state block |
| 0x38 | 0x34114 | 1 | `0x9f174` | — |
| 0x39 | 0x34115 | 4 | `0x9e4f2`, `0x9f1c8`, `0xb6840` | byte 3 (0x34118) → report byte 8 |
| 0x3a | 0x3411b | 4 | `0x9e51c`, `0x9f1d6` | byte 3 (0x3411e) → **report byte 9 = dial A** |
| 0x3b | 0x3411f | 1 | `0x9e538`, `0x9e580`, `0x9f1e4` | — |
| 0x60 / 0x61 | 0x3412c | 1 | `0x9e2fe`, `0xae9d8`, `0xb1b7c`, `0xb75b2`, `0xc6dc4` / `0x80416`, `0x9e250`, `0x9f1fa` | — |
| 0x63 | 0x34128 | 1 | `0x9f140` | the flag byte whose bit 8 gates the 0x38–0x3b class |
| 0x64 | 0x34119 | 2 | `0x9e4d6`, `0x9f1ba` | — |
| 0x65 | 0x34137 | 4 | `0x9f14e` | — |
| 0x6a, 0x6d | (register) | 1 | `0xb6816`, `0xc2f78`; `0x9f15a` | — |
| 0x70, 0x71, 0x72, 0x73, 0x78 | 0x3412d, 0x3412d, 0x34128, 0x3412a, — | — | `0xa0554` variant (`0x9e2b4`, `0xa0024`, `0xaa56c`, `0xaaaee`; `0x80422`, `0x9e222`; `0x9f0da`; `0x9f0e6`; `0xb6820`, `0xc2f84`) | the 0x70 class is sent through a second primitive |
| 0x91, 0x93 | —, 0x3413c | 1 | `0x9f772`, `0x9f79e`; `0xc2f42`, `0xc3004`, `0xc3044` (`0x9f974`) | the 0x90–0x9b class |
| 0xc5, 0xc7 | — | 0 | `0xc2e1a`, `0xc2b9c` (`0x9f87e`, command only) | the 0xc0 / 0xc5–0xce class |
| 0xef | — | 1 | `0x83c70`, `0x83c8a` | reset / identify? |
| bulk 0xff exchange | 0x34113 (13), 0x34140 (14), 0x34100 (32) | — | `0x9ed08`, `0x9ed34`, `0x9ed1e` after `0x9f4b0(0x1b76)` | byte 4 of the 14-byte block (0x34144) = **report byte 10 = dial B** |

The gates: the link flag `0x34127` bit 2; the classes 0x38–0x3b, 0x65–0x6c, 0x90–0x9b (and 0xc0, 0xc5–0xce in `0x9f87e`) additionally
need `0x34128` bit 8 (the 0x63 answer) or `0x34114` bit 4 (the 0x38 answer) — the device announces capabilities first.  The
status halfword `0x3451e` (report payload bytes 3–4 of the status variant) is written by `0xa708c`, `0xdd340`, `0xde21a`, `0xe334c`,
`0xeba44` — a 16-bit quantity of the sub-CPU's own (not followed).

### 3.2 Which chip answers (STATIC on the FM3 image; the MB95F has no image)

* The FM3 image KB536S (the update file's last 256 KiB, decoded again with the container's block cipher, IV at +0x3ff80: vector table
  SP 0x200037b8, reset 0x231 — M52's result reproduced) was searched for the command set: Thumb `cmp` immediates of the 24 codes occur
  0–5 times each (0x64 = 100 forty-three times, a plain constant), the single `subs #0x31` lies in a data region, no `0x200`-byte page
  compares four or more of the codes, and the byte-table candidates are text ("GPS DATA FULL", "TimeUp SIN").  Its literal pool
  references **one** serial channel, MFS channel 4 (`0x40038408`, the 16-byte CSIO frame engine of M52); the only other MFS literal
  (`0x4003831d`, channel 3) has no code user.  So the FM3 does **not** parse the channel-3 commands (bounded negative: immediate
  compares and byte tables in the 0x17000 code bytes; a dispatcher through an address table would escape it).
* That leaves the **MB95F698K** (F2MC-8FX, 48-pin QFP on the sensor-facing side, PCB atlas) as the device behind KB536C's UART-style
  channel 3 — the classic place for a switch matrix, the two e-dial encoders and the mode-dial position: **INFERRED**.  Its firmware is
  not in the update file, so the physical switch → report-byte map cannot be read offline: UNKNOWN stays, now with the chip named.
* Consistent with M53's "two link partners": the FM3 speaks the 16-byte CPUCOM frame on MFS channel 4 (the main CPU's codes 0x41 0x4e
  0x53 0x59 0x5b and 0x70 in its immediates), KB536C relays; the MB95F speaks the 1-byte-command / n-byte-answer protocol on KB536C's
  channel 3.

## 4. Item 4 — the record's bytes 12–16 are derived, not payload (STATIC + M51/M52)

* The input task's builder copies the accepted 0x46 payload into its block `0xc0455108` (writer `0x104b7ea6`, M52) and builds the
  17-byte record `0xc0454f88`: **bytes 0–11 = payload bytes 0–11**; bytes 12–16 come from the builder's second half:
  * bytes 12–13: the loop `0x104b7fb4..0x104b8044` over the ROM descriptor table `0x1077c068` (entries (byte, mask): (9, 0xff), (10,
    0xff), (0, 0xff), (1, 0x1f), (1, 0xe0), …) and the record history (`+0x228`, `+0x232`), constant 0x0f / 0x08 in every run (M51, M53);
  * bytes 14–16: the loop `0x104b8196..0x104b825c` asks two state objects (record base + 0x10c and + 0x144, stride 0x1c / 0x60) through
    virtual queries with ids 0, 1, 5, 0x38, 0x39, stores the answers in stack slots, then writes them through the key table entries of
    ids 0x31, 0x32, 0x33 (`0x104b7280(0x31..)` → bytes 14, 15, 16) together with a changed flag (the XOR of the two objects' answers);
    M51 measured byte 15 = clamp(payload byte 1, 0, 15), byte 16 = a 0xff test.
* The key table for the derived bytes (STATIC, `0x10781084`): id 0x2c / 0x2d / 0x2e = byte 11 bits 0 / 1 / 2, **0x2f = byte 12 & 0x0f**,
  0x30 = byte 13, 0x31 = byte 14, **0x32 = byte 15 & 0x0f**, 0x33 / 0x34 / 0x35 = byte 16 bits 0 / 1 / 2.
* So the open point of M65 dissolves: image byte 12 is **not** chunk-0 payload 12 (the constant 0), it is the derived nibble 0x0f; and the
  4-bit position counter of payload byte 1 (sub-CPU `0x34108` = byte 0 of the 0x32 answer) reaches the keys as **byte 15 & 0x0f = id
  0x32** — the mode-dial position is id 0x32, not 0x2f (M64's label for 0x2f is withdrawn; what 0x2f's nibble encodes is UNKNOWN,
  constant 0x0f with the model's reports).

## 5. What this does not prove

The zoom job's rendering (item 1) is not advanced — there is no offline oracle.  The page-index arithmetic is located to the handler 0x102aeff8's callees but not read; the listener objects' classes are not named.  The MB95F identification is inference from
elimination and the PCB; its command protocol is read from one side only.  The derived-byte loops are read structurally, not traced
value by value (M51's measurements stand for the values).

## 6. Host steps, tests and files

* `p3ntax_m62.py`: `P3NTAX_M66_WATCH` — a read watch (host observation only, no state changed) logging every memory read whose value
  carries one of the scripted dial bytes inside 600 ms after each scripted dial time (`rdwatch_log`, `rdwatch_cfg`).
* Runs: `_m66c1`, `_m66c2` (the watch saw nothing: script-time windows against the anchored kernel clock; the read function replaced by later set-up stages), `_m66c3` (fixed: Rec menu, dial script 10=0xf9 @50 s, 10=0x73 @60 s, 9=0x8b @70 s, 9=0x75 @80 s, edge reports, budget 130 M; 2 960 logged reads), `_m66dbg/dbg2` (short debug runs of the watch).
* Tests R64a (STATIC: the driver's complete field map, the key table 0x2c–0x35, the builder's three loops and the ids 0x31–0x33 writes,
  the FM3 decode's vector table and its single MFS literal, the KB536C command table) and R64b (`_m66c3`: the law with −7 / +3 (wrap) / −117 / +117, readers of the dial byte inside 300 ms of each report).  Suite 153/153.
* Scratch: `fm3_kb536s_decoded.bin`, `m66_subcmds.txt`, `dis_m66_builder.txt`.  Next: `K5II_M67_RESEARCH_BACKLOG.md`.
