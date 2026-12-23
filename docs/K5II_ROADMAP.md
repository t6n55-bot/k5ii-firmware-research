# Pentax K-5 II firmware project — Roadmap & Milestones

Set down 2026-10-21. Companion to `K5II_MASTER.md` (the reference). This tracks **direction**:
where we're going, why, and the boundary we hold. All current milestones are **offline,
zero-camera-risk** analysis/tooling.

## Scope boundary (unchanged, restated for this phase)
In bounds: decoding, understanding, analysis tooling, modeling proposed changes and reporting
their consequences, and documenting exactly what a hypothetical patch would target. **Out of
bounds (the community's step, not ours):** producing an *installable modified firmware image*,
re-sealing a *modified* image for flashing, or anything that writes to the camera. Reconstruction
reproduces the **original** (validation); the modification environment produces **analysis
reports**, not flashable output. This boundary is a line in the work product, not a limit on
understanding — we can fully characterize a patch target without building the patch.

---

## Milestone 1 — Finish understanding the firmware-update system
**Priority: very high · Camera risk: zero (offline) · Status: ✅ ALL DONE (M1.1 reconstruction · M1.2 validator · M1.3 bootloader/startup)**

Three independently-verified results:

1. **Reconstruction (byte-for-byte). ✅ DONE & VERIFIED 2026-10-21.** Decode `fwdc216b.bin` →
   re-encode → reproduced the original **byte-identical** (SHA `897082d3…`, `cmp` = 0 diffs).
   Mechanism fully characterized: the obfuscation is a **symmetric XOR cipher** (`mangle_blocks`
   XORs each 32-bit word with `fullkey[i]-offset`; the IV is read from the *preserved* header, so
   the key is identical before/after → the transform is its own inverse, encode=decode). Layout:
   preserved header `0x0–0x100` (IV + "Copyright"@0x24) · XOR'd main `0x100–0xa00000` · preserved
   2nd header `0xa00000–0xa00100` · XOR'd 2nd region `0xa00100–0xa80000` · preserved tail
   `0xa80000–0xac0000`. **No checksum in the packaging layer** (the camera's `{SUM` checksum is a
   separate content validation → M1.2). Tool: `work/ptxfwtool` (`ptxfwtool <in> <out>`, self-
   inverse); three independent decoders (C, Python, interfaces) all agree on decoded SHA
   `c551371f…`. Packaging uncertainty retired; container model is reproducible. (Does NOT prove a
   modified image boots — that's M1.3.)
2. **Validation tool. ✅ DONE 2026-10-21** (`tools/k5ii_fw.py`, pure-Python). Reproduces the
   camera updater's **pre-flash acceptance**. **Correction:** there is **NO pre-flash checksum**
   (`{SUM @0x108308e2` was a red herring — unreferenced blob). Validator `0x104b4e56` checks are
   purely STRUCTURAL: length `0xac0000`; model id `0x00012f70` @0x14; version `0x0104` @0x1c;
   `0xa55a5aa5` region markers @`0x7ffffc`/`0x9ffffc`; region re-stamp @`0x800000`; filename→region
   map `0x104b6814`. Only content check = **post-flash readback-verify** (write-confirm, not
   legitimacy, not offline). Verified: genuine `fwdc216b.bin` → ACCEPT; **tampered body → still
   ACCEPT pre-flash** (no content gate). Commands: `validate`/`tamper`/`selftest`/`decode`/`header`.
   **Program-loop check CLOSED 2026-10-21:** the per-block flash loop `0x104b4868` (erase →
   program `0x104b569a` → readback-verify `0x104b585c`) carries no running checksum and its verify
   is self-referential (flash == staged RAM `[0xc0004564]`, not a stored digest). ⇒ NO
   content-integrity gate anywhere in the update path. **M1.2 fully closed.**
3. **Bootloader / startup-verification analysis. ✅ DONE 2026-10-21** (findings below).

**M1.3 findings — the package is THREE images:**
- **Main FR app** — file `0x0–0xa00000`, runtime base `0x10000000`. **Has a big-endian 32-bit
  sum-to-zero integrity checksum over `0x0–0xa00000`** (verified = `0x0` exactly; deliberate,
  not chance). This is a real whole-image integrity value — but **non-cryptographic**, so
  **reproducible** (change any word, re-zero via a checksum slot). The *updater* does **not**
  check it (M1.2 = structural-only), so it's a **boot-time / self-test** gate, not an update gate.
- **2nd FR image** — file `0xa00000–0xa80000`, own "PENTAX K-5II" header (image **index 1** vs
  main's 0), **low runtime base (~`0x0`)** — a separate FR program (code + data/curve tables +
  `<< Assertion failed >>`; **no** boot/verify/UI/Copyright strings in the body). A low-based
  second image **that we CAN disassemble** — this **refines the old "bootloader is entirely
  outside the image" claim**. Carries a stored header value `d3f15cd3` (per-image checksum; not a
  simple sum-to-zero). Exact role (true boot ROM vs co-processor/overlay image) unconfirmed.
- **Tail** — file `0xa80000–0xac0000`, **high-entropy packed blob** (7.59 b/byte; not FR code,
  not the main XOR), separately flashable as "B". Likely **sub-CPU / SR-IC firmware** in its own
  format. **Opaque** without that format.

**What we CAN now prove:** the integrity model we can see is **entirely non-cryptographic** —
sum-to-zero + `a55a5aa5` structural markers + a stored per-image word; **zero crypto primitives
anywhere** (main or 2nd image). A modified image that preserves structure and re-zeros its
checksum would satisfy every check we can observe.
**What we CANNOT prove:** whether the **actual power-on reset code** (likely on-chip mask ROM,
**not in this package**) adds a further check. The absence of crypto in everything we *can* see
makes a cryptographic boot gate unlikely, but on-chip ROM is genuinely unseeable. The **tail's
packed contents** are also unreadable without its format.
**Net:** "will modified firmware boot?" stays **probable-but-unproven** — but the uncertainty is
now narrowed from "the whole bootloader" to just the on-chip reset ROM + the packed tail.
**Recovery:** unchanged — no confirmed brick-recovery path (M1.3 doesn't find one; the 2nd image
+ tail are separately flashable but reflash-after-corruption is undetermined).

**Why #1 matters most:** reproducing the original exactly is the single biggest uncertainty we
can retire offline, with zero risk.

---

## Milestone 2 — Offline firmware-modification *test environment* ("P3NTAX Workbench")
**Priority: very high · Camera risk: zero · Status: ✅ BUILT + first case done 2026-10-21**

**Tool:** `interfaces-branch/tools/p3ntax_workbench.py` — reusable `Workbench` class +
`find`/`model` CLI. `analyze_patch(off, old, new)` reports: region, code-vs-data classification,
instruction-boundary safety, `ldi:32` references to the target, and the main-image sum-to-zero
integrity impact. Refuses changes inside protected metadata (header model-id/version/compat,
2nd-image header). **Emits a report only — no installable image, no camera write.** Builds on
`fr_subset.py` (disasm) + the M1.3 checksum.

**First case — `PENTAX` → `P3NTAX` (full report: `K5II_mod_report_PENTAX-P3NTAX.md`):**
- 32 `PENTAX` occurrences classified → chosen target = **EXIF `Make` tag @`0x775ad0`** (standalone
  6-byte string, written to photo metadata by the EXIF stamper `ref 0x1047e298`; NOT model/version/
  compat metadata). On-screen branding is a **graphic** (no logo string; version screen uses the
  protected model string) — noted, out of scope for a text patch.
- **Verification evidence:** old bytes match ✅; length 6→6, no shift ✅; data resource, **not code**
  → no instruction boundary split ✅; exactly **1** reference (`0x1047e298`), unchanged ✅;
  **integrity:** sum-to-zero residual `0x0 → 0xffee0000` (delta `-0x120000` from `E→3`) → boot
  checksum **breaks** (reported, not rebalanced). Control test: a change to the protected header
  string @`0xb0` is correctly **refused**.
- **Remaining uncertainties:** whether on-chip reset ROM enforces the sum-to-zero (M1.3, unseeable);
  app-specific EXIF rendering; on-screen logo bitmap not located. **Reusable next for video-ISO**
  code patches (the `disasm_cover` path handles instruction-boundary checks for code edits).

---
### (original M2 description)

Turn our address/control-flow knowledge into a repeatable **analysis workbench**. For a proposed
change it would:
1. Load the decoded firmware (`k5ii_104_deobfuscated.rom`, runtime = offset + `0x10000000`).
2. Identify a target function.
3. Model a proposed change (bytes at an address).
4. Verify original vs proposed control flow.
5. Check instruction boundaries, branch targets, references (nothing mis-aligned or orphaned).
6. Produce an **analysis report** of exactly what the modification would affect.

**Explicitly: no firmware output intended for installation.** Just a lab to experiment with
changes and evaluate consequences. Can also host **unit tests around selected algorithms** (e.g.
the checksum, a decoded routine) reimplemented/targeted-emulated in isolation — valuable even if
the K-5 II is never flashed. Builds on `tools/` (`fr_subset.py` decoder, `dis.py`, `resolve.py`,
`xref_imm.py`, `vet_sysparams.py`).

---

## Milestone 3 — Manual video ISO as the first research target
**Priority: high · Camera risk: zero · Status: ✅ RE DONE 2026-10-21 · deliverable `K5II_video_ISO_feasibility.md`**

**Result:** video ISO is blocked by (1) a runtime gate `0x104f786e` that disables the
`LV_FIXED_GAIN` override in movie (branch `e249` @`0x10679d2e`), and (2) a per-mode ceiling
`[modeconfig+0x18]<<13` (`r10` from `0x106794e6`; clamp sites `0x10679d06`/`0x10679d52`/
`0x10679cca`/`0x10679cea`). Gain path verified compute `0x106792b2` → apply `0x104965b2`
(vt `0x1077d71c`) → sensor write `0x10493972` (bitfields via `0x1077c268`); clamp is upstream,
no second clamp at the register write. **Candidate B** (neutralize the gate) enables manual video
ISO *within the native movie range* — physically supported — modeled in the workbench (2-byte,
same-length, boundary-safe, integrity Δ `0xffffa8fb`). **Candidate A** (raise clamp `#13→#15`,
+2 stops) is software-removable but **physically UNPROVEN** (HBin binning may encode a real sensor
limit). Open: movie `[modeconfig+0x18]` value; exact gate state; HBin high-gain cleanliness. No
image produced/flashed.

Concrete, well-bounded target for the M2 environment. We already have:
- ✅ Manual video shutter · ✅ locked video exposure · ❌ adjustable video ISO — **and we know
  why ISO fails.**
- Gain path: `0x106792B2` (compute) → `0x104965B2` (apply) → `0x10493972` (sensor write).
- The block: runtime gate `0x104F786E` + a mode-dependent clamp (`r10<<13`) neutralize
  `LV_FIXED_GAIN`'s override in the movie path.

Offline goals: fully decode the **gate** `0x104F786E` (is it strictly still-capture, or a broader
mode flag?) and the **clamp** (what sets `r10` per readout mode) — i.e. characterize *exactly*
what a change would have to touch to unlock video ISO, and whether it's a clean single-point edit
or diffuse. Output = a precise, documented patch-target analysis (the "here's the spot" map),
modeled in the M2 workbench. No patch produced.

---

## Milestone 4 — P3NTAX Custom Image Engine (film simulations)
**Priority: high (long-term) · Camera risk: zero · Status: ✅ initial RE DONE 2026-10-21 · deliverable `K5II_custom_image_feasibility.md`**

> **Corrected 2026-12-23:** the "DSP-resident" conclusion below is superseded by `K5IIS_107_CUSTOM_IMAGE_COLOUR_TABLES.md`.

**Phase 1 (initial):** found the Digital Filter subsystem (`0x1064xxxx`) + operator tables
`0x107bbfe0–0x107bc600`, and *tentatively* judged a reversible DA/DAC JPEG film-sim feasible.
Deliverable `K5II_custom_image_feasibility.md` (now carries a correction banner).

**Phase 2 (✅ DONE 2026-10-21 · deliverable `K5II_custom_image_profile_map.md`) — corrects Phase 1:**
- **Digital Filter ≠ Custom Image (VERIFIED):** the `0x107bbfe0–0x107bc600` tables + `0x1064xxxx`
  code are the **Digital Filter MENU FEATURE** (RTTI `(DigitalFilter*)` interleaved; dedicated
  dispatch `0x104c7560`, 153 refs) — **not** the Custom Image look operators.
- **Custom Image profile ID→table NOT in FR ROM (HYP):** the per-profile color science appears
  **DSP-resident** (packed tail `0xa80000–0xac0000` / hardware ISP), out of main-ROM scope.
- **DA_PARAM/DAC_PARAM fully speced (VERIFIED):** 3 values each (enable + 2×u16); but **likely a
  calibration/diagnostic path** (diagnostic siblings; marshaller forwards only flags, not values) —
  explains `DA_TONE_FLAT`'s null result. **So a reversible DA/DAC→JPEG film-sim is NOT demonstrated.**
- **Empirical test (objective 8) ✅ DONE 2026-10-21 (owner):** baseline vs `[DAC_PARAM]`/`[DA_PARAM]`
  (large) vs `[DA_TONE_FLAT]` → **all JPEGs identical** → **confirms DA/DAC is calibration-only; no
  reversible FR-ROM SYSPARAM lever changes the normal JPEG.** Custom film-sim needs the DSP/ISP
  (packed tail / hardware), out of main-ROM scope. Reversible-SYSPARAM film-sim path CLOSED.
- Next probes: trace the develop-struct producer into `0x102bxxxx`; the packed tail's DSP color science.

**Phase 3 (✅ DONE 2026-10-21 · deliverable `K5II_custom_image_phase3.md`) — A vs B decided:**
- **Path A (native Custom Image): dead end for reversible/offline.** Color science is DSP-resident —
  packed tail is a **packed DSP firmware** (~80 KB compressed + ~176 KB structured tables + footer,
  foreign format) and/or the DSP's own `C:\KB%03d.ADJ` adjustment block (`DSP ADJ DAT`, `0x107a00d0`)
  = **persistent flash write, out of boundary**. No FR-side profile table; no reversible lever
  (empirically confirmed). (Correction: Phase-2's "tone builder `0x106bbc30`" is a generic utility,
  retracted.)
- **Path B (Digital Filter): the one FR-resident, editable creative-look surface.** Container
  `0x104c7560` aggregates 18 filter classes; FR **reads coefficient tables + selects by strength**
  (VERIFIED `0x1064a8be` copies 0x22 B from `0x107bc004`, `switch(r8)`), HW applies pixels.
  Operators = Q8 matrix + tone curve + kernel (film-sim's global toolkit). `DigitalFilterCustom`
  `0x107bc14d` = user-parameterizable (best lead). **But:** DF is an *effect on top*, JPEG-only,
  menu-selected (not the base profile); editing coefficients = **firmware patch (modeling only)**.
  Capture-vs-playback not statically pinned (vtable dispatch) — the key follow-up.
- **Ranked strategy:** model a `DigitalFilterCustom`/Cross/Monotone coefficient edit in the M2
  workbench (firmware-patch, analysis only) = best feasibility/payoff; native Custom Image stays out
  of reach without a dangerous flash write.

**Phase 4 (✅ DONE 2026-10-21 · deliverables `K5II_digital_filter_capture.md` + `K5II_df_coeff_mod_report.md`):**
- **Task A (capture pipeline):** container vtable `0x107c0920` slot[4] `0x10653450` = apply method,
  slot[5] `0x10674294` = dtor. **Capture→filter invocation UNRESOLVED — genuinely vtable-hidden**
  (ctor `0x104c7560` has no resolvable callers); capture-vs-playback stays docs/architecture-based
  (medium). Operators are RGB-domain → filter runs on a **developed RGB/YUV buffer, before JPEG
  encode** (HYP medium).
- **Task B (params):** labeled `0x107bbf00–0x107bc600` = interleaved vtables + RTTI names +
  coefficients (KERNEL `0x107bbfe0`, **TONE RAMP `0x107bc004`** 17×u16 VERIFIED-consumed by
  `0x1064a8be`, Q8 MATRICES `0x107bc026+`). Shared apply = tone-ramp copy + `switch(r8)` strength;
  per-filter matrix/curve mapping not completed.
- **Task C (offline model):** modeled a same-length toe-lift on the tone ramp (`0x107bc006`
  `0x0090→0x00e0`) via workbench → 0 refs, no shift, checksum delta `+0x50` (breaks, not rebalanced).
  Analysis only. (Workbench caveat: mislabels binary data tables as "code" — documented.)
- **Task D:** Phase-3 native-Custom-Image conclusion corrected "not achievable" → **"not currently
  demonstrated"**; native kept OPEN lower-priority (next probe: develop-config producer into `0x102bxxxx`).
- **Central open item:** the capture→filter vtable dispatch (whether/which filters apply at capture).

**Phase 5 (✅ DONE 2026-10-21 · deliverable `K5II_digital_filter_phase5.md` + tools):**
- **Task A — coefficient CORRECTED:** the 17×u16 table `0x107bc004` is a **strength→intensity LUT**
  (signed −8…+8 indexes it; Q8 0.5×–2.0×, 1.0× center), **not** per-pixel tone-curve samples
  (`0x1064a8be` copies then `switch(r8)` picks one word). Phase-4 "lift shadows" reading **retracted**.
- **Task B — workbench upgraded** (`p3ntax_workbench.py`): DATA-region annotations, data-vs-code
  classification (fixes LUT-as-code mislabel), **monotonicity detection** for the strength LUT,
  preserved code/integrity checks, + **regression tests (11, ALL PASS)** on PENTAX/video-ISO/LUT cases.
- **Task C — offline preview built** (`p3ntax_filter_preview.py`, Pillow+numpy): applies a 3×3 Q8
  color matrix (+ approximated tone), side-by-side + JPEG export; tested on a real JPEG. Honestly
  scoped: matrix form VERIFIED, pipeline APPROXIMATED, not pixel-exact.
- **Task D — filter registration = DECISIVE BLOCKER:** container ctor `0x104c7560` + apply `0x10653450`
  have **0 refs anywhere** (code or data); all vtable refs are ctor stores. Object is runtime-computed
  (RTOS factory) → **capture linkage is NOT statically resolvable.** Next frontier = **emulation**
  (breakpoint `0x104c7560`/`0x10653450`), not more static RE.
- **Task D (roadmap):** this motivates a potential **M6 — dynamic analysis / FR emulation** milestone.

Long-term goal: bring modern custom film simulations and creative image controls to the K-5 II —
inspired by Fujifilm film sims, Ricoh GR Positive Film, and newer Pentax Custom Image profiles.
**Ideal eventual feature: RAW stays untouched; JPEGs get a selectable custom film simulation.**
Prioritize **reusing existing hardware image-processing operators** over expensive per-pixel
software. Do NOT assume newer Pentax/Ricoh firmware is compatible — require actual evidence.

Research objectives:
1. Map the JPEG image-processing pipeline, sensor data → final JPEG.
2. Locate existing Custom Image profiles + their data structures.
3. Identify tone curves, color matrices, saturation/hue controls, and lookup tables.
4. Split FR-CPU operations vs dedicated imaging hardware.
5. Investigate the in-camera RAW development pipeline.
6. Determine whether existing profiles can be modified / new ones introduced.
7. Investigate whether custom profile parameters could be loaded from the SD card.
8. Evaluate whether 3D LUTs can be approximated with existing color-processing controls.
9. Investigate whether newer Pentax/Ricoh firmware has compatible structures (evidence-based only).

Boundary: research + feasibility only; no modified image produced or flashed (same as M1–M3).

---

## Milestone 5 — Firmware version diff (1.04 ↔ 1.07)
**Priority: medium · Camera risk: zero (offline) · Status: ✅ DONE (incl. function-level diff) 2026-10-21 · deliverable `K5II_version_diff.md`**

**Function-level diff result (tool `diff_functions.py`):** of ~13,400 functions, **11,018 unchanged
(relocated only); only ~105 changed/added** in 1.07 — the real cumulative 1.05–1.07 content. The
changed functions are **predominantly the Contrast-AF subsystem** (ref `(ContrastAfDetection)`,
`[CAF FlameRate/StepWidth/Search K/Search Speed]`, focus-pulse params) + sensor timing — matching the
changelog (contrast-AF lens tuning, converter compat). Video/exposure/image-processing code is NOT in
the changed set → **1.04 analysis holds for 1.05–1.07.**


Diff decoded K-5 II firmware across versions to reveal what each update changed and expose the
code/data structure. Have on disk: **1.04** (`897082d3…`) and **1.07** (`661f84e0…`); 1.05/1.06 not
on hand (1.07 is cumulative). **Headline: the updates are RECOMPILES, not in-place patches** — 3.4M/
11.3M bytes differ, dominated by address relocation, so raw byte-diff can't isolate the feature
changes (that needs function-level/semantic diffing — a follow-on). **Structure revealed by
stable-vs-volatile mapping:** file `0x800000–0xa00000` = fully static data/resources; `~0x400000–
0x7a0000` = heavily-recompiled code; `0x0–0x200000` = early code+data (sparse); 2nd image ~62%
changed; **packed DSP tail only ~14 real bytes** → DSP firmware ≈ unchanged (Custom Image color
science stable across versions; the 1.05–1.07 fixes are main-CPU code). **Surgical diffs confirm
M1.3:** version field `0x1c–0x1f` (`0104150c→01071810`) + ASCII `'4'→'7'`@`0x6e`; main checksum word
`@0xfc` recomputed (`99a4da84→e0cfe6f7`); 2nd-image checksum `@0xa0007c` + tail footer `@0xabfffc`
recomputed per build. Next: function-level diff to pin the actual AF-assist/lens-compat changes.

---

## Milestone 6 — Dynamic analysis / FR emulation
**Priority: high · Camera risk: zero (offline) · Status: 🔄 Phase 1 ✅ DONE 2026-10-21 · deliverable `K5II_FR_emulation_feasibility.md` + `fr_emu.py`**

Execute selected firmware routines offline (static RE has hit vtable/runtime-dispatch walls, e.g. the
DF capture linkage). **Phase 1 (done):** no off-the-shelf FR execution emulator (QEMU/Unicorn: none;
Ghidra: disasm-only SLEIGH modules for Nikon FR) → **built a minimal FR interpreter** (`fr_emu.py`:
tracing, breakpoints, reg/mem inspection, deterministic, insn-limit; big-endian; arithmetic/table
subset). **Validated:** `0x106ed352` atoi 8/8 correct vs disassembly; **ran real DF code** `0x1064a8be`
6/6 (confirms the Task A strength-LUT). Bug found+fixed: immediate `add/add2` must set flags.
**Phase 2 (✅ DONE 2026-10-21 · `K5II_FR_emulation_phase2.md`, `fr_emu_tests.py`):** executed the DF
coefficient routines `0x10651eb4`/`0x106515d6` — they **marshal coefficients + dispatch to the DSP**
(RTOS wait-flag), not pixel math. **KEY: extracted (by execution) the hardcoded Q8 matrix = BT.601
YCbCr→RGB** ⇒ **the DF pipeline operates in YCbCr/BT.601** (previously open). Emulator extended
(enter/leave, stm/ldm, RTOS stubs); **regression suite 24/24 pass** (parser + strength-LUT + coeff
matrix + flag/overflow/delayed-branch). Previewer gained a **`--space ycc` verified-color-space mode**
(firmware-extracted BT.601 matrix) kept separate from the approximated RGB modes. Task E: the
video-ISO **gate executes** (14 insns) but meaningful results need reconstructing the runtime state
(magic `0x5aa5a55a` state singleton + mode array; modeconfig +0x18 clamp) — a static gate/clamp edit
would NOT replicate real behavior. **Phase 3 (large):** reconstruct runtime state / full-system
emulation (RTOS+CPUCOM+MMIO) to resolve the gate/clamp behavior AND the capture→filter dispatch.

---

## Milestone 7 — First genuine firmware-rendered GUI pixels (sidequest)
**Priority: fun/PoC · Camera risk: zero · Status: ✅ DONE 2026-10-21 · deliverable `K5II_GUI_rendering.md`**

Produced PNGs of genuine K-5 II GUI pixels by **executing the firmware's own glyph decompressor
`0x104835ca`** in `fr_emu.py` (self-contained RLE via internal jump table `0x100f8af0`; 24×48 2bpp
glyphs from data `0x100f654c`, offsets `0x100f63b0`). Each glyph = ~11k instructions, clean halt;
decompressed 'A' is unmistakably the letter. `render_firmware_text.py` composites a string →
`firmware_pentax.png` ("PENTAX K-5 II") + a menu fragment. **Firmware-RENDERED pixels, distinct from
decoded assets.** Emulator gained `muluh`/`mulh` (no regression; tests 24/24).

**Phase 2 (✅ DONE 2026-10-21 · `K5II_GUI_rendering_phase2.md`): the FIRMWARE writes framebuffer pixels.**
Mapped the full blit of `0x104835ca`: dest = FB + X + stride·Y, **8bpp (1 byte/pixel)**, palette
`[bg,0,fg,fg]`, 24×48; string renderer `0x10483544` advances X/char. Emulator extended (framebuffer
regions `set_framebuffer`, write tracing `fb_writes`, guard-band overrun detection, watchpoints; 24/24
preserved). **Executed the firmware blit** → it wrote 1152 bytes/'A' into an emulated FB by actual FR
`stb` instructions (`@0x104837da`…). Rendered `A`, `PENTAX K-5 II` (12,672 writes), `P3NTAX` (6,912),
all 0 overruns. Verification `p3ntax_framebuffer_test.py` **10/10** (empty-before, firmware-executed,
expected addresses, forms-glyph, coord-moves-glyph, no-stray-writes, regression) + a write trace.
Menu fragment: text firmware-rendered, bg/highlight reconstructed (labeled). Tools:
`p3ntax_framebuffer.py`, `p3ntax_framebuffer_test.py`. **Min + full success met; menu bonus partial**
(plane composition / LCD fb address need runtime display state).

**Phase 3 (✅ DONE 2026-10-21 · `K5II_GUI_rendering_phase3.md`): interactive P3NTAX Virtual Camera.**
The genuine firmware **string** renderer `0x10483544` now runs end-to-end (lays out + draws whole
strings; firmware advances X+=24/char itself) → `p3ntax_firmware_strings.png`. Fixing it exposed and
corrected **two FR-semantics bugs** in `fr_emu.py` (regression still 24/24, framebuffer 10/10): delayed
`call:d` RP was off by one slot (p+2→p+4); and **`STM` uses the reversed register-bit order vs `LDM`**
(STM bit7→R8…bit0→R15) — the emu had used LDM's order for both, so the glyph routine saved r13/14/15
but restored r8/9/10 → clobbered the caller's string pointer across the nested call. Built
`p3ntax_virtual_camera.py` (Tkinter, 640×480 LCD, firmware glyph cache = labeled optimization, 2
screens, ↑↓←→/Enter/Esc/M/S/Q, integer scaling, PNG screenshot, firmware-vs-reconstructed **M** overlay
via a provenance mask). Chrome (bars/separators) reconstructed+labeled; the blitter's level-0 fill is a
genuine executed firmware cell-fill. Tests `p3ntax_virtual_camera_tests.py` **18/18** (GUI launch probe
reports VERIFIED/UNVERIFIED honestly). Perf: cold first frame ~1.35s, post-nav ~128ms, cached redraw
~0.2ms. **DOOM:** feasible *inside the host app* (a themed desktop window); **NOT** established *natively on
the camera* (no code-exec / memory / input / display-ownership path shown).

---

## Progress (updated 2026-10-30)
- ✅ **M1** done — reconstruction (byte-exact, `k5ii_fw.py`), offline validator, 3-image/bootloader map.
- ✅ **M2** done — P3NTAX workbench (`p3ntax_workbench.py`, +data-regions/monotonicity/regression tests).
- ✅ **M3** done — video-ISO gate + clamp mapped; candidates modeled.
- ✅ **M4** done (Phases 1–5) — Custom Image inferred DSP-resident (**corrected 2026-12-23**: tables are in the main ROM on
  K-5 IIs 1.07, `K5IIS_107_CUSTOM_IMAGE_COLOUR_TABLES.md`; still no reversible way to change them); Digital Filter = FR-resident editable operators (strength-LUT corrected); offline
  previewer (`p3ntax_filter_preview.py`); capture-linkage = static blocker → needs emulation.
- ✅ **M5** done — version diff (recompile; ~105 of ~13k functions changed = Contrast-AF tuning).
- 🔄 **M6** — dynamic analysis / FR emulation. **Phase 1 ✅ DONE 2026-10-21** (`K5II_FR_emulation_feasibility.md`,
  `fr_emu.py`): no off-the-shelf FR execution emulator exists → built a **minimal FR interpreter**;
  validated on `0x106ed352` (atoi, 8/8 correct outputs) AND ran **real Digital Filter code**
  (`0x1064a8be` strength-LUT, 6/6 — confirms Task A on hardware logic). Task E: the DF coeff math
  (`0x10651eb4`/`0x106515d6`) is the Phase-2 target (→ verified-math previewer); the container
  ctor is stub-runnable; the apply method + capture-linkage need **full-system emulation** (large).
  **M8 extension (2026-10-21):** Phase B advanced — menu object model fully mapped (base vtable
  `0x1079efe0` / derived `0x1079fcf0`, vtable-ptr at obj+0x58, menu global `0xc006c148`, UI-stack
  `0xc00778cc`); 2 atoms remain (live key-pump PC + `isKey` impl). Task #2 — 18 menu classes under base
  ctor `0x1060ca62`; **6 distinct nav handlers executed genuinely**; consumer photographic menu is a
  separate resource-driven subsystem (not located). Task #3 — **FIRMWARE MENU integrated into the
  virtual camera** (press F): real ROM labels, selection driven by firmware handler, firmware-exec
  debug panel (`p3ntax_firmware_menu.png`). Suites: menu runtime 14/14, app 18/18, FR 24/24.
- ⛔ **M9** — consumer photography menu (Rec/Play/Setup/Custom). **BLOCKED offline, verdict
  2026-10-21** (`K5II_photography_menu_feasibility.md`, probe `p3ntax_photo_menu_probe.py` 4/4). Mapped
  the display/text framework (ScreenControl `0x104a8c44`; text class vtable `0x107997f8` slot4
  `0x105daa42`→`0x105dad76`→string renderer `0x10483544`; view classes `0x1079a*`–`0x1079b*` methods
  `0x105e****`; display events `0x80000026/27/28`). **Twin blocker (verified):** (1) menu resources are
  compressed/external — NO photo-menu text in the image (ASCII/UTF-16), packed tail `0xa80000+` is
  high-entropy; (2) the controller is an unanchored display-framework view needing the runtime object
  graph + resource-built menu model. Confirmed SEPARATE from the executed service engine (matchers
  `0x1060c888` used only in `0x1060e000-0x10614000`). **Unblock:** runtime RAM dump via SD debug
  channel to locate the active menu-view object, then execute its handler in fr_emu (hybrid), and/or
  decompress the packed tail. Not faked.
- 🔄 **M9.1** — UI-resource architecture. **Min+Full ✅ DONE 2026-10-21**
  (`K5II_resource_architecture_M9_1.md`, `p3ntax_resource_lookup.py` 12/12, `K5II_recovered_photo_labels.png`).
  **Corrects M9:** UI icon/status resources are **in the MAIN IMAGE** (descriptor table `0x10100008`
  20B/entry W@+0x10 H@+0x12; source `0x10103E78`; loader `0x104054D2` reads RAM base `0xc000465c`;
  source-getter `0x1040548A`; decode/cache `0x10366***` + Huffman tables `~0x101b4***`; widget
  `0x101FBDF6`; codec = zero-run + differential-Huffman). **EXECUTED** the genuine loader `0x104054D2`
  → 12/12 dims verified. **Recovered photographic labels** ISO AUTO / Bulb / AUTO / exposure scale from
  the icon set. Packed tail = DSP fw (NOT UI resources). **End-to-end decode ATTEMPTED** (ran
  get-bitmap `0x1040512C`): ruled out `0x101b4***`=data/`0x10366***`=cache/`0x101fc***`=widget; decode
  is **ASYNC RTOS/worker/DMA-coupled** (12 `int #0x40` syscalls traced via opt-in stub; no inline
  bitmap burst) — not a self-contained routine, blocked on RTOS+DMA modelling (not faked). fr_emu
  gained `nop` + opt-in `stub_int` (regression 24/24). **String-ID resolution = descriptor-loader
  `0x104054D2`** (id→bitmap; executed). Recovered many photo labels (RAW/JPEG/AF.S/AF.C/MF/Movie/aspect
  ratios/EV/ISO AUTO/Bulb/NR + localised OK×4 scripts). **Positive determination:** menu item NAMES are
  font-rendered localised strings NOT present as plain text — not main image (ASCII/UTF-16), not 2nd
  region (compressed binary), not packed tail (DSP), not icon set → external/compressed message
  resource. Open: async decode (needs RTOS+DMA); menu page+controller (stretch) blocked on that.
- 🔄 **M9.2** — consumer-menu CONTROLLER hunt. **Min PARTIAL / Full BLOCKED, 2026-10-21**
  (`K5II_photo_menu_controller_M9_2.md`, `p3ntax_menu_controller_scan.py`). Verified: consumer
  display-views (`0x1079A5C4–0x1079BE80`) share the service-menu framework base (`0x106f0b20` in vtable
  slots); those classes are rendering widgets (no nav handler — scanned all 13/33 methods). 3-filter
  search (selection-nav 143 → +phase-dispatch 3 → +MI-idiom 8, 6 app-layer) = CANDIDATES not
  confirmations: `0x10203bdc`=animation state-machine (vt `0x106f4114` s5), `0x10271d42`=resource-driven
  singleton widget ctrl (ids `0x01250013`/`0x01120000`), `0x1053bac2`=capture control (refs video-ISO
  gate). **Blocker:** uniformly-virtual framework (MI idiom can't tell event->isKey from widget calls) +
  no name anchor + resource IDs unresolvable + singleton state needed. **Unblock = RAM dump (menu
  open)** → active controller addr+vtable+state+identity, then execute like M8. Not faked.
- 🔄 **M9.3** — firmware event DISPATCHER. **Min PARTIAL / Full BLOCKED, 2026-10-21**
  (`K5II_UI_event_dispatcher_M9_3.md`, `p3ntax_ui_dispatch_probe.py`). **Virtual-call mechanism VERIFIED
  (instruction-level):** UI-element subobject vtable at **obj+0x58** (base ctor `0x1060ca62`
  @`0x1060ca80-88`); handler = **slot0 @vtable+0xc** (`*(0x1079fcf0+0xc)=0x1061152a`); handler referenced
  ONLY from its vtable slot `0x1079fcfc` (purely virtual); dispatch = standard C++ vcall
  `fn=*(*(subobj)+0xc); call fn(subobj,phase,event)`, MI idiom `97a4 00cc`. **Dispatcher function NOT
  isolatable:** 6 scans for the slot0 call site = 0 (or widget slots +0x28/+0x38) ⇒ dispatch does not
  read the vtable at the call site. *(HYPOTHESIS at the time: the handler is resolved from the vtable at
  REGISTRATION and cached. **SUPERSEDED:** M11 found NO handler-pointer write in the executed ctor/onOpen/
  open-routine paths (caching not observed, not proven absent); the subobject-pointer framing is also
  refuted by M12 — handler `this` = obj BASE, not obj+0x58.)* `0xc00778cc` was described here as a
  deferred-callback queue — **CORRECTED by M13: it is a global object REGISTRY** (push `0x106f0b6a` 471
  callers, walker `0x106f0b2e` 0 callers), not the dispatch path. **Open:** the dynamic vtable dispatch +
  the `onOpen` caller, now located in the menu-engine show sequence (M13) — a static-RE target, not
  caching/boot-init. Not faked.
- 🔄 **M10** — RAM-dump feasibility (to unblock M9.2/M9.3 runtime state). **Assessed 2026-10-21**
  (`K5II_ramdump_feasibility_M10.md`). **No confirmed built-in path dumps arbitrary RAM to a readable
  medium:** the general hexdump `Memory Dump %08X-%08X` (`0x101f5b76`) is UNREFERENCED (dead); debug
  print → UART I/O-bank-0x60 (output-only sink `0x101f5a5c`); `C:\Debug.txt` (`0x1050f0dc`) + service
  dumps + AE/EEPROM RAMDUMPs are all firmware-decided/subsystem-specific; `Out%04d.raw` = raw image
  capture. **AUTORUN `$`-script / `FILEOUT`: REFUTED as a dump path** — the `$`-scripts return only a
  fixed set of query VALUES (`$16` battery, `$0,9` state) and cannot read arbitrary memory or write
  files; the SD file-logger is service/factory-internal and not script-reachable ([[k5ii-sd-debug-channel]]).
  So **no user-reachable arbitrary-RAM export exists**; UART capture needs hardware + gives firmware-chosen
  content. **RECOMMENDED unblock = offline emulation of the activation path** (DONE in M11/M12: the
  firmware builds + registers the object; the remaining event-target install is a static-RE target per
  M13) — same state a dump would give, hardware-free + in-scope. *(Note: M10's "cached-handler" phrasing
  predates the M11 finding that caching was not observed; see M9.3/M11.)*
- 🔄 **M11** — firmware UI activation. **Min+Intermediate ✅ / Full BLOCKED, 2026-10-21**
  (`K5II_UI_activation_M11.md`, `p3ntax_ui_activation.py` + `_tests.py` 12/12, `ui_activation_trace.txt`,
  `ui_activation_state.json`). **Phase B ✅:** executed the firmware ctor chain (`0x10611458`→`0x1060ca62`
  + sub-inits `0x10615b66`/`0x104a8b14`) — **firmware installs the vtable** `0x1079fcf0` @obj+0x58 (instr
  `0x1060ca88`→`0x10611488`), sets selection=2, inits the object; **only the allocator supplied** (1258
  insns, clean halt). Negative control: base ctor alone → base vtable `0x1079efe0`. **Phase C (partial —
  M14 correction):** onOpen `0x10611674` was executed up to a 1M-instruction `limit` (reads live settings
  via getters `0x10615fca`…, display-on, enters the draw builder) — it did NOT complete (needed FR
  `bandl/bandh`, added in M14, where it completes under the framework). **Phase D:
  no handler caching OBSERVED** — handler `0x1061152a` is **never written to RAM** during the executed
  ctor/onOpen paths (argues against caching *there*; does NOT prove caching absent elsewhere — later
  activation paths untested). Registration observed = 2 pushes (`0x106f0b6a`) of **framework singletons**
  onto the **global object registry** (not a callback queue — M13 correction), not the menu handler.
  **Full dispatch still blocked** (the dynamic per-event vtable-resolve needs the event-task context);
  M12 refuted the "subobject ptr" framing (handler `this` = obj BASE). Arch B (firmware-controlled UI
  runtime) **partially demonstrated** (construct+activate-method+register genuine; NOT the full
  framework-driven lifecycle — the `onOpen` framework caller wasn't executed); remaining = the
  menu-engine show/activation path + event dispatch (static-RE target per M13).
- 🔄 **M12** — ScreenControl / active-screen / dispatch. **Min ✅ / Intermediate PARTIAL / Full BLOCKED,
  2026-10-21** (`K5II_ScreenControl_M12.md`, `p3ntax_screencontrol.py` + `_tests.py` 9/9,
  `screencontrol_trace.txt`, `screencontrol_state.json`). **DYNAMIC (stands):** executed the real
  activation entry **open routine `0x106114f8`** — constructs the menu (firmware installs vtable @obj+0x58)
  and **registers it on the global object registry `0xc00778cc`** (push `0x106f0b6a`; node links to
  singleton `0xc00055ac`); onOpen NOT called directly, handler NOT cached. **Correction that STANDS:** the
  subobject hypothesis (this=obj+0x58) is refuted — object is 0x6c bytes, ctor sets obj+0x54, onOpen writes
  obj+0x5e ⇒ this=obj BASE (vtable at the unusual offset +0x58). *(SUPERSEDED by M13: M12 framed `0xc00778cc`
  as a deferred-callback QUEUE and concluded the "onOpen caller = queue walker `0x106f0b2e`" with a
  "node `0xc0006ebc` boot-init" blocker. M13 showed `0xc00778cc` is a REGISTRY, the walker is never called,
  and there is no deferred-activation callback/boot-init — the real activation is the menu-engine show
  sequence, a static-RE target.)*
- 🔄 **M13** — object-registry correction. **2026-10-21** (`K5II_object_registry_M13.md`,
  `p3ntax_registry_probe.py`). **CORRECTS M9.3/M12:** `0xc00778cc` is a **GLOBAL OBJECT REGISTRY**, not a
  deferred-callback/activation queue — push `0x106f0b6a` has **471 callers** (diverse static objects, the
  same ones the boot init table `0x1000ac14` sets up); the "walker" `0x106f0b2e` has **0 callers** (dead/
  debug). So the menu-open push just **registers** the object (+0=next only); `node+4/+8=0` is correct and
  **there is NO deferred-activation callback / NO boot-init to recover** (the M12 blocker was a
  misinterpretation). Open routine `0x106114f8` creates+registers+returns the menu; **activation (onOpen
  slot1 + event target) is the menu-engine SHOW sequence** (caller, 7 refs `0x1060c2**`/`0x10611122`), a
  **static-RE** target — NOT boot-init-gated. Net: removed a false blocker, refocused the activation search.
  *(M14 correction: the "show function ~0x106110xx" containing `0x10611122` is the service-command
  EXECUTOR `0x10610068`, and the listed neighbours are sibling command branches; the genuine show sequence
  is `0x1060c212` in the screen session.)*
- ✅ **M14** — ORIGINAL menu SHOW lifecycle executed, **all tiers incl. ULTIMATE, 2026-10-21**
  (`K5II_M14_independent_audit.md`, `K5II_menu_show_M14.md`, `K5II_menu_show_callgraph.md`,
  `p3ntax_menu_show.py` + `_tests.py` **26/26**, `menu_show_trace.txt`, `menu_show_state.json`). **Audit:**
  M13's registry model VERIFIED (471 push callers; walker 0 refs incl. word/fall-through); corrections:
  M13 mislocated the show function (it was the executor), M11 "Phase C onOpen executes" was a 1M-insn
  `limit` (never completed — draw path needs FR `bandl/bandh`, now implemented in `fr_emu`), M9.3 "no
  obj+0x58→slot0 site" REFUTED (site `0x1060c342–0x1060c350`; the scans were order-strict). **EXECUTED:**
  the screen manager `0xc006bbfc` (slot1 `0x1060c45a`) built the **screen session** (vtable `0x1079ecb0`,
  key-event object ctor `0x104b724c` @+0x54, display handle @+0x9c), opened every service screen and linked
  the Dev-menu pages into a ring; **SHOW `0x1060c212(session, 3)`** opened the Dev menu and **called
  `onOpen 0x10611674` through `*(obj+0x58)` slot1 at `0x1060c2c2`** (adjustor 0, `this=0xc006c148`), stored
  it as the active screen (`session+0x50` @`0x1060c2cc`, opened flag @`0x1060c304`); **DISPATCH
  `0x1060c332(session, 2, session+0x54)`** called the **handler `0x1061152a` at `0x1060c350`** with the
  firmware-built event object; genuine `isKey` (`0x104b73f6`, key table `0x1077bf18`) → DOWN 2→3
  (`0x106115a8`), UP back (`0x1061157a`); idle event = no change (negative control). **Dispatch model =
  layered + dynamic** (handler return value = next screen; `onClose`/`onOpen` switch by the session;
  handler never cached). Boundaries: allocator, `int #0x40`→0, and ONE display stub `0x104a9486`
  (boot-registered observer NULL); key record encoded with the firmware's own table. M8's `isKey` stub
  retired. Arch B (firmware-controlled UI runtime) **demonstrated for the service-menu family**. Open: input
  task producer; consumer photo menu (M9.x) unchanged. *(M15 correction: ring labels were swapped — `+0xc`
  is NEXT (DOWN past the bottom), `+8` is PREVIOUS.)*
- ✅ **M15** — native screen transitions & reusable UI runtime, **ULTIMATE tier, 2026-10-21**
  (`K5II_menu_transitions_M15.md`, `K5II_menu_page_map.md`, `p3ntax_ui_runtime.py`,
  `p3ntax_menu_transition_tests.py` **36/36**, `menu_transition_trace.txt`, `menu_transition_state.json`).
  **EXECUTED:** the firmware's own framework opened the Development menu, walked DOWN through all **5 pages**
  (`0xc006c148→c1b8→c21c→c280→c2e4→c148`) and UP back through them (**10 verified transitions**: handler
  `0x1060c350` returns the ring neighbour → `onClose(src)` `0x1060c36c` → `onOpen(dst)` `0x1060c388` returned →
  `session+0x50` by `0x1060c35a` only), changed selections, **closed with MENU** (handler → 0, onClose, pointer
  cleared, exit signal `0x101f37f4` at `0x1060c3a0`) and **reopened** (onOpen again at `0x1060c2c2`, selection
  preserved). Key semantics via the firmware's event methods: edge bit alone fires; consecutive presses each
  fire; held key auto-repeats after counter `obj+0x40` reaches 5, then every 2nd dispatch. Reusable
  `UIRuntime` (press/hold/idle/open/state/verify/dump) on top of M14's harness; `verify_transition` rejects
  bypassed onClose/onOpen, non-ROM pointer writers and non-halt runs (N3–N6). **Not achieved:** framebuffer
  capture — display surfaces + boot observer missing (`call @0` at `0x10621268`); OK key hits the NULL
  settings service `*(obj+0x14)` at `0x10615fc0` (reported, not stubbed). All earlier suites intact.
  **M16 direction (at the time):** (a) SHOW modes 0/2 open other screens through the *same* session framework
  (`0x1060d1b4` → `0xc006bcf0`, `0x10614224`) — execute them with the runtime to map what else the
  framework drives (possible route toward non-service screens); (b) locate the settings-service provider
  for `obj+0x14` (OK/apply path); (c) display-layer boot state (surface objects + observer) for genuine
  pixel capture; (d) the input-task producer of key records.

- ✅ **M7** done (Phases 1–3) — firmware-rendered GUI. Glyph decompressor + framebuffer blitter +
  string renderer `0x10483544` all EXECUTED; interactive P3NTAX Virtual Camera (`p3ntax_virtual_camera.py`).
- 🔄 **M8** — **execute the original menu code** (not a simulator). **Phase A–C + H ✅ DONE 2026-10-21**
  (`K5II_menu_emulation_M8.md`, `K5II_menu_subsystem_map.md`, `K5II_button_event_path.md`,
  `K5II_full_emulation_feasibility.md`): mapped the Development-menu object (vtable `0x1079fcf0`,
  selection field **this+0x54**, keycodes UP 0x11/DOWN 0x12/LEFT 0x13/RIGHT 0x14) and **executed the
  genuine key handler `0x1061152a`** under emulation → real state transition (DOWN 4→5, UP reverses,
  firmware bounds 2..8, no corruption; store by firmware @`0x106115a8`). Only the leaf `event.isKey`
  primitive is injected (hardware boundary); the matcher + arithmetic are firmware. `fr_emu.py` gained
  **callable stubs** (regression 24/24). Tools `p3ntax_menu_runtime.py` + `_tests.py` (13/13); evidence
  `menu_handler_trace.txt`, `menu_state_before_after.json`. **Minimum + Full success met.** Open:
  upstream event-object construction + virtual dispatch site (Phase B missing link); genuine menu
  *rendering* (Phase F) blocked on runtime display object; Phase E GUI wiring deferred (project rule 5).
- ✅ **M16** — ORIGINAL LCD pipeline & firmware framebuffer capture, **FULL + STRETCH reached (ULTIMATE built,
  unverified interactively), 2026-10-22** (`K5II_LCD_pipeline_M16.md`, `K5II_LCD_surface_map.md`,
  `K5II_LCD_observer_analysis.md`, `p3ntax_lcd.py`, `p3ntax_lcd_tests.py` **32/32**, `p3ntax_lcd_viewer.py`,
  `lcd_render_trace.txt`, `lcd_render_state.json`, `lcd_devmenu1_initial|idle|down|return|reopen.raw/.png`,
  `lcd_devmenu2.raw/.png`). **Root cause of the display failure:** `display+0x50` (and `+0x30..+0x4c`) are
  **service-ID lookups** in a global registry `0xc00094e8` (`0x101f3f0e/0x101f3f40/0x101f3f7a`) that nothing
  had populated — not a missing observer. **EXECUTED:** the firmware's own module inits (uniform slot0 ctor /
  slot1 init classes in table rows) register ~210 services; the display's providers (`0x1067d4c4` hal factory,
  `0x1069f2d8` LCD driver, `0x10699d10` LCD module, `0x10621852` display state, …) + four service holders
  (`0xc005ccb0`, `0xc005c284`, `0xc005e164`, `0xc006c644`) + display slot1/slot2 all halt; slot2 bit-bangs the
  LCD bring-up over GPIO (`0x5a4/0x5ae`) polling I/O byte `0xa2` bit1 (modelled: toggles) and installs four
  surface objects; at SHOW the firmware programs the OSD surface **720×480, 8 bpp, base `0x19c800`** and the
  original renderer `0x10483544` writes the menu (235 008 byte stores, writer PCs `0x104837da…`). **Frames:**
  idle = 0 changed bytes; DOWN = 34 632 (rows 96–191); page2 = 68 421; return/reopen consistent. Pixel values
  `{0,127,143,162,255}`; **LUT UNKNOWN** → PNGs are labelled index maps. M14's `0x104a9486` stub **removed**
  (observers `0x10620d1c/0x106a9fc2` execute). `fr_emu` gained FR step division (`div0s/u, div1, div2/3/4s`) +
  `mov dr4/dr5` (tests, 600 random cases). Boundaries: module-init ORDER (reconstructed), 2 scratch instances,
  I/O model, RTOS model, allocator. Perf: bring-up 7.4 s, SHOW 9.8 s, key 8.9 s. Open: LUT/palette, plane
  composition, the boot driver that orders inits, stale highlight on page 2.
  **M17 direction:** (a) recover the LUT — the LCD/OSD controller writes through `0x5c009000`/`0x4004xxxx`
  (log the register writes during bring-up; the palette upload is likely among them) → true-colour PNGs;
  (b) plane composition (which of the 5 buffers is live, alpha rules) from the driver objects `0xb1..0xb3`;
  (c) find the boot driver that calls module slot1s in order (would replace the reconstructed order);
  (d) SHOW modes 0/2 and the consumer screens, now that the display stack is up.
- ✅ **M17** — LCD LUT recovery & colour export, **2026-10-24** (`K5II_LCD_LUT_M17.md`; `p3ntax_lcd.py`
  `restore_data_image`/`palette`/`write_colour_png`; `p3ntax_lcd_tests.py` **40/40**; `lcd_*_rgba.png`,
  `lcd_*_rgb.png`). **EXECUTED:** during display bring-up the LCD driver programs three 256-entry LUT banks
  (`0x40040400/0x40040c00/0x40050400`, entry `alpha<<24|Y<<16|Cb<<8|Cr`, writers `0x1069b28c/0x1069e120/
  0x1061ad54` ×256 from `0x104af78c`) out of ROM YCbCr records `0x107c0004..` via the pointer table
  `0xc000876c` + theme table `0xc0008b6c`. **Key discovery:** ROM `0x1000ac00..0x1000f800` is the **`.data`
  initial image** of RAM `0xc0004588..0xc0009188` (`+0xafff9988`; registry records image = `{0,0,obj,installer,
  self}`, verified) — copied by the bootloader outside this ROM; the host restores it before bring-up
  (RECONSTRUCTED boundary). Menu colours: 255 white, 162 blue bar, 143 red marker, 0 black, **127 transparent
  background**. Colour PNGs for all frames; conversion labelled (BT.601 matrix, alpha 7/3/0→255/128/0 INFERRED).
  Frame pixels unchanged vs M16 (same hashes). Open: plane composition; exact controller matrix/gamma;
  module-init order (still reconstructed). **M18 direction:** plane composition from the LCD driver objects
  (`0xb1..0xb3`, 5 buffers) → a composited LCD; then SHOW modes 0/2 (other screens) on the full display stack;
  consumer photo menu via the same machinery.
- ✅ **M18** — display plane composition & other SHOW modes, **2026-10-24** (`K5II_LCD_composition_M18.md`;
  `p3ntax_lcd.py` `plane_registers`/`compose_rgb`; `p3ntax_lcd_tests.py` **46/46**). **EXECUTED:** three
  controller blocks (`0x40040000` LCD 640×480, `0x40040800` 720-wide video, `0x40050000`), each with a
  **YCbCr 4:2:0 image plane** (`+0x18/+0x1c/+0x20` Y/Cb/Cr, pitches 640/320, double-buffered `0xbb800↔0x12c000`,
  flipped per redraw) and an **8-bpp LUT OSD plane** (`+0xc8` base, `+0xcc` pitch). Block B presents the
  drawn buffer `0x19c800` (pitch 720); block A presents `0x245400`, never CPU-written (hardware copy/scale —
  UNKNOWN). Image plane empty here → "OSD over black" is the exact composite (P4). Modes: 0 opens an idle
  root screen (no draw); 1 needs a text command; 2 stops on an unmodelled service (`0x1049de88`).
  **M19 direction:** (a) the service-command text path end to end (`OPEN_DEBUG_MENU` → task loop → executor →
  Dev menu) now that display + registry exist; (b) the mode-2 screen's service (`0x104b905a` chain);
  (c) the consumer photo menu — with the module/registry machinery, revisit M9.x's blockers.

- ✅ **M19** — the service-script path end to end, **2026-10-26** (`K5II_service_script_M19.md`;
  `p3ntax_script.py`, `p3ntax_vcard.py`; `p3ntax_script_tests.py` **67/67**; `fr_emu` 26/26 with the new `BLOCK`
  sentinel). **EXECUTED on the full stack:** firmware storage init/start (`0x1058f040`/`0x1058f182`), FS mount of
  drive C (`0x106c18d4`) through the firmware's FAT volume + FAT library reading a host-built FAT16 image via a
  media-service object (id 0xb0) → SHOW mode 1 → service screen onOpen → script reader `0x1060f75a` reads
  `C:\00077680.536` (name from the ROM header) → cascade `0x1060f9aa` sets `req[0x23]` (`0x1061005c`) → flag →
  task body `0x1060f704` → executor `0x10610068` → Dev-menu open → child at `ctx+0xac` (`0x1060f750`) → next event
  switches the session → **frame byte-identical to M16's** (initial and DOWN). Negative controls N1–N9.
  **Correction:** M16–M18's "VRAM 0x19c800" = offset in the main RTOS pool `0xc0980000` (`pget_mpl` returned NULL
  then); real surface `0xc0b1c800`, LCD register `0xb1c800`. Boundaries: RTOS flags/pools at the `int #0x40`
  gate, the card at the media-service interface (ready/present/read-sector), start/mount phases host-invoked,
  task body host-scheduled. Not completed: `[DEBUG_MODE EN]` (needs the UI task's phase-1 handshake), SHOW
  mode 2 (NULL service). **M20 direction:** (a) the card module's insert handler `0x104b3880` + service 0x54/0x95
  so mount happens in firmware; (b) the text-drawing commands' handshake (`ctx+0x39`) with a two-task scheduler;
  (c) the consumer photo menu (M9.x) on this stack; (d) write support in the virtual card (service dumps,
  `C:\Debug.txt`).

- ✅ **M20** — firmware architecture atlas, **2026-10-30** (`K5II_FIRMWARE_ATLAS_M20.md` + `K5II_BOOT_ARCHITECTURE.md`,
  `K5II_RTOS_ARCHITECTURE.md`, `K5II_SERVICE_REGISTRY.md`, `K5II_MEMORY_MAP.md`, `K5II_OBJECT_MODEL.md`, `K5II_UI_ARCHITECTURE.md`,
  `K5II_STORAGE_AND_SCRIPT.md`, `K5II_PHOTOGRAPHIC_SUBSYSTEMS.md`, `K5II_VIDEO_ARCHITECTURE.md`, `K5II_DISPLAY_ARCHITECTURE.md`,
  `K5II_UNKNOWN_SUBSYSTEMS.md`, `K5II_M20_RESEARCH_BACKLOG.md`; tools `build_p3ntax_atlas.py`, `p3ntax_atlas_static.py`,
  `p3ntax_atlas_traces.py`, `p3ntax_atlas_curated.py`, `p3ntax_atlas.py`, `p3ntax_atlas_tests.py` **80/80**; database
  `p3ntax_atlas.sqlite`; exports `atlas_exports/`). **Knowledge milestone, no features.** STATIC: 40 589 functions
  (3 807 CONFIRMED / 18 395 PROBABLE / 18 387 CANDIDATE), 33 623 direct + 623 183 statically resolved indirect calls,
  1 738 vtables, µITRON service-call table (49 entries, 36 named by standard function codes — consistent with M19),
  vector table (TBR `0x10001c00`, gate vector 64), kernel config with two static tasks. **EXECUTED (new):** the firmware's
  own start-up: crt0 `.data` copy/BSS clear (trace `crt0`), the kernel init hook running 40 initialisation routines, and the
  **static boot task `0x10481cf8`** whose three boot-manager phases execute the complete module initialisation (console init
  first, every M16 CHAIN/HOLDER init, display slot1/slot2, file manager init/start, card insert handler) — **220 services,
  60 tasks, 96 flags, 70 mutexes, 52 semaphores, 39 mailboxes, 23 alarms, 9 cyclics**, then a hardware poll on MMIO
  `0x67000024` bit 17 (boundary). `fr_emu` gained DMOV/memory-logic/PS/TBR/RETI (34/34). **Corrections:** M17's `.data`
  range was 0x360 bytes short and the copier is firmware, not the bootloader; M16's module order is now the firmware's own;
  M19's `0xb0` is registered at boot by the card module; `0x100fc2c4` = `twai_flg`, `0x100f9a10` = `acre_mpl`. All M14–M19
  suites still pass with the corrected `.data` image (frames unchanged). **Not achieved:** consumer UI entry points; no task
  runs under the kernel; imaging/video are static maps. **M21 direction:** cooperative scheduler over the boot-created tasks
  (display + UI session + input) on the executed boot state; model the `0x67000000` tick; search the registered object graph
  for the consumer-menu controller (`K5II_M20_RESEARCH_BACKLOG.md` #1–#3).

- ✅ **M21** — original firmware task execution under a strict RTOS model, **2026-10-30** (`K5II_M21_REPORT.md`,
  `K5II_SCHEDULER_REPORT.md`, `K5II_DISPLAY_TASK_INVESTIGATION.md`, `K5II_HW_TIMER_INVESTIGATION.md`,
  `K5II_INPUT_TASK_INVESTIGATION.md`, `K5II_CONSUMER_MENU_INVESTIGATION.md`, `K5II_M20_ATLAS_CORRECTIONS.md`,
  `K5II_M22_RESEARCH_BACKLOG.md`; tools `p3ntax_rtos.py` (kernel + scheduler), `p3ntax_m21.py` (runner),
  `p3ntax_rtos_tests.py` **34/34**; atlas tables `m21_*`, `p3ntax_atlas_tests.py` **88/88**). **EXECUTED, strict (zero
  synthesised acknowledgements):** the kernel-driven boot reproduces M20 (60 tasks created, none started before the
  hardware poll); **49 of the 60 firmware tasks ran their bodies** in their own contexts through the firmware's
  `Task::run` start handshake (started bit → go → acknowledge → body); 26 message workers parked on mailboxes, 20 flag
  waiters, 14 hardware pollers time-sliced and parked; real task-to-task signalling (display manager task 58 →
  `snd_mbx` → display worker task 26); the UI session task ran SHOW itself and blocked on the display mutex held by
  task 58, which waits for the worker's completion (flag 38) — the hardware boundary where M19 acknowledged on the
  firmware's behalf. Injected interrupt handlers (vectors 20, 22, 24–29) poll DMA/LCD status registers and signal
  nothing, even with forced all-ones status (labelled experiment). **Atlas corrections:** call-edge rows de-duplicated
  (176 934 unique sites; M20's 670 k were duplicates), 263 mis-resolved indirect targets fixed, CONFIRMED tightened
  (3 695), video gate 91 callers (not 140), mutex lock/unlock and alarm entries named. **Not achieved:** firmware
  acknowledgement of a display request, menu rendering under strict scheduling, consumer-menu controller, boot past
  the timer poll. **M22 direction:** DMA/LCD channel semantics so the firmware's own completion handlers set flag 38;
  the `0x67000000` timer enable sequence from the reset-time kernel driver; the controller transition engine
  (`0x105e4ed0 → 0x101f41ce`) as the firmware's own task starter (`K5II_M22_RESEARCH_BACKLOG.md`).

- ✅ **M22** — the display chain completes with the firmware's own acknowledgements, **2026-10-30** (`K5II_M22_REPORT.md`,
  `K5II_M23_RESEARCH_BACKLOG.md`; `p3ntax_m21.py` DMA device model + `drive()`; `p3ntax_rtos_tests.py` **36/36**; atlas
  rebuilt with the run, **88/88**). **EXECUTED under the strict kernel:** with one RECONSTRUCTED device model — the display
  DMA unit `0x40060000` (enable `+0x10`, status `+0x12`, completion → vector 22; hypothesis stated) — the firmware's own
  ISR `0x1051f594` sets flag 38, the DMA worker task (26) completes and **sets the acknowledgement flag 66 itself**, the
  display manager task (58) releases the display mutex, the session task finishes SHOW: **20 firmware-produced wake-ups,
  0 compat events, frame byte-identical to M16 (`050d05ba…`; DOWN `64ce00ff…`)**. M21's full-success tier reached.
  Timer item: the kernel timer init first waits on I/O `0x5e` bit 2 (after writing `0x813`/`0x80e` to `0x5e`/`0x58`) — a
  second UNKNOWN status; boundary kept. Controller item: transition path mapped statically (`0x105e42ea` builder from
  command handlers → `0x101f5202` post → controller task class `0x1079a6d8` → `0x105e4e0c` → `0x105e4ed0` → `0x101f41ce`);
  not yet used as the task starter. **M23 direction:** `0x5e` prerequisite + timer enable, the controller's transition
  message as the firmware's own task starter, CPUCOM input frame injection (`K5II_M23_RESEARCH_BACKLOG.md`).

- ✅ **M23** — the firmware boots and starts its own tasks, **2026-10-30** (`K5II_M23_REPORT.md`, `K5II_M24_RESEARCH_BACKLOG.md`;
  `p3ntax_hwmodels.py` reset-path models, `p3ntax_m21.py` phase 0 + CPUCOM phase). **EXECUTED under RECONSTRUCTED models:**
  five labelled, switchable handshake models (I/O command blocks `0x4e/0x5e/0x6e` bit 2 = accepted; GPIO `0x5a8` bit 0;
  units `0x40070000/0x400e0000` status echo; timer `0x67000024` bit 17 while control `+0x2c` bit 0; hal `0x5c005000` bit 0)
  let the firmware's reset-time kernel driver run to completion and **program the timer (`+0x2c = 0x4001`, `+0x2e = 0xd`)**;
  the boot task passes its poll, finishes module init, issues **60 `sta_tsk` itself**, `set_tim`, `ext_tsk` (3.1 M insns).
  Display chain unchanged from M22 (M16-identical frames, 0 compat). Input: a virtual CPUCOM switch frame through
  `0x10495462(store, 18, frame)` wakes the firmware's input task, which builds its record and reaches the **command layer**
  (`0x105ebbdc`, waits semaphore 50) — 31 006 instructions of original code to the controller interface. Not done: the
  controller issues no "go" (no power-on transition posted; host still supplies two go bits + session creation), so neither
  the task start commands nor the key answer come from the controller. **M24 direction:** the power-on transition (what the
  controller needs in order to answer semaphore 50 and issue `0x101f41ce`), consumer-menu controller by runtime evidence,
  service-script path under the kernel (`K5II_M24_RESEARCH_BACKLOG.md`).

- ✅ **M24** — the firmware powers on until it needs the sub-CPU, **2026-10-30** (`K5II_M24_REPORT.md`,
  `K5II_CPUCOM_LINK_INVESTIGATION.md`, `K5II_M25_RESEARCH_BACKLOG.md`; kernel: alarm/cyclic handlers run at virtual time,
  clock base after `set_tim`; `p3ntax_hwmodels.UartConsoleModel` captures the firmware's console). **EXECUTED:** the CPUCOM
  link task's own 1 s timeout fires → "link failed" (`0x10003`) → the controller task runs its power-on init (identity
  command `0x010b0001` through the firmware's send path and mailbox 6; three timed information waits) → hands over to its
  worker (task 54), which sequences the power GPIO lines, brings the display up through the firmware's display chain
  (48 DMA completions), initialises the LCD panel and draws two script-font glyphs — then waits forever for a successful
  reply to a synchronous sub-CPU command (`0x1049d2b4`). The firmware's console reports 24 failed exchanges (commands
  `1e 04 05 01 03 80`, size 0x14, protocol 1). Dev menu still M16-identical apart from the firmware's 48×48 glyph block.
  **M25 direction:** a labelled sub-CPU reply model at the serial unit so the controller reaches its initial transition and
  issues its own go commands and session (`K5II_M25_RESEARCH_BACKLOG.md`).

- ✅ **M25** — the camera powers on to its own screen, **2026-10-30** (`K5II_M25_REPORT.md`, `K5II_CPUCOM_LINK_INVESTIGATION.md`
  §7–§9, `K5II_M26_RESEARCH_BACKLOG.md`; `p3ntax_hwmodels.SubCpuModel`). **EXECUTED under a labelled sub-CPU model:** the link
  protocol was established against the firmware's own checks (16-byte frames at serial unit `0x80`, REQUEST `0x5a7` bit 6,
  completion status `0x82` bit 2 + vector 13, ACK bit 2 / vector 2 attention → poll `0x01`, ALIVE bit 0 pulse, byte-sum
  checksum, `0xee` idle, message chunks `[cmd][seq][13][sum]`, message cmds `0x40..0x5e` with lengths). The link comes up
  (`0x10002`), the power-on commands exchange cleanly (console silent), the board-test strap (`0x5b0` bit 3) read 0 had sent the
  controller into BOARD TEST (worker `0x105d240c`, "BOARD TEST START"); with it high the controller takes its normal path
  (`0x105e5bb2`), **opens the screen manager, creates the session and starts the session task itself**, and the firmware
  renders **"PENTAX K-5 II VER:1.04"** through the display chain (`m25_frame_poweron.png`). Boundary: the controller waits on
  its state object's flag bit 0 (`0x105e7482`/`0x105e7916`) holding semaphore 50 (the session and input tasks wait for it);
  trigger = the sub-CPU's power-up messages. **M26 direction:** deliver those messages (`K5II_M26_RESEARCH_BACKLOG.md`).

- ✅ **M26** — the controller completes its power-on and issues its own go commands, **2026-11-01** (`K5II_M26_REPORT.md`,
  `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md`, `K5II_M27_RESEARCH_BACKLOG.md`; `p3ntax_m26.py`, `p3ntax_hwmodels.DisplayUnitsModel`).
  **EXECUTED under labelled models:** the M25 wait was the storage power state (task 8 → media manager → storage server task 5
  spinning on two timer-unit bits, now modelled); the startup handshake needs the sub-CPU's switch image (`0x41` → `0xa0015`,
  else "[Scheduler] Handshake NG!!"), supplied by the sub-CPU model's power-up reports; `subc` added to the emulator; the
  controller requests its first transition, the dispatcher runs the firmware's own go command `0x101f41ce`, the display
  manager's resource load completes on units `0x40090000/0x400f0000/0x4004xxxx` (display-class model), keys reach the
  controller and come back as transition requests (no semaphore-50 boundary), the switch image through the real receive
  path wakes the input task. Still the version screen: the firmware's "UI start-up" is M27 #1.

- ✅ **M27** — why the version screen, and the normal power-on branch, **2026-11-01** (`K5II_M27_REPORT.md`,
  `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §9–§11, `K5II_M28_RESEARCH_BACKLOG.md`). **EXECUTED:** the version screen is the
  firmware's *key-held-at-power-on* branch (classification `0x105e81b4` result 2, key 0x2d = switch-image byte 11 bit 1), taken
  because a lever pin (GPIO `0x5a3` bit 7, pin id 0x2b, read by the input task through the hal pin reader) read 0 in the plain
  I/O model; the five pad pins are GPIO `0x5a0` bits 0..4. With the switch inputs idle (`PIN_BITS`/`READY_BITS`) the firmware
  takes result 0, prints nothing on its console and requests the mode state `0x3000a` — the mode it picks when three validity
  markers (`0xa55a5aa5` words in the status object) are unset; the UI task is not started in that mode. Also: the power-on
  cause is message `0x58` → id `0xa0014` → power manager → `0xd0004`; index 8 is message `0x46` (not `0x4a`); the sub-CPU model
  now answers with the firmware's own expected reply length (1-byte acknowledgements for command `0x02`). Next: M28 #1 — the
  validity markers and the normal UI.

- ✅ **M28** — the validity markers, mode `0x30001`, and the display-manager stop handshake, **2026-11-03** (`K5II_M28_REPORT.md`,
  `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §12–§14, `K5II_M29_RESEARCH_BACKLOG.md`). **STATIC:** the three markers are the
  settings object's date/time-set, language-set and home-city-set flags (`settings+0x1c/+0x20/+0x24`, settings = startup
  object → holder `+4` → `+0x14`); mode `0x3000a` is the initial-setup mode (display-manager mapping `0x102a9efc`: language 0x6b
  → home city 0x6a → date/time 0x6c). **EXECUTED:** with the markers modelled as set the classification takes result 1, mode
  code 2 → state `0x30001` (screen 0x12, the normal shooting screen). The handshake was stuck below the display manager: its
  display device task waits once, at first start, for bit 2 of its own flag (61) — no literal producer in the ROM, none in any
  run (UNKNOWN). With that one event modelled, the device enters its loop, handles the stop, reports `0x01110002`, the
  manager's loop returns, flag 89 is acknowledged and the dispatcher continues — into a sub-CPU exchange (command `0x02`,
  14-byte payload) that the link model fails (`CPUCOM ERROR … Code:00000007`). Next: M29 #1 — that exchange, then the UI task and
  screen 0x12.

