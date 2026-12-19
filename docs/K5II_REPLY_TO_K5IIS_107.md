# Reply to the K-5 IIs 1.07 hand-off — verified on the K-5 II 1.04 image (2026-11-22)

Answers to a K-5 IIs 1.07 hand-off from another researcher (not published here) (your §5 requests, in your order), everything checked against our
decoded 1.04 image (SHA-256 `c551371f…899c`) and, where marked EXECUTED, run in our emulator (`p3ntax_m62.py`, runs
`_hb0`, `_hb1`, `_dc0`, `_dc3`; tests R68a–c in `p3ntax_rtos_tests.py`, suite 165/165). Labels as before. Nothing was
flashed or written to a camera.

## 0. Your §6 hashes on our image (STATIC)

| region (your 1.07 runtime → our 1.04) | length | result |
|---|---|---|
| boot block + kernel `0x100f0000` | 0x10000 | **DIFFERS** (the kernel configuration inside the 64 KB) |
| reset entry `0x100f04ae` | 0xa6 | EQUAL |
| recovery RAM flasher `0x100f0554` | 0x750 | EQUAL |
| recovery loader `0x100f0ca4` | 0x412 | EQUAL |
| marker offset table `0x100f23f0` | 0x14 | EQUAL (`fc 7fff8 3ffffc 400004 4ffffc` = halfword offsets of 0x1f8 … 0x9ffff8) |
| palette records `0x107c09dc` → ours `0x107c0004` | 0x600 | EQUAL |
| theme records `0x107c0fdc` → ours `0x107c0604` | 0x2ac | EQUAL |
| all colour records incl. extras → ours `0x107c0004..+0x8f4` | 0x8f4 | EQUAL |

Header words at file 0x10 / 0x14 on 1.04: `0x00000218` / `0x00012f70` (yours `0x21d` / `0x12f71`). All five marker
pairs `0218 0218 a55a5aa5` are present at 0x1f8, 0xffff0, 0x7ffff8, 0x800008, 0x9ffff8 of our decoded image.
Your data shift ≈ +0x898 holds for the recovery step table (yours `0x10794b68`, ours `0x107942d0`) and the path format
(yours implied, ours `0x10794330` `%s:\KB%03d`).

## 1. §2.4 request 1 — the boot with `0x5a8` bit 0 = 0 and the port-write diff (EXECUTED)

Your reading of the loader is confirmed on 1.04: `0x100f0ca4` calls `0x100f0d3c` (returns 1 when `0x5a3` bit 6 = 0) and
`0x100f0d50` (30 reload-timer underflows, then 1 when `0x5a8` bit 0 = 1) and enters the branch only when both hold.
Our reset model had answered `0x5a8` bit 0 = 1 since M23, so every earlier emulated boot ran the branch and left it
because the raw-sector read failed (the card lives at the media-service level in our model).

| run | reset models | loader `0x100f0ca4` | boot | sub-CPU link | page flips (mono ms, display on) |
|---|---|---|---|---|---|
| `_hb0` | default (`0x5a8`.0 = 1) | 10 835 instructions: branch entered, port inits, card probe, read fails, normal boot | 60 tasks, 220 services | 1 534 frames, power-up reports delivered | identical to `_hb1` |
| `_hb1` | `P3NTAX_RESET_MODELS_OFF=gpio5a8` (`0x5a8`.0 = 0) | **439 instructions: branch skipped** | 60 tasks, 220 services | 1 534 frames, identical exchanges | identical to `_hb0` (shooting screen at 39 355 102 insns) |

The boot and the CPUCOM bring-up succeed without the branch. The port-write diff over the whole run (every byte /
halfword store below 0x1000, logged per address): **no address differs between the runs except the ones only the branch
writes**, and those are exactly its own: the six port inits `0x100f0120..0x100f0280` (`0x5a0..0x5b3`, `0x5c0..0x5d3`,
`0x5e2..0x5f0`, `0x540..0x54e`, `0x40/0x41`, `0xb0/0xb1`), the reload timers `0x48/0x4e` and `0x58/0x5e`, the card
driver's `0x54b` and `0x5b0`. Nothing in the main application depends on them in the model (the application's own port
set-up `0x10481dbe`.. is parked by our pipeline — "park_devinit" — so in both runs the ports stay at reset values).

