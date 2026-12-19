# K5II — M25: the camera powers on to its own screen

PENTAX K-5 II v1.04, main image sha256 `c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c`. Offline only.
Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. 2026-10-30. Backlog items 1–2 of M24.

## 1. Result in one paragraph

A labelled sub-CPU model at the serial unit (`p3ntax_hwmodels.SubCpuModel`) was refined against the firmware's own
checks until every exchange was accepted. The link now comes up, the controller's power-on command sequence runs without
a single error report, and — once a board-test strap input is modelled as not asserted — the controller takes its normal
path: it **opens the screen manager, creates the screen session, starts the session task**, and the firmware renders its
own power-on screen, **"PENTAX K-5 II VER:1.04"**, through the display chain. Everything from the sub-CPU link to the pixels
is firmware code; the host supplies the device models and one "go" bit. The controller then stops, holding its lock,
waiting for a state change that the sub-CPU's own messages would bring. Protocol facts, model assumptions and the
boundary are in `K5II_CPUCOM_LINK_INVESTIGATION.md` §7–§9.

## 2. What was established (EXECUTED against the firmware's checks)

* **Transport.** 16-byte frames preloaded into the serial unit at `0x80`; REQUEST on GPIO `0x5a7` bit 6; completion =
  status `0x82` bit 2 + interrupt vector 13 (handler object `0xc0404488`), which sets the link task's flag 20 bit 0; the
  16 reply bytes are read back; byte-sum checksum (error 7 on mismatch); 50 ms completion timeout (error 6).
* **Handshake lines.** ACK = GPIO `0x5a7` bit 2 with edge interrupt vector 2 (attention → task 9 polls with command
  `0x01`); ALIVE = `0x5a7` bit 0 (power-up pulse, then high again when the sub-CPU is ready).
* **Replies.** A command is answered by echoing its byte with a zero payload; the poll is answered by `0xee` (nothing)
  or a message chunk `[cmd][seq][13 bytes][sum]`, reassembled by `0x106698b0`; message commands `0x40..0x5e` with fixed
  lengths (table recovered by running the firmware's own length routine).
* **Mode selection.** GPIO `0x5b0` bit 3 is a board-test strap: reading 0 sends the controller into the BOARD TEST worker
  (`0x105d240c`, "BOARD TEST START" on screen, power-rail and ready-line checks); reading 1 selects the normal power-on.
* **Power-on.** Controller `0x105e58d2` → startup command `0x105e5bb2` → screen manager open (`0x1060c428`) and session
  creation (`0x1060c45a`) by the controller task → session task → SHOW → display manager → DMA worker → frame.

## 3. Host steps that remain

Device models (reset path, DMA completion, UART console, sub-CPU link, ready inputs); the static boot task start; the
device-init task parked; two task "go" bits plus the session task's "go" bit (the controller's go commands come after
the state change it is waiting for); the DOWN key record is still host-posted and now lands on the firmware's own screen.

## 4. The boundary, stated precisely

The controller waits on bit 0 of its state object's flag (`0x105e7482`, object at controller `+0xa0`) while holding
semaphore 50, which the session task and the input task also wait for. The setter (`0x105e7916`) is reached through the
controller's state tables; its trigger is most likely one of the sub-CPU's power-up messages. Delivering those messages
with the right contents (switch image, dial positions) is M26 #1 (`K5II_M26_RESEARCH_BACKLOG.md`).

## 5. Evidence artefacts

`m21_traces/m25_frame_poweron.png|raw` (reference copy `lcd_poweron_version.raw`), `m21_traces/m24_console.txt` (empty
= no error report), `m21_summary.json` keys `subcpu`, `controller` (`startup_command_executed_by`, `board_test_handover_by`,
`screen_manager_open_by`, `create_session_by`, `controller_wait`, `controller_lock_waiters`), `ui.session_by_firmware`,
`ui.frame_poweron`.

## 6. Tests and files

`p3ntax_rtos_tests.py`: R9 is scenario-aware (power-on frame vs. the recorded reference when the firmware owns the
session; Dev menu vs. M16 otherwise), R14/R15/R15b check the clean link, the normal controller path and the firmware's own
session; `p3ntax_atlas_tests.py` unchanged in intent. Code: `p3ntax_hwmodels.py` (`SubCpuModel`, `READY_BITS` for
`0x5ae`/`0x5b0`), `p3ntax_m21.py` (link model in the drive loop, controller/session evidence, power-on frame). Docs: this
file, `K5II_CPUCOM_LINK_INVESTIGATION.md` §7–§9, `K5II_M26_RESEARCH_BACKLOG.md`, roadmap.

## 7. What this does not prove

The sub-CPU's real replies carry data the model leaves zero; the real pulse timings are unknown; the board-test strap
polarity is inferred from the worker's behaviour. "Powers on" means: the ROM's controller reaches its own version
screen under these models, not that the physical sequence is reproduced.
