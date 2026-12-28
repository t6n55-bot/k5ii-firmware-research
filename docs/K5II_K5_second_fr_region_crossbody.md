# K-5 (1.16) cross-body check: the second FR region is the CPUCOM sub-CPU firmware

A static pass over the **second FR region** of the original **Pentax K-5, firmware 1.16**
(`fwdc209b.bin`), run to answer the K-5 II backlog item "disassemble the update file's second
region" (M54/M55 #1) from a sibling body, and to settle what that region is.

**Offline only.** The firmware image was decoded in this container and analysed as bytes; no
camera was touched, nothing was flashed, and no firmware image is committed (the repo's
`.gitignore` excludes `*.bin`/`*.rom`/`fwdc*`). Labels: **STATIC / INFERRED / UNKNOWN**. Runtime
addresses of the second region use its link base `0x80000`; main-image addresses use
`0x10000000`. Reproduce with `tools/r2_region_static.py <decoded.rom>`.

## 0. Image identity (STATIC)

| fact | value |
|---|---|
| raw update file | `fwdc209b.bin`, 11,010,048 bytes (`0xa80000`), SHA-256 `ac347bdc…b7bfd6` |
| model / version text | `PENTAX K-5` @ `0x55`, `Version 1.16` @ `0x63`; readme = "Updating to Version 1.16" |
| header model id @0x14 | `0x00012e76` (K-5 II: `0x00012f70`) |
| container | same `Copyright (C)`-@0x24 big-endian XOR scheme as the K-5 II; `tools/k5ii_fw.py decode` applies unchanged |
| decoded image | SHA-256 `e9dac980…cb91d8`, size `0xa80000` |
| decode self-check | main-region big-endian **sum-to-zero residual = 0** (same boot-integrity scheme as the K-5 II; a correct decode) |
| region layout | header `0x0–0x100`, main FR app `0x100–0xa00000` (runtime `0x10000000`), 2nd header `0xa00000–0xa00100`, **2nd FR region `0xa00100–0xa80000`**; no `0xa80000–0xac0000` tail (the K-5 II's DSP tail is absent here) |

The K-5 1.16 update file has the same two-image structure as the K-5 II 1.04 and decodes with
the same tool. The main image carries the same CPUCOM link strings as the K-5 II:

```
0x107758e0  "CPUCOM ERROR Out = Code:%08x, Cmd:%02x, Size:%d"
0x107797a0  "Cmd DtoC:%02xh-"
0x107797bc  "Cmd CtoD:%02xh-"
```

## 1. The second region is a complete bare-metal FR firmware (STATIC)

| item | K-5 1.16 (this pass) | K-5 II 1.04 (M54–M58) |
|---|---|---|
| where / link base | file `0xa00000..0xa80000`, 512 KiB, link base **`0x80000`** | same |
| 2nd header | `OIOSMUO … Copyright (C) PENTAX RICOH IMAGING COMPANY, LTD … PENTAX K-5` (0x100 B) | same, "PENTAX K-5II" |
| reset vector (TBR `0xffc00` +0x3fc) | **`0x8b100`** | `0x8b55c` |
| reset handler | SP = `0x3fffc` (256 KiB RAM `0..0x3ffff`), RAM clear from `0x34000`, `.data` copy ROM **`0xfcab4`** → RAM `0x3f2d8` (byte loop), then indirect call to init/main | SP = `0x3fffc`, `.data` copy `0xfcab4` → `0x3f2a0`, main `0xc6afe` |
| init / main entry | reset's `call @r12` with `r12 = 0x000cda0c` (**init/main ≈ `0xcda0c`**) | `main = 0xc6afe` |
| kernel | no `int #n` syscall gate on the decoded reset path — a bare-metal super-loop, not the main image's µITRON (which uses `int #0x40`) | same (M54) |

The reset path, stack, RAM size, `.data` source and the super-loop shape are the same as the
K-5 II's second FR image; only the build addresses shift (reset `0x8b100` vs `0x8b55c`, main
`0xcda0c` vs `0xc6afe`). **It is the same firmware family, a different build — not byte-identical.**

## 2. It is the other end of the CPUCOM link (STATIC)

A 256-word command-handler table sits at runtime **`0x0f0884`** (default entry `0xdd6e8`, which
decodes to `ret`; 204/256 entries default). Its 52 non-default handler codes are:

```
02 40 41 42 43 44 45 46 47 48 49 4a 4b 4c 4d 4e 4f 50 51 52 53 54 56 57 58 59 5a 5b 5c 5d 5e
72 73 74 75 77 78 79 7d 7e 82 83 84 85 86 87 90 91 92 94 95 9f
```

