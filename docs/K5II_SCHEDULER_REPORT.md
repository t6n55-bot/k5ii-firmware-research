# K5II — Scheduler and task-state report (M21)

Original firmware tasks executed under a strict multi-task kernel model. Labels **EXECUTED / STATIC / RECONSTRUCTED /
INFERRED / UNKNOWN**. Code: `p3ntax_rtos.py` (kernel + scheduler), `p3ntax_m21.py` (runner), `p3ntax_rtos_tests.py`
(24 kernel tests + 10 evidence checks); traces `m21_traces/m21_kernel.json`, `m21_summary.json`, `m21_task_pcs.json`;
atlas tables `m21_tasks`, `m21_sync`, `m21_irq`, `m21_host_steps`, `m21_transitions` (`python3 p3ntax_atlas.py m21 …`).

## 1. What was verified about the M20 boot evidence (independent re-execution)

Under the new kernel (not the M19 flat model) the firmware's own code: crt0 copied `.data` byte-identically and cleared
`.bss` (EXECUTED); the init hook ran the 40 initialisation routines (halt, 81 326 instructions); the static boot task
`0x10481cf8` (kernel config, priority 1) created **60 tasks** (`acre_tsk` through `task_create_b 0x101f57e8`, stacks in
pool 5), **96 flags, 52 semaphores, 70 mutexes, 39 mailboxes, 23 alarms, 6 cyclic handlers**, registered **220 services**,
then polled MMIO `0x67000024`. Creation instructions: `acre_*` wrappers `0x101f596a / 0x101f4efc / 0x101f56f2 / 0x101f553c /
0x101f5122 / 0x101f4b40 / 0x101f4c5c`. **No `sta_tsk` is issued before the poll** — M20's "60 tasks created" was object
creation only; nothing had ever executed a task body before M21.

