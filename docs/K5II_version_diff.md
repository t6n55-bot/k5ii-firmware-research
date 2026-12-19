# K5II firmware version diff — 1.04 ↔ 1.07 (M5)

Offline diff of decoded K-5 II firmware across versions, to see what each update changed and expose
firmware structure. No camera writes. 2026-10-21. Reference: `K5II_MASTER.md`.

## Inputs
| Version | File | Raw SHA-256 | Decoded |
|---|---|---|---|
| 1.04 | `fwdc216b.bin` (official 1.04 update) | `897082d3…` | `c551371f…` |
| 1.07 | `fwdc216b.bin` (official 1.07 update) | `661f84e0…` | — |
Both decode via `k5ii_fw.py` (symmetric XOR). 1.05/1.06 not on hand — **1.07 is cumulative**, so
this captures all 1.05+1.06+1.07 changes vs 1.04. (Per the public changelog: 1.05 flash AF-assist +
DA-Limited contrast-AF, 1.06 stability, 1.07 HD-DA 1.4× rear-converter compat.)

## Headline: updates are RECOMPILES, not in-place patches
**3,391,868 of 11,272,192 bytes differ (~30%).** That is far too much for the small logical changes
in 1.05–1.07 — because a new build **relocates code** (addresses shift), so most differing bytes are
relocation, not logical change. **Consequence:** a raw byte-diff cannot isolate the feature changes;
that requires **function-level / semantic diffing** (align functions by content, compare) — a
follow-on. What the byte-diff *does* reveal cleanly is the **code/data structure** (below) and the
**surgical changes in otherwise-stable regions** (version + checksums).

## Region-level change
| Region | File range | Bytes changed |
|---|---|---|
| Header (metadata) | `0x0–0x100` | 8 (version + checksum) |
| **Main image** | `0x100–0xa00000` | 3,067,501 (~29%) |
| 2nd header | `0xa00000–0xa00100` | 4 (checksum) |
| **2nd image (FR)** | `0xa00100–0xa80000` | 324,337 (~62%) |
| **Tail (packed DSP)** | `0xa80000–0xac0000` | **18 (≈14 real)** |

## Structure map (64 KB blocks, main image; `#`=heavily changed, `+`=partial, `.`=stable)
```
0x0000000: +...............   early code + data — mostly STABLE
0x0100000: ...............+
0x0200000: +.++++++.+++++++   code (partial shifts)
0x0300000: ++++++++++..++++
0x0400000: ++++++.+########   → transitions into the recompiled code mass
0x0500000: ################   RECOMPILED CODE (relocated)  ← gain-calc 0x6792b2 lives here
0x0600000: ################
0x0700000: ##########+##...
0x0800000: ................   STATIC data / resources (fonts, icons, tables) — UNCHANGED
0x0900000: ................
```
**Reading:** the main image is roughly **recompiled code** (file `~0x400000–0x7a0000`) + **static
resources** (file `0x800000–0xa00000`, byte-identical across versions) + a more-stable early region
(`0x0–0x200000`). This is a real structural insight: the version diff *separates code from data* for us.

## The DSP firmware is essentially unchanged across versions — IMPORTANT
The packed tail (`0xa80000–0xac0000`) — identified in M1.3 as the DSP/sub-CPU firmware, and in M4 as
the likely home of the Custom Image color science — changed **only ~14 real bytes** (plus its footer
checksum). So:
- The 1.05–1.07 updates are **main-CPU code** (flash AF-assist, lens compatibility, stability), **not**
  DSP changes.
- Our M1.3 / M4 analysis of the DSP tail **applies across 1.04–1.07** (the color science is stable).
- The handful of changed tail bytes (`0xa80109`, `0xa89236`, `0xa92be0`, `0xa95284…`, footer
  `0xabfffc`) are a micro-tweak + the recomputed tail checksum.

## Surgical changes in stable regions (these CONFIRM M1.3)
- **Version field** `0x1c–0x1f`: `01 04 15 0c` → `01 07 18 10` (minor `04→07`, build `150c→1810`),
  and the ASCII `'4'→'7'` @`0x6e` in the "Version 1.0x" header string.
- **Main-image checksum word** @`0xfc`: `99a4da84` → `e0cfe6f7` — **recomputed per build** to keep the
  big-endian sum-to-zero over `0x0–0xa00000` (directly confirms the M1.3 boot-integrity mechanism).
- **2nd-image checksum** @`0xa0007c`: `d3f15cd3` → `7c40420a` — recomputed per build (confirms the
  2nd image carries its own per-image checksum).
- **Tail footer checksum** @`0xabfffc`: recomputed per build.

## Function-level semantic diff — ✅ DONE (tool: `diff_functions.py`)
To cut through relocation, each version's **function entries** (call targets) were extracted and
each function's body **normalized** (ldi:32 absolute-address immediates zeroed) and hashed, then the
two sets matched. Result:
- 1.04: **13,394** functions · 1.07: **13,396** · **11,018 unchanged** (matched body, relocated only)
  · **~105 changed/added** in 1.07 (103 changed/removed from 1.04).
- So out of ~13k functions, only **~105 actually changed logically** — the real 1.05+1.06+1.07 content,
  isolated from the 3.4M bytes of relocation noise.

**What changed — the Contrast-AF subsystem (VERIFIED by string refs):** the changed functions cluster
in `0x1054xxxx`/`0x1055xxxx` (60) and `0x1063xxxx` (29), and reference **`(ContrastAfDetection)`,
`[Contrast AF Area Center Line]`, `[CAF FlameRate]`, `[CAF StepWidth]`, `[Detect End Focus Pulse]`,
`[In Focus Pulse]`, `[AF Complete Over Pulse]`, `[Search K value]`, `[Search Speed]`** + sensor-timing
(`[Vsync/Hsync/Integ time us]`) and `C:\Pch%04d.raw`. This is **contrast-AF detection/search tuning**
— exactly matching the changelog (1.05 "optimized contrast-AF with HD PENTAX-DA Limited lenses"; 1.07
"HD PENTAX-DA 1.4× rear-converter compatibility", which affects AF). The video/exposure/image-processing
code we care about is **not** among the changed functions → **our 1.04 analysis holds for 1.05–1.07.**

## Confidence
- **VERIFIED:** region/block diff; version + checksum word changes; near-static DSP tail; the
  function-match counts; the Contrast-AF string references in the changed set.
- **Caveat:** the ~105 count includes a small number of possible heuristic false-matches (imperfect
  function-boundary detection), but the clustering + AF string evidence confirm the changes are
  predominantly Contrast-AF/lens tuning.

## Boundary
Offline analysis only. No modified image produced or flashed.
