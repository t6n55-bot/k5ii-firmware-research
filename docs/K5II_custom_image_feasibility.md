# K5II Custom Image Engine / Film Simulation — feasibility report (M4, Phase 1)

> ⚠️ **CORRECTED 2026-12-23.** On the K-5 IIs 1.07 the Custom Image colour matrices and tone curves were found in the **main FR
> ROM**, not in the DSP. The "DSP-resident" statements below are superseded; see `K5IIS_107_CUSTOM_IMAGE_COLOUR_TABLES.md`.
> K-5 II 1.04 is not checked yet. The text below is kept as the original record.

> ⚠️ **CORRECTED BY PHASE 2 (`K5II_custom_image_profile_map.md`, 2026-10-21).** This Phase-1 report
> treated the `0x107bbfe0–0x107bc600` coefficient tables (§3) as the **Custom Image** look operators
> and judged a reversible DA/DAC-SYSPARAM JPEG film-sim feasible. Phase 2 **disproved both**: those
> tables are the **Digital Filter** feature (RTTI `DigitalFilter*` interleaved in that region), *not*
> Custom Image; and DA/DAC is most likely a **calibration/diagnostic** develop path (the marshaller
> forwards only flags, not the DA_PARAM/DAC_PARAM values), which is why `DA_TONE_FLAT` showed no
> visible effect. The Custom Image color science appears **DSP-resident** (packed tail `0xa80000–
> 0xac0000`), out of FR-ROM scope. **Read `K5II_custom_image_profile_map.md` for the corrected map;
> the sections below are retained as the Phase-1 record.**



Offline static RE of the K-5 II (fw 1.04) JPEG image-processing + Custom Image machinery, to
assess **selectable custom film simulations for JPEG while leaving RAW untouched**. Research /
feasibility only — no modified image produced or flashed. 2026-10-21. Reference: `K5II_MASTER.md`.

**Evidence labels:** **VERIFIED** = read directly from the ROM (addresses given) · **HYP** =
inferred/strongly-supported but not byte-proven.

---

## 1. Pipeline & FR-vs-hardware split
**VERIFIED** — the heavy image processing is done by **Milbeaut hardware blocks** that the FR CPU
configures via DMA + coefficient tables, not by per-pixel FR loops. Driver C++ classes:
`CVideoCoreDriver` (`0x107c306c`), `CVideoDmaDriver` (`0x107c31bc`), `CLcdDmaDriver` (`0x107c2f04`);
pipe services `FaceDetectPipeService` (`0x107bb2dc`), `IndexProcessPipeService` (`0x10794fec`),
`TrackObjectPipeService` (`0x107ba3dc`).
**HYP-strong:** demosaic / color-matrix / gamma / resize / JPEG-encode run in the hardware ISP
(full-res JPEG throughput rules out FR per-pixel; the operators are classic ISP-config tables,
§3). **Implication for this project: a custom look is a table/coefficient swap, not expensive
software — exactly the "reuse existing hardware" goal.**

## 2. How Custom Image profiles are selected
**VERIFIED NEGATIVE:** the profile NAMES ("Bright", "Natural", "Reversal Film", "Bleach Bypass",
"Monochrome", "Cross Processing", …) are **not** plaintext in the main ROM — they live in
icon/localized resources. ⇒ profiles are selected by **numeric ID → parameter table**, not by
string lookup. (The exact ID→parameter table is not yet located — see §7.)

## 3. The creative-look engine = the Digital Filter subsystem
**VERIFIED** — a C++ filter family at `0x1064xxxx`: `DigitalFilterBaseMake`,
`DigitalFilterExtractColor` (`0x107bc290`), `DigitalFilterColor` (`0x107c330c`),
`DigitalFilterWaterColor` (`0x107bd374`), `DigitalFilterAfterCare`, … Its **operator tables sit at
`0x107bbf00–0x107bc600`** and are referenced by **94 `ldi:32` sites (82 from the `0x1064xxxx`
filter code)** — confirmed by direct scan. The tables are plain data (dumped + decoded):
- **Convolution kernels** @`0x107bbfe0`/`0x107bbff0` — center `0x0020`/`0x0040` positive, surround
  `0x001c`/`0xffe0` (=−32): sharpening/smoothing 3×3 kernels.
- **Tone / gamma ramp** @`0x107bc000` — monotonic 16-bit `0x0080 0x0090 … 0x0200` (step `0x10`).
- **Color matrices, Q8 fixed-point** @`0x107bc023+` — `0x0100`=1.0 unity diagonal, signed
  off-diagonals (`0x0021`=+33, `0xffdf`=−33; also ±22, ±11): multiple 3×3 RGB matrices.
