# K5II Fujitsu FR emulation — feasibility + working PoC (M6 Phase 1)

Offline. Can selected K-5 II firmware functions be *executed* (not just disassembled) offline?
**Answer: yes, for self-contained arithmetic/table routines — demonstrated with a working minimal
FR interpreter that runs real firmware code and validates against the disassembly.** No camera
writes; no installable firmware. 2026-10-21. Reference: `K5II_MASTER.md`.

## Task A — Existing emulator support (researched)
- **QEMU:** no Fujitsu FR target. **Unicorn:** no FR (ARM/MIPS/… only); adding one = custom work.
- **Ghidra:** community **disassembly** processor modules exist (SLEIGH) — `simeonpilgrim/ghidra_fujitsu_fr`
  (Nikon DSLR FR), `ammaraskar/ghidra-fujitsu-risc` (WIP, Nikon D3100), and an FR60/80 upstream
  proposal — but SLEIGH yields **PCode (semantics), not execution**; running it needs Ghidra's PCode
  emulator + a module whose encodings match our Milbeaut FR80 (not guaranteed; those target Nikon FR).
- **MAME / GDB-CGEN sim:** no usable FR30/FR80 instruction simulator found (`frv` ≠ our FR).
- **Conclusion:** no off-the-shelf FR *execution* emulator. Disassembly support exists (Ghidra
  modules, binutils fr30, our `fr_subset.py`). **Chosen path: build a minimal interpreter on our
  verified decoder** — lightweight, exact-match to the encodings we've validated, no heavy setup.
  Sources: github.com/simeonpilgrim/ghidra_fujitsu_fr, github.com/ammaraskar/ghidra-fujitsu-risc,
  NationalSecurityAgency/ghidra issue #4226 (FR60/80), unicorn-engine.org.

## Task B — Execution environment (from our RE)
- **CPU:** Fujitsu FR (FR30/FR80-class, Milbeaut), 32-bit RISC. **Encoding:** 16-bit base word +
  extensions (`ldi:32` = 6 B, `ldi:20` = 4 B). **Endianness: big-endian** (instructions and data).
- **Registers:** `r0–r15` general (conventions: `r13` = index base for `@(r13,rN)`, `r14` = frame
  ptr, `r15` = stack ptr); dedicated **RP** (return pointer), **MDH/MDL** (multiply result), **CCR**
  (flags N,Z,V,C), TBR/SSP/USP. **Flags:** `add/add2/addc/sub/cmp/and/or/eor/shifts` set them;
  `addn/ldi/ld/st` do **not** (this distinction was the one bug found — see Task D).
- **Calling convention:** args `r4–r7`, result `r4`; `call` sets **RP**; callee-save via `stm`/`ldm`;
  frame via `enter`/`leave`; **1 delay slot** on `:d` branches (`call:d`/`jmp:d`/`bra:d`/`b<cc>:d`/
  `ret:d`).
- **Memory layout:** ROM/flash at runtime **`0x10000000`** (main image); RAM at **`0xc0000000+`**
  (singletons e.g. `0xc005c868`, globals `0xc000xxxx`); MMIO/IO banks (UART `0x60`, display
  `0x40040xxx`, flash-event `0x40030402`); stack in RAM.
- **Dependencies that block pure execution:** `int #0x40` RTOS syscall gate; RTOS primitives
  (`0x101f4xxx` flags/sem/mutex, alloc `0x101f55f0`); **CPUCOM** sub-CPU serial (switches/lens/flash);
  MMIO (sensor/display/flash). **Pure-arithmetic/table leaf routines avoid all of these** and run
  directly; anything touching them needs stubs or full-system emulation.

## Task C — Minimal offline interpreter (`fr_emu.py`) — BUILT
A Python FR interpreter over the `fr_subset` encoding knowledge. Implements the subset for
arithmetic/table routines: loads/stores (reg, `@(r13,rj)`, `@(r14,disp)` frame, `@(r15)` stack,
push/pop incl. `dr`), `ldi:8/20/32`, `add/add2/addn/addc/sub/subn/cmp/cmp2`, `and/or/eor`,
`lsl/lsr/asr(2)`, `mov`, `mulu/mul`→MD, sign/zero extend, and all branch forms with **correct 1-slot
delayed-branch semantics**. Features (all present): **instruction tracing, register inspection,
memory r/w tracing, breakpoints, deterministic execution, instruction-count limit.** Memory =
ROM-backed with a sparse RAM write-overlay (big-endian). Unsupported (coprocessor, `int`, MMIO)
**raise/stop** rather than silently mis-execute.