Consequences for your points 1–4: (1) true, and now known to be harmless for the model; (2) **not the explanation** of
M27's `Handshake NG`: our `PIN_BITS` raise of `0x5a3` bit 6 was gated on the application's pin reader `0x1067d1d0`, the
loader's own test was never touched, so the link failure came from the application reading key 0x2e (pin id 0x2a) as
pressed, not from a skipped branch; (3) done, above; (4) agreed, and on a real body the branch's port inits are redone by
the application's board init, which the model parks.

Our corrections written from this: `K5II_M23_REPORT.md` (the "kernel driver init" is the recovery loader; the I/O
blocks `0x4e/0x5e/0x6e` are reload timers TMRLR `0x48+0x10k` / TMCSR `0x4e+0x10k`, `0x813` = TRG|CNTE|RELD|CSL, bit 2 =
underflow; `0x100f0e94(n)` = n underflows), `K5II_UNKNOWN_SUBSYSTEMS.md` (RTC / timers row), `K5II_STORAGE_AND_SCRIPT.md`
row 52 (below).

## 2. §2.7 request 2 — the sub-CPU side of `0x5a8` bit 0, and pin id 0x2a (bounded, UNKNOWN)

- **Reference scan on 1.04 (STATIC)** agrees with yours: `0x100f0ca4` ← `0x100f04d0` / `0x100f053c` only;
  `0x100f04de` ← `0x100f0cb6` only; `0x100f0f3c` ← `0x100f0cd2` / `0x100f0cec`; `0x100f0f18` ← `0x100f0f44` only
  (a `call:d`); `0x100f0e94` ← six delayed calls inside the loader; `0x100f0fec` ← `0x100f0f4c` / `0x100f0f64`.
- **`CRE_RECOVERY_FW` on 1.04 (STATIC):** the object is built by `0x1058f8ca` (registry push `0x106f0b6a`, the
  `0x1058f8b8/0x1058f924` of our row 52 are its constructor / registration, not flash helpers); the step engine
  `0x1058f928..` uses table `0x107942d0`, builds `C:\KB536` from `0x10794330`, and writes through block device **0xb0**
  (`ldi:8 #0xb0,r10` at `0x1058f9c4`). 0xb0 is the media-service id under which our virtual SD card is registered (M39),
  so device 0xb0 = the card: the command writes a raw recovery card, not camera flash. Our row 52 is corrected.
- **The sub-CPU (KB536C) side:** we did not find the pair of `0x5a8` bit 0. The sub-CPU's reset path (`0x8b55c` → init
  `0x8b634`: `0xb7932`, `0xb7980`, `0xc887c`, `0xbc088`) manipulates its own RAM state at `0x34xxx` and its port writes
  sit in deeper driver routines we have not mapped; without a schematic the pairing main `0x5a8`.0 ↔ sub-CPU pin is
  UNKNOWN, and so is any power-on condition behind it. Our only lead: the loader writes `0x5a7` (= the CPUCOM handshake
  port on the main side: bit 6 REQUEST out, bit 2 ACK in, bit 0 ALIVE in) to 0xd0 during the read and 0x80 on failure,
  i.e. it signals the sub-CPU over the same lines the link uses, which suggests the sub-CPU is the partner. INFERRED.
- **Pin id 0x2a (`0x5a3` bit 6 → key 0x2e):** physical identity UNKNOWN. What we know (M27): `0x5a3` bits 5 / 7 / 6 are
  pin ids 0x29 / 0x2b / 0x2a → switch-image byte 11 bits 0..2 → keys 0x2c / 0x2d / 0x2e; the input task clears the
  image bit when the pin reads low; the controller treats key 0x2d (bit 7) clear at power-on as "held" → the version
  display. The three are the only switches the main CPU reads itself; every other button comes from the sub-CPU.

## 3. §1.5 request 3 — the Display Color run (EXECUTED `_dc0` / `_dc3`)

Preset `P3NTAX_SETTING_PRESET=0x19e=3` (the byte the settings getter `0x1048e632` reads for id 0x19e), status screen
woken by a key at 39 s, LUT of block A read back from the firmware's own register writes:

- The getter is entered with id 0x19e three times: at boot (task 1) and **twice by the display manager, task 58, at the
  status-screen set-up** (mono 6 541 ms and 42 386 ms). The theme index is read where you predicted.
- The programmed LUT differs from theme 0 **only in entries 203..221** (15 of the 19 differ; 203, 208, 209 and 212 are
  the same record in both themes), and the Y/Cb/Cr of entries 203+k equal theme record 3 (`0x107c0604 + 0x72·3 + 6·k`)
  in `_dc3` and theme record 0 in `_dc0` — test R68c.