- ✅ **M29** — the failing sub-CPU exchange, and the normal branch on its own, **2026-11-10** (`K5II_M29_REPORT.md`,
  `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §15, `K5II_M30_RESEARCH_BACKLOG.md`). **EXECUTED:** `CPUCOM ERROR … Code:7`
  was a kernel-model artifact — services `0x100fd6c8/0x100fc4f0` (table codes of stp_alm/ref_alm, bodies = clear/set bit 4
  of the context state word, a lock pair around the backup-flash write) were emulated as alarm services and the `ref_alm`
  emulation wrote zeros onto the serial data register `0x84`; fixed (no-op pair), 226 exchanges, 0 errors. **Correction:**
  the M26 go path and the M28 stop handshake / command `0x02` / backup writes were consequences of the pipeline's legacy
  host key injections (DOWN key before UI start → state 0 → the power-off sequence: `0x70` every 500 ms); `P3NTAX_NO_KEYS=1`
  removes them. Without them the normal branch enters `0x30001` at once, downloads a table to the sub-CPU (`0x05`), sends
  `0x01/0x73/0x1e`, arms a 60-s alarm and waits for a command; the UI stack (created at classification in the result-0
  branch) is not created — its trigger is UNKNOWN. Next: M30 #1–#3 — the firmware's own UI start.

- ✅ **M30** — the firmware's own UI start, **2026-11-10** (`K5II_M30_REPORT.md`, `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md`
  §16, `K5II_M31_RESEARCH_BACKLOG.md`). **STATIC:** the startup command indexes `0x1079aacc` with the classification result:
  results 0/2/3 start the controller's UI task stack synchronously (`0x105e46fa`), result 1 (shooting) only sets a deferral
  byte (`ctrl+0x30`) that the dispatcher clears at the `0x30001` step — the task stack is created on demand (key handler,
  listener interfaces), not at the normal start. **EXECUTED:** with no host UI step at all (`P3NTAX_NO_SESSION`,
  `P3NTAX_NO_GO`, `P3NTAX_NO_KEYS`; `p3ntax_m30.py` defaults) the transition consumer gives the display manager its go with
  the state as the value (`0x101f41ce(dispmgr+8, 0x30001)`), the manager gives the display device its go and maps `0x30001`
  to screen 0x12; the pipeline's host go signals had always pre-empted this. Screens 0x12, 0x1b, 0xab are created, no LCD
  plane is written: the manager loops re-posting event bit 15 (`0x102b041c`) on a display-device condition. Tests 58/58.
  Next: M31 #1–#2 — the first firmware-drawn shooting frame.

- ✅ **M31** — the settle loop, switch-image pushes and the auto power-off, **2026-11-10** (`K5II_M31_REPORT.md`,
  `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §17, `K5II_M32_RESEARCH_BACKLOG.md`). **EXECUTED:** the display manager's
  loop is a settle step waiting for two switch-image pushes (stage word `+0x388`, incremented by its slot-0x34 method,
  reset by request `0x01120053` from the 3-second screen change 0x12 → 0x1b); pushes come from the dispatcher (one per
  transition) and the controller's key handler (one per sub-CPU switch report). The power-off after a key record (M29) is
  the camera's one-minute **auto power-off** (alarm 22, setting id 0x196) expiring on the idle clock. With two switch
  reports inside the minute the loop ends after 21 re-posts and the timer restarts. Screens are created, nothing is drawn
  (M32 #1). Tests 60/60. Next: M32 #1–#2 — the first drawn frame; a periodic switch-report model.

- ✅ **M32** — the render pipeline and the first firmware-composed frames, **2026-11-10** (`K5II_M32_REPORT.md`,
  `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §18, `K5II_M33_RESEARCH_BACKLOG.md`). **EXECUTED:** after the display
  manager's go a display server task (2) drives a 2D engine (`0x40060100`, task 26) and a transfer unit (`0x40090000`,
  task 15) and configures plane A `0xc1e1aa00`; the M22/M26 models only signalled completion. **STATIC:** the engine's job
  format (op bits 8–10, fill index bits 0–7, pitches, size, src, dst). **RECONSTRUCTED (opt-in):** fill/copy and unit-copy
  models → plane A shows the composed screens 0x12 and 0x1b (layout boxes; icon/text regions are index 0 = M33 #1).
  `SubCpuModel.periodic`: 500-ms switch reports keep the input path alive without a knob; the camera then powers itself off
  after its virtual minute. Tests 62/62. Next: M33 #1–#2 — icon and text pixels, in colour.

- ✅ **M33** — the first rendered shooting screen, **2026-11-10** (`K5II_M33_REPORT.md`,
  `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §19, `K5II_M34_RESEARCH_BACKLOG.md`). **STATIC+EXECUTED:** unit `0x40090000`
  is the icon codec's second stage (JPEG-DC-style category/delta code, tables in its registers); both stages reproduced in
  `p3ntax_icon_codec.py` and verified bit-exactly on the M18 battery icons. **EXECUTED:** the UI framework reads
  hardware-written buffers through the `0x80000000` window — the emulator had no alias (`fr_emu.Mem.ALIAS_80`, opt-in). With
  the decoder and the alias the firmware draws its mode-P guide display on plane A: "P", RAW/RAW+, green button → P, AF --,
  Tv/Av dial icons, in its own LUT (`K5II_M33_first_rendered_shooting_screen.png`). Tests 64/64. Next: M34 #1–#2 — the whole
  power-on picture sequence, then the first key press drawn by the firmware.

- ✅ **M34** — the picture sequence and scripted key presses, **2026-11-11** (`K5II_M34_REPORT.md`,
  `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §20, `K5II_M35_RESEARCH_BACKLOG.md`). **EXECUTED:** plane A shows screen 0x12
  (drawn) then 0x1b (box only) before the idle-clock minute powers the camera off; a corrected sub-CPU model announces reports
  at once (`P3NTAX_KEY_SCRIPT` scripted presses); 21 button codes travel image → input task → controller key handler (auto
  power-off restarted) → display manager; keys 0x00/0x05 wake the display; none opens the menu. **STATIC+EXECUTED:** in
  shooting mode the record also goes to UI-stack element B3, which exists only after the UI session (menu system) is created
  by a type-3 transition requested through the controller's information listener — a request nobody makes in the normal
  branch. Tests 65/65. Next: M35 #1–#2 — issue the UI-session request and watch the firmware draw the menu; find its real trigger.

- ✅ **M35** — the UI-session request, the version screen, the status screen, and the mode-code table, **2026-11-12**
  (`K5II_M35_REPORT.md`, `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §21, `K5II_M36_RESEARCH_BACKLOG.md`). **EXECUTED:** one
  host call of the controller's information listener (`0x105e5504(ctrl, 0x50000, value)`) makes the firmware request
  `[3, 0x50000]`, blank the display, open the screen manager, create the UI session (tasks 62..73) and draw the **version
  screen** ("PENTAX K-5 II / VER:1.04") — the service UI (SHOW modes 0 version / 1 service / 2 / 3 Dev menu), not the consumer
  menu; a key in it returns to shooting mode. The firmware also composes the complete **shooting status screen** into
  block A `0xc1dcfa00` 1.2 M instructions after the guide display (every run since M33; found by the user in the buffer
  dumps; never copied to plane A). **STATIC:** the mode-code table `0x1071a860..` (classes 2/3/4/5) and the mapper
  `0x105e83a2` (class 4 → `[3, 0x50000]` with the value's low half dropped; 0x50002/3 → stop `[1, 0]`); the display
  manager's exit path `0x102b1572 → 0x102b1f84 → exit_signal 0x101f37f4`. Tests 67/67. Next: M36 #1–#2 — the consumer menu
  by a sweep of the display-manager modes; the status screen's hand-over to plane A.

- ✅ **M36** — the consumer menu found, and the status screen's page flip, **2026-11-12** (`K5II_M36_REPORT.md`,
  `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §22, `K5II_M37_RESEARCH_BACKLOG.md`). **EXECUTED:** a sweep of the 34
  class-3 mode codes (`p3ntax_m36.py`) finds **mode 0x30011 = the Rec Mode menu** (screen 0x1: tabs, pages 1–5, item icons,
  MENU hint; text boxed), 0x30012/13/1c = the Playback menu, 0x3000b = the focal-length prompt (no-contact lens: the
  emulated camera's state), 0x30007 / 0x3001e / 0x3000x = sub-menu, adjust and drive-overlay screens. The display path:
  live and standby buffer pairs; a screen is shown by a 2D copy into a pair, programming the controller's base registers
  to it and an apply write; the status screen was programmed into the registers at 36.30 M but the next apply was 0
  (blank) and the 0xab message took the live pair. Apply observer + timed controller log added. Tests 69/69. Next: M37
  #1–#2 — the menu text path, then navigating the menu with scripted keys.

## Open dependencies / unknowns (current)
- ✅ **M37** — the menu text: the UI font atlas and the glyph blit, **2026-11-12** (`K5II_M37_REPORT.md`,
  `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §23, `K5II_M38_RESEARCH_BACKLOG.md`). **EXECUTED:** the black boxes were
  the glyph cells of the UI font painted outline-colour: the string renderer `0x102012f2` → glyph blit `0x1020190a` reads
  the decoded atlas and expects 0x7f (transparent) / 0xff (text colour, LUT 255) / else outline (0); the atlas decodes
  (offline from ROM `0x101b4f8c`, `p3ntax_icon_codec.decode_atlas`, bit-exact with the runs) to **190 cells of 48×48,
  three levels** (`K5II_M37_ui_font_atlas.png`). **RECONSTRUCTED:** the unit's output for the font job scaled
  v → v·255/2 (selector register UNKNOWN; control bit 7 ruled out). With it the Rec Mode menu, the guide display, the
  status screen and the Destination Name editor (mode 0x3001e → screen 0xa7) render with text. Tests 71/71. Next: M38 #1–#2
  — walk the menu with keys; the editor's character strip.
- ✅ **M38** — keys in the rendered menu and the editor's character strip, **2026-11-13** (`K5II_M38_REPORT.md`,
  `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §24, `K5II_M39_RESEARCH_BACKLOG.md`). **EXECUTED:** the four-way pad and
  key 6 are main-CPU GPIO 0x5a0 pins (bit 0 → key 0x06, 1 → 0x14, 2 → 0x13, 3 → 0x12, 4 → 0x11); the input task overwrites
  the sub-CPU bits for them; `P3NTAX_KEY_SCRIPT` drives them through the pin model. The Rec Mode menu (display manager
  mode 0x30011) ignores all five; navigation belongs to the UI session, which the firmware creates itself after the
  Destination Name editor exits on its first switch report (0x18 → 0x20000 → tasks 62..67): it draws "No card in the
  camera" and wakes on keys without changing anything. The editor's strip = 63 type-25 rows (one character each, ROM table
  0x10771104) whose children all fail the draw gate `0x1061bb62` (never bound to a surface: the content update is the
  session's). Tests R34a/b, suite 73/73. Next: M39 = a card in the emulated camera, then the session's screens.
- ✅ **M39** — a card in the emulated camera; MENU, the four-way pad and the status screen, **2026-11-13**
  (`K5II_M39_REPORT.md`, `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §25, `K5II_M40_RESEARCH_BACKLOG.md`).
  **RECONSTRUCTED host step:** M19's virtual card registered as media service 0xb0 before the boot task (`p3ntax_m39.py`,
  runner pre-boot hook; sparse 1 GB FAT16). **EXECUTED:** the storage init attaches it, task 5 mounts it (boot sector,
  FATs, root directory through slots 0x48/0x40; status/prepare slots from their call sites), an 8 MB card gives "Memory
  card full", the 1 GB card the normal power-on; the firmware-created session says "No image". Key 0x07 = MENU: the
  Rec Mode menu in shooting mode, the playback menu in the session; 0x11/0x12/0x13/0x14 = UP/LEFT/DOWN/RIGHT (Drive /
  Flash / Custom Image / White Balance screens), 0x06 = OK (INFERRED); 0x00/0x01/0x05/0x0a/0x18 wake the shooting
  display and the status screen is presented on the live plane with the firmware's own count of 109 shots. The
  manager's exit on the first switch report closes every screen again (M40 item 1). Tests R35a/b, suite 75/75.
