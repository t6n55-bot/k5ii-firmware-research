# K5II Custom Image processing map (M4 Phase 2)

> ⚠️ **CORRECTED 2026-12-23.** On the K-5 IIs 1.07 the Custom Image colour matrices and tone curves were found in the **main FR
> ROM**, not in the DSP. The "DSP-resident" statements below are superseded; see `K5IIS_107_CUSTOM_IMAGE_COLOUR_TABLES.md`.
> K-5 II 1.04 is not checked yet. The text below is kept as the original record.

Offline static RE tracing the K-5 II (fw 1.04) Custom Image selection → JPEG processing
parameters, and determining whether the Digital Filter tables participate. Research only — no
modified image, no camera write. 2026-10-21. Reference: `K5II_MASTER.md`.

**Labels:** **VERIFIED** = read from ROM (addresses given) · **HYP** = inferred, confidence noted.

> **This phase corrects a Phase-1 assumption.** The coefficient tables at `0x107bbfe0–0x107bc600`
> (color matrices / tone ramp / kernels) are the **Digital Filter** feature, **not** the Custom
> Image look operators as Phase 1 implied. See §1.

## 1. Digital Filter ≠ Custom Image — SEPARATE subsystems — VERIFIED (HIGH)
The `0x1064xxxx` code + `0x107bbfe0–0x107bc600` tables belong to the **"Digital Filter" menu
feature** (Toy Camera, Retro, Water Color, HDR, Monotone, Custom filter…), a distinct feature from
Custom Image. Evidence:
- **RTTI type-name strings interleaved in the table region:** `(DigitalFilterAfterCare)`
  @`0x107bbf64`, `(DigitalFilterBaseMake)` @`0x107bbfc8`, `DigitalFilterCustom` @`0x107bc14d`,
  `DigitalFilterHdr` @`0x107bc2f5`, `DigitalFilterMonotone` @`0x107bc365` (+ Phase-1
  `DigitalFilterColor`/`WaterColor`/`ExtractColor`).
- A **dedicated filter-pipeline constructor** `0x104c7560–0x104c78xx` builds each filter as a member
  at fixed offsets via ctors `0x10649c90`/`0x10649ec8`/`0x1064a494`…, with 153 refs into `0x1064xxxx`
  — a separate filter chain invoked only when a Digital Filter is selected.
- **Consequence:** those matrices/curves/kernels are Digital-Filter-effect operators, **not**
  confirmed Custom Image operators. (Phase-1 correction.)

## 2. Custom Image profile ID → parameter table — NOT in main FR ROM — HYP (medium)
No Custom Image profile-ID → (sat/hue/contrast/sharpness/matrix/curve) table was located in the
main FR ROM:
- Profile names (Bright/Natural/Reversal Film/Bleach Bypass/Monochrome…) are **not plaintext**
  (localized/icon resources) — expected; so selection is by numeric ID. The ID enum/dispatch was
  **not found** in the FR ROM.
- The only color-matrix/tone-curve tables in the image are the **Digital Filter** ones (§1); no
  separate Custom Image operator tables exist in the FR ROM.
- **HYP-strong:** the per-profile Custom Image **color science (matrices + tone curves) is
  DSP/ISP-resident** — in the hardware image-pipe config or the **packed DSP firmware in the
  unanalyzable tail `0xa80000–0xac0000`** (M1.3, foreign/compressed format). The main FR CPU holds
  develop-config *plumbing* and sends a **profile selection + adjustment deltas** to the DSP, rather
  than per-pixel matrices. Consistent with the hardware-ISP architecture (Phase-1) and the absence
  of the tables in FR ROM.

## 3. DA_PARAM / DAC_PARAM parser spec — VERIFIED (HIGH)
Both are **three values** `<enable> <v1> <v2>@`, stored on the AE/develop-config object `0xc005c868`:
| Param | Parser | Fields |
|---|---|---|
| `DA_PARAM` | `0x104a6a90` | `+0x101` enable (byte bool) · `+0x102` v1 (u16 `sth`) · `+0x104` v2 (u16, store handler `0x104a7870`) |
| `DAC_PARAM` | `0x104a6af2` | `+0x106` enable (byte bool) · `+0x108` v1 (u16) · `+0x10a` v2 (u16) |
Siblings: `DA_TONE_FLAT` `+0x111` (bool), `DA_DIS_DAC_CORRECT` `+0x112` (bool).

## 4. Where DA/DAC params act — likely CALIBRATION/diagnostic, not the normal JPEG look — HYP (med-high)
- Consumed in two regions: **`0x102bxxxx–0x102exxxx`** (builds a develop configuration; reads
  `+0x106/+0x108/+0x10a/+0x10c/+0x111/+0x112`) and **`0x106bxxxx–0x106dxxxx`** (the DA/DAC subsystem;
  marshaller `0x106d9710` copies `+0x111→dest+0x18`, `+0x10c→+0xc`, `+0x112→+0x10`, `+0x248→+0x38`).
- **The DA/DAC subsystem's sibling SYSPARAM params are diagnostic** — `DAC_DUMP` (`0x10780118`),
  `DAC_STORE_IMG` (`0x10780148`), `DAC_DEBUG_MODE_BREAK` (`0x10780158`), sitting right beside
  `DAC_PARAM` in the string table — i.e. this is a **calibration/diagnostic develop path**. This
  explains the owner's result that **`DA_TONE_FLAT` had no visible effect** on normal JPEGs: it feeds
  the calibration/DAC develop, not the normal Custom Image render (or needs a DAC/dev mode active).
