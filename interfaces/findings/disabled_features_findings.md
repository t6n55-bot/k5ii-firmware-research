# K-5 II 1.04 — disabled / gated features (features that exist in code but are turned off)

ROM: `k5ii_104_deobfuscated.rom`, SHA-256 `c551371f…2c66899c`.
Runtime address = file offset + `0x10000000`. All findings are static only (no camera touched).
CPU = Fujitsu FR-family (delayed-branch slots: the instruction after `call:d`/`jmp:d`/`bra:d` executes before transfer).

Evidence labels: **statically-established** (direct from instructions/strings) /
**inferred** (reasoned from established facts) / **unknown**.
Reachability classes: **legitimate-in-camera** (an existing menu/setting/mode/script path, camera used as designed) /
**service-mode** (a real in-firmware path exists but behind a factory/service/debug state whose *entry trigger* is not provable from ROM) /
**firmware-mod-only** / **unknown**.

> Boundary note: this document only records *what exists and how it is gated*. It does
> not describe how to patch flash or flip a flag by modifying the ROM. Where a legitimate
> in-firmware set/enable path exists (a menu toggle or a service-script command), that path
> is noted because it is the camera operating as designed.

---

## 0. The big structure: a factory/service "Development Menu" + an SD-card service-script interpreter

Two co-operating service surfaces carry almost every gated capability below. Neither is a normal
consumer menu item.

- **On-screen "Development Menu" family.** Page-title strings `Development Menu1..5`
  (`0x1079fd20`, `0x1079ff0c`, `0x107a008c`, `0x107a01c8`, `0x107a02f4`). Renderers at
  `0x10611880`+ (Menu1, built via list helper `0x1060c77c`) and `0x10611200`+ (SR-Bulb / AF-F2.8 /
  Region page). Each line's EN/DIS state is read from a context/sysparam object at fixed byte
  offsets (e.g. Menu1 reads obj+0x5e..0x62 at `0x10611976`/`0x106119b8`/`0x106119f2`/`0x10611a2a`).
  **statically-established.**

- **SD-card service-script interpreter.** Orchestrator `0x1060f75c` allocates a 0x400 buffer
  (`0x101f55f0`), opens/reads a numbered card file `C:\%08d.%03d` (`0x1079f698`, fopen/read family
  `0x1047e180`/`0x1047e176`/`0x106ee182`), and runs each line through a **command-name→code parser**
  `0x1060f9aa` (a long `strcmp` chain, strcmp = `0x106ee506`) then an executor. The full command
  vocabulary is the string block `0x1079f6b8…0x1079fa8c`. **statically-established.**
  The orchestrator `0x1060f75c` has **no direct (ldi:32/short) caller** — it is reached through the
  C++ vtable / fn-pointer "invisible-call" wall, so the exact external trigger that starts it is
  **unknown** from ROM. ⇒ the path *exists*; its entry condition is unresolved.

Because the only set/enable paths found for the items below are these two service surfaces, every
item is classified **service-mode** unless noted: a legitimate in-firmware path exists (no flash
patch needed to toggle them), but it is not a consumer menu item and the mode-entry trigger is
unproven.

Script command vocabulary (strcmp keywords, each maps to a numeric op code written into a
parameter block via tail helper `0x1061005a` / `0x10610060`):
`DEBUG_MODE EN/DIS`, `CFDOOR_OPEN EN/DIS`, `WRITE_CF_VNDR EN/DIS`, `SCRIPT_EN_MODE EN/DIS`,
`USR_DAT_CLEAR`, `SWITCH_TEST`, `DISPLAY_TEST`, `MEMORY_TEST`, `RELEASE_AGING`,
`LENS_COMUNICATION_CHECK`, `CPU_ADJ_*`/`DSP_ADJ_*`/`*_CSV_*` (adjustment data), `CPU_ROM_STORE`,
`DSP_ROM_STORE`, `AF_PINT_DISP`, `ICCD_PINT_OFF_CLEAR`, `COLOR_PINT_COR_CLEAR`, `SI_ALL_ON`,
`SR_BULB`, `DIS_AF_F28`, `ONLY_AF_F28`, `VLENS_CTRL`, `LENS_CPU_FIRMUP`, `LENSROM_LOAD/STORE`,
`OPEN_DEBUG_MENU`, `SW_DEBUG_MENU EN/DIS`, `REGION_CODE 0..5`, `DISP_REGION_CODE`,
`CAM_LOG_DAT_READ`, `CAM_LOG_DISP`, `USR_CLEAR_CAM_DISP`, `CRE_RECOVERY_FW`, `G200_TEST`,
`LIVE_VIEW_TEST_MODE EN/DIS`.

