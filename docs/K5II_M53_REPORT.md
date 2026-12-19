# K5II — M53: the e-dial search (negative, bounded), the sub-CPU image's dispatch tables, and the settings items at power-off

> **Caveat (M54, 2026-11-17):** the record dumps quoted in §2 ("`fb 0f 08 00 …` throughout") come from a capture capped at the first 60 builder entries, which ends around 44 M — before most scripted reports; the page-flip evidence (no tab change) is uncapped and stands.  M54 re-ran the dial test with the last 300 records kept, and found the e-dial counters are switch-image bytes 9/10 (codes 0x2a/0x2b), not record bytes 12–14.  See `K5II_M54_REPORT.md`.


Scope: items 1–3 of `K5II_M53_RESEARCH_BACKLOG.md`.  OFFLINE ONLY: original firmware images, private emulated memory, no physical
camera write, no flash, no installable modified firmware; observe-only on persistence.  Evidence labels: EXECUTED / STATIC /
RECONSTRUCTED / INFERRED / UNKNOWN.  Module: `interfaces-branch/tools/p3ntax_m53.py` (on top of `p3ntax_m52.py`; observers plus a
generic scripted sub-CPU message, `P3NTAX_SUB_MSG_SCRIPT`).  Tests: R50a–b in `p3ntax_rtos_tests.py`.

## 1. Result in one paragraph

Item 1 ends negative but bounded: with the Rec menu open, no change of any field of the 0x46 report and none of the sub-CPU's other
messages moves the menu tab, and the record's dial nibbles (`0f 08 00`) never change — the e-dial input is not reachable through the
reports our model can post (§2).  Item 2: the decoded FM3 image's protocol is two small tables — 7 outgoing messages (0x41, 0x4e, 0x53,
0x59, 0x5b, 0x06, 0x7d) and 23 incoming commands (0x01–0x05, 0x10, 0x1f, 0x60/0x61, 0x73, 0x7d, 0x7f, 0x80, 0x87, 0x9x …) — which
covers the main CPU's power-on commands and the 0x73/0x7d round trips but **not** the power cut 0x70, the 0x45/0x50 round trips or
the 91/77-byte switch reports: the K-5 II has a second link partner (the update file's second FR region or the MB95F), and the 0x45 /
0x50 / 0x70 contents stay UNKNOWN (§3).  Item 3: at power-off the controller calls the master save directly (not through the
store-operations dispatcher), and none of the 72 settings items is ever written in normal use — they are adjustment and service
data, not user settings (§4).

## 2. Item 1 — the e-dial events (EXECUTED, negative so far)

The ROM key table `0x1077bf18` (8-byte entries: field word, byte mask, shift) defines codes beyond the sub-CPU switches: codes
0x2d–0x31 are bit fields of record byte 12 (bits 0–4 = a 5-bit position, bits 5/6/7), 0x32/0x33 the low/high nibble of record byte
13, 0x34/0x35 the nibbles of byte 14, 0x36–0x3a byte 15 (whole, bits 0–2, bit 0/1/2), 0x3b–0x3f byte 16 — the "dial and lever" codes
(STATIC).  The record builder's second half (`0x104b7f40..0x104b8300`) fills bytes 12–16; its five-slot loop at `0x104b7fb4` and
the function `0x104b863e` work on the **pad pins** (hal reads of +0x8c..+0x9c, edge flags +0x22d/+0x232 over the three-record history
at +0x39/+0x4a/+0x5b of the input object), not on dials (STATIC, corrects the M52 reading of that loop).

| run | stimulus (Date editor or Rec menu open) | screen | record bytes 11–16 |
|---|---|---|---|
| `_m52i`, `_m52j` (M52) | 0x46 fields 17–24 pulsed; bytes 1/2 stepped | no redraw | — |
| `_m53k` | Rec menu open; 0x46 byte 1 stepped 0→3→0, byte 2 stepped, high nibbles | **no tab change, no flip** | `fb 0f 08 00 00 00` throughout; byte 15 follows payload byte 1 **>> 4** (0xff → 0x0f in `_m52h`; 1–3 → 0): M51's "clamp" was the high nibble |
| `_m53k2` | Rec menu open; 0x46 fields 17–21 stepped 1→2→3→0 one at a time | **no tab change, no flip** (20 reports delivered 45–83 s) | `fb 0f 08 00 0f 01` throughout (bytes 12–14 constant whatever fields 17–21 hold; 15/16 from the all-ones default of bytes 1–16) |
| `_m53m` | Rec menu open; the other sub-CPU messages posted: 0x53 (3 B), 0x59 (6 B), 0x5b (8 B), 0x4a–0x4d (77 B, byte i = i), 0x4e (12 B) | **no tab change, no flip** (13 messages delivered 45–69 s, each answered by the periodic 0x41 in between) | `fb 0f 08 00 00 00` unchanged |

**Conclusion (bounded negative).**  With the Rec menu open — where the real camera's rear e-dial switches tabs — no scripted change of
any 0x46 field (bytes 1, 2, 17–24, the high nibbles) and none of the sub-CPU's other messages (0x53, 0x59, 0x5b, 0x4a–0x4d,
0x4e) produces a tab change, and record bytes 12–14 stay `0f 08 00` whatever the reports hold.  The dial nibbles (codes 0x32–0x35)
therefore come from an input our model does not provide: the builder's second half reads them through ROM tables (`0x1077c068/70/88`,
`0x1077bf58`) indexed by block bytes that none of the sweeps reached in a value-changing way — the remaining candidates are the
switch-image bytes 8–12 used as table indexes, and the other link partner (§3).  Carried to M54 #1 with that exact test.

