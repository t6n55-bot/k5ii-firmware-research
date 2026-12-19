# K5II — Storage stack and script engines (M20 consolidation of M19 + static maps)

Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. Database: `subsystem storage`, `subsystem script`,
`commands`, findings STO-001, SCR-001/002; traces `script_path`, `boot`. Virtual storage stays read-only; no command that
writes persistent state was executed.

## 1. The M19 path, end to end (EXECUTED unless marked)

| stage | code | evidence |
|---|---|---|
| media service `0xb0` | registered by the **firmware's card module** at boot (`0x104a5162`, trace `boot`); in the M19 harness a host **virtual card object** (`p3ntax_vcard.VirtualCard`: slots `+0x58 ready(name)`, `+0x18 present()`, `+0x48 read(lba,count,buf)`, `+0x78 error_code()`, field `+0x14` media class; every other slot traps) replaces it over a host-built FAT16 image | EXECUTED registration / RECONSTRUCTED object |
| file manager | singleton `0xc005e58c` (`0x1058f00e`, vt `0x1079424c`): init `0x1058f040` runs the storage init `0x106c1d32` (drive table `0x106c27aa`, FAT volume `0x106be640`, FS object `0x106c0ddc`) and copies the FS pointer at `0x1058f110`; **start** `0x1058f182` makes the volume register FAT disk callbacks (`0x106be70c` → `0x106de7bc`); `0x1058f99e` mounts the KB-data store (not the card) | EXECUTED (boot trace runs init+start in the firmware's own order) |
| FS mount | `0x106c18d4(fs, "C")` — what the card insert handler `0x104b38ae` calls (`0x104b3880` executed in the boot trace without a card) → media ready/present → `0x106c195e` selects the FAT volume driver when media class `< 0x04040000` → FAT volume mount `0x106bf2ba` (probe read sector 0) → FAT library `0x106dd602("C:")` → drive object = volume secondary iface stored in the FS drive array | EXECUTED (M19) |
| file API | `fs_stat 0x106c14ee`, `fs_open +0x28 0x106c0f3a`, `fs_read +0x38 0x106c1070`, `fs_close +0x30 0x106c0ff2`; FAT volume `+0x20 open 0x106be7dc`, `+0x30 read 0x106be89e`, `+0x78 stat 0x106bebc0`; sector read `0x106bf1d4` (3 retries) → media `+0x48` | EXECUTED |
| script file | name `sprintf(0x106ee182, "C:\%08d.%03d", *(0x10000014)=77680, *(0x10000010)=536)` = **`C:\00077680.536`** | EXECUTED |
| reader | `0x1060f75a`: 0x400 line buffer + 0x80 token buffer from pool 4 (`0x101f55f0`), line splitter `0x10616c34` (CR), `[`…`]` tokens, `;`/`!` comments; returns the open handle whenever the file opened | EXECUTED |
| cascade | `0x1060f9aa`: `strcmp 0x106ee506` against the 56 names in table order; each match sets a byte of the request block `req[0x00..0x2c]` (`DEBUG_MODE EN` → `req[0]=1` at `0x1060f9d2`; `OPEN_DEBUG_MENU` → `req[0x23]=1` at `0x1061005c`) | EXECUTED for those two, STATIC for the rest |
| wake-up | onOpen raises the screen's flag (`0x101f4e18` at `0x1060f5a6`) | EXECUTED |
| executor | task body `0x1060f704` → `0x10610068(ctx, ctx+0x7d)`; `req[0x23]` branch `0x1061111a` → Dev-menu open `0x106114f8`; result stored at `ctx+0xac` (`0x1060f750`), done flag `ctx+0x7c`; `req[0]` branch draws `WAIT...` and spins on the UI-task handshake `ctx+0x39` | EXECUTED (first), partial (second) |
| transition | next event: handler `0x1060f50a` returns the child → session switch → frame identical to M16 | EXECUTED |

## 2. Script command table (STATIC, 56 names at `0x1079f6b8`; order = cascade compare order)

Risk classes are INFERRED from the names and the two executed branches; executor branches other than the two above were
not executed. `python3 p3ntax_atlas.py commands` prints the table with the classes.

| idx | name | risk (INFERRED) | status |
|---|---|---|---|
| 0/1 | DEBUG_MODE EN / DIS | state change (DEBUG MODE flag `0xc000468c`; draws WAIT…) | EN executed partially (handshake) |
| 2/3 | CFDOOR_OPEN EN / DIS | state change | static |
| 4/5 | WRITE_CF_VNDR EN / DIS | state change (card vendor write mode) | static |
| 6/7 | SCRIPT_EN_MODE EN / DIS | state change (the "enable dev mode" command of master §4) | static |
| 8 | USR_DAT_CLEAR | **persistent: clears user data** | static |
| 9–12 | SWITCH_TEST, DISPLAY_TEST, MEMORY_TEST, RELEASE_AGING | hardware exercise (RELEASE_AGING cycles the shutter) | static |
| 13 | LENS_COMUNICATION_CHECK | hardware exercise | static |
| 14–20 | CPU_ADJ_FLG_CLEAR, CPU_ADJ_CSV_WRITE, CPU_TST_CSV_WRITE, CPU_ADJ_CSV_READ, CPU_TST_CSV_READ, CPU_ROM_STORE, DSP_ROM_STORE | **calibration data: READ = card export (`C:\KB%03dADJ.CSV`, `KB%03dTST.CSV`), WRITE/STORE = persistent writes** | static |
| 21 | AF_PINT_DISP | display | static |
| 22/23 | ICCD_PINT_OFF_CLEAR, COLOR_PINT_COR_CLEAR | **persistent: clears calibration** | static |
| 24 | SI_ALL_ON | state change | static |
| 25–31 | CPU/DSP/ALL _ADJ/USR _DAT _READ/_WRITE | READ = export; **WRITE = persistent** | static |
| 32 | SR_BULB | state change (SR during bulb) | static |
| 33/34 | DIS_AF_F28 / ONLY_AF_F28 | state change (AF F2.8 behaviour) | static |
| 35 | VLENS_CTRL | hardware exercise | static |
| 36 | LENS_CPU_FIRMUP | **destructive: lens firmware write** | static |
| 37/38 | LENSROM_LOAD / LENSROM_STORE | LOAD read-only / **STORE persistent** | static |
| **39** | **OPEN_DEBUG_MENU** | read-only / display | **EXECUTED (M19)** |
| 40/41 | SW_DEBUG_MENU EN / DIS | state change | static |
| 42–47 | REGION_CODE 0..5 | **persistent: market/region lock** | static |
| 48 | DISP_REGION_CODE | display | static |
| 49/50 | CAM_LOG_DAT_READ / CAM_LOG_DISP | export / display | static |
| 51 | USR_CLEAR_CAM_DISP | display (+ clear?) | static |
| 52 | CRE_RECOVERY_FW | **destructive to the card, not to flash** — CORRECTION 2026-11-22 (K-5 IIs 1.07 hand-off §2.6, re-read on 1.04): the step engine `0x1058f928..` (table `0x107942d0`, path format `0x10794330` `%s:\KB%03d` → `C:\KB536`, no extension) writes the file's sectors to block device **0xb0** (`ldi:8 #0xb0,r10` at `0x1058f9c4`) with read-back; 0xb0 is the media-service id of the SD card (M39 registers the virtual card there). It makes a raw recovery **card** for the boot-block loader `0x100f0ca4` (K5II_M23 correction), destroying the card's file system; `0x1058f8b8/0x1058f924` are the object's constructor/registration, not flash helpers. | static |
| 53 | G200_TEST | hardware exercise | static |
| 54/55 | LIVE_VIEW_TEST_MODE EN / DIS | state change | static |

Static analysis is sufficient for the unsafe commands; none will be executed in the emulator with a writable card.

## 3. AUTORUN `$` interpreter (STATIC, master §5)

`C:\AUTORUN.536`; loader `0x10609468` (length ≤ 20000, buffer at controller+0x70), dispatcher `0x10609522` (25 commands,
pointer table `0x1079e73c`, names `0x1079e7d0` 9 B/entry): END, EXIT, PAUSE, WAIT, GOTO, IFGOTO, ALLCLR, CLS, PRINT,
LANGUAGE, COLOR, `$`, `%`, GOSUB, IFGOSUB, RETURN, IF, ELSE, WHILE, INTERVAL, CYCLE, FILEOUT, FSEARCH, TIMERON, TIMEROFF.
The table entries are 6-byte stubs (`0x10609564..`) that reach the implementations (PAUSE → `0x10609632`, WAIT →
`0x106096a0`, PRINT → `0x10609700`, `$` → `0x1060975e` → `0x1060b03a`). `$` requests reach the receiver singleton
`0xc006a8d0` (family 0x0b draw, 0x10 battery). FILEOUT/`$` cannot read arbitrary memory (M10).

## 4. Other card channels (STATIC)

`C:\SYSPARAM.TXT` (reader `0x104a5e7a`, RAM-only), `C:\Debug.txt` (`0x1050f0dc`), service file logger (`0x105145ba`, vt
`0x1078c5bc` slot 8), `Out%04d.raw`, `C:\LvGn####.txt`, updater files `C:\KB536*.BIN` / `FWDC216*.BIN` (`0x104b3b56`).

## 5. Boundaries and unknowns

SD host controller / card detect (U-06): the media object is registered by firmware, but its sector reads go to hardware
the emulator does not have; the host object serves them. Write path never executed. The `ctx+0x39` handshake needs the
UI task (U-02). `0x80000000` pool window mapping (U-05).