- **Which elements change:** the status-screen plane (8 bpp, 640×480) uses index **210** for 133 140 pixels (the whole
  background field, 43 % of the screen) and index 203 for 112 pixels; no other themed index appears. The icons and text
  are unchanged — your §1.3 ("themes recolour only code-drawn elements") holds on the execution side. Side by side:
  `K5II_display_color_theme0_vs_theme3.png` (left theme 0, right theme 3).
- So: the Setup → Display Color item = settings id 0x19e = the theme index of the 19 remapped palette entries. EXECUTED.
- Your bank 2: present on 1.04 at the same file offset `0x929dc8` (data `0x92aa38`), ids 1000..1158 = our M9.1 "second
  id range 0x3e8..0x486 (RAM base `0xc0004660`)"; we had not called it a bank.

## 4. §2 — the recovery loader and the brick question (what changes on our side)

Our knowledge base said "no recovery-from-brick path is proven". Now, on 1.04 (STATIC + EXECUTED entry): the boot block
carries a model-generic **SD raw-sector recovery loader**, byte-identical to 1.07, that reads a decoded 10 MB image from
sector 0 (header word check, five marker pairs), copies a 0x750-byte RAM flasher to `0xc0000000` and reprograms the flash
from RAM, up to three tries. The firmware's own `CRE_RECOVERY_FW` service command writes such a card. What remains
UNKNOWN is the entry on a real body: which switch or sub-CPU line makes `0x5a3`.6 = 0 and `0x5a8`.0 = 1 at reset, and
whether the boot block runs at all when the main region is corrupt (the loader sits inside flash chip 1 and is rewritten
last by the RAM flasher — your §3). Still nothing we would try on a camera.

## 5. Request 5 — could our pipeline boot a 1.07 image? (assessment)

Possible but not cheap. The pipeline carries about 1 420 distinct hard-coded `0x10xxxxxx` addresses (438 in the test
suite, 415 in the curated atlas, 40–70 per pipeline module, 64 in the hardware models). The boot block differs between
the two images (your §6: the kernel configuration), so the kernel model's anchors (config block `0x100fdf08..`, service
call table, entries `0x100f9xxx`) must be re-derived first; the hardware models key on MMIO addresses, which do not shift.
The realistic route is an address map per image (anchors: strings, RAM globals, the `ldi:32 #R,r12; int #0x40` wrappers)
feeding every probe, not a constant shift — your observed shifts (0, +0x5a, +0x898, +0x9d8) already show that. A boot to
the first screen would need the M20–M33 anchors remapped (~150 addresses); the full menu / playback chain far more.

## 6. Smaller items (§4)

| item | 1.04 |
|---|---|
| `DEVELOP.MOD` | absent in the main image (same conclusion) |
| `DSP_ROM_STORE`, `CPU_ROM_STORE` | strings at `0x1079f81c` / `0x1079f80c`; file names `C:\KB%03dDSP.BIN` / `C:\KB%03dCPU.BIN` at `0x1079fae8` / `0x1079fad4` (also `…CPU.ADJ`, `…ADJ.CSV`, `…TST.CSV`, `…INF.TXT`); never run by us |
| "Memory Dump %08X - %08X" | `0x106f16e0`, printer `0x101f5b76`, no caller (atlas and master reference agree) |
| AUTORUN keywords | the same 25 words at `0x1079e7d0` (END … TIMEROFF, 9-byte slots) |
| icon codec | your stage-1 / stage-2 description matches our bit-exact codec (`p3ntax_icon_codec.py`; the hardware unit at `0x40090000` performs stage 2 on the camera) |
| `0x100f253c` loaders | agree with our memory map (`0xc0000750` work area filled by `0x100f253c`; M52: power-off saves the settings sector `0x10004000` through RAM-resident NOR primitives) |

## 7. Files

`K5II_RELATED_WORK_K5IIS_107_HANDOFF.md` (your note, saved), this reply, `K5II_display_color_theme0_vs_theme3.png`,
run summaries `m21_traces/m21_summary_{hb0,hb1,dc0,dc3}.json`, tests R68a–c. New switches: `P3NTAX_RESET_MODELS_OFF`
(drop named reset models; port-write log in `reset_init.models_answered.port_writes`) and `P3NTAX_SETTING_PRESET`
(`id=value;…`), LUT entries 200..222 exported as `lut_bank0_200_222`. We would take your icon decoder for both banks and
the palette / theme reader (Python, no firmware data) if you want to send them.