- ✅ **M40** — nothing closes the menus; the owner flag; the consumer session's key path, **2026-11-13**
  (`K5II_M40_REPORT.md`, `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §26, `K5II_M41_RESEARCH_BACKLOG.md`). **EXECUTED:**
  the "exit on the first switch report" was the periodic report model re-reporting a held key (press/press); with
  edge-triggered reports (now also for GPIO key edges) the Rec Mode menu stays on plane A for the whole run. The display
  manager hands session-owned screens back through the owner flag dm+0x78 (set in its set-mode path for transition-entered
  modes; hand-back value 0x20000 stored at dm+0x90 right after the present). The consumer session's worker ignores the
  four-way pad in its base state (251 instructions of idle loop) and handles MENU through a message walk; start values
  0x20000..0x20008 all give the playback-type session (0x20004/5 = Slideshow settings page); A0's own present never runs;
  media slots +0x30/+0x80 implemented. Tests R36a/b, suite 77/77. Next: M41 = the session's message walk and the
  posters of mailboxes 40/41.
- ✅ **M41** — the key record's road to the consumer session, **2026-11-13** (`K5II_M41_REPORT.md`,
  `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §27, `K5II_M42_RESEARCH_BACKLOG.md`). **EXECUTED:** input task 48 → key
  handler → mailbox 1 → the display server (task 2) runs the UI-stack key logic and signals the session's worker (flag 109
  bit 0) for every key; only MENU leaves a command in the UI stack's queue (walk `0x1059484e`), so task 64 runs its 10 k
  chain to the 0x30012 transition for MENU and 251 idle instructions for DOWN. No key table: the mapping is the session's
  per-state listener objects, and the base state listens to MENU and the shooting group only. Tasks 66/67 are the
  playback session's on-demand workers (INFERRED), not the menu controllers. Tests R37a/b, suite 79/79. Next: M42 = the
  session's reaction to the hand-back and the listener registration.
