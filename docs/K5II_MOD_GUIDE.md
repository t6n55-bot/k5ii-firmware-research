# Pentax K-5 II (fw 1.04) — Modding Field Guide  🔧📷

**Living document** — updated as we go. Practical, community-oriented companion to the
technical deep-dives. Goal: revive Pentax firmware modding with **reversible, no-risk**
mods the camera's own firmware already supports. For deep internals see
`K5II_MASTER_REFERENCE.md` and `interfaces-branch/findings/`.

> ⚠️ **Safety first.** This body has **no confirmed brick-recovery** (the bootloader
> isn't in the update image, and the updater is checksum-only, not signed — see
> `interfaces-branch/findings/K5II_firmware_authentication_*`). So: **favor reversible
> RAM/SYSPARAM mods; never run the persistent-flash service ops** (lens-FW write, ROM
> STORE, CRE_RECOVERY_FW, RELEASE AGING, calibration SD=>CAMERA, media/user clears).
> Everything marked ✅ below is reversible (power-cycle / card edit undoes it).

---

## 0. Getting in: Development / Test mode
- **Enable dev mode:** place an **empty `DEVELOP.MOD`** file on the SD-card root. (The
  bootloader checks for it; not in the main ROM.) This unhides a **TEST MODE** menu tab
  between the Format page and Custom 1.
- **TEST MODE menu items:** Capture system test, AF (Area) test, String disp test,
  **Icon Test** (shows the UI icon library), **DEBUG MODE DISABLE** (exit). The display
  tests (Icon/String) are harmless; capture/AF touch hardware — be gentle.
- **Two config channels** the firmware reads from the card:
  - `C:\SYSPARAM.TXT` — engineering params, `[NAME] value@` lines (trailing `@` required).
    Read into RAM at boot/LV entry. **Reversible.**
  - `C:\<8digits>.<3digits>` service-script (e.g. `00077680.536` = `[SCRIPT_EN_MODE EN]`).
  - `C:\AUTORUN.536` — the `$`-command AUTORUN script interpreter (overlays, state, queries).

---

## 1. ✅ CONFIRMED MOD — Manual VIDEO exposure (lock LV/movie AE)
The headline result: the K-5 II shipped with **no manual movie exposure**; this unlocks
a fixed, manual exposure for Live View *and* video. Plain `C:\SYSPARAM.TXT`, both lines:
```
[LV_INTEG_TIME] 10000@      ; shutter in MICROSECONDS (10000 = 1/100s)
[LV_FIXED_GAIN] 65536@      ; gain — see ISO table below (65536 = ISO 100 base)
```
- **Lock needs BOTH** shutter and gain. `LV_INTEG_TIME` alone fails (AE rides gain instead).
- Shutter table (µs): 1/50=`20000`, 1/60=`16667`, **1/100=`10000`**, 1/120=`8333`, 1/125=`8000`, 1/30=`33333`.
- **ISO ↔ gain** — SOLVED from AeDa dumps (2026-10-20): **gain ≈ ISO × 87.5**
  (`BasicGain 8752` = ISO 100). Cross-checked against the APEX `iSv8` field on two real frames:
  frame A gain 11648 / iSv8 43 (Sv 5.375 → ISO ~130) and frame B gain 158048 / iSv8 73
  (Sv 9.125 → ISO ~1740) both give gain/ISO ≈ 90. Table:
  | ISO | 100 | 200 | 400 | 800 | 1600 | 3200 | 6400 |
  |---|---|---|---|---|---|---|---|
  | gain | 8752 | 17504 | 35008 | 70016 | 140032 | 280064 | 560128 |
  **CEILING:** the AE itself used gain up to **158048** (≈ ISO 1800), so values to ~158k are
  valid; `131072`, `1310720`, `10485760` all rendered the SAME because 131072 sits just under
  the clamp and the huge values clamp down to it (all within a fraction of a stop). Whether the
  fixed-gain path reaches ISO 3200 (`280064`) above the AE's own ~1800 max is UNTESTED — a
  dark-scene `280064` shot would settle it. (Earlier `gain=ISO×819` table was wrong, retracted.
  To spread brightness visibly, test across the FULL range — 8752 / 35008 / 70016 / 140032 —
  not clustered near the top as the first tests were.)
- **Flicker:** pick a shutter that's a whole multiple of the light's flicker period —
  **1/100 (10000) is flicker-free under 50 Hz mains; 1/120 (8333) under 60 Hz.** Or use the
  camera's own anti-flicker values from an `AeDa` dump (`[FlickerExpUs]`).
