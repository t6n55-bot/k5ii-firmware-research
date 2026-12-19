# K5II — Ranked research backlog after M35

| rank | item | why | first step | evidence to date |
|---|---|---|---|---|
| 1 | **Find the consumer menu among the display-manager modes**: request `[1, 0x3000x]` for each of the 34 class-3 codes (the go path the firmware executes for 0x30001) and dump block A / plane A after each; then the 33 class-2 values (type-0 transitions) | the menu is not a session mode (M35); it must be a display-manager screen | a sweep driver over `P3NTAX_UI_REQUEST_VALUE` with the mapper's class-3 path; one run per code, frames compared by index histogram | §21: mode-code table, mapper, `0x102a9efc` compare chain |
| 2 | **Block A → plane A**: why the composed status screen never reaches the displayed plane; task 45's display-device request `0x01110002` at 36.33 M and the manager's bit-7/screen-0 sequence | the status screen is the camera's normal LCD display; its hand-over completes the picture pipeline | watch the display device's request handler and the 2D copy sources after 36.25 M; model the device's "shown" acknowledgement if it is a hardware wait | §21, `_m35h` block A dump, R30b |
| 3 | **Key → exit value**: which key makes a shooting screen call `0x102b1572` with a non-zero reason (`0x102b1f84` picks a class-2 value by screen predicate) | this is the real MENU/INFO path from the shooting screen | watch `0x102b1572/0x102b1f84` with the key levels `+0x380..+0x385` across the 21 codes, in the status-screen state (after 36.25 M) rather than the guide state | §20, §21 |
| 4 | The session task's firmware go (flag 112 bit 2): who should set it (the controller's go path `0x101f41ce` for element A2?) | removes the last RECONSTRUCTED step in the session start | watch the go path for the screen manager element after the type-3 transition | §16, §21 |
| 5 | Name screens 0x1b/0xab and key 0x12; snapshot every 640×480 buffer on every 2D copy (the status screen was missed for two milestones because only plane A was snapshotted) | observation completeness | extend the M32 observer to all BUFFERS | §19–§21 |

Recommended **M36**: items 1–2 — the consumer menu by mode sweep, and the status screen on plane A.
