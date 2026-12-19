# Related work — the Penth4x K10D repositories (read 2026-11-20)

Three public repositories by Andrew Thompson (the K10D QEMU-FR effort of the forum thread, see the earlier note): read
from clones in a local working folder, nothing built or run. Offline only, as always.

| repo | what it is | state |
|---|---|---|
| `Penth4x/k10d-firmware-c` | **A C reconstruction of the K10D firmware (FWDC162B v1.31)**: one `.c` per Ghidra-recovered function (12 927 main-CPU files in 297 model-named modules + a 1 615-file DSP partition), shared headers (`structs.h` 226 KB, `funcs.h` 859 KB, `globals.h` 224 KB), committed symbolic non-code (`crt0.asm`, `vtables.asm`, `syms.asm`, `syscall_traps.asm`). Built with the **Softune FR compiler `fcc911s` under wine** (`-O1 -cpu MB91F128`), the recompiled code packed at 0x10622400 and overlaid on the stock image (non-code bytes harvested from the original, both partition checksums fixed: word-sum 0 with the correction word at 0xfc / 0x80007c). Verified by **co-running stock and candidate in `qemu-system-frn` and diffing the function-entry sequences** (`codiff.sh`, `boot_diff.sh`; traces bounded by wall time, `REGS=1` diffs r4–r7 per call). Known lesson: Ghidra turned every `ldi:32 #R,r12; int #0x40` REALOS trap into a direct call — the recompile lost the dispatcher until thunks restored the byte-identical trap (`gen_syscall_traps.py`, 64 sites). | created 2026-11-17, last push 2026-11-20, one author |
| `Penth4x/qemu` (branch `frn-publish`) | QEMU fork with a **`frn` target** (Fujitsu FR, big-endian) and a **`k10d` machine**. The CPU is an **interpreter bridge**: `translate.c` emits one helper call per instruction, `op_helper.c` (2 372 lines) is "a faithful C port of fremu.py" (their Python FR emulator, validated by PC/state parity) — delay slots, banked SSP/USP, PS = S/I/N/Z/V/C + ILM, TBR vector table, MDH/MDL, DICR, Milbeaut reload timer, `int #u8`, `reti`, `div0s/div0u` (as whole divisions), `srch0/1`, `dmov`, `extsb/ub/sh/uh`, `ldm/stm`, `enter/leave`. Direct host access to ROM / SDRAM / WRAM for speed. Devices: background MMIO (reads all-ones), key/GPIO port, SDHCI host + image-backed SD card, watch counter, flash command set, display (framebuffer at 0x80008000, 640×480), the **image-processor block 0x40060000** (three engines: ctrl +0x80 / +0x100 / +0xc0 → status 0x40060032 bits 0x20 / 0x04 / 0x08, enable 0x40060030, write-1-to-clear, vector 35), the **resolution converters 0x40020000 / 0x400f0000** (status +0x1ffe bit 15 and +0x0e bit 3, enables +0x1ffc / +0x10, start bit 14 of +0x1000, vectors 39 / 40), and a CPUCOM model (SPI `[cmd][size][bytes]`, ASCII-letter status messages). | branch head 2026-11-14 |
| `Penth4x/fujitsu-dev` | The Fujitsu **Softune** installers (FR STAPACK V3.4–3.6 for MB91, plus the 8/16-bit packs) with a vendor page mirror — the toolchain `k10d-firmware-c` needs. | fork, 2026-11-20 |

Companions mentioned but not public: `k10d-re` (the Ghidra symbol DB / `fnseq.py` oracle, `fremu.py`, the Ghidra FR processor-module fix,
`K10D-BRINGUP.md`).  The qemu comments cite the **Nikon Hacker emulator** (Expeed = the same Milbeaut family: `FrResolutionConverter`,
`Expeed4002IoListener`) as a reference for the 0x40020000 / 0x400f0000 blocks.

## What it means for the K-5 II work

