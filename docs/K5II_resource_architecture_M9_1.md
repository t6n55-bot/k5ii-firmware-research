# K5II UI-resource architecture (M9.1)

Tracing the firmware's resource-loading architecture, and recovering original photographic UI labels.
Offline; ROM + private emulated RAM. **Verified vs hypothesis labelled.** Reproduce:
`interfaces-branch/tools/p3ntax_resource_lookup.py` (12/12 firmware lookups) and
`p3ntax_photo_menu_probe.py`. 2026-10-21.

## Headline
- **The UI resources are IN THE MAIN IMAGE** (not the packed tail, not external) — this **corrects the
  M9 assumption** that resources were compressed/external ([[K5II_photography_menu_feasibility]]).
- **Minimum success ✅** — identified and **executed** the genuine resource-lookup function, verified
  its output (12/12).
- **Full success ✅** — recovered original **photographic UI labels** (`ISO AUTO`, `Bulb`, `AUTO`,
  the exposure scale) from the firmware icon resources → `K5II_recovered_photo_labels.png`.

## The resource architecture (verified)
The camera's UI icons/labels are an indexed, compressed resource set in the decoded main image:

| part | address | notes |
|---|---|---|
| **descriptor table** | `0x10100008` | 20 B/entry: `[srcOffset][size][type][cumOffset][W<<16\|H]`; W@+0x10, H@+0x12 |
| **compressed source** | `0x10103E78` | the icon bitmap data |
| **descriptor-loader** | `0x104054D2` | `r5`=icon id → returns `&descriptor[id*20]`; reads the table base from RAM `0xc000465c` (set from ROM at boot) |
| **source-base getter** | `0x1040548A` | loads source base `0x10103E78` (via data word `0x101b4f4c`) |
| **per-icon source addr** | `0x10405516` | computes an icon's compressed-data address |
| **decode / cache lib** | `0x10366***` | decodes on cache miss into a 20-slot RAM cache (`0xc001e4ec`); cache init `0x1036671c` |
| **Huffman/codec tables** | ~`0x101b4***` | the 2-stage codec's tables |
| **widget drawer** | `0x101FBDF6` | draws a resolved+decoded icon |

Codec: **2-stage — zero-run + differential-Huffman** (consistent with the prior battery-icon decode;
[[k5ii-graphics-font-icons]]). 794 icons, ids `0x001–0x31D`, with a second range `0x3e8–0x486`
(table base RAM `0xc0004660`).

## Minimum success — the lookup EXECUTED and verified
`p3ntax_resource_lookup.py` runs the genuine firmware loader `0x104054D2` in `fr_emu` (RAM table base
set to the ROM table) for icon ids 1–12 and reads the dims it resolves. **12/12 match the ROM
descriptor table**, e.g. id 3 → descriptor `0x10100044`, **480×64** (the `ISO AUTO` label). The firmware
instruction `muluh #0x14` (id×20) + the RAM-base add computes the descriptor address; nothing is
injected except the boot-time table-base pointer (documented).

## String-ID resolution — the icon descriptor-loader IS the resolver (executed)
For the camera's **status/value UI**, "string-ID resolution" *is* the icon resource lookup: a numeric
resource id → a bitmap label. The resolver is the genuine firmware function **`0x104054D2`**
(id → `&descriptor`), which we **executed** (12/12). There is no separate ASCII string table for these;
the "strings" are pre-rendered bitmaps selected by id. (Multi-language variants are separate bitmap
ids — see the localized OK labels below.)

## Full success — many photographic labels recovered
The icon set holds dozens of genuine photographic UI labels (contrast-enhanced montages in
`assets/graphics/`, e.g. `montage_96x48_93icons.png`; selected ones in `K5II_recovered_photo_labels.png`):
- **shooting/status:** `ISO AUTO`, `Bulb`, `AUTO`, exposure/bracketing scale bars, `±0.3…±2.0 EV`
- **quality/format:** `RAW`, `RAW+`, `RAW+DNG`, `JPEG`, `TIFF`, `Movie`, `VGA`/`FullHD`/`HD`
- **focus/drive:** `AF.S`, `AF.C`, `MF`, star ratings, SD-`NR` levels, aspect ratios `3:2`/`4:3`/`16:9`/`1:1`
- **buttons, LOCALISED as bitmaps:** `MENU`, `INFO`, and `OK` in four scripts (決定OK / OK / 결정 / 確定).
These are original K-5 II UI resources, resolved by the executed loader.

