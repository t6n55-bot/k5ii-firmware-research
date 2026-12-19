# K5II Digital Filter capture pipeline (M4 Phase 4, Tasks A+B)

Offline static RE connecting Digital Filter settings → coefficient tables → the JPEG. Research only;
no camera write. 2026-10-21. Reference: `K5II_MASTER.md`, `K5II_custom_image_phase3.md`.
**Labels:** **VERIFIED** = read from ROM · **HYP** = inferred (confidence noted).

## Task A — Capture pipeline

### A1/A2. Filter container methods — VERIFIED; capture invocation — UNRESOLVED (honest)
- Container vtable **`0x107c0920`** (6 slots): slots[0–3] = small stubs (`0x1066aa32/66/6a/6e`);
  **slot[4] `0x10653450` = the APPLY/process method** (invoked `call @(vptr,#0x2c)`, shared with
  vtable `0x107bcf28`); **slot[5] `0x10674294` = destructor** (frees members +0x38/+0x3c). Built by
  ctor `0x104c7560`.
- **Capture→filter invocation could NOT be resolved.** The container ctor `0x104c7560` has **no
  resolvable callers** — not a short call, no `ldi:32` ref, and **not in any vtable or fn-table**
  (`resolve.py vtof`/`table` both empty). So the create+invoke path is reached through a
  computed/factory dispatch that static analysis can't follow from here. **The capture-vs-playback
  determination therefore remains architecture/docs-based (medium confidence), not a traced call** —
  the same wall Phase 3 hit, now *confirmed* to be genuinely vtable-hidden (not merely unfound).

### A3. Capture vs playback filters — HYP (medium, docs+architecture)
Documented K-5 II behavior: capture (Rec menu) offers a **subset** — Toy Camera, Retro, High
Contrast, Extract Color, Soft, Starburst, Water Color, Custom; playback offers more. One shared
engine (the 18-filter container) serves both. The capture-subset gating was **not** found as a
traced check (vtable-hidden, above).

### A4/A5. Ordering + buffer — HYP (medium, from operator semantics)
The operators are **RGB-domain** (3×3 Q8 color matrix + per-channel tone curve + spatial kernel) →
the filter runs on a **developed RGB/YUV buffer** (not raw Bayer — a color matrix needs demosaiced
RGB; not decoded JPEG — that's a playback re-encode path), **in the develop stage, before JPEG
encode**. Medium confidence; not traced to a buffer stride.

## Task B — Parameter mapping

### B5. Labeled map of `0x107bbf00–0x107bc600` — VERIFIED
The region **interleaves three kinds of data** (this is why the earlier "~94 refs" was misleading):
- **Vtable slots** `[fnptr][0x00000000]` (8-byte pairs): per-filter 6-slot vtables at `0x107bbee4`,
  `0x107bbf1c`, `0x107bbf90`, `0x107bc0c4`, `0x107bc240`, `0x107bc2bc`, `0x107bc32c`, `0x107bc43c`,
  `0x107bc4a0`, `0x107bcf28`, `0x107bcfe4`, … (one per filter class).
- **RTTI name strings** (ASCII): `(DigitalFilterAfterCare)`@`0x107bbf64`, `(…BaseMake)`@`0x107bbfc8`,
  `Cross`@`0x107bc10c`, `Custom`@`0x107bc14d`, `ExtractColor`@`0x107bc290`, `Monotone`@`0x107bc372`,
  Hdr/Color/WaterColor.
- **Coefficients (the real image-processing data):**
  - **KERNEL** @`0x107bbfe0` (0x24 B): convolution kernel, center `0x001c`/`0x0020`, surround `0xffe0`.
  - **TONE/GAMMA RAMP** @`0x107bc004` (**0x22 B = 17×u16**: `0080 0090 00a0 … 0100 0120 … 0200`):
    a monotonic tone curve. **VERIFIED consumed** — apply `0x1064a8be` copies exactly these 0x22
    bytes into a work buffer, then `switch(r8)` (strength 0–8) selects a variant.
  - **COLOR MATRICES** @`~0x107bc026+` (Q8 3×3): `0x0100`=1.0 diagonal, off-diagonals `0x0021`(+33)/
    `0xffdf`(−33)/±22/±11 — multiple RGB matrices.

### B1–B4. Custom / Cross / Monotone, and the apply mechanism — VERIFIED (partial)
- The three filters' RTTI names are located (`0x107bc14d`/`0x107bc10c`/`0x107bc372`); each has its own
  6-slot vtable + ctor among the 18.
- The **verified coefficient consumer `0x1064a8be`** belongs to the filter class with vtable
  **`0x107bbf90`** (slots `0x1064a4de`/`0x1064a512`) — a base/make filter. The **tone-ramp copy +
  `switch(r8)`** is the **shared apply mechanism**; per-filter variation is via the strength
  parameter.
- **Coefficient destination:** the tone ramp is copied into a **stack/work config buffer** — a
  prepared config (consistent with "FR builds config, HW applies"). The kernel + matrices have **no
  direct `ldi:32` refs** → they're reached via **computed offsets from the loaded tone-ramp base**
  `0x107bc004` during apply.
- **Not completed:** mapping each *named* filter (Custom vs Cross vs Monotone) to its *specific*
  matrix/curve. Only the shared mechanism is pinned.

## Unresolved (flagged)
1. **Capture→filter dispatch** (vtable-hidden) — can't confirm capture-time invocation or the capture
   filter subset by a traced call. **The central open item.**
2. **Per-filter coefficient selection** (which matrix/curve per named filter).
3. **Buffer type / encode ordering** — RGB/YUV-before-encode inferred from operator semantics, not
   traced to a buffer.

## Boundary
Offline analysis only. No modified image produced or flashed; no calibration writes.
See the companion Task-C report `K5II_df_coeff_mod_report.md`.
