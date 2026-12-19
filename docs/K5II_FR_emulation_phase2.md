# K5II FR emulation — Phase 2: executing the real Digital Filter math (M6)

Offline. Executed the firmware's actual coefficient routines in `fr_emu.py` and integrated the
**verified** result into the previewer. No camera writes; no installable firmware. 2026-10-21.
Reference: `K5II_FR_emulation_feasibility.md`. **VERIFIED** = read/executed · **HYP/APPROX** = inferred.

## Task A — The coefficient routines mapped (`0x10651eb4`, `0x106515d6`)
**Verdict: MARSHAL + DISPATCH, not pixel math (VERIFIED).** Both build a coefficient command/config
struct, hand it to the DSP via an RTOS event-flag, and **wait for DSP completion** (`0x101f4e50`
wait-flag, **infinite** timeout `*0x106f1438 = 0xffffffff`). They do **not** compute the per-pixel
color transform — confirming "FR builds config, HW/DSP applies pixels."
- **Args:** `r4` = RTOS channel object (fields +0x10 buffer, +0x28 handle, +0x2c flag-id, +0x30 mask);
  `r5/r6/r7` + stack args = coefficient inputs. Return `r4` = void-style.
- **`0x10651eb4` (`enter #148`)** reads object coefficients at +4/+8/+0xc/+0x14/+0x18/+0x1a and writes
  a **hardcoded Q8 matrix** @`r14-0x90`; command-id `0x00708004`.
- **`0x106515d6` (`enter #88`)** fills `0x80` neutral defaults + overlays stack-arg coefficients;
  command-id `0x010e0002`.
- **Pre-dispatch breakpoints** (read the fully-built config before the infinite wait):
  `0x10651eb4` → **`0x10652002`**, `0x106515d6` → **`0x10651650`**.

## Task B — Executed + validated the mathematics (the key result)
Ran `0x10651eb4` in `fr_emu.py` to its breakpoint (157 instructions, RTOS calls stubbed) and
**extracted the hardcoded Q8 matrix directly from execution**:
```
R:  0x100  0x000  0x167   ( Y + 0.000·Cb + 1.402·Cr )
G:  0x100  0xffa8 0xff49  ( Y − 0.344·Cb − 0.715·Cr )
B:  0x100  0x1c6  0x000   ( Y + 1.773·Cb + 0.000·Cr )
```
**This is the full-range BT.601 YCbCr→RGB matrix.** ⇒ **VERIFIED: the Digital Filter pipeline
operates in the YCbCr/YUV domain**, with BT.601 YCbCr→RGB — a previously-open question, now answered
by *executing* the firmware. `0x106515d6` likewise produced `0x80` neutral-chroma defaults.
- **What these functions compute (arithmetic present):** only coefficient *scaling* (signed ÷2:
  `lsr2 #15; addn; asr #1`) and nonzero→boolean — **not** matrix multiply or tone generation. So the
  executable output is a **coefficient SET + the color-space matrix**, not a computed pixel transform
  (that's DSP-resident, unreachable). Honest scope held.

## Task C — Emulator improved + regression suite
Added to `fr_emu.py` (only what the targets needed): **`enter`/`leave` frames**, **`stm`/`ldm`**
register save/restore, and **RTOS-call stubbing** (`stubs` dict → calls return immediately; prevents
the infinite wait-flag from hanging). **Regression suite `fr_emu_tests.py` — 24/24 PASS:**
- decimal parser `0x106ed352` (9 cases incl. signs, whitespace, INT_MIN, trailing junk);
- DF strength LUT `0x1064a8be` (8 cases);
- DF coefficient builder `0x10651eb4` (BT.601 matrix rows extracted from execution);
- **primitives:** flag Z on `cmp`, signed **overflow V** (`0x7fffffff+1`), **delayed-branch** delay-slot
  execution. (Flags, signedness, overflow, and delayed branches all verified.)

## Task D — Previewer integrated (`p3ntax_filter_preview.py`)
Added a **`--space ycc`** mode that operates in the **VERIFIED YCbCr/BT.601 domain** (uses the
firmware-extracted YCbCr→RGB matrix) and new YCbCr looks (`vivid`, `faded`, `bw`, `teal_orange`;
`--sat`/`--hue`). **Kept strictly separate from the approximated sRGB-RGB matrix modes.** Tested on a
real JPEG; the RGB→YCbCr→RGB round-trip is numerically exact (max error 1.5e-4). The banner states
per mode what is **VERIFIED** (the color space + YCbCr→RGB matrix, by execution) vs **APPROXIMATED**
(the per-filter op coefficients, which are DSP-resident). The RGB mode's banner now notes the real
pipeline is YCbCr and points to `--space ycc`.

## Task E — Video-ISO gate/gain execution (optional) — feasibility confirmed, with a caveat
The gate `0x104f786e` **executes in the emulator** (14 instructions, returns a value). Decoded its
callees: `0x10483eea` checks a **magic marker `0x5aa5a55a` at [state+4]** (is the state object
validly initialized), and `0x1048b8b0` reads a **mode-state array indexed by 3**; `0x1048a186`
returns/inits the state singleton `0xc005c278`.
- **Can it run? Yes** — the instruction set is covered. **Meaningful (non-stubbed) results require
  reconstructing the runtime STATE objects:** the `0xc005c278` state singleton (with the
  `0x5aa5a55a` marker + the mode-state array) for the gate, and the `modeconfig` struct (field +0x18
  = the clamp `<<13` ceiling) for the gain-calc `0x106792b2`. With those set to **controlled
  still-vs-movie states**, the emulator would reveal the **actual gate condition** and the **movie
  clamp ceiling** — the M3 dynamic unknowns.
- **Caveat honored:** per the directive, a *static branch modification* (neutralizing the gate) would
  bypass it but **would not replicate the real runtime behavior** — emulation with reconstructed
  state is the faithful way to determine what the gate/gain actually do per mode. **Do not assume a
  static clamp/gate edit yields the intended ISO.**
- This defines **M6 Phase 3:** reconstruct the runtime state (or full-system boot emulation) to
  execute the gate/gain under controlled still/movie states.

## Conclusion
- **Executed real firmware color code** and **verified the Digital Filter color space is YCbCr/BT.601**
  (matrix extracted by execution) — a concrete win, now in the previewer as a verified mode.
- The pixel transform itself stays DSP-resident (unreachable); the FR functions marshal + dispatch.
- The emulator is now capable enough to run config builders and the video-ISO gate; the frontier is
  **runtime-state reconstruction** (M6 Phase 3) to resolve the gate/clamp behavior dynamically.

## Boundary
Offline analysis, emulation, and visualization only. No modified firmware produced or flashed; no
camera writes; no persistent/calibration writes. The emulator uses the ROM + a private RAM overlay.
