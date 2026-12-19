# Mod analysis report — `PENTAX` → `P3NTAX`

**Workbench:** `interfaces-branch/tools/p3ntax_workbench.py` (M2). **Mode:** offline analysis /
modeling only — **no installable image produced, nothing written to the camera.** 2026-10-21.

## 1. Objective
Model changing the camera's text branding `PENTAX` → `P3NTAX` (same length) and report every
consequence, without touching model ID, firmware version, or update-compatibility metadata.

## 2. Target identification (step 1–3)
32 occurrences of `PENTAX` in the decoded image (`c551371f…`), classified:

| Class | Where | Verdict |
|---|---|---|
| **Update / model metadata** | header `0x32`,`0x55`,`0x7e`,`0x85`,`0xb0`; 2nd-image header `0xa0001e`/`0xa00040`; tail footer `0xabff9e`/`0xabffbf` | **OFF-LIMITS** (model-id/version/compat) — workbench refuses |
| **Service-center strings** | two blocks `0x3008–0x3160` & `0xa41c–0xa574` (`PENTAX_Itabashi JP`, `PENTAX_France`, `PENTAX_UK`, …) | support/contact data, not branding |
| **ICC color profile** | `0x793552` (`Copyright … PENTAX`), `0x793584` (`PENTAX Adobe RGB`) | color-profile metadata, not branding |
| **EXIF Make tag** | **`0x775ad0`** standalone `PENTAX` | **chosen target** |

**Displayed-branding finding:** the camera's *on-screen* logo is a **graphic**, not a text string
(no `LOGO`/`SPLASH`/opening-screen string exists; the version/info screen renders the *protected*
model string `PENTAX K-5 II`). The one clean, user-visible **text** branding is the **EXIF `Make`
tag** at `0x775ad0`, written into every photo's metadata by the EXIF stamper (`ref 0x1047e298`,
paired with the `Model` string `PENTAX K-5 II` at `0x1047e288`). It is a photo-metadata string,
**not** the firmware model-id/version/compat metadata the task protects. Changing it alters the
`Make` field shown by photo viewers. *(To change the on-screen logo instead would require editing
a bitmap resource — out of scope for a text-length-preserving patch.)*

## 3. The modeled change (step 4)
```
offset 0x775ad0 (runtime 0x10775ad0)
before: 50 45 4E 54 41 58 00 …   "PENTAX\0…"
after : 50 33 4E 54 41 58 00 …   "P3NTAX\0…"
          ^^     one byte: 0x45 'E' -> 0x33 '3'
```
Length unchanged (6 bytes) → **no shift**; every following offset, pointer and the whole memory
layout stay identical.

## 4. Verification (step 5)
| Check | Result |
|---|---|
| Old bytes match firmware | ✅ `b'PENTAX'` present at offset |
| Same length (no reflow) | ✅ 6 → 6 bytes |
| Protected-metadata guard | ✅ not protected (EXIF Make ≠ model/version/compat) |
| Region | main image (code/**data**) |
| Code impact / instruction boundaries | ✅ **none** — target is a NUL-terminated string/data resource, not executable code; no instruction is split or altered |
| References | ✅ exactly **1** `ldi:32` pointer → `0x1047e298` (EXIF Make writer); pointer value unchanged (same address, same length) |
| Integrity — main-image sum-to-zero | ⚠️ residual `0x00000000` → **`0xffee0000`** (delta `0xffee0000` = `-0x120000`, from `E→3` in the `"PENT"` word). The boot-time big-endian sum-to-zero check (M1.3) would **FAIL**. |

## 5. Consequences & what a real application would require
- **Functionally safe as a byte edit:** data-only, same length, one well-understood reference, no
  code/pointer/layout disturbance. The *only* broken invariant is the whole-image checksum.
- **To actually pass boot:** the main-image sum-to-zero would need the checksum word rebalanced by
  `+0x120000` somewhere in `[0, 0xa00000)`. **This workbench does not do that** (it would be a step
  toward producing an installable image — out of scope / boundary). It is reported as a consequence
  only.
- **Re-packaging** (XOR re-encode via `k5ii_fw.py`) and flashing are **not** performed.

## 6. Remaining uncertainties
- Whether the **on-chip power-on reset ROM** enforces the sum-to-zero (M1.3: it's the likely
  checker, but unseeable). If some additional on-chip check exists, a rebalanced image might still
  be refused — unprovable offline.
- Whether photo apps display the `Make` tag verbatim (they do by convention, but rendering is
  app-specific).
- The on-screen logo bitmap's location/format (not pursued — this task was text-length-preserving).

## 7. Boundary
Analysis and modeling only. No modified image was assembled, no checksum was rebalanced, nothing
was re-encoded for flashing, and nothing was written to the camera. The workbench (`analyze_patch`)
returns a report; it has no path that emits an installable `.bin`.
