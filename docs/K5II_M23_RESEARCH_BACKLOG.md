# K5II — Ranked research backlog after M22

Scoring as before (importance ×2, dependents, evidence, likelihood ×2, relevance ×2, ÷ effort). The display chain is
closed (M22); the remaining host steps are now the boot/activation path and the input path.

| rank | item | why | first step | evidence to date |
|---|---|---|---|---|
| 1 | **Low I/O status `0x5e` bit 2** (prerequisite of the kernel timer init `0x100f2086..`, written `0x813`; `0x58` ← `0x80e`) | first hardware wait of the reset-time kernel driver; behind it the timer unit `0x67000000` enable sequence and the boot-task poll | compare with the other low-bank users (UART `0x60..`, port banks `0x90..`); try the hypothesis "bit 2 = command accepted" (status mirrors the written command) as a labelled model and see whether the driver then programs `0x67000000` and sets bit 17 of `+0x24` | `K5II_HW_TIMER_INVESTIGATION.md` §3 |
| 2 | **Controller transition message → firmware task start** | removes the host go bits and `sta_tsk` | decode the 0x34-byte record built by `0x105e42ea` (fields +0 +4 +8 +0x28 +0x2c) from its command-handler callers (`0x105e5504`, `0x105e562e`, `0x105e5bb2`, `0x105e66fa`, `0x105e6c3a`, `0x105e6d94`); post one to the controller task's mailbox (class vtable `0x1079a6d8`) and watch `0x105e4ed0 → 0x101f41ce` start a task | M22 §5 |
| 3 | **Virtual input event** at the CPUCOM switch receiver `0x104955f4` → input task `0x104b7c8c` → session (the input task already runs under the kernel) | completes the button path without the host record | build the InformationData frame (table `0x1077bd84`, id `0x000a00xx`); expect `0x104b855e` to post to the session | `K5II_INPUT_TASK_INVESTIGATION.md` |
| 4 | **Consumer-menu controller by runtime evidence** | M9.x blocker; the display chain now renders, so consumer screens can draw | intercept indexed virtual calls to the key-event methods during a posted key record with the session in another mode (`session+8`); enumerate the session's open-routine table in `SHOW` | `K5II_CONSUMER_MENU_INVESTIGATION.md` |
| 5 | **Service-script path under the kernel** (`[OPEN_DEBUG_MENU]`, `[DEBUG_MODE EN]` with its UI-task handshake `ctx+0x39`) | retires the M19 flat model for the script scenario | port `p3ntax_script.ScriptRuntime` steps onto the kernel runner | M19 |
| 6 | LCD frame interrupts (vectors 24–29, I/O `0x580..0x594`, flags 46/56) and the display manager's remaining wait (flag 92) | VSYNC-driven behaviour (live view, animations) | model the frame interrupt as periodic on the virtual clock once a block is enabled | injected handlers set flags 46/56 under forced status |
| 7 | Vendor service calls still unnamed (`−0xa2 −0xa8 −0x81 −0x50 −0x5d −0x7d …`); mutex extension codes | kernel completeness | read entries | partial |
| 8 | Cyclic/alarm handlers under the virtual clock (23 alarms, 6 cyclics) | several waiting tasks (patterns 0x7ff, 0x370) are timer-driven | run handlers at their periods in interrupt context | not started |
| 9 | Second code bank linkage, pool windows, DSP firmware, bootloader posture | unchanged | | |

Recommended **M23**: items 1–3 — "the firmware boots and starts itself": the `0x5e`/timer prerequisite, the controller's
own transition messages as the task starter, and the CPUCOM input frame. Success = Development menu rendered with no host
`sta_tsk`, no go bit, and a key event entering at the sub-CPU boundary.