- **White balance** is separate (AWB) — set a **manual WB** in the normal menu to lock it too.
- **Reversible:** RAM-only, power-cycle clears it. `KILL_LV_AE` is NOT needed (it's a 1-frame
  kick, not a lock). **Not** adjustable live/on-the-go (that needs a firmware patch — out of
  scope); it's **fixed per setup** (edit card + re-enter LV to change). Detail:
  `interfaces-branch/findings/lv_ae_freeze_findings.md`.

---

## 2. Hidden / disabled features (service-mode toggles)
Exist in firmware, not in the consumer UI. Detail: `interfaces-branch/findings/disabled_features_findings.md`.
- **SR Bulb** — in-body Shake Reduction during Bulb exposures (`SR_BULB`, param selector 0xf).
- **AF F2.8 Disable / Only** — f/2.8 high-precision AF-sensor control (selectors 0x11/0x12).
- **DEBUG MODE** — firmware-wide behavior flag (`0xc000468c`, ~31 sites).
- **Region code 0–5** — settable; downstream effect unknown in this image (no PAL/NTSC gate found).
- **CAMERA LOG DISP** — read-only; shows shutter count (TOTAL COUNT), etc. (safe, useful).
- (Status: existence statically established; exact enable path per-feature still being documented.)

---

## 3. Telemetry you can read off the card
In dev/test mode the camera dumps diagnostics to the SD root (readable text):
- **`AeDa####.TXT`** — full AE/imaging state: exposure, gain, a 32×32×5-ch metering grid,
  sensor temp, lens info, AWB gains, AF/face/track. (Tool: `outputs/k5ii_aeda/aeda_viz` reconstructs a scene thumbnail from it.)
- **`SYSPARAM.TXT`** — current engineering params. **`Ref####.TXT`** — card write-speed.

---

## 4. Movie pipeline  🎬  *(skeleton mapped — specific knobs next)*
**Format:** Motion-JPEG (MJPG) in an **AVI/RIFF** container.
- Muxer header template `0x107a1d30` (`RIFF…AVI…vids mjpg MJPG…auds…idx1`); **AVI header
  builder `0x106253de`** — reads dims/rates from a movie-config object (`obj+0x14` →
  sub-fields `+0x58`/`+0x60`) and byte-swaps them to little-endian for the AVI header.
- **HW drivers:** `CVideoCoreDriver`, `CVideoDmaDriver`; `MovieDigitalFilterParamServer`.

**Resolution lookup table `0x104ffae0`** — a size-code → (width via `sth @r6`, height)
switch. Decoded pairs (incl. sizes *larger* than 1080p, likely sensor/crop modes):

| W×H | note |
|---|---|
| 3584×2016, 3072×1728, 2560×1440, 2048×1152 | large (sensor/oversample) |
| **1920×1088 / 1920×1080** | 1080p movie (1088 = 16-aligned pad) |
| 1536×864 | — |
| **1280×720** | 720p movie |
| 1024×576, **640×352** | small movie |

**Movie controller `~0x10420800+`** — logs `MOVIE START`(`0x10420838`) / `STOP`(`0x10420840`)
/ `FORCE MOVIE END`(`0x1042089c`) via an event→string dispatcher at `0x104208b2`; it also
logs `AE LOCK` state (ties to §1 exposure lock — video exposure IS the LV AE).

**Telemetry:** `C:\LvGn####.txt` = per-frame LV gain dump (sibling of `AeDa`). LV preview
frame interval `20000µs` (50 fps) at `0x10553fda`.

**Resolution — two very different answers:**
- **Bigger OUTPUT size (e.g. 1440p):** movie dims are HARD-CODED (`0x1054b4xx`: 1280×720 /
  1920×1080 from a mode index); **no settable size param.** Pushing it = firmware patch +
  HW-limited (readout rate / MJPEG encoder / DMA / card). Not a reversible mod. (The
  general readout LUT `0x104ffae0` does hold sizes up to full-sensor 4928×3264, but those
  are camera-wide readout codes, not reachable movie modes.)
- **Better DETAIL via READOUT MODE (the promising angle):** video runs in
  **`ESensorMode = 0` (HBin = horizontal binning)** — halves H-resolution to hit 25 fps.
  Modes `1 (HFul = full readout)` / `2 (9Mix)` exist. **`LV_MODE`** (SYSPARAM, parse
  `0x104a6df6` → fields `+0x119`/`+0x11c`) and **`ENABLE_ROLLING_CAPTURE`** (`0x104a6e78`)
  are REVERSIBLE params that may steer the readout. UNPROVEN that `LV_MODE` reaches
  `ESensorMode` (readout chosen deep in the sensor driver); HFul may not sustain 25 fps.
  **TESTED 2026-10-20 — confirmed but dead-end:** `LV_MODE 1`/`2` DO switch the readout
  (video briefly went sharp, then collapsed; files 10× bigger / slow save; `0`=HBin works).
  So HFul/9Mix produce real detail but the MJPEG encoder + card write **can't sustain the
  data rate** → buffer fills → degrades. Hard throughput limit, not firmware. Only escape
  would be a much lower frame rate (not easily settable). Readout-detail mod = not viable.