- ✅ **M42** — the hand-back is the manager handling the forwarded MENU record, **2026-11-13** (`K5II_M42_REPORT.md`,
  `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §28, `K5II_M43_RESEARCH_BACKLOG.md`). **EXECUTED:** when the session
  requests the playback menu, the controller's transition consumer (task 59) pushes a copy of the MENU key record to the
  display manager before the menu exists; once the menu is up the manager processes it (exit path in task 24, owner flag
  set → 0x20000) and hands the menu back; the session acknowledges and redraws "No image". The key logic's "listeners" are
  UI-stack elements (present routine, state step), not key tables; the six "controllers" are 20 static records. Tests
  R38a/b, suite 81/81. Next: M43 = where the forwarded record comes from and the session's menu-controller state.
- ✅ **M43** — the forwarded record and the session's hand-back handling, **2026-11-13** (`K5II_M43_REPORT.md`,
  `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §29, `K5II_M44_RESEARCH_BACKLOG.md`). **EXECUTED:** the transition consumer
  builds a fresh key record from the input module's current state and pushes it to the manager; its content is irrelevant
  (a press released before the consumer runs still ends in a hand-back): an owner-flagged mode is handed back on the first
  switch record after its present. The gate byte dm+0x75 is the manager's own latch (consumer := 1, mode entry := 0, exit
  := 1), not a session hook. On the hand-back the session rebuilds its base screen (412 k instructions) after three state
  decisions; it is not in a menu state. Tests R39a/b, suite 83/83. Next: M44 = the session's menu state objects.