---

## 1. DEBUG MODE flag — firmware-wide behavior gate (the template, now fully bounded)

- **What:** a global boolean at RAM `0xc000468c`. When set to 1, ~31 sites across the firmware
  branch into alternate "debug" behavior.
- **Gate / evidence:** `0xc000468c` is loaded and tested `cmp #1` at **31 ldi:32 sites**
  (`0x10207f5e`, `0x10224ba2`, `0x10225274`, `0x102300f0`, `0x1023019e`, `0x102301d2`, `0x10233b38`,
  `0x102340f0`, `0x10234258`, `0x10245f56`, `0x10264fe0`, `0x10266002`, … ). Samples confirmed:
  `0x10207f5c` (`cmp #1,r12 → bne`, picks a different call target), `0x102300ee`
  (`cmp #1 → beq 0x10230140` alternate path), `0x10233b36` (`cmp #0` guard). All observed sites are
  **reads**; the boot-time writer that loads it from persistent storage was not located (**inferred**
  it mirrors a persisted sysparam). **statically-established** that it is a wide read-gate.
- **UI:** menu-line renderer `0x10245f40` reads `0xc000468c` and prints `DEBUG MODE <EN>`
  (`0x10710234`) / `<DIS>` (`0x10710240`) via OSD namer `0x101f756e`; it is case ~0xA of a menu-page
  switch dispatched at `0x10245d78`. A second display label `DEBUG MODE <EN>/<DIS>` lives in
  Development Menu1 (`0x1079fd34`/`0x1079fd4c`, rendered at `0x1061197e`).
- **Set path:** service-script command `DEBUG_MODE EN`/`DIS` (`0x1079f6b8`/`0x1079f6c8`, parsed
  `0x1060f9b2`) and the Development Menu1 toggle.
- **Reachability:** **service-mode.** Enabling it is a legitimate in-firmware toggle (no patch), but
  only through the service menu/script, and it then changes behavior in 31 places.

## 2. SR_BULB — Shake Reduction during Bulb exposures

- **What:** a toggle "SR Bulb" (display `0x1079fc80` "SR Bulb"; script cmd `SR_BULB` `0x1079f900`).
  Controls whether in-body Shake Reduction operates during Bulb (long-manual) exposures.
- **Gate / evidence:** rendered in the SR/AF page at `0x1061124c`; state is stored as a **persistent
  camera parameter** via the info-object accessor family — `0x10493146` fetches the param object,
  `0x1049dbb8` with **selector 0xf** gets/sets the value (`0x1061127e`), `0x1049dd28` writes it back.
  Script path reaches the same store. **statically-established** (toggle + selector); the exact
  runtime effect on the SR controller is **inferred** from the label.
- **Reachability:** **service-mode.** No consumer menu item found; set only through the service
  SR/AF page or `SR_BULB` script command.

## 3. AF F2.8 sensor behavior — "AF F2.8 Disable" / "AF F2.8 Only"

- **What:** two toggles governing the dedicated f/2.8 high-precision AF sensor line:
  `AF F2.8 Disable` (display `0x1079fc88`, cmd `DIS_AF_F28` `0x1079f908`) and
  `AF F2.8 Only` (display `0x1079fc98`, cmd `ONLY_AF_F28` `0x1079f914`).
- **Gate / evidence:** rendered at `0x106112d2` / `0x10611352`; stored via the same accessor family
  with **selector 0x11** (`0x10611304`) and **selector 0x12** (`0x10611386`). **statically-established**
  (toggles + selectors); downstream AF effect **inferred** from labels.