**Frame rate — no clean lever (checked 2026-10-20).** The frame period is `[Vsync time us]`
(`0x107ba860`, *reported* in the LvGn/AeDa dump at `0x10639c5e`) but there's **no settable
fps/Vsync SYSPARAM param** — frame period is derived from the sensor readout timing. So the
"lower fps to afford HFul" rescue isn't reachable reversibly. (Observed: with HFul, the
space-based remaining-time counter drops ~3× faster = ~3× data rate — not a clock bug.)
Raw sensor-timing params exist (`CHANGE_CIS_AD_TIMING`, `SET_CIS_STILL_HD_CYCLE`) but are
still-oriented and risky to poke. **HFul-sharp-video = capped (throughput), confirmed.**

**MJPEG quality — mapped, no reversible lever (checked 2026-10-20).** Encoder quality =
JPEG scale of the standard base quant table (`0x1078da20`) via scaler `0x10521326`
(`scaled = base×scale/100`, clamp 1–255 → `0x1078da60`; scaler ← `0x10520bb2`). The scale
value = movie-config field **`+0x20`**; **no MJPEG-quality SYSPARAM param exists**, so
raising it = firmware patch (out of scope) — AND it's throughput-capped like HFul (higher
Q = bigger frames = card-write wall). Record-time limit — deprioritized.

**Movie-pipeline summary:** the one REVERSIBLE win is the exposure lock (§1). Resolution,
detail (HFul), fps, and MJPEG quality are all either hard-coded (patch) or card-bitrate-
capped. Movie-pipeline reversible-mod potential is essentially exhausted.

## 6. SYSPARAM param catalog — **60 params decoded**
All parsed in the `0x104a6xxx`–`0x104a7xxx` reader → stored to the AE RAM object
(`0xc005c868`, **reversible** / power-cycle clears). Syntax `[NAME] value@`. `+0xNN` = the
object field it writes (flag = boolean present; val = 32-bit value; val16 = halfword).
✅ = physically confirmed. ⭐ = high-interest untested lever. Mapper:
`tools/` ad-hoc (param→field via parser scan).

**LV live exposure** (§1): ✅`LV_INTEG_TIME` +0x20/+0xa0 (shutter µs) · ✅`LV_FIXED_GAIN`
+0x2c/+0xa4 (gain) · ✅`LV_MODE` +0x119 (readout 0=HBin/1=HFul/2=9Mix; 1/2 break video) ·
`KILL_LV_AE` +0x154/+0x158 (1-frame kick) · `LV_SVR_SHR_SETTING` +0x21/+0x9a/+0x9c ·
`LV_INVALID_OFFSET_V` · `LV_DEBUG_SW` · `STORE_LVAE`
**Thermal:** ⭐`LIVEVIEW_TEMPERATURE_FREE` +0x179 (likely disables LV/video thermal cutoff → longer record)
**Sensor gain:** ⭐`CIS_DIRECT_GAIN` +0x58/+0x60/+0x64/+0x68 · `DIRECT_GAIN` +0x58/+0x5c/+0x70
**Readout/capture mode:** `ENABLE_ROLLING_CAPTURE` +0x121 · `ENABLE_ROLLING_STILL`
+0x124/+0x150 · `ENABLE_STILL_WINDOW_MODE` +0x141/+0x142 · `CAPTURE_ALL_PIXEL` ·
`CAPTURE_ALL_PIXEL_V` · `CIS_READOUT_UPSIDEDOWN`
**Sensor timing:** `CHANGE_CIS_AD_TIMING` +0x174/+0x175 · `SET_CIS_STILL_HD_CYCLE` +0x17a/+0x17c ·
`CIS_SELECT_OFF` · `CIS_CLAMP_OFF` · `CIS_STILL_BLACK_DUMMY` +0x163
**Corrections (disable):** `DISABLE_H_SHADING_CORR` +0x128 · `DISABLE_V_SHADING_CORR` ·
`ENABLE_V_SHADING_COEF_FIXED` +0x148 · `DISABLE_SUBSTRACT_OB` · `DISABLE_ACT_OB_CORRECT` ·
`ENABLE_FORCE_ACT_OB_CORRECT` · `ENABLE_SET_ADDTIONAL_OB` +0x131 · ⭐`DISABLE_BAYER_ALL_FILTER`
**Dark-frame / DFS:** `ENABLE_DARK_FRAME_TV_RATIO` +0x12c · `ENABLE_STORE_DFS_FRAME` ·
`ENABLE_SET_ADD_DFS_OFFSET` +0x140
**Noise / ISO / gain:** ⭐`ENABLE_SUPER_HIGH_ISO_NR` · ⭐`ENABLE_SVD_1EV_UP` (+1EV) ·
`DIS_ISO_ADJ_GAIN` · `DIS_RGB_ADJ_GAIN` · `DISABLE_CIS_GAIN_DOWN` · `ENABLE_SET_CIS_GAIN_DOWN`
+0x13c · `ENABLE_SET_FLAVOR_OFFSET` +0x134
**Black level / clamp:** `SET_STILL_CLAMP_LEVEL` +0x166 · `SET_STILL_CLAMP_AREA` +0x16a/+0x16c
**Shutter / release:** `WAIT_CLOSING_CURTAIN` · `ENABLE_DUMMY_RELEASE` · `DISABLE_BULB_ALG`
**DA/DAC (tone):** `DA_PARAM` +0x101/+0x102 · `DAC_PARAM` +0x106/+0x108 · `DA_TONE_FLAT` ·
`DA_DIS_DAC_CORRECT` · `DAC_DUMP` · `DAC_STORE_IMG` · `DAC_DEBUG_MODE_BREAK` +0x58
**SR:** `ENABLE_SR_TRIGGER_26KHZ` +0x17e · `ENABLE_SR_EVALUATION` +0x24
**Debug/test:** `TESE0` +0x17f · `TESE1` +0x184 · `TESE2` +0x18c · `ENABLE_PHASE_CTL_GUI` ·
`ENABLE_RELEASE_LAP_TIME_DISPLAY` · `STORE_CAF`

