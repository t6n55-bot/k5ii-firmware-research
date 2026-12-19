# K5II — Ranked research backlog after M29

Scoring as before. After M29 the sub-CPU exchanges pass (the error was a kernel-model artifact), the legacy host key
injections are switchable off, and the firmware's normal branch (validity markers set) is observed on its own: it
enters state `0x30001` immediately, talks to the sub-CPU (commands `0x05` table, `0x01`, `0x73`, `0x1e`), arms a 60-s
alarm and waits for a command. The UI stack is not created in that branch by anything seen so far.

| rank | item | why | first step | evidence to date |
|---|---|---|---|---|
| 1 | **Who creates the UI stack in the normal branch**: the result-0 path creates tasks 62..73 (UI task 73) at classification; the result-1 path defers it to a command on the controller's mailbox 39 that never arrives | the shooting screen | find the controller command handler (jump table `0x1079a328`, dispatcher `0x105e1074`) that calls the task-stack creation seen in `_m28p` at t 44175159; then its senders — candidates: the reply notifiers of commands `0x1e`/`0x73`/`0x05` (`0xc0424594`, `0xc04245e4`), the display manager's readiness, the 60-s alarm 22 | §15 |
| 2 | **Mode delivery to a late display manager**: the mode transition completes (t 44 M) before the display manager is a listener (t 69.6 M); it later maps state 0 | the screen-0x12 open | how the firmware re-delivers the current state (listener registry `ctrl+0xa4`, notify `0x1061cfb4`; the manager's request `vt+0x3c` → `+0x3bc` → bit 17); check whether the display bring-up is only slow in the emulation (DMA completions at scheduling points) | §15 |
| 3 | **Retire the legacy host UI steps** (screen manager open + create session, session mode 3, start session task, session go signal) from the key-free pipeline and re-run; make `P3NTAX_NO_KEYS` the M26-phase default once R12/R13/R19 have firmware-driven replacements | removes the last host-driven UI path | add `P3NTAX_NO_SESSION` next to `P3NTAX_NO_KEYS` | §15 |
| 4 | Sub-CPU replies with content: the table download `0x05`, `0x1e`'s reply (11 bytes read back at t 28 M), `0x73`, `0x03` | the controller's post-startup commands may hinge on them | decode the notifier objects' `+0x10` methods | §15 |
| 5 | The display device's first-start event (flag 61 bit 2): still RECONSTRUCTED | | | M29 backlog #2 |
| 6 | The 60-second alarm 22: handler, the six dormant tasks it creates (auto power-off?) | | | §15 |
| 7 | Sub-CPU status reports' real content (`0x46`, `0x4a`, `0x58`); retire the M23 key record; consumer-menu controller; service-script path under the kernel | unchanged | | |

Recommended **M30**: items 1–3 — "the firmware's own UI start": find the command that creates the UI stack in the normal
branch, deliver the mode to the display manager the way the firmware does, and run the pipeline without any host UI step.
