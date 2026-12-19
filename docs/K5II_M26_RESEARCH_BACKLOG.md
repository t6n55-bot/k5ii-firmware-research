# K5II — Ranked research backlog after M25

Scoring as before. After M25 the firmware powers on to its own version screen; the controller then waits for a state
change while holding the lock that the session and input tasks need.

| rank | item | why | first step | evidence to date |
|---|---|---|---|---|
| 1 | **The sub-CPU's power-up messages** (cmds `0x40..0x5e`, lengths recovered; handlers at `*(hal+0x13c)`, method `0x1049f05e`) → which one sets the controller state (`0x105e7916`, flag bit 0 waited by `0x105e7482`) | releases the controller's lock (sem 50): key records get answered, the controller issues its own task go commands, the normal screen (not the version screen) appears | trace a delivered message from the assembler to `0x1049f4a2` and the handler; map cmd → InformationData id; deliver the switch image (`0xa0015`) and dial/power states; watch flag 95 and sem 50 | `K5II_CPUCOM_LINK_INVESTIGATION.md` §7–§9 |
| 2 | **Why the version screen** — the session was created in mode 0 and shows "VER:1.04"; find the condition (missing switch info? a MENU-held power-on?) | tells which screen the camera would show normally | compare the session's open-routine selection with the InformationData store contents | frame `m25_frame_poweron.png` |
| 3 | **Replace the host key record with a sub-CPU switch message** through the real receive path | retires the M23 dispatcher-level injection | after #1 | — |
| 4 | **Consumer-menu controller by runtime evidence** | M9.x blocker; the firmware now owns the session | intercept key-method virtual calls on the firmware's own screens | `K5II_CONSUMER_MENU_INVESTIGATION.md` |
| 5 | Service-script path under the kernel | retires the M19 flat model | port `ScriptRuntime` steps | M19 |
| 6 | Device-init task (serial unit `0x90`) and task 46's poll; cyclic handlers (`run_cyclics`) | remaining parked tasks | model as transfer-done; enable cyclics | §11 scheduler report |
| 7 | LCD frame interrupts, vendor service names, second code bank, DSP firmware | unchanged | | |

Recommended **M26**: items 1–3 — "the sub-CPU speaks": deliver the power-up messages so the controller completes, issues its
own go commands and answers keys; success = no host go bit, a key frame from the sub-CPU model changing the firmware's own
screen.
