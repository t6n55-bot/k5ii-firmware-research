# K5II Custom Image — Phase 3: finding the real JPEG color engine (M4)

> ⚠️ **CORRECTED 2026-12-23.** On the K-5 IIs 1.07 the Custom Image colour matrices and tone curves were found in the **main FR
> ROM**, not in the DSP. The "DSP-resident" statements below are superseded; see `K5IIS_107_CUSTOM_IMAGE_COLOUR_TABLES.md`.
> K-5 II 1.04 is not checked yet. The text below is kept as the original record.

Offline static RE. Two parallel paths — **A) native Custom Image**, **B) Digital Filter** — to
determine where the JPEG look lives and what's modifiable. Research only; no camera write, no
persistent calibration writes. 2026-10-21. Reference: `K5II_MASTER.md`.

**Labels:** **VERIFIED** = read from ROM (addresses) · **HYP** = inferred, confidence noted.

---

# Path A — Native Custom Image

### A1. Develop-config producer — HYP (medium; not fully pinned)
The `0x102bxxxx` develop-config consumer reads a **passed-in struct** (it refs the AE accessor
`0x104a59e8` only once in the whole region), so the per-profile values (ImageTone ID + sat/hue/
contrast/sharpness) come from a **settings struct** populated from the menu/NVRAM and sub-CPU
**CPUCOM InformationData** (`0x10495462` / table `0x1077BD84`), then forwarded to the DSP. The exact
producer function was not pinned. **Correction:** the earlier "tone builder `0x106bbc30`" has **179
callers** and looks like a **generic utility** (byte/string handling), **not** a dedicated tone
builder — treat that Phase-2 label as retracted.

### A2. Profile IDs + selection — VERIFIED negative
No Custom Image profile-ID enum or dispatch is identifiable in the FR ROM (names are localized/icon
resources). Selection is by a numeric ID handled opaquely and forwarded to the DSP.

### A3/A4. Where the color science lives — VERIFIED (negative in FR) + HYP (DSP-resident)
- A discrete **DSP owns image processing** (VERIFIED): service menu `DSP CHIP VER` (`0x107a0324`)
  and **`DSP ADJ DAT CAMERA⇒SD`/`SD⇒CAMERA`** (`0x107a00d0`/`0x107a00e8`) read/write **`C:\KB%03d.ADJ`**
  (`0x107a0060`) — the DSP has its **own adjustment/calibration data block**, loaded via a
  **persistent flash write** (the dangerous path). 20 `DSP` refs total.
- The only matrix/tone tables in the FR image are the **Digital Filter** ones (Path B); candidate
  tables at `0x10004xxx` are **EXIF/IMGP metadata** (`IMGP` marker @`0x10004038`), not Custom Image.
- **HYP (med-high):** per-profile Custom Image color science is **DSP-resident** — in the packed-tail
  DSP firmware and/or `C:\KB%03d.ADJ`; the main CPU sends a **profile ID + deltas**, not matrices.

### A5. Packed-tail format `0xa80000–0xac0000` — VERIFIED (structure)
A **packed DSP firmware image**, not FR code, not statically decodable. Structure (direct byte
analysis): **~80 KB near-max entropy ~7.96** (compressed/encrypted, `0xa80000–0xa94000`), then
**~176 KB structured data** (entropy ~6.9, `0x8000`-periodic records with +1 increments & high-bit
toggles — organized DSP tables/planes, **not** compressed), then a footer (`PENTAX K-5 II` +
`a55a5aa5` @`0xabfff4` + checksum @`0xabfffc`, recomputed per build per M5). Essentially zero padding
in 256 KB. **Identifiable as DSP-resident structured data; not identifiable as per-profile Custom
Image matrices from bytes alone** (would need the DSP packing/format spec).

### A6. JPEG capture vs in-camera RAW develop — HYP (low-med)
Both expected to route through the DSP develop; RAW is the pre-develop sensor data saved separately,
so "RAW untouched" holds trivially. Not statically verified.

