# K5II — M22: the display chain completes with the firmware's own acknowledgements

PENTAX K-5 II v1.04, main image sha256 `c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c`. Offline only.
Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. 2026-10-30.

## 1. Result in one paragraph

Under the strict multi-task kernel of M21, with **one** added device model — the display DMA unit's completion interrupt
— the original firmware now renders the Development menu entirely through its own task interaction: the screen-session
task runs SHOW, each of its display requests is carried by the display-manager task (58) to the DMA worker task (26)
over mailbox 22, the worker programs the DMA channel, the modelled completion raises vector 22, **the firmware's own
interrupt handler** signals the worker (flag 38), the worker **acknowledges the manager (flag 66)**, the manager releases
the display mutex, and the session continues. The **19 acknowledgements that M19 synthesised are produced by firmware
code** (20 firmware wake-ups of the session task, zero compat events), and the rendered frame is **byte-identical to the
M16 frame** (sha256 `050d05ba…`, 235 008 pixel writes from the renderer's PCs); after a DOWN key record it is identical to
M16's DOWN frame (`64ce00ff…`). This is the M21 "full success" tier, reached in M22 with the hardware boundary moved from
"acknowledgement" to "DMA completion event".

## 2. The device model (RECONSTRUCTED; hypothesis stated)

`DmaIrqModel` in `p3ntax_m21.py`, unit `0x40060000`:

| fact | class |
|---|---|
| `+0x10` = interrupt **enable** mask (channel bits 0x37), written by `0x1068eee8`, read by `0x1068eef6` | STATIC |
| `+0x12` = interrupt **status**, read by `0x1068ef06`, cleared by writing the bits back (`0x1068ef16`) | STATIC |
| ISR for vector 22 (`0x1051f594`, registered by the driver at `0x1051e144`): `pending = status & enable`; if non-zero → `0x10520208(obj, 0x80000003, pending)` → … → `set_flg(flag 38, 0x03050001)` | STATIC + EXECUTED (injected) |
| the worker programs the channel through `+0x100..+0x11c` (17 register writes, PCs `0x1069640e..0x1069667e`) and enables the interrupt (`0x1068eef4`) before waiting on flag 38 | EXECUTED |
| **hypothesis**: a programmed transfer completes once the programming task yields; completion asserts the enabled bits in status and raises vector 22 | INFERRED (the controller has no public datasheet) |

Everything the model does is visible in the trace as `irq` events with `hardware_event: RECONSTRUCTED: DMA model …`; every
wake-up it causes is attributed to `firmware-isr` (the handler) or to the firmware task that signalled next.
27 completions were needed for the initial frame; the DOWN redraw needed none (the worker's own loop handled it).

What was ruled out before adopting it: injecting the vectors with the plain I/O model (reads 0) signals nothing;
forcing *all* status registers to all-ones signals the wrong objects (flags 46/56) and never flag 38 — so the specific
enable/status pairing above is the minimal model that lets the firmware's own handler do the work.

## 3. Evidence chain (EXECUTED, `m21_traces/m21_kernel.json`, `python3 p3ntax_atlas.py m21 sync`)

```
session task 62 ── SHOW ── display notify ── tloc_mtx(65)  [held by 58] ──┐
task 58 (display manager, pri 16): snd_mbx(22) ─────────────────────────┼──► task 26 (DMA worker, pri 14) wakes
task 26: programs 0x40060100.., enables 0x40060010, waits flag 38       │
   [model] completion → vector 22 → firmware ISR 0x1051f594 → set_flg(38) ── task 26 wakes
task 26: completes, sig_sem(36), set_flg(66, 1) ──────────────────────────► task 58 wakes (producer: task 26, pc 0x101f4e22)
task 58: unl_mtx(65) ──────────────────────────────────────────────────────► session task wakes (producer: task 58)
session: posts 19 more draw requests (0x104b2870) → each answered by task 26 via flag 66 → frame complete, +0xa9 = 1
host posts DOWN record → session DISPATCH (phase 2) → handler 0x1061152a → selection 3 → redraw → M16 DOWN frame
```

## 4. Host steps that remain (all listed in `host_steps`)

FR I/O model; bump allocator; DMA completion model; start of the static boot task; parking the boot task at the timer
poll; `sta_tsk` + go bit for the 60 tasks (the firmware's controller path is static only); screen-manager open/create
session (as M14) and the session mode word; start of the session task; the DOWN key record through `post_event`.

## 5. The two other M22 items

* **Timer unit `0x67000000` (backlog #2)** — the reset-time kernel driver path `0x100f0f3c` was executed: before touching the
  unit it waits in `0x100f2086..0x100f20ac` for **bit 2 of the I/O halfword at `0x5e`** to become set after writing
  `0x813` to `0x5e` and `0x80e` to `0x58` (142 847 polls in the probe); the unit's own registers are never reached. So the
  boot blocker has a prerequisite in the low I/O bank (`0x58/0x5e`, a clock/peripheral-ready status, INFERRED) — a second
  UNKNOWN register rather than a solution. Boundary kept; documented in `K5II_HW_TIMER_INVESTIGATION.md` §3.
* **Controller transition engine as task starter (backlog #3)** — STATIC map completed: transitions are built by
  `0x105e42ea` (0x34-byte record) from `0x105e5f1c`, posted with the mailbox helper `0x101f5202` by `0x105e5e48`, received by
  the controller task (object class vtable `0x1079a6d8`: slot 1 `queue_worker`, slot 2 `transition_dispatcher 0x105e4e0c`),
  consumed by `0x105e4f30`/`0x105e5072` → `0x105e4ea0/0x105e4eb8` → `0x105e4ed0(controller, entry+8, cmd)` → `0x101f41ce`
  (go bit + wait ack). The builders are called from command handlers `0x105e5504, 0x105e562e, 0x105e5bb2, 0x105e66fa,
  0x105e6c3a, 0x105e6d94` (the `$0,9` script / power commands of master §3). Posting a transition message instead of host
  go bits was not attempted (message field semantics not yet decoded) — M23 #2.

## 6. Tests

`p3ntax_rtos_tests.py` **36/36** (R8/R9/R9b/R9c now require firmware-produced acknowledgements, M16-identical initial and
DOWN frames, renderer PCs, and the DMA model as the only hardware model); `p3ntax_atlas_tests.py` **88/88** with the M22
run imported (`m21_*` tables); earlier suites unchanged (fr_emu 34, show 26, transitions 36, LCD 46, script 67,
screencontrol 9, activation 12, runtime 14).

## 7. Files

`p3ntax_m21.py` (DMA model + `drive()`; `--no-dma-model` reproduces the M21 strict-only result; `--force-irq-status` the
M21 experiment), `p3ntax_rtos_tests.py`, `m21_traces/m21_kernel.json / m21_summary.json / m21_frame_initial.raw|png /
m21_frame_down.raw|png`, `K5II_DISPLAY_TASK_INVESTIGATION.md` (§7 added), `K5II_SCHEDULER_REPORT.md` (§9 added),
`K5II_HW_TIMER_INVESTIGATION.md` (§3 updated), `K5II_M23_RESEARCH_BACKLOG.md`, `K5II_ROADMAP.md`.

## 8. What this does and does not prove

It proves that the firmware's display pipeline is complete and self-consistent in the emulator from SHOW to pixels once
the DMA unit reports completion: all synchronisation is the firmware's. It does not prove the DMA unit's timing or that
the completion bits are exactly as modelled (the hypothesis is the minimal one consistent with the driver code). It says
nothing about the physical LCD.
