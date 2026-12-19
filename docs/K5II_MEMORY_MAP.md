# K5II — Firmware memory map (M20)

K-5 II v1.04, main image sha256 `c551371f…6899c`. Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**.
Database tables `regions`, `memory_pools`, `mmio_registers`, `io_refs`; CLI `python3 p3ntax_atlas.py memory <addr>`,
`memory-map`. Export `atlas_exports/memory_regions.csv`.

## 1. ROM (runtime `0x10000000` + file offset)

| range | content | evidence |
|---|---|---|
| `0x10000000..0x10000100` | header: model id `0x00012f70` @`0x14`, version `0x0104` @`0x1c`, copyright @`0x24` | STATIC (M1) |
| `0x10001c00..0x10002000` | **interrupt/exception vector table** (TBR; vector *n* at `0x10001ffc−4n`) | STATIC (M20: `mov r0,dr0` at `0x100f24d6`) |
| `0x1000ac08..0x1000fb60` | **`.data` initial image** (0x4f58 bytes → RAM `0xc0004590`) | EXECUTED (trace `crt0`) |
| `0x10100008..0x10103e78` | icon descriptor table (20 B/entry), icon source `0x10103e78` | EXECUTED (M9.1) |
| `0x100f0000..0x100ff000` | **RTOS kernel + crt0** (kernel entries `0x100f9xxx..0x100fdxxx`, gate `0x100f9442`, config `0x100fdf08..0x100fe31c`, service-call table `0x100fe0f4..0x100fe27c`) | STATIC (M20) |
| `0x101f0000..0x101ff000` | C/C++ runtime + RTOS wrappers (pool helpers `0x101f55f0`, task create `0x101f57e8`, registry `0x101f3daa..0x101f3f7a`, console `0x101f5a02`) | EXECUTED |
| `0x10200000..0x106f1000` | application code (bank 1); function hull in `regions` kind `code` | STATIC (walker) |
| `0x106f14f8..0x106f1578` | RTOS memory-pool table (8 × {attr,size,base,blksz}) | EXECUTED (M19) |
| `0x106f1000..0x10800000` | rodata: vtables (1 738 found), strings, command tables (`0x1079f6b8` script names, `0x1079e73c` AUTORUN), LUT colour records `0x107c0004`, menu labels `0x1079fd20` | STATIC |
| `0x10800000..0x10a00000` | **second code bank** (own marker `a55a5aa5` at `0x1080000c`; dense FR code, e.g. `0x10850000`); only `0x1084xxxx/0x1085xxxx` reached by references (277 functions) | STATIC/MEDIUM, linkage UNKNOWN (U-14) |
| `0x10a00000..0x10a80000` | second firmware region (`PENTAX K-5I` header at +0x40; compressed) | STATIC (M1) |
| `0x10a80000..0x10ac0000` | packed tail = DSP firmware (high entropy) | STATIC (M4/M9.1) |

## 2. RAM (`0xc0000000` DRAM window, CPU view)

| range | content | evidence |
|---|---|---|
| `0xc0000000..0xc0004590` | low RAM: kernel/driver work area (e.g. `0xc0000750..` filled by `0x100f253c`; timer driver object `0xc004d174`) | STATIC/MEDIUM |
| `0xc0004590..0xc00094e8` | **`.data`** (initialised globals): 259 static module rows `{0,0,obj,installer,self}`, palette pointer table `0xc000876c`, theme table `0xc0008b6c`, DEBUG MODE flag `0xc000468c`, icon RAM base `0xc000465c` | EXECUTED |
| `0xc00094e8..0xc00778d0` | **`.bss`** (zeroed by crt0): service registry `0xc00094e8` (first word), static singletons `0xc0003cf18`-style … `0xc006e358`, object registry head `0xc00778cc` (last word) | EXECUTED |
| `0xc0020000` | harness stack top (host choice, M14) | RECONSTRUCTED |
| `0xc0900000..0xc0980000` | RTOS pool 2 (blksz 0x14) | EXECUTED |
| `0xc0980000..0xdff00000` | **RTOS pool 1 — main DRAM heap**: display surfaces (OSD `0xc0b1c800` = base+`0x19c800`, image planes `0xc0aac000/0xc0af7000/0xc0b09c00`), large C++ objects | EXECUTED (M19) |