## 3. Item 2 — the sub-CPU image's protocol (STATIC, from the M52 decode)

| finding | detail |
|---|---|
| message sender | `0xae2(msg)`: looks the byte up in the **outgoing table** `0x14b94` ({byte, builder} × 7, −1-terminated), calls the builder on the 16-byte frame buffer `0x1fffd1e4`, clears the receive half (+0x10), runs the handshake (`0x1cfe`, `0xe858` = link-up checks, debug "MSHS" strings), transfers 16 bytes on MFS channel 4 (`0x9e2`), then dispatches the byte **received** in the same full-duplex transfer (`0x1fffd1f4`) through the **incoming table** `0x14bd4` ({byte, handler} × 23); `0xbec` is the byte-sum over bytes 0–14 stored at byte 15 |
| outgoing messages | `0x41 → 0xc19` (byte 2 = a state nibble << 4, rest zero), `0x4e → 0xc55` (6 getter bytes + a nibble + 3 more: sensor/status), `0x53 → 0xd21` (all-zero payload: a bare event), `0x59 → 0xd49` (flag-register bits), `0x5b → 0xf0b` (state bits 0–2, 0x40), `0x06 → 0xfdd`, `0x7d → 0x1949` (zero payload); the power-up burst `0xbce` sends 0x41, 0x53, 0x59, 0x5b |
| incoming commands | `01 02 03 04 10 05 4e 7f 80 60 61 73 7d 87 94 95 1f 9a 9c 99 06 5b 59` → handlers `0x10a1 0x10bd 0x11d5 0x1319 0x132f …`; 0x01 latches frame byte 2 bit 0 into a flag (bit 0x10: "main alive / power hold"); 0x02 unpacks bits of bytes 2–3 into mode flags; 0x10 stores bytes 2, 4, 6&0xf, 7–8 (a configuration command); 0x73 branches on bytes 2/3 (0/0 and 0/1 → two actions, then echoes the frame with its sum: reply class 2 in the main's descriptor table); 0x7d → clears a flag, runs `0x86d4`/`0xaa0c`, **sends message 0x7d** (the main's descriptor: 0x7d, reply class 2) |
| the mismatch | the main CPU's descriptor commands `0x70 0x71 0x74–0x7b 0x7e 0x45 0x50` and its 0x40–0x5e message lengths (0x46 = 91, 0x4a = 77, 0x4f = 166 …) have **no counterpart** in this image: no handler for 0x70 (the power cut the main sends every 8 ms at power-off, observed on the wire in `_m52e2`: frames `70 00 …`), no 91-byte builder, no length table (searched as bytes, 16- and 32-bit).  The wire frames the main sends at power-on (`04 00 01 04 15 0c 06 …`, `01 00 …`) **are** in the table (0x04, 0x01) |
| reading (INFERRED) | the K-5 II has more than one link partner: this FM3-class image ("KB536-CPU": SR / hall / gyro / accelerometer / dust removal / EEPROM parameters, handshake "MSHS") answers the 0x01–0x10 and 0x73/0x7d family; the switch, dial and power commands (0x70, 0x45/0x50, 0x46/0x4a reports) belong to another controller whose firmware is not the FM3 image.  Candidates: the update file's second region `0xa00000..0xa80000` ("OIOSMUO … PENTAX K-5II" header, 0x7f900 bytes of FR code linked near `0x00080000`; it contains neither CPUCOM strings nor the length table — a second FR core's image, like the KP's CpuCore) or the PCB atlas's MB95F 8-bit MCU (firmware not in the file).  UNKNOWN until the second region is disassembled |
| still UNKNOWN | the contents of messages 0x45 / 0x50 / 0x58 and the 0x70 reply — they are not produced by this image |

