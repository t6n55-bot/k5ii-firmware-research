# K5II — M54: the second FR image, the e-dial bytes, the Reset path

Scope: items 1–3 of `K5II_M54_RESEARCH_BACKLOG.md`.  OFFLINE ONLY: original firmware images, private emulated memory, no physical
camera write, no flash, no installable modified firmware; observe-only on persistence.  Evidence labels: EXECUTED / STATIC /
RECONSTRUCTED / INFERRED / UNKNOWN.  Modules: `p3ntax_m53.py` (scripted messages, item/ops/save observers) reused; no new module.
Tests: R51a–b in `p3ntax_rtos_tests.py`.

## 1. Result in one paragraph

Item 1: the update file's second region is a complete, bare-metal FR firmware (link base `0x80000`, 512 KB flash image, reset
`0x8b55c`, 256 KB RAM at 0, `main 0xc6afe`, no kernel trap) — the K-5 II carries two FR firmwares plus the FM3 SR image; whether it
is the link partner that answers 0x70 / 0x45 / 0x50 is still UNKNOWN after a first pass (no message table, no CPUCOM strings).
Item 2: the e-dial counters are **switch-image bytes 9 and 10 (key codes 0x2a / 0x2b)** — the record builder copies them raw and
excludes them from edge detection — correcting M51–M53's record-bytes-12–14 reading; posting reports with those bytes changed did
not reach the record in the model (the periodic edge-report image overtakes them), so the counter has to travel in the key script's
own image (M55 #1).  Item 3: the Set-up "Reset" is a RAM operation in the display-manager task (`0x1048965a` → the setter family),
with no store operation, no slot and no flash activity; the store-operations mask stays with the service paths.

## 2. Item 1 — the update file's second region is a complete FR firmware (STATIC)

| step | finding |
|---|---|
| where / link base | file `0xa00000..0xa80000`; header "OIOSMUO … Copyright (C) PENTAX RICOH IMAGING COMPANY, LTD … PENTAX K-5II" (0x100 bytes); code from `+0x100`.  12 322 indirect call targets (`ldi:20/32 … call @r12`) fall into `0x80000..0xf0000`, and with link base **`0x00080000`** (file `0xa00000`) 2 824 of them land on FR prologues — the image is linked at `0x80000..0x100000` (512 KB), i.e. the on-chip flash of a Fujitsu FR single-chip MCU, not the main CPU's `0x10000000` space |
| vectors | the FR default table base `TBR = 0xffc00`: reset vector (`+0x3fc`) = **`0x8b55c`**, every other entry `0xc7cb8` (default handler); two further 256-entry tables at `0xef800` / `0xefc00` (handlers `0xd5386` / `0xd7d2a`) are the runtime tables |
| reset handler `0x8b55c` | stack `0x3fffc` (RAM `0x00000000..0x0003ffff`, 256 KB), `.data` copy ROM `0xfcab4 → 0x3f2a0` (0x468 bytes) and `0xfca54 → 0x3ea54` (0x60), `.bss` from `0x3e000`, then `main = 0xc6afe` |
| kernel | no `int #n` instruction anywhere in its code (the main image enters its uITRON kernel through `INT #0x40`); 135 `stilm/andccr/orccr` sites instead — a bare-metal super-loop firmware: `main` initialises (`0x833dc`, `0x80382`), sets the stack again, checks a mode (`0xb1664` == 4) and loops over `0xc678e … 0xc39ec` and a `0x89e20`/`0xc4930` service sequence (`bra 0xc6b02`) |
| protocol evidence | the immediates `0x45` (19 sites), `0x46` (60), `0x4a` (30), `0x4d` (59), `0x50` (61), `0x58` (252), `0x5b` (39), `0x70` (41) are dense in `0x84000..0x90000`, but the clusters examined (`0x8d2f0`: object flags +0x44..+0x47 with GPIO helpers `0x879be/0x879de/0x87cf6` over an I/O-port descriptor table `0xec5f4`; `0x84d10`: bit masks 0x70/0x8f/0xf0; `0xb0084`: a stack offset −0x12) are **not** message code; no 0x40–0x5e length table (bytes, 16- or 32-bit), no CPUCOM strings, no idle-byte (`0xee`) handling found in a first pass.  Whether this image is the link partner that answers 0x70 / 0x45 / 0x50 and emits the 91-byte 0x46 stays **UNKNOWN**: it needs the full disassembly (the atlas method) — M55 |
| what it means | the K-5 II update file carries two complete FR firmwares (the main image and this 512 KB one) plus the FM3 SR image; the "CPU" component of the updater screens ("DETECTED CPU F/W FILE", `C:\KB536C.BIN`) is most plausibly this FR image (INFERRED) |

## 3. Item 2 — the e-dial bytes (STATIC + EXECUTED)

**Static.**  The builder's first loop (`0x104b7f16..0x104b7fa2`, 11 iterations) turns the 11-byte switch image into record bytes 0–10
and the two edge images (+0x39 pressed, +0x4a released) — **except** for the fields named by four key-table entries it compares
against the byte index: `0x1077c068` = code **0x2a: field 9, mask 0xff**, `0x1077c070` = code **0x2b: field 10, mask 0xff**,
`0x1077c088` = code 0x2e (byte 1 bits 5–7), `0x1077bf58` = code 0x08 (byte 1 bits 4–6).  For those bytes the record copies the raw
value and zeroes the edge bytes: whole-byte counters that are not buttons.  **Switch-image bytes 9 and 10 are the two e-dial
counters (codes 0x2a / 0x2b)**; the M51–M53 reading that the dials sat in record bytes 12–14 (codes 0x32–0x35) was wrong — those are
derived lever fields.  M53's byte-1/byte-2 steps touched the lever bits, never bytes 9/10.

**Executed (`_m54o`).**  Rec menu open; 12 reports 0x46 stepping byte 9 (0xff→0xfe→0xfd→0xfc→back) then byte 10, and 8 switch images 0x41 with byte 9 / 10
stepped (`_m54o`, repeated as `_m54o2` with the record capture fixed to keep the last 300 builder entries).  Deliveries are confirmed
(the link log shows the 0x46 frames with byte 9 = 0xfe / 0xfd), but **no page flip** followed and the record builder's output never
carried a byte 9/10 other than 0xff (41 builder runs over the whole run; the record changed only with the MENU key — byte 0 = 0x7f —
and the all-ones default of bytes 15/16).  So in the model the posted report's bytes 0–10 do not reach the record: the builder
takes its switch image from the store the periodic edge-report model refreshes (the key script's images), and a scripted message is
overtaken before the input task runs (INFERRED).  The clean test is therefore not another message but the **key script's own image
bytes 9/10** — the model's image must carry the counter — which is M55 #1 (a small extension of `P3NTAX_KEY_SCRIPT`).

## 4. Item 3 — the Reset path and the store-operations mask (EXECUTED, `_m54n`, `_m54n2`)

**A detour first (`_m54n`).**  Nine RIGHTs from the Rec menu reach **Set-up 4** ("Pixel Mapping / Dust Alert / Dust Removal / Sensor
Cleaning / Format / Exit"), not Set-up 3 where Reset lives ("File Name / Copyright Information / Auto Power Off / Select Battery /
Reset / Exit" — the page ring is Rec 1–5, Playback, Set-up 1–4, Custom 1–4 and the first RIGHT already leaves Rec 1).  Five DOWNs
and OK opened the **Format** dialog ("All data will be deleted / Format / Cancel / OK", `K5II_M54_format_confirmation_dialog.png`); UP
+ OK confirmed it: the screen went blank and the camera clock jumped to 250 s (the format of the *virtual* card — private emulated
memory, nothing physical).  No store operation and no save ran in that run.

**The Reset path (`_m54n2`: MENU → RIGHT ×8 → DOWN ×5 → OK → UP → OK).**

| step | evidence | finding |
|---|---|---|
| the dialog | EXECUTED | Set-up 3, row 5 "Reset" → OK opens "Reset / Returns to default settings / Reset / Cancel / OK" (`K5II_M54_reset_confirmation_dialog.png`); UP selects Reset, OK confirms; the screen is cleared at 84.56 M and the menu is gone |
| what it does | EXECUTED | in the display-manager task 58 the routine `0x1048965a` writes the master `0xc005a790` through the setter family (`0x10488c74` / `0x10488c7e`): the bytes the earlier menu session had changed (+0x466 ← 0 from 64, +0x469 ← 0 from 4) go back to their defaults and +0x45f ← 1 — a per-value restore in RAM; the input task then refreshes its working copy (`0x1048d0ea`, 25 writes) |
| what it does not do | EXECUTED | the store-operations dispatcher `0x105ec486` is **not** called (no `ops` entry), none of the store slots runs (no factory-default copy `0x104895a2`, no save `0x1048b478`), none of the 72 items is written, nothing is written into the ROM address space: the menu Reset is a RAM operation; the flash copy is updated at the next power-off like any other change (M52 §2.3) |
| the mask bits | STATIC (unchanged) | `0x105ec486`'s bit positions therefore belong to paths other than the user's Reset — the factory/service operations reached from the controller transition `0x105e6226` (its mask comes from `0x105e4c12`: the object's +0x8 word) and the power manager `0x105d1e96`; decoding them needs those paths exercised (service script tokens `USR_DAT_CLEAR`, `CPU_ADJ_DAT_*`) — carried to M55 |

## 5. Runs

| tag | purpose | key knobs |
|---|---|---|
| `_m54n` | MENU → RIGHT ×9 (Set-up 4) → DOWN ×5 (Reset) → OK → UP → OK, with the store-operations hook, the save callers and the item-write watch | `P3NTAX_SUB_REPLY_MSGS="0x45>0x45:0" P3NTAX_AUTO_OFF_OFF=1`, budget 95 M |
| `_m54o` | Rec menu open; 0x46 reports stepping byte 9 then byte 10 (0xff→0xfe→0xfd→0xfc→…), then 0x41 images with byte 9 / 10 stepped | `P3NTAX_SUB46_SCRIPT` 43–65 s, `P3NTAX_SUB_MSG_SCRIPT` 68–82 s, `P3NTAX_M52_BLOCKS=1`, budget 85 M |

All variables literal; 0 tracebacks; suite 112/112 (R51a: the dial-byte test — deliveries confirmed, no flip, record bytes 9/10 unchanged; R51b: the Reset dialog, the RAM restore, no store operation / slot / item write).