Where the host takes over (every step in `m21_summary.json → host_steps`): FR I/O model; bump allocator `0x101f55ae`;
start of the static boot task (whether the kernel auto-activates it is UNKNOWN); **parking** the boot task at the poll;
`sta_tsk` for the 60 tasks (the firmware's own start calls lie beyond the poll); the **go bit** of each task's private
flag (the controller command path `0x105e4ed0 → 0x101f41ce` is STATIC only); screen-manager open/create-session (as M14);
session mode 3; start of the session task; the DOWN key record through `post_event` (input task not fed).

## 2. The kernel model

* Per task: own register file, PC, RP, CCR, PS extra, MD, stack (the firmware's packet stack, pool 5), state in
  {DORMANT, READY, RUNNING, WAITING, SUSPENDED, TERMINATED, FAULT}, wait record {kind, object, pattern, mode, timeout},
  deadline, wake value. Dispatch: highest priority first, FIFO within a priority, **re-dispatch at every service call
  that readies a higher-priority task** (µITRON rule); a 400 000-instruction time slice for tasks that never block
  (labelled RECONSTRUCTED on every preempt event). Virtual time: 1 tick per 20 000 executed instructions (RECONSTRUCTED
  clock); idle time jumps to the next deadline.
* Services (argument layouts from the wrappers, STATIC): `acre/cre_tsk, sta_tsk, ext_tsk (0x100f9356), dly_tsk, chg_pri,
  get_pri, ref_tsk, chg_ilm; acre/cre_flg, set_flg, clr_flg, twai_flg (OR/AND, timeout from the stack, pattern return,
  TA_CLR), ref_flg; acre/cre_sem, sig_sem, twai_sem, ref_sem; acre/cre_mtx, tloc_mtx (0x100fbfe4), unl_mtx (0x100fc500),
  ploc_mtx; acre/cre_mbx, snd_mbx, trcv_mbx, prcv_mbx, ref_mbx; acre_mpl, pget_mpl (first-fit, 16-byte alignment,
  validated release, coalescing, E_NOMEM/E_PAR/E_ID), rel_mpl; acre/cre_alm, sta/stp_alm (vendor −0xab/−0xac, INFERRED),
  ref_alm; acre/cre/del/ref_cyc; set/get_tim`. Unknown entries **fault** the caller in strict mode (one occurrence:
  `0x100fb138` before it was identified as the alarm start).
* **Strict synchronisation**: an unsatisfied wait suspends the task; wake-ups record the producer — firmware task + PC,
  firmware ISR + vector (+ the RECONSTRUCTED hardware event), host (with its label) or timeout. Zero compat events in
  every strict run (`compat_events = 0`). The permissive M19 behaviour survives only as `strict=False` and labels each
  acknowledgement `compat`.
* Interrupt injection (`inject_irq`): runs the firmware's IRQ runtime `0x101f46ca(vector)` on a private stack; the
  hardware event is RECONSTRUCTED, the handler is EXECUTED, any signal it raises is attributed to `firmware-isr`.

## 3. The firmware's task activation protocol (STATIC + EXECUTED)

Every created task enters through the trampoline `0x101f5944` → `Task::run 0x101f3802` (slot 1 of the vtable at
object+0x10; kernel id at +0): it calls slot 9 (init), **sets bit 0 of the task's private flag ("started"), waits for bit 1
("go")**, clears bits 1/4, calls slot 10 (prepare), **sets bit 2 ("acknowledged")**, polls bits 3|5 (stop request, TMO_POL),
and if none runs slot 12 — the long-running body — then loops. The "go" bit is set by `0x101f4160` inside
`0x101f41ce(task, cmd)` (clear 0x60, set 0x2, wait 0x4), called by the controller's transition engine `0x105e4ed0` from
a controller task. EXECUTED in M21: all 60 tasks performed the start handshake; the host supplied bit 1 (2 tasks were
still waiting for it at the first round because the others had been given it by their own module logic running in other
tasks — recorded in `go_signals`).

## 4. Task states after activation (EXECUTED, `python3 p3ntax_atlas.py m21 tasks`)

| state | tasks | notes |
|---|---|---|
| WAITING `trcv_mbx` | 26 | generic queue workers (`0x101f523e`) parked on their mailboxes — the firmware's message-driven controllers; mailbox→task map in `activation.mbx_waiters` |
| WAITING `twai_flg` | 20 | module tasks waiting for events (patterns 1, 3, 4, 6, 0x10, 0x370, 0x7ff, 0xffffffff, 0x3050001, 0x30f0003); one AND-wait (task 45, flag 22) |
| SUSPENDED (parked by the host) | 14 | tasks that never block: they poll hardware or loop on `dly_tsk(1)` (e.g. task 10: sensor/GPIO polling in `0x104904fc..`, task 44) — time-sliced until the activation budget, then parked (recorded) |
| FAULT | 0 (1 in the first run: unknown alarm entry, now identified) | |
| boot task | SUSPENDED at the hardware poll | |

49 of the 60 tasks executed instructions (25 M instructions in total during activation); the remaining 11 reached their
first wait within the start handshake.

## 5. The UI session under the kernel (EXECUTED)

The session task (created by the firmware's session init during the host-called create-session, body `0x1060c14a`,
priority 14, stack 0x1800 in pool 5) ran `Task::run`, received the go bit, ran **SHOW itself**, called the display
notify, and blocked on the **display mutex (65) held by task 58**; task 58 had posted to mailbox 22 and waits for the
acknowledgement flag 66; task 26 (the worker on mailbox 22) waits for the hardware completion flag 38. Details and the
hardware boundary: `K5II_DISPLAY_TASK_INVESTIGATION.md`. Consequently the Development menu was **not rendered** under
strict scheduling (`frame_matches_m16 = False`, zero pixel writes) — reported as such, not as a success.

## 6. Forced-status experiment (RECONSTRUCTED, separate run)

See the addendum below (`m21_summary_forced.json`).

## 7. Success criteria

* Minimum: regressions pass; ≥2 original task contexts executed independently (49); unsatisfied waits block (46 WAITING,
  0 compat); transitions recorded (dispatch/block/wake/preempt/suspend/exit with producers): **met**.
* Intermediate: display task identified and entered (tasks 58 and 26): **met**; "firmware produces a real signal and
  another task resumes because of it": **met for mailbox 22 → task 26** (firmware `snd_mbx` by task 58 woke task 26) and for
  the semaphore/mutex hand-overs recorded in `m21_sync`; **not met** for the display acknowledgement itself.
* Full (display and UI tasks cooperate to a rendered menu without M19 shortcuts): **not met** — blocked at the DMA/LCD
  completion interrupt (hardware).
* Stretch: input task identified and executed to its wait (`K5II_INPUT_TASK_INVESTIGATION.md`); consumer menu: not
  identified by runtime evidence (static search for key-reading handlers found none; the consumer screens read keys
  through virtual calls); DEBUG_MODE EN handshake: not attempted; boot beyond the poll: not forced.

## 8. Addendum — forced-status experiment

**Result of the forced-status experiment (RECONSTRUCTED, `m21_summary_forced.json`):** with every polled status register
reading all-ones, the eight handlers ran far longer (vector 20: 8 864 instructions; 22: 683; 24–29: 2 535 each) and
acknowledged/cleared registers across all three LCD-controller blocks (`0x40040006`, `0x40040806`, `0x4005000a`,
`0x40030402/0x40030ff6`, `0x400c0006`, `0x40060012`, the `0x4000c212..` DMA channel registers) — **but woke no task**:
no `set_flg` reached flag 38 or any other flag. The completion callbacks behind these handlers therefore depend on
per-channel driver bookkeeping (a transfer marked active with a completion target) that the display worker's request
path had not established in the emulator, not merely on a status bit. Conclusion: the acknowledgement chain cannot be
completed by forcing interrupt status; it needs the DMA channel semantics of the controller (register writes by the
worker → channel state → completion callback), which are UNKNOWN. The strict result stands: session blocked on the
display mutex, worker blocked on flag 38, zero synthesised acknowledgements.


## 9. M22 update — success tiers revised

With the DMA completion device model (`K5II_M22_REPORT.md`): **Full success met** — the display manager, the DMA worker
and the session task cooperate; the M19 foreign-acknowledgement shortcut is not used anywhere (0 compat events); the
Development menu renders under strict scheduling with M16-identical frames (initial and DOWN); every wake-up names its
producer (firmware task, firmware ISR with the RECONSTRUCTED hardware event, host, or timeout). Default runner path:
`python3 p3ntax_m21.py` (DMA model on); `--no-dma-model` reproduces the M21 strict-only deadlock for comparison.
Remaining host steps: boot-task start/park, `sta_tsk` + go bits, session creation/mode/start, the key record.

## 10. M23 update — the firmware boots and starts its own tasks

With the reset-path models of `K5II_HW_TIMER_INVESTIGATION.md` §5 the **boot task runs to `ext_tsk`** under the
kernel: it passes its timer poll, finishes module initialisation and issues **60 `sta_tsk`** itself (probe at the
wrapper `0x101f5844`; `boot.sta_calls` lists task object, caller and kernel id). The host no longer starts firmware
tasks; `tasks_started_by_firmware = 60`. The started tasks run `Task::run` to their "go" wait.

What the firmware did **not** do: issue "go" commands. `firmware_go_signals = 0` — the controller task's transition
engine (`0x105e4e0c`) only acts on transition messages built by the command handlers in response to events (power
switch, dial, keys) coming from the CPUCOM switch state; the boot posts none. The host still supplies go bits to the
two tasks the session path needs, and still opens the screen manager / creates the session (the firmware would do both
on a power-on transition). The injected CPUCOM frame reaches the command layer and waits on semaphore 50 for exactly
this controller state (`K5II_INPUT_TASK_INVESTIGATION.md` §5).

Scheduler notes from the run: tasks that spin without blocking for ≥3 M instructions are parked (iterated) so that the
READY tasks get the CPU; in the input phase only parked tasks that had previously blocked and have priority > 10 are
resumed, because resuming the pure spinner (task 44, priority 6) starved the input task. Both policies are host steps
and are listed in `host_steps`.

## 11. M24 update — alarms, the clock base, and why pollers starved

* **Alarm and cyclic handlers run.** `Kernel.run_alarms` (default on) runs an alarm's handler as firmware code in handler
  context when its virtual start time is reached (`run_handler`, shared with interrupt injection); wake-ups it causes carry
  producer kind `firmware-alarm`. Cyclic handlers are implemented behind `run_cyclics` (default off, so earlier results
  are unchanged). The first consumer is the CPUCOM task's one-second link timeout (`K5II_CPUCOM_LINK_INVESTIGATION.md`).
* **Clock base.** The boot task's `set_tim` sets the kernel time to a large value; the instruction-driven tick used to be
  compared against it directly and never advanced again, so from M23 on virtual time only moved on idle jumps. The clock
  now keeps `time_base` (now = base + instructions / 20 000); `set_tim` and idle jumps move the base. Tasks that poll with
  `dly_tsk(1)` therefore progress at the modelled rate instead of only when every other task is blocked.
* **Spinner parking revisited.** Two of the three parked tasks are genuine hardware polls (device-init task on serial unit
  `0x90` status; task 46 similarly); the CPUCOM task is not a spinner once its timeout can fire. The device-init task is now
  parked before activation (host step with its reason) because its alarm stop on the shared timer helper would otherwise
  cancel the CPUCOM task's pending timeout.
* **Activation is DMA-driven.** The activation runs use the same `drive()` loop as the UI phase, so the firmware's own
  display bring-up (worker task 54) is served by the M22 completion model during activation (48 completions).