- ✅ **M44** — the hand-back restarts the session; the menu mode answers "finished" with a constant, **2026-11-13**
  (`K5II_M44_REPORT.md`, `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §30, `K5II_M45_RESEARCH_BACKLOG.md`). **EXECUTED:**
  ordered function traces show the session's worker re-entering its A0 initialiser on the hand-back (base screen,
  playback controller, card scan, "No image"); the MENU path is A0 → exit_signal(dm, 0x30012) → controller; on the manager's
  side the finished-check `0x102b1e4c` asks the current mode "active?/finished?" and both answers are constant 1, so the
  exit path runs right after the present. M43's "state decisions" were pool/string helpers. Owner-flag modes are
  0x30012..0x3001c. Tests R40a/b/c, suite 86/86. Next: M45 = the event that triggers the finished-check and the mode
  classes' +0x94 word.
- ✅ **M45** — the hand-back is the three-minute screen timeout skipped by the emulated clock, **2026-11-14**
  (`K5II_M45_REPORT.md`, `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §31, `K5II_M46_RESEARCH_BACKLOG.md`). **EXECUTED:**
  after presenting a session-owned screen the display manager starts alarm 23 with 180 000 ms; the kernel's idle
  fast-forward jumps to that deadline at once, the alarm sets flag 91 bit 0, the finished-check runs and the screen is
  handed back 2 500 instructions after its present. The playback-menu mode class (`0x1070c70c`, one of eight built by the
  screen factory) answers "finished" with a constant, so the timeout is the whole rule. Two timeline repairs tried (bounded
  fast-forward; millisecond keys) are opt-in and not yet trustworthy because the firmware moves the kernel's time base when
  it sets its clock. Tests R41a/b, suite 88/88. Next: M46 = one clock for keys and alarms, then walk the menus.
