# K5II — Ranked research backlog after M23

Scoring as before (importance ×2, dependents, evidence, likelihood ×2, relevance ×2, ÷ effort). After M23 the firmware
boots and starts its tasks itself; the display chain is closed; a CPUCOM key frame reaches the controller interface.
The remaining host steps are concentrated in one place: **the controller has no power-on state**.

| rank | item | why | first step | evidence to date |
|---|---|---|---|---|
| 1 | **The power-on transition**: what the controller task (class `0x1079a6d8`, dispatcher `0x105e4e0c`) needs before it answers semaphore 50 and issues task "go" commands (`0x105e4ed0 → 0x101f41ce`) | removes the last host activation steps (two go bits, screen-manager open, session creation/mode) and lets the injected key frame complete to the screen | read the controller task body from its queue worker: which message kinds it consumes first; decode the 0x34-byte transition record (`0x105e42ea`, fields +0 +4 +8 +0x28 +0x2c) at its six builder call sites; find the CPUCOM switch bits the power-command handler (`0x105e5504`?) reads (main switch); post the switch image with the power bit and watch for the first transition | `K5II_M23_REPORT.md` §4–5, `K5II_SCHEDULER_REPORT.md` §10 |
| 2 | **Consumer-menu controller by runtime evidence** | M9.x blocker; display chain renders; with #1 the mode word is set by firmware | intercept indexed virtual calls to the key-event methods during a posted key record with the session in another mode (`session+8`); enumerate `SHOW`'s open-routine table | `K5II_CONSUMER_MENU_INVESTIGATION.md` |
| 3 | **Service-script path under the kernel** (`[OPEN_DEBUG_MENU]`, `[DEBUG_MODE EN]` handshake `ctx+0x39`) | retires the M19 flat model for the script scenario; the card module's insert handler `0x104b3880` can now run as a task | port `p3ntax_script.ScriptRuntime` steps onto the kernel runner, card object served by the host as in M19 | M19, M20 storage doc |
| 4 | **Reset-path model validation** — the five handshake hypotheses (`0x5e` bit 2, `0x5a8`, `0x40070000/0x400e0000` echo, timer bit 17, `0x5c005000`) | they are the foundation of the firmware boot; a wrong one would mis-order the init | compare with the other users of each register in the ROM (e.g. who else reads `0x5c005000`, who writes `0x40070000+0x2`); check that the driver's later code never reads a bit the model does not set | `K5II_HW_TIMER_INVESTIGATION.md` §5 |
| 5 | LCD frame interrupts (vectors 24–29, I/O `0x580..0x594`, flags 46/56) and the display manager's flag 92 | VSYNC-driven behaviour (live view, animations) | periodic frame interrupt on the virtual clock once a block is enabled | injected handlers set flags 46/56 under forced status |
| 6 | Cyclic/alarm handlers under the virtual clock (23 alarms, 6 cyclics) | several waiting tasks (patterns 0x7ff, 0x370) are timer-driven; the timer now runs | run handlers at their periods in interrupt context | not started |
| 7 | Vendor service calls still unnamed; mutex extension codes | kernel completeness | read entries | partial |
| 8 | Second code bank linkage, pool windows, DSP firmware, bootloader posture | unchanged | | |

Recommended **M24**: items 1–3 — "the camera powers on": the controller's power-on transition from a CPUCOM switch
image, so that the task go commands, the session creation and the key answer are all the firmware's; then the consumer
menu and the script path on that base. Success = Development menu (or a consumer screen) rendered with **no host go bit,
no host session creation**, and the key event entering at the sub-CPU boundary and reaching the screen.