- **Reachability:** **service-mode.** Not a consumer menu item.

## 4. REGION CODE — market/region lock value (0..5)

- **What:** a settable region code 0–5. Script commands `REGION_CODE 0..5` (`0x1079f994…0x1079f9e4`),
  `DISP_REGION_CODE` (`0x1079f9f4`), display `REGION CODE:%02d` (`0x1079fc6c`) and
  `REGION CODE <%02X>` (`0x1079fe3c`).
- **Gate / evidence:** region value is read/displayed in the service pages (`0x10611088`,
  `0x106113ec`, and Development Menu1 at `0x10611ac4`); `REGION_CODE n` commands matched in the
  parser at `0x1060fef4`+. **statically-established** that the region value is service-settable.
  *What it gates downstream* (language sets, PAL/NTSC video, feature availability) was **not traced**
  — no PAL/NTSC/video-system strings exist in this image (only `24PK` appears), so the usual
  video-system split is **unknown/absent** here. The model-id constant `0x00012f70` (`0x10000014`)
  is **not** referenced by any ldi:32 immediate, so no in-code model-string equality gate was found.
- **Reachability:** **service-mode** for setting; downstream feature gating **unknown**.

## 5. "Script enable" / "Auto test" / "Live-view test" meta-gates

- **What:** three mode flags that arm further behavior:
  `SCRIPT_EN_MODE EN/DIS` (`0x1079f720`/`0x1079f734`; display `SCRIPT EN MODE <EN/DIS>`
  `0x1079fdc4`/`0x1079fddc`), `AUTO TEST MODE <EN/DIS>` (`0x1079fdf4`/`0x1079fe0c`),
  `LIVE_VIEW_TEST_MODE EN/DIS` (`0x1079fa5c`/`0x1079fa74`; `LIVEVIEW TEST -EN-/-DIS-`
  `0x107a03b0`/`0x107a03c8`).
- **Gate / evidence:** parsed in the service-script chain (`SCRIPT_EN_MODE` at `0x1060fa74`);
  Development Menu1 renders the `SCRIPT EN MODE`/`AUTO TEST MODE` lines from context bytes
  obj+0x61/+0x62 (`0x10611a34`/`0x10611a?`). **statically-established** as flags; exact armed
  behavior **inferred** (SCRIPT_EN_MODE plausibly bootstraps script execution; LIVE_VIEW_TEST a LV
  diagnostic path `LIVE_VIEW_TEST_MODE` under `G200`).
- **Reachability:** **service-mode.**

## 6. Factory diagnostics & data-R/W suite (present, service-only)

Extensive factory functionality exists as Development-Menu pages + script commands, none in the
consumer UI. **statically-established** that the code/strings exist; individual hardware effects
mostly **inferred** from labels. All **service-mode**.

- Hardware tests: `SWITCH TEST`, `DISPLAY TEST`, `MEMORY TEST` (`MEMORY TEST 50Mbyte`, DRAM r/w),
  `MEDIA TEST` (card r/w/init), `DUST REDUCTION TEST`, `RELEASE AGING <MAN/AUTO>` (shutter aging,
  `RELEASE TIMES %4d/%4d`), `G200 TEST`. Executor `0x105d329c` + BOARD TEST menu `0x10797ef8`
  (CPU Port1/2, DPU/SRIC, AUDIO IC, AFE, RTC) ride the USB vendor protocol (see
  `pcsync_remote_findings.md`).
- Version/ID readouts: `BOARD VER` / `Board Version:%02X` (`0x107a02bd`), `DSP CHIP VER`.
- Adjustment data move (camera↔SD, CSV/BIN): `CPU/DSP ADJ DAT CAMERA=>SD` / `SD=>CAMERA`,
  `C:\KB%03d*.CSV/.BIN/.ADJ/.USR/CAM.LOG`, `CPU_ADJ_CSV_WRITE/READ`, `ALL_ADJ_DAT_READ`, etc.
