# K5II — the service-script path end to end: `[OPEN_DEBUG_MENU]` → Development menu (M19)

Offline: ROM + private emulated RAM; no camera, no flashing, no modified image. 2026-10-26.
Reproduce (from `interfaces-branch/tools/`): `python3 p3ntax_script.py` (evidence run → `script_path_trace.txt`,
`script_path_state.json`, `lcd_script_*.raw/.png`), `python3 p3ntax_script_tests.py` (**67/67**; U/K/P/F/N groups).
Modules: `p3ntax_script.py` (runtime), `p3ntax_vcard.py` (virtual SD card), `fr_emu.py` (+`BLOCK` sentinel,
`fr_emu_tests.py` 26/26), card fixture `virtual_card/00077680.536` = `[OPEN_DEBUG_MENU]\r\n`.
Labels: **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**.

## Headline (EXECUTED, original firmware on the full display + registry + storage stack)
A service script on the card opens the Development menu exactly as SHOW mode 3 does — **the rendered frame is
byte-for-byte identical to M16's** (`lcd_devmenu1_initial.raw`, 235 008 firmware pixel writes, the same 12
writer PCs), and after DOWN identical to M16's DOWN frame. Every step below is firmware code; the host supplies
only the boundaries listed at the end.

| step | firmware code (EXECUTED) | evidence |
|---|---|---|
| storage stack | file-manager init `0x1058f040` runs the storage init `0x106c1d32` (drive table `0x106c27aa`, FAT volume `0x106be640`, FS object `0x106c0ddc`) and copies the FS object at `0x1058f110`; the **start phase** `0x1058f182` makes the volume register its FAT disk callbacks (`0x106be70c` → `0x106de7bc`) | `steps` in the trace |
| card mount | FS mount `0x106c18d4(fs, "C")` (what the card module's insert handler `0x104b38ae` calls): media ready/present → FAT volume mount `0x106bf2ba` (probe read of sector 0) → FAT library mount `0x106dd602("C:")` → drive C object = the volume's interface (`fs+0xc`) stored in the FS drive array | status 0, `fat_lib_mount_calls=[0x106bf33e]` |
| SHOW mode 1 | open routine `0x1060f4d8` → service-command screen `0xc006c090` (ctor `0x1060f300`: request bytes `+0x7d..+0xa9`, flag `+0x74`, task `+0x5c`) → onOpen `0x1060f56e` → **script reader `0x1060f75a`** | 497 438 insns, `opened_flag=1` |
| script file | name from the ROM header: `sprintf("C:\%08d.%03d", *(0x10000014)=77680, *(0x10000010)=536)` = **`C:\00077680.536`**; stat `0x106c14ee` → FS open (vtable +0x28 `0x106c0f3a`) → read (+0x38 `0x106c1070`) → close; the FAT library reads the FAT (LBA 1, 64 sectors), the root directory (LBA 129) and the data cluster (LBA 161) through the media service | sector reads `[(0,1),(0,1),(1,64),(129,1),(1,4),(161,1)]` |
| parsing | line splitter `0x10616c34` (CR-terminated), `[`…`]` token extraction, `;`/`!` comment lines; cascade `0x1060f9aa` compares the token against the 56-entry command table (`0x1079f6b8…`) with `0x106ee506`; `OPEN_DEBUG_MENU` is the 41st compare → `req[0x23]=1` at **`0x1061005c`** | `req_writes=[(0x1061005c,0x23,1)]`, 40 strcmp |
| wake-up | onOpen raises the screen's event flag via `0x101f4e18` (site `0x1060f5a6`); flag id = `*(screen+0x74)` | `set_flg 17` |
| task | task body `0x1060f704` (vtable `0x1079f630` slot 5): wait satisfied → clear → **executor `0x10610068(ctx, ctx+0x7d)`** → `req[0x23]` branch `0x1061111a` → Dev-menu open routine `0x106114f8` (from `0x10611126`) → child stored at `ctx+0xac` by **`0x1060f750`**, done flag `ctx+0x7c` by `0x1060f758` → second wait **blocks** | 661 insns, `blocked={'flag':17}` |
| switch | next event: service handler `0x1060f50a` returns `*(ctx+0xac)` = DevMenu1 `0xc006c148`; the session loop runs onClose(`0xc006c090`, `0x1060f5b6`) and onOpen(`0xc006c148`, `0x10611674`); `session+0x50` written only by `0x1060c35a` | event record |
| render | DevMenu1 onOpen draws through the M16 renderer into the session's draw surface | frame sha256 `050d05ba…` = M16 |

Negative controls (EXECUTED): no file → stat fails, onOpen returns 0, screen not opened (N1); unknown / lower-case
token or a `;` comment line → the file still opens the screen (the reader returns the open handle), the executor runs
with an empty request, stores no child, and the next event makes the handler return 0 → the session **closes** the
service screen (onClose + exit signal) — no Development menu (N2–N4); wrong file name → not found (N5); an
unimplemented card slot stops the run with the slot named (N6); the task body without a wake-up blocks at its first
wait (N7); an event before the task ran keeps the service screen (N8).

## A correction to M16/M18 (EXECUTED): the "VRAM 0x19c800" surfaces are pool-relative
M16–M18 ran with the M14 syscall model (`int #0x40` → 0), so the RTOS memory-pool allocation `pget_mpl` returned
no block and the display laid its surfaces out **relative to a NULL block**: `0x19c800` is the OSD surface's
offset. With the firmware's own pool table modelled (`cre_mpl` from `0x106f14f8`: 8 pools; the display and the
C++ helpers `0x101f55f0` use the main DRAM pool **`0xc0980000`** (table entry 1)), the same surface is
**`0xc0b1c800` = `0xc0980000 + 0x19c800`**, the LCD block-B OSD register holds `0xb1c800` (= CPU address −
`0xc0000000`, DRAM-physical), the image plane is at `0xaac000/0xaf7000/0xb09c00` and block A's OSD at `0xbc5400`.
The pixels, geometry, writer PCs and write counts are unchanged. M16/M18's "block A OSD never CPU-written" holds
for the new addresses too. Pool index 4 (`0x80300000`, 4 MB) holds the small objects (drive table, FS, line
buffers); the physical mapping of the `0x80000000` window is UNKNOWN.