### Path A bottom line (revised per Phase-4 Task D — epistemics corrected)
**No FR-ROM Custom Image profile table has been *identified*, and the evidence points (HYP, med-high)
to the color science being DSP-resident.** But — **correction to the earlier "not achievable":**
absence of an *identified* FR-ROM table is **not proof** that all native profiles are DSP-resident or
inaccessible. The honest status is **"NOT CURRENTLY DEMONSTRATED,"** not "impossible":
- VERIFIED: no reversible FR-side lever *found* so far; DA/DAC SYSPARAM values empirically do nothing
  to normal JPEGs; the DSP owns image processing and has its own `ADJ`/firmware.
- NOT proven: that the native profile parameters are *entirely* DSP-resident, or that no FR-side
  develop-config path could influence them. The develop-config *producer* (A1) was not traced, and
  the packed tail was not decoded.
⇒ **Keep native Custom Image OPEN as a lower-priority investigation** (next probe: trace the
develop-struct producer into `0x102bxxxx` to its origin — does an ImageTone ID / full params flow,
and is any of it FR-settable?). The *demonstrated* path today remains Path B.

---

# Path B — Digital Filter

### B1. Pipeline map — VERIFIED (HIGH)
A **filter container** built by `0x104c7560` aggregates **18 filter sub-objects** at fixed member
offsets (+0xd4 … +0x57c), each via its own ctor (`0x10649c90`, `0x10649ec8`, `0x1064a494`, …,
`0x106a0180`). Container vtable `0x107c0920`; per-filter vtables + RTTI names interleave in
`0x107bbf90–0x107bc600` (`(DigitalFilterServiceBase)` `0x107bcfc8`, `(DigitalFilterCross)` `0x107bc10c`,
`(DigitalFilterCustom)` `0x107bc14d`, `(DigitalFilterExtractColor)` `0x107bc290`, Hdr/Monotone/Color/
WaterColor). **Correction:** many of the "~94 ldi:32 refs" into that region are **vtable-pointer
stores in ctors**, not coefficient reads; the genuine coefficient data is the kernel block
`0x107bbfe0`, tone ramp `0x107bc000`, Q8 matrices `~0x107bc020+`, tone data `0x107bc004`.

### B2. Apply mechanism — VERIFIED (FR builds config) + HYP (HW does pixels)
The filter FR code **reads the coefficient tables and builds a working config** — VERIFIED at
`0x1064a8be`: a loop copies **0x22 bytes from tone data `0x107bc004`** into a stack buffer, then a
**`switch` on a filter-strength parameter (r8, 0–8)** selects the variant. This is coefficient/config
*preparation*, not an inline per-pixel FR loop. **HYP (med-high):** the per-pixel pass runs on the
Milbeaut **hardware ISP** (Phase-1: heavy pixel work is HW; full-res throughput rules out FR
per-pixel). ⇒ **FR selects/prepares coefficients per filter+strength; HW applies them.**

### B3. Film-sim capability — HYP (strong)
The operator set is exactly a film-sim's global toolkit: **3×3 Q8 color matrix + tone/gamma curve +
convolution kernel**, plus semantic filters `ExtractColor` (selective color), `Color` (tint),
`Monotone` (B&W toning), `Cross` (cross-process color shift), `Hdr`, `WaterColor`. A matrix + tone
curve + sat/hue can emulate a film sim's **global** color/contrast behavior (the standard film-sim
approximation). **Cross and Monotone are the closest existing analogues to creative film looks.**

### B4. Capture vs playback — CRITICAL, HYP (medium) — the key unresolved item
One shared filter engine serves the filter menus. The capture-path invocation could **not be
statically pinned** (the service is **vtable-dispatched**; no `ldi:32` xrefs to its methods).
Architecture + documented K-5 II behavior: Digital Filters are offered **at capture** (Rec menu:
Toy Camera, Retro, High Contrast, Extract Color, Soft, Starburst, Water Color, Custom) **and at
playback**. **Capture filters apply to JPEG only — RAW untouched** (matches the goal). Confidence
**medium** (rests on architecture + camera docs, not a traced capture→filter call).

