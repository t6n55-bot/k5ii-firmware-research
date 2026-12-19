# K5II Digital Filter — Phase 5: emulator-free preview + coefficient correction (M4)

Offline implementation phase. Reference: `K5II_digital_filter_capture.md`, `K5II_df_coeff_mod_report.md`.
No camera write; no installable firmware. 2026-10-21. **VERIFIED** = read from ROM · **APPROX/HYP** = not verified.

## Task A — Coefficient interpretation CORRECTED (important)
**The 17×u16 table at `0x107bc004` is NOT per-pixel tone-curve samples — it is a strength→intensity
lookup.** Disassembly of `0x1064a8be`:
1. Copies the 0x22-byte table into a stack buffer (`r14-0x22 … r14-0x01`).
2. **`switch(r8)`** where `r8` is the **filter-strength parameter, signed −8…+8** (cases `0,1,2,3`,
   `4..7`, `8`, and `0xf8..0xff` = −8..−1). Each case does `lduh @(r14,-N)` — picking **one** word by
   index: strength −8 → table[0] (`0x80`), strength 0 → table[8] (`0x100` = 1.0× in Q8), strength +8
   → table[16] (`0x200` = 2.0×).
3. The selected value then **scales downstream operators** (`0x10651eb4`, `0x106515d6`).

⇒ The table maps the **user's 17-step strength slider to an intensity multiplier** (0.5×…2.0×,
center 1.0×). It is **monotonic by design**. **Per the directive, the earlier "raising a value lifts
shadows" reading (Phase 4) was WRONG and is retracted** — raising `table[i]` makes *that strength
setting more intense*, and if it exceeds `table[i+1]` it **breaks the monotonic strength mapping**
(a higher strength would then map to a lower intensity). (Confirmed: the Phase-4 example edit
`0x0090→0x00e0` actually breaks monotonicity — the upgraded workbench now flags it; see Task B.)
- **Numeric domain/scaling:** Q8 fixed point (`0x100` = 1.0). Range `0x80`(0.5×)–`0x200`(2.0×).
- **Interpolation:** none — it's a direct 17-entry index by strength (no interpolation).
- **Which filter consumes it:** the base/make filter class (vtable `0x107bbf90`); the strength-LUT +
  `switch` is the **shared** apply mechanism across filters (per-filter matrix/curve selection still
  not individually pinned).

## Task B — P3NTAX workbench upgraded (`p3ntax_workbench.py`) + regression tests
- **Data-region annotations** (`DATA_REGIONS`): the verified DF coefficient tables are registered —
  kernel `0x107bbfe0`, **strength LUT `0x107bc004`** (kind `lut-monotonic`), Q8 matrices `0x107bc026`.
- **Data vs code classification:** a patch in an annotated region is reported as **DATA (label)** with
  **no spurious "instruction boundary"** line (fixes the Phase-4 mislabel where the LUT read as "code").
- **Monotonicity detection:** for the `lut-monotonic` table, the workbench recomputes the table after
  the edit and **flags any break** ("a higher strength maps to a LOWER intensity — likely unintended").
- **Preserved:** instruction-boundary + reference + sum-to-zero integrity checks for code patches.
- **Regression tests** (`p3ntax_workbench.py test`, 11 checks, ALL PASS): the PENTAX branding case
  (string/data, 1 ref, checksum delta), the video-ISO gate branch (`0x679d2e`, code, boundary), the
  clamp identity (checksum stays 0), and the LUT (DATA class + monotonic-OK vs monotonic-BREAK).

## Task C — Offline JPEG preview (`p3ntax_filter_preview.py`) — built + tested
A Python tool (Pillow + numpy) that applies a **3×3 Q8 color matrix** (+ an optional *approximated*
tone curve) to an ordinary JPEG and writes **side-by-side** original/modified previews and a modified
JPEG. Built-in looks: `identity`, `cross`, `warm`, `cool`, `monotone`; `--matrix`/`--gamma`/`--lift`/
`--mono` overrides. **Tested** on a real 1920×1080 JPEG → produced `preview_cross.jpg` + side-by-side
PNGs.
- **Honesty (enforced in output):** the tool prints and documents that the **3×3 color-matrix operator
  form is VERIFIED** (matches the firmware's Q8 matrices) but the **color space, demosaic, gamma, exact
  per-filter matrices, and HW-ISP apply order are APPROXIMATED**. It applies the matrix in the 8-bit
  sRGB domain and uses a **parametric** (non-firmware) tone curve. It explicitly states it is **NOT a
  pixel-exact K-5 II render** — a design/visualization aid for candidate looks.

## Task D — Filter registration: DECISIVE STATIC BLOCKER (documented, not re-searched)
The Digital Filter container's construction (`0x104c7560`) and apply (`0x10653450`) are **not
referenced by any instruction or data pointer anywhere in the full decoded image** (main FR, 2nd FR
image, tail — all scanned):

| Symbol | short calls | ldi:32 refs | raw data-ptr occurrences (whole image) |
|---|---|---|---|
| ctor `0x104c7560` | 0 | 0 | 0 |
| apply `0x10653450` | 0 | 0 | 2 — **both are vtable slots** (`0x107bcf54`, `0x107c094c`) |

Every code reference to the two vtables (`0x107c0920`, `0x107bcf28`) is a **`ldi:32 #vtable; st r12,@rN`
constructor store** — none is a dispatch. Class hierarchy VERIFIED: base `DigitalFilterServiceBase`
(vtable `0x107bcf28`, base-ctor `0x10651598`, 26 ctor callers) → container (vtable `0x107c0920`, ctor
`0x104c7560`, 18 sub-filters). Apply = vtable slot[4] @+0x2c.

**Conclusion:** the container ctor's address is **never materialized in code or data**, so no
statically-visible path can call it. The object is created/invoked via a **runtime-computed address**
(this firmware's RTOS object-factory / CPUCOM service framework — same pattern as the SD-logger
service, which is also reachable only through a runtime vtable-dispatched factory). **The
capture-vs-playback linkage cannot be resolved statically — a genuine wall, not an unfound reference.**
**Ruled out** (with addresses): direct ldi:32 call (0), PC-relative short call (`rcall` 0), any
data-pointer table entry (0 raw occurrences image-wide), vtable/fn-table membership (`vtof`/`table`/
`vtfind` empty), capture/develop/JPEG-encode references (only the 5 ctor stores).

**Dynamic method required to break it:** run fw 1.04 in an FR/Milbeaut **emulator** with the Digital
Filter menu active, breakpoint `0x104c7560` (construct) and `0x10653450` (apply), capture the
call-stack/LR at hit → reveals the real caller and whether it's the capture or playback path. (Live
camera instrumentation would also do it but leaves the offline boundary.) No further static search
will resolve it.

## Net Phase-5 outcome
- Corrected the coefficient model (strength LUT, not tone curve) — a real RE correction.
- Upgraded the workbench (data-aware + monotonicity + regression tests, all passing).
- Built a working, honestly-scoped **offline look previewer**.
- Documented the capture-linkage **blocker decisively** → the frontier for this thread is **dynamic
  analysis (emulation)**, not more static RE.

## Boundary
Offline analysis, modeling, and visualization only. No modified firmware image produced or flashed; no
persistent/calibration writes.
