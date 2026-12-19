# K5II Manual Video ISO — feasibility report (M3)

Offline static RE of the K-5 II (fw 1.04) video-gain path, to determine whether **manual video
ISO** can be enabled by a localized firmware change. Research / feasibility only — no modified
image produced or flashed. 2026-10-21. Reference: `K5II_MASTER.md`. Workbench:
`interfaces-branch/tools/p3ntax_workbench.py`.

**Labels:** **VERIFIED** = disassembly read + re-checked directly · **HYP** = inferred, confidence
noted.

---

## Executive verdict
Video ISO is held down by **two independent mechanisms**:
1. A **runtime gate** (`0x104f786e`) decides *whether* `LV_FIXED_GAIN` may override the AE gain. In
   the movie/LV-streaming path it does **not** pass → `LV_FIXED_GAIN` is ignored entirely (this is
   exactly why the owner's recordings showed no effect).
2. A **per-readout-mode ceiling** clamps **both** the AE gain and the override to
   `[modeconfig+0x18] << 13` — a **data-driven per-mode parameter**, not a hardcoded constant.

**A localized change CAN enable manual video ISO.** The cleanest, lowest-risk option is to
**neutralize the gate** so `LV_FIXED_GAIN` takes effect *within the existing movie gain range* —
which the AE already uses, so it is **physically supported**. Pushing the ceiling *beyond* the
native movie range is software-removable but **physically unproven** (§5).

---

## 1. The gate `0x104f786e` — VERIFIED (HIGH it's the override-enable; MEDIUM on exact condition)
In the gain-calc (disassembly re-verified at `0x10679d1c–d54`):
```
0x10679d24: call 0x104f786e        ; the gate
0x10679d2c: cmp #0, r4
0x10679d2e: beq 0x10679dc2  (e249)  ; gate==0 -> SKIP the LV_FIXED_GAIN override   <-- KEY branch
0x10679d30: call 0x104a59e8         ; AE obj accessor
0x10679d38: call 0x104a5a76 (r5=0x20); SYSPARAM present-check (LV_FIXED_GAIN armed?)
0x10679d44: beq 0x10679dc2          ; not present -> skip
0x10679d4e: ld @(0xa4, r4), r0      ; r0 = LV_FIXED_GAIN (+0xa4)
```
The gate function fetches a capture/mode **state singleton** (`0x1048a186` → `0xc005c278`/
`0xc005c280`), reads **mode-index 3** via accessor `0x1048b8b0` (`[[state+4]+0x20]`), and ends on a
`0x5aa5a55a` magic-init check (`0x10483eea`). It returns a bool that is **not satisfied in the
movie/LV path**, so the override is disabled there. (Which precise state bit fails in movie is not
fully pinned — MEDIUM confidence.)

## 2. The clamp `[modeconfig+0x18] << 13` — VERIFIED (HIGH)
Both gain paths are clamped to the same per-mode max:
```
0x10679cca: lsl #13, r12  (b4dc)   ; sub-mode clamp
0x10679cea: lsl #13, r12  (b4dc)   ; sub-mode clamp
0x10679d06: lsl #13, r0   (b4d0)   ; clamp the COMPUTED gain
0x10679d52: lsl #13, r10  (b4da)   ; clamp the LV_FIXED_GAIN override
```
`r10` originates at **`0x106794e6: ld @(0x18, r2), r10`** where `r2` = the per-mode config struct —
i.e. **ceiling = `[modeconfig+0x18] << 13`** (= `[modeconfig+0x18] × 8192`). Sibling gain-parameter
fields sit at +0x18/+0x1c/+0x20/+0x24/+0x2c. The ceiling is a **per-readout-mode data parameter**
chosen by the caller. Stills reaches gain ≈158048 (`>>13 ≈ 19`) through this same path; the
**movie-mode value of `[modeconfig+0x18]` is the native movie ceiling and is the key unknown**
(runtime-built per mode; not a single static constant).

## 3. Gain → sensor write — VERIFIED (HIGH)
The clamped gain flows to the apply ctor `0x104965b2` (sets vtable `0x1077d71c`, calls init
`0x10493972`), whose sibling slots pack the value into **sensor-register bitfields** via descriptor
tables `0x1077c268` (`+4`=mask, `+5`=shift). **The clamp is applied upstream in the gain-calc,
before the sensor write; there is no second clamp at the register write** — the sensor path just
formats whatever gain it is handed. (Consistent with the clamp being the sole software ceiling.)

## 4. Localized-change candidates (modeled in the M2 workbench — no image produced)
All three are **2-byte, same-length, on an instruction boundary** (workbench-verified). Each breaks
the main-image sum-to-zero checksum by the delta shown → an image would need the checksum word
rebalanced to pass a boot sum check (**not done — analysis only**).

| # | Site | Change | Effect | Workbench: boundary / refs / integrity Δ |
|---|---|---|---|---|
| **B (recommended, lowest risk)** | `0x10679d2e` gate branch `e249` | make it fall through (don't skip the override) | `LV_FIXED_GAIN` takes effect in movie **up to the native movie ceiling** → real manual video ISO within range; present-check at `0x10679d44` still requires the SYSPARAM set | ✅ boundary · 0 refs · Δ `0xffffa8fb` |
| **A (higher risk)** | `0x10679d06` + `0x10679d52` (+ `0x10679cca`/`0x10679cea`) `lsl #13 → #15` (`b4d?→b4f?`) | raise the ceiling ×4 (+2 stops) | more range, but see §5 | ✅ boundary · 0 refs · Δ `0x20` each |
| **C (most "correct", not static-locatable)** | `[modeconfig+0x18]` for the movie mode | set the movie ceiling directly | clean, but the value is runtime-built per mode — no single constant to edit from static analysis | — |

**Candidate B alone** is the clean manual-video-ISO enabler. A/C only matter if the native movie
ceiling proves too low.

## 5. Software cap vs hardware limit — the honest verdict
Per the directive ("do not assume removing a clamp enables higher gain"):
- **Software-adjustable: HIGH confidence.** The ceiling is a per-mode software/config value
  (`[modeconfig+0x18]<<13`) in the AE gain domain, and the **same** sensor-write path serves all
  modes with **no second hardware clamp** — so the architecture *permits* a higher value.
- **Clean higher ISO beyond the native movie range: UNRESOLVED.** The per-mode parameter may encode
  a genuine **HBin (horizontal-binning) readout limitation** — binning changes analog-gain/noise
  behavior, so the movie ceiling could reflect a real sensor/image-quality boundary, not an
  arbitrary cap. Static analysis **cannot** prove the HBin sensor register delivers clean higher
  analog gain; that needs the (NDA) sensor datasheet or an empirical test.

**Bottom line:** manual video ISO *within the existing movie gain range* (Candidate B) is enabled
by the gate change and is **definitely physically supported** (the AE already uses that range in
movie). Pushing beyond it (Candidate A) is **software-removable but physically unproven** — do not
assume it yields clean ISO.

## 6. Remaining unknowns / next probes
- **Movie-mode `[modeconfig+0x18]`** (the native ceiling → how much range Candidate B gives). Best
  next step: trace the caller's `arg` for the movie path (`0x105514b4` / AE `0x104dd5a0`), or read
  it from a dev-mode `AeDa` / `LvGn` dump.
- **Exact gate condition** in `0x104f786e` that fails in movie (which mode/state bit at index 3).
- **HBin analog-gain cleanliness** above the native ceiling (hardware — needs datasheet or an
  empirical test).

## 7. Boundary
Research + modeling only. The candidate sites and their consequences are documented; **no modified
image was assembled, no checksum rebalanced, nothing re-encoded or written to the camera.** The
workbench emits analysis reports, not installable output.