### B5. Extensibility — HYP (medium)
Each filter is a **code class** (own vtable + handlers) → a genuinely new filter *type* needs new
code. **But coefficients are data**, selected by a strength/variant parameter → a new *look* that
fits an existing class's parameter space (a new Color/Cross/Monotone variant) is a **data-level
change** (workbench-modelable). **`DigitalFilterCustom` (`0x107bc14d`) is a user-parameterizable
filter — the strongest lead for an adjustable custom look without new code.**

### B6. Limitations vs native Custom Image
- DF is an **effect applied on top of** the base render, **not** the base JPEG look.
- Capture DF is **JPEG-only**, adds **per-shot processing time** (FR config + HW pass), and is a
  **menu selection**, not a persistent profile.
- **But its coefficients are editable data** (unlike Custom Image's DSP-resident science) — so **DF
  is the one creative-look surface that lives in analyzable, editable firmware.**
- Editing DF coefficients is a **firmware patch** (not a reversible SD/SYSPARAM change) → analysis/
  modeling only under the project boundary.

---

# A vs B — evidence-backed comparison
| | Native Custom Image (A) | Digital Filter (B) |
|---|---|---|
| Where the look lives | **DSP** (packed tail / `C:\KB%03d.ADJ`) — foreign format | **FR ROM**, coefficient **data tables** (`0x107bbfe0–0x107bc600`) |
| In analyzable firmware? | ❌ No | ✅ Yes (verified) |
| Editable offline? | ❌ Only via persistent flash `ADJ` write (dangerous) | ✅ Coefficients are data; modelable in M2 workbench |
| Reversible (SD/SYSPARAM)? | ❌ No lever (empirically confirmed) | ❌ No (editing = firmware patch) — modeling only |
| Is it the *base* JPEG look? | ✅ Yes (the default render) | ❌ No (an effect on top, menu-selected) |
| Applies at capture, RAW untouched? | ✅ (base render) | ✅ at capture (HYP med), JPEG-only |
| Cost to add a custom look | New DSP science — out of scope | Data edit to an existing class (Custom/Cross/Monotone) — firmware patch |

**Conclusion (revised Phase-4):** the *elegant* goal (a reversible, SD-loadable custom **Custom-Image**
profile) is **not currently demonstrated** — the engine *appears* DSP-resident (HYP) and no FR-side
lever has been found, but that's not proof of impossibility (Task D); native stays open, lower
priority. The **demonstrated** creative-look surface is **Digital Filter**: its operators are
FR-resident editable data, but using them means a **firmware patch** (modeling-only here) and the
look is an **effect**, not the base profile.

# Ranked realistic strategies
1. **Model a coefficient edit to `DigitalFilterCustom` / Cross / Monotone** via the M2 workbench
   (data-level, workbench-verifiable) — closest to an FR-resident "custom film look." *Firmware
   patch; modeling only.* **Best ratio of feasibility to payoff.**
2. **Re-tune an existing capture filter's matrix/tone** (e.g. Cross → a target film color shift) —
   data edit, same caveat.
3. **New filter *type*** (new FR class) — high effort, needs new code; low confidence.
4. **Touch the native Custom Image / DSP science** — only via `C:\KB%03d.ADJ` persistent flash
   calibration write or unpacking the DSP firmware; **out of the reversible/offline boundary** and
   high brick-risk. Not recommended.

# Biggest unresolved (Phase-3 follow-up)
Statically confirm the **capture→filter invocation** (resolve the vtable dispatch from the capture/
JPEG-encode path) to *prove* capture-time application and identify exactly which filters run at
capture. This is the one claim resting on architecture+docs rather than a traced call.

# Boundary
Offline analysis + modeling only. No modified image produced or flashed; no `ADJ`/calibration writes.