## Host boundaries (all RECONSTRUCTED; `BOUNDARIES` in `p3ntax_script.py`)
- **RTOS event flags** — the firmware wrappers (`0x101f4e18` set, `0x101f4e30` clr, `0x101f4e50` wai, `0x101f4efc`
  cre) execute; only the `int #0x40` gate is modelled by kernel entry in r12 (`acre_flg 0x100f98e8`, `cre_flg
  0x100f9f8c`, `set_flg 0x100fad28`, `clr_flg 0x100f9f20`, `wai_flg 0x100fc2c4`; OR-wait when mode bit0 set; the
  kernel's own code is in ROM but its tables and dispatcher are not emulated). An unsatisfied wait on the
  scheduled task's flag or on a flag that executed code set → **BLOCK** (the emulator stops; `fr_emu.BLOCK`).
  An unsatisfied wait on any other flag (e.g. the display task's acknowledgement) is answered without a
  pattern as in M14/M16 and counted (`foreign_acks`, 21 per run).
- **RTOS memory pools** — `cre_mpl 0x100f9a10` records the firmware's table, `pget_mpl 0x100fd83c` bump-allocates
  inside the declared range, `rel_mpl` is a no-op.
- **SD card** — a host media-service object registered as id **0xb0** (what the card-mount module `0x104a5018`
  registers from descriptor `0x1077fdc4` after the SD host controller identifies a card). Slots the firmware
  calls, with their contracts taken from the call sites: `+0x58 ready(name)`, `+0x18 present()`, `+0x48
  read(lba, count, buf)`, `+0x78 error_code()`, field `+0x14` (media class; `< 0x04040000` selects the FAT volume
  driver at `0x106c195e`), and the storage init's `+8 iface +0x18 attach`. Every other slot traps. Content: a
  FAT16 superfloppy image built on the host (`build_fat16_image`) from the `virtual_card/` directory — the
  firmware's FAT library parsed it (boot sector, FAT, root directory, data cluster). Writes are not offered.
- **Card insertion / boot phases** — the host calls the file manager's start method `0x1058f182` and the FS mount
  `0x106c18d4(fs,"C")`; in the camera the boot sequence and the card-detect handler (`0x104b3880..`) do this.
  The file manager's own mount method `0x1058f99e` mounts a *different* volume (`mgr+8`, the KB-data store),
  not the card.
- **Task scheduler** — the host runs the service screen's task body once after onOpen; it stops at its second
  wait.
- Inherited from M14–M17: allocator `0x101f55ae`, FR I/O model, `.data` image restore, module-init order.

## Also executed on this stack
- `[DEBUG_MODE EN]`: cascade sets `req[0]=1` (`0x1060f9d2`), the executor enters that branch (draws "WAIT..." text
  via `0x1060c77c`, writes `0xc005ac78/0xc005ac60`) and then stops at a handshake wait — the branch needs the UI
  task's phase-1 acknowledgement (`ctx+0x39`), which the host scheduler does not provide. Not completed.
- SHOW mode 2 (`0xc006c4ec`): still stops (jumps through a NULL service into low memory, as in M18).

## Still UNKNOWN
The SD host controller and the card module's insert handler (not executed); the physical mapping of the
`0x80000000` pool window; the handshake for commands that draw text (`ctx+0x39`); the mode-2 screen's service.