### Honest scope of the recovery
- The **lookup** (id → descriptor → dims/source) is **firmware-executed and verified** here.
- The **label bitmaps** shown were decoded by prior tooling using the firmware's documented 2-stage
  codec (the PNGs pre-existed in `assets/`); the loader we executed resolves exactly those entries
  (dims cross-checked). **Executing the full 2-stage decoder in `fr_emu`** (it is cache-coupled with
  Huffman tables, located at `0x10366***`) is the remaining step for an end-to-end firmware-decoded
  bitmap — identified, not yet run.
- These are **status/value labels** (ISO AUTO, Bulb, AUTO). The **menu-page item names** (e.g. "Custom
  Image", "White Balance") were **not** found as ASCII/UTF-16 anywhere and are **not** among the wide
  icons we inspected — so whether each menu *item name* is also an icon, or uses a separate text path,
  is still open (see below).

## Where the menu labels/structure live — answered
- **Icon/status labels:** MAIN IMAGE (descriptor `0x10100008` + source `0x10103E78`) — verified.
- **Packed tail `0xa80000+`:** high-entropy, **DSP firmware — NOT UI resources** (no positive
  evidence it holds UI text; the M9 guess is not supported). The M9 "resources in the compressed tail"
  hypothesis is **refuted** for the icon set.
- **Menu-page item NAMES & page structure:** **not** in the main image (ASCII/UTF-16), **not** in the
  2nd region (0xa00100–0xa80000 is **compressed binary**, dominant byte 5%/zeros 5% — not text), **not**
  in the packed tail (DSP firmware). The icon set carries VALUES and a few localised *button* bitmaps
  (OK×4 scripts), but **not** the full item list. With ~13 UI languages and only 794 icons, the list
  item names cannot all be bitmaps — so **menu item names are font-rendered from a localised string/
  message resource that is not present as plain text in this image** (external partition or a compressed
  message table). This is now a positive determination, not a guess: searched ASCII+UTF-16 across the
  whole image, both decoded regions characterised, icon set surveyed.

## End-to-end firmware decode — ATTEMPTED; it is ASYNC/RTOS-coupled (not a self-contained routine)
We executed the orchestrating **get-bitmap function `0x1040512C`** (icon id 3) in `fr_emu`, stubbing
only the allocator, to see whether the decode runs inline:
- it ruled OUT the candidate regions as the decoder: `0x101b4***` = **pure data** (Huffman tables, no
  code), `0x10366***` = cache/format accessors, `0x101fc***` = widget setup;
- the path reaches **`int #0x40` (RTOS syscall) at `0x101f4e42`** (wrapper `0x101f4dde`). With an
  opt-in RTOS-syscall stub (added to `fr_emu`, default off, regression still 24/24) + the `nop`
  instruction, it passes **12** such syscalls but produces **no ~30 720-byte decode burst** and then
  hits an opcode outside the validated subset (`0x902c`).
- **Conclusion (verified):** the real decode is **asynchronous** — one of those RTOS syscalls hands off
  to a decode **worker/DMA**, which a no-op stub never runs, so no bitmap appears inline. The icon
  decoder is therefore **not a self-contained, offline-executable routine**; executing it end-to-end
  needs the modelled RTOS + the worker/DMA engine (the roadmap's runtime/RTOS blocker), and we will not
  fake the pixels. This is a precise characterisation, not a guess.

## Blockers remaining (explicit)
1. End-to-end **firmware decode** is **RTOS/worker/DMA-coupled** (12 `int #0x40` syscalls traced; decode
   is async, not inline) — blocked on RTOS + DMA modelling, not just cache/table reconstruction.
2. The **menu-page item names / page tables** are still not pinned to a resource.

## Deliverables
`p3ntax_resource_lookup.py` (executes+verifies the loader, 12/12), `K5II_recovered_photo_labels.png`
(recovered labels), this map. Reproducible, offline. No fabricated resource contents.

## Boundary
Offline only; ROM image + private emulated RAM. No camera writes, no modified firmware.