*(Names are descriptive; field offsets established from the parser. What each field CONSUMES
is per-field work; the ⭐ ones are the next test targets — all reversible, so empirically safe.)*

---

## 5. Shake Reduction (SR) — hardware (sensor-shift) vs video  *(investigating)*
Goal: use the **hardware sensor-shift SR** (active in photo mode) in **video** instead of
the electronic/digital stabilization.
- **Architecture:** HW SR runs on a **dedicated SR IC ("SRIC")** with its **own firmware**
  (`DETECTED SR F/W FILE`, `UPDATING SR FIRMWARE`, board-test `SRIC In/Out 1/2`). It's
  **sub-CPU-owned**; the main CPU enables/configures it over CPUCOM and caches state as
  **`ShakeReductionInformationData`** (receiver `0x10495dc4`, struct field `+0x1b4`).
- **Reversible SR params (SYSPARAM):** `ENABLE_SR_TRIGGER_26KHZ` (`0x104a787a`),
  `ENABLE_SR_EVALUATION` (`0x104a7b2c`) — likely SR calibration/trigger, not "SR in movie".
- **Precedent:** `SR_BULB` already forces HW SR ON in a normally-SR-off mode (Bulb) — proof
  the main CPU *can* be told to keep SR engaged where it usually isn't. A "SR in movie"
  lever, if it exists, would look similar.
- **Honest challenge:** continuous-video HW SR is fundamentally hard (the sensor-shift unit
  has limited travel → hits its limit / must re-center during a long clip), and the actual
  SR *behavior* lives in the **SRIC firmware (sub-CPU, NOT in this ROM)** — so even if the
  main CPU enables it, whether the SRIC supports a continuous-video mode is unknown from
  here. **Checked 2026-10-20:** the movie controller/config regions reference the SR
  info/control/params **zero times**, and there's no distinct movie-SR code path — so
  there's no clean "movie disables SR" gate to flip; SR engagement is decided diffusely in
  the shared shooting-mode state machine. Combined with the SRIC-firmware-unseen + sensor-
  travel limits, this is **low-ROI** vs other threads. Parked (not a tidy reversible lever).

## 6. Tools (in `interfaces-branch/tools/`)
`resolve.py` (C++ vtable / fn-table / short-call resolver), `dis.py` (FR disassembler),
`tracer.py` (low-I/O access), `xref_imm.py` / `rcall.py` (xrefs), `scan_lowio.py`.
ROM: `work/k5ii_104_deobfuscated.rom`; runtime = file offset + `0x10000000`.

---

## Changelog
- **2026-10-20** — Guide created. Confirmed: manual video exposure (§1). Movie-pipeline
  skeleton mapped (§4): MJPEG/AVI, builder `0x106253de`, **resolution LUT `0x104ffae0`**
  (incl. >1080p sizes), movie controller `0x10420800+`, LvGn telemetry. Resolution: output
  size is hard-coded (no param); readout mode (HBin/HFul/9Mix) is the real detail lever —
  `LV_MODE`/`ENABLE_ROLLING_CAPTURE` are reversible SYSPARAM params to test. Next: prove
  `LV_MODE`→readout, MJPEG quality.
