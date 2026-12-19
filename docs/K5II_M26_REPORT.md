# K5II — M26: the controller completes its power-on and issues its own go commands

PENTAX K-5 II v1.04, main image sha256 `c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c`. Offline only.
Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. 2026-11-01. Backlog items 1–3 of M25
(`K5II_M26_RESEARCH_BACKLOG.md`). Investigation notes: `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md`.

## 1. Result in one paragraph

The M25 boundary (controller waiting on flag 95 while holding its lock) was **not** a missing sub-CPU message: it was the
controller's "storage power state" object, served by task 8 through the media manager and the storage server task 5,
which was spinning in the system object's delay loop on two unmodelled bits of the system timer unit (`+0x2f` one-shot,
`+0x2c` running). With those two bits modelled, the state completes by firmware. The controller then ran further than ever:
its startup handshake needs the sub-CPU's power-up reports (the switch image, cmd `0x41` → id `0xa0015`, sets byte 1 of
the information block that `0x105e81b4` classifies; without it the firmware prints `[Scheduler] Handshake NG!!`); with the
reports supplied by the sub-CPU model the controller **requests its first transition itself**, the dispatcher task
executes the firmware's own task go command (`0x101f41ce`, `go_path_executed_by = [59]`), the display manager's resource
load completes through two more display-class transfer units under a labelled model, and the controller idles on its
command mailbox. A key record now travels from the input task through the command layer to the controller, which answers
with a transition request of its own — the M23 semaphore-50 boundary is gone. Item 3 is done: the switch image delivered
as a sub-CPU message (`0x41`) is fetched by the firmware's poll, reassembled, dispatched through the message registry and
the InformationData store, and wakes the input task. What has not happened: the screen is still the version splash; the
firmware's own "UI start-up" (its console says the UI is being used before it) is the next boundary.

## 2. What was established (EXECUTED unless marked)

