# K5II — Firmware architecture atlas (M20)

PENTAX K-5 II firmware **1.04**, main image sha256 `c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c`
(11 272 192 bytes; header model id `0x00012f70`, version word `0x0104`). Offline analysis of the original image in
private emulated memory; no camera interaction, no flashing, no modified installable image. 2026-10-30.

Evidence vocabulary used everywhere (database column `evidence`): **EXECUTED** (observed while original firmware
instructions ran in `fr_emu`), **STATIC** (read from ROM instructions/data), **RECONSTRUCTED** (supplied by the host),
**INFERRED** (supported interpretation), **UNKNOWN**. Confidence (HIGH/MEDIUM/LOW) is recorded separately.
Function classes: **CONFIRMED** (executed or curated), **PROBABLE**, **CANDIDATE**. All names are analyst-assigned.

## 1. Deliverables

| file | what |
|---|---|
| `interfaces-branch/tools/p3ntax_atlas.sqlite` (121 MB) | the atlas: 39 tables (functions, call_edges, data_references, strings, vtables, classes, services, service_providers/consumers, tasks, rtos_objects, event_flags, memory_pools, regions, mmio_registers, io_refs, interrupts, syscall_table/wrappers, init_routines, kernel_config, script/autorun commands, static_rows, execution_traces, boot_landmarks, findings, evidence, unknowns, backlog, checks, build_meta) |
| `build_p3ntax_atlas.py` | reproducible builder: identify + hash → traces → static extraction → curated import → joins → derived labels → 24 consistency checks → exports (~2.5 min) |
| `p3ntax_atlas_static.py` | STATIC engine: FR decoder (extended), conservative function walker, call graph, xrefs, vtables, tables |
| `p3ntax_atlas_traces.py` | EXECUTED evidence: traces `crt0`, `boot`, `boot_ready`, `ui_devmenu`, `script_path` (`atlas_traces/*.json`) |
| `p3ntax_atlas_curated.py` | curated knowledge M1–M20 (329 named functions, 19 class layouts, 39 regions, 33 findings, 14 unknowns, ranked backlog) |
| `p3ntax_atlas.py` | query CLI (`stats function callers callees services service memory memory-map subsystem class vtable object tasks rtos boot findings finding evidence unknowns backlog checks traces search strings commands graph sql`) |
| `p3ntax_atlas_tests.py` | 80 verification tests incl. 12 negative controls (`--full` adds a rebuild-reproducibility comparison) |
| `atlas_exports/` | `functions.csv`, `services.csv`, `memory_regions.csv`, `findings.json`, `evidence_index.json`, `reproducibility_report.json`, `graph_<subsystem>.dot` ×17, `graph_boot_landmarks.dot` |
| documents | `K5II_BOOT_ARCHITECTURE.md`, `K5II_RTOS_ARCHITECTURE.md`, `K5II_SERVICE_REGISTRY.md`, `K5II_MEMORY_MAP.md`, `K5II_OBJECT_MODEL.md`, `K5II_UI_ARCHITECTURE.md`, `K5II_STORAGE_AND_SCRIPT.md`, `K5II_PHOTOGRAPHIC_SUBSYSTEMS.md`, `K5II_VIDEO_ARCHITECTURE.md`, `K5II_DISPLAY_ARCHITECTURE.md`, `K5II_UNKNOWN_SUBSYSTEMS.md`, `K5II_M20_RESEARCH_BACKLOG.md`, `K5II_ROADMAP.md` |
| emulator | `fr_emu.py` + `fr_subset.py`: DMOV family, memory AND/OR/EOR, STILM, ANDCCR/ORCCR, MOV PS, LD/ST PS, TBR/RP/SSP/USP moves, RETI (tests 34/34) |

## 2. Baseline (before any change)

All emulator suites passed as found: fr_emu 26, menu show 26, transitions 36, LCD 46, script 67, screencontrol 9, UI
activation 12, menu runtime 14. Two legacy GUI scripts (`p3ntax_virtual_camera_tests.py`, `p3ntax_framebuffer_test.py`) fail
on import in Python 3.15 because the local `dis.py` shadows the standard-library module — an environment issue, not an
emulator regression; they were not modified. Final regression after M20: fr_emu **34**, show 26, transitions 36, LCD 46,
script 67, screencontrol 9, UI activation 12, menu runtime 14 — all pass; frame hashes unchanged.