The K10D (Milbeaut MB91683, FR60Lite) and the K-5 II (a later Milbeaut, FR core) share the platform lineage far beyond the ISA:

* **Same memory and interrupt plan**: ROM at 0x10000000, work RAM at 0x6a000000 (our boot stack 0x6a014720), low I/O at 0x0–0x5ff with
  the ICR block 0x440–0x47f and the timer bytes 0x4e/0x4f, SDRAM at 0x80000000 (our uncached alias of 0xc0000000), REALOS/uITRON
  through `int #0x40` with the routine in r12 — exactly our kernel entry and the `ldi:32 #R,r12; int #0x40` wrappers of the atlas.
* **Same peripheral IP at the same bases**: the JPEG/image unit at 0x40030000 — the K10D accessor `write_masked_value_to_mmio_104525d2`
  stores `(v & 0xbc) << 8` into 0x40030402 and another reads `0x4003000e`: the enable-in-the-high-byte / pair-C layout M61 found
  (mask 0xbd on the K-5 II); the 2D/image engines at 0x40060080 / 0x40060100 / 0x400600c0 (our 2D engine is the +0x100 engine: ctrl
  op bits 8–10, start bit 14); the **resolution converters at 0x40020000 and 0x400f0000 = our resize units** (M62/M63), on the K10D
  with a 0x1000-based start register and status +0x1ffe, on the K-5 II with the 0x02/0x0a/0x0c layout — same block, a later revision.
* **Different** on the K10D: the CPUCOM protocol (SPI with `[cmd][size]` and letter messages, not our 16-byte summed frames with codes
  0x40–0x5e), the SD host (SDHCI at 0x67000000; ours is behind the media service and the card unit 0x400c0000), the display path
  (an RGB24 framebuffer dump; ours is the YCbCr image layer + 8-bpp OSD of the 0x40040000 controller).

## What can transfer (ranked)

1. **A speed path.** `qemu-system-frn` executes FR in C with direct host memory; a `k5ii` machine (ROM 0x10000000, RAM 0xc0000000 +
   the 0x80000000 alias, I/O 0x0–0x5ff, the 0x4000xxxx units) would run our 100 M-instruction playback runs in seconds instead of
   20 minutes — but every `p3ntax_hwmodels` model (sub-CPU link, display units, image unit, resize units, card unit, 2D engine) would
   have to be re-expressed as QEMU devices, and the kernel instrumentation (task table, sync log, probes) rebuilt on gdbstub / tracing.
   A smaller first step: use `qemu-system-frn` as an **ISA oracle** for `fr_emu` (same instruction sequences, compare register/PS
   state), since both are interpreters with explicit delay-slot handling.  Not tried.
2. **Peripheral cross-checks.** Their 0x40060000 engine notes and the resolution-converter notes (plus the Nikon Hacker source they cite)
   are independent readings of the same IP: candidates for the resize unit's expanded output mode (M65 #3) and for the 2D engine's
   other op codes.
3. **Kernel naming.** Their REALOS routines are named (`act_tsk`, `kernel_sig_sem`, `kernel_twai_sem`, `wait_event_flag`,
   `receive_mailbox_message`, …, 64 trap sites); our atlas has 49 syscall entries with uITRON names — a code-similarity match
   between the two kernels would import names and confirm ours.
4. **The method.** Ghidra → one-C-per-function → Softune recompile → co-run diff is a template for a K-5 II reconstruction; the
   toolchain is in `fujitsu-dev` (wine needed; not installed here). Within our boundary this stays an offline, emulation-only exercise —
   nothing of it is flashed.

## Not transferable / caveats

Their function names are model-proposed ("unit names are model-proposed", confidence tags in every header) — treat as hints, not
facts.  The CPUCOM facts are K10D-specific.  The QEMU core is one-instruction-per-TB (no real TCG translation yet), so the speed-up is
the C interpreter's, not JIT's.  The repos ship no firmware binaries.
