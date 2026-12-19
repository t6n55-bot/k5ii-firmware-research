# K5II — M27: why the version screen, and the firmware's normal power-on branch

PENTAX K-5 II v1.04, main image sha256 `c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c`. Offline only.
Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. 2026-11-01. Items 1–2 of `K5II_M27_RESEARCH_BACKLOG.md`.
Investigation notes: `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §9–§11.

## 1. Result in one paragraph

The version screen was not a splash chosen at random: the controller's startup classification (`0x105e81b4`) took the
firmware's **"key held at power-on" branch** (result 2), because key code 0x2d — bit 1 of byte 11 of the 17-byte switch
image — read as *held*.  That byte is not sub-CPU data: the input task derives bytes 11..13 from three main-CPU GPIO pins
(GPIO `0x5a3` bits 5/7/6, pin ids 0x29/0x2b/0x2a, read through the hal pin reader `0x1067d1d0`), and the five pad keys
from GPIO `0x5a0` bits 0..4; a low pin clears the image bit and a clear bit means *pressed*.  The plain I/O model read 0
for all of them, so every M26 run powered on "with a lever held" and the firmware displayed its version screen — the
same mechanism as the MENU-at-power-on firmware-version trick.  With the switch inputs modelled idle (two small
`ResetHwModel` entries; `0x5a3` bit 6 must stay low because the reset-time kernel driver and the CPUCOM bring-up need it
low), the firmware takes **result 0**, its console is silent (no `Handshake NG`, no "UI used before start-up"), and the
controller's first transition is the mode state `0x3000a`.  That mode is the one `0x105eb54a` selects when three validity
markers in the status object (`0xa55a5aa5` words) are not set — a cold start with cleared backup memory, which the emulator
reproduces — and in it the UI task is not started: the dispatcher's event to the display manager is re-posted by the
display manager every 10 ticks and never acknowledged.  So item 2 is answered, and item 1 ("UI start-up") now has a
precise next step: the validity markers and the mode they gate (M28 #1).

## 2. What was established (EXECUTED unless marked)

| item | fact |
|---|---|
| classification | `0x105e81b4`: cause (`0x105e8a6e`, from info `+0x4c/+0x50`), then key 0x2d level (`0x105eafac`) → result 2 = version-display branch; else `0x105e8cce` → result 1 (`0x105e8bb4`) or result 0 (`0x105e8c58`) |
| switch image | 17 bytes; key table `0x104b7280` (`0x1077bf18` for codes < 0x2c, `0x10781084` above); byte index + mask; active-low except codes 0x2a/0x2b (8-bit values at bytes 9/10) |
| image sources | bytes 0..10 = sub-CPU message `0x41` (store index 18); byte 0 bit 6 + byte 3 bits 0..3 = GPIO `0x5a0` bits 0..4 (pin objects `0xc04009a0..`, ids 0x11..0x15); byte 11 bits 0..2 = GPIO `0x5a3` bits 5/7/6 (input object `+0x80/+0x84/+0x88`, helpers `0x104b8770/96/a8`); bytes 12..13 = dial conversions (`0x104b8488`, `0x104b7b04`) |
| pin object | `+0x10` port address, `+0x1c` mask (ctor `0x1067d00c` from a run-time descriptor); hal reader `0x1067d1d0` returns the level |
| models (RECONSTRUCTED) | `READY_BITS[0x5a0] = 0x1f`, `PIN_BITS[0x5a3] = 0xa0` (gated on the pin reader; bit 6 left low) |
| effect | result 0; console empty; first transition `[1, 0x3000a]`; the dispatcher's `0x2000` event to the display manager (flag 91) re-posted by it every 10 ticks (`0x102afd5c` + `dly_tsk(10)`), ack on flag 89 never given; UI task 73 not started; controller waits flag 96 |
| mode `0x3000a` | code 0xb from `0x105eb54a`: status object words `+8/+0xc/+0x10` vs `0xa55a5aa5` (validity markers, STATIC) |
| power-on cause | message `0x58` (2 bytes, fields table `0x1077cde4`: byte 1 = cause 0..11 → table `0x1079adf8` → mode codes) → store index 17 (`0xa0014`) → power manager `0x105d18d8` → `0xd0004` → info `+0x4c/+0x50/+0x54`; probes: causes 2/4 like 0, cause 1 → controller loops on CPUCOM command `0x02` |
| store indexes | index 8 (`0xa0009`) = message `0x46` (91 bytes), index 9 (`0xa000a`) = `0x4a` (77); the power-up report list now carries `0x46` |
| sub-CPU replies | the firmware reads back the length of its own size class (hal `+0x90` → table `0x1077b674`); command `0x02` expects a 1-byte acknowledgement (`0x00`): `SubCpuModel.in_size`, hal captured at the exchange routine's entry |
| diagnostics | `UI起動前にUIを使用しています` / `現在のUIオーナー以外…` (UI-owner manager `0x10598210`) appear only in the key-held branch |

## 3. Host steps and models that changed

`ResetHwModel`: two switch-input entries (above).  `SubCpuModel`: reply length from the firmware's size class; power-up
reports `0x46`, `0x4a`, `0x41`; experiment hooks `P3NTAX_POWERON_CAUSE` (adds a `0x58` report) and `P3NTAX_TAG`.
`p3ntax_m26.py`: watch points for the classification, the listener's source bytes, the copier `0x104b74ee`, the store fetch,
the input object's pin objects (found by vtable `0x1078121c`; its address moves with allocation).

## 4. What this does not prove

The levers' idle levels, the report contents and the meaning of the validity markers are hypotheses that make the
firmware's own code take its normal branch; which physical switches keys 0x2c..0x2e are is UNKNOWN.  "Normal branch"
means: result 0 of the firmware's classification, not that the camera's shooting UI was reached.

## 5. Tests and files

`p3ntax_rtos_tests.py` **50/50** (R13/R15 adapted to the normal branch; new R15c: key 0x2d's image bit reads released and
the console has no UI-owner diagnostics; R19 now keyed on the delivered `0x41` messages), `p3ntax_atlas_tests.py` **91/91**
(W10 keyed on the dispatcher).  Final standard run: 1328 s, 26 labelled host steps, 191340 distinct firmware PCs,
35 sub-CPU exchanges.  Code: `p3ntax_hwmodels.py` (`READY_BITS[0x5a0]`, `PIN_BITS`, `SubCpuModel.in_size`, power-up
reports, cause hook), `p3ntax_m26.py` (watch points and dumps), tests.  Reports: this file,
`K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §9–§11, `K5II_M28_RESEARCH_BACKLOG.md`, roadmap; memory notes updated.