## 3. What the firmware proves (EXECUTED)

* **Boot (new in M20).** The firmware's own start-up code copies `.data` (ROM `0x1000ac08..0x1000fb60` → `0xc0004590`) and
  clears `.bss` (trace `crt0`, byte-identical to the ROM image). The kernel's initialisation hook `0x100f24e0` runs **40
  initialisation routines** (all halt; 227 object-registry pushes; the 8 memory pools created). The **static boot task**
  `0x10481cf8` (kernel config `0x100fdf48`) drives three phases of the boot manager `0xc003cf18` and executes **the whole
  module initialisation M16–M19 had to reconstruct by hand**: console init first, every module ctor/init, the four service
  holders, display slot1 then slot2 (LCD bring-up), file manager init then start, the card insert handler and the FS mount
  attempt. Result: **220 services registered once each, 60 tasks, 96 flags, 70 mutexes, 52 semaphores, 39 mailboxes,
  23 alarms, 9 cyclic handlers**. It then spins on a hardware status bit (MMIO `0x67000024` bit 17) — boundary.
* **Service registry**: provider of every one of the 220 ids with the registering code and the boot module running
  (`service_providers`); e.g. the hal-factory loop `0x1067d06e` registers ids `0x11..0x93`, the card module registers the
  media service `0xb0` at boot (correcting M19's "after card detection").
* **UI / display / storage / script paths** (M14–M19, re-traced): SHOW/DISPATCH, Development-menu ring, LCD bring-up and
  LUT, FAT16 card read through the firmware's FAT library, `[OPEN_DEBUG_MENU]` → Development menu with the M16 frame hash.
* Coverage: **3 654 functions executed** across the five traces (139 192 distinct instruction addresses); 12 668 indirect
  call sites resolved dynamically.

## 4. What the emulator reconstructs (RECONSTRUCTED)

The `int #0x40` kernel gate (flags, pools, `acre_*` ids), the task scheduler (task bodies are host-invoked; no task ever
runs under the kernel), the FR I/O model (reads 0 except the LCD handshake toggle), the bump allocator `0x101f55ae`, the
media-service card object (the firmware registers its own; the host object serves sector reads from a FAT16 image), the
pre-set ready bit in trace `boot_ready`, the `.data` restore in the standalone harnesses (now the executed range), the
host module order in `p3ntax_lcd.CHAIN` (kept as a documented fallback; matches the firmware's order).

## 5. What the analysis infers (STATIC / INFERRED)

* **Function inventory**: 40 589 functions — 3 807 CONFIRMED, 18 395 PROBABLE, 18 387 CANDIDATE (conservative walker:
  clean decode to a return with all forward branches satisfied; blind seeds rejected when inside another function or in
  rodata blocks; 9 039 seeds failed validation). Coverage ≠ discovery: CANDIDATEs carry LOW confidence.
* **Call graph**: 33 623 direct calls, 5 275 tail jumps, 670 632 indirect sites of which **623 183 are resolved statically**
  (the compiler's `ldi:32 #fn,r12 ; call @r12` idiom), 12 668 dynamically, 45 979 unresolved (46 106 indexed function-pointer
  loads kept with their displacement, never a guessed target).
* **RTOS**: µITRON 4.0 service-call table (49 entries) with standard function codes naming 36 kernel entries, consistent with
  every M19 behavioural identification; 190 wrapper functions; vector table (TBR `0x10001c00`, gate at vector 64); kernel
  configuration block with two static task definitions; task packet layout (common trampoline `0x101f5944` → task object vtable at +0x10, body = slot1, then `ext_tsk`; stacks in pool 5).
* **Object model**: 1 738 vtables / 19 864 slots; 259 static `.data` rows; 19 curated class layouts.
* **Memory map**: 44 regions (ROM, `.data`/`.bss`, 8 pools, SRAM, framebuffers, MMIO blocks); DRAM ↔ LCD-physical
  translation (−`0xc0000000`) EXECUTED for the display; other windows not translated by any executed path.
* **Subsystems**: 329 curated names; 218 functions labelled by single-subsystem callers and 106 by string keywords
  (INFERRED/LOW, marked in `subsystem_evidence`).
* **Video**: the gate `0x104f786e` re-read as a runtime state query with 140 static callers; the movie pipeline mapped
  statically (MJPEG/AVI, controller, resolution LUT, quant scaler); no video code executed.

## 6. What remains unknown (14 items, ranked in `K5II_M20_RESEARCH_BACKLOG.md`)

Scheduler/tasks (U-02), the `0x67000000` peripheral and its interrupt (U-01), the consumer-menu controller (U-03), the SD host
controller (U-06), vendor service-call names (U-13), the second code bank's linkage (U-14), the key-record producer (U-12),
the OSD→panel path (U-04), the movie mode-config value (U-07), pool window mappings (U-05), capture→filter linkage (U-08),
kernel vendor/task-definition fields (U-09), DSP firmware format (U-10), bootloader security (U-11).

## 7. Corrections made in M20

| earlier claim | correction | evidence |
|---|---|---|
| M17: the `.data` copy is the bootloader's job; range `0x1000ac00..0x1000f800` | the firmware's crt0 copies `0x1000ac08..0x1000fb60` (0x4f58 bytes); M17's restore left `0xc0009188..0xc00094e8` zero | trace `crt0` |
| M16–M19: module-init order RECONSTRUCTED | the boot task executes the order itself (landmarks 0–173) | trace `boot` |
| M19: media service `0xb0` registered after the SD host controller identifies a card | registered at boot by the card module `0x104a5162`; readiness checked at mount | trace `boot` |
| M19: `wai_flg 0x100fc2c4` | function code −0x2f = `twai_flg` (timed wait; the stack argument is the timeout) | syscall table |
| M19: `cre_mpl 0x100f9a10` | −0xca = `acre_mpl` (returns the id) | syscall table |
| M5: ≈13 000 functions | 40 589 accepted entries (18 387 CANDIDATE); the two figures measure different things (diff tool vs. conservative walker) | `functions` |

## 8. Database and query demonstration

```
python3 p3ntax_atlas.py stats
python3 p3ntax_atlas.py function 0x106114f8          # devmenu_open: callers 0x1061111a (executor) ..., callees, vtable refs
python3 p3ntax_atlas.py service 0xb8                 # provider obj, registered by 0x1069947c in LCD module init 0x10699d10
python3 p3ntax_atlas.py memory 0xc0b1c800            # pool 1 + 0x19c800, OSD surface region, referenced by 0x1061b908
python3 p3ntax_atlas.py boot                         # 174 landmarks in the firmware's own order
python3 p3ntax_atlas.py rtos | tasks | unknowns | backlog | commands | graph display
```

## 9. Tests

`p3ntax_atlas_tests.py`: 80 checks — identity (4), functions (9), graph (6), objects/vtables (6), services (6), memory (7),
RTOS/boot (10), commands (3), evidence (6), CLI (8), negative controls (12: data as code, odd addresses, RAM as function,
vector words, unresolved indirect sites, conflicting mapping detected, missing evidence detected, duplicate finding rejected,
cross-version guard, dynamic-only edges, CANDIDATE confidence, host card never a provider), reproducibility (3; `--full` +2).
Builder consistency checks: 24/24.

## 10. Success tiers

* **Minimum** (reproducible database of M1–M19 findings, query interface, provenance): met.
* **Intermediate** (function inventory, service map, memory map, subsystem classification, cross-reference queries): met.
* **Full** (coherent atlas across boot, RTOS, services, UI, storage, display, imaging, video with verified findings and
  identified unknowns): met for boot/RTOS/services/UI/storage/display; imaging and video are **static maps with marked
  boundaries**, not executed subsystems.
* **Stretch**: the original module-initialisation driver was identified **and executed** (boot task); additional RTOS task
  relationships established (60 task packets, stacks, trampoline); 220 service providers mapped; video dependencies
  clarified. Consumer UI entry points: **not confirmed**.

## 11. Recommended M21

"The firmware runs its own tasks": a cooperative scheduler over the boot-created tasks (display, UI session, input), the
`0x67000000` tick model, and the consumer-menu controller search over the registered object graph (backlog #1–#3).
