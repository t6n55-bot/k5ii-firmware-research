# K5II — The CPUCOM link, the controller's power-on, and the sub-CPU boundary (M24)

Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. Offline emulation of the user's own K-5 II v1.04 image.
Question (M24 backlog #1): what does the controller task need before it issues the task "go" commands and answers key
records? Answer: **the sub-CPU**. The whole power-on sequence is driven by request/response traffic over the CPUCOM link,
and the firmware now runs that sequence in the emulator up to the first reply it cannot get.

## 1. The CPUCOM communication task (EXECUTED)

Task 10 (priority 7, body `0x10491c38`, class vtable `0x1077b868`) is the link worker:

1. It initialises the serial unit at I/O `0x80..0x8f` through the hal register object (control bytes, a data halfword,
   status) and starts the link bring-up with a **one-second timeout** on the firmware's shared timer helper
   (`sta_alm` on alarm 2, handler `0x101f4bbc`, which sets the helper's timeout byte).
2. It polls a handshake input through the GPIO reader `0x1067d1d0` with 1-tick delays until the line changes or the
   timeout byte is set.
3. It then notifies its listeners with an information id: **`0x10002` = link established, `0x10003` = link failed**
   (`0x10491f36` → listener object at `+0x134`).
4. Its main loop receives **command messages** from mailbox 6 (sent by `0x1049195c`, the firmware's "send command to the
   sub-CPU" path) and performs one exchange per message (`0x10490778`: assert handshake lines, write the frame to the
   serial unit, read the reply). On an exchange error it prints the firmware's own diagnostic to the debug console
   (strings at `0x1077b880..`) and calls the message's **reply listener** (object at message `+0x14`) with the status.

Message layout (STATIC, from the accessor helpers `0x1049f762..0x1049f7a2`): `+0` command byte, `+4` data pointer,
`+8` size, `+0xc` data-owned flag, `+0x10` 32-bit code (e.g. `0x010b0001`), `+0x14` reply listener.

## 2. What the console says (EXECUTED, firmware text)

With the debug UART modelled as always ready (`UartConsoleModel`: status `0x6c` bit 10, data register `0x64`), the
firmware's own output is captured. During the emulated power-on the CPUCOM task reports every failed exchange, e.g.

```
CPUCOM ERROR Out = Code:00000006, Cmd:1e, Size:14
CPUCOM ERROR In = Cmd:00, Size:0
CPUCOM ERROR Current Protocol = 1
```

Commands seen in one run: `1e 04 05 01 03 80` (24 reports). "Protocol 1" and the 0x14-byte command size are the first
hard facts about the sub-CPU protocol obtained by execution.

## 3. The controller's power-on (EXECUTED up to the boundary)

Task 61 (priority 9, body `0x105e58d2`, class vtable `0x1079a960`) is the controller. Its start sequence:

| step | code | waits for | result in the emulator |
|---|---|---|---|
| acquire its own semaphore | `0x105e5a22` | – | ok |
| link state | `0x105e7d42` → `0x105e7f8a`: flag `+0x24` bits 1\|2 of the sub-object at `+0x90` | listener `0x105e7c68`: id `0x10002` → bit 1, `0x10003` → bit 2 | satisfied by the **firmware's timeout path** (link failed) once alarms run |
| version/identity command | `0x105e7d72` → `0x1049eea8` sends code `0x010b0001`, waits bit 0 forever | listener `0x105e7c42` on the reply | satisfied: the CPUCOM task reports the failed exchange to the reply listener |
| three information waits | `0x105e7fd8/0x105e805c/0x105e809c`: bits 3, 4, 5 (ids `0xd0004`, `0xa0009`, `0xa0015`) | 1 s timeouts | all time out (no sub-CPU data) |
| hand-over to the worker | `0x105d2560`: sets flag 82 bit 0, waits bit 1 forever | task 54 | **blocked here** |

Task 54 (priority 14, body `0x105d240c`) is the controller's power-on worker. It ran about 340 k instructions: GPIO power
sequencing (writes to `0x5a7 0x5b0 0x5ce 0x5d0 0x5ee 0x5f0`), the **display bring-up** through the display manager
(`display_notify 0x104a9486`, mutex 65, mailbox 22 to the DMA worker, 48 modelled DMA completions during activation),
the LCD panel register initialisation (`0x10699xxx..0x1069fxxx` over the panel's serial interface), and two 24×48
script-font glyphs ("BO") at (48,48) on the OSD plane. It then issued a **synchronous sub-CPU command** (`0x1049d2b4`,
code family `0x01060000`) and waits forever (AND-wait, flag 12 bit 1) for a *successful* reply. The failed-exchange
status does not satisfy that wait: the firmware assumes the sub-CPU always answers. **This is the boundary.**

## 4. Why nothing moved before M24

* The kernel recorded alarms but never ran their handlers, so the one-second link timeout never fired and the CPUCOM task
  polled forever. Fixed: alarm/cyclic handlers run as firmware code at their virtual time (`p3ntax_rtos.Kernel.run_alarms`).
* After the boot task's `set_tim`, the virtual clock could not advance by instructions any more (it compared the raw
  instruction tick against the set time). Fixed with a time base. Polling tasks that looked like spinners were in part
  starved by this.
* The device-init task (priority 6, slot1 `0x1052a104`) uses the same shared timer helper; with no sub-CPU its immediate
  alarm stop cancelled the CPUCOM task's pending timeout. It is parked before activation (host step, RECONSTRUCTED); its
  own wait is on the status of the serial unit at I/O `0x90` (hardware).
* The CPUCOM task's error report blocked in the console putc loop (status `0x6c`); the UART model releases it.

## 5. What a virtual sub-CPU would need (next step, M25 #1)

The reply must be produced at the serial-unit level inside the exchange routine `0x10490778` (hal accessors
`0x106851f6/0x106851fe` data halfword, `0x10685260/0x106854ec` control bits, `0x1067d14e/0x1067d192` handshake lines):
a frame whose command byte echoes the request, with a size and payload the parser accepts for protocol 1. Every reply
would be a RECONSTRUCTED hypothesis; the honest success criterion is that the firmware's own parser accepts it and the
controller proceeds to its initial transition (`0x105e5bb2` → `0x105e5f1c` → mailbox 38 → `0x105e4e0c` → `0x101f41ce`).

## 6. Related code (STATIC)

Reply-listener classes of the controller: vtable `0x1079abbc` (slots 4/6/8 = `0x105e7c42`, `0x105e7c68`, `0x105e7ccc`).
Information table `0x1077bd84` (ids `0xa0001..0xa001b`, index 18 = `0xa0015` switch image). Id constants `0x10001/2/3`
are returned by `0x1056a6fc/0x1056a708/0x1056a714`. Other senders of synchronous commands: `0x105d8d58`, `0x10619494`.

## 7. M25 — the link-level protocol, established by execution against the firmware's own checks

Method: a sub-CPU model (`p3ntax_hwmodels.SubCpuModel`) was refined step by step until the firmware's own validation
accepted it; the oracle was the firmware (console error reports, the handler's status codes, the tasks' progress). Each
fact below is EXECUTED unless marked; the model's remaining assumptions are listed in §8.

| element | fact |
|---|---|
| serial unit | I/O `0x80..0x8f` (register object `0xc0404480`): control `0x80`, status `0x82`, data `0x84` (halfword), `0x8c`, `0x8e`; port enable halfword `0x544` |
| transfer | the firmware preloads the whole 16-byte frame into the data register, writes `0x8e = 0x1000`, pulses control bit 1, then raises the REQUEST line |
| REQUEST line | GPIO `0x5a7` bit 6 (output, pin object `0xc0401450`) |
| completion | status `0x82` **bit 2** = done (bit 3 = error): the unit's interrupt is **vector 13** (handler object `0xc0404488`, class `0x106850ac`); its handler reads `0x80`/`0x82` and notifies the CPUCOM hal object with kind 13 and status 8, which sets flag 20 bit 0 (bit 1 on error); the firmware then reads the 16 reply bytes back from the data register |
| ACK line | GPIO `0x5a7` bit 2 (input, pin object `0xc0401390`, edge interrupt **vector 2**, handler object `0xc0402598`): the vector-2 path (kind 2) sets task 9's flag only when it reads the line **high**; task 9 (body `0x104927e6`, priority 6) then sends the **poll command `0x01`**. The exchange routine waits for ACK low after a byte and high before the next one; a high ACK while idle is "attention" (`0x1049212a` shortens the poll interval) |
| ALIVE line | GPIO `0x5a7` bit 0 (pin object `0xc0401330`, polled through GPIO-interrupt object 0): the link bring-up waits for it **high, then low** (a power-up pulse), else "link failed" after 1 s |
| frame | 16 bytes for protocol 1 (lengths table `0x1077b674`: 1, 16, 24, 32, 48): `[cmd][data …, zero-filled][byte-sum of the first 15]`; checked by `0x104911d8/0x10491244` (error code 7 on mismatch) |
| response | the reply to a command echoes the command byte; `data[0]` is a sequence byte (0 = first/only frame); payload zeros are accepted for the power-on commands `1e 04 05 03 01` |
| messages | the sub-CPU's own messages arrive as replies to the poll (`0x01`): `[cmd][seq][13 payload bytes][sum]`, reassembled by `0x106698b0` (sequence check prints "//// Packet CMD Error! ////" when a frame's cmd differs from the message in progress); `In.Cmd 0xee` = nothing to report; cmds `0xf0..0xff` are a continuation class |
| error report | codes seen: 6 = no completion interrupt within 50 ms, 7 = reply checksum/length check failed |

With these, the firmware's link task reports **link established (`0x10002`)**, the controller's power-on commands are
exchanged without a single error report, the controller completes its init and hands over to its worker.

## 8. The sub-CPU model's assumptions (RECONSTRUCTED, each one a stated hypothesis)

| assumption | why it was needed | how it could be wrong |
|---|---|---|
| transfer completes as soon as REQUEST rises; status bit 2 set, vector 13 raised | the firmware waits 50 ms for exactly that | timing only; the bit assignment follows the handler's own tests |
| ACK (bit 2) goes high on REQUEST rising, low on REQUEST falling; idle low | the exchange routine's per-byte waits and the attention check (`0x1049212a`) | the real sub-CPU may hold ACK differently between frames |
| ALIVE (bit 0): high at reset until the bring-up samples it, then low; high again once the power-on commands have been exchanged | bring-up waits high then low; the board-test worker later waits for it high | the real pulse timing is unknown |
| the reply to a command is `[cmd][0][zeros][sum]` | accepted by the firmware's checks for `1e 04 05 03 01` | real replies carry data (version, status) the firmware stores and may use later |
| the poll (`0x01`) answers `0xee` or a queued message chunk | the handler's 0xee test and the assembler's sequence numbers | — |
| attention (vector 2) is raised only between exchanges and only when a message is queued | raising it on every request made task 9 poll in a loop | — |
| GPIO inputs: `0x5b0` bit 3 = board-test strap not asserted; `0x5ae` bits 3..7 = power/device ready | the strap read 0 sent the controller into BOARD TEST (the worker `0x105d240c`, which draws "BOARD TEST START"); the worker then polled the ready lines | the real pull-ups are not documented; the strap polarity is inferred from the test worker's name |

## 9. Result — the camera powers on to its own screen (M25, EXECUTED)

With the model, the link comes up (`0x10002`), the controller's power-on commands (`04 1e 03 05…`) are exchanged with no
error report, the controller takes its **normal** path (startup command `0x105e5bb2`), and it **opens the screen manager,
creates the screen session and starts the session task itself**; the session task runs SHOW and the display chain
renders the firmware's own power-on screen: **"PENTAX K-5 II VER:1.04"** (`m21_traces/m25_frame_poweron.png`). No host
UI step is left except the session task's "go" bit.

The next boundary: the controller then waits, holding its lock (semaphore 50), for bit 0 of its state object's flag
(`0x105e7482` on the object at `+0xa0`; the setter is the method at `0x105e7916`, reached through the controller's state
tables — caller not identified). The session task and the input task both wait for that lock, so key records are not
answered yet. The sub-CPU's own messages (cmds `0x40..0x5e`, fixed lengths: `0x40`:5, `0x41`:11, `0x42`:22, `0x43`:25,
`0x44`:19, `0x45/0x46`:26, `0x47`:8, `0x4a..0x4d`:77, `0x4e`:12, `0x4f/0x54`:166, `0x50`:26, `0x51`:39, `0x53`:3, `0x56`:4,
`0x57`:5, `0x58`:2, `0x59/0x5a`:6, `0x5b/0x5d`:8, `0x5c`:2, `0x5e`:11; handlers registered at `*(hal+0x13c)`, generic method
`0x1049f05e`) are the likely source of that state change: the real sub-CPU reports the switch and dial states at power-up.