- ✅ **M46** — a camera clock for keys and alarms; the firmware walks its own Rec Mode menu, **2026-11-14**
  (`K5II_M46_REPORT.md`, `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §32, `K5II_M47_RESEARCH_BACKLOG.md`). **RECONSTRUCTED
  models:** `Kernel.mono` (monotonic camera time), millisecond key scripts bounded fast-forward, edge reports beside the
  500 ms images, parking rule counting instructions since the last block. **EXECUTED, no host screen changes:** the
  power-on timeline (guide 3 s, blank 7.8 s, status at 37.8 s), MENU at 39 s → the Rec Mode menu presented and held (its
  3-minute alarm not reached), DOWN/DOWN/RIGHT/OK → page 3 of the menu drawn in place on plane A (the apply observer had
  hidden in-place navigation since M40); one key alone is invisible on plane A because the display server's flip-pending
  latch (+0x7e) stays 1 after the menu's present and refuses the walk's flag-0 page flips — only every second redraw lands
  in the shown buffer. Tests R42a/b/c, suite 91/91. Next: M47 = the flip-done event that clears the latch (hardware
  completion, RECONSTRUCTED), then read the menu pages through the plane buffer after each key; OK on items.
- ✅ **M47** — the menu read page by page at every flip; the pad named by the firmware; OK on an item, **2026-11-14**
  (`K5II_M47_REPORT.md`, `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §33, `K5II_M48_RESEARCH_BACKLOG.md`). **Withdrawn:** the
  +0x7e "flip latch" of M45/M46 — it is the display ON state; pages are presented by task 2's base-register writes after each
  redraw (alternating buffer pairs), the apply bit is written at display-on only, the M36 apply observer missed every flip.
  **EXECUTED, firmware-only, camera time:** a page-flip observer (read-only) reads all fourteen menu pages (Rec 1–5, Playback,
  Set-up 1–4, Custom 1–4) as 0x13 steps the tabs forward and 0x14 backward; 0x12 moves into the list, 0x11 up; OK opens the
  item's dialog (File Format, JPEG Quality), 0x12 moves the selection with the shots counter recomputed (109 → 192), OK
  confirms (RAM only); MENU closes the menu. **Pad names corrected:** 0x11 UP, 0x12 DOWN, 0x13 RIGHT, 0x14 LEFT (K-5 manual
  layout ▲ Drive ▼ Flash ◄ WB ► Custom Image). Tests R43a/b/c, suite 94/94. Next: M48 = camera time during draws; the
  settings-store writer behind a confirm; more item kinds.
