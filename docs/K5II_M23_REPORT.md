# K5II — M23: the firmware boots and starts its own tasks

PENTAX K-5 II v1.04, main image sha256 `c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c`. Offline only.
Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. 2026-10-30. Backlog items 1–3 of M22.

## 1. Result in one paragraph

With five small, labelled hardware models for the reset-time handshakes (`p3ntax_hwmodels.ResetHwModel`), the firmware's
**own reset-time kernel driver** (`0x100f0000 → 0x100f00c4 → 0x100f0ca4`, called by the reset handler before crt0) now runs
to completion and programs the system timer (`0x6700002c = 0x4001`); the kernel's own bit-17 test passes; the **boot task
passes its poll, completes module initialisation, issues `sta_tsk` for all 60 tasks it created, sets the system time and
exits with `ext_tsk`** — 3.1 M instructions of original code, no host start step left. The display chain then renders the
Development menu as in M22 (M16-identical initial and DOWN frames, 27 modelled DMA completions, 24 firmware wake-ups of the
session task by the DMA worker (26) and the display manager (58), 0 compat). Two things the firmware did **not**
do: it issued no task "go" commands (the controller's transition engine is idle without a power-on event — the host still
supplies two go bits), and the key path from a virtual CPUCOM frame reaches the firmware's command layer but stops there
for the same reason.

## 2. Item 1 — the reset-time hardware handshakes (RECONSTRUCTED models, each a stated hypothesis)

Found by letting the kernel driver run and reading each poll loop (M23 probes):

| wait (firmware PC) | register | pattern | model |
|---|---|---|---|
| `0x100f0ebc..0x100f0ed0`, `0x100f2086..0x100f20ac` | I/O command blocks `0x40+0x10·k`: `+0x0` control (`0x80d/0x80e`), `+0xe` command/status (`0x813`) | write `0x813`, poll **bit 2** of `+0xe` | bit 2 reads 1 after the write ("command accepted"); blocks `0x4e`, `0x5e`, `0x6e` used |
| `0x100f0d50` | GPIO byte `0x5a8` | bit 0 must be 1 (`0x5a3` bit 6 must be 0 — already true) | bit 0 reads 1 (a ready/presence input) |

> **Correction 2026-11-22 (K-5 IIs 1.07 hand-off §2, verified on 1.04 — the loader `0x100f0ca4..0x100f10b6` is byte-identical, SHA-256 `ec67cbaf…`).** `0x100f0ca4` is not a kernel driver init: it is the boot block's **SD raw-sector recovery loader**. `0x5a3` bit 6 = 0 AND `0x5a8` bit 0 = 1 are its two *enter-recovery* conditions; inside the branch it runs six port inits (`0x100f04de`), reads raw sector 0 through its own card driver (`0x100f0f3c` → `0x100f0fec`, timer hooks `0x100f0f18`), compares the header word `0x218` and the `a55a5aa5` marker, then reads 0xa00000 bytes, checks the five marker pairs of table `0x100f23f0` (halfword offsets 0x1f8, 0xffff0, 0x7ffff8, 0x800008, 0x9ffff8 — all present in the decoded 1.04 image), and on success copies a 0x750-byte RAM flasher `0x100f0554` to `0xc0000000` and reprograms the flash from the RAM image. Our model enters the branch on every boot and reaches the normal boot only because the raw-sector read fails (the card is served at the media-service level). The I/O blocks `0x4e/0x5e/0x6e` are the FR **reload timers** (TMRLR `0x48+0x10k`, TMCSR `0x4e+0x10k`; `0x813` = TRG|CNTE|RELD|CSL, bit 2 = underflow UF), and `0x100f0e94(n)` is a delay of n underflows — "command accepted" was a misnomer; the model's immediate bit 2 makes those delays instantaneous. See `K5II_RELATED_WORK_K5IIS_107_HANDOFF.md` and the reply `K5II_REPLY_TO_K5IIS_107.md`.
| `0x100f0304`, `0x100f03c2`, `0x100f03f0` | units `0x40070000`, `0x400e0000`: control halfwords `+0x2 +0x4 +0x30 +0x38`, status `+0xa` | write a bit, poll the same bit in `+0xa` (`0x2000`, `0x4000`, `0x8000`) | `+0xa` echoes the unit's control writes |
| `0x100f2238` (kernel `0x100f1160`), boot task `0x104a00c8` | timer unit `0x67000000`: control `+0x2c`, status `+0x24` | bit 17 of `+0x24` | bit 17 reads 1 while control bit 0 is set |
| `0x10489c10/0x10489d96` (boot task, after the timer) | hal byte register `0x5c005000` (accessor `0x106821bc`) | bit 0 | bit 0 reads 1 (device ready) |