This covers **every CPUCOM message code 0x40–0x5e** the main FR app sends (plus 0x48/0x49/0x52,
which the K-5 II's second image also carries, and the extended 0x72–0x95 / 0x9f family). It is the
K-5 counterpart of the K-5 II's **command (TX) table at `0xef804`** (M58), reached by the same
cross-reference from the byte-exchange sequencer. The matching **reply (RX) table is at `0x0f0c84`**
(default `0xe0342` = `ret`, 45 codes incl. 0x01–0x06, 0x1d–0x21, 0x50, 0x70 — one fewer than the
K-5 II's `0xefc04`, which also has 0xe0). Two broader dispatch tables at `0x0f0ac8` / `0x0f0b08`
carry the fuller code space of the same engine.

**Conclusion (INFERRED, strong):** the second FR region of the K-5 is the sub-CPU firmware that
implements the camera's end-to-end CPUCOM message protocol — the "CPU F/W" the updater writes as
a separate image (K-5 II: `C:\KB536C.BIN`). It cross-confirms the K-5 II reading (M54–M58) on a
second body. Which physical package runs it (the board's FM3 Cortex-M or the MB95F 8-bit MCU)
stays **UNKNOWN** from the bytes alone, as on the K-5 II.

## 3. What this means for a KPx-style launcher on the K-5 / K-5 II

The second FR region is **not** a channel that loads code into the main CPU. It is a *separate
processor's* flash image, delivered only by the firmware updater (a flashing path this project
does not use), and it speaks to the main CPU only over the fixed CPUCOM message set above. So
disassembling it does not open the door a KPx-style launcher needs.

The blocker named in `KNOWLEDGE_BASE.md` §8 stands unchanged: the KP has an SD-card → RAM code
loader that runs an arbitrary agent each boot; the K-5 family's known card channels (service
script with a fixed 56-command list, the AUTORUN `$` interpreter which cannot write memory or
load code, and `SYSPARAM.TXT` which only reaches the AE object) do not load code. No card→RAM
code path is proven on either body. This pass removes one candidate — the second FR region is
the sub-CPU, not a hidden main-CPU loader.

The AUTORUN side of that statement is now proven at the instruction level in
`K5II_M71_LAUNCHER_PRIMITIVE_AUDIT.md`: the only script-indexed store (`%`) is clamped to a
27-word array (index 0..0x1a), `$` only emits fixed messages, and GOTO/GOSUB stay inside the
script buffer — no write-what-where and no script-controlled jump, on both bodies.

## 4. How close are the two builds (byte diff, K-5 1.16 vs K-5 II 1.07)

Both second regions decoded, compared over the full 512 KiB (K-5 II image here is **1.07**, the
only K-5 II update Ricoh still serves; the repository's reference image is 1.04, so this diff
carries both a body and a version difference):

| metric | value |
|---|---|
| identical bytes at the same offset | 46 947 / 524 288 = **9.0 %** |
| same, excluding the shared `0xff` fill | 26 912 / 504 253 = **5.3 %** |
| K-5 II 16-byte blocks found anywhere in the K-5 (shift-robust) | 7 992 / 31 405 = **25.4 %** |
| K-5 16-byte blocks found anywhere in the K-5 II | 7 632 / 31 104 = **24.5 %** |
| best constant shift for aligned identity (code window) | −6 bytes → only 4.3 % |
| command-table code set (TX) | **identical**, 52 codes |
| reply-table code set (RX) | K-5 lacks `0xe0` (45 vs 46 codes) |

Reading: the two sub-CPU builds are **not byte-close** (no constant shift aligns them, as expected
for FR code full of absolute `ldi:32` addresses), but about **a quarter of their 16-byte chunks
recur** in the other — shared constant tables and some identical code fragments. The real
commonality is structural, not byte-level: same reset shape, same link engine, the same 52-code
command dispatch. (Reproduce: carve `rom[0xa00000:0xa80000]` from each decoded image and compare.)

## 5. Open

- The per-code payload layouts of the TX (`0x0f0884`) and RX (`0x0f0c84`) handlers on the K-5 —
  what each 13-byte frame carries (undecoded here, as in M58 for the K-5 II).
- The serial/SPI block and interrupt-vector tables of the K-5 build (the K-5 II's were at
  `0x74–0x7b`, `0xef800`/`0xefc00`); not mapped in this first pass.
- Re-run the diff against the repository's 1.04 image if a 1.04 update file becomes available, to
  separate the version difference from the body difference.