- ✅ **Retrospective pass after M47**, **2026-11-14** (`K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §34): correction notes on the M35–M46
  reports and the M14 menu documents (status screen at 7.8 s / LCD off at 37.8 s; +0x7e = display ON; the M38–M44 exit chain was
  model-triggered; pad names); tooling: the page-flip frames in the standard observer (`m36_flip*`), one key table
  (`p3ntax_m21.KEY_TABLE`), the auto power-off scare traced to an unquoted-environment launch error (the first M47 walks ran with the host
  editor request enabled; rerun clean, every frame hash-identical, Set-up 3 shows "Auto Power Off Off"), a kernel-side fallback for
  the knob, `rp` on alarm events. Left for M48: hold the idle fast-forward while device transfers are armed.
- ✅ **M48** — keys on the camera clock; the two-level settings store behind a dialog's OK; sub-pages, toggles, editors, **2026-11-15**
  (`K5II_M48_REPORT.md`, `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §35, `K5II_M49_RESEARCH_BACKLOG.md`). **EXECUTED:** key records
  land on their scripted camera times (M47's "piled-up keys" withdrawn); a dialog's OK runs the set-by-id path `0x1048e52e → 0x10488c32`
  and writes one byte of the master block (`0xc0407e24` for JPEG Quality), which the input task copies into the settings object's working
  copy (`0x1048d0d6`, 0x1994 bytes, at every key record) — the menus read the working copy; cancel writes nothing; checkboxes toggle by
  RIGHT or OK with one byte each; AF Settings / Button Customization sub-pages (three levels), the date editor, the World Time city map
  editor that redraws its marker. **RECONSTRUCTED:** `Kernel.hold_time` (inert in all runs). Tests R45a/b/c, suite 98/98. Next: M49 =
  the settings id table and persistence (observe only); numeric editors and the e-dials.
- ✅ **M49** — one RAM master, two working copies, named setting ids; the power-off sequence stops at semaphore 12; the 0x46 report, **2026-11-15**
  (`K5II_M49_REPORT.md`, `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §36, `K5II_M50_RESEARCH_BACKLOG.md`). **EXECUTED:** settings objects
  `0xc0405fe0` / `0xc04079a0` share the master `0xc005a790` (0x1994 bytes, first word = the validity marker); a dialog's OK = set-by-id
  `0x1048e52e → 0x10488c32` into B's copy and the master; JPEG Quality id 0x50, Expanded Area AF id 0x6b (ids < 0x100 at +0x420 + id,
  ids ≥ 0x100 at +0x108 + id − 0x100); with the auto power-off on, the display manager blocks on semaphore 12 at the alarm and the
  controller's power-off transition goes nowhere — no store write within 70 M instructions (persistence UNKNOWN, M50 #1); the record
  builder consumes the sub-CPU's 91-byte report 0x46 per record, record bytes 15–16 follow it, a report does not disturb the menu; the
  dial bytes are still unlocated (M50 #2). Tests R46a/b, suite 100/100.
- ✅ **M50** — semaphore 12 = the power manager's sub-CPU round trip (command 0x45); the menu's return and the power-off open, **2026-11-15**
  (`K5II_M50_REPORT.md`, `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §37, `K5II_M51_RESEARCH_BACKLOG.md`). **EXECUTED:** after a menu
  close and at the auto power-off the display manager waits in the power manager's synchronous sub-CPU command 0x45 (`0x105d16c0 →
  0x104929e8 → 0x101f39cc`); no interrupt releases it (58-vector sweep); the completion wants a message 0x45 / 0x50. **RECONSTRUCTED:**
  `P3NTAX_SUB_REPLY_MSGS` (a command answered by a sub-CPU message) → the status screen returns after a menu close, MENU reopens the
  menu, the timeout closes it; at the power-off the status screen shows the changed setting (★★ / 192), display off, the settings
  master's header words sealed, one virtual-card slot 0x28 call, then the power-cut command 0x70 unanswered (M51 #1). The 0x46 report
  is unpacked through a field table (block 0xc0455108); dial fields still unlocated (M51 #2). Tests R47a/b/c, suite 103/103.
- ✅ **M51** — the power-off runs to its end (no storage write); the settings block is reset from ROM at every boot; the 0x46 decoder;
  the round trips, **2026-11-15** (`K5II_M51_REPORT.md`, `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §38, `K5II_M52_RESEARCH_BACKLOG.md`).
- ✅ **M52** — the settings live in the flash settings sector `0x10004000` (read back at every boot; 72 items in `0x10070000..`; RAM-resident NOR
  primitives; the controller saves at power-off — erase command bytes observed in the private overlay, nothing modelled); the emulated power cycle
  (image in the overlay → shooting mode, setting retained); the 0x46 field map (byte 0 = 0, fields = bytes 17–24); the sub-CPU image decoded
  (KB536 Cortex-M, CSIO frame engine), **2026-11-15** (`K5II_M52_REPORT.md`, §39, `K5II_M53_RESEARCH_BACKLOG.md`). Tests R49a–c, suite 108/108.
- ✅ **M53** — e-dial search bounded negative (no 0x46 field or other sub-CPU message moves the menu tab; dial nibbles constant); the FM3 image's
  two dispatch tables (7 messages / 23 commands: serves the power-on commands and 0x73/0x7d, not 0x70/0x45/0x50 → a second link partner);
  the power-off master save is called directly by the controller and the 72 items are never written in normal use (adjustment/service data),
  **2026-11-16** (`K5II_M53_REPORT.md`, §40, `K5II_M54_RESEARCH_BACKLOG.md`). Tests R50a–b, suite 110/110.
- ✅ **M54** — the update file's second region = a complete bare-metal FR firmware (link base 0x80000, reset 0x8b55c, 256 KB RAM; partner role
  still UNKNOWN); the e-dial counters = switch-image bytes 9/10 (codes 0x2a/0x2b; scripted reports are overtaken by the edge-report image);
  the Set-up Reset = a RAM restore in the display-manager task (no store op, no slot, no flash), **2026-11-17** (`K5II_M54_REPORT.md`, §41,
  `K5II_M55_RESEARCH_BACKLOG.md`). Tests R51a–b, suite 112/112.
- ✅ **M55** — **the e-dials drive the menu** (switch-image bytes 9/10 carried in the model's own reports: 13 tab/page flips from 13 counter steps);
  the second FR image boots in `fr_emu` (clock/ports/UART block, parks on status bits; role still UNKNOWN); `[USR_DAT_CLEAR]` is read from the
  card but its action needs the M19 handshake, **2026-11-17** (`K5II_M55_REPORT.md`, §42, `K5II_M56_RESEARCH_BACKLOG.md`). Tests R52a–b, suite 114/114.
- ✅ **M56** — the dial law (byte 9 = tab-group dial, byte 10 = page dial); the second FR image's peripherals (SPI master, timer time base; not the
  CPUCOM frame engine); `[USR_DAT_CLEAR]` inert with the UI session too; **the playback button = key 0x0a** (sweeps of all 35 unnamed codes);
  the virtual card serves subdirectories and the real footage (DCIM/100_0220), **2026-11-17** (`K5II_M56_REPORT.md`, §43, `K5II_M57_RESEARCH_BACKLOG.md`).
- ✅ **M57** — the still-image stall = **hash unit 0x400c0000** (SHA-1 by padding/digest; enable/done bit 14 the M26 model missed) + a busy poll of
  image unit 0x40030400 (M56's "software job"); with both answered the **DCF playback screen renders** (JPEG/RAW info bar, "This image cannot be
  displayed" until the image unit has a data model); page-dial step is timing-independent; the second FR image has 14 vectors and runs to its
  header boundary, **2026-11-17** (`K5II_M57_REPORT.md`, §44, `K5II_M58_RESEARCH_BACKLOG.md`). Tests R54a–e, suite 125/125.
- ✅ **M58 (items 3, 4)** — page-dial reference runs (`_m58d1..d4`: counted from the value at menu open in d1; close/reopen runs confounded by the
  model's queued-reply blocking of edge reports → law UNKNOWN, model fix queued); the second FR image's channel-0xb engine = negotiated-length
  13-data-byte frame exchange with command/reply-code handler tables containing all 26 of the main CPU's sub-CPU message codes (the link's
  other end, chip UNKNOWN); M55/M56 trigger-file correction (sector 523 never read); item 5 left out, **2026-11-17** (`K5II_M58_REPORT.md`, §45,
  `K5II_M59_RESEARCH_BACKLOG.md`). Tests R55a/b, suite 127/127.
- ✅ **M59 (items 2, 3)** — the hash unit's digests are **SHA-1 digests verified against a table stored in every still** (three `[id][20-byte]`
  records: serial field, two owner fields; checked offline on the user's files) by the helper `0x1064673c` (hash → pool buffer → byte compare → match
  flag), not by the FS read slot; dial reruns with the edge-queue model unchanged → law UNKNOWN, M58 explanation withdrawn, **2026-11-19**
  (`K5II_M59_REPORT.md`, §46, `K5II_M60_RESEARCH_BACKLOG.md`). Tests R56a–c, suite 130/130.
- ✅ **M60 (items 1–3)** — image unit 0x40030000 mapped (four register groups; job start +0xf20 bit 14; irq pair +0xff4/+0xff6, group bit 9,
  handler 0x1051fe2e) and its job completion modelled through the firmware's own ISR chain; the 'cannot be displayed' page = the 1 000 ms watchdog
  (alarm 3, code 9) without the model and the driver's constant code 16 for the bit-14 event with it (caller accepts 0/1/2 only) → the picture-ready
  event/input path is M61 #1; digest match flag = verifier result struct +8, gates the owner-field checks; dial steps delivered on time, the
  modelled 0x45 reply rewrites the switch image → law from clean runs stands, **2026-11-19** (`K5II_M60_REPORT.md`, §47, `K5II_M61_RESEARCH_BACKLOG.md`).
  Tests R57a–c, suite 133/133.
