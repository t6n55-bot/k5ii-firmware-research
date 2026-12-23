# K5II — Photographic subsystem map (M20)

Scope: subsystem **boundaries**, entry points and dependencies — not emulation. Labels **EXECUTED / STATIC /
RECONSTRUCTED / INFERRED / UNKNOWN**. Database: `subsystem imaging`, `subsystem settings`, `search <keyword>`,
`strings <text>`, findings IMG-001, SET-001. Most rows below are STATIC (M3/M4/M6, master reference §6–§7, §9, §12);
string-based clusters are INFERRED and marked so.

## 1. Exposure, ISO, gain (STATIC/HIGH unless noted)

| element | address | role |
|---|---|---|
| gain-calc module | `0x106792b2` (subs `0x10679380`, `0x1067a83e`; 6-way mode table `0x107c0b30`) | computes sensor gain for live/metering and capture |
| AE engine callers | `0x104dd5a0`, `0x104dde90` | AE side |
| capture/readout setup callers | `0x105514b4`, `0x10557306` | capture side |
| sensor register command | ctor `0x104965b2` (vt `0x1077d71c`), dispatcher `0x10493972`, descriptor tables `0x1077c268` | the hardware gain write |
| override gate | `0x104f786e` → `0x1048a186`/`0x1048b8b0(obj,3)` state query (91 distinct static callers in the atlas; M20 said 140) + SYSPARAM present-check `0x104a5a76` (table `0x107805d4`) | gates `LV_FIXED_GAIN`; see video doc |
| clamps | `0x10679d52` (override, `r10<<13`), `0x10679d04` (computed gain) | mode-dependent ceiling |
| AE singleton | `0xc005c868` (accessor `0x104a59e8`), SYSPARAM store handler `0x104a7822`, reader `0x104a5e7a` | runtime, reversible parameters |
| LV gate / one-frame kick | `0x10491e9a` (+0x154 boolean) | live-view AE update |
| AE loggers | `0x1050f8b6`, `0x1050fec4` (`C:\LvGn####.txt` per-frame gain telemetry) | observation channel |
| Digital Filter (FR-resident) | strength LUT `0x1064a8be` (**EXECUTED**, M6), coefficient math `0x10651eb4`/`0x106515d6`, container ctor stub-runnable | editable operators |
| Custom Image | matrices and tone curves in the main ROM, selected through RAM records (STATIC, K-5 IIs 1.07, `K5IIS_107_CUSTOM_IMAGE_COLOUR_TABLES.md`); DA/DAC tables calibration-only | corrects M4's "DSP-resident"; 1.04 not checked |
| capture → DF linkage | sites `0x104c7560`, `0x10653450` (runtime-computed factory) | UNKNOWN (U-08) |
| capture control (candidate) | `0x1053bac2` (refs the video-ISO gate) | INFERRED/LOW (M9.2) |

## 2. Metering, AF, lens, shutter, aperture, white balance (STATIC/INFERRED)

* **Sub-CPU ownership**: switches, dials, lens contacts, flash and card/door detect are owned by the sub-CPU and arrive as
  `InformationData` (dispatcher `0x10495462`, table `0x1077bd84`, ids `0x000a00xx`; lens findings L1, grip G3) — the main
  CPU sees cached state, so AF/lens/shutter drivers on the FR side are *consumers* of CPUCOM frames (`CPUCOM ERROR`,
  `Cmd DtoC/CtoD` strings; `K5II_UNKNOWN_SUBSYSTEMS.md` §CPUCOM).
* **Strobe/P-TTL**: message/event dispatcher with per-channel A/B pre-flash data (hotshoe findings 1–3); electrical layer not
  located.
* **Shake reduction**: `ShakeReductionInformationData` receiver `0x10495dc4` (field +0x1b4) (master §9).
* **Metering/AF/WB code clusters**: string-keyword tags (`AE `, `AF `, `WB `, `ISO`, `SHUTTER`, `LENS`) attach an
  INFERRED/LOW `imaging` label to functions referencing those strings (`functions.subsystem_evidence = 'string keywords'`,
  106 functions in the build); use `python3 p3ntax_atlas.py strings "AF "` to walk them. No entry point is asserted.

## 3. Sensor configuration, live view, image processing

* LV preview frame interval 20 000 µs at `0x10553fda` (STATIC).
* Sensor fields programmed through the register-command descriptors (`0x1077c268`) — the only confirmed hardware-facing path.
* JPEG/RAW: MJPEG quant base `0x1078da20` and scaler `0x10521326` (movie); still JPEG/RAW encoders UNKNOWN on the FR side
  (likely DSP-resident, INFERRED).
* Raw capture dump `Out%04d.raw`, SD telemetry family (`sd_debug_findings`).

## 4. File writing and playback

* Storage stack EXECUTED (file manager → FS → FAT volume → FAT library → media service; `K5II_STORAGE_AND_SCRIPT.md`);
  write path (`fatlib_disk_write_cb 0x106be580`) never executed.
* Playback screens: consumer UI, UNKNOWN entry points (U-03).

## 5. Tasks and services (what the boot trace adds, EXECUTED)

The boot task creates 60 tasks and registers 220 services before it blocks. Service ids `0x11..0x93` are registered by
the hal-factory loop `0x1067d06e` (hardware abstraction objects: GPIO, timers, sensors — INFERRED from M16's "GPIO objects
with I/O regs 0x5a4.."), `0x9b..0xa6`, `0xa7..0xae`, `0xc3..0xc7`, `0xcb..0xe1` (drivers) by the module inits listed in
`K5II_SERVICE_REGISTRY.md`. Which of them are the AE / AF / shutter services is UNKNOWN — the ids are numbers, not names,
and the brief forbids guessing names from ids. The task table (`tasks`) lists each task's object vtable; matching those
vtables to imaging classes is the recommended next step (backlog #1/#3).

## 6. Hardware dependencies (boundaries)

Sensor/DSP, CPUCOM link, shutter/aperture actuators and the SD host controller are not modelled; everything above the
service interface is original code.
