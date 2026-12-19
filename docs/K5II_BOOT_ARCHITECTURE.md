# K5II — Boot architecture (M20)

Firmware: PENTAX K-5 II v1.04, main image sha256 `c551371f…6899c` (runtime address = file offset + `0x10000000`).
Offline analysis only. Labels: **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**; confidence HIGH/MEDIUM/LOW.
Database: `interfaces-branch/tools/p3ntax_atlas.sqlite` — `python3 p3ntax_atlas.py boot`, `finding BOOT-001 … BOOT-006`,
`function 0x100f242a`. Traces: `atlas_traces/crt0.json`, `boot.json`, `boot_ready.json` (`p3ntax_atlas_traces.py`).

## 1. The chain (what the ROM establishes)

| step | address | evidence | what happens |
|---|---|---|---|
| reset vector | `0x10001ffc` → `0x100f04ae` | STATIC/HIGH | the vector table lives at **TBR = 0x10001c00** (vector *n* at `TBR+0x3fc−4n`); the reset handler loads `0x100f242a` |
| crt0 | `0x100f242a` | STATIC/HIGH | seven board-init calls (`0x10481db8 0x10481e88 0x10481ec4 0x10481f44 0x10481f66 0x10482120 0x10482146`; the UART findings' port-bank setup lives in this range) |
| BSS clear | `0x100f2462` | **EXECUTED**/HIGH (trace `crt0`) | `0x6e3e8` bytes `0xc00094e8..0xc00778d0` zeroed — the service registry is the first BSS word, the global object registry the last |
| .data copy | `0x100f248c` | **EXECUTED**/HIGH (trace `crt0`) | ROM `0x1000ac08..0x1000fb60` (0x4f58 bytes) → RAM `0xc0004590..0xc00094e8`; a second, empty segment `0x1000fb60→0xc00094e8` |
| CPU set-up | `0x100f24c8` | STATIC/HIGH | SP = `0x6a010800` (on-chip SRAM), `stilm #0x10`, **TBR ← 0x10001c00** (`mov r0,dr0`), `jmp 0x100fb28c` |
| kernel start | `0x100fb28c` | STATIC/HIGH | validates the configured object counts (`0x100fe03a..0x100fe04e`), initialises the kernel object pools in SRAM (`0x100fdfec..`: `0x6a010838 … 0x6a012048`) |
| init hook | `0x100f24e0` (named by config word `0x100fdf1c`) | **EXECUTED**/HIGH (trace `boot`) | writes I/O `0x448=0x10`, `0x48=0x9e33`, `0x4e=0x1b`, then calls the **40 initialisation routines** listed at `0x100fe27c..0x100fe31c` in order, then `0x10481cf6` (a bare `ret`) |
| static tasks | `0x100fdf2c`, `0x100fdf48` | STATIC/HIGH (layout INFERRED) | two task definitions in the kernel configuration block: a kernel-internal task `{0x100fbd90, attr 0x200000, stack 0x100 @ 0x6a014620}` and the **boot task** `{0x10481cf8, attr 0x10000, stack 0x1000 @ 0x6a014720, 0x44, 0x440, 0x3f4}` |
| boot task | `0x10481cf8` | **EXECUTED**/HIGH (trace `boot`) | `obj = 0x10482170()` (= `0xc003cf18`, vtable `0x10778a08`), then `obj→slot1(obj,0)`, `obj→slot2(obj,0)`, `obj→slot4(obj)` — **three boot phases** — then `int #0x40` with kernel entry `0x100f9356` (`ext_tsk`, INFERRED: the same call ends every task body in the trampoline `0x101f5944`) |

Correction to M17: the `.data` copy is firmware code, not the bootloader, and M17's host restore (`0x1000ac00..0x1000f800`)
was 0x360 bytes short; RAM `0xc0009188..0xc00094e8` (static rows of the storage singletons, FAT-library string tables)
was zero in M17–M19 runs. `p3ntax_lcd.DATA_IMAGE` now uses the executed range; all M14–M19 suites still pass (46/67/26/36).

## 2. What the 40 initialisation routines do (EXECUTED)

Each is a compiler-generated static initialiser: it constructs static objects (`0x104817cc(obj,0)`-style ctors), creates
RTOS objects (the pool manager `0x101f53b0` creates the 8 memory pools from `0x106f14f8` here) and pushes the objects onto
the global object registry `0xc00778cc` (`0x106f0b6a`; 227 pushes). **No service is registered in this phase.** All 40 halt
cleanly (81 326 instructions). `python3 p3ntax_atlas.py sql "SELECT idx, entry FROM init_routines"`.

## 3. What the boot task does (EXECUTED)

The three phases of the boot manager `0xc003cf18` run the firmware's own module initialisation. The landmark order recorded
in trace `boot` (`python3 p3ntax_atlas.py boot`) is:

1. **console init** `0x104821a8` (UART) — first call of phase 1 (confirms the UART finding U1);
2. module **slot0 ctor / slot1 init** of every module M16 had to order by hand (`0x1067d4c4` hal factory ids 0x11..0x93,
   `0x10683122`, `0x106804fe`, `0x10680dc6`, `0x10681a1a`, `0x10685c6a`, `0x10686654`, `0x106844dc`, `0x1068262c`,
   `0x10698272`, `0x1061e242`, `0x1061c8a4`, `0x10699d10` LCD module 0xb8, `0x1069f2d8` LCD drivers, `0x10621852` display state);
3. the four service holders (`0xc005ccb0`, `0xc005c284`, `0xc005e164`, `0xc006c644`);
4. **display slot1** (service lookups) then **display slot2** (LCD bring-up: GPIO bit-bang, LUT upload, surfaces);
5. **file manager init** `0x1058f040` then **start** `0x1058f182`; the **card insert handler** `0x104b3880` runs (no card: no mount);
6. the screen manager open `0x1060c428` is **not** reached before the task blocks.

Totals after the boot task: **220 services registered** (each once), **60 tasks**, 96 event flags, 70 mutexes, 52 semaphores,
39 mailboxes, 23 alarms, 9 cyclic handlers created (`rtos_objects`, `event_flags`, `tasks` tables). This replaces the
RECONSTRUCTED module order of `p3ntax_lcd.CHAIN/HOLDERS` with the firmware's own order (finding BOOT-004).

## 4. Where it stops, and why (boundary)

The boot task ends in `0x104a00c8`, calling `0x104a3672(obj)` until **bit 0x20000 of the word at MMIO `0x67000024`** is set
(`obj+0x134 → +0xc = 0x67000000`). Nothing executed writes it; the only static reference to `0x67000000` is the kernel's
low-level driver init `0x100f0f18` (stores the base and two callbacks `0x100f0efe/0x100f0ee4` into `0xc004d174`) — INFERRED:
a timer/peripheral unit whose interrupt sets the bit. With the bit pre-set (trace `boot_ready`, RECONSTRUCTED hardware
state) the task runs ~12 000 more instructions and spins in a second wait (`0x1067f1bc`, a different driver object).
Tasks are created but the kernel scheduler is not emulated, so nothing runs concurrently (finding BOOT-005, unknown U-01/U-02).

## 5. Boundaries of the boot traces (RECONSTRUCTED)

RTOS `int #0x40` model (M19 flags/pools + host-assigned ids for `acre_*`); FR I/O model (reads 0 except `0xa2` bit1 toggling);
`0x101f55ae` bump allocator; no media-service card object; the board-init calls before `0x100f2462` are not executed
(I/O); `boot_ready` additionally pre-sets `0x67000024`.

## 6. Open

U-01 peripheral identity, U-02 scheduler, U-09 task-definition field roles and kernel vendor, U-14 second code bank linkage; task objects: id at +0, vtable at +0x10, body = slot1 (`tasks` table)
(`K5II_M20_RESEARCH_BACKLOG.md`).
