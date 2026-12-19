# Pentax K-5 II (firmware 1.04) — Master Reference & Mod Compendium

> **The one document.** Everything found across all sessions on the owner's own K-5 II —
> hardware, firmware, interfaces, the AUTORUN scripting + battery dashboard, the SYSPARAM
> engine and its full param catalog, the manual-video-exposure investigation, decoded
> graphics assets (icons, font, battery icons), AEDA scene reconstructions, the PCB atlas,
> and the power-off hang. It absorbs and supersedes `K5II_MASTER_REFERENCE.md` and
> `K5II_MOD_GUIDE.md` (kept as detailed sources) and points to the granular writeups.
>
> Compiled 2026-10-21. Project: hobby firmware archaeology, reversible-first.

**Evidence labels:** *physically-verified* (confirmed on the camera) · *statically-established*
(proven in the ROM) · *inferred* (supported, not proven) · *unknown*. Where a later finding
overturned an earlier one, the **correction** is marked.

---

## Table of contents
0. [Project vision & scope boundary](#0-project-vision--scope-boundary)
1. [ROM identity & how to reproduce](#1-rom-identity--how-to-reproduce)
2. [Hardware](#2-hardware)
3. [Firmware structure, RTOS & controller model](#3-firmware-structure-rtos--controller-model)
4. [Getting in: Dev/Test mode & the three card channels](#4-getting-in-devtest-mode--the-three-card-channels)
5. [AUTORUN `$` script engine & the battery dashboard](#5-autorun--script-engine--the-battery-dashboard)
6. [SYSPARAM engine & the 60-param catalog](#6-sysparam-engine--the-60-param-catalog)
7. [⭐ Manual VIDEO exposure — the headline mod (full saga)](#7--manual-video-exposure--the-headline-mod-full-saga)
8. [Movie pipeline](#8-movie-pipeline)
9. [Hidden / disabled features](#9-hidden--disabled-features)
10. [Observation channels & SD telemetry](#10-observation-channels--sd-telemetry)
11. [External interfaces](#11-external-interfaces)
12. [Display, graphics pipeline & the power-off hang](#12-display-graphics-pipeline--the-power-off-hang)
13. [Decoded graphics assets](#13-decoded-graphics-assets)
14. [Firmware authentication & brick posture](#14-firmware-authentication--brick-posture)
15. [Open questions & roadmap](#15-open-questions--roadmap)
16. [File, tool & asset index](#16-file-tool--asset-index)
17. [Changelog / session timeline](#17-changelog--session-timeline)

---

## 0. Project vision & scope boundary

**Vision.** Revive Pentax camera firmware modding as a community scene — Pentax has always
been "the geek's camera," the modding community is dormant, and it deserves a revival in the
spirit of CHDK / Magic Lantern. This is an ongoing passion project: keep mapping subsystems
and finding **reversible, no-risk** mods the firmware already supports, and build a
reproducible, documented toolkit that seeds a community.

**What's proven viable (proof of concept):** a *locked manual exposure for video* — a mode the
camera shipped without — via its own reversible `SYSPARAM.TXT` config, zero flash writes. See
§7. Plus a large mapped base: AE/LV engine, display, USB, UART, SD service dumps, the
`DEVELOP.MOD` dev mode + test menu, disabled features, firmware-auth posture, decoded graphics,
and a working toolchain.

**Boundary (held throughout).** This is observation and understanding of the owner's own
device. In bounds: reading the debug/telemetry the firmware itself produces, mapping
interfaces, reversible AUTORUN scripts, and reversible RAM/SYSPARAM config. **Out of bounds:**
building an arbitrary-code-execution / RAM-loader / flash-patch / custom-firmware chain (that
step is the community's). **No persistent flash writes** — there is **no confirmed
brick-recovery** on this body (§14), so favor reversible RAM/SYSPARAM mods and never run the
persistent-flash service ops (lens-FW write, ROM STORE, CRE_RECOVERY_FW, RELEASE AGING,
calibration SD⇒CAMERA, media/user clears).

---

## 1. ROM identity & how to reproduce

| Fact | Value |
|---|---|
| Model/version text | `PENTAX K-5 II` @ file `0x55`, `Version 1.04` @ `0x63` |
| Raw update file | `fwdc216b.bin`, 11,272,192 bytes, SHA-256 `897082d382906e391927afff5c0822392903a2f666f8dc114b28f47ef4574bb4` |
| Analysis image (decoded) | SHA-256 `c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c`, size `0xac0000` |
| **Runtime address = file offset + `0x10000000`** | for the decoded main region |

Reproduce: `python3 k5ii_decode.py fwdc216b.bin out.rom` (decoder accepts only the exact input
hash; verifies 9 landmarks + 25 command names). Disassemble with `tools/dis.py <start> <end>`.

**Package regions** (file offsets, exclusive end): `0x0–0x100` preserved header (model/version);
`0x100–0xa00000` transformed main region (the analyzed code); `0xa00000–0xa00100` preserved 2nd
header (`PENTAX K-5II` @ `0xa00040`); `0xa00100–0xa80000` transformed 2nd region (role
unresolved); `0xa80000–0xac0000` preserved tail, byte-identical before/after decode (*role
unknown*). These are "decoder regions," not a verified flash-partition table. Detail:
`outputs/K5II_firmware_reference.md`.

---

## 2. Hardware

### 2.1 SoC — Fujitsu Milbeaut, FR control core *[statically established core; inferred part]*
The ROM decodes cleanly as **Fujitsu FR-family** (FR30/FR60-class): `ldi:32`=`0x9f8x`, delayed
slots, memory bit-op RMW family, `int #0x40` syscalls — not ARM. The imaging SoC is a Fujitsu
**Milbeaut** LSI; the core running this firmware is its FR core, and it owns the debug UART.
Most likely generation: **Milbeaut M-5** (pre-ARM, FR control core), the K-7's PRIME II family;
memory map and image units are later revisions of the K10D's MB91683 (M-4). **Exact part number
unknown** (die under a "PENTAX" lid, code approx `0005-A00`). The older guess MB91696AM is ruled
out: it is the 6th-gen ARM-cored part (PRIME M, K-30/K-01), sampled April 2011. No public datasheet for the exact
part (NDA); general FR-family manuals give register *conventions* but not the pin-ball map.
Detail: `interfaces/findings/soc_identity_findings.md`.

### 2.2 Two-processor architecture *[statically established]*
Main FR CPU + a sub-CPU, bridged by a framed serial protocol, **CPUCOM** (`CPUCOM ERROR …`;
`Cmd DtoC`/`CtoD`). Switches (power, GREEN button, mode dial, flash/lens/door/card detect) are
**sub-CPU-owned** and reach the main CPU as cached "InformationData" (dispatcher `0x10495462`,
table `0x1077BD84`, ids `0x000A00xx`). Board carries a Fujitsu **FM3** (ARM Cortex-M3) and an
**MB95F698K** (8-bit) — one is the CPUCOM sub-CPU (photos can't say which). Detail: memory
`k5ii-two-processor-cpucom.md`.

### 2.3 PCB / test pads *[physically-sourced from teardown photos]*
K-5 and K-5 II share the **"T101" mainboard**. Main CPU = ~17–19 mm PENTAX-lidded BGA (estimated from photos, not measured). Test-pad
candidates mapped from teardown photos; **TP-CAND-01** (5 gold pads, closest to the CPU) is the
top candidate for main-CPU signals (the UART-probe target, §11). No K-5 IIs board photo exists
publicly. Full atlas: `pcb-atlas/ATLAS.md`.

Annotated teardown images (in `pcb-atlas/atlas/`):

![K-5 II rear board annotated](pcb-atlas/atlas/A2_K5II_rear_annotated.jpg)
![K-5 II board removed, annotated](pcb-atlas/atlas/A3_K5II_rear_removed_annotated.jpg)
![K-5 II FM3 end annotated](pcb-atlas/atlas/A4_K5II_FM3_end_annotated.jpg)
![K-5 II sensor side annotated](pcb-atlas/atlas/A5_K5II_sensor_side_annotated.jpg)
![Test-pad candidate crops](pcb-atlas/atlas/B_candidate_crops.jpg)

### 2.4 FR ABI conventions *[statically established]*
r15 stack, r14 frame, r4–r7 args, r4 result. **Delayed transfers** (`call:d`/`jmp:d`/`bra:d`)
execute the next instruction before the transfer — ignoring it reverses meaning. **C++
vtables:** 8-byte entries `[signed-16-bit this-adjustor @+0][fnptr @+4]`, preceded by a
`[offset-to-top][rtti]` header; MI secondaries carry ±4 adjustors; fnptr at `vt+0xC+8k`.

---

## 3. Firmware structure, RTOS & controller model *[statically established]*

**RTOS primitives:** set-flag `0x101F4E18`, wait-flag `0x101F4E50`, clear-flag `0x101F4E30`,
mutex acq/rel `0x101F5510`/`0x101F5524`, sem acq/rel `0x101F56A0`/`0x101F5688`, create-eventflag
`0x101F4D98`, task-stop+wait `0x101F429C` (the wait = `0x101F422A`). `int #0x40` = generic
syscall gate (dispatch tables `0x100fe12c`/`0x100fe22c`).

**Controller model:** primary tasks 0–3 + secondary tasks 0–4 (**index 2 = the AUTORUN script
controller**). Transitions built by `0x105E42EA`, applied via queue worker `0x101F523E` →
dispatcher `0x105E4E0C` → consumer `0x105E4F30` (ordinary) / `0x105E5072` (stop). Selector
`$0,9,<param>,…` maps param→primary: **1→primary3, 2/4→primary1, 3→primary0**. Detail across
the earlier transition / shutdown / controller-lock notes (not published).

---

## 4. Getting in: Dev/Test mode & the three card channels

- **Enable dev mode:** place an **empty `DEVELOP.MOD`** file on the SD-card root. The
  *bootloader* checks for it (string not in main ROM). It unhides a **TEST MODE** menu tab
  between the Format page and Custom 1.
- **TEST MODE items:** Capture system test, AF (Area) test, String disp test, **Icon Test**
  (shows the UI icon library), **DEBUG MODE DISABLE** (exit). Display tests (Icon/String) are
  harmless; capture/AF touch hardware — be gentle. DEBUG MODE state flag = `0xc000468c`.
- **Three config channels the firmware reads from the card:**
  - **`C:\SYSPARAM.TXT`** — engineering params, `[NAME] value@` lines (trailing `@` required).
    Read into the AE RAM object; **reversible** (power-cycle clears). §6.
  - **`C:\<8digits>.<3digits>`** service-script (e.g. `00077680.536` = `[SCRIPT_EN_MODE EN]`),
    bracketed named commands run by the service interpreter.
  - **`C:\AUTORUN.536`** — the `$`-command AUTORUN interpreter (overlays, state, queries). §5.

---

## 5. AUTORUN `$` script engine & the battery dashboard *[statically established + physically used]*

The reversible experiment vector. The camera reads `C:\AUTORUN.%03d` (`.536` for K-5 II).

**Loading** (`0x10609468`): read file → length-check vs `0x4e20` (20000) → allocate
(`0x101f55f0`) length+1 at controller `+0x70` → read file-to-buffer (`0x10609f60`) →
interpreter `+0x08`/`+0x0c` = buffer/length → label-scan + init. *The script is loaded into RAM;
no jump-to-buffer — loading is **not** native execution.*

**Dispatch** (`0x10609522`): command index bounds-checked vs **25**, indexed into pointer table
`0x1079e73c` (names `0x1079e7d0`, 9 B/entry), jump to stub. Full map: `outputs/script_commands.csv`.

| Command | Handler | Role |
|---|---|---|
| PAUSE | `0x10609632` | input — the **only** way a script reads keys (obj `+0x5c`); enable `+0x48/+0x49`, key `+0x4C`, flag `+0x4A` |
| WAIT | `0x106096a0` | counter delay |
| PRINT | `0x10609700` | formatting |
| `$` | `0x1060975e` → `0x1060b03a` | builds a numeric request → internal command interface (25 families, table `0x1079E73C`) |
| `%` | `0x10609770` | numeric variable assignment |

**Key `$` families:** `$11` = display/draw (family 0x0b), `$16` = battery (0x10), `$0,9,…` =
controller state transition. **Text draw** `$11,2,<count>,<X>,<Y>,<fg>,<bg>,<bgbehav>,<len>,
<chars…>` (count = 6+len); font fixed **24×48**, 8 colors. Input is **observe-not-consume**
(both script and camera see keys). Redraw-loops (persistence) and PAUSE (input) are mutually
exclusive. Grammar: `outputs/K5II_dollar_literal_grammar.md`; engine:
`outputs/K5II_script_engine_findings.md`.

**Battery dashboard work** (physically run): `$16` battery queries → field names decoded
(`outputs/K5II_battery_field_names.md`), raw/leveled/cached readouts, a single-refresh and a
coexistence dashboard (`K5II_battery_*_AUTORUN.536`). The battery **icon resources** were
located and decoded to PNG (§13). The `$`/script surface returns **values via forwarded-command
queries** — it does **not** make the camera write diagnostic files (that's the service
subsystem, §10).

### 5.1 Scripting cookbook (physically-confirmed results)
- **`$` query → script variables:** a query's reply words land in `%1`=word0, `%2`=word1,
  `%3`=word2 (only words 0–2 are reliably readable; `%4+` invalid). `%0` = outgoing count.
  Receiver singleton `0xc006a8d0`; family 0x0b = draw (`0x105daa42`), 0x10 = battery.
- **State query `$0,1`** → `STATE`/`FLAGS`/`PACKED` (e.g. observed `STATE=3, FLAGS=9,
  PACKED=0x01000310`); the controller remap (internal 0→3,1→2,2→1,3→1) means reported
  primary 1 can't distinguish internal 2 vs 3.
- **`$` literal grammar:** CRLF, **no semicolon** (a trailing `;` fails with err `0x90` →
  "Script is Finished"); separators space/comma/tab; dec/hex(`0x`)/octal; `//` comments.
- **Battery `$16,0` (cached read)** = snapshot, no hardware request — the **safe** path.
  Fields (getter `0x10492DA0`): 0=KIND, 3=body level, 2=grip level, 4/5=body no-load/load A/D,
  8/9=grip. Levels 1–6 (5=full).
- **✅ Working baseline:** `$0,9,1,3` (→ primary0 + Live View) + cached `$16,0` loop — stable.
  **✅ MENU coexistence:** with `$0,9,1,3` you can still shoot, navigate native menus, and play
  video while the script counter advances (`menu_transition_receiver`).
- **❌ Do NOT combine:** an **active-refresh** `$16,1,1,0` in a redraw loop corrupted the native
  battery icons (false empty/low on both screens); a **repaint loop** under `$0,9,1,3` triggered
  the **power-off hang** (§12). Use cached reads; clean-EXIT before power-off.
- **Draw colors** (`$11,2,…`, 8-code palette `00 a2 34 28 8f 0f 14 ff`) — physically observed
  pixel-code → color: `0`=black, `162`=blue, `52`=green, `40`=cyan, `143`=red, `15`=purple/pink,
  `20`=yellow, `255`=white.

---

## 6. SYSPARAM engine & the 60-param catalog

**Mechanism** *[statically established + physically confirmed]*. The firmware **reads**
`C:\SYSPARAM.TXT`: reader `~0x104a5e7a` opens it (path `0x1077fe8c` via `0x106c14ee`), parses
`[NAME] value@` text (scan `0x104a6024`), `strcmp`s names (`0x106ee506`), parses the value
(decimal atoi `0x106ed352`), and stores into the **RAM AE singleton `0xc005c868`** (accessor
`0x104a59e8`, shared store handler `0x104a7822`). **Verified RAM-only / reversible:** no
flash-program call in the load chain `0x104a5a20–0x104a7b60`; power-cycle clears everything.
Apply-fn `0x105331aa` (one path gated by one-shot flag `0xc0006474`) runs at LV/movie
transitions. The reload trigger is the **LV + capture-one-photo** sequence (confirmed via
`STORE_LVAE`, §10) — plain LV entry alone is not a proven re-read.

**Syntax:** `[NAME] value@` — **trailing `@` required**; CRLF, card root. `+0xNN` = the AE-object
field written (flag = boolean "present"; val = 32-bit; val16 = halfword).
✅ = physically confirmed · ⭐ = high-interest untested lever.

**LV live exposure** (§7): ✅`LV_INTEG_TIME` +0x20/+0xa0 (shutter µs) · ⚠️`LV_FIXED_GAIN`
+0x2c/+0xa4 (gain — **freezes but value doesn't set level**, §7) · ✅`LV_MODE` +0x119 (readout
0=HBin/1=HFul/2=9Mix; 1/2 break video) · `KILL_LV_AE` +0x154/+0x158 (1-frame kick, NOT a lock) ·
`LV_SVR_SHR_SETTING` +0x21/+0x9a/+0x9c · `LV_INVALID_OFFSET_V` · `LV_DEBUG_SW` · `STORE_LVAE`
(dump trigger)
**Thermal:** ⭐`LIVEVIEW_TEMPERATURE_FREE` +0x179 (likely disables LV/video thermal cutoff → longer record — top untested lever)
**Sensor gain:** ⚠️`CIS_DIRECT_GAIN` +0x58 enable / +0x60/+0x64/+0x68/+0x6c 4-ch gain (syntax
`<enable> <gain>@`; **value doesn't change video**, §7) · `DIRECT_GAIN` +0x58/+0x5c/+0x70
**Readout/capture mode:** `ENABLE_ROLLING_CAPTURE` +0x121 · `ENABLE_ROLLING_STILL` +0x124/+0x150 ·
`ENABLE_STILL_WINDOW_MODE` +0x141/+0x142 · `CAPTURE_ALL_PIXEL` · `CAPTURE_ALL_PIXEL_V` ·
❌`CIS_READOUT_UPSIDEDOWN` +0x172 (image flip — **pre-vetted dead 2026-10-21:** parser
`0x104a76e0`; +0x172 read only by dump/serialize `0x104a5dda`, no functional consumer on the AE
object — the `0x106ad500` +0x172 access is a different sensor-register struct. Same no-consumer
fingerprint as CIS_DIRECT_GAIN; not worth a test)
**Sensor timing:** `CHANGE_CIS_AD_TIMING` +0x174/+0x175 · `SET_CIS_STILL_HD_CYCLE` +0x17a/+0x17c ·
`CIS_SELECT_OFF` · `CIS_CLAMP_OFF` · `CIS_STILL_BLACK_DUMMY` +0x163
**Corrections (disable):** `DISABLE_H_SHADING_CORR` +0x128 · `DISABLE_V_SHADING_CORR` ·
`ENABLE_V_SHADING_COEF_FIXED` +0x148 · `DISABLE_SUBSTRACT_OB` · `DISABLE_ACT_OB_CORRECT` ·
`ENABLE_FORCE_ACT_OB_CORRECT` · `ENABLE_SET_ADDTIONAL_OB` +0x131 · ⭐`DISABLE_BAYER_ALL_FILTER`
+0x13a (tested in video — no visible effect; raw-domain, suggest stills test)
**Dark-frame / DFS:** `ENABLE_DARK_FRAME_TV_RATIO` +0x12c · `ENABLE_STORE_DFS_FRAME` ·
`ENABLE_SET_ADD_DFS_OFFSET` +0x140
**Noise / ISO / gain:** ❌`ENABLE_SUPER_HIGH_ISO_NR` +0x129 (**pre-vetted dead 2026-10-21:**
parser `0x104a7052`, read only by dump `0x104a5d2a`, no functional consumer — vestigial) ·
✅`ENABLE_SVD_1EV_UP` +0x126 (+1 EV —
**CONFIRMED WORKING 2026-10-21**: RAW shot came out ~1 stop brighter at identical M settings.
Boolean, parser `0x104a6f7c`, read via getter `0x106940ce`; raw-domain cluster with +0x128
shading / +0x13a bayer → **STILLS/RAW lever**. First SYSPARAM found to actually change the
image. Owner A/B (two scenes): SVD frame ~1 stop brighter, **highlights clip ~1 stop earlier**
(spends headroom → it's an exposure/gain lift, NOT free DR), noise ~unchanged (efficient stop).
Behaves like a baked-in +1 EV sensitivity boost. Open: does it stack BEYOND the ISO ceiling / is
it cleaner than a normal +1 ISO bump? — if yes it's a real low-light win, if no it's redundant
with the ISO dial.) ·
`DIS_ISO_ADJ_GAIN` · `DIS_RGB_ADJ_GAIN` · `DISABLE_CIS_GAIN_DOWN` · `ENABLE_SET_CIS_GAIN_DOWN`
+0x13c · `ENABLE_SET_FLAVOR_OFFSET` +0x134
**Black level / clamp:** `SET_STILL_CLAMP_LEVEL` +0x166 · `SET_STILL_CLAMP_AREA` +0x16a/+0x16c
**Shutter / release:** `WAIT_CLOSING_CURTAIN` · `ENABLE_DUMMY_RELEASE` · `DISABLE_BULB_ALG`
**DA/DAC (tone):** `DA_PARAM` +0x101/+0x102 · `DAC_PARAM` +0x106/+0x108 · `DA_TONE_FLAT` +0x111
(the "Pentax Log" candidate — tested, **no visible effect**; likely calibration-scoped) ·
`DA_DIS_DAC_CORRECT` · `DAC_DUMP` · `DAC_STORE_IMG` · `DAC_DEBUG_MODE_BREAK` +0x58
**SR:** `ENABLE_SR_TRIGGER_26KHZ` +0x17e · `ENABLE_SR_EVALUATION` +0x24
**Debug/test:** `TESE0` +0x17f · `TESE1` +0x184 · `TESE2` +0x18c · `ENABLE_PHASE_CTL_GUI` ·
`ENABLE_RELEASE_LAP_TIME_DISPLAY` · `STORE_CAF`

*Names are descriptive; field offsets established from the parser. What each field **consumes**
is per-field work; ⭐ = next test targets (all reversible, empirically safe).*

### 6.1 Catalog-wide "is it actually wired?" scan (2026-10-21)
Tool `tools/vet_sysparams.py` (full output: `K5II_sysparam_vet.txt`) extracts each param's AE-object
field offset from the parser and classifies it: **LIVE** = some code outside the SYSPARAM
parser/dump machinery *reads* it (`ld/ldub/lduh @(r13,…)`) → can gate real behavior; **dead** =
only parser (write) + dump (read-back) touch it → vestigial. Validated against 4 hand-traced
results. **Result: 47 LIVE / 2 write-only / 6 genuinely dead** (+ 5 LV-exposure params with
fields <0x100 the scan can't see — hand-characterized separately in §7).
- **Genuinely DEAD (don't bother testing):** `ENABLE_SUPER_HIGH_ISO_NR` (+0x129),
  `CIS_READOUT_UPSIDEDOWN` (+0x172, write-only collision), `CIS_CLAMP_OFF` (+0x162, write-only),
  `CIS_SELECT_OFF` (+0x161), `CAPTURE_ALL_PIXEL_V` (+0x171), `DIS_RGB_ADJ_GAIN` (+0x177),
  `ENABLE_DUMMY_RELEASE` (+0x12b), `WAIT_CLOSING_CURTAIN` (+0x173).
- **LIVE + untested, highest-interest (the test queue):** `ENABLE_SET_FLAVOR_OFFSET` (+0x134 en /
  +0x136 offset — adjustable color/tone character; **tested 2026-10-21 at `1 1000`: no visible
  change** — field is consumed but the offset scale/trigger is unknown, so an untuned value may
  do nothing; not pursued further for now), `DA_PARAM`/`DAC_PARAM` (tone/gradation,
  multi-value), `DA_TONE_FLAT` (+0x111, consumed — retest with the right trigger),
  `DISABLE_H_SHADING_CORR`/`DISABLE_V_SHADING_CORR` (+0x128/+0x127 — guaranteed-visible vignetting
  confirm), `DISABLE_BAYER_ALL_FILTER` (+0x13a — RAW stills retest).
- ✅ Confirmed working so far: `ENABLE_SVD_1EV_UP` (§6 Noise/ISO). Caveat: the scan can miss a
  field read via precomputed pointer arithmetic, so "dead" is strong evidence, not proof.

---

## 7. ⭐ Manual VIDEO exposure — the headline mod (full saga)

The K-5 II shipped with **no manual movie exposure**. This is the proof-of-concept win — and
the honest, hard-won limits around it.

### 7.1 What works ✅ — a locked video exposure
Freeze the Live-View AE (video runs on the LV pipeline) by fixing **both** shutter and gain in
`C:\SYSPARAM.TXT`:
```
[LV_INTEG_TIME] 10000@      ; shutter in MICROSECONDS (10000 = 1/100s)
[LV_FIXED_GAIN] 8192@       ; gain present — engages the freeze
```
- **Lock needs BOTH.** `LV_INTEG_TIME` alone fails (AE rides gain instead). Physically confirmed:
  exposure LOCKED in Live View **and** video, no auto-drift.
- **Shutter table (µs):** 1/50=`20000`, 1/60=`16667`, **1/100=`10000`**, 1/120=`8333`,
  1/125=`8000`, 1/30=`33333`.
- **Flicker:** pick a shutter that's a whole multiple of the mains flicker period — **1/100
  (10000) is flicker-free under 50 Hz; 1/120 (8333) under 60 Hz** — or use the camera's own
  `[FlickerExpUs]` from an AeDa dump.
- **White balance** is separate (AWB) — set a **manual WB** in the normal menu.
- **Reversible:** RAM-only, power-cycle clears it. `KILL_LV_AE` is NOT the lever (its field
  +0x154 is a boolean the LV gate `0x10491e9a` decrements to 0 next frame → one-frame kick).
- Detail: `interfaces-branch/findings/lv_ae_freeze_findings.md`.

### 7.2 What does NOT work ❌ — choosing the ISO/brightness level
**Finding (2026-10-20, confirmed on recordings):** `LV_FIXED_GAIN`'s *numeric value* does **not**
set the video gain. It only *freezes* gain, pinned near **base ISO**; the number is ignored.
How we got there — and why every earlier "it works" reading was a decoy:
- Brightness ladders in Live-View **preview** all looked identical across a 1000× gain range
  (`131072` … `10485760`) → LV preview **auto-exposes for display**, blind to the fixed gain.
- `STORE_LVAE` AeDa **dumps** (triggered by a still capture) log the *still/base* AE — two dumps
  at gain `35008` vs `140032` came back **byte-identical** (`[Current] Gain 8192`, ExpUs 100061,
  `iSv8` 40 = ISO 100). The dump is blind too.
- The **still EXIF** shows the M-mode manual ISO, untouched by SYSPARAM.
- Decisive test: two **recorded video clips** 4 stops apart (`8752` vs `140032`) → **identical**.
  Recording is the only surface that can't lie. So the value is dead for brightness.
- **`CIS_DIRECT_GAIN`** (`<enable> <gain>@`, writes +0x60/+0x64/+0x68/+0x6c) — also tested on
  recordings: `1 8192` vs `1 65536` **identical**. It *is* live (its presence broke the shutter
  lock, forcing AE back on) but its value doesn't reach the picture. A parser tell: the enable
  (+0x58) is read via an `r14`-relative pointer but the gain value via `r10`-relative, so the
  gain may never land in +0x60.
- **On-the-go:** not reachable. Native movie dials (ISO, shutter, ±EV) are physically dead
  against the lock; the EV-comp button *does* shift exposure in **photo** LV but that bias does
  **not** carry into movie mode (tested). The `$` forwarded-command interface can *read* the AE
  object but a scan found no caller that *writes* the lock fields — so it's load-time config,
  not runtime-settable.

### 7.3 The ISO↔gain scale (for reference)
From AeDa dumps, cross-checked against the APEX `iSv8` field: **gain ≈ ISO × 87.5** (`BasicGain
8752` = ISO 100; the AE's own gain ranged ~8192 base to ~158048 ≈ ISO 1800). Table:
| ISO | 100 | 200 | 400 | 800 | 1600 | 3200 | 6400 |
|---|---|---|---|---|---|---|---|
| gain | 8752 | 17504 | 35008 | 70016 | 140032 | 280064 | 560128 |
This describes the AE's internal gain unit — useful for reading dumps — but since the value
isn't writable to the video path (§7.2), it is **not** a dial you can set.

### 7.4 Verdict — and exactly *why* (gain-source trace, 2026-10-21)
What the SYSPARAM mod genuinely delivers for video: ✅ **locked exposure** (no auto-drift) +
✅ **manual shutter** (`LV_INTEG_TIME`) + ✅ **manual WB** (menu). ❌ **Freely chosen
ISO/brightness** — and a full static trace of the gain path now says precisely why:

**The gain path (source → sensor), all confirmed:**
- Gain is **computed** by a central gain-calc module **`0x106792b2`** (subs `0x10679380`,
  `0x1067a83e`; 6-way mode table `0x107c0b30`), called from both the AE engine (`0x104dd5a0`,
  `0x104dde90`) and capture/readout setup (`0x105514b4`, `0x10557306`) — the shared live/metering
  gain, not a stills-only corner.
- It's **applied to the sensor** via register-command ctor **`0x104965b2`** (vtable `0x1077d71c`),
  whose sibling slots program sensor fields through descriptor tables `0x1077c268`, dispatched by
  `0x10493972`. That's the hardware gain write. The AE's computed gain is what shows up as AeDa
  `[Current] Gain`.

**`LV_FIXED_GAIN` (+0xa4) is NOT a dead field — it's gated and clamped.** It *is* read, inside
the gain-calc module (`0x10679d50`, `0x1067ba84`), and it *can* override the computed gain. But
the override is gated by a runtime state query **`0x104f786e`** (via `0x1048a186`/`0x1048b8b0`
index 3) **AND** a SYSPARAM present-check for index `0x20` (getter `0x104a5a76`, table
`0x107805d4`) — and even when it engages it's **hard-clamped to a mode-dependent max** (`r10<<13`
at `0x10679d52`; the computed gain is clamped to the same ceiling at `0x10679d04`). In the
movie/LV recording path that override is gated-off and/or clamped to ~base — which is exactly
why ISO 100 (`8752`) and ISO 1600 (`140032`) recorded identically.

**`CIS_DIRECT_GAIN` (+0x60..+0x6c) never reaches the per-frame apply.** Outside the C:\ dump
logger (`0x1050f8b6`/`0x1050fec4`, which just echoes config into AeDa), its only readers are a
serialize/deserialize pair (`0x105cf9c0`/`0x105cfa64`) off the settings-save table
(`0x105cdf48…`). No per-frame sensor-apply reads the 4 gain words — consistent with the no-op
recordings. (Its `+0x58` enable flag *is* read more widely — `0x1052d9de`, `0x1052f30e`,
`0x105445c2` — so the enable gates *something*, but not the applied gain.)

**Bottom line:** the applied LV/video gain is AE-computed and written via
`0x106792b2 → 0x104965b2 (vt 0x1077d71c) → 0x10493972`. The one writable field on that exact path,
`LV_FIXED_GAIN`, is neutralized in the movie path by the gate `0x104f786e` + the `r10<<13` clamp;
`CIS_DIRECT_GAIN`'s value isn't on the path at all. **No un-gated RAM/SYSPARAM field feeds the
sensor gain** — forcing a chosen video ISO means defeating that gate or clamp = a firmware code
patch (out of scope). *Open (needs dynamic confirmation): the exact semantics of gate
`0x104f786e` (strictly still-capture vs broader mode flag) and the runtime clamp multiplier
`r10` per readout mode.*

---

## 8. Movie pipeline 🎬 *[statically established; levers tested]*

**Format:** Motion-JPEG (MJPG) in an **AVI/RIFF** container. Muxer template `0x107a1d30`
(`RIFF…AVI…vids mjpg MJPG…auds…idx1`); **AVI header builder `0x106253de`** (reads dims/rates
from movie-config `obj+0x14` → `+0x58`/`+0x60`, byte-swaps to LE). HW drivers `CVideoCoreDriver`,
`CVideoDmaDriver`; `MovieDigitalFilterParamServer`. Movie controller `~0x10420800+` logs
`MOVIE START`/`STOP`/`FORCE MOVIE END` (dispatcher `0x104208b2`) and `AE LOCK` state. LV preview
frame interval `20000µs` (50 fps) at `0x10553fda`. Per-frame gain telemetry: `C:\LvGn####.txt`.

**Resolution LUT `0x104ffae0`** (size-code → W×H): 3584×2016, 3072×1728, 2560×1440, 2048×1152
(large/oversample), 1920×1088/1080, 1536×864, **1280×720**, 1024×576, 640×352. But **movie dims
are hard-coded** (`0x1054b4xx`: 1280×720 / 1920×1080 by mode index) — no settable size param;
the big sizes are camera-wide readout codes, not reachable movie modes.

**Levers tested (all dead ends for a reversible mod):**
- **Bigger output size** — hard-coded; patch + HW-limited (readout/encoder/DMA/card). ❌
- **Better detail via readout mode** — `LV_MODE 1/2` (HFul/9Mix) *do* switch readout (video went
  briefly sharp) but the MJPEG encoder + card write **can't sustain the data rate** → buffer
  fills, degrades, 10× file size / slow save. Hard throughput limit. ❌
- **Frame rate** — no settable fps/Vsync param (`[Vsync time us]` `0x107ba860` is derived from
  readout timing, only *reported*). ❌
- **MJPEG quality** — scale of the base quant table (`0x1078da20`) via scaler `0x10521326`
  (`scaled = base×scale/100` → `0x1078da60`); scale = movie-config `+0x20`; no SYSPARAM param,
  and throughput-capped anyway. ❌

**Summary:** the one reversible movie win is the exposure lock (§7). Resolution, detail, fps and
quality are all hard-coded or card-bitrate-capped. **One untested movie-relevant lever remains:**
`LIVEVIEW_TEMPERATURE_FREE` (§6) for record-time/thermal cutoff.

---

## 9. Hidden / disabled features *[statically established]*
Exist in firmware, not in the consumer UI. Detail:
`interfaces-branch/findings/disabled_features_findings.md`.
- **SR Bulb** — in-body Shake Reduction during Bulb exposures (`SR_BULB`, selector 0xf). Proof
  the main CPU *can* keep HW SR engaged in a mode where it's normally off.
- **AF F2.8 Disable / Only** — f/2.8 high-precision AF-sensor control (selectors 0x11/0x12).
- **DEBUG MODE** — firmware-wide behavior flag (`0xc000468c`, ~31 sites).
- **Region code 0–5** — settable; downstream effect unknown in this image (no PAL/NTSC gate found).
- **CAMERA LOG DISP** — read-only; shutter count (TOTAL COUNT) etc. (safe, useful).

**Shake Reduction in video (investigated, parked):** HW SR runs on a dedicated **SRIC** with its
**own firmware** (`DETECTED SR F/W FILE`, `SRIC In/Out`), sub-CPU-owned, cached as
`ShakeReductionInformationData` (receiver `0x10495dc4`, field `+0x1b4`). The movie
controller/config references SR info/control **zero times** — no clean "movie disables SR" gate —
and the SR *behavior* lives in the unseen SRIC firmware, plus sensor-shift travel limits make
continuous-video SR fundamentally hard. Low-ROI; parked.

---

## 10. Observation channels & SD telemetry

Ranked, all read-only:

1. **SD card — best hardware-free channel.** `C:` = the SD card. A service logging engine
   (`0x1050fxxx`; filename dispatcher `0x1050f0ac`; stdio-like layer `0x106ee51a`) writes
   diagnostic files. In **dev mode** (`DEVELOP.MOD`) the camera dumps:
   - **`AeDa####.TXT`** — full AE/imaging state: `[Current]/[Next] Gain/ExpUs`, `[Basic]
     BasicGain`, `[IsoGain]`, `[FlickerExpUs]`, a **32×32×5-ch (Y/R/Gr/Gb/B) metering grid**,
     the `[Ev] iBv8/iAv8/iTv8/iXv8/iSv8/iLogMag8` APEX breakdown, sensor temp, lens focal/
     distance/vignetting, AWB R/B gains, AF/face/track. (Tool `aeda_viz.py` reconstructs a scene
     thumbnail + luminance heatmap from the grid — see §13.)
   - **`SYSPARAM.TXT`** (current params), **`Ref####.TXT`** (card write-speed), defect maps,
     AF/AE calibration, reference frames, raw sensor dumps.
   - **Dump trigger (confirmed):** `[STORE_LVAE] 1@` + boot → LV → wait → half-press → **capture
     one photo** → exit → power off. This also proves SYSPARAM is re-read on that sequence.
   - **DEBUG MODE** toggle (menu `0x10245f40`, flag `0xc000468c`). The service file-logger is
     reached only via the service/factory state machine (C++ virtual dispatch, entry
     `0x105145ba`, vt `0x1078c5bc` slot 8) — **not** AUTORUN-`$`-reachable.
2. **PTP/MTP over USB** — `GetDeviceInfo`/`GetStorageInfo`/`GetDevicePropValue` via libgphoto2
   return device/firmware/property telemetry today, no gate, no hardware.
3. **AUTORUN `$` script** — make the camera draw/act (battery dashboards, state queries). §5.
4. **UART console** — richest payload (boot + asserts + all printf) but output-only and needs a
   physical probe (§11).

---

## 11. External interfaces *[statically established]*
Headline per connector — full writeups in `interfaces-branch/findings/`.

- **USB** — standard device: Mass-Storage BOT/SCSI (CBW "USBC", parser `0x105f219e`) + PTP/MTP
  (`PtpFileService 0x105f694c`, `MTPClassDriver 0x10601ef2`). Model id `0x00012f70` @
  `0x10000014`. **Correction:** "PC DEBUG"/"PC VENDOR" are **display labels** (bits 9/10 of an
  11-bit visibility mask drawn by C++ object `0x105ea6ea`), *not* USB personalities — the old
  "USB mode" reading was an FR `lsl2` decode error. **No USB path into the script engine.** Real
  vendor surface, if any = SCSI CDB + PTP/MTP dispatch (vtable). Practical comms today =
  PkTriggerCord / libgphoto2 PTP. `findings/usb_findings.md`.
- **Debug UART console** — real async UART at FR I/O bank `0x60` (TX `0x64`, status `0x6C`, baud
  reload `0x66`=`0x2BE`); putchar `0x101f5a5c`, init `0x101f5a02`, printf `0x101f5ac6` (225
  callers), assert printer `0x101f5b10`. Console init unconditional at boot (`0x104821a8`),
  emission ungated. **Correction:** **OUTPUT-ONLY — no RX/monitor shell.** Which package ball is
  TXD is a datasheet/PCB fact (probe **TP-CAND-01**; baud ~9600 if PCLK≈108 MHz).
  `findings/uart_debug_console_findings.md`.
- **Battery grip** — power + analog battery A/D (`0x10492f90…`) + discrete switches paralleled
  onto body inputs. No bidirectional digital line. `findings/grip_findings.md`.
- **Hot shoe / P-TTL** — 27-message protocol logically, but sub-CPU-owned (no main-CPU MMIO).
  `findings/hotshoe_findings.md`.
- **PC-sync / wired+IR remote** — simple trigger/contact lines, no comms (negative).
  `findings/pcsync_remote_findings.md`.
- **Lens mount** — capable bidirectional bus (can R/W lens-CPU firmware), sub-CPU-owned; main CPU
  reads cached image only. `findings/lens_mount_findings.md`.

---

## 12. Display, graphics pipeline & the power-off hang

**Display** *[statically established]*: buffers getter A `0x104ac144` = `*(*(disp+0xc4)+0x40)`,
getter B `0x104ac14e` = `*(*(disp+0xc0)+0x40)`; text adapter `0x105dad76` → draw `0x10483544`.
Buffer setup `0x104AD92A` (640×480 mode2 / 720-wide mode7); overlay is **1-byte-per-pixel**,
stride = width. Hardware: planar **Y/Cb/Cr 4:2:0** regs `0x40040018/1c/20`, overlay byte-addr
reg `0x400400c8` (`CLcdDmaDriver`), enable/disable via reg `0x40040004` (`(old|req)&0x8c88` /
`&~req`). Completion events: display `+0x260` bitmask (`0x80000026/27/28`), waits `0x104AF9FA`/
`0x104AFA6C`/`0x104AFADE`, listener `0x104A8E3C`. Display on/off (`$11,0,…`) = `0x104A8FF4`(off)/
`0x104A8F0E`(on); text pixels **survive** PAUSE but are cleared only at EXIT (overlay fill with
byte `0x7F`, `0x1060C756`→`0x104B05B4`). Detail: the earlier display notes (not published).

**Power-off hang** *[physically-verified + root-caused]*. Turning the power switch OFF while an
AUTORUN script that issued `$0,9,1,3` (→ primary0 + secondary2, Live View active) is running
**deterministically hangs** (frozen frame; battery-pull to recover). Root cause: power-off
force-stops primary0 mid-display-present; the present (`0x10348974` → `0x102D2306` →
`0x104A96E4`) holds `display+0x268` across an **infinite** completion wait (`display+0x260` bit
`0x10`; `*0x106F1438 = -1`) that never arrives while primary0 is stopping, so the stop wait
(`0x101F422A`, ∞) hangs. secondary2 (the script) displaced the stock display-coordination
secondary (`0x105EC648`) that normally drains the present safely. **A/B confirmed:** primary3
(no LV) = clean; primary0 (LV) = hang. The stop-wait chain is `0x105E4E46` → `0x101F429C` →
`0x101F422A` (mask `0x50`, timeout `-1`). Several tidy alternative theories were **refuted**
along the way (script-strands-+0x268; primary0+secondary2 pairing; transition-worker block;
config1 pointer-clear) — the hang is specifically primary0's present holding `+0x268` across an
infinite completion wait, not the script task itself. **Workaround:** always clean-**EXIT** the
script before flipping the power switch. Detail:
`outputs/K5II_deterministic_shutdown_hang_status.md`, memory `k5ii-poweroff-hang-primary0-liveview.md`.

---

## 13. Decoded graphics assets

All decoded from ROM resources to PNG; copied into `assets/`.

### 13.1 Font *[statically established]*
Glyph table `0x100F63B0` (index char−0x20), data `0x100F654C`, blitter `0x104835CA`; **24 wide ×
48 tall, 2-bit/px MSB, 4 gray levels**; chars 0x20–0x86. Codes **0x7F–0x86 (127–134) = 8 symbol
glyphs** (corner brackets, dots, a fill block) — the only non-alphanumeric glyphs a `$11` text
draw can place. Size is hardcoded (bounds what any script overlay can look like).

![Font specimen](assets/graphics/K5II_font_specimen.png)
![Symbol glyphs 127–134](assets/graphics/K5II_font_symbols_127-134.png)

### 13.2 UI icons *[statically established]*
Descriptor table `0x10100008` (20 B/entry), source `0x10103E78`; 2-stage decode. **794 icons,
native-UI only — NOT script-drawable.** Full set in `assets/graphics/icons/` (794 PNGs);
grouped montages by icon size in `assets/graphics/`:

![48×48 icon montage (144 icons)](assets/graphics/montage_48x48_144icons.png)
![64×48 icon montage (175 icons)](assets/graphics/montage_64x48_175icons.png)
![96×48 icon montage (93 icons)](assets/graphics/montage_96x48_93icons.png)
![48×32 icon montage (50 icons)](assets/graphics/montage_48x32_50icons.png)

(Other sizes: `montage_<W>x<H>_<n>icons.png` — 16×32 … 352×48, see `assets/graphics/`.)

### 13.3 Battery icons *[statically established + physically cross-checked]*
The battery level indicator resources, decoded with a manifest
(`assets/battery_icons/K5II_battery_icon_manifest.json`): levels 1–5 (icon ids 1A7→1A3).

![Battery icons grayscale](assets/battery_icons/K5II_battery_icons_grayscale.png)

### 13.4 AEDA scene reconstructions
From `AeDa####.TXT` metering dumps, `aeda_viz.py` rebuilds the 32×32 luminance grid into a
viewable scene thumbnail + heatmap — proving the dumps carry real imaging telemetry:

![AEDA 5864 scene](assets/aeda_scenes/AEDA5864_scene.png)
![AEDA 5864 luminance heatmap](assets/aeda_scenes/AEDA5864_Yheat.png)

(More: `assets/aeda_scenes/AEDA586{4,5,6,7}_{scene,Yheat}.png`.)

---

## 14. Firmware authentication & brick posture *[statically established]*
**Packaging reconstruction — ✅ VERIFIED byte-for-byte (2026-10-21, M1.1).** The update file's
obfuscation is a **symmetric XOR cipher** (`ptxfwtool` `mangle_blocks`: each 32-bit word XOR'd
with `fullkey[i]-offset`, key derived from an IV in the *preserved* header), so it's an
**involution — encode = decode**. Decode `fwdc216b.bin` → re-encode → reproduced the original
**byte-identical** (`897082d3…`, `cmp` = 0 diffs); three independent decoders agree on the decoded
SHA `c551371f…`. Layout: preserved header `0x0–0x100` → XOR'd main `0x100–0xa00000` → preserved
2nd header → XOR'd 2nd region `0xa00100–0xa80000` → preserved tail `0xa80000–0xac0000`. **No
checksum in the packaging layer.** So the container is fully reproducible — understanding the
format is settled; whether a *modified* image boots is a separate, still-open question (bootloader
is outside the image).

The updater (`C:\KB536[/C/S/B].BIN` / `FWDC216*.BIN` path, entry `0x104b3b56`) is **NOT signed**
(no SHA/MD5/CRC32/AES constants or strings anywhere). **M1.2 CORRECTION (2026-10-21): there is NO
additive/sum checksum in the pre-flash path** — the earlier "`{SUM` checksum `@0x108308e2`" was a
**red herring** (that address is an unreferenced data blob that merely starts with the ASCII
"{SUM"; 0 xrefs). The camera's **pre-flash acceptance is purely STRUCTURAL** (validator
`0x104b4e56`, fail → msg `0x101f705c`): (1) length `0xac0000`; (2) header model id `0x00012f70`
@0x14; (3) version `0x0104` @0x1c; (4) region-end markers `0xa55a5aa5` @`0x7ffffc` and `0x9ffffc`;
(5) region re-stamp `00012f70 0104150c` @`0x800000`; plus the filename→region map (`0x104b6814`,
fail → msg `0x101f7032`). The **only content-integrity check is the POST-FLASH readback-verify**
(compares programmed flash to the staged image) — it confirms the *write* succeeded, not
legitimacy, and can't run offline. ⇒ **A tampered body with intact header+markers passes every
pre-flash check** (demonstrated). Offline validator: `tools/k5ii_fw.py` (`validate`/`tamper`/
`selftest`/`decode`/`header`) — pure-Python, reproduces the pre-flash verdict. **Program-loop
check CLOSED (2026-10-21):** the per-block flash loop `0x104b4868` does erase → program
(`0x104b569a`) → readback-verify (`0x104b585c`, source address computed from the staged base
`[0xc0004564]`); it carries **no running checksum** and the verify is **self-referential** (flash
== staged RAM, not a stored digest). ⇒ **NO content-integrity gate anywhere in the update path** —
structural pre-flash + self-referential readback only; a tampered-but-correctly-written image
passes both. The updater is not a content barrier. Filename→region map `0x104b6814`: `KB536`→`0xa00000`, `S`→`0x540000`,
`B`→`0xa80000`, `C`→`0x500000`; staged into framebuffer RAM `0x00b40000`; reflash is
main-app-only. `CRE_RECOVERY_FW` = dev-menu item `0x29` (`0x10610ca8`, flash `0x1058f8b8`/
`0x1058f924`). Consequence: favor reversible RAM/SYSPARAM mods; do **not** attempt
custom-firmware flashing or the persistent-flash service ops.

**M1.3 — startup-verification analysis (2026-10-21).** The update package is **THREE images**:
(1) the **main FR app** `0x0–0xa00000` (runtime `0x10000000`) — which carries a **big-endian
sum-to-zero integrity checksum over `0x0–0xa00000`** (verified `=0x0` exactly; deliberate,
non-cryptographic → **reproducible**; the *updater* doesn't check it, so it's a boot-time/
self-test gate); (2) a **2nd low-based FR image** `0xa00000–0xa80000` with its own "PENTAX K-5II"
header (image index 1, runtime base ~`0x0`) — a separate, **analyzable** FR program (code + curve
tables + `<< Assertion failed >>`, no verify strings; stored per-image word `d3f15cd3`) — which
**refines the old "bootloader is entirely outside the image" claim**; (3) a **high-entropy packed
tail** `0xa80000–0xac0000` (separately flashable "B", likely sub-CPU/SR-IC firmware in a foreign
format — opaque). **The entire integrity model we can see is non-cryptographic** (sum-to-zero +
`a55a5aa5` markers + stored word; zero crypto primitives anywhere) → a modified image that keeps
the structure and re-zeros its checksum satisfies every observable check. **Still unprovable:** a
further check in the **on-chip power-on reset ROM** (not in this package) — unlikely given no
crypto anywhere, but genuinely unseeable — and the packed tail's contents. **Net:** "will modified
firmware boot?" = probable-but-unproven, uncertainty now narrowed to on-chip ROM + the tail.
**Recovery-from-brick remains unproven.**

**Extension feasibility** (where custom code would stand): a custom extension is a research
project, not available today. The K-30 **PHDK** reached native execution — but on **ARM**, not FR,
so it doesn't port. No K-5 II code loader has been demonstrated. The strongest runtime-observation
lead is **USB** (PkTriggerCord lists the K-5 II, model `0x12f70`, 444-byte status), though it has
a Linux-only transport (`SG_IO`) and `pslr_connect` isn't passive. Detail:
`interfaces-branch/findings/K5II_firmware_authentication_*`,
`outputs/K5II_firmware_authentication_findings.md`, `outputs/K5II_extension_feasibility.md`,
memory `k5ii-firmware-auth.md`.

---

## 15. Open questions & roadmap

**Resolved (2026-10-21):** the LV/video gain-source trace is done (§7.4) — applied gain is
AE-computed (`0x106792b2` → sensor via `0x104965b2`/`0x10493972`); `LV_FIXED_GAIN` is on the
path but gated (`0x104f786e`) + clamped (`r10<<13`) in movie; no un-gated writable field feeds
it. Forcing video ISO = firmware patch. Only dynamic-confirmation items remain (gate semantics,
per-mode clamp value).

**Top untested reversible levers (⭐):**
- `LIVEVIEW_TEMPERATURE_FREE` (+0x179) — disable LV/video thermal cutoff → **longer record time**
  (highest shooting value left). **Pre-test static check (2026-10-21) is strongly encouraging:**
  syntax confirmed (boolean → `+0x179`, parser `0x104a77f4`); the field is genuinely **read**
  (getter `0x1048b6f0`, caller `0x105eb382`) — unlike the dead CIS gain words; and the caller's
  logic is `if flag set → branch PAST the temperature-handling block` (skips the `0x1062db88`
  call). I.e. setting it to 1 bypasses a temperature-triggered action. Test file:
  `K5II_temp_free_recordtime.TXT`. (Caveat: can't statically prove this is *the* video
  record-time cutoff vs a thermal warning; needs a real warm-camera test.)
  **PRACTICAL VERDICT (2026-10-21): moot on this body.** The owner has never seen the thermal
  warning in ~200k frames + summer video — a chunky weather-sealed DSLR sinks heat far better
  than a mirrorless/compact, so the cutoff this lever defeats essentially never fires. The real
  clip limiter is the hard **4 GB / ~25-min container cap** (hard-coded, firmware-only). So this
  is a confirmed-live lever for a non-problem; not worth a test run. Movie-pipeline reversible
  potential is exhausted.
- `ENABLE_SVD_1EV_UP` — +1 EV headroom.
- `CIS_READOUT_UPSIDEDOWN` — sensor/image flip.
- `ENABLE_SUPER_HIGH_ISO_NR`, the DA/DAC tone cluster (per-field consumption work).

**Open static:** (a) identity of the `0x6A014xxx` transfer engine + device table `0x6a012758`
(SD/flash vs inter-CPU F/W loader); (b) the 2nd package region + tail role; (c) per-field
*consumer* mapping for the ⭐ SYSPARAM params.

**Open physical:** which package ball is the UART TXD pin (probe TP-CAND-01); real baud.

**Native (no-card) alternative to the exposure lock:** the community USER-mode + AE-L trick —
set a USER mode to **Av**, set exposure, press **AE-L**, switch to movie with the lock on (in M,
hold AE-L while switching). Lens needs A-series+ mount. Caveat: community-reported, lock can
drift / is cancelled by mode actions. The SYSPARAM freeze (§7.1) is the robust version.

---

## 16. File, tool & asset index

**Master docs (`docs/`):**
- **`K5II_MASTER.md`** — this document (the one place).
- `K5II_MASTER_REFERENCE.md` — prior technical synthesis (absorbed here).
- `K5II_MOD_GUIDE.md` — prior field guide / SYSPARAM catalog (absorbed here).
- `K5II_*.TXT` — ready-to-use SYSPARAM test files (exposure lock, gain ladder, CIS, dumps).

**`interfaces-branch/`** — `findings/*.md` (usb, uart, soc, sd_debug, grip, hotshoe, lens,
pcsync, disabled_features, lv_ae_freeze), `evidence/*.txt`, `tools/` (`fr_subset.py` decoder,
`dis.py`, `resolve.py` vtable/fn-table resolver, `tracer.py`, `xref_imm.py`, `rcall.py`,
`scan_lowio.py`, `mmio_in_func.py`, `mmio_in_range.py`, `regscan.py`, `grange.py`,
`find_ldi32.py`, `strings_off.py`; `k5ii.rom`).

**`pcb-atlas/`** — `ATLAS.md` and `notes/*.md` with source links (third-party photos and the K-7 parts-list PDF are not included).

**`assets/`** — not published (graphics extracted from the firmware); the decoders regenerate them from your own ROM.

**Analysis ROM (not included):** decode your own copy of the official update file to `tools/k5ii.rom` (runtime = offset + `0x10000000`).


---

## 17. Changelog
- **Early phase:** ROM decode + identity; FR ISA/ABI + C++ vtable
  layout; AUTORUN `$` engine (25 commands); battery dashboard + battery-icon decode; display
  pipeline + power-off hang root-caused; font + 794 icons decoded; firmware reference + auth.
- **Interfaces branch:** all six external interfaces characterized (USB, UART, grip, hotshoe,
  PC-sync, lens) with the USB + UART corrections; SoC family; two-processor + CPUCOM; PCB atlas;
  SD-debug machinery; `resolve.py` vtable resolver.
- **2026-10-20:** Manual video exposure confirmed (locked shutter+gain). Movie pipeline mapped
  (MJPEG/AVI, resolution LUT, readout modes, fps, MJPEG quality) — all non-exposure levers found
  hard-coded or throughput-capped. 60-param SYSPARAM catalog decoded. DA_TONE_FLAT &
  DISABLE_BAYER_ALL_FILTER tested (no visible effect). AeDa dump trigger (`STORE_LVAE`) +
  procedure confirmed.
- **2026-10-21:** ISO↔gain scale solved (gain≈ISO×87.5 via APEX `iSv8`), then the harder truth:
  `LV_FIXED_GAIN` and `CIS_DIRECT_GAIN` **values do not set video gain** (confirmed on
  recordings) — SYSPARAM freezes exposure but can't pick the level. Googled + documented the
  native USER-mode AE-L video trick. **Gain-source trace completed** — applied video gain is
  AE-computed + gated/clamped; `LV_FIXED_GAIN` is on the path but neutralized in movie; firmware
  patch only (§7.4). This master document compiled from both synthesis docs + a digest of the
  ~61 early findings.