## 4. Item 3 — the settings items at power-off (EXECUTED, `_m53l`)

| step | evidence | finding |
|---|---|---|
| who saves the master at power-off | EXECUTED (`_m53l`, 71.53 M, controller task 59) | the controller helper `0x105eb830` (after `0x1062dafa`, `0x1048efd8`, `0x10658702`, `0x1048d3ac`) calls `0x1048fb18` (prepare) then `0x1048b478` (save master) **directly**; call stack `0x105e609c ← 0x105e584c ← 0x105e510e` — the power-off transition of the controller object (`0x105e6002`; the branch taken when its state code is 2, 3 or 4).  The store-operations dispatcher `0x105ec486` (M52 §2.2) was **not** entered in this run: it serves the other operations (factory reset, re-read, item saves) |
| the 72 items | EXECUTED (`_m53l`: write watch over all 72 RAM blocks, 1 M → end) | **zero writes** during the whole run — menu navigation, a settings change (AF.S setting), the power-off save.  The items are not user settings: they are loaded once at boot (M52) and written only by the service paths that reach `0x1048c82c` / `0x1048bd6e` (dev menu, script executor — M52 §2.2); with the service token list (`CPU_ADJ_DAT_WRITE`, `DSP_ADJ_DAT_WRITE`, `USR_DAT_CLEAR`, `LENSROM_STORE` …) and the KP report's `.ADJ` calibration backups as analogues they are the **adjustment / calibration and service data** (INFERRED).  Their RAM blocks have no readers outside the store classes except `0xc0100000` (0x6000, read by `0x1052f48a`), `0xc0106980` (`0x106ac408`) and the 64 KB block `0xc01669c0` (its own store code) |
| what the user's settings are | EXECUTED + STATIC | the master block `0xc005a790` (0x1994 bytes → flash `0x10004000`) plus the two small stores (`0x10002000`: 0x90 bytes, `0x10003000`: 0x7f4 bytes) saved together at power-off (M52 §2.3) |
| the mask bits of `0x105ec486` | STATIC (unchanged) | the decoding of the bit positions stays open — no run exercised the dispatcher |

## 5. Runs

| tag | purpose | key knobs |
|---|---|---|
| `_m53k` | Rec menu + 0x46 byte 1 / byte 2 steps | `P3NTAX_KEY_SCRIPT="39000ms:0x07;39100ms:idle;80000ms:idle"`, `P3NTAX_SUB46_SCRIPT` 43–73 s, `P3NTAX_M52_BLOCKS=1`, budget 70 M |
| `_m53k2` | Rec menu + 0x46 fields 17–21 steps | as above, 43–81 s, budget 75 M |
| `_m53m` | Rec menu + messages 0x53/0x59/0x5b/0x4a–0x4d/0x4e | `P3NTAX_SUB_MSG_SCRIPT` 43–67 s, budget 70 M |
| `_m53l` | the M51 power-off scenario with the item-write watch, the store-operation mask and the save callers | `P3NTAX_SUB_REPLY_FRAMES="0x70>1" P3NTAX_SUB_REPLY_MSGS="0x45>0x45:0"`, M51 key script, budget 90 M |

All variables literal; 0 tracebacks; suite 110/110 (R50a: the power-off save caller chain and the untouched items; R50b: the three menu runs deliver 16 + 20 + 13 reports with no page flip and constant dial bytes).
