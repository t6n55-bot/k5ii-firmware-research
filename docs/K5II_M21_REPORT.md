# K5II — M21: original firmware task execution and RTOS correctness

PENTAX K-5 II v1.04, main image sha256 `c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c`.
Offline only. Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. 2026-10-30.

## 1. Deliverables

| file | what |
|---|---|
| `interfaces-branch/tools/p3ntax_rtos.py` | multi-task kernel model: per-task contexts, priority scheduler with dispatch at service calls, strict event flags (OR/AND, timeouts from the stack, pattern return), semaphores, mutexes, mailboxes, validated memory pools, alarms/cyclics recorded, interrupt injection with producer attribution, permissive compatibility mode labelled `compat` |
| `p3ntax_m21.py` | the M21 runner: crt0 → init hook → boot task under the kernel → park at the hardware poll → start the 60 firmware tasks → go-bit handshake → UI session task → key record → interrupt experiment; `--force-irq-status` for the separately labelled experiment |
| `p3ntax_rtos_tests.py` | 24 kernel tests with hand-assembled task bodies (contexts, AND/OR, blocking, wake-up producers, timeouts, semaphore, mutex, mailbox, pools incl. invalid release/exhaustion/unknown pool, unsupported instruction fault, unknown kernel entry, invalid ids, priority starvation + parking, dly_tsk, the real firmware wrapper) + 10 evidence checks of the runner output |
| `m21_traces/` | `m21_kernel.json` (every dispatch/block/wake/preempt/suspend/exit/syscall event with producers), `m21_summary.json`, `m21_task_pcs.json`, `m21_summary_forced.json`, frames |
| atlas | tables `m21_tasks`, `m21_sync`, `m21_irq`, `m21_host_steps`, `m21_transitions`, `m21_summary`; CLI `p3ntax_atlas.py m21 …`; builder checks 28; tests 88 |
| reports | `K5II_SCHEDULER_REPORT.md`, `K5II_DISPLAY_TASK_INVESTIGATION.md`, `K5II_HW_TIMER_INVESTIGATION.md`, `K5II_INPUT_TASK_INVESTIGATION.md`, `K5II_CONSUMER_MENU_INVESTIGATION.md`, `K5II_M20_ATLAS_CORRECTIONS.md`, `K5II_M22_RESEARCH_BACKLOG.md`, `K5II_ROADMAP.md` |

## 2. Baseline (recorded before changes)

All suites passed as found (fr_emu 34, show 26, transitions 36, LCD 46, script 67, screencontrol 9, activation 12,
runtime 14, atlas 80). Known shortcuts at the start: flat `int #0x40` model answering unsatisfied waits on "foreign"
flags (21 per M19 run), no scheduler (task bodies host-invoked), bump pools without reuse, host `.data` restore (fixed
in M20), FR I/O reads 0, allocator stub `0x101f55ae`, host module order (superseded), `sta_tsk` never executed.

## 3. What the firmware proved (EXECUTED under the strict kernel)

* The boot (crt0 copy, init hook, boot task) reproduced M20 exactly under the new kernel: 60 tasks, 96 flags, 52
  semaphores, 70 mutexes, 39 mailboxes, 23 alarms, 6 cyclics, 220 services; **no task is started before the hardware poll**.
* **49 of the 60 firmware tasks executed their bodies** in their own contexts (25 M instructions): 26 generic message
  workers parked on their mailboxes, 20 module tasks waiting on event flags (one AND-wait), 14 hardware pollers
  time-sliced and parked. The firmware's **task start handshake** (`Task::run 0x101f3802`: started bit → wait go → prepare
  → acknowledge → body) ran for every task.
* **Real task-to-task synchronisation**: task 58 (display manager) → `snd_mbx` → task 26 (display worker) woke with the
  message pointer delivered; mutex and semaphore hand-overs recorded with the signalling instruction.
* The **UI session task** ran SHOW itself (open routine, screen construction) and blocked on the display mutex held by the
  display manager, which waits for the worker, which waits for the DMA/LCD completion flag 38 — the exact spot where M19
  used to acknowledge on the firmware's behalf. **Zero compat events** in every strict run.