M16–M18 quoted the OSD surface as `0x19c800`: that is the pool-relative offset (pget_mpl returned NULL then); the LCD
controller register holds the DRAM-physical `0xb1c800` = CPU `0xc0b1c800 − 0xc0000000` (M19 correction, finding DSP-001).

## 3. Other windows

| range | content | evidence |
|---|---|---|
| `0x6a010000..0x6a030000` | **on-chip SRAM**: initial SP `0x6a010800`; kernel object pools `0x6a010838..0x6a012048`; kernel task stacks `0x6a014620` / `0x6a014720`; RTOS pools 6/7 (`0x6a015800/0x1800`, `0x6a017000/0x19000`) | STATIC/EXECUTED |
| `0x80200000..0x80300000` | RTOS pool 5 (blksz 0x80): **task stacks** — all 60 boot-created tasks take their stack here | EXECUTED (M20) |
| `0x80300000..0x80700000` | RTOS pool 4: small C++ objects via `0x101f55f0` (drive table, FS, line buffers) | EXECUTED (M19) |
| `0x80700000..0x80900000` | RTOS pool 3 | EXECUTED (table) |
| `0xe0000000..0xffffffff` | RTOS pool 0 (0x20000000 bytes, blksz 0x400) | STATIC; role UNKNOWN |
| `0x80000000` window | physical mapping **UNKNOWN** (U-05): the firmware's own table places working buffers there | — |

## 4. MMIO (CPU-addressed)

| range / register | role | evidence |
|---|---|---|
| `0x0..0x3ff` (direct `dmov` space) | FR on-chip I/O: port banks `0x90..0xa3`/`0xb0..0xc3` (board init), UART `0x60..0x66` (baud reload `0x2be`@`0x66`), LCD handshake byte `0xa2` (bit1), GPIO `0x5a4/0x5ae`, timer/misc `0x48/0x4e/0x448` written by the init hook, board-id nibble `0x5a1` | STATIC/EXECUTED |
| `0x40040000..0x40040800` | LCD controller **block A** (640×480 panel; OSD base `+0xc8` = `0xbc5400`, never CPU-written) | EXECUTED (M18) |
| `0x40040800..0x40041000` | LCD controller **block B** (720-wide; OSD `+0xc8` = `0xb1c800`, pitch `+0xcc` 720; image Y/Cb/Cr `+0x18/+0x1c/+0x20`) | EXECUTED (M18/M19) |
| `0x40050000..0x40050800` | LCD controller **block C** | EXECUTED (M18) |
| `0x40040400 / 0x40040c00 / 0x40050400` | LUT banks (256 × 32-bit `alpha<<24|Y<<16|Cb<<8|Cr`) | EXECUTED (M17) |
| `0x50000000` | halfword read by board init `0x10481da6` (`& 0xf000`) | STATIC |
| `0x5c009000` | LCD/OSD window (M16 lead) | STATIC/LOW |
| **`0x67000024`** | status word polled by the boot task (bit `0x20000`); base `0x67000000` is the kernel timer-like driver's (`0x100f0f18`) | EXECUTED/MEDIUM, identity UNKNOWN (U-01) |

`io_refs` holds the 20 k static `dmov` sites of PROBABLE/CONFIRMED functions (most frequent: `0x60` write, `0x80`, `0xc0`,
`0x0` read); the per-register meaning beyond the rows above is UNKNOWN.

## 5. Address translation

CPU DRAM `0xc0xxxxxx` ↔ LCD-controller physical `0x00xxxxxx` (subtract `0xc0000000`): EXECUTED for the OSD base and the
image planes (M18/M19). The `0x80000000` and `0xe0000000` pool windows are not translated by any executed code path;
whether they alias DRAM is UNKNOWN. Do not assume one mapping for all windows.