⇒ **The look operators (matrix + tone curve + kernel) are editable data, not hardcoded logic.**

## 4. Tone / develop config path
**VERIFIED** — the DA/DAC (gradation/tone) subsystem at `0x106bxxxx`/`0x106dxxxx` is
**config-value driven**. Consumer `0x106d9710` marshals config fields into a develop struct —
`[+0x111]` (DA_TONE_FLAT)→`[+0x18]`, `[+0x10c]`→`[+0xc]`, `[+0x112]` (DA_DIS_DAC_CORRECT)→`[+0x10]`,
`[+0x248]`→`[+0x38]` — then calls tone builder `0x106bbc30`. `CImageTuningReferInfo` (`0x107839e4`)
carries AWB/color info into develop. The SYSPARAM tone params (`DA_PARAM` +0x101/+0x102/+0x104,
`DAC_PARAM` +0x106/+0x108/+0x10a) feed this path (all **LIVE** per the §6.1 catalog vet).

## 5. RAW develop & the "RAW untouched" guarantee
**HYP-strong:** PEF/DNG RAW (`0x107944e0`) is the pre-develop sensor data; the in-camera develop
path reuses the same tone/color operators (§3–4) via the shared develop-config struct. A JPEG-only
look is therefore **architecturally consistent with leaving RAW files untouched** — the look is
applied in develop→JPEG, after the RAW is already written.

## 6. Can imaging params come from the SD card?
**VERIFIED — two existing mechanisms:**
- ✅ **Reversible RAM path:** `DA_PARAM`/`DAC_PARAM` SYSPARAM already load develop tone values from
  `C:\SYSPARAM.TXT` into RAM (the DA/DAC cluster). **This is the clean, reversible lever for a JPEG
  look** — no flash write.
- ⚠️ **Persistent/service path:** dev-menu "DSP ADJ DAT SD⇒CAMERA" (`0x107a00d0`) loads DSP
  adjustment data from `C:\KB%03d.ADJ` (`0x107a0060`) — but this is a **persistent-flash
  calibration write** (the dangerous subsystem; out of our reversible boundary). Proves imaging
  params *can* come from SD, but is **not** the safe path.

## 7. Feasibility verdict
- **"RAW untouched, JPEG gets a selectable custom look" — FEASIBLE** by reusing the existing
  hardware operators (color matrix + tone/gamma curve + sat/hue + sharpening kernel). They are
  data tables (§3), the develop pipeline is already config/table-driven (§4), and a **reversible
  RAM SD-load path already exists** (§6, DA/DAC SYSPARAM). Matches the "reuse hardware over
  per-pixel software" priority.
- **Tuning an existing look (matrix/curve/kernel values) — FEASIBLE** as a data edit, modelable in
  the **M2 workbench** and (partly) settable via the DA/DAC SYSPARAM path today.
- **Adding a wholly new UI profile slot — HARDER** (new code/resource, not just data).
- **3D-LUT — approximate, not literal (HYP):** a 3×3 matrix + per-channel tone curves + sat/hue can
  approximate a film-sim's global color behavior (the standard film-sim approximation), not a true
  per-voxel 3D LUT (which would need un-evidenced new hardware config).
- **Cross-firmware compatibility — UNASSESSED.** No newer Pentax/Ricoh firmware structure was
  compared; do **not** assume compatibility.

## 8. Confidence & remaining unknowns
- **VERIFIED:** driver classes; the Digital Filter coefficient tables (`0x107bbfe0–0x107bc600`) +
  94/82 code refs; DA/DAC tone marshalling `0x106d9710`→`0x106bbc30`; SYSPARAM DA/DAC tone path;
  the DSP-ADJ SD mechanism; no plaintext profile names.
- **HYP / not yet traced:** the exact **Custom Image profile parameter table** (ID→sat/hue/
  contrast/sharpness) — likely a develop-config table indexed by profile ID, not yet located; the
  precise **stills ISP MMIO registers** (drivers named, registers not dumped); whether the hardware
  applies a user-supplied matrix+curve atomically per-frame for JPEG.

## 9. Recommended next probes (for a follow-on M4 phase)
1. Trace `0x106bbc30` / `0x106d9710` → the develop-config struct to find the **per-profile
   parameter table** (the ID→operators map).
2. Dump + label the full `0x107bbfe0–0x107bc600` block, mapping each matrix/curve/kernel to a
   filter/profile.
3. Confirm the stills ISP MMIO by xref'ing the develop-config struct into a `Core`/`Dma` driver
   register write.
4. Model a single-matrix/tone-curve edit through the **M2 workbench** (data-region change, same
   length, integrity delta) as the first "custom look" proof-of-analysis.

**Boundary:** research + feasibility only. No modified image assembled, re-encoded, or flashed.