## Task D — Validation against static analysis (not "it didn't crash")
**Target 1 — `0x106ed352`** (the SYSPARAM decimal parser / `strtol`, a leaf: skip whitespace via the
ctype table `0x107cbd84`, optional sign, parse digits). Ran with controlled input strings placed in
RAM, `r4` = pointer; checked the returned `r4`:

| input | emulator | expected |
|---|---|---|
| `"1234"` | 1234 | 1234 ✅ |
| `"-1234"` | −1234 | −1234 ✅ |
| `"  42"` | 42 | 42 ✅ |
| `"+7"` | 7 | 7 ✅ |
| `"  -1000000"` | −1000000 | −1000000 ✅ |
| `"00099"` | 99 | 99 ✅ |
| `"-2147483648"` | −2147483648 | INT_MIN ✅ |

**8/8 correct** — outputs match the disassembled logic, including whitespace, signs, leading zeros,
and INT_MIN. (This test exposed the one real bug: immediate `add/add2` must set flags — fixed; atoi
had passed even with the bug because its adds weren't flag-tested, but a flag-dependent loop would
not. Good illustration of "don't trust no-crash.")

**Target 2 — real Digital Filter code `0x1064a8be`** (the strength-LUT apply): ran the self-contained
table-copy + `switch(r8)` portion (to a breakpoint at `0x1064a980`), varying the strength byte:

| strength `r8` | picked value | meaning | expected (Task A) |
|---|---|---|---|
| `0x00` (0) | `0x0100` | 1.0× | `table[8]` ✅ |
| `0x08` (+8) | `0x0200` | 2.0× | `table[16]` ✅ |
| `0xf8` (−8) | `0x0080` | 0.5× | `table[0]` ✅ |
| `0xff` (−1) | `0x00f0` | — | `table[7]` ✅ |
| `0x04`/`0xfc` | `0x0180`/`0x00c0` | — | ✅ |

**6/6 correct** — the emulator **executes real Digital Filter firmware** and **empirically confirms
the Task A strength→intensity LUT** (previously a static-only finding).

## Task E — Plan for executing the Digital Filter functions
- **`0x1064a8be` (strength-LUT apply): RUNS INDEPENDENTLY** — demonstrated above. The *full* function
  then calls `0x10651eb4`/`0x106515d6` (the matrix/tone math) which take an **object pointer (r9)**
  with config fields; those are **likely pure arithmetic** and runnable once a config object is placed
  in RAM → **the realistic M6 Phase-2 target** (would let the previewer use the camera's *real*
  coefficient math, not an approximation).
- **`0x104c7560` (container ctor): runnable with stubs, MEDIUM effort** — it constructs 18 sub-objects
  + calls base ctor `0x10651598`; needs an **RTOS allocator stub** (`0x101f55f0`) and an object RAM
  region, but no MMIO. Running it validates the object model; it does **not** answer the capture
  question (ctor is just construction).
- **`0x10653450` (apply method): HARD + won't answer the key question** — needs the constructed object
  + an input image buffer, and likely touches **MMIO (HW-ISP config)** which this emulator traps. The
  *software* config-build part could run with MMIO stubs, but the pixel apply is hardware. Crucially,
  **running apply in isolation does NOT resolve capture-vs-playback** — that question is about *who
  calls it* (the runtime-computed factory, M4-ph5 Task D blocker), which only **full-system emulation**
  (boot the RTOS, drive the Digital Filter menu, breakpoint `0x104c7560`/`0x10653450`, read the call
  stack) can answer. Full-system emulation = RTOS + CPUCOM + MMIO + display — a large, separate effort.

## Conclusion & next
- **Offline FR execution is feasible and demonstrated** for self-contained routines — we have a
  working, validated minimal interpreter (`fr_emu.py`).
- **High-value next (M6 Phase 2):** emulate the DF **coefficient math** (`0x10651eb4`/`0x106515d6`)
  with a constructed config object → feed the *real* firmware matrix/tone transforms into
  `p3ntax_filter_preview.py`, upgrading it from "approximated" to **verified-operator-math** preview.
- **The capture-linkage question remains gated on full-system emulation**, which is a much larger
  undertaking (and partially leaves pure arithmetic for HW/RTOS modeling).

## Boundary
Offline analysis and emulation only. No modified firmware image produced or flashed; no camera
writes; no persistent/calibration writes. The emulator reads the ROM and a private RAM overlay only.