- Lens-CPU service: `LENS ROM READ/WRITE` page (`0x107a05d8`), `LENS ROM DAT SD<=>CAMERA`,
  `LENS CPU FWUP` / `LENS_CPU_FIRMUP`, `LENS COMUNICATION CHECK` — can read/write the lens CPU
  firmware (cross-ref `lens_mount_findings.md`).
- AF/optical calibration display: `AF PINT DISP`, `AF PINT OFFSET`, `ICCD PINT OFF CLR`,
  `COLOR PINT COR CLR`, `SI_ALL_ON` ("SUPERIMPOSE ALL ON" — light every AF-point superimpose LED).
- `CAMERA LOG DISP` / `CAM_LOG_DAT_READ` (`TOTAL COUNT`, `WIRELESS CH`, `PINT OFFSET`).
- `CRE_RECOVERY_FW` / `Create Recovery Firmware` (`0x1079fa40`/`0x1079fb94`) — build a recovery
  firmware image. `CFDOOR_OPEN`/`CARDDOOR OPEN` and `WRITE_CF_VNDR`/`WRITE CARD VNDR` toggles.
- `USR_DAT_CLEAR` / `USR DAT CLEAR`.

## 7. Items checked and found NOT gated (honest negatives)

- **GPS / O-GPS1** (`GPS STATE` `0x106fbdec`, `SetGpsInformationData`, `GPS_DAT?.TXT`,
  `==== GPS F/W UPDATE ====`): standard external-accessory support, not a disabled internal feature.
- **INTERVAL** (`0x1079e87b`), **HDR** (`[HDR]` `0x10790434`), **Movie** (`MOVIE START/STOP`,
  `MOVIE RECOMMEND AV`, AVI/MJPG muxer): these are normal consumer features present and enabled;
  no evidence of a disable gate around them.
- **Model-string equality lock:** the model id `0x00012f70` is not referenced by any ldi:32 site
  → no in-code "is this model X" feature lock found.

---

## Summary table

| # | Feature | Gate (addr/flag) | Set/enable path | Reachability | Evidence |
|---|---------|------------------|-----------------|--------------|----------|
| 1 | DEBUG MODE (wide behavior gate) | global `0xc000468c`, 31 read sites | `DEBUG_MODE EN` script cmd / Dev-Menu1 toggle | service-mode | statically-established (effect-breadth); writer inferred |
| 2 | SR in Bulb | param selector 0xf (`0x1049dbb8`) | `SR_BULB` cmd / SR-AF page | service-mode | established (toggle); effect inferred |
| 3 | AF F2.8 Disable / Only | selectors 0x11 / 0x12 | `DIS_AF_F28`/`ONLY_AF_F28` / page | service-mode | established (toggle); effect inferred |
| 4 | Region code 0..5 | service region param | `REGION_CODE n` cmd / pages | service-mode (set); downstream unknown | established (settable); gating unknown |
| 5 | Script/Auto-test/LV-test meta-flags | Dev-Menu1 obj+0x61/+0x62; script flags | `SCRIPT_EN_MODE`/`AUTO`/`LIVE_VIEW_TEST_MODE` | service-mode | established (flags); behavior inferred |
| 6 | Factory diagnostics + adj/lens-ROM R/W suite | Dev-Menu pages + script cmds; USB vendor exec `0x105d329c` | service menu / script / USB vendor | service-mode | established (exists); HW effects inferred |

**Bottom line:** the K-5 II main-CPU image carries a large **factory/service layer** — an on-screen
Development Menu (pages 1–5) and an SD-card service-script interpreter (`C:\%08d.%03d`, parser
`0x1060f9aa`) — that exposes toggles and diagnostics absent from the consumer UI. The genuinely
"hidden camera-behavior" items are **SR-in-Bulb**, **AF-F2.8 Disable/Only**, **Region code**, and the
firmware-wide **DEBUG MODE**. All have a legitimate in-firmware set path (no flash patch required),
but all sit behind a service/factory state; the precise trigger that *enters* that state is reached
through the vtable/fn-pointer invisible-call wall and is **not provable from this ROM**. No
model-string feature lock and no PAL/NTSC video-system split were found in this image.
