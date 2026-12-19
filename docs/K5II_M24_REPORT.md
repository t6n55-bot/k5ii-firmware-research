# K5II — M24: the firmware powers on until it needs the sub-CPU

PENTAX K-5 II v1.04, main image sha256 `c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c`. Offline only.
Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. 2026-10-30. Backlog item 1 of M23 ("the power-on transition").

## 1. Result in one paragraph

The controller task was never waiting for a key or a mode: it was waiting for the **sub-CPU**. With two kernel corrections
(alarm handlers run at their virtual time; the virtual clock keeps a base after the firmware's `set_tim`) and one new
labelled device model (the debug console UART, which also captures the firmware's own diagnostics), the CPUCOM link task's
one-second timeout fires, it reports "link failed" to the controller's listener, and the controller runs its power-on
init: it sends its identity command, waits out three information timeouts, and hands over to its power-on worker, which
sequences the power GPIO lines, brings the display up through the firmware's display chain (served by the M22 DMA model),
initialises the LCD panel registers and draws two status glyphs — then issues a synchronous sub-CPU command and waits
for a successful reply that cannot come. The firmware's console prints 24 "CPUCOM ERROR" reports naming the commands
(`1e 04 05 01 03 80`, size 0x14, protocol 1). The Development menu still renders through the session path and is
identical to M16 except for the firmware's own 48×48 glyph block at (48,48). Full chain in
`K5II_CPUCOM_LINK_INVESTIGATION.md`.

## 2. What is now firmware-driven (EXECUTED)

* Alarm expiry → the CPUCOM task's own timeout handler (65 instructions) → link-failed notification `0x10003`.
* The controller's start: link listener, identity command `0x010b0001` through the firmware's send path and mailbox 6,
  the CPUCOM task's exchange attempt, its error report, its call to the reply listener, the controller's three timed
  information waits, the hand-over to the worker.
* The worker's power sequencing, display bring-up (display manager → DMA worker → ISR → acks, 48 completions), panel init.

## 3. What is still host (RECONSTRUCTED) and why

| step | reason |
|---|---|
| reset-path models, DMA completion model, bump allocator, FR I/O model | as M22/M23 |
| debug console UART model | status `0x6c` bit 10 always ready; text captured from data `0x64` |
| park the device-init task (priority 6) before activation | its wait is on the serial unit at I/O `0x90` (hardware); its alarm stop on the shared timer helper would cancel the CPUCOM link timeout, which only happens because no sub-CPU answers |
| go bits for two tasks, screen session creation, mode 3, session task start | the controller does not reach its initial transition: it blocks behind its worker's synchronous sub-CPU command |
| host key record / CPUCOM switch frames | the key path still ends at semaphore 50 (controller interface) |

## 4. The boundary, stated precisely

The worker's synchronous command (`0x1049d2b4`, code family `0x01060000`) waits forever for a successful reply; the
failed-exchange status does not release it. The firmware assumes a sub-CPU that always answers. A virtual sub-CPU
reply model at the serial-unit level is the next step (`K5II_M25_RESEARCH_BACKLOG.md` #1); the controller's initial
transition, the firmware's own go commands and session creation lie behind it.

## 5. Evidence artefacts

`m21_traces/m24_console.txt` (the firmware's console output), `m21_traces/m21_summary.json` keys `controller`,
`console`, `ui.frame_diff_vs_m16`; `m21_frame_initial.png` (menu plus the firmware's "BO" glyphs).

## 6. Tests and files

`p3ntax_rtos_tests.py` adds R14 (alarms fired; CPUCOM timeout reported), R15 (controller and worker progress with the
honest forever-wait), R16 (console capture; display chain served the power-on path), and relaxes R9 to "M16-identical
apart from the firmware's 24×48 glyph row at (48,48)"; `p3ntax_atlas_tests.py` unchanged in intent. Code:
`p3ntax_rtos.py` (alarm/cyclic handlers via `run_handler`, time base, `set_tim` event), `p3ntax_hwmodels.py`
(`UartConsoleModel`), `p3ntax_m21.py` (alarms, console, device-init parking, DMA-driven activation, `controller`
summary, firmware-chosen session mode, frame diff). Docs: this file, `K5II_CPUCOM_LINK_INVESTIGATION.md`,
`K5II_SCHEDULER_REPORT.md` §11, `K5II_M25_RESEARCH_BACKLOG.md`, roadmap.

## 7. What this does not prove

Nothing about the sub-CPU protocol beyond what the firmware prints (command bytes, size, protocol number). The "link
failed" path is the firmware's degraded path, not the camera's normal power-on. Alarm timing is the RECONSTRUCTED
instruction-driven clock.