* Display worker interrupt handlers (vectors 20, 22, 24–29) executed by injection: they poll the controller's interrupt
  status registers; with the I/O model (reads 0) they signal nothing; with all-ones (experiment) they acknowledge every
  channel and still signal nothing — the completion needs channel bookkeeping the request path did not establish.

## 4. What the emulator reconstructs (listed in `m21_summary.json → host_steps`)

FR I/O model; bump allocator; start of the static boot task; parking the boot task at the poll; `sta_tsk` for the
firmware's tasks; the go bit of each task's private flag (the controller path `0x105e4ed0 → 0x101f41ce` is STATIC only);
screen-manager open / create-session (as M14) and the session mode word; start of the session task; the DOWN key record
through `post_event`; the virtual clock (1 tick per 20 000 instructions); time-slicing of pollers; the interrupt
*events* in the experiment.

## 5. What the analysis infers / corrects

* Atlas audit (`K5II_M20_ATLAS_CORRECTIONS.md`): call-edge rows were duplicated by overrunning walks (unique call sites
  176 934, not 670 k); 263 statically mis-resolved indirect targets fixed (0 remain); CONFIRMED now requires execution or
  curated EXECUTED evidence (3 695); 2 708 of the 2 883 two-byte "functions" are genuine `ret` stubs (2 479 vtable slots);
  the video gate has 91 distinct callers, not 140.
* Kernel naming: `0x100fbfe4/0x100fc500` = mutex lock/unlock (not "ref_mtx"); `0x100fb138/0x100fbee0` = alarm start/stop
  (INFERRED); `0x100f9356` = `ext_tsk` (INFERRED, confirmed by use at the end of every task body).
* Task object layout: kernel id at +0, vtable at +0x10, private flag object at +8, body = slot 12 reached through
  `Task::run`.
* The `0x67000000` unit is the kernel's system timer (configured at reset by the kernel driver; bit 17 of +0x24 tested by
  the kernel itself) — INFERRED, enable sequence UNKNOWN.

## 6. CPU emulator audit (item 7)

The M20 instruction families were re-checked against the FR instruction encodings (Fujitsu FR family instruction manual
layout): DMOV dir8/dir9/dir10 scaling (×1/×2/×4), r13 source/destination, post-increment of r13 and the `@-r15/@r15+`
forms; memory AND/OR/EOR word/half/byte forms and their N/Z update; STILM into PS bits 16–20; ANDCCR/ORCCR on the CCR
byte; MOV PS; LD/ST PS; dedicated-register moves TBR/RP/SSP/USP; RETI. Instruction-level tests inspect intermediate state
(`fr_emu_tests.py` t_m20_isa, 34/34); the division steps keep the M16 600-case random check. Unsupported instructions
still stop the run visibly (`UNSUPPORTED` log; kernel state FAULT) — test K16. Not re-verified against silicon: flag
behaviour of `bandl/bandh` (not flag-setting in the model) and `div` edge cases with negative divisors beyond the random
set. Boot code executed with these additions produced byte-identical `.data` and the same registry/object counts as
M20, which is consistency evidence, not proof.

## 7. Success tiers

Minimum **met**; intermediate **met except the display acknowledgement itself**; full **not met** (menu rendering under
strict scheduling blocked at the DMA/LCD completion interrupt); stretch: input task executed to its wait, consumer menu
not identified at runtime, DEBUG_MODE EN not attempted, boot not forced past the poll.

## 8. Tests

fr_emu 34 · show 26 · transitions 36 · LCD 46 · script 67 · screencontrol 9 · activation 12 · runtime 14 · **rtos 34** ·
**atlas 88** (28 builder checks). The runner is deterministic (same counts across runs 3–5).

## 9. Recommended M22

`K5II_M22_RESEARCH_BACKLOG.md` #1–#3: DMA channel semantics so the firmware's own handlers complete the display chain;
the timer unit's enable sequence; the controller's transition engine as the task starter.
