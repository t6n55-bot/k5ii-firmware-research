# Offline coefficient-modification analysis (M4 Phase 4, Task C)

A modeled, same-length edit to **one verified Digital-Filter coefficient**, analyzed with the M2
workbench. **Analysis only — no installable image produced, nothing written to the camera.**
2026-10-21. Companion to `K5II_digital_filter_capture.md`.

## Target — the tone/gamma ramp (verified consumed)
- **Table:** tone/gamma ramp @ `0x107bc004` — 17×u16, monotonic:
  `0080 0090 00a0 00b0 00c0 00d0 00e0 00f0 0100 0120 0140 0160 0180 01a0 01c0 01e0 0200`.
- **Why this one:** it is the **only coefficient VERIFIED to be consumed by a filter apply method** —
  `0x1064a8be` copies exactly these 0x22 bytes into a work buffer, then `switch(r8)` (filter strength
  0–8) selects a variant. So an edit here demonstrably reaches a filter's tone response.
- It is a **data table**, not code (monotonic curve, verified use). *Workbench note: `p3ntax_workbench`
  labeled it "executable code" because its string-heuristic only recognizes NUL-terminated ASCII as
  "data" — so the "instruction-boundary" line is a spurious mislabel here; there is no code concern.*

## Modeled edit — lift the toe (shadows)
```
offset 0x07bc006 (runtime 0x107bc006), word[1] of the ramp
before: 00 90   (0x0090)
after : 00 e0   (0x00e0)
```
Raising an early ramp point **lifts the low end of the tone curve** → a lifted-shadow / faded-film
look in that filter's output. Length unchanged (2 bytes) → no reflow.

## Workbench analysis (consequences)
| Check | Result |
|---|---|
| Old bytes match firmware | ✅ `0x0090` present |
| Same length | ✅ 2 → 2 bytes, no shift |
| Protected metadata | ✅ not protected |
| References | ✅ **0** direct `ldi:32` pointers to this word — consistent with the table being read via a **base-relative copy** from `0x107bc004` (the whole 0x22 B block is loaded, not individual words) |
| Classification | data coefficient (see workbench-note above) |
| **Integrity — main-image sum-to-zero** | residual `0x00000000` → **`0x00000050`** (delta `+0x50`, exactly the word's value change) → boot checksum **BREAKS**; would need the checksum word rebalanced (**NOT done — analysis only**) |

## Expected image-processing effect + uncertainties
- **Expected:** for the filter that consumes this ramp (the base/make filter class, vtable
  `0x107bbf90`), a shadow region that previously mapped to output `0x90` now maps to `0xe0` — **lifted
  blacks / lower shadow contrast** in that filter's rendered JPEG (a "faded" tone). The rest of the
  curve is unchanged, so highlights/midtones are unaffected.
- **Uncertainties (honest):**
  1. **Which named filters use this ramp** is not pinned (only the shared apply mechanism is) — so the
     visible effect's scope across filters is uncertain.
  2. **Capture vs playback** is unresolved (vtable-hidden) — so whether this would affect a
     *capture-time* JPEG vs only a *playback* filter is not proven.
  3. The `switch(r8)` strength variants may transform the ramp further before use, so the net curve at
     a given strength may differ from the raw table.
  4. The HW-ISP apply step (HYP) is not traced, so the exact output transfer is inferred, not proven.

## Boundary
Modeled and analyzed only. No modified image assembled, no checksum rebalanced, nothing re-encoded or
flashed. The workbench emits an analysis report; it has no path to produce installable firmware.