What the driver then does (EXECUTED): `0x6700002f=1`, `+0x2c: 0x4000 → 0x4001` (enable), `+0x29/+0x28`, `+0x2e=0xd`
(prescaler), `+0x34/+0x36=0` — the timer enable sequence M22 asked for. The models answer exactly the reads listed in
`reset_init.models_answered` (e.g. 800 reads of `0x5e`, 63 of `0x5c005000`); no other register is touched.

## 3. The firmware boot, end to end (EXECUTED)

reset handler → kernel hardware init (models above) → crt0 (`.data`/`.bss`) → kernel init hook (40 routines) → boot task:
three boot-manager phases (console, modules, display, storage) → timer poll passes → LCD init delays (`dly_tsk 2`) →
**60 × `sta_tsk`** (wrapper `0x101f5844`, from the module start methods) → `set_tim` → `ext_tsk`. The started tasks run the
firmware's `Task::run` start handshake and wait for their "go" bit.

## 4. Item 2 — the controller as task starter (partly)

The firmware now **starts** every task itself. The **go** bit (`0x101f41ce` via the transition engine `0x105e4e0c`) is
still not issued by firmware in the emulated run (`firmware_go_signals = 0`): the transition messages are built by the
command handlers (`0x105e5504`, `0x105e562e`, `0x105e5bb2`, `0x105e66fa`, `0x105e6c3a`, `0x105e6d94`) in response to
**events** (power switch, mode dial, keys) that reach the command layer from the CPUCOM switch state — nothing in the
boot itself posts an initial transition. The host still supplies the two go bits the session path needs (labelled).

## 5. Item 3 — virtual input event at the CPUCOM boundary (partly)

`0x10495462(store, 18, frame)` (InformationData id `0xa0015`, store object class `0x1077d674` found in RAM, handler table
`store+0x2e8`) delivered the frame: the firmware listener `0x104b7a2a` set the input task's flag, the input task
`0x104b7c8c` woke, built the record (`0x104b7cee`, reading the 16-byte switch image plus five GPIO switch bytes through the
hal `0x1067d1d0`) and delivered it through `0x104b855e` into the **command layer** (`0x105e562e → 0x105e5a64 →
0x105ebbdc`), which signalled flag 94 bit 5 / semaphore 52 and **waited on semaphore 50** for the controller's answer —
31 006 instructions of original code from the CPUCOM boundary to the controller interface (the idle frame woke the task;
the DOWN and release frames set its flag again but it stays blocked on the semaphore, so they queue). The answer never comes because
the controller has no power-on state (item 2); `post_event` to the session was therefore not reached by the firmware
(the host-posted DOWN record still drives the menu). So the input chain is proven up to the controller interface, not to
the screen.

## 6. Host steps that remain

FR I/O model; bump allocator; DMA completion model (M22); the five reset-path models; start of the static boot task;
the two go bits; screen-manager open/create-session (the firmware would do it on a power-on transition), session mode
word, session-task start and go; the key record posted by the host (or the CPUCOM frame, which stops at the controller).

## 7. Tests and files

`p3ntax_rtos_tests.py` **41/41** (R3/R3b/R3c require the firmware-completed boot and the programmed timer; new R11 reset
models accounted for, R12 CPUCOM frame wakes the firmware input task, R13 honest semaphore-50 boundary);
`p3ntax_atlas_tests.py` **90/90** with the run imported (new W8 no host `sta_tsk`, W9 CPUCOM phase + ISR wake-ups in
`m21_sync`). Instrumentation note: the kernel caps `block`/`wake` trace events at 50 000 and the firmware boot now
produces more of them than that before the UI phase, so a first run reported 0 acknowledgements although the flag-38/66
handovers were all in the trace; the kernel now keeps an uncapped block/wake log (`sync_log`, exported in
`m21_kernel.json`) and every wake-up metric and the atlas `m21_sync` table read it.

`p3ntax_rtos_tests.py` (R3/R3b/R3c now require the firmware-completed boot and the programmed timer), `p3ntax_atlas_tests.py`
with the run imported; `p3ntax_hwmodels.py` (new), `p3ntax_m21.py` (phases 0 reset-init, boot completion detection,
firmware-start detection, CPUCOM injection phase), `m21_traces/`. Reports: this file, `K5II_HW_TIMER_INVESTIGATION.md` §5,
`K5II_INPUT_TASK_INVESTIGATION.md` §5, `K5II_SCHEDULER_REPORT.md` §10, `K5II_M24_RESEARCH_BACKLOG.md`, roadmap.

## 8. What this does not prove

The five handshake models are hypotheses that make the firmware's own code proceed; they say nothing about timing or
about what the bits mean in silicon. "Firmware boots" means: the ROM's boot task runs to its `ext_tsk` under these
models — not that the camera's power-on sequence (which needs the sub-CPU's switch state) was reproduced.