| item | fact |
|---|---|
| controller wait (M25) | storage power-state object `ctrl+0xa0` (class `0x1079ab2c`, flag 95, states 1–4), worker task 8 (`0x1055e1d8`), notifications `0x70001..6` → listener `0x105e7368` → setters `0x105e78cc..0x105e798e` (PC-relative calls; STATIC) |
| task 8's work | media manager `0xc04240f0` (`0x1079437c`) → storage server task 5 (queue worker, mailbox 3, command table `0x10794510`) → slot reset = the system object's device reset sequence `0x104a260e/0x104a25b6` |
| the spin | `0x104a2292`: one-shot bit 0 of timer-unit byte `+0x2f` polled until clear (`0x104a3b9a/0x104a3bc0`); `0x104a2352`: bit 1 of `+0x2c` polled until set — modelled (RECONSTRUCTED, gated on the accessor code) |
| message registry | `*(hal+0x13c)` = 256 entries by command byte; 73 registered: `0x40..0x5e` (except `0x45/0x50`) → the InformationData store (`0x1077d674`; `cmd→index` table `0x1077bd52`, `index→id` table `0x1077bd84`); `0x41` → index 18 = `0xa0015` switch image; `0x4a` → index 9 = `0xa0009`; other classes for `0x02/0x1f/0x7x`, `0x45/0x50`, `0x6x/0x9x`, `0x7x` (lens, ids `0x0104xxxx`), `0x8x/0x9x` |
| startup handshake | controller init waits ids `0xd0004`, `0xa0009`, `0xa0015` (1 s each); `0x105e81b4` classifies from `ctrl+0x38`: byte 0 (set by `0x105e7fcc`), byte 1 (set by the switch-info listener `0x105e7ccc`); 0 → result 3 → `[Scheduler] Handshake NG!!` (`0x1079aab0`) |
| sub-CPU power-up reports (RECONSTRUCTED) | after the main CPU's first command (`0x04`) the model queues `0x4a` (77 zero bytes) and `0x41` (11 × `0xff`); the firmware dispatches them at 3.14/3.15 M instructions; handshake passes |
| emulator | `subc` (opcode `0xad`) added to `fr_emu.py` (first met at `0x105eb4c0` in the controller's startup path) |
| transition engine | `0x105e5e48(ctrl, record)` → mailbox 38 → task 59 (`0x105e4e0c` → consumer `0x105e4f30`) → task 60 (flag 93: command bit 1, ack bit 29) → mutex 25 (display manager) → go command `0x101f41ce(task 73, 0x40000)` by task 59 |
| display manager's load | mailbox 1 → task 2 → mailboxes 11/19/22 → tasks 15/23/26 → transfer units `0x40090000` (ctrl `+0x02` start `0x4000`, enable `+0x04`, status `+0x06`), `0x400f0000` (`+0x02`/`+0x0a`/`+0x0c`), `0x40040000/0x40040800`, `0x40060000` (M22) — driver `0x1051e0c4`, vectors 18..29 → ISR `0x1051e2a6` → group status I/O `0x580..0x594` → dispatcher `0x1052010c` → per-unit handlers (table in `DisplayUnitModel.UNITS`, STATIC) |
| real receive path for keys | `post(0x41, image)` → attention → task 9 poll → `0x106698b0` → `0x1049f4a2` → `0x1049f05e` → `0x104950e2` → `0x104955f4` → `0x10495462(store, 18, 0)` → input task wakes (3/3 events) |
| console | `UI起動前にUIを使用しています。` ("the UI is used before UI start-up", `0x10794f14`) printed by the UI-owner manager `0x10598210` during the version-screen session; `現在のUIオーナー以外のユーザーがUIを使用しています。` (`0x10794f34`) in earlier runs |
| tasks created by the controller | 62 (priority 22, a non-blocking pump → kernel idle class), 63, 64, 65; by the screen manager 66..73 |

## 3. Host steps that remain (all labelled in `host_steps`)

FR I/O model; allocator; reset-path models (+ timer one-shot/running bits); DMA model `0x40060000` (M22) and the
display-class units model; sub-CPU link model with power-up reports; console model; init hook; boot task start; parked
device-init task 44; idle-class scheduling (priority-22 pollers); the activation go signals (2 tasks whose modules had
not issued them before the budget); the session task's go bit; the M23 host-posted key record and dispatcher-level
frames (kept for comparison; the real path is step 2 of the M26 phase).

## 4. What this does not prove

The models are hypotheses that make the firmware's own code proceed: the timer bits' timing, which of the six group
status words carries each display unit, the contents of the sub-CPU's reports (zeros / all-ones) and the trigger of those
reports are RECONSTRUCTED. The version screen is still shown: the firmware's "UI start-up" (whatever transition ends
the splash — M27 #1) has not been reached, so "the controller answers keys" means the command path and a transition
request, not a visible screen change.

## 5. Tests and files

`p3ntax_rtos_tests.py` **49/49** (R13/R15 scenario-aware; new R17 storage state by firmware, R18 power-up reports + handshake,
R19 real-path switch messages, R20 display units), `p3ntax_atlas_tests.py` **91/91** (new W10) with the run imported. The standard
run now takes 588 s (idle-class scheduling), 26 labelled host steps, 190 230 distinct firmware PCs executed; the sub-CPU model
answered 44 exchanges; display-class units: `0x400f0000` 10 transfers, `0x40090000` 1, `0x40040000` 4 (1 interrupt), `0x40040800` 2 (1). Code: `p3ntax_hwmodels.py`
(`ResetHwModel` timer bits, `SubCpuModel.POWERUP_MESSAGES`, `DisplayUnitModel/DisplayUnitsModel`), `p3ntax_rtos.py`
(`idle_class_pri`), `fr_emu.py` (`subc`), `p3ntax_m21.py` (pre-hook/experiment hooks, display units in `drive`, M26 phase
standard), `p3ntax_m26.py` (the phase: watch points, objects, step 2, diagnostics), `build_p3ntax_atlas.py` (imports
`controller/subcpu/imgdma/m26`). Reports: this file, `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md`,
`K5II_M27_RESEARCH_BACKLOG.md`, roadmap.
