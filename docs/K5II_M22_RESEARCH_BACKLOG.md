# K5II — Ranked research backlog after M21

Scoring as in M20 (importance ×2, dependents, evidence, likelihood ×2, relevance ×2, divided by effort). Items are
ordered by what removes the largest remaining host reconstruction first.

| rank | item | why | first step | evidence to date |
|---|---|---|---|---|
| 1 | **DMA/LCD channel semantics → display completion** (flag 38 of the display worker, task 26) | the only thing between the strict kernel run and a firmware-rendered menu with firmware acknowledgements | from the worker's handler (`0x1051e374`, `0x10526b3c`): list the register writes that start a transfer and the driver object fields that mark a channel active; model "write to start register → completion interrupt for that channel" and verify the firmware's handler then signals flag 38 | injected handlers poll `0x40000006/0x40004006/0x40008006`, `0x4000c210..`, `0x40060010`, I/O `0x580..0x594`; forcing all-ones is not enough (`K5II_DISPLAY_TASK_INVESTIGATION.md` §6) |
| 2 | **System timer unit `0x67000000`**: execute the reset-time kernel driver (`0x100f0ca4 → 0x100f0f3c`, 36 driver functions) and derive the enable sequence that makes status bit 17 true | ends the boot-task poll honestly; unlocks the controller's own task-start commands (`0x105e4ed0`) so the host go-bit disappears | run `0x100f0f3c` under the I/O model and log the register writes; compare with the kernel's `+0x24` accessors | `K5II_HW_TIMER_INVESTIGATION.md` |
| 3 | **Controller transition engine as the task starter** (`0x105e42ea → 0x101f523e worker → 0x105e4e0c → 0x105e4ed0 → 0x101f41ce`) | replaces both host activation steps with the firmware's own commands | identify the controller task's mailbox (its queue_worker among the 26) and the message that requests the "power-on" transition; post that message instead of go bits | wrappers and callers mapped (M21) |
| 4 | **Virtual input event** at the CPUCOM switch receiver `0x104955f4` → input task `0x104b7c8c` → session | completes the input chain with firmware code only | build the InformationData frame the dispatcher expects (table `0x1077bd84`, id `0x000a00xx`) and inject it; the input task is already running under the kernel | `K5II_INPUT_TASK_INVESTIGATION.md` |
| 5 | **Consumer-menu controller by runtime evidence** | M9.x blocker | with 60 tasks running: intercept vtable calls that read key events (`0x104b73f6/0x104b734a/0x104b7480`) during a posted key record and list the calling objects/classes | static search found only 6 direct callers (controller layer); consumer screens use virtual calls |
| 6 | DEBUG_MODE EN handshake (`ctx+0x39`) under the kernel | M19 leftover; needs the display chain (#1) | run the service-script scenario on the kernel runner | M19 |
| 7 | Name the remaining vendor service calls (`−0xa2 −0xa8 −0x81 −0x50 −0x5d −0x7d …`) and the mutex extension codes | kernel completeness | read each kernel entry | partial (M21: alarm start/stop, mutex lock/unlock) |
| 8 | Priorities/attributes of the 60 tasks vs their roles (pri 6 UI controller, 7 sensor poll, 11 input, 14 display worker/session, 16 display manager …) | task map for the atlas | join `m21_tasks` with the registry objects and class vtables | partial |
| 9 | Cyclic/alarm handlers execution (23 alarms, 6 cyclics) under the virtual clock | timers drive several waiting tasks (patterns 0x7ff, 0x370) | run handlers at their periods in interrupt context | not started |
| 10 | Second code bank linkage, pool window mapping, DSP firmware, bootloader posture | unchanged from M20 (U-14, U-05, U-10, U-11) | | |

Recommended **M22**: items 1–3 — "the display completes and the firmware starts its own tasks": DMA channel model with
the firmware's own completion handlers, the timer unit's enable sequence, and the controller's transition engine as the
task starter. Success = Development-menu frame rendered under strict scheduling with every acknowledgement produced by
firmware code (task or ISR) and no host go-bit.