- **The marshaller forwards only the DA/DAC *flags* (`+0x111`,`+0x112`) and `+0x10c`/`+0x248` — NOT
  the DA_PARAM/DAC_PARAM numeric values (`+0x102/+0x104/+0x108/+0x10a`)**. Those numeric values are
  consumed only in the `0x102bxxxx` develop-config code, which reads a **passed-in develop struct**
  (it refs the AE accessor `0x104a59e8` only once in that whole region) — not the SYSPARAM singleton
  directly. ⇒ it's doubtful the SYSPARAM DA/DAC *values* reach a normal JPEG.

## 5. Reversibility (objective 6) — VERIFIED
All DA_PARAM/DAC_PARAM/DA_TONE_FLAT changes are **RAM-only SYSPARAM** (stored to `0xc005c868`,
cleared on power-cycle; no flash) — **reversible**. The persistent path (`DSP ADJ DAT SD⇒CAMERA`,
`C:\KB%03d.ADJ`, `0x107a00d0`) is a flash calibration write — **avoid**.

## 6. JPEG vs RAW-develop vs diagnostic (objective 7) — HYP
Best current reading: DA/DAC params act on a **calibration/diagnostic develop path**, not the
normal capture-JPEG render (§4). RAW files are the pre-develop sensor data and are untouched by
these params regardless. Whether they touch in-camera RAW *development* (playback "RAW develop")
is unconfirmed. **This is the key thing the test (§8) resolves empirically.**

## 7. Feasibility reassessment (honest)
The Phase-1 hope — DA/DAC SYSPARAM tone → normal JPEG look — is **weaker than thought**:
- DA/DAC is most likely **calibration/diagnostic** (explains `DA_TONE_FLAT`'s null result), and the
  marshaller doesn't forward the numeric values to the develop struct.
- The per-profile Custom Image **color science appears DSP-resident** (packed tail / ISP), out of
  main-ROM analysis scope.
- **Digital Filter** remains a real, FR-resident, **table-driven** subsystem (§1) — but it's the
  *Digital Filter* effect feature, not the Custom Image develop. A "custom look via Digital Filter
  tables" is a *different* (and possibly viable) avenue than "custom Custom-Image profile," and
  would mean editing the DF operator tables — to be assessed separately.
- **Net:** a reversible, SD-loadable custom film-sim for normal JPEGs is **not demonstrated** by an
  FR-ROM lever today; it likely needs the DSP/ISP config or the packed tail. The empirical test (§8)
  should run first — if any DA/DAC value *does* move a normal JPEG, that reopens the reversible path.

## 8. Reversible JPEG test — ✅ RUN, RESULT CONFIRMS CALIBRATION-ONLY (owner, 2026-10-21)
**Result: all JPEGs looked identical** — baseline vs `[DAC_PARAM]` vs `[DA_PARAM]` (large values) vs
`[DA_TONE_FLAT]`. So the SYSPARAM DA/DAC values do **not** affect the normal captured JPEG →
**empirically confirms** the static finding (§4): DA/DAC is a calibration/diagnostic develop path,
not the Custom Image render. This closes the Phase-1 hope: **there is no reversible FR-ROM SYSPARAM
lever that changes the normal JPEG look.** A custom film-sim would require reaching the DSP/ISP
color science (packed tail / hardware) — out of main-ROM scope. (Procedure used, for the record:)

### (procedure)
Goal: empirically determine whether **any** SYSPARAM DA/DAC value affects a **normal captured JPEG**.
- **Setup:** tripod, fixed scene, **manual exposure + manual WB**, one fixed Custom Image mode (e.g.
  Natural), identical framing + lighting, shoot **RAW+JPEG**.
- **Baseline:** no card config → capture (RAW + JPEG).
- **Test A:** `C:\SYSPARAM.TXT` = `[DAC_PARAM] 1 <v1> <v2>@` with **clearly large** v1/v2; power-cycle;
  reshoot identical scene.
- **Test B:** replace with `[DA_PARAM] 1 <v1> <v2>@` (large values); power-cycle; reshoot.
- **Also try** `[DA_TONE_FLAT] 1@` alone again as a control (expected: no change).
- **Compare:** the **JPEGs** (baseline vs A vs B). The **RAW must stay byte-identical in look** →
  confirms RAW untouched. If JPEGs are unchanged across A/B → DA/DAC confirmed non-normal-path
  (calibration), matching the static evidence; if a JPEG shifts → the reversible path is real and we
  trace which field did it.
- **Safety:** RAM-only `SYSPARAM.TXT`; **no** persistent `ADJ` / `DSP ADJ DAT SD⇒CAMERA` writes.

## Confidence & unknowns
- **VERIFIED:** Digital-Filter/Custom-Image separation (RTTI + dedicated dispatch); DA_PARAM/DAC_PARAM
  parser layout; the marshaller's field copies; the DA/DAC diagnostic sibling params; the two
  consumer regions.
- **HYP (medium):** Custom Image profile tables are DSP-resident; DA/DAC is calibration/diagnostic.
  **Not located:** the profile-ID enum/table, the ImageTone dispatch, the stills-ISP MMIO.
- **Next probes:** (a) trace the develop struct passed into `0x102bxxxx` back to its producer (does
  an ImageTone ID / full params get sent to the DSP?); (b) check whether a DAC/develop mode flag
  gates the `0x106dxxxx` path (would confirm diagnostic-only); (c) the packed tail `0xa80000–0xac0000`
  likely holds the DSP color science (foreign format).

## Boundary
Research + modeling only. No modified image produced or flashed; no persistent calibration writes.
