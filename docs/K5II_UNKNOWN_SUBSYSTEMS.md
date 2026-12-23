# K5II — Subsystems beyond the camera features (M20 discovery pass)

Broad, reliable map of the other firmware subsystems: entry points, dependencies, classification. Labels **EXECUTED /
STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. Sources: the interfaces-branch findings (USB, UART, CPUCOM, grip, hot shoe,
PC-sync, SD debug, SoC identity), master reference §9–§14, and the M20 atlas (`search <text>`, `strings <text>`).

| subsystem | classification | entry points / anchors | dependencies | evidence |
|---|---|---|---|---|
| **USB device stack** | protocol framework (object graph) with Mass Storage BOT/SCSI and PTP/MTP | CBW `"USBC"` parser `0x105f219e`; `PtpFileService 0x105f694c`; `MTPClassDriver 0x10601ef2`; descriptors runtime-built; vendor/service opcodes present (usb findings 6); label drawer `0x105ea6ea` ("PC DEBUG"/"PC VENDOR" are display labels) | storage stack (MSC exports the card), controller MMIO not in the protocol cluster | STATIC/HIGH |
| **Firmware update** | structural-only updater | entry `0x104b3b56`, checks `0x104b4e56`, filename→region map `0x104b6814` (`KB536→0xa00000`, `S→0x540000`), flash loop `0x104b4868` (program `0x104b569a`, readback-verify `0x104b585c`); dev-menu item CRE_RECOVERY_FW | storage reads, flash driver (hardware) | STATIC/HIGH; bootloader-side integrity UNKNOWN (U-11) |
| **Battery / power management** | A/D sampling + controller transitions | battery A/D `0x10492f90…`; grip presence encoded in battery KIND (grip findings G2); controller model: primary 0–3 / secondary 0–4 tasks, transitions `0x105e42ea` → queue worker `0x101f523e` → `0x105e4e0c` → `0x105e4f30/0x105e5072`; power-off hang analysis (master §12) | RTOS mailboxes, sub-CPU switches | STATIC/MEDIUM |
| **Thermal monitoring** | temperature block in movie termination | getter `0x1048b6f0`, caller `0x105eb382` skips `0x1062db88` when a SYSPARAM flag is set (master §15) | AE singleton | STATIC/MEDIUM |
| **RTC / timers** | kernel timer driver + application alarms/cyclics | ~~kernel driver init `0x100f0f18`~~ CORRECTION 2026-11-22 (K-5 IIs hand-off §2.3, reference scan repeated on 1.04): `0x100f0f18` has exactly one caller, `0x100f0f44` inside the reset loader's card-read routine `0x100f0f3c` — it is the **SD raw-sector recovery loader's own timer-hook set-up** (base `0x67000000`, callbacks `0x100f0efe/0x100f0ee4` into BSS `0xc004d174`, cleared by crt0 afterwards), not a kernel driver; 23 alarms + 9 cyclic handlers created at boot | interrupt vectors (U-01) | STATIC/EXECUTED, role INFERRED |
| **Flash (strobe) control** | P-TTL message dispatcher with wireless multi-channel data | hot-shoe findings 1–3; electrical layer not located | CPUCOM (sub-CPU owns the trigger) | STATIC/MEDIUM |
| **Sensor cleaning / shake reduction** | SR information receiver | `0x10495dc4` (+0x1b4), SR_BULB gate (script command 32) | CPUCOM InformationData | STATIC/MEDIUM |
| **GPS / accessory** | not found | no GPS strings in the main image (O-GPS1 support arrived in later models/firmware — not asserted) | — | UNKNOWN |
| **Remote control** | IR/cable release are sub-CPU inputs; PC-sync terminal is a flash output | pcsync/remote findings A–B; factory BOARD TEST jig infrastructure (finding C) | CPUCOM | STATIC/MEDIUM |
| **Factory diagnostics** | Development menu (5 pages, 18 classes), service-script commands (56), AUTORUN `$` (25), BOARD TEST, CSV export/import of adjustment data | `K5II_UI_ARCHITECTURE.md`, `K5II_STORAGE_AND_SCRIPT.md` | storage, display | EXECUTED (menu, OPEN_DEBUG_MENU) / STATIC |
| **Error logging / debug output** | UART console (output-only at the emit layer), screen/file/PC debug targets, service file logger, `C:\Debug.txt`, camera log (`CAM_LOG_DAT_READ/DISP`) | console init `0x104821a8` (first boot phase call, EXECUTED), putchar `0x101f5a5c`, printf `0x101f5ac6` (225 callers), assert `0x101f5b10`, dead hexdump `0x101f5b76`; file logger `0x105145ba` | UART I/O bank `0x60`, storage | EXECUTED/STATIC |
| **Inter-processor link (CPUCOM)** | framed serial protocol to the sub-CPU (FM3 or MB95F on the T101 board) | InformationData dispatcher `0x10495462`, table `0x1077bd84`, ids `0x000a00xx`; `CPUCOM ERROR`, `Cmd DtoC/CtoD` strings; second serial channel near I/O `0xa0` (uart U3) | serial bank `0x510/0x540..0x564` | STATIC/HIGH |
| **Resource / icon engine** | zero-run + differential-Huffman icon codec, descriptor table | `0x10100008` table, loader `0x104054d2` (EXECUTED), get-bitmap `0x1040512c` (async, 12 syscalls) | RTOS + DMA (worker task) | EXECUTED/STATIC |
| **DSP firmware / image pipeline** | packed tail `0x10a80000..` + `C:\KB%03d.ADJ`; not the Custom Image tables, which are in the main ROM (K-5 IIs 1.07, `K5IIS_107_CUSTOM_IMAGE_COLOUR_TABLES.md`) | DSP_ROM_STORE / DSP_ADJ_DAT_* commands | DSP (outside FR) | STATIC; format UNKNOWN (U-10) |
| **Second code bank** | `0x10800000..0x10980000` dense FR code; 277 functions reached (`0x1084xxxx/0x1085xxxx`); 29 `ldi:32` references from the main bank | linkage UNKNOWN (U-14) | | STATIC |

Classification method: string clusters (`KEYWORDS` in `build_p3ntax_atlas.py`) attach INFERRED/LOW subsystem labels to
functions that reference ≥2 matching strings (106 functions); nothing above is asserted from a string alone — each row
cites code anchors from the earlier findings or the executed traces.