- ✅ **M61 (items 1–3)** — image unit: three interrupt pairs (+0xff4/6, +0x402 enable|status, +0xe/+0xf), header event C bit 3 + done event
  B7/C6 (code +0x10 & 0xf), descriptor +0xf28 = stream physical address / +0xf24 = sectors (the footage JPEG's preview, thumbnail, file),
  consumer gates (code 0; validator class 1/2) → with the M61 model the firmware runs the decode job (Y/Cb/Cr planes) and its 2D engine
  builds a 4:2:0 display frame 640×424 at 0x1013b120; verification fields fileinfo+0x108/+0x10c (2 present / 1 verified) copied into the
  playback-info object; M60 §3 corrected (CPUCOM receive buffers), dial-byte chain mapped three copies deep, **2026-11-19**
  (`K5II_M61_REPORT.md`, §48, `K5II_M62_RESEARCH_BACKLOG.md`).  Tests R58a–c, R59a–d.
- ✅ **M62 (items 1–3)** — the picture on the panel: the group-interrupt unit map (vector 24: 18 units), the transfer / resize unit
  0x400f0000 (destination size + 8.8 source:destination ratio per plane; driver `0x105259ac`, task 23) and the chain preview → 640×420 in a
  640×432 background frame → compose buffer → standby pair → flip, then the main image decoded 1:1 and reduced in four passes; opt-in
  resize model → the composed playback screen `K5II_M62_playback_screen_640x480.png` (pixels RECONSTRUCTED, chain EXECUTED); block B = a
  second output with a 32×24 border; decode command has no scale (format bits 6–9 only; output 4:2:0 planar); the verified-owner mark =
  warning icon 0x12a next to the photographer / copyright names on display mode 2 of the playback screen (fields read at two ROM sites,
  flag = unverified), mode restored from settings id 0x120; 0x40150000 = the JPEG encoder, **2026-11-20** (`K5II_M62_REPORT.md`, §49,
  `K5II_M63_RESEARCH_BACKLOG.md`).  Tests R60a–d.
- ✅ **M63 (items 1–3)** — the playback display modes executed (standard / histogram = a software float loop in task 50, > 128 M
  instructions / detailed information with DOWN–UP sub-pages / no information = picture alone), **INFO = switch code 0x09** (sweep +
  confirmation, cycle 0→1→2→3), the tampered-owner negative case end to end (one byte of the EXIF Artist field → verifier 2 → builder
  flag → the yellow warning icon 0x12a on the copyright sub-page, the only differing frame region vs the clean card), the resize unit's
  op table (27 codes) and its zoom jobs (rear dial = zoom view, front dial = navigation view; second output mode +0x2c UNKNOWN), block B
  = the TV encoder (NTSC 262/858, PAL 312/864 from the settings bridge 0x10224620), **2026-11-20** (`K5II_M63_REPORT.md`, §50,
  `K5II_M64_RESEARCH_BACKLOG.md`).  Tests R61a–c.
- ✅ **M64 (items 7–8; 9 left out)** — the dial chain: M61's "consumer" `0x105e7536` is KeyEvent::is_key_level(0x1e); the e-dials are
  KeyEvent key ids 0x2a / 0x2b = switch-image bytes 9 / 10 (key table 0x1077bf18, value slot = the signed byte), page arithmetic
  in the screen listeners (not derived); the 0x45 reply's payload is never read (power manager slot 7 0x105d1b84 → event 0xd0003);
  the second FR image = **KB536C.BIN = the sub-CPU** (updater map: flash base 0x80000 = its link address; KB536S = the XOR-coded FM3
  SR controller, KB536B = the tail), an FR-family MCU with 512 KB flash at 0x80000 (INFERRED), its 0x46/0x48 TX handler = the 91-byte
  report in 7 chunks with payload 9/10 ← sub-CPU RAM 0x3411e/0x34144 (the dials); item 9 (service engine) not re-attempted,
  **2026-11-20** (`K5II_M64_REPORT.md`, §51, `K5II_M65_RESEARCH_BACKLOG.md`).  Test R62a.
- ✅ **M65 (items 1–3)** — **the dial law (EXECUTED, 5 runs)**: switch-image byte 10 (rear e-dial 0x2b) = a signed count of detents, the
  menu page index moves by it (+2, +1, +5, +3, +2, −2, −7); byte 9 (front e-dial 0x2a) = one tab group per non-zero report in the sign's
  direction; 0 = nothing (M56's "acceleration" was the script's counts); flips 150 ms after the report, the slot-6 readers of task 2 are
  the status/info readers; the menu's consumer never calls the KeyEvent slots with the dial ids (slot 5 = changed-bits image, read 2.4 s later by tasks 48/2); its code not located.  **The sub-CPU (KB536C) receives its switch image over serial channel 3 (I/O 0x80)**
  from a further device — commands 0x31/0x33 → 0x34100, 0x39/0x3a/0x3b/0x64 → 0x34115.. (0x3411e = dial A), bulk 13/14-byte exchanges →
  0x34113 / 0x34140 (0x34144 = dial B), handshake via the channel-2 port expander; no port sampling, physical switch map one hop further
  out (UNKNOWN).  **Resize unit +0x2c/+0x2e = low 4 bits of the source/destination addresses** (Nikon Hacker model + K-5 II accessor masks
  0xf + executed OSD/zoom descriptors) — M63's "expanded mode" withdrawn; +0x10/+0x12 = initial phases; +0x18/+0x1a 13-bit (the zoom
  builder's 10240 arrives as 2048); zoom canvas 10240 × 7680 → four 2:1 passes; the hardware's rendering of the zoom job UNKNOWN,
  **2026-11-21** (`K5II_M65_REPORT.md`, §52, `K5II_M66_RESEARCH_BACKLOG.md`).  Tests R63a–b, suite 151/151.
- ✅ **M66 (items 1–4)** — the converter driver's complete descriptor → register map (four source / four destination addresses, pitches,
  phases, 13-bit size, 12-bit ratios, 4-bit nibbles, coefficient block): the zoom descriptor carries nothing that explains the 10240 ×
  3040 strip and the Nikon / K10D readings add no field → **no offline oracle** for the zoom rendering; **the menu's dial consumer located by a read watch** (`_m66c3`): serial task → input task → controller per-state listener dispatch (`0x105e5796..`, slots +0x28/+0x30) → **mode-class key-record handler `0x102aeff8`** (vtable slot 13/7 of four display-manager mode classes) → display manager picks the next mode object; arithmetic in its callees not read; the KB536C
  channel-3 **command set** tabulated (0x31/0x32/0x33 state blocks, 0x38–0x3b, 0x60–0x65, 0x6a/0x6d, 0x70–0x73/0x78, 0x91/0x93, 0xc5/0xc7, 0xef,
  bulk 13/14/32-byte exchanges; capability gates 0x34128 bit 8 / 0x34114 bit 4) and the **FM3 image re-decoded and searched: it does not
  parse these codes and uses MFS channel 4 only → the MB95F698K is the inferred device** behind channel 3 (its firmware is not in the
  update file); the record's bytes 12–16 are **derived** by the builder (ROM descriptor table 0x1077c068 + two state objects at record+0x10c/
  +0x144 queried with ids 0/1/5/0x38/0x39, written through key ids 0x31–0x33) — image byte 12 is not payload 12, **the mode-dial position
  (payload byte 1, clamped) is key id 0x32 (byte 15 & 0xf)**, M64's 0x2f label withdrawn, **2026-11-21** (`K5II_M66_REPORT.md`, §53,
  `K5II_M67_RESEARCH_BACKLOG.md`).  Tests R64a–b, suite 153/153.
- ✅ **M67 (items 1–4)** — **the page arithmetic read**: the dial record goes input task → page object → UI task, whose page handler `0x102079ca` maps UI sub-codes 0x2f/0x30 (forward/backward, count = value) and 0x2d (group) onto the **ring stepper `0x10230824`** — index of the tab id in the 14-entry ring [1 2 3 4 5 8 9 a b c e f 10 11], ± (count mod 14), one wrap; group = hand-written next/prev table — result → DM slot 67 `0x102b1474` → post → task 58 transition (posted ids 0xa/0xe/0x9/0xe = the pages seen); the zoom job closed as "no offline oracle" (what would settle it listed); **the sub-CPU report
  decoded field by field**: table `0x1077c078` (payload byte, mask, shift; 16-bit pairs for ids 10/0x24/0x3d) behind the report class
  `0x1077d9ec` (getter slot 5 `0x10496462`, boolean slot 7) — id 1 = byte 1 bits 0–4 = the 5-bit position counter, 0x1f/0x20 = dial A
  nibbles, 0x21–0x23 = dial B bit fields (the dials are whole-byte keys to the KeyEvent path but nibble/bit fields to the field readers);
  KB536C's own consumers of 0x34100–0x3414f tabulated; **the "state objects" are the current / previous report objects**: the builder
  queries fields 0/1/5/0x38/0x39 → record bytes 14–16 (key 0x32 = byte 15 & 0xf = clamp(field 1) = mode dial), M66's loop attribution
  corrected (0x104b7fb4 merges pending edge bytes), byte 12 = an enumeration (0,1,2,3,9; 0xf none) read by `0x104b8488`, writer not
  isolated, **2026-11-21** (`K5II_M67_REPORT.md`, §54, `K5II_M68_RESEARCH_BACKLOG.md`).  Tests R65a–c, suite 156/156.
- ✅ **M68 (items 1–5)** — **the dial chain's last link read**: the UI input poller (task 2) scans virtual key ids 0x2a–0x36 through the
  facade (`0x1059670a` active?, `0x105969ae` value); **0x2d/0x2e = front dial > 0 / < 0, 0x2f/0x30 = rear dial > 0 / < 0, value = |count|**
  → the page handler → ring stepper (M67); EXECUTED with sub-CPU-encoded bytes (two's-complement law holds); the report fields mapped to
  their consumers (controller decoders, ~30 UI wrappers, builder, status formatter; names from the key scripts: button byte, INFO/playback
  bits, pad nibble, lever, mode-dial counter; "-%03dm" field 0x3d); **record bytes 12/13 = enumerations of payload byte 4's low nibble**
  (`0x104b8488`, `0x104b7b04` table `0x107812d4`; writers `0x104b8164`/`0x104b817c`); the field readers read the 0x46 store, the dial path
  the switch record — the model never puts the scripted bytes in the store (UNKNOWN which reading the real device fits); the histogram page not reached within 590 M instructions after the decode, nor within the 1.6 G run `_m68h2` (task 50 computed 1.58 G instructions over 79 s of camera time; the loop does not terminate on the model's planes; why it does on the camera UNKNOWN),
  **2026-11-21** (`K5II_M68_REPORT.md`, §55, `K5II_M69_RESEARCH_BACKLOG.md`).  Tests R66a–c, suite 159/159.
- ✅ **M69 (items 1–3)** — **correction: the UI field table decodes the sub-CPU's 22-byte status report 0x42** (copy routine lengths 5/11/22/25/91 for 0x40/0x41/0x42/0x43/0x46; 0x46 has its own table `0x1077c4a0`), the dial path reads 0x41 — a scripted 0x42 reached every reader, 0x46 posts none; 0x42's bytes 9/10 are init-only zeros on the sub-CPU (reserved); **the UI event id space mapped**: physical keys 0x00–0x29 + virtual ids 0x2a–0x36 (0x2a/0x2b/0x2c/0x33/0x36 =
  position switches "moved" (keys 0x1a, 0x1b, 0x24, 8, 0x33), 0x32 = record byte 12's class changed, 0x34 = byte 13 changed, 0x35 = the
  mode dial moved; listeners counted — 0x32 → 38 and 0x35 → 37 screens, the dials 7–19 each); **payload byte 4 = a lens-side code** on the
  sub-CPU (54-case parameter table `0xf1b4c`, the bits 2–6 summed into `0x3f014`; INFERRED) and on the main CPU the nibble classifier
  `0x104b8488` (0–3 → 4, 9 → 8, else itself; the all-ones model payload → 0xf) and the byte-13 table `0x107812d4` behind record bytes 12/13,
  consumed by the controller's mode handlers `0x105e6194`/`0x105e6226` and the virtual ids 0x32/0x34, **2026-11-21** (`K5II_M69_REPORT.md`,
  §56, `K5II_M70_RESEARCH_BACKLOG.md`).  Tests R67a–c, suite 162/162.
  Tests R53a–e, suite 119/119.
  **EXECUTED:** after the power-off transition the firmware loops on sub-CPU command 0x70 every 8 ms by design (waiting for the power
  cut), drives GPIO 0x5ae low, notifies the media service (slot 0x28 descriptor) and writes the card's cluster statistics into the
  settings block — no device write; a retained block is overwritten at 0.8 M of the next boot by the ROM defaults (`0x104895bc`) →
  Initial Setting (condition = M52 #1); the 1-byte acknowledgement does not complete the 0x45 request, the message does; with it no
  semaphore wait remains at the end of a run; the record builder's second half maps the 0x46 block into bytes 12–16 with ROM tables
  and a three-record history (dials still unlocated). Tests R48a/b, suite 105/105.
- ✅ **K-5 IIs 1.07 hand-off verified (2026-11-22)** (`K5II_RELATED_WORK_K5IIS_107_HANDOFF.md`, reply `K5II_REPLY_TO_K5IIS_107.md`, tests R68a–c, suite 165/165): the boot block's `0x100f0ca4` is an **SD raw-sector recovery loader**, byte-identical to 1.07 (entered when GPIO `0x5a3`.6 = 0 and `0x5a8`.0 = 1; header word + five marker pairs; 0x750-byte RAM flasher), our M23 "kernel driver init" was that loader and the I/O blocks `0x4e/0x5e/0x6e` are FR reload timers (EXECUTED `_hb0/_hb1`: with `0x5a8`.0 = 0 the branch is skipped and boot, link and screens are identical; port-write diff = the branch's own writes); `CRE_RECOVERY_FW` writes the recovery **card** through device 0xb0 (not flash; row 52 corrected); **Display Color = settings id 0x19e = the theme index of palette entries 203..221** (EXECUTED `_dc0/_dc3`: LUT differs only there, status-screen background index 210 recolours, icons untouched); palette / theme records byte-identical across body and version; icon bank 2 = our second id range. New switches `P3NTAX_RESET_MODELS_OFF`, `P3NTAX_SETTING_PRESET`.
- **Boot continuation** — RESOLVED in M23 (reset-path models; boot task starts all 60 tasks). **Power-on (M24):** the controller runs its init up to its worker's synchronous sub-CPU command, which waits forever for a reply; go bits and session creation stay host until a sub-CPU reply model exists (M25 #1).
- **Sub-CPU protocol** — transport and framing ESTABLISHED (M25, `K5II_CPUCOM_LINK_INVESTIGATION.md` §7); the sub-CPU's real reply payloads and power-up messages (cmds `0x40..0x5e`) UNKNOWN → M26 #1.
- **Display completion** — modelled in M22 (`DmaIrqModel`: `0x40060010/0x40060012`, vector 22); the DMA unit's real timing/bit semantics remain UNKNOWN (hypothesis). LCD frame interrupts (vectors 24–29, I/O `0x580..`) not modelled.
- **Reset-path handshakes** — I/O `0x5e` bit 2, GPIO `0x5a8`, units `0x40070000/0x400e0000`, `0x5c005000` are modelled as hypotheses (M23); their silicon meaning and timing remain UNKNOWN.
- **Consumer UI controller** — not located; now searchable in the boot-built object graph (U-03).
- **SD host controller / card-detect path** — the media-service object is registered at boot by firmware (M20), but its sector reads need hardware; the host card object serves them (M19). Physical mapping of the `0x80000000` pool window UNKNOWN (U-05).
- **Second code bank `0x10800000..0x10980000`** — dense FR code with few references from the main bank; linkage UNKNOWN (U-14).
- **Vendor-specific service calls** (`−0xa2/−0xa3/−0xa6/−0xa8/−0xab/−0xac/−0x81/−0x83/−0x87`, `0x100f9356`) unnamed (U-13).
- **Capture→Digital-Filter linkage** — not statically resolvable (runtime-computed factory); needs
  emulation (breakpoint `0x104c7560`/`0x10653450`). → M6.
- **Packed tail / DSP firmware** (`0xa80000–0xac0000`) + DSP `C:\KB%03d.ADJ` — foreign/compressed
  format; not decoded. (The Custom Image tables are not here but in the main ROM: `K5IIS_107_CUSTOM_IMAGE_COLOUR_TABLES.md`.)
- **Develop-config producer** into `0x102bxxxx` (native Custom Image, lower priority).
- **Movie `[modeconfig+0x18]`** value (native video-ISO ceiling) + gate `0x104f786e` runtime state —
  dynamic-only.
- *(Resolved: byte-exact re-encoder ✅; 2nd-region/tail roles ✅ characterized; video-ISO gate/clamp ✅.)*
