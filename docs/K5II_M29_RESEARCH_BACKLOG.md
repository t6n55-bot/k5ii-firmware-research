# K5II — Ranked research backlog after M28

Scoring as before. After M28 the firmware, with the validity markers modelled as set and one modelled display-device
event, classifies its power-on as result 1, requests mode state `0x30001` (normal shooting), completes the dispatcher ↔
display manager stop handshake on its own code and continues into the mode's sub-CPU exchange — which fails against the
link model.

| rank | item | why | first step | evidence to date |
|---|---|---|---|---|
| 1 | **Command `0x02` with a 14-byte payload** after the display handshake: `CPUCOM ERROR Out = Code:00000007, Cmd:02, Size:14 / In = Cmd:02, Size:1` repeated, task 10 retrying transition records | the shooting screen (0x12) is behind this exchange | decode the 14-byte payload builder and the reply the frame checker `0x104911d8/0x10491244` expects for this size class; extend `SubCpuModel.in_size`/reply for it | §14 |
| 2 | **The display device's first-start event** (flag 61 bit 2, waited at `0x105340ca` because the constructor sets `dev+0x406 = 1`): no literal producer in the ROM, none in 24 runs | replaces the RECONSTRUCTED `P3NTAX_DEVICE_GO` step | look for a computed-pattern producer (pattern from memory/table) reaching `w_set_flg` with `dev+0x6b0`, and for hardware-side paths (display ISR group `0x1051e2a6`, hal unit events 0x16/0x17 registered by `0x104ff480`) | §13 |
| 3 | **UI start in mode `0x30001`**: when the dispatcher proceeds, where the go command `0x101f41ce` / UI task 73 creation sits in the transition, and the screen 0x12 class (factory `0x102b1c96`, pending id `+0x3ac`) | the firmware's own screen replacing the splash | after #1, watch `0x102b01d0`/`0x102b1c96` and task 73 | §14 |
| 4 | **Real marker values and `0x105eb484`'s inputs** (settings id `0x191`, store byte `0x10496462(.., 0x30)`): which mode codes the other branches (0xe → `0x3000d`, 0xd → `0x3000b`) represent | removes the RECONSTRUCTED memory state | read the settings record layout behind `0x1048d0a0..0x1048d600` | §12 |
| 5 | Sub-CPU status reports' real content (`0x46`, `0x4a`, `0x58`) | unchanged | | M28 backlog #3 |
| 6 | Retire the M23 host key record and the activation go signals | unchanged | | |
| 7 | Consumer-menu controller by runtime evidence (M9.x); service-script path under the kernel; device-init task 44; cyclics | unchanged | | |

Recommended **M29**: items 1 and 3 — "the shooting screen": make the mode's sub-CPU exchange pass on the firmware's own
terms and follow the dispatcher to the UI task and the screen-0x12 open.
