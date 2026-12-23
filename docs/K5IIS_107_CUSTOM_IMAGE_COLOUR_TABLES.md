# Custom Image colour tables are in the main ROM (K-5 IIs 1.07)

Added 2026-12-23. Static reading of the **K-5 IIs firmware 1.07** main image; nothing was run or written to a camera.
Addresses are 1.07 runtime addresses (file offset + 0x10000000).

**This corrects M4.** The Custom Image studies (`K5II_custom_image_*.md`) inferred that the per-preset colour matrices and tone
curves sit in the image processor's packed firmware ("DSP-resident", HYP). On 1.07 they are plain tables in the main FR ROM,
chosen by main-CPU code through pointers held in RAM. The K-5 II 1.04 image has **not** been checked yet; see "Check another version".

## What was found

| Item | Address (1.07) | Evidence |
| --- | --- | --- |
| Base matrix, applied to all presets but two records | `0x107ae890` | STATIC |
| Preset matrices, 11 × 18 bytes: 3×3 signed 16-bit, 8192 = 1.0, every row sums to 8192 | `0x107ae8a2`–`0x107ae967` | STATIC |
| Two nine-entry matrix sets, the fifth entry of the first being the identity: they look like the −4…+4 steps of a slider | `0x107ae968`, `0x107aea0a` | tables STATIC, meaning INFERRED |
| 22 tone curves, 256 × 16-bit, monotone, 14-bit range | `0x107b5fb6`–`0x107b8bb5` | STATIC |
| Start-up code that builds the preset records | `0x106360bc` | STATIC |
| 12 preset records of 0x2c bytes, **in RAM** | `0xc006ca74`–`0xc006cc83` | STATIC |
| Tone-curve pointer tables, **in RAM** (copied from ROM `0x1000ec20` at start) | `0xc00085a8` (15), `0xc00085e4` (7) | STATIC |
| Code that uses the curve pointers | `0x104f168a`, `0x104f1f54` | STATIC |
| Preset selector: preset number in, record address out | `0x104f04f8`, jump table `0x10789160` | STATIC |

Each record starts with a pointer to the base matrix and a pointer to the preset matrix, followed by pointers to the slider
tables. The colour data itself is in ROM, but the firmware always reaches it through these RAM pointers.

## Which preset uses which matrix

| Selector input | Record | Matrix | Preset (INFERRED) |
| --- | --- | --- | --- |
| 0, and 9 or more | `0xc006caa0` | `0x107ae8b4` (identity) | Natural; also the fallback |
| 1 | `0xc006cacc` | `0x107ae8c6` | Bright |
| 2 | `0xc006caf8` | `0x107ae8d8` | Portrait |
| 3 | `0xc006cb24` | `0x107ae8ea` | Landscape |
| 4 | `0xc006cb50` | `0x107ae8fc` | Vibrant |
| 5 | `0xc006cbd4` | `0x107ae932` | Muted |
| 6 | `0xc006cc00` | `0x107ae944` | Reversal Film |
| 7 | `0xc006cc2c` | `0x107ae956` | Bleach Bypass |
| 8 | `0xc006cb7c` | `0x107ae90e` (identity, with its own slider tables) | Radiant |

The number-to-matrix column is read from the code. The names are inferred from the Pentax KP (firmware 1.31), which uses the same
numbers. Cross Processing and Monochrome have no matrix of their own here and are probably handled elsewhere.

## Same tables as the Pentax KP

Compared with the KP's 1.31 main image, allowing for byte order (the KP is little-endian ARM):

- All **22 tone curves** are byte-identical and in the same order.
- **Six** preset matrices are byte-identical (Bright, Landscape, Vibrant, Muted, Reversal Film, Bleach Bypass). Portrait differs.

So the colour engine was carried over from the FR generation to the ARM generation.

## What this means for film simulations

The look of a preset is ordinary data that the main CPU selects, so a custom look is possible in principle. What is still missing
is a way to change it without flashing:

- The KP can load a program from the SD card into RAM. No such channel is known on the K-5 family: service scripts take a fixed
  command list, AUTORUN scripts cannot write memory, and `SYSPARAM.TXT` only reaches the exposure object.
- With any RAM write, changing one pointer in a preset record or curve table would be enough; the ROM would stay untouched.
- Patching the tables in the update file would mean flashing, which this project does not do. No brick recovery is proven.

## Open

- Does K-5 II 1.04 hold the same tables? Expected, not checked.
- The path from the selected record to the image unit's registers is not traced.
- How the 15 + 7 curves map to the contrast, highlight and shadow settings.
- Where Cross Processing and Monochrome get their look.
- Whether live view and movies use the same records.

## Check another version

`tools/find_colour_tables.py` finds these tables by structure alone and contains no firmware data:

```
python3 tools/find_colour_tables.py k5ii.rom
```

On 1.07 it lists 21 matrices (one of them, `0x107aea70`, is a false match across two table entries) and the 22 curves.
Results from other bodies and versions are welcome as issues.
