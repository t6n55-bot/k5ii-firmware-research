# K5II — Ranked research backlog after M24

Scoring as before (importance ×2, dependents, evidence, likelihood ×2, relevance ×2, ÷ effort). After M24 the firmware's
power-on runs until its first synchronous sub-CPU command; everything behind the controller (go commands, session
creation, key answers) depends on sub-CPU replies.

| rank | item | why | first step | evidence to date |
|---|---|---|---|---|
| 1 | **Virtual sub-CPU replies at the serial unit** (exchange routine `0x10490778`, hal data/control accessors, handshake GPIO lines) | releases the worker's synchronous command, then the controller's initial transition, go commands, session creation, key answers | read the exchange routine's receive side (how it reads the reply frame and validates cmd/size/checksum for protocol 1); build a reply model that echoes the command with an accepted minimal payload; verify by the firmware's own console (no "CPUCOM ERROR") and the controller reaching `0x105e5bb2` | `K5II_CPUCOM_LINK_INVESTIGATION.md` §1, §5; console shows commands `1e 04 05 01 03 80`, size 0x14, protocol 1 |
| 2 | **Link-up path instead of timeout** (the GPIO handshake line polled by `0x1067d1d0` for the CPUCOM task's object) | the normal power-on is "link established" (`0x10002`), not the degraded path | identify the object's GPIO byte/mask (probe the read in `0x10682fc4`), model the line, confirm `0x10002` | §1 |
| 3 | **The "BO" glyphs and the power-on display path** (worker task 54 draws two 24×48 script-font glyphs at 48,48) | first firmware-drawn screen content outside the menus; tells what the camera shows at power-on | attribute the pixel writes (plane write log) to the drawing routine and its string | frame diff 1 566 px |
| 4 | **Consumer-menu controller by runtime evidence** | M9.x blocker | after #1, the session mode will be the firmware's; intercept key-method virtual calls | `K5II_CONSUMER_MENU_INVESTIGATION.md` |
| 5 | **Service-script path under the kernel** | retires the M19 flat model | port `ScriptRuntime` steps onto the kernel runner | M19 |
| 6 | **Device-init task on serial unit `0x90`** (status bit 7) and task 46's poll | two remaining hardware polls | identify units; model as "transfer done" like the UART | `K5II_SCHEDULER_REPORT.md` §11 |
| 7 | Cyclic handlers (6, periods 1–50 ticks) under `run_cyclics` | timer-driven tasks | enable and observe | implemented, off |
| 8 | LCD frame interrupts, vendor service names, second code bank, DSP firmware | unchanged | | |

Recommended **M25**: items 1–2 — "the sub-CPU answers": a labelled reply model so the controller completes its power-on
and issues its own go commands and session; success = no host go bit, no host session creation, the firmware's console
free of CPUCOM errors, and a key frame answered by the controller.
