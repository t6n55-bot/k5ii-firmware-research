# K5II — The controller's power-on completion (M26 investigation)

Question (M25 boundary): after the firmware rendered its own "PENTAX K-5 II VER:1.04" screen, the controller task (61,
body `0x105e58d2`) waited on bit 0 of flag 95 while holding its lock; the session and input tasks waited for that lock.
What is the controller waiting for, and what does it do once it is satisfied?  Labels **EXECUTED / STATIC /
RECONSTRUCTED / INFERRED / UNKNOWN**.  Offline only; every host step is recorded in the run summary.

## 1. The wait: a four-state "storage power" object served by task 8 (STATIC + EXECUTED)

| element | fact | evidence |
|---|---|---|
| the object | `controller+0xa0` → `0xc0458a30`, class vtable `0x1079ab2c` (listener interface `0x1079ab5c` at +4), flag 95 at +8, task-8 object at +0x1c, listener list at +0x24, state word at +0x28 | run-time dump (M26 probe) |
| request | `0x105e7400(obj, state 1..4)`: clears the state's completion bit and sets a request bit on task 8's flag 19 (`0x1055e0f8`, pattern table `0x1078fdcc`: states 1..3 → bits 2, 3, 4; state 4 → bit 5 through `0x1055e156`) | STATIC |
| wait | `0x105e7482(obj, state)`: `wai_flg(flag 95, bit 1<<(state-1), forever)` — the controller's startup command `0x105e5bb2` waits state 1 at `0x105e5cc4` | STATIC, EXECUTED |
| worker | task 8 (body `0x1055e1d8`, priority 20) loops on flag 19 (`0x1055e1fa`): bit 2 → `0x1055e684(target, 1)` = X→mount(slot) and wait; bit 3 → unmount; bit 4 → unmount+mount; bit 5 → release; then notifies the controller object with id `0x7000N` (`0x1055e35c` → listener method `0x105e7368`, dispatch `0x105e7384..` → `0x105e78cc/0x105e78f6/0x105e7916/0x105e794e/0x105e7974/0x105e798e` for ids `0x70001..0x70006`) | STATIC, EXECUTED |
| completion | id `0x70003` → `0x105e7916`: state word = 1, `set_flg(95, 1)`; the callers of these setters are PC-relative calls from the dispatch block `0x105e7384` (no 32-bit literal — why the atlas call graph missed them) | STATIC, EXECUTED |
| X | the media manager `0xc04240f0` (class `0x1079437c`, from the singleton `0x1058f00e` +4); mount/unmount/reset (`+0x80/+0x88/+0x98`) delegate to task 5's object `0xc0423dd0` (class `0x1079471c`/`0x1079483c`) which posts a command to its own mailbox 3 (`0x1059010e/0x10590152/0x10590196` → `0x105911f6` etc.) | run-time dump + STATIC |
| task 5 | the storage server (queue worker `0x101f523e` on mailbox 3, command table `0x10794510`, dispatcher `0x1059171c`); its first job, the slot reset (`0x10590196` → cmd `0x20000000` → `0x1049fe72`), runs the **system object's device reset sequence** `0x104a260e` + `0x104a25b6` | EXECUTED |

Before M26 task 8 sat at `0x1055ee3c` (waiting the reset completion, flag 18 bit 6) and task 5 had been parked as a
poller after 20.8 M instructions: it was spinning in `0x104a2292`.

## 2. The spin: the system timer unit's one-shot and running bits (EXECUTED under a RECONSTRUCTED model)

`0x104a2292(sysobj)`: `0x104a3b9a(unit, 1)` sets bit 0 of the timer unit's byte **`+0x2f`** (unit `0x67000000`, the
M23 timer), then `0x104a3bc0` polls that bit until it reads 0.  `0x104a2352(sysobj, 1)` sets bit 0 of the control
halfword `+0x2c` and polls **bit 1** of `+0x2c` until set.  Neither was modelled; the firmware waited forever.
`p3ntax_hwmodels.ResetHwModel` now answers both (`ONESHOT_POLLS` reads of 1 then 0 for `+0x2f`; bit 1 of `+0x2c`
follows bit 0), gated on the accessor code so that only those polls are modelled.  Hypotheses: a one-shot countdown
whose running bit the hardware clears on expiry, and a "running" status that follows the enable bit.  With them task 5
completes the reset and the mount (`0x1059010e`), task 8 reports `0x70003`, **flag 95 bit 0 is set by firmware** and the
controller proceeds (M26 run 3).

## 3. The startup handshake: `[Scheduler] Handshake NG!!` (EXECUTED)

With the controller running on, the console printed `[Scheduler] Handshake NG!!` (string `0x1079aab0`, printed by the
startup command `0x105e5bb2` at `0x105e5c8c`, the fourth case of its switch on the result of `0x105e81b4`).
`0x105e81b4(obj98, record, info)` classifies the power-on from an **information block at `controller+0x38`**: result 3
(NG) when byte 0 or byte 1 is zero.  Byte 0 is set to 1 by the controller's own init (`0x105e7fcc`); **byte 1 is set to
1 by the switch-information listener `0x105e7ccc`** (`0x105e7cdc`), which runs when InformationData id `0xa0015` (the
sub-CPU's switch image) is published.  The controller's init `0x105e7d42` sends its identity command and waits, 1 s each
(`0x105e7fd8 / 0x105e805c / 0x105e809c`), for the ids **`0xd0004`, `0xa0009`, `0xa0015`** — i.e. for the sub-CPU's
power-up reports.  The M25 sub-CPU model sent none, so the handshake was NG (and in M25 the controller only got as far as
the flag-95 wait, before the classification mattered).

## 4. The sub-CPU message registry (EXECUTED dump, M26 probe)

`*(hal+0x13c) = 0xc005c434` is a 256-entry table indexed by the message command byte; `0x1049f4a2(table, cmd)` looks the
handler object up and calls its slot `+0x48`; the generic handler `0x1049f05e` copies the payload into the object's buffer
(`+0x10`), calls the class-specific `cmd → index` method (`vt+0x80`) and then `notify(index)` (`vt+0x88`).  73 entries:

| commands | handler object (class) | `cmd→index` / `notify` | meaning |
|---|---|---|---|
| `0x01` | `0xc0413200` (`0x1077f12c`) | `0x1049e5a0` / `0x1049e5b8` | the poll reply (link level) |
| `0x02 0x1f 0x72 0x77 0x78` | `0xc04148e0` (`0x1077f5d8`) | `0x1049e984` / `0x1049e9c6` | table `0x1077f1e2` |
| `0x40..0x44 0x46 0x47 0x4a..0x4f 0x51 0x53 0x54 0x56..0x5e` | **`0xc04133e0` (`0x1077d674`) = the InformationData store** | `0x104950e2` (table `0x1077bd52`: cmd, length) / `0x10495462` | ids `0xa00xx` (table `0x1077bd84`): **`0x41` → index 18 = `0xa0015` switch image (11 bytes), `0x4a` → index 9 = `0xa0009` (77 bytes)**, `0x43` → `0xa0001`, … |
| `0x45 0x50` | `0xc04149c0` (`0x1077bb20`) | `0x10492b4a` / `0x10492bd0` | id `0x01020002` |
| `0x60 0x61 0x67 0x68 0x7f 0x8f 0x96..0x98 0x9a..0x9e` | `0xc0413180` (`0x1077ead8`) | `0x1049bf3e` / `0x1049f3a0` | flag-only |
| `0x70 0x71 0x73..0x76 0x79 0x7d 0x7e` | `0xc0414460` (`0x1077e984`) | `0x1049a7b6` / `0x1049aade` | ids `0x010400xx` (lens) |
| `0x80..0x88 0x90..0x95 0x99 0x9f` | `0xc0414a90` (`0x1077ed98`) | `0x1049d20e` / `0x1049d252` | table `0x1077ec6a` |

The id `0xd0004` is not a CPUCOM message (literal only in the controller's id table `0x107a2290`; module 0xd ids are
built in `0x106f4xxx`); its source is UNKNOWN — the controller tolerates its absence (1 s timeout) and the handshake needs
only byte 1, i.e. `0xa0015`.

## 5. The sub-CPU's power-up reports (RECONSTRUCTED) and their effect (EXECUTED)

`SubCpuModel.POWERUP_MESSAGES`: after the main CPU's first command (`0x04`) the model queues `0x4a` (77 zero bytes) and
`0x41` (11 × `0xff`: all switches open).  The firmware fetches them through its own poll (task 9), reassembles them
(`0x106698b0`), dispatches them through the registry to the store (`0x10495462(store, 9, 0)` and `(store, 18, 0)` at
3.14 M / 3.15 M instructions), the listener sets info byte 1, and the startup command classifies the power-on without
NG.  The first run after that faulted on **`subc` (opcode `0xad`)** at `0x105eb4c0` in the controller's startup path —
an FR instruction the emulator had never met; added to `fr_emu.py`.

## 6. The transition engine runs — and what it waits for (EXECUTED)

With the handshake passed the controller's startup command reaches `0x105e8354`, waits the storage state (flag 95, set
by task 8), then **requests a transition itself**: `0x105e5e48(ctrl, record)` (record `[3, 0x50000, …]`) → mailbox 38 →
the dispatcher task 59 (`0x105e4e0c` → consumer `0x105e4f30`), which commands task 60 (flag 93: clear, **set bit 1**,
wait **bit 29** = acknowledgement).  Task 60 (body `0x105ea6ea`) wakes, clears the bit, calls `0x105eab5c(this, 1)` and
blocks on **mutex 25, owned by task 58, the display manager**, which is blocked in a resource-load chain:

```
display manager 58 ── mailbox 1 ──> task 2 (resource loader) ── mailbox 11 ──> task 15: image transfer on unit 0x40090000, waits flag 28
                                                              ── mailbox 19 ──> task 23: transfer on unit 0x400f0000, waits flag 35
                                                              ── mailbox 22 ──> task 26: display DMA 0x40060000 (M22 model), waits flag 38
                 waits flag 1 bit 1 (set by task 2 when the load completes)
```

The units are the display-class transfer units of the driver `0x1051e0c4` (vectors 18..29 → shared ISR `0x1051e2a6` →
group status words I/O `0x580..0x594` → dispatcher `0x1052010c` → one handler per unit; the handler template tests bit 15
of the unit's status halfword, clears it, checks bit 15 of the enable halfword and notifies the driver, which sets the
worker's flag).  Unit table from the handlers' accessors (STATIC): `0x40020000` (+0x0a/+0x0c, bit 11), `0x400f0000`
(+0x0a/+0x0c, 12), `0x40090000` (+0x04/+0x06, 13), `0x400d0000` (+0x04/+0x06, 14), `0x40040000` (18), `0x40040800` (17),
`0x400c0000` (21); start bit `0x4000` in the control halfword `+0x02` for `0x40090000` (task 15, `0x10694b10`) and
`0x400f0000` (task 23, `0x10695088`).  `p3ntax_hwmodels.DisplayUnitsModel` models them like the M22 DMA model
(completion once the firmware has started the transfer with its interrupt enabled; status bit 15; group-status bit;
vector 24 — which group word carries each unit is UNKNOWN, all six dispatch identically).

## 7. The switch image through the real receive path (EXECUTED, item 3)

`SubCpuModel.post(0x41, image)` → ACK-line attention → task 9 polls → the chunk is reassembled → registry → generic
handler → `0x104950e2` (index 18) → `0x104955f4` stores the image → `0x10495462(store, 18, 0)` → listener `0x104b7a2a`
→ **the input task 48 wakes** (every one of the three posted images: idle, DOWN, idle).  This retires the M23
dispatcher-level injection: the only host step left on the input side is the message bytes themselves.

## 8. Result — the controller completes its power-on by itself (EXECUTED, M26 run 13)

With the two timer-unit bits, the sub-CPU's power-up reports, `subc` and the display-unit model in place (all labelled
host models; no host flag or task start on the controller's path):

1. task 8 completes the storage power state → flag 95 bit 0 (firmware);
2. the startup command classifies the power-on without NG and **requests the first transition itself** (`0x105e5e48`,
   record `[3, 0x50000, …]`, 70.75 M instructions);
3. the dispatcher task 59 consumes it, commands task 60 (flag 93), which completes once the display manager's resource load
   finishes — the load needs transfers on units `0x40090000` (task 15, 1 transfer), `0x400f0000` (task 23, 10
   transfers), `0x40040000/0x40040800` (4 + 2) and the M22 unit `0x40060000` (task 26, 19 completions), all served by the
   models and the firmware's own ISRs;
4. **the dispatcher issues the firmware's own task go command** `0x101f41ce(task 73's object, 0x40000)` — `go_path_executed_by
   = [59]`, `go_signals_by_firmware` includes `(59, 93)` and `(59, 123)` — and the controller returns to its command
   mailbox 39 (idle);
5. the session task requests a second transition (`0x105e5e48(ctrl, …, 1)`) and, when the host-posted DOWN key record is
   handled, **the input task requests a third one** (`record [3, 0x50000, 0, 4, …, 0xffffff]`): the key went through the
   input task, the command layer and the controller, which answered — the M23 semaphore-50 boundary is gone (the input task
   returns to its own flag wait after every event).

The frame is still the version screen (`d5e41bde…`): the key did not change the screen.  Two firmware diagnostics appeared
on the console, printed by the UI-resource owner manager `0x10598210`: `UI起動前にUIを使用しています。` ("the UI is being
used before UI start-up") and, in the earlier runs, `現在のUIオーナー以外のユーザーがUIを使用しています。` ("a user other
than the current UI owner is using the UI").  The screen session that renders the version text therefore runs **before the
firmware's own "UI start-up"**: the next transition(s) the controller would drive — whatever ends the version splash and
starts the consumer UI — have not been identified (M27 #1).

Two more facts from this run: the controller's startup creates tasks 62..65 and the screen manager 66..73; task 62
(priority 22, the lowest) is a polling pump that never blocks (it woke task 73 once) — the kernel now treats
priority-22 tasks as the idle class (`Kernel.idle_class_pri`: when only such tasks are runnable it runs them for a few
quanta and then advances virtual time to the next deadline, as it does when nothing is runnable; RECONSTRUCTED scheduling,
the task's code is still the firmware's).

## 9. M27 — why the version screen (EXECUTED, items 1–2 of the M27 backlog)

The startup command classifies the power-on in three steps (`0x105e81b4`): the **cause** from the power manager
(`0x105e8a6e`), then **key 0x2d** (`0x105eafac` → `event_is_key_level(info+4, 0x2d)`): if that key reads *held* the
result is 2 and the controller takes the **version-display path** (the firmware's "key held at power-on" branch, the
analogue of the MENU-at-power-on firmware-version trick); otherwise results 1/0 (`0x105e8cce` → `0x105e8bb4`, or
`0x105e8c58`).  Every M26 run took result 2.  Tracing the bytes:

| step | fact |
|---|---|
| switch image | 17 bytes (key table `0x104b7280`: codes 0..0x2b in table `0x1077bf18`, codes 0x2c..0x35 in `0x10781084`; byte index + mask; all keys active-low except 0x2a/0x2b which are 8-bit values) — key 0x2d = byte 11 bit 1 |
| bytes 0..10 | the sub-CPU's image (message `0x41`, 11 bytes, store index 18) |
| byte 0 bit 6, byte 3 bits 0..3 | five main-CPU GPIO pins read by the input task's builder `0x104b7cee` through the hal pin reader `0x1067d1d0` (pin objects `0xc04009a0..`, ids 0x11..0x15, **GPIO `0x5a0` bits 0..4**; pin low → image bit clear = pressed; the plain I/O model read 0 → the four-way pad "pressed") |
| byte 11 bits 0..2 (keys 0x2c..0x2e) | three more pins (input object `+0x80/+0x84/+0x88`, ids 0x29/0x2b/0x2a, **GPIO `0x5a3` bits 5/7/6**, helpers `0x104b8770/0x104b8796/0x104b87a8`): pin low → bit clear = pressed; the plain model read 0 → **key 0x2d (bit 7) "held"** → result 2 |
| byte 12 nibble, byte 13 | dial positions derived by `0x104b8488`/`0x104b7b04` (zeros → `0x0f`, `0x08`) |
| `0x5a3` bit 6 | must stay low: the reset-time kernel driver tests it (M23, `0x100f0d50`) and raising it made the CPUCOM bring-up fail (information byte 0 = "link up" went to 0 → `Handshake NG`) |

Models (RECONSTRUCTED, `ResetHwModel.READY_BITS[0x5a0] = 0x1f`, `PIN_BITS[0x5a3] = 0xa0` gated on the pin reader): the
switch inputs idle high.  With them (run `_sw10`): **result 0** (`0x105e8c58`), console silent — no `Handshake NG`, no
"UI used before start-up" — and the controller's first transition is `[1, 0x3000a]` (mode state code 0xb, chosen because
`0x105eb54a` reports a non-normal condition from the status object at `controller+4` → `+0x14` via `0x1048d51c/30/44`).
The sub-CPU's **power-on cause** (M27 #3 of M26) is InformationData `0xa0014` = store index 17 = message `0x58`
(2 bytes; field table `0x1077cde4`: byte 0 bits 0..3, byte 0 bit 5, byte 1 = cause 0..11, table `0x1079adf8`), republished
by the power manager (`0x105d18d8`, singleton `0xc006aa18`) as `0xd0004`; the controller copies it to info `+0x4c/+0x50`.
Probing causes 1/2/4 through the model (`P3NTAX_POWERON_CAUSE`): cause 2 and 4 behave like 0; cause 1 makes the
controller loop on CPUCOM command `0x02` (which the real sub-CPU answers with a 1-byte acknowledgement — the model now
replies with the firmware's own expected length, `SubCpuModel.in_size`).  Index 8 (`0xa0009`) is message `0x46`, not `0x4a`
(index 9 = `0xa000a`): the power-up report list now carries `0x46` (91 bytes) too.

**Answer to item 2:** the version screen is the firmware's *key-held-at-power-on* display, selected because a lever pin
(GPIO `0x5a3` bit 7 → key 0x2d) read "pressed" in the plain I/O model; the session's mode-0 screen is the one the
controller opens in that branch (and also the initial one in the normal branch: UI state `0x50000`).

## 10. M27 — UI start-up (partly; EXECUTED)

In M26's runs (key-held branch) the dispatcher's first transition started the UI task 73 (`go`) and its pump 62, and the
screen session/input path ran — i.e. the *version-display* UI.  In the normal branch (`_sw10`) the first transition is the
mode state `0x3000a`: the dispatcher sends event `0x2000` to the display manager (flag 91) and waits its acknowledgement
(flag 89 bit 4/6); the display manager re-posts the event to itself every 10 ticks (`0x102afd5c`, `set_flg(91, 0x2000)` →
`dly_tsk(10)`), the UI task 73 never receives its go, so the UI does not start and the controller waits on flag 96.  Mode
`0x3000a` is picked by `0x105eb54a` from three status getters (`0x10488374/0x10488388/0x1048839c` on the status object)
that read the camera's condition — which, with the sub-CPU's reports still RECONSTRUCTED zeros/ones, is not the normal
one.  **The UI start-up therefore needs the sub-CPU status reports' real content** (what those getters test): M28 #1.

## 11. M27 — the validity markers behind mode `0x3000a` (STATIC)

`0x105eb54a(status)` returns 1 (→ mode code 0xb → state `0x3000a`) unless all three of `0x1048d51c/0x1048d530/0x1048d544`
return 1; each tests one word of the status object (`controller+4` → `+0x14`, words `+8`, `+0xc`, `+0x10`) against the
constant **`0xa55a5aa5`**.  The same constant is the "valid" marker of dozens of persistent settings fields in the ROM
(getter/setter/clearer triplets in `0x10483xxx..0x10488xxx`, `0x1062d7xx`, `0x106abxxx..0x106c9xxx`; also the updater's
structural checks `0x104b4e56`).  Hypothesis (INFERRED): the three words mark the camera's persistent configuration as
valid (initial setup done / clean shutdown); a cold start with cleared backup memory — which the emulator reproduces — makes
the firmware boot into the mode it reserves for that case (the real camera would then show the initial-setup UI).  The
setters (`0x104883b0/0x104883c4/0x104883d8` via `0x1048d558/0x1048d56c/0x1048d580`) and their callers are M28 #1.

## 12. M28 — what the validity markers mean, and mode `0x3000a` is the initial-setup mode (STATIC)

**Correction to §11.** `0x104883b0/0x104883c4/0x104883d8` are *getters* of the struct words `+0x14/+0x18/+0x1c`
(the words after the three markers), not setters.  The markers' setters are `0x10488132/0x1048814a/0x10488162`
(store `0xa55a5aa5` when the argument is nonzero, `0xffffffff` otherwise), reached through the settings-API wrappers
`0x1048d1bc` (word `+8`), `0x1048d1e4` (`+0xc`) and `0x1048d20c` (`+0x10`), which write both the inline copy and the
backing copy `*(settings+0xc)` of the record.  The object is reached from the controller's **startup object**
(`0xc04589f0`, r4 at `0x105e81b4`/`0x105e8c58`) → holder `*(startup+4)` = `0xc04589a0` (vtable `0x1079b354`) →
**settings object** `*(holder+0x14)` (`0xc0405fe0` in the run); `0x105eb54a` passes it from a delay slot
(`ld @(r13,r9),r4`, r13 = 0x14).  Inline marker words: `settings+0x1c/+0x20/+0x24`.

**Meaning of the three markers (STATIC, from their writers):**

| word | wrapper | set by | meaning |
|---|---|---|---|
| `+8` | `0x1048d1bc` | date/time menu `0x10601f34` (year base halfword `0x107789b4` = 2012, 49-year range, then `0x1048d1bc(settings,1)`); UI `0x10241a20` after settings ids `0x1a4/0x1a5`; cleared by `0x105ebef2` (clock-invalid path) | **date and time set** |
| `+0xc` | `0x1048d1e4` | language selection path | **language set** |
| `+0x10` | `0x1048d20c` | home-city paths `0x102627ea`, `0x10230c10` (settings ids `0x1a6` home city, default 0x3e, `0x1a7`, `0x1a8`) | **home city set** |

The controller's command jump tables `0x1079a328/0x1079a360/0x1079a370` (`0x105e10c2..0x105e1280`, argument accessor
`0x105cd424`) expose set/get of the same words to the command layer.

**The display manager maps mode `0x3000a` to the initial-setup screens.**  Base vtable `0x10719a10` slot 51 (`+0x1a0`) =
`0x102a9efc` maps state ids to screen ids; for `0x3000a`: marker `+0xc` unset → screen **0x6b (language)**, else `+0x10`
unset → **0x6a (home city)**, else `+8` unset → **0x6c (date/time)**, else **0x12**; the screen is opened with
`0x102b1e3a(this, id, flag)`.  So mode `0x3000a` is the firmware's *initial-setup* mode and, on a camera with cleared
backup memory, the first screen would be the language selection — exactly the behaviour of a real K-5 II after a
battery-out reset.  The mode code → state id table (`0x1079ad50`, words from `0x1071a8ec`): 1→`0x30000`, 2→`0x30001`,
3→`0x30002`, 4→`0x30003`, 5→`0x30004`, 6→`0x30005`, 7→`0x30008`, 8→`0x30009`, 9→`0x30006`, 0xa→`0x30007`,
**0xb→`0x3000a`**, 0xc→`0x3000c`, 0xd→`0x3000b`, 0xe→`0x3000d`, 0xf→`0x3000e`, 0x10→`0x3000f`, 0x11→`0x30010`,
0x12→`0x30011`, 0x13..0x1e→`0x30012..0x3001d`.

**What the firmware chooses when the markers are set (STATIC).**  Result-0 handler `0x105e8c58(startup, record, info)`:
power-on cause `info+0x4c` in {7, 8, 10, 11} (`0x105eaf48`) → no mode; markers invalid → 0xb; else cause 4 → 0x12,
cause 9 → 0xc; `info+0x50` in {1, 3} → none; `0x105eb58e(holder, info+4)` → 0xd; else none.  The result-1 predicate
`0x105e8cce` requires the markers valid, `0x105ec332/0x105ec2fc(ctrl+8) == 0`, key 0x1e not level, `*r5 == 1`,
`0x105e7886(ctrl+0xc) != 0`, `0x105eaf66/0x105eaf74(info) == 0` and `0x105ec356`/`0x105e4a78`; its handler `0x105e8bb4`:
`info+0x50 == 1` → 0xe; key 0/1 level → 1; `0x105eb58e` → 0xd; else `0x105eb484(holder)` ? 2 : 0xe.  `0x105e8616(ctrl,
record, mode)` writes record[0] = 1 and record[4] = state id (`0x105e8632`) and `0x105e8810(ctrl, record, 1)` posts it.

## 13. M28 — the dispatcher ↔ display manager stop handshake (EXECUTED watch points, probe run `_m28p`)

The display manager (`0xc04581d0`, **base** vtable `0x10719a10`; its device `this+0x350` = `0xc04522a0`, vtable
`0x1078e9e4`; flags `+0x6b0` = 61 and `+0x6b8` = 62) runs its event loop `0x102afd5c` waiting flag 91 (`this+0x424`).
The `0x2000` handler `0x102b0454` (bit 13):

1. `0x104a8b14`; then `vt+0x1f8` (base `0x102ab30c`, returned 1 in the run; a derived `0x102b1b38` also returns 1) —
   0 would re-post at `0x102b054c`;
2. if the device's `+0x404 == 1` (device task past its bring-up): `0x104f7a4a`, `vt+0x2b0`, **`0x105331fa(dev, 0)`** —
   sets device flag `+0x6b0` bit 0 once and `dev+0x405 := 1` (the stop request) — then re-posts the event to itself at
   `0x102b0524` and `dly_tsk(10)`;
3. otherwise the exit path `0x102b053e` → `0x102b0580` (clear 0x2000, state updates) and the **loop function returns**
   — that return *is* the stop the dispatcher waits for (flag 89).

Probe facts: re-post site `0x102b050e` hit 5635 times; `0x102b054c/0x102b053e/0x102b0580` never.  Device state:
`+0x404 = 1`, `+0x405 = 1`, flag 61 pattern `0x400001` (bit 0 = pending stop request, bit 22), flag 62 pattern 0x20.
The device **task 45** (vtable `0x1078ea3c`, priority 10, body `0x10533ee0`) is WAITING `twai_flg fid 61 ptn 4 mode 1`
— i.e. it never reached its event loop `0x10534130`: after its bring-up (`+0x404 := 0`, wait `+0x6b8` bit 1, `+0x404 := 1`,
init calls `0x1053ced8`, `0x105589de`, `0x10558bce`, `0x104ff44e/0x104ff696/0x104ff480`, `0x1055979e`, `0x10536240`,
`0x10514e06`, `0x1053700c`, `0x10537038`, `0x10534ede(dev, 1)`) it waits `+0x6b8` bit 2 at `0x105340a2` and — because
byte `dev+0x406 != 0` — `+0x6b0` bit 2 at `0x105340ca`.  Only the event loop consumes bit 0 (the stop request), so the
handshake is stuck one level below the display manager.  Notify helpers of the device: `0x1053325c` bit 23, `0x10533276`
bit 26, `0x10533296(dev, nz)` bits 22/21, `0x105332c0` bits 27/24, `0x105332ec` bit 11, `0x10532cdc` bit 7, `0x105335d4`
bit 14, `0x105341dc` = self-request bit 21.  **No static producer of `+0x6b0` bit 2 exists in the ROM** (immediate
scans of `set_flg` call sites including delay slots) — the bit is expected from a run-time path (the device driver's
completion or a hardware event), which the markers run's `set_flg` listing for flags 61/62 is meant to identify.

## 15. M29 — the failing exchange was a model artifact; the legacy key injections were driving the firmware (EXECUTED)

**Item 1 — `CPUCOM ERROR Out = Code:00000007, Cmd:02, Size:14`.**  The exchange routine `0x10490778` (protocol 1) writes
the 16-byte frame, raises REQUEST, waits for the serial unit (`0x1049117e`: flag `hal+0x28` bits 0/1, 50 ms; code 6 on
timeout, code 5 on the error bit) and then runs the checker `0x104911d8`: byte-sum of the first n−1 received bytes
(`hal+0x60..`) against the last one → **code 7 on mismatch**.  Instrumented runs (`p3ntax_m29.py`, runs `_m29`, `_m29b`)
showed that the failing exchanges reached the checker with a receive buffer `[0xee, 0 …, 0]`, and that in the link
model the frame before each failure was **17 bytes long, starting with a stray `0x00`** written by the kernel service
at `0x104832ae` — not by the CPUCOM module.  That service (`0x100fc4f0`) and its partner (`0x100fd6c8`) bracket the
firmware's backup-memory write routine `0x10483240` (compare with the mirror `0xc003cf20`, then RAM-resident flash
routines `0xc0000776/0xc0000794/0xc00008f8/0xc000094a`).  Their table codes are the standard `stp_alm`/`ref_alm` codes
(−0x59/−0x5a) and the M21 kernel model named them so; their bodies, however, clear and set **bit 4 (PS.I) of the
context state word `*(0x6a0142e8)+76`** and take no arguments — a lock/unlock pair.  The model's `ref_alm` emulation
wrote 8 zero bytes through r5, which happened to be `0x84`, the serial unit's data register: the stray byte made the
model treat the next command frame as a poll and answer `0xee`, whose checksum the firmware rejected.  Fix: the pair is
modelled as `dis_int_v`/`ena_int_v`, no-ops with trace events (a full lock model — no preemption, no host interrupt
injection while locked — stalled the activation phase and was dropped).  Result (run `_m29e`): 226 exchanges, **0
errors**, console empty.  Also learned: command `0x02` is message kind 7 of the controller's sub-CPU client
(`0x104b8ec4` → `0x1049dd28`: cmd byte `0x1077ee40` = 0x02, size `0x1077ee41` = 3, id `0x01070001`; payload
`[00 20 00]` padded to the 14-byte frame payload by the pump), and the periodic command `0x70` is the power manager's
message (`0x105d1b20` → `0x10498af4`: cmd `0x1077e90c` = 0x70, size 4, id `0x01040001`).

**The loop after the handshake was the firmware's power-off sequence.**  With the exchange passing, the dispatcher still
looped: `0x1061cf3e` is `for (;;) { 0x105d1b20(pm); dly_tsk(500); }` — the power manager asks the sub-CPU to cut the
power every 500 ms (command `0x70`) — reached from `transition_consumer_stop` (`0x105e5072` → `0x105e5822` →
`0x105e6102`).  The transition that led there was **`[1, 0]` (state 0) requested by the input task 48** through
`0x105e5f1c` right after the legacy host steps of the M21/M23 pipeline posted a DOWN key record and DOWN pressed /
released switch frames (t ≈ 75.7 M, just before the M26 snapshot).  A key event in the normal branch before the UI has
started makes the controller request state 0, i.e. power off: the stop event to the display manager, the device stop
handshake, the backup-memory writes and the command `0x02` exchange of M28 were all steps of that **shutdown**, not of
the shooting-mode start.  `P3NTAX_NO_KEYS=1` now skips those injections.

**Item 3 — what the normal branch does on its own (run `_m29g`: markers + device event, no key injections).**
The controller's classification (result 1, t 44175159) sends itself a command (mailbox 39), downloads a six-frame table
to the sub-CPU (command `0x05`, indexes 0..5, id `0x010a0001`), sends state notifications (command `0x01`, id
`0x01090001`, payloads `[0,0,0,0,1,…]`/`[0,2,0,0,…]`), releases the input task (semaphore 50) and requests
**`[1, 0x30001]` immediately**; the dispatcher consumes it (`0x105e4f30`), posts a sub-CPU message, acknowledges on flag
96, and the controller then sends command `0x73` (id `0x01040007`) and `0x1e` (id `0x010a0001`, payload `[0,0x4c,…]`),
starts **alarm 22 with 60 000 ms** and waits for commands on mailbox 39.  Nothing follows: no type-3 transition
(`[3, 0x50000]`, the UI/session start), no go command, no UI task.  In the result-0 branch (`_m28p`) the controller
itself created and started the UI stack — tasks 62..73 including UI task 73 — at classification time and requested
the mode only ~26 M instructions later, after the display manager was up; in the result-1 branch that creation is
deferred to a later command whose source is **UNKNOWN**.  Two further facts: (a) the display manager (up at t ≈ 69.6 M)
learns the mode only through its request method (state → `+0x3bc`, event bit 17 → `+8` → mapping `vt+0x1a0` →
screen open); in `_m29g` nobody called it, because the mode transition completed before the manager existed as a
listener, and its loop later mapped state 0 (screens 0x1a, 0xab); (b) when the idle system's virtual clock reached the
60-second alarm (t 70967629) its handler created six tasks (priorities 14/16, trampoline entry `0x101f5944`) and left
them dormant.  The M26 "go path executed by task 59" and the M28 stop handshake both depended on host-injected keys or
host-started sessions; the firmware's own UI start in the normal branch has not been observed yet (M30 #1).

## 16. M30 — the firmware's own UI start: deferred task stack, mode by go command, no host UI step (EXECUTED)

**Item 1 — who creates the UI stack in the normal branch.**  STATIC: the controller task body `0x105e58d2` runs the startup
command `0x105e5bb2`, which calls the classification `0x105e81b4` and indexes the jump table `0x1079aacc` with the result:
results 0 (`0x105e5c34`), 2 (`0x105e5c16`) and 3 (`0x105e5c62`) call **`0x105e46fa` = start-all** on the controller's UI
stack object (`ctrl+0xb8`); **result 1 (`0x105e5c06`) only stores 1 into the controller byte `+0x30`** (`0x105e6d88`).  The
stack holds two element groups behind lazily-creating getters: `0x105e4b84` (group A, slots `stack+0x30+4i`, i<4; factory
`0x105e3ad2`: element 0 ← `0x10348e90`, 1 ← `0x105cd480` (the display-manager proxy, a boot-time singleton at
`0xc006a8dc`), 2 ← `0x1060c428` the screen manager open) and `0x105e4bb8` (group B, `stack+0x7c+4i`, i<5; factory
`0x105e3ba0`, table `0x1079a664`).  Start-all walks A0..A3 and B0..B4 through the getters and waits for each element's
task to report started (`0x101f411e`).  EXECUTED (`_m30b`, result 0, no host UI step): start-all at the classification
instant creates A0, A2, A3 (A1 pre-exists) and B0, then B1..B4 ~20 M instructions later, and the twelve tasks 62..73 are
created by the controller task itself; the mode `[1, 0x3000a]` is requested only after start-all returns (t 70.8 M).  In
`_m28p` the UI element task 66 then called the controller's interface `+4` (slot 0x1c = `0x105e5504` → `0x105e66fa` →
`0x105e5f1c`), which requested the `[3, 0x50000]` UI transition — the UI stack calls the controller back.  EXECUTED
(`_m30a/_m30c/_m30d`, result 1): byte `+0x30` is set at classification and **consumed by the dispatcher's 0x30001 step**
(`0x105e6798` from the type-1 step, interface `+0xc` slot 0x14 = `0x105e5822`): it is cleared and the state method
`0x105e7736` is skipped once; start-all never runs, factory A is never called, no task is created after classification
(only group-B element 3 is created unstarted, by the consumer and by the input task).  Conclusion: **the task stack is
not part of the normal shooting start**; the shooting UI is the display manager's own screen (below).  The stack's
on-demand creation paths are STATIC only: the key handler (interface `+8` slot 0x1c = `0x105e562e`, getters at
`0x105e574a/0x105e5784/0x105e5796/0x105e57a6`), interface `+0x10` slot 0x1c (`0x105e5858`: message kind byte `+0x859`
→ `0x105e68e4` → `0x105e6c3a` → `0x105e5f1c`), and interface `+4` (above).  The M29 reading "deferred to a command on
mailbox 39" was wrong: the controller's handlers are the vtable slots of its listener interfaces (`ctrl+4/+8/+0xc/+0x10/
+0x24`, base ctors `0x101f488c/0x101f4908/0x101f48ca/0x101f4946`), not mailbox commands; the command dispatcher
`0x105e1076` (table `0x1079a328`) never ran in any run.

**Item 2 — mode delivery to the display manager.**  EXECUTED (`_m30c`, `_m30d`: no host go signal): the transition
consumer `0x105e4f30` calls `0x105e4ea0/0x105e4eb8` → `0x105e4ed0`: *if the element's task has not been given its go*
(`0x101f41a8(elem+8)` == 0) **give it the go with the state as the value** (`0x101f41ce(elem+8, state)` → `0x101f4160`
stores the value in the task object and sets bit 1).  At t 28 938 120 the dispatcher (task 59) did exactly that for the
display manager (`0x101f41ce(0xc04581d8, 0x30001)`); the manager woke, gave the display device (task 45) its go at
29 140 421, and mapped **`0x30001` → screen `0x12`** (`0x102a9efc` with r5 = 0x30001, factory `0x102b1c96` id 0x12 at
29 323 437).  In every earlier run the pipeline's host go signal had already set bit 1, so `0x101f41a8` was non-zero and the
firmware's go-with-state was skipped — which is why M28/M29 saw the manager "learn nothing" and later map state 0.  The
second delivery path is screen-driven: request **`0x01120053`** to the display manager's request dispatcher (handler
fragment `0x102b1204`: state → `+0x3bc`, flag `+0x424` bit 17) is posted by screen classes' slot `0xb4` methods
(`0x1025dace`, vt `0x10712cac`; `0x1027778a`, vt `0x107161b4`); in `_m30d` the latter posted state 0 while the pending
open of screen 0x1b executed (t 31 386 683).  Correction to §15: `ctrl+0xa4` with `0x1061cfb4` is not a listener registry
— `0x1061cfb4(obj, …, r7)` stores a byte at `obj+4` and calls the power manager helper `0x105d1a4e(*(obj+8))`.

**Item 3 — the pipeline without host UI steps.**  `P3NTAX_NO_SESSION=1` removes the screen-manager open / create-session
/ session-mode / session-task-start / session-go steps, `P3NTAX_NO_GO=1` removes the host go signals; `p3ntax_m30.py`
makes these plus `P3NTAX_NO_KEYS`, `P3NTAX_MARKERS`, `P3NTAX_DEVICE_GO`, `P3NTAX_SKIP_STEP2` its defaults (the M30 pipeline).
Run `_m30d` (504 s): the remaining host steps are the device/kernel models, the boot task start, parking the device-init
poller, the camera-already-set-up memory state (markers) and the device first-start event.  The firmware gave both
remaining go signals itself (59 → 58, 58 → 45), entered `0x30001`, created screen 0x12, then screen 0x1b (request
`0x01120053`, state 0) and screen 0xab twice; **no LCD plane received a single firmware write**, and the display manager
(46.7 M instructions) ended in a re-post loop: 56 588 × `set_flg(91, 0x8000)` + `dly_tsk` at `0x102b041c` in handler
`0x102afd5c`, gated by a display-device condition (`0x10533296(dev)`, byte `dev+0x416`).  Console: one line
`ID = 4653133, Value = 0`.  That loop is the next boundary (M31 #1).

## 17. M31 — the display manager's settle loop, the switch-image pushes, and the auto power-off (EXECUTED)

**Item 1 — the re-post loop.**  The display manager's event handler `0x102afd5c` serves event bit 15 (`0x8000`) of its
flag 91 (`+0x424`) as a *settle* step: at `0x102b0366` it re-posts the event (and `dly_tsk(10)`) while the stage word
`+0x388` is below 2 and the status object's bit 0x13 (`0x104f46c6(+0x374)`) is set; 56 588 iterations in `_m31a`
(t 36.19 M → 81.5 M).  The stage word is **incremented (saturating at 100) by `0x102aeff8`** = manager vtable `0x10719a10`
slot 0x34, the manager's "receive switch image" method: it is called (a) once per transition by the dispatcher's type-1
step (`0x105e6178`, table `0x1079aadc` → `0x105e662c`: copies the current switch image and calls element 1's `vt+0x28`
and `vt+0x34`) — t 29 102 060 in every run, stage 0 → 1 — and (b) by the controller's key handler `0x105e562e` for every
key record (push site `0x105e5808`).  It is **reset to 0 by request `0x01120053`** (handler `0x102b1204`: `+0x388 := 0`,
post bit 15), posted by screen class `0x107161b4` (slot `0xb4`, `0x1027778a`) when screen 0x1b opened at t 31 386 683.
Screen 0x1b itself was opened by the manager's own alarm 23 (3 000 ms, started at 31 326 034 right after screen 0x12 at
29 323 437); the same alarm later opens screen 0xab (30 000 ms → 38.56 M, 15 000 ms → 40.18 M).  So after the 3-second
screen change the manager waits for **two switch-image pushes**, and in the idle pipeline none ever comes.  Correction to
§16: `0x01120053` is this stage reset, not a state store (the state store with bit 17 is the neighbouring case
`0x01120054`).

**The pushes are key records, and the first attempt revealed the auto power-off.**  Feeding one sub-CPU switch image
(message `0x41`, 11 × 0xff = all switches open; RECONSTRUCTED bytes, EXECUTED receive path) after the M26 phase (`_m31c`,
`_m31d`: t 81.49 M) did not advance the stage: the input task's record reached the key handler, which took the
**power-off path** (input task → mailbox 39 → controller → mailbox 38 → `transition_consumer_stop` → manager event
`0x2000` → device stop → request `0x01110002` → manager out of its loop) — the same sequence M29 attributed to "a key
before the UI start".  The handler's logic (`_m31d` watch points): `0x105e5ee8` (UI stack empty and `ctrl+0x128` == 2;
1 = ignore at startup, 0 later) → `0x105e7536` tests **switch 0x1e** (key table `0x1077bf18`: byte 5 mask 0x04 of the
17-byte image; level method `0x104b734a`, active-low) → read *released* both times → the decision at `0x105e5740`
(`r11` = switch 0x1e, record type) does not fire; `0x105e89dc` (mode change) no; then **`0x105ebc16`**: no key of the
tables `0x1079b280/0x1079b2d8` pressed, no active UI element → returns `0x105d1a3c(T)` with T = `status+0x34`, the
**auto power-off timer**: `+0x14` timeout (from `0x105ebbdc` → `0x105ebfcc`: menu setting id 0x196, table `0x1079b3cc`
= 60 000 / 180 000 / 300 000 / 600 000 / 1 800 000 ms or off), `+0xc` alarm handle (started by `0x105d19f4`, called from
the controller's interface `+0x24` handler `0x105e594c` after the transition — **alarm 22, 60 000 ms, t 29 140 199**),
`+0x18` expired flag.  The alarm fired at t 41 040 228 on the idle virtual clock (M29 saw the same alarm); the key record
at 81.49 M therefore met an expired timer → `0x105e5f1c` (site `0x105e5784`) = transition record `[1, 0]` → power off.
M29's finding is thus the camera's **one-minute auto power-off**, not a "key before UI start" rule.

**Item 1 resolved (`_m31f`).**  With the images posted inside the minute — an action at the 10th and 20th re-post
(t 36 193 802, 36 664 690; `P3NTAX_EARLY_IMAGES`) — each record went through the key handler's normal branch: the auto
power-off timer was restarted (alarm 22, 60 000 ms, at 36 239 113 and 36 671 634; alarm 17, 64 ms, also started), and the
record was pushed to the manager (`0x102aeff8` by task 48 at 36 239 113 and 36 671 634): stage 0 → 1 → 2, **the loop
ended after 21 re-posts** (40 `dly_tsk` blocks vs 56 606), the manager went back to waiting on its flag 91 with 2.6 M
instructions instead of 46.7 M.  Run time 257 s.

**Item 2 — the draw path.**  Still no LCD plane write in `_m31f`: after the settle the manager idles; its instruction
histogram after the go is kernel wrappers only (no screen drawing code ran); the display transfer units show only the
boot-time activity of every run; the display device task 45 received four requests (flag 61 bit 22, two after the 0xab
screens) and talked to the sub-CPU after its go, but started no transfer.  What makes the manager draw a created screen —
a device event, a request after the settle, or the screens' own draw methods — is the next boundary (M32 #1).  Screen
ids: 0x12 opened from state `0x30001`, 0x1b after 3 s, 0xab after 30 s and 15 s (INFERRED: guide/status display and the
LCD power-save screen; not verified).  `_m31g` (same as `_m31f`, with the device request method and the timer watched):
the manager's only device requests are `0x01110006` (from its request handler, three times) and `0x01110008` (at
`0x102afee6` after the screen-0x12 mapping); the device itself issues `0x01110008` five times from its own code
(`0x1053b506` / `0x10536c34`); the auto power-off timer read `+0x14` = 60 000, `+0xc` = alarm 22, `+0x18` = 0 at both key
records and was restarted (`0x105d19f4` from `0x105ebc94`) each time — the fields as inferred.

## 18. M32 — the render pipeline, the first firmware-composed frames, and the periodic switch report (EXECUTED)

**Item 1 — what draws a created screen.**  After the display manager's go a render pipeline runs that no earlier run
could see: the manager posts jobs to the **display server task 2** (mailbox 1; 8.5 M instructions in `_m31f` vs 1.0 M
before), which configures the display controller (block A: buffers `0x40040018/1c/20` = `0xc1d5f200/0xc1daa200/
0xc1dbce00`, plane base `0x400400c8` = **`0xc1e1aa00`**; block B: `0x40040818/1c/20` = `0xc1bd5600/0xc1c20600/0xc1c33200`,
plane `0x400408c8` = `0xc1c9a400`; palette words `0x400400d0..`, the LCD panel registers `0x5c003096/98/9a`), and hands
work to two hardware units through worker tasks: the **2D engine** (`0x40060100..`, task 26, mailbox 22; 52 jobs) and the
**transfer unit** `0x40090000` (task 15, mailbox 11; 38 jobs).  The M22 DMA model and the M26 units model only signalled
completion, and the planes the firmware uses were not among the tracked ones — hence "nothing drawn" in M30/M31.
STATIC (driver `0x10526b3c`: job descriptor → register setters `0x106963ea..0x10696656`): `+0x100` control = op in bits
8–10 (7 fill, 6 copy), **fill index in bits 0–7** (8bpp palette index; `0x7f` = the OSD transparent index of M17),
start bit 14; `+0x102` mode (`0x808`); `+0x104/+0x108` colour words (`0xff000000`, unused for 8bpp); `+0x10c` source
pitch (0 for fills), `+0x10e` destination pitch, `+0x110` width, `+0x112` height, `+0x114` source, `+0x118` destination
(physical; RAM at `+0xc0000000`; the driver computes base + y·pitch + x).  EXECUTED (`_m32b`): 60 operations — fills of
640×480 / 320×240 compose sets (`0xc1b64e00`+2×320×240, `0xc1aa9600`+…, `0xc1ceea00`+…), 720×480 OSD planes
(`0xc1c45e00`, `0xc1c9a400`, index 0x7f), 640×8 strips, box fills (640×96 index 0x40, 320×48 index 0x82/0x7f) and
**copies** of a 640×720 compose set to the block-A buffer and of the 640×480 compose buffer `0xc1b19e00` to **plane A**
(t 31.30 M after screen 0x12, 40.21 M after screen 0xab).  The transfer unit copies decoded icons from a staging area
(`0xc0fbc980`, written by the firmware's run-length icon decoder `0x10405382` ← `icon_get_bitmap 0x1040512c`) to an icon
cache (`0xc110f6c0, 0xc11bcec0, …`; 0x600–0x6ae00 bytes each; `+0x10` src, `+0x14` dst, `+0x0c` count, `+0x08/+0x0a`
zero).

**Models (RECONSTRUCTED, opt-in).**  `DmaIrqModel.perform` (`P3NTAX_2D_MODEL=1`) executes fills and copies at the start
bit; `DisplayUnitModel.perform_copy` (`P3NTAX_UNIT_COPY=1`) copies the transfer unit's block.  EXECUTED (`_m32c..f`): 60–63
operations, 10.8–11.4 MB written; every compose buffer and plane holds the expected indexes; the CPU itself draws into
the compose buffer `0xc1b19e00` (348 208 pixel writes by the UI framework's `0x10202a30` (304 128), `0x1020190a`
(43 968), `0x101fd1fa` (112)).  **Plane A snapshots** after each copy (`m21_traces/m32_planeA_m32f_{0,1}.png`): at
t 31 390 734 (screen 0x12) a layout of black boxes (64×48 at (16,16), 150×48, 368×48 …, 58 656 pixels of index 0) on
the 0x7f background with two index-0x7c strips (y 272 and 400); at t 36 905 478 (screen 0x1b) one 398×48 box at
(120,128).  The boxes are where icons and text go: their pixels are index 0, i.e. **the icon bitmaps reach the compose
buffer as zeros** — the decoder wrote 20 726 literal bytes into the staging area, the unit copied 38 blocks, yet the
drawn regions are solid; whether the CPU blit reads the right cache, whether the transfer unit converts rather than
copies (its 16-entry tables `+0x18..+0x54`: 0x8000, 0x8800, 0x9000 …), or whether the icon index data is simply black
until the LUT is set is the next boundary (M33 #1).

**Item 2 — the periodic switch report.**  `SubCpuModel.periodic` (`P3NTAX_SWITCH_PERIOD_MS`, 500 ms in the M32
pipeline) queues message `0x41` on the kernel's virtual clock; the runner's drive loop calls it and counts its budget
cumulatively while the model is on (every injected interrupt used to restart the budget; with reports every 500 ms the
activation drive never ended — the cause of the first M32 run's apparent hang).  EXECUTED (`_m32a2`): 71 reports; the
startup is unchanged (result 1, mode 2 → `0x30001`, 231 exchanges, 0 errors); the settle step never loops (pushes at
31.52 M, 31.56 M, 32.53 M …); idle reports do **not** restart the auto power-off timer (`0x105ebc16` restarts it only when a
key of its tables is pressed), so alarm 22 fires at t 37.02 M and the camera runs its own power-off — the expected
behaviour of an untouched camera after one minute.

## 19. M33 — the icon codec's hardware stage, the uncached RAM alias, and the first rendered shooting screen (EXECUTED)

**Why the icon regions were index 0 (two causes).**  (1) Unit `0x40090000` is not a copier but the **second stage of the UI
icon codec**: its registers carry a code table (`+0x18..`, 16-bit left-aligned codes, index 1.. = symbol 0..) and code
lengths (`+0x38..`), source `+0x10` (the stage-1 output), destination `+0x14`, output count `+0x0c`.  The icon tables
(ROM `0x101b4f58`: codes 0, 0x8000, 0x8800, 0x9000, 0xa000, 0xb000, 0xc000, 0xd000, 0xe000; lengths 1,5,5,4,4,4,4,4,3) and
the glyph-atlas tables (`0x101f3400`: lengths 1,2,3,5,5,5,6,7,7) are prefix codes; the stream is a **JPEG-DC-style
category code over pixel deltas in raster order**: symbol k is followed by k extra bits (first bit 1 → positive, else
value − (2^k − 1)), pixel = (previous + delta) & 0xff, previous starts at 0.  Stage 1 is the firmware's zero-run expander
`0x10405382` (0x00 + run length, else literal; EXECUTED in every M32 run).  Both stages in Python
(`p3ntax_icon_codec.py`) reproduce the five battery icons of the M18 manifest exactly — stored sizes 239/266/270/307/555,
consumed bits 3934/3958/3954/4442/5346, '1' padding — and icon 0x1A3 pixel for pixel against its PNG; the descriptor's
size field (`+4`) is the stage-1 output length.  `DisplayUnitModel.perform_copy` now decodes with the programmed tables
(falls back to a copy without a length table); in `_m33a` all 38 operations decoded (822/2576/1269 … non-background
pixels per icon; the 437 760-byte block from `0xc1868320` is the glyph atlas).  (2) The regions were still index 0 because
the UI framework reads hardware-written buffers through **`0x81xxxxxx`** — blit B `0x10202a30(surface, bitmap, …)` got
`0x8119f1c0` for the icon decoded to physical `0x119f1c0`, blit A `0x1020190a` reads glyphs at `0x818033a0` inside the
decoded atlas — while the CPU writes the same memory at `0xc1xxxxxx` and the display controller is given the physical
address.  The emulator's memory had no such alias, so every read through the window returned zeros.  `fr_emu.Mem.ALIAS_80`
(opt-in, `P3NTAX_RAM_ALIAS=1`) maps `0x80000000..0x8fffffff` onto the `0xc0000000..` overlay (RECONSTRUCTED: the uncached
window of the same SDRAM).  Run `_m33c` (271 s, no fault, startup unchanged: result 1, 231 exchanges, 0 errors): **plane
A at t 31 375 643 shows the firmware's own screen 0x12** — the mode letter "P", the RAW / RAW+ icons, the green-button
→ P assignment, "AF --", the front/rear dial icons with Tv / Av — 31 719 pixels of index 0, 10 240 of 0x7c, 5 041 / 3 001 /
1 126 of indexes 21 / 46 / 70 on the 0x7f background (`K5II_M33_first_rendered_shooting_screen*.png`).  `icon_get_bitmap`
(`0x1040512c`, 49 calls) runs stage 1 into the staging area `0xc0fbc980`, posts the stage-2 job (mailbox 11, task 15) and
waits for its flag (`0x104053cc`); the widget drawer (`0x101fbdf6`, 137 calls) then blits the cache slot.

**Item 2 — the palette.**  The LUT bank `0x40040400` was fully programmed by the firmware before the first copy to plane A
(256 entries; writers `0x1061f14c/164/17a/18c/19e`, `0x1069b2b2`); the indexes in use decode (M17 YCbCr+alpha rule) to
0x7f = (254, 0, 254, alpha 0) transparent, 0 = opaque black, 0x7c = (75, 77, 76), 21 = (228, 230, 229), 46 = (188, 190, 189),
70 = (152, 154, 153): a white-on-black status display with grey rules — the `_black.png` renders composite it over black,
the `_rgb.png` keep the alpha.  Screen 0x1b (t 36 825 573) still shows only its 398×48 black box: its text, if any, is
drawn after the copy or by a path not yet followed (M34).

## 20. M34 — the power-on picture sequence, scripted key presses, and where the MENU key must go (EXECUTED)

**Item 1 — the sequence.**  With the M33 pipeline (2D engine, icon decoder, RAM alias, 500-ms switch reports) plane A is
copied twice before the auto power-off: t 31 375 643 = screen 0x12, the mode-P guide display with icons and text; t 36.8 M
= screen 0x1b, a 398×48 black box at (120,128) and nothing else — its text is drawn by none of the blits that reached the
compose buffer (UNKNOWN).  Screen 0xab (alarm 23 after 30 s, again after 15 s) produces no copy to plane A.  The idle virtual
clock jumps to the next deadline whenever every task waits, so the camera's one minute passes in ~5 M instructions and
the firmware powers itself off at t ≈ 37 M; any experiment must act between 31.4 M and 36.9 M.

**Sub-CPU model correction.**  A queued report was announced only at the next request edge (M26's design for
unsolicited messages), so a scripted switch image waited for a firmware-initiated exchange — in run `_m34k0x18` the press
reached the input record 0.5 s late and the release 4 s late, and only 10 of the 500-ms reports were delivered per run.
`SubCpuModel.post` now raises the attention line at once when the link is idle (`req_high` false): 71 reports per run,
231 exchanges, no CPUCOM error.  `P3NTAX_KEY_SCRIPT="t:code[+code];t:idle"` (`switch_script`) reports an image with the
key bits of table `0x1077bf18` cleared from instruction count t on; codes ≥ 0x2c are GPIO lever pins (M27) and are
rejected.

**Item 2 — a key press end to end (EXECUTED, 21 button codes).**  Press at t ≈ 32.5 M (one or three reports), release:
the sub-CPU model delivers the image (store index 18), the input task rebuilds the 17-byte image (byte 3 bit 0 clear for
code 0x11 …), builds a record and calls the controller's key handler `0x105e562e`; the handler's gate `0x105e5ee8` is
open (UI stack empty, `ctrl+0x128` == 2), switch 0x1e reads released, the auto power-off predicate finds the timer not
expired and **restarts alarm 22**; the record is dispatched to UI-stack element **A[1] = the display manager** (accept
`vt+0x28` → push `vt+0x34` = `0x102aeff8`, which stores the levels of keys 0, 1, 5 and 0x18/0x25 in `+0x380/+0x381/+0x385/
+0x382` and bumps the settle stage) and to **B[3]**, whose getter returns nothing: factory-B case 3 (`0x105e3ca8`) only
looks up an existing object at `stack+0x14+12`, and B objects are created by the other cases (0, 1, 2, 4 → `0x105e3bd8`:
the UI session — A0..A3 and `0x106098f8`), which the normal branch never runs (start-all `0x105e46fa` belongs to results
0/2/3).  Result for the 21 codes 0x00, 0x01, 0x05–0x07, 0x09, 0x0a, 0x11–0x18, 0x21, 0x22, 0x25, 0x26, 0x28, 0x29: no
transition, no task, no new screen — except **keys 0x00 and 0x05**, after which the display re-opens screen 0x1b instead of
the second 0xab (a display wake: shutter half-press / AF button, INFERRED) and no further copy to plane A occurs.  The
controller's own key-to-mode logic (`0x105e8da0..`) tests only code 0x2d (the play lever, GPIO).  The MENU code is
therefore not identifiable from the shooting screen in this state: the menu is the UI session (A0 = `0x10348e90`,
A2 = screen manager `0x1060c428`, tasks 62..73 in the result-0 branch), started by the type-3 transition
(`[3, 0x50000]`), which the controller's information listener (interface `+4` slot 0x1c = `0x105e5504` → mapper
`0x105e83a2`: 0x40000/0x40002/0x40003/0x50000..0x50002) turns into a request; in `_m28p` the UI task 66 made that call,
in the normal branch nobody does (the display manager's bit-7 path `0x101f37f4` posts 0x50000 only as an exit signal).
Where the shooting screen's MENU handling lives — the display manager's screens, the input task's UI base
(`0x1022f2b8` posts `0x01120054` to the manager on every key), or a listener that is created only after a subsystem we do
not model reports ready — is the M35 question; the direct experiment is to issue the UI-session request as a host step
at a kernel boundary and watch the firmware build and draw the menu.
## 21. M35 — the UI-session request as a host step, the mode-code table, and the display manager's exit path (EXECUTED + STATIC)

**Item 1 — the host issues the UI-session request (EXECUTED, runs `_m35a..i`).**  At a kernel boundary at t ≥ 32.2 M
(after screen 0x1b) the harness calls the controller's information listener `0x105e5504(ctrl, id=0x50000, value)` once
(`p3ntax_m35.py`, `h.boundary_actions`; the listener dispatches on the information id, so the first attempt with the
class in r5 returned after 22 instructions).  Everything after the call is firmware: the mapper `0x105e83a2` turns the
value into a record, `0x105e5e48` posts it, the dispatcher consumes `[3, 0x50000]` (task 59, 32.37 M), the display manager
is told to show screen 0 (36.35 M), the screen manager opens (`0x1060c428`, 36.64 M), tasks 62..73 are created (the UI
session: A0..A3 + `0x106098f8`), and the session task 66 runs SHOW `0x1060c212` with mode `*(session+8)` = 0 at 37.5 M.
After SHOW the session task loops in 35 ms delays (`dly_tsk 35`), sends to mailbox 22 (the 2D engine) and waits on
flag 66 (2D completion) — it is drawing — but in `_m35g` the next periodic switch report (39.2 M, a host-model artifact:
every 500 ms) reached the input task, whose key record made the controller request `[1, 0x30001]` (shooting) again; the
compose buffer at the end of that run holds the re-composed mode-P guide display, not the session's drawing.  Values
0x40000, 0x40002 and 0x40003 behave identically, and the static reason is in the mapper (below): the low half of a
class-4 value is discarded.

**The mode-code table (STATIC, ROM `0x1071a860..0x1071a9b0`).**  The words the mapper compares against are a table of
mode codes: class 2 `0x20000..0x20020`, class 3 `0x30000..0x30021` (the display-manager modes: `0x30001` shooting,
`0x3000a` initial setup, M27/M28), class 4 `0x40000..0x40006`, class 5 `0x50000..0x50005`; the mask word `0x1071a9b0`
= `0xffff0000`.  The mapper `0x105e83a2(mapper, record, value)` masks the value to its class (`r11 = value & 0xffff0000`)
and builds the record: class 2 → `record+4 = value`, `0x105e84b8`; class 3 → `record+4 = value`, `0x105e8616` (the
`[1, 0x3000x]` display-manager transitions); class 4 → `0x105e87d4(…, 1)`: `record+0 = 3`, `record+4 = *(0x1071a998)` =
`0x50000` — the value's low half is **not** stored, so every class-4 value produces `[3, 0x50000]`; the following
compares of the *masked* class with `0x40002`/`0x40003` can never match (dead code or a compiler artifact — the M34
reading "0x40002 → type 1, 0x40003 → type 4" described unreachable branches); class 5 → if value == `0x50002`:
`record+0x2c = 1, +0x30 = 4`; if `0x50003`: `+0x2c = 1, +0x30 = 1`; then `record+4 = value`, `0x105e87d4(…, 0)` (type 3).
In the handler `0x105e66fa`, a record with `+0x2c != 0` goes to `0x105e5f1c(ctrl, 1)`, which posts the static stop record
`0xc0231f80 = [1, 0]`; a record without it goes to `0x105e5e48` (post as is).

**Item 2 — where the display manager requests the next mode (EXECUTED in `_m35f`, STATIC for the rest).**  In the
result-0 branch (Language screen, `P3NTAX_MARKERS=`), 100 k instructions after the screen is composed (33.71 M) the
display manager (task 58) calls `0x102b1572(dm, reason)` — a virtual method (vtable `0x10719a10` slot 33 / `0x10719e40`
slot 2): unless the screen already exited (`+0x75`), it computes the **exit value** with `0x102b1f84(dm, reason)` and
stores it at `dm+0x90` (or 0 when no key level is latched in `+0x380/+0x381/+0x382` and the reason is not 0x17/0x19), sets
`+0x75 = 1` and raises event bit 7 of the manager's flag; the bit-7 handler (`0x102b043c`) then calls `exit_signal
0x101f37f4(dm, *(dm+0x90))`, which posts information `0x50000` with that value to the controller's listener (`0x105e5504`
← `0x101f3ddc` path).  In `_m35f` the value was **`0x50002`** → class 5 → `0x105e5f1c(ctrl, 1)` → stop record `[1, 0]`
(dispatcher `0x105e5072`, 33.81 M) → screen 0 → the firmware creates the UI session itself and SHOWs it with mode 0 at
36.29 M — the same end state as the host request in the normal branch.  So `[1, 0]`, read since M29/M31 as "power-off",
is the hand-over from a display-manager mode to the UI session (the auto power-off timer, with its timeout forced to 0 by
the `P3NTAX_AUTO_OFF_OFF` step, returned "not expired" — `0x105d1a3c` returns 0 when `+0x14 ≤ 0`).  `0x102b1f84` selects
the value from the class-2 table `0x1071a864` by screen-id predicates (`0x102b2eb0/0x102b2ef6/0x102b2ee8/0x102b2eda/
0x102b2ecc`) for the normal screens and via `0x102b20a2` for reason 1; in the M34 MENU-press run (`_m34t0x12`) the
method `0x102b1474` ran but `0x102b1572` did not — the shooting screen never reached the exit decision on any of the 21
button codes.

**The session draws the version screen (EXECUTED, `_m35h`, `_m35h2`).**  With the periodic switch reports stopped at
the request (`P3NTAX_SWITCH_STOP_T`, a host-model knob: the 500 ms report was the M32 hypothesis that kept the M31 settle
loop alive, and after the request it only produces key records) nothing follows `[3, 0x50000]`: the display manager is
told to show screen 0 (36.31 M), the screen manager opens (36.60 M), tasks 62..73 are created, the session task 66 receives
the runner's go signal (flag 112 bit 2 — a RECONSTRUCTED host step inherited from M21; the firmware's own go for task 66
did not come within the run) and runs SHOW with mode `*(session+8)` = 0 (37.47 M).  The session then clears plane B
(2D fill 0x7f, 38.3 M), draws **"PENTAX K-5 II / VER:1.04"** into plane B `0xc1c9a400` with the glyph renderer
`0x104837da..` (5 262 black and 4 466 white pixels; `K5II_M35_version_screen_ui_session.png`), clears the compose sets and
copies compose set `0xc1aa9600` to `0xc1b64e00` (39.25 M), and waits on its flag 113 (bits 0–2: exit request / key
event) — the kernel is then idle without a deadline (`_m35h` ended at 39.5 M).  SHOW's open-routine selection is a compare
chain on the mode (`0x1060c25c..0x1060c296`): **0 → `0x1060d1b4` (root: the version screen), 1 → `0x1060f4d8` (service
command), 2 → `0x10614224`, 3 → `0x106114f8` (Development menu)** — four modes, all of the service family; the consumer
menu is **not** a mode of this session, and the "UI session" of M34/M35 (`A0..A3 + 0x106098f8`, the latter in the
autorun/service-script module `0x10609xxx`: `autorun_load 0x10609468`, exit value 0 posted at `0x10609458/0x1060950e`)
is the service UI (version / service command / Dev menu / script), i.e. the family M8–M19 ran under the host.  This
also answers the M26/M27 backlog item "why the version screen": the session's mode word is 0 from its constructor and
nothing sets it (`0x1060d002`, the only other writer of `+8`, initialises sub-objects), so the service session opens its
root screen, the version display.  In `_m35h2` (idle clock jumped to the scripted key, `P3NTAX_KEY_SCRIPT` at 46.0 M,
key 0x12) the key record went through the controller's key handler (dispatch sites `0x105e5796/0x105e57a6/0x105e57ec`
hit a second time) and the controller requested **`[1, 0x30001]`** (46.07 M): a key in the service session returns the
camera to the shooting mode (the display manager re-composed screen 0x12 at 52.6 M and 0x1b at 55.7 M).

**Consequences for M36.**  The consumer menu must be reached through the display-manager side: its screens hand exit
values of class 2 (`0x2000x`, 33 codes → type-0 transitions) and the controller's class-3 modes (`0x3000x`, 34 codes →
type-1 `[1, 0x3000x]` transitions, of which only `0x30001` and `0x3000a` have been seen) to the controller; the mode
receive routine `0x102a9efc` is a compare chain over those codes with device-status and key-level conditions.  The direct
experiment is a sweep: request `[1, 0x3000x]` (the go path the firmware already executes for `0x30001`) for each x and
watch the composed frames; and the key-to-exit-value path `0x102b1572 → 0x102b1f84` (table `0x1071a864` by screen
predicate) is the place to trace which key makes a shooting screen exit with a class-2 value.
## 22. M36 — the consumer menu is display-manager mode 0x30011; the status screen is prepared in the standby pair and pre-empted (EXECUTED)

**The sweep (item 1).**  `p3ntax_m36.py sweep` runs the M35 pipeline once per class-3 mode code (the ROM table
`0x1071a8e8..`, 34 codes), issuing the information request `0x105e5504(ctrl, 0x50000, 0x3000x)` at 32.2 M; the mapper
builds the type-1 record `[1, 0x3000x]`, the dispatcher consumes it at 32.37 M and the display manager receives the mode
through `0x102a9efc` after it has finished composing the status screen (36.65–36.71 M; before that it shows screen 0 —
the manager's reaction to any transition arriving while it composes — and 0xab).  Two runner corrections were needed
first: the periodic switch reports must stay on (the manager's new-mode settle loop needs its pushes, M31), and the idle
clock jump must also target the next periodic report (with the auto power-off timer off nothing else has a deadline
after a screen is created; before the fix every run went idle at ≈37.3 M).  Per run the collector records the mode
receive, the screen ids picked (`0x102b01d0` / factory `0x102b1c96`), the 2D copies and the index histograms of block A,
plane A, plane B and the compose buffer.

**Result.**  Mode **`0x30011` → screen `0x1` = the consumer menu** (`K5II_M36_consumer_menu_rec_page1.png`): the Rec Mode
tab (red camera icon) with pages 1–5 (page 1 highlighted green), the playback, setup and custom tabs, the current item's
value icons (JPEG, 16M, ★★★) and the MENU hint; the item text is drawn as black boxes.  Created at 36.65 M, composed and
copied to the live pair at 40.09 M (compose set → block A Y plane `0x1d5f200`, compose buffer → plane A `0x1e1aa00`);
the manager then creates 0x1b at 40.17 M.  Mode `0x30007` → screen `0x7d`: a second menu-style frame (title tab, item
boxes, MENU-return and SHUTTER hints; `K5II_M36_screen_0x7d_mode_0x30007.png`) shown at 39.44 M.  Modes `0x30004`,
`0x30005`, `0x30008`, `0x30009` → screen `0x1e`: an overlay with the drive-mode icon and a MENU hint
(`K5II_M36_drive_overlay_mode_0x30008.png`; `0x30008` shows it at 38.10 M).  `0x30010` → `0x12` (the guide, i.e. a
shooting-like mode), `0x3000e` → `0x28`, `0x3000f` → `0x1d`, `0x3000d` → `0x1b` directly; `0x30000`, `0x30002`,
`0x30003`, `0x30006`, `0x3000c` → `0x1b` (the message screen) with no new composition.  the full table:

| mode | screen(s) after 0xab | drawn and shown (plane A) | reading |
|---|---|---|---|
| `0x30011` | `0x1` | **Rec Mode menu**, page 1 of 5, item cursor (JPEG/16M/★★★ icons) | the consumer MENU |
| `0x30012` / `0x30013` / `0x3001c` | `0x8` | **Playback menu**, page 1 (checkbox items); 0x30012 item cursor, 0x30013/0x3001c tab cursor | menu, playback tab / tab-row focus |
| `0x30007` | `0x7d` | menu-style frame: title tab, item boxes, MENU-return and SHUTTER hints | a sub-menu / confirmation page (INFERRED) |
| `0x3001e` | `0xa7` | adjustment page: slider + dial, green-button / 4-way / delete icons, MENU/OK | parameter adjust (INFERRED) |
| `0x3000b` | `0x4d` | **focal-length input** 30 / 35 / 40 with dial, MENU/OK | the no-contact-lens prompt (fits the emulated camera: no lens data) |
| `0x30004`, `0x30005`, `0x30008`, `0x30009` | `0x1e` | overlay: drive-mode icon + MENU hint (0x30008 shown at 38.10 M; 0x30004/5 text boxes only) | drive / mode-key overlay |
| `0x30010` | `0x12` | the guide display again | shooting-like mode |
| `0x3000e` | `0x28`; `0x3000f` → `0x1d`; `0x3000d` → `0x1b` | created, not composed within the run | — |
| `0x30000/2/3/6/c`, `0x3001d/1f/20/21` | `0x1b` directly | none | message screen (no new composition) |
| `0x30014..0x3001b` | `0xab` again, then `0x1b` | none | message screens |
| `0x30001` (M28), `0x3000a` (M27) | `0x12` guide / Language | shooting / initial setup | known |

Every mode's run also prepared the status screen in the standby pair (block A dump = status screen) unless the new
screen reused it.


**Why the menu text is missing (STATIC lead, M37).**  The Language screen (`_m35f`) rendered its text through
`0x101fb9ba → 0x101fbe58 → 0x101fc50a …` and the glyph element method `0x10200538` (vtable `0x1070e6e4` slot 2), after the
settings getters `0x1048e35a/0x1048e41c`; in the menu run `ui_set_text 0x101f756e` and the widget drawer `0x101fbdf6` ran
but `0x101fbe58` was never reached, so the text widgets keep their box backgrounds.  The branch that selects the text
draw lies in `0x101fb9ba` before its call at `0x101fbb32`.

**The status screen's display path (item 2): a page flip, undone at once (EXECUTED, `_m36n1`).**  Block A's layer-0
register set (`0x40040010` control, `+0x12` format 0x83, `+0x18/+0x1c/+0x20` Y/Cb/Cr bases, `+0x24/+0x26` pitches 640/320,
`+0x28` apply) has no fourth plane base; `0xc1dcfa00` (Cr + 320×240) is the 640×480 index buffer that precedes plane A's
base `0x1e1aa00` (`0x400400c8`).  The firmware keeps two buffer sets: the **live pair** (YCbCr `0x1d5f200/0x1daa200/
0x1dbce00`, plane A `0x1e1aa00`, block B `0x1bd5600..`, plane B `0x1c9a400`) and the **standby pair** (`0x1ceea00/
0x1d39a00/0x1d4c600`, `0x1dcfa00`, `0x1b64e00..`, `0x1c45e00`).  Showing a screen means copying the compose set into
one pair with the 2D engine and then programming **the controller's base registers to that pair** (the display server,
`0x1069ca6e..0x1069cbfa`), followed by the apply write `0x40040028 = 0x80000000` (the manager, `0x1069cd58`).  The
guide 0x12 was copied into the live pair and the registers already pointed there (31.36 M).  The status screen was
copied into the standby pair (36.29 M) and at **36.2958 M the server flipped the registers to it** (layer 0 Y/Cb/Cr ←
standby set, plane A ← `0x1dcfa00`, block B / plane B ← their standby buffers) — the status screen was presented.
At **36.3129 M the manager wrote 0 to both apply registers** (blanking: the "screen 0" step), the server set the
per-plane masks (`0x4004003a/0x40040068/0x400400f8/0x400400a8` …), and at 36.81 M it programmed the live pair back for
0xab, which the manager applied (`0x80000000`, 36.8128 M); at 36.92 M the driver re-ran its "on" sequence (masks
cleared, layer 0 `0x4100`, plane A `0x4000`).  M34/M35 missed the flip because the register-write record was capped at
60 writes per task and the M32 "plane A snapshot" fired only on 2D copies into `0x1e1aa00`; the timed, uncapped
controller log (`h.lcd_ctrl_log`, LUT banks excluded) and the apply observer (`h.on_apply`: snapshot of the buffer the
plane A base points at on every apply, `m36_display{tag}_{n}.png`) are the M36 fixes.  The status screen is therefore
shown for ≈17 k instructions and replaced by the 0xab message screen; INFERRED: 0x1b/0xab are warning screens (no lens /
card state in the emulated camera) whose text is not rendered, and the manager's choice between them and the status
screen (compare chain in `0x102a9efc`, device status `+0x374`, key levels) is the M37 question.  The device task 45's
wait on flag 62 bit 1 and task 60 (an event-loop service for requests `0x01150001..0x0115000b`) are unrelated to the
hand-over.

**The apply observer (EXECUTED, `_m36n2`).**  Snapshotting the buffer the plane A base register points at on every
write of the apply register `0x40040028` gives the frames the panel is told to present: 2.81 M (init, base 0),
28.97 M (`0x1c45e00`, black), 29.39 M (`0x1dcfa00`, black), **31.37 M (`0x1e1aa00`: the guide display)**, 36.31 M
(**apply = 0** while the registers point at the standby pair `0x1dcfa00` / Y `0x1ceea00` — the status screen's buffers,
programmed 17 k instructions earlier, are blanked instead of presented), 36.81 M and 36.92 M (`0x1e1aa00`: the 0xab
message box).  Whether programming the base registers presents a frame immediately or only on the apply bit is UNKNOWN
(no controller documentation); in both readings the status screen is on the panel for at most ≈17 k instructions
before the manager blanks and the message screen takes over.

## 23. M37 — the menu text: the UI font atlas is a three-level image and the glyph blit expects it scaled (EXECUTED + RECONSTRUCTED)

**The component model (EXECUTED, `_m37a/b`).**  The UI framework builds a screen from a ROM **component table**
(records of 0x14 bytes: id, type 1..28, flags, visibility word, x/y) through the factory `0x101fb9ba` (lookup by id in
the registry `0xc000a294`, switch on the type through the jump table `0x106f37fc`; its two assert strings
`0x106f3784/0x106f37c4` read "creating a component with an unregistered id / of an unrecognised type").  Type 1/2 =
icon (vtable `0x106f4090`, draw `0x1020273a`), 3 = panel (`0x106f3c0c`, `0x101ff358`), **4 = text** (`0x106f3e64`,
draw `0x10200538`, inline C string at +0x2c, scale percentages +0x2e/+0x30), 5/6 = **list** (`0x106f4114`, draw
`0x10203a28`), 7, 8, 24 = further widgets (never drawn in any run).  A component is drawn by `0x101f8f88` → `0x101fcf14`
(surface lookup, then vtable slot +0x1c) only when its node byte +0x18 (visible) is set.  The menu screen 0x1 creates
91 components (46 of them text) at 36.67 M; **all 46 text components keep an empty string** and are never drawn — the
M36 lead ("the text draw `0x101fbe58` is not reached") was a misreading: `0x101fbe58` is the text *creator*, which
runs 46 times, and the menu's item labels do not go through text components at all.

**Where the labels are drawn (EXECUTED, `_m37c`).**  The list component's draw `0x10203a28` calls the string renderer
`0x102012f2(ctx 0xc0473140, request)` — request = {string pointer, x, y, surface `0xc1b19e00`, pitch 640, height 480,
flags +0x1b} — which draws one glyph at a time through `0x10201810` (font singleton `0xc006d5b0` via `0x106a1d7c`,
glyph lookup `0x106a1ef6`) and the **glyph blit `0x1020190a(surface, descriptor, src, dst)`** (98 blits per run, all
from `0x102018f6`).  The descriptor's +4 field is the **glyph index** (cell = ASCII − 13; the blit's source address is
atlas + (index − 4) × 2304) and the blit's pixel rule is: source byte `0x7f` → skip (transparent), `0xff` → colour
(descriptor +0xe, 0xff in every blit = LUT index 255, the text colour), anything else → outline colour (descriptor +0xf
? 1 : 0, i.e. 0).  **The decoded atlas holds the values 0, 1 and 2** (blit source histograms 1 ≈ 70 %, 0 ≈ 15 %, 2 ≈
15 %), so every pixel of every glyph cell fell into the "anything else" branch and was painted index 0 — the black
boxes of M33–M36 are the glyph cells, painted outline-colour from edge to edge.

**The atlas (EXECUTED offline + RECONSTRUCTED scaling).**  The glyph-code tables at `0x101f3400` (codes 0, 0x8000,
0xc000, 0xe000, 0xe800, 0xf000, 0xf800, 0xfc00, 0xfe00; lengths 1, 2, 3, 5, 5, 5, 6, 7, 7) are followed by the atlas
descriptor: ROM source `0x101b4f8c`, stage-1 length `0x10aa2` (68 258 bytes), pixel count `0x6ae00` (437 760).
`p3ntax_icon_codec.decode_atlas` runs both codec stages on it offline: 546 058 bits consumed — exactly the unit's job
in every run since M33 — and the result is **the camera's UI font: 190 cells of 48×48, three levels** (1 =
background, 2 = glyph body, 0 = outline; `K5II_M37_ui_font_atlas.png`: CJK/Korean/Cyrillic headings, ASCII 0x20..0x7e,
Latin-1 and Latin-2 accented letters).  The decoder is therefore right; what differs is the unit's **output mapping
for this job**: the font job (and 13 of the icon jobs) are started with control register `0x40090002 = 0x40a8`, the
other icon jobs with `0x4028` — **bit 7** distinguishes them (run `_m37d`, per-job register record).  The model now
scales the decoded value v → v·255/2 (0 → 0x00, 1 → 0x7f, 2 → 0xff) when bit 7 is set (`DisplayUnitModel.perform_copy`,
mode `decode+scale3`, `P3NTAX_UNIT_NO_SCALE=1` disables it): RECONSTRUCTED from the blit's expectations, not from
documentation — a two-bit-per-pixel output mode of the unit is the reading.

**Result (EXECUTED, `_m37e2` menu, `_m37f2` mode 0x3001e).**  With the scaled atlas the glyph blits read 0x7f / 0x00 /
0xff and the firmware's own screens render with their text: the **Rec Mode menu page 1** (`K5II_M37_menu_rec_page1_text.png`:
"File Format JPEG", "JPEG Recorded Pixels 16M", "JPEG Quality ★★★", "AF Settings", "Lens Correction" greyed — the
no-contact lens —, "MENU Exit"), the **guide display** at 31.29 M ("P  Program / Automatic Exposure", RAW / RAW+, green
button → P, "AF --", Tv / Av; `K5II_M37_guide_display_text.png`), the **status screen** composed in block A (mode P, MF,
"ISO 0", the EV scale −5..+5, drive / AWB / custom-image icons, "AUTO 11", JPEG 16M ★★★, "[----]";
`K5II_M37_status_screen_text.png`) and the screen the user asked about — mode `0x3001e` → screen `0xa7` is the
**Destination Name** editor of the world-time setting ("Destination Name", "Finish", "Delete One Character", "MENU
Cancel", "OK Enter"; `K5II_M37_destination_name_screen_0xa7.png`), not an adjustment page as M36 inferred.  Its
character strip is still empty (the row of selectable characters inside the blue box) — drawn by a path that did not run
or from a second font: the M38 item.  Plane A's index histogram with text: 152 (background), 0, 255 (text), 94, 21.
Test R32 (offline atlas decode) and R33 (rendered menu text).  Everything else in the pipeline is unchanged; the
standard run was re-run after the model change (opt-in models only; exit 0).

## 24. M38 — keys do not move the display manager's menu; the four-way pad is five GPIO pins; the strip's children fail the draw gate (EXECUTED)

Items 1–2 of `K5II_M38_RESEARCH_BACKLOG.md`; tool `p3ntax_m38.py` (instrumentation on top of `p3ntax_m37.py`; the host
steps are those of `p3ntax_m35.py`); report `K5II_M38_REPORT.md`.

**Scripted keys, three wrong turns before the right one.**  (1) A 0.7 M-instruction press (`_m38k*`) fell between two
switch reports: with `INSNS_PER_TICK` = 20 000 the 500 ms report period is 10 M instructions (records at 40.0, 44.8, 53.6,
62.3, 71.1 M).  (2) Held across two reports (`_m38h*`, `_m38j*`) the record's image still showed the key released.  The
report model's debug trace (`P3NTAX_DEBUG_PERIODIC`, now also printing the image and the delivered chunk) proved the model
posts and delivers the pressed byte (report #10 at 44.8 M: byte 3 = 0xfd in message 0x41, chunk 0).  (3) The M31 extractor
read the record's image from +8; the image starts at **record + 4** (byte 11 = 0xfb lever pins, 12 = 0x0f, 13 = 0x08), so
earlier reports of "byte 3" were image byte 7.  With the image read at +4 (`_m38v12`): byte 3 = 0xff during the hold —
the input task's builder `0x104b7cee` **overwrites** the sub-CPU bits of the four-way pad and key 6 with the five
main-CPU pins of GPIO 0x5a0 (M27's inference).  A GPIO script (`ResetHwModel.gpio_script`, `P3NTAX_KEY_SCRIPT` codes
0x06/0x11..0x14) gives, EXECUTED (`_m38g06..g14`): bit 0 low → record byte 0 bit 6 clear (key 0x06), bit 1 → byte 3 bit 3
(0x14), bit 2 → byte 3 bit 2 (0x13), bit 3 → byte 3 bit 1 (0x12), bit 4 → byte 3 bit 0 (0x11).  The M34 "21 codes" sweep
therefore never pressed these five.

**The Rec Mode menu does not react** (mode 0x30011, each of the five keys held across the 44.8 M and 53.6 M reports,
`_m38g*`, `_m38x12`): the controller's key handler runs (gate open, alarm restarted), the display manager's push
`0x102aeff8` stores the levels of keys 0, 1, 5, 0x18/0x25 at +0x380.. and consults the menu mode object (vtable
`0x1070aff8`, slots +0xf8/+0x110 = `0x10204632`/`0x1020463e`); no transition, no exit signal, no screen, no draw, no
present.  The widgets have no key methods (list `0x106f4114`, text `0x106f3e64`, icon `0x106f4090`, panel `0x106f3c0c`:
16–20 vtable entries of 8 bytes — adjust halfword + function; draw at +0x18/+0x1c).  Navigation is the UI session's.

**The firmware creates the UI session itself in the normal branch.**  In the Destination Name editor (mode 0x3001e,
screen 0xa7) the first switch report after the present (40.03 M) makes the manager compute exit value 0x18
(`0x102b1f84` from `0x102b1572`, which tests the stored key levels) and signal `0x20000` (class 2) → transition request
→ `[0, 0x20000]` (task 59, 40.06 M) → factory-B case 0 (`0x105e3ad2`, 40.39 M) → tasks 62..67.  (In the menu the same
value 0x18 is computed and screen 0 created, but no exit signal follows.)  The session: tasks 62/63/65 wait on flags
104/105/110 for any bit, 64 on flag 109 pattern 0x7b, 66/67 on mailboxes 40/41 — event-driven, **not** gated by M35's go
pattern (`P3NTAX_SESSION_GO` found nothing waiting for bit 1).  Task 64 builds components (groups 0x301/0x30d/0x32e,
8.8 M instructions), sets status strings ("-", "K", "|", "0") and, on the 49.30 M key record, has the display server
draw **"No card in the camera"** (list widget `0x10203a28` → `0x102012f2`, surface 0xc1b19e00, 49.38 M; no `dm: set mode`,
never presented — the apply stays 0 after the editor's exit).  With a key held across the 58.4 M report (`_m38f*`,
`_m38go12`) task 64 wakes (woken by task 2), runs ≈ 20 k instructions and blocks again: the session consumes the record
and changes nothing in the no-card state.

**The character strip.**  The factory's registry (`0xc000a294`) is a list of group tables (iterator `0x10481c9a`:
element = *(node − 4), from *(registry + 4) to *(registry)); a group is picked by id & 0xffff0000 and scanned in records of
0x14 bytes (id, type, +8, +0xc, x/y) until id 0 — 2449 of 2554 creations resolve (105 "unregistered" ids).  The editor
build (36.57 M, group 0x1b8) registers **63 type-25 components `0x1b80087..0x1b800c5`** whose record word +8 points into
the ROM table `0x10771104` of one-character strings ("A".."Z", "0".."9", `. , ( ) [ ] < > @ - _ / : ; ! ? * # space + = $
% ' " { }`), 62 type-7 and 62 type-3 components at (36, 52) (the name field's cells) and `ui_set_text` with the 63
characters.  Type 25: creator `0x101fc34c` → `0x101fc6ac` (icon-class object, vtable `0x106f4090`) + `0x10431b4c` (row
node, 0x50 bytes, vtable `0x10759a5c`, 47 entries) + `0x10431c10`; the row vtable replaces draw-one (+0x128) with
`0x1040c5e4`, which walks the row's child list (+0x2c/+0x30), lays the children out (alignment +0x48 = 1 centre / 2
right, width +0x54 = 32, mode +0x58) and calls each child's draw-one.  EXECUTED (`_m38s5..s11`): all 63 rows are drawn at
39.59 M (task 2), each visits its one type-20 child (node vtable `0x106f1fac`, owner set, id 0, visible), and every child
fails the gate in draw-one `0x101f8f88`: slot +0x150 = `0x101f9028` → `0x1061bb62(component, mask)` = (component word 0 =
0xffffffff) & *mask ≠ 0, where mask = `0x101fd162(owner)` = `0x1061b9a2(*(owner + 0x24))` — the **owner's** surface
binding (FR delay slots: `0x101f9028` passes *(node) = the owner to `0x101fd162` and node + 0x1c = the component to the
gate).  The children's owner is their row component, and the rows are never bound: the row's own draw-one `0x1040c5e4`
does not run the binding draw `0x101fcf14` (which stores the display server's surface at component + 0x24 — byte +0x1c
selects *(server + 0xbc) or *(server + 0xb8), both created in `0x104ad92a`) and nothing else draws the rows in this run
(the 85 `0x101fcf14` entries are the icons, panels, lists and two others; the components' own +0x24 / +8 are 0 for every
node at the gate, drawn or not — the gate is decided by the owner).  The 12 icons, 6 panels and 6 lists have the screen as
owner and pass.  INFERRED: the editor's content update — the current name, the active character, the cursor, done by the
UI session's editor logic — is what binds and redraws the strip rows; without the session the strip stays unbound.  Hence
both items end at the session.

**Also:** node header = owner (+0), id (+4), visible (+0x18), component object (+0x1c, word 0 = layer mask), node-class
vtable (+0x28).  `K5II_M39_RESEARCH_BACKLOG.md`: a card in the emulated camera (M19's virtual FAT16 image through the media
service, ported to the RTOS pipeline), then the session's screens.  Tests R34a (GPIO key in the record) and R34b (strip
rows and the gate); suite 73/73; standard regression re-run after the runner/model changes (opt-in models and the key
script only; exit 0).

## 25. M39 — a card in the emulated camera: the firmware mounts it, names its screens, and the MENU key opens the menus (EXECUTED)

Items 1, 2 and 4 of `K5II_M39_RESEARCH_BACKLOG.md`; tool `p3ntax_m39.py` on top of `p3ntax_m38.py`; report
`K5II_M39_REPORT.md`.

**The card.**  M19's host-side card (`p3ntax_vcard.VirtualCard`: a FAT16 image behind the media-service object, registry
id 0xb0, every slot a trap) is registered with the firmware's registry wrapper `0x101f3daa(obj, 0xb0)` in a new runner hook
between the 40 init routines and the boot task (`h.pre_boot`; RECONSTRUCTED: in the camera the card-mount module
`0x104a5018` registers the object after the SD host controller identifies a card).  The object lives at 0xc3ff0000 (M19's
host heap 0xc0400000 is inside the firmware's statics); the image is a sparse writable FAT16 built by
`build_sparse_fat16` (default 2 000 000 sectors, 32 per cluster).  Everything after the registration is firmware: the
storage init `0x106c1d32` (one hit, in the boot task) looks the id up and calls the attach slot (interface 3, +0x18); task
5's mount command (`0x10592b0e`: wait for the card event, ready, FS mount `0x106c18d4`, slot +0x60, volume checks) reads
the boot sector, FAT 1 (64 sectors from LBA 1), FAT 2 (LBA 65), the root directory (129, 193, 246) and the first data
cluster (523) — 23 reads, no writes.  Three wrong turns on the way: (1) buffers arrive in the uncached window
0x80000000.. (the copy must land at +0x40000000: the first run re-read LBA 0 twenty-one times), (2) the volume driver's
retry path `0x106bf0e2` uses slots the M19 run never touched — +0x60 and +0x68 (status queries: nonzero aborts), +0x90
(prepare: nonzero proceeds) and a **second read entry +0x40** with the +0x48 contract (lba, count, buf) — all taken from
their call sites, (3) slots +0x30 (FS wrapper `0x106c1aae`, task 5's reset handler) and +0x80 (a listener registration
from `0x105f2756`) stay unimplemented (answered 0, recorded; semantics UNKNOWN).  Results: an 8 MB card (one sector per
cluster) gives screen 0x1a **"Memory card full"** at 31.1 M; the 1 GB card gives the normal power-on (guide display,
screen 0x12 at 32.6 M), the editor request, the editor's exit, the firmware-created session (M38) and **"No image"** at
48.0 M instead of "No card in the camera"; the standard regression is unchanged (the hook is inert without `pre_boot`).

**The session's screens (item 2).**  The "No image" compose is complete — 2D fills and copies at 48.03 M, the controller's
base registers programmed by task 2 at 48.17 M — but no apply follows, so the observer never sees it presented; a run to
118 M instructions shows no self-initiated apply.  The apply write (`0x40040028` bit 31) is one routine `0x1069cd32`,
reached from the display server's `0x104a8f0e` / `0x104a8ff4` / `0x104ad4a6`: the display manager calls the last after
each of its presents, the service session's screens call `0x1060c730/0x1060c742`, and the consumer session's A0 has the
call at `0x1034baa2` behind state bytes of its object that do not hold here (STATIC; which state is UNKNOWN).  The compose
is shown as soon as any manager screen applies: the S1 press at 56.9 M presents it at 57.47 M.

**Keys in the session (item 4).**  Each of the 21 button codes held across the 56.9 M report while the session shows "No
image" (`_m39k*`): **0x07 = MENU** — the session signals `0x30012`, the display manager draws screen 0x8, the **playback
menu** (Slideshow / Quick Zoom Off / Bright/Dark Area / Auto Image Rotation / Delete All Images / MENU Exit) and presents
it at 60.2 M (`K5II_M39_playback_menu_via_MENU_key_0x07.png`); the manager exits on the next report (0x18) and the session
redraws "No image".  **0x00, 0x01, 0x05, 0x0a, 0x18** wake the shooting display: the display server signals `0x3000d`,
the manager presents the compose surface at 57.47 M and then screen 0x1b / 0x20 — the **status screen, presented on the
live plane for the first time** (P, MF, ISO 0, EV scale, AWB, JPEG 16M ★★★, AUTO 11, **[ 109 ]** remaining shots —
the firmware's own count for the 1 GB card; `K5II_M39_status_screen_presented_109_shots.png`).  **0x22** → `0x3000f`,
screen 0x1d (presented, no text: a shooting overlay).  The GPIO keys (0x06, 0x11..0x14) and 0x09, 0x15, 0x16, 0x17, 0x21,
0x25, 0x26, 0x28, 0x29 change nothing in this state (nothing to navigate).  **In shooting mode** (no editor request, no
session) the same key 0x07 opens the **Rec Mode menu** — mode 0x30011, strings at 50.3–51.4 M, presented at 51.57 M
(`K5II_M39_rec_menu_via_MENU_key_shooting_mode.png`): the firmware's own MENU path, M38's backlog item 5.

**The four-way pad named.**  With the menu gone again (the manager exits it on the next report, 51.63 M), the GPIO keys
held across the 57.0 M report in shooting mode open the direct-key screens (`_m39n11..n14`, each presented): 0x11 =
**UP** (Drive Mode, "Single Frame Shooting", icon row, OK / MENU Cancel), 0x12 = **LEFT** (Flash Mode, "Flash On"), 0x13 =
**DOWN** (Custom Image, "Bright", Check / OK / Cancel), 0x14 = **RIGHT** (White Balance, "Auto"); 0x06 (the fifth pin) does
nothing here — the OK button (INFERRED).  Every one of them is followed by screen 0xab on the next report.  The manager's
exit-on-first-report rule (0x18) is therefore the one thing between us and walking a menu page by page: M40.

**Item 3, bounded.**  The unit model records control 0x40a8, +0x04/+0x06 = 0x8000, +0x08/+0x0a = 0, +0x58/+0x5c/+0x60 = 0
for the font job and for the thirteen 0x40a8 icon jobs alike (`_m37d`); the only programmed difference is the glyph-code
table.  The simplest hardware reading is that a three-symbol table yields the three-level output 0x00/0x7f/0xff; a selector
register, if one exists, is UNKNOWN (the m26 MMIO write log is capped at 60 writes for task 15, so a per-job register dump
inside the unit model is the next step).


## 26. M40 — nothing closes the menus; the owner flag hands session-owned screens back; the consumer session ignores the pad in its base state (EXECUTED)

Items 1–4 of `K5II_M40_RESEARCH_BACKLOG.md`; tool `p3ntax_m40.py`; report `K5II_M40_REPORT.md`.

**Item 1.**  The "exit on the first switch report" of M38/M39 does not exist.  With the Rec Mode menu opened by MENU in
shooting mode (`_m40c`, `_m40f`) the exit path `0x102b1572(dm, 0x18)` runs right after the present, finds the owner flag
dm+0x78 = 0, and its getter `0x102b1f84` stores 0 at dm+0x90 (`0x102b15be`): no exit.  The `0x102b01d0` call with id 0 that
follows every present is not a screen change; the menu is still on plane A when the run ends.  The closing seen in M39 was
the periodic report model re-reporting the held key: the second pressed record (27 k instructions after the present in
`_m40b`) is a second MENU press.  Edge-triggered reports (`P3NTAX_SWITCH_STOP_T`, now also one report per GPIO 0x5a0 key
edge — hypothesis: the main-CPU pins raise their own interrupt in the camera) keep the menu open for the rest of the run.
What ends a screen is the owner flag: the manager's set-mode path sets dm+0x78 = 1 when the mode was entered through a
controller transition (`0x102aa1ae`, rp `0x102aff3c`, for the editor 0x3001e; `0x102aa15e`, rp `0x102aa150`, for the
playback menu 0x30012 requested by the session) and clears it at `0x102ad914` after the exit; the getter's code-0x18
branch returns the table value 0x20000 (`0x1071a864`) when the flag is set and otherwise asks the mode object (slot
+0x1f0) for a next screen.  Hand-back timing: editor present 38.44 M → exit 38.50 M; playback menu present 53.364 M → exit
53.367 M → apply 0 at 53.375 M → the session redraws "No image" at 54.3 M.

**Item 2.**  Manager-only menu (`_m40h`): DOWN, DOWN, OK as edges → nothing (no owner moves a cursor; M39's direct-key
screens came from the repeated-report quirk).  Session-owned playback menu (`_m40i`, `_m40j`, `_m40l`): the manager hands
back at once; the session's worker task 64 executes 251 instructions on the DOWN record (`0x10348974` / `0x10348e20` /
`0x10348cb0`: flag wait and clear) and 10 041 on MENU (`0x105ac15c` → `0x1059484e`, a message walk comparing ids against a
list → `0x10597942` → `0x1059e23e` → `0x102d20f4` → `0x105e41b4` → `0x105e5e48`, the transition request).  The session
handles MENU and ignores the pad in its base state.  Start values (`_m40v0..v8`, `P3NTAX_UI_REQUEST_VALUE` 0x20000..0x20008 →
type-0 transition): the same six-task session for all (62..65 by task 59; 66/67 by task 64 seven million instructions
later; 66/67 wait on mailboxes 40/41 nobody posts), "No image" for all, 0x20004/0x20005 draw the Slideshow settings page
(Start / Interval 3sec. / Screen Effect / Repeat Playback; 0x20005 presents it at 43.85 M after a 0x3000d wake).  M35's
twelve-task session (`[3, 0x50000]`: the screen manager, SHOW modes 0..3) is the service UI — a different object.

**Item 3.**  The consumer session's A0 state handler `0x1034b290` (the atlas splits its tail into `0x1034b92a` /
`0x1034baf2`, which hold the apply call at `0x1034baa2`; no static or PC-relative callers in 0x10300000..0x10420000 — a
vtable method) is never entered in any session run; the session's draws ("No image", the status strings) go through the
display server directly, and the compose waits for the next manager apply (M39).

**Item 4.**  Media slot +0x30 is a reset notification from task 5's reset handler `0x10592dfe` whose return is discarded
(`ldi:8 #1,r4; ret` follows the call — EXECUTED), +0x80 a listener registration from the card monitor `0x105f2702`
(callback 0x8023e2b4, 1; nonzero = accepted, INFERRED); both implemented, no unimplemented slot remains in the card runs;
no card write is reached (no capture path exists in the emulation).  Tests R36a (owner-flag writers, hand-back values, no
media traps, task-64 idle on DOWN) and R36b (menu stays); suite 77/77; standard regression unchanged (the edge-report
change is inert without a key script).

## 27. M41 — the key record's road to the consumer session (EXECUTED)

Items 1–2 of `K5II_M41_RESEARCH_BACKLOG.md`; tool `p3ntax_m41.py` (per-task function histograms inside an instruction
window); report `K5II_M41_REPORT.md`.

**The road.**  Input task 48 builds the 17-byte record (`0x104b7cee`), runs the controller's key handler (`0x105e562e`,
`0x105e5a64`) and posts the record to **mailbox 1, the display server task 2** (`snd_mbx` at 50.006 M for MENU, 56.006 M for
DOWN).  Task 2 runs the UI-stack key logic — `0x1059650e`, `0x10596d9c`, `0x10597108`, `0x10598426`, listener iteration
`0x10594bc6/0x10594bd6`, key-level getter `0x104b734a` — and **sets flag 109 bit 0 for the session's worker task 64 in both
cases** (50.040 M / 56.039 M).  What differs is the queue: for MENU an item is left in the UI stack's command list
`0xc005e65c` (walked by `0x1059484e(list, item, flags)`, a generic routine task 58 uses too), for DOWN nothing.  Task 64 on
DOWN: 251 instructions (`0x10348974`, `0x10348e20`, `0x10348cb0`, `wai_flg`/`clr_flg`).  Task 64 on MENU: 10 004 instructions —
`0x105ac15c` → the walk → `0x10597942` → `0x1059e23e` → `0x102d20f4`, which calls `0x105ac15c` on six controller objects
(`0xc0012d94 … 0xc001402c`, stride 0x3b8, argument `0x80246374`) → `snd_mbx` 39 → task 61 → the transition `[1, 0x30012]`.
`0x10598426` contains no key-code comparisons (STATIC: only `cmp #0` and one `0xe8`); its 1254 (MENU) vs 418 (DOWN)
instructions are the listener objects' virtual decisions (vtables `0x10794ec4..0x10794fbc`).  The mapping key → session
command is therefore per listener, installed by the session for its current state; in the base state (playback, empty card)
the pad produces nothing.

**After the hand-back** (`_m41c`, window 53.3–53.7 M): task 58 spends 78 k instructions (`0x106ed846` 14 k, `0x102b2ddc`, the
walk), task 59's transition consumer `0x105e4f30` resets the manager's mode (`0x102aadf8`, `0x102afadc`), task 61 1.8 k; task
64 executes nothing until it redraws "No image" at 54.3 M.  The session never enters a state that listens to the pad.

**Tasks 66/67.**  Created by task 64 at 45 921 829 (priorities 20/21; objects `0xc04bf664`/`0xc04bffa8`, stacks
0x80247400/0x80249400), immediately waiting on mailboxes 40/41, which no run posts (to 118 M).  M35's
`screen_session_task` (id 66 there, priority 14, object `0xc0473edc`, created by task 59 together with 67..73) is a different
object: the consumer session's 66/67 are INFERRED to be on-demand workers of the playback session (image/file jobs) with no
work on an empty card — not the menu controllers.  Tests R37a (MENU: task 64's chain present) and R37b (DOWN: task 64 idle,
task 2's key logic still runs); suite 79/79; no model change.

## 28. M42 — the hand-back is the manager handling the MENU record forwarded with the session's transition (EXECUTED)

Items 1–2 of `K5II_M42_RESEARCH_BACKLOG.md`; tool `p3ntax_m42.py`; report `K5II_M42_REPORT.md`.

**Item 1.**  Hooking the manager's push `0x102aeff8` shows two deliveries of the MENU press: the controller's transition
consumer, task 59, pushes a pool **copy** of the record (`0x8023e334`, image byte 0 = 0x7f) at 50 188 671 (rp `0x105e66ca`)
while consuming the session's `[1, 0x30012]` request — before the menu screen exists — and the input task 48 pushes the real
record for the release at 51 033 575.  Once the menu is presented (53.364 M), the manager processes the forwarded press: the
exit path `0x102b1572(dm, 0x18)` runs at 53 366 981 in task 24's context (`body_0x101f523e`, priority 14, object
`0xc0442fe8`), finds the owner flag set (M40), stores 0x20000 at dm+0x90 and signals the exit; task 61 → task 59
(`0x105e4f30`) resets the manager's mode (`0x102aadf8`, `0x102afadc`, apply 0 at 53.375 M) and wakes the session worker at
53 814 864; task 64 acknowledges (`set_flg 106, 4`) and requests its base screen (`set_flg 73, 0x80` at 54 248 188 → "No
image").  The session never changes state.  Whether the camera's session forwards the record the same way (and then
re-requests the menu from a controller state we do not reach) or whether a condition we do not reproduce suppresses the
forwarding is UNKNOWN.

**Item 2.**  The objects the display server's key logic `0x10598426` iterates are UI-stack elements, not key listeners:
vtables `0x1072ebc0` (slot +0x10 → `0x105957ac`: a present routine — surfaces `0x104ac138/0x104ac13e`, apply `0x104a92d0`),
`0x1072eae8` (slot +0x18 → `0x105954ee`: an element state step testing bits 2, 4, 8, 0x10, 0x20, 0x40; STATIC), `0x10794ec4`,
`0x10794b44`, `0x10794a9c`; objects `0xc04d4680`, `0xc04db370`, `0xc04db430`.  MENU costs 51 virtual calls, DOWN 15, with
the same objects.  The key specificity lies in the elements' own handlers (M34's B-element accept methods).  The "six
controllers" of M41 are 20 static records (`0xc0012d94 … 0xc001743c`, stride 0x3b8, first word of the first = `0x170280f`),
walked by `0x105ac15c(record, 0, 1, 0x80246374)` — a table operation, not objects with vtables.  Tests R38a (two pushes
of the MENU press: task 59's copy, task 48's release; the exit at 53.37 M) and R38b (the key logic's object set); suite 81/81;
no model change.

## 29. M43 — the forwarded record is the controller's own snapshot; the hand-back ignores it; the session rebuilds its base (EXECUTED)

Items 1–2 of `K5II_M43_RESEARCH_BACKLOG.md`; tool `p3ntax_m43.py`; report `K5II_M43_REPORT.md`.

**Item 1.**  While consuming a transition, task 59 builds fresh key records from the input module's current switch state —
constructor `0x104b71b2` (vtable `0x107810d4`) at `0x105e61ee` and `0x105e66aa`, filled by `0x105e5ade`, the second pushed to
the display manager at `0x105e66ca` and released with `0x104b724c` at `0x105e66d6` (`_m43a`: records `0x8023e2ec`,
`0x8023e1c8`, `0x8023e334` at 50.08–50.19 M, image 0x7f ff ff ff while MENU is held; the same pattern with all-released
images at 53.7 M for the hand-back transition).  The content is irrelevant: a MENU press released before the consumer runs
(`_m43b`: press 50.000 M, release 50.050 M, consumer at 50.249 M with an all-released image) still ends with the playback
menu handed back at 53.382 M, two thousand instructions after its present.  An owner-flagged mode is handed back on the
first switch record the manager processes after its present.  The gate byte dm+0x75 that the exit path tests first is the
manager's own latch: := 1 by the transition consumer's mode-reset routine (`0x102afb02`, task 59) at every transition, := 0
by the manager's event handler at mode entry (`0x102b05a0`, task 58), := 1 by the exit path after a hand-back (`0x102b15ca`);
never written in the manager-only MENU run, whose exit path returns 0 (`_m43c`, `_m43d`).

**Item 2.**  After the hand-back (`_m43a`, window 53.8–54.3 M) the session's worker task 64 executes 412 588 instructions:
305 394 in `0x106ed860` and 91 684 in `0x106ed846` (fill/copy of its screen buffers), the rest in `0x105a0b3a` (state word
`*(0x1059e3f4(…)+8)` compared with 6), `0x105a9bf8` (the value of `0x106ee528(…)` clamped to 8, tested ≥ 3), `0x105ac26a`
(`0x1059e238(item) == 1`, then `0x1059e22a` and list operations), the walk `0x1059484e`, `0x104974d2`, `0x104984fa`,
`0x105a9bf8`; it acknowledges with `set_flg 106, 4` and requests its base screen with `set_flg 73, 0x80` ("No image").  Task
59 spends 30 764 instructions in the consumer (`0x105e7dd0`, `0x105e4dca`).  The values seen at the decisions
(`_m43e`): only the third fires — `0x1059e238(record)` returns **2** for the records `0xc0012d94`, `0xc0018600`, `0xc00189b8`,
both at the session's first draw (45.92 M) and after the hand-back (54.26 M); the `== 1` branch (the active/menu state of a
record) is never taken; the probes at `0x105a0c3e` and `0x105a9c34` did not fire in this run (those routines were entered
through other paths in the window of `_m43a`).  The session is not in a menu state when the hand-back arrives; the MENU chain of M41
only requests the screen.  Tests R39a (short press: forwarded record released, hand-back regardless) and R39b (gate-byte
writers; none in the manager-only run); suite 83/83; no model change.

## 30. M44 — the hand-back restarts the session; the menu mode class answers "finished" with a constant (EXECUTED)

Items 1–2 of `K5II_M44_RESEARCH_BACKLOG.md`; tool `p3ntax_m44.py` (ordered function-entry trace per task and window); report
`K5II_M44_REPORT.md`.

**Correction of §29.**  The three decisions were helpers: `0x1059e238(rec) = *(rec) − 15` and `0x1059e22a(rec) = (*(rec+4)+15) & ~15`
(pool block header and size), `0x1059e3f4` an indexer into a 7 × 0x37c table, `0x106ee528` = `strlen`.  They say nothing about a
menu state.

**The session on the hand-back (`_m44a`).**  Task 64's ordered function entries start at the A0 initialiser `0x10348952`
(clears +0x61/+0x62 and its flag) → the loop entry `0x10348974` → `0x10348b62` (base screen: `0x102d2306` with the display
server's surfaces, buffer clears `0x102e672e/676a/67a0` → `0x106ed846`, bytes +0xd9/+0xda/+0x60, +0x6c) → `0x1034879e` →
playback controller `0x1050054e` / `0x10500b34` → `0x10514e06` / `0x10512c02` → `0x102d259e` → `0x105aca44` → `0x104d0814` → the
file manager's scan (`0x104963de … 0x104984fa`) → "No image".  The type-0 transition `[0, 0x20000]` that the hand-back
becomes re-enters the session from scratch; the screen object at A0+0x64 that `0x10348cb0` dispatches keys to is rebuilt.

**The MENU path (`_m44b`).**  `0x10348cb0` (dispatch to A0+0x64) → `0x102d00d4` → `0x102d4276` → `0x10348e90` → `0x103488ce` →
`exit_signal(dm, 0x30012)` → the controller's listener `0x105e5504` → mapper `0x105e8616` → request `0x105e5e48`; then
`0x10348c6e` → `0x102d20c8/01fe/0310` → `0x103486ca` → UI-stack list operations → `0x10598140/0x1059815e` → wait.  Nothing
is registered that a restart would preserve.

**The manager after the present (`_m44e`).**  Task 58: apply (`0x104a92d0` → `0x1069cd32`) → `0x1022ffe0` → `0x10594dea` → mode
compares `0x102b2e24/2e18` → `0x1021c0fa` (the mode's +0x94 word) → `0x101f4b78` → `0x10533188` → `set_flg` → `0x102b0568`
(mode entry: owner latch := 0, +0x9c := mode) → `0x102afd5c` loop → `0x102b1f40` ("presented": the mode's slot +0xb8,
`0x101f4b78`) → `0x102b0568` again → `0x102b1e4c`: the current mode's slot +0xb0 (`0x1022ffd6`: `ret 1`) and slot +0xe8
(`0x1021c102`: `ret 1`) → the exit path `0x102b1572` → getter `0x102b1f84` → `0x102b22d4` → `0x104a97c8` → `set_flg` → … →
`exit_signal(dm, 0x20000)` → `0x105e5504` → class-2 builder `0x105e84b8` → `0x105e5e48`.  `0x102b1e4c` is called from the
event handler at `0x102b01b6` when dm+0x3ac == 0.  The playback-menu mode's "finished" is therefore a constant 1 (STATIC:
slot +0xe8 of vtable `0x1070c70c`; the first word of the current object at the exit path reads `0x1070b30c` — the two layouts
are not reconciled, UNKNOWN).  Owner-flag modes: 0x30012..0x3001c (`0x1071a934..`); 0x30011 is classified into screens 1 / 4 /
6 by the state at dm+0x374 (`0x102b1bf2`, `0x104fb72a`, `0x104fb73c`) without the owner flag.  Tests R40a (MENU path
order), R40b (restart order), R40c (manager order before the exit); suite 86/86; no model change.

## 31. M45 — the hand-back is alarm 23's three-minute screen timeout, skipped by the kernel's idle fast-forward (EXECUTED)

Items 1–2 of `K5II_M45_RESEARCH_BACKLOG.md`; tool `p3ntax_m45.py`; report `K5II_M45_REPORT.md`.

**Item 1.**  The kernel trace of `_m44e` around the playback menu's present: the display manager (task 58) applies at
53.3645 M, then `sta_alm(aid 0x17, almtim 0x2bf20 = 180 000 ms)` at 53 379 745 and 53 380 906 (`0x101f4b8e`) and `set_flg(62, 4)`
for the display device task 45; the kernel, with every task blocked, advances the virtual clock to the earliest deadline
(`_advance_time`, `time` events at 53 382 170 / 53 382 280), alarm 23 fires (`0x101f4bbc`, 32 instructions) and sets the
manager's flag 91 bit 0 at 53 382 280; the manager's handler sees the event word 0x1 (`_m45a`: 0xa000, 0xa000, 0x108, 0x1,
0x80, 0x2000 in the window) and, with dm+0x3ac == 0, runs the finished-check `0x102b1e4c` → exit path at 53 382 312.  Alarm 23 is
the camera's three-minute screen timeout; every hand-back observed since M38 (the editor, the playback menu) is this timeout
expiring two to three thousand instructions after the present because the model fast-forwards idle time.  Two repairs:
(a) `Kernel.idle_limit` — the fast-forward does not pass the next scripted key: with instruction-timed keys this changes the
session's state at the key (`_m45b`: the MENU record made the manager signal `0x2001c`; no `0x30012` from the session; the
56 M GPIO edges not reported) because the session's own timers no longer fire before the key; (b) 'ms' key entries
(`P3NTAX_KEY_SCRIPT="3000ms:0x07;…"`, anchored at `P3NTAX_MS_ANCHOR_T` = 32 M): the edges were reported but as released images
(`_m45c`), because the firmware moves the kernel's time base when it sets its clock (`now` = 0x90 at 2.8 M, 0x56679ceb at 29.3
M, and 1 449 812 469 at the end of `_m45c`, earlier than at the anchor).  Both stay opt-in (the clamp applies only to 'ms'
entries); the instruction-timed script and the standard regression are unchanged.

**Item 2.**  The playback-menu mode object `0xc0459910` has the class vtable `0x1070c70c` at the presented step (53 380 906)
and at the finished-check (53 382 312); the `0x1070b30c` read in §30 was stale.  The screen factory `0x102a5e70` builds the
mode object by screen id through eight constructors (`0x102046ac` → `0x1070aff8`, `0x1020d96c` → `0x1070b5d8`, `0x102102fc` →
`0x1070b9cc`, `0x10213be0` → `0x1070bec4`, `0x10215ec2` → `0x1070c0cc`, `0x10218098` → `0x1070c2e4`, `0x1021a1ae` → `0x1070c4ec`,
`0x1021c1a4` → `0x1070c70c`, the last after a compare with 0x18); slot +0xb0 is the constant-1 `0x1022ffd6` in all eight and slot
+0xe8 the constant-1 `0x1021c102` in `0x1070c70c`: for this class "finished" means "the timeout fired".  Tests R41a (alarm
23 started after the present and expired on the fast-forward before the exit) and R41b (the mode class); suite 88/88.

## 32. M46 — a camera clock for keys and alarms; the firmware walks its own Rec Mode menu (EXECUTED)

Items 1–2 of `K5II_M46_RESEARCH_BACKLOG.md`; constraint: no host-triggered screen changes in the navigation runs
(`P3NTAX_NO_UI_REQUEST=1`, card and key script only); report `K5II_M46_REPORT.md`.

**The clock.**  `Kernel.mono` = executed instructions ÷ `INSNS_PER_TICK` + `idle_ms`, where `idle_ms` accrues at every
deadline jump of `_advance_time` and at every scripted-key jump of the runner; the firmware's RTC set (which moves
`time_base`) leaves it alone.  Key script entries in camera milliseconds (`'39000ms:0x07'`) are due when `mono` reaches the
anchor (`mono` at `P3NTAX_MS_ANCHOR_T` = 32 M instructions, the power-on completion point) plus the value; `Kernel.idle_limit`
stops the fast-forward at the next such key; the runner's idle branch jumps `time_base`, `now` and `idle_ms` together, only when
no DMA or display-unit transfer is armed (`_m46b/c`: a key jumped into the middle of the menu's present) and only after the
sub-CPU model had one evaluation at the current time (`_m46dbg2`: the press and the release were jumped over together).
`P3NTAX_EDGE_REPORTS=1` adds one message 0x41 per key change to the 500 ms images (the stop-time edge mode alone starved the
link: without periodic traffic the manager's settle never completed, `_m46d`).  The runner's parking rule now counts
instructions since the task's last block (`t.insns_at_block`, set when a task enters WAITING): in `_m46k` the display server
had 6.4 M instructions in total but had blocked 400 k earlier, and the old rule parked it at 42.07 M in the middle of the
menu draw (two strings drawn, then nothing for 70 M instructions).  Validation: DOWN at 1 500 ms → record byte 3 = 0xfb at
34.52 M → Custom Image "Bright" drawn and presented (`_m46v2`); instruction-timed scripts and the standard regression are
unchanged.

**The power-on sequence in camera time** (`_m46i`, `_m46g`): guide display presented at 3.02 s and alarm 23 = 3 000 ms
started; `create screen 0` at 6.02 s; apply 0 (blank) at 7.78 s and alarm 23 = 30 000 ms; status screen 0xab created at
37.78 s and presented at 37.83 s.  The display server's byte +0x7e is the flip-pending latch (:= 1 after an apply at
`0x104a8fe2` by task 2, := 0 at `0x104a9180` when the controller's completion arrives); its apply method `0x104a92d0(server,
flag)` presents with flag 0 only when the latch is clear and with flag 1 only when it is set — MENU at 2.25 s drew the menu
but its flag-0 apply was refused (`_m46p1`); MENU at 4.0 s (guide display) and at 8.25 s (after the blank) were ignored.

**The walk** (`_m46l`, base `_m46m`): MENU at 39 s (record 39.54 M) → the Rec Mode menu drawn 41.67–42.75 M and **presented at
42.906 M**; its alarm 23 = 180 000 ms is never reached; the post-present exit check at 42.97 M leaves the exit value 0.
DOWN (42.94 M), DOWN (46.14 M), RIGHT (49.46 M), OK (52.43 M): pressed images in the records, `create screen 0` after each,
**no apply** — and plane A at the end of the run shows **page 3 of the Rec Mode menu** (D-Range Setting / ISO AUTO Setting /
High-ISO NR / Slow Shutter Speed NR / Program Line / Color Space / RAW File Format), differing from the presented page 1 in
the box (18, 16, 566, 410).  The display manager redraws the live plane in place; the apply observer (page flips) had hidden
every in-place navigation since M40, including the pad presses of M40h.  Per key (`_m46n1..n4`): one DOWN (`_m46n1`), one RIGHT (`_m46n3`) and OK (`_m46n4`) leave plane A unchanged after the Rec Mode menu's present; two DOWNs (`_m46n2`) leave **page 3** on plane A (changed box (18,16)–(566,410)).  The reason is the display server's flip-pending latch (+0x7e, M45): the menu's present at 42.906 M is a flag-0 apply with the latch clear, and nothing in the run clears the latch afterwards (no completion is modelled for a flag-0 apply); every later page-flip apply of the walk (46.12 M, 49.45 M, 52.42 M, all flag 0 with the latch at 1) is refused by the guard of `0x104a92d0`.  The pages still reach plane A through buffer alternation: the manager draws each page into the other buffer of the live/standby pair, so an even number of redraws lands in the buffer the controller is showing (page 3 after two DOWNs), an odd number in the standby buffer (invisible on plane A).  The flip-done event that clears the latch (`0x104a9180` in `0x104a8ff4`; the display controller unit `0x40040000`, model entry (0x04, 0x06, 18, `0x10520038`)) is UNKNOWN for flag-0 applies and is M47 item 1 — it is a hardware completion, not a host screen change, and it was not modelled inside M46 to keep the navigation test free of host-triggered screen changes.
Tests R42a (camera-time DOWN → Custom Image), R42b (MENU at 39 s → menu presented, exit value 0), R42c (four pad records,
no apply, menu on plane A); suite 91/91; standard regression unchanged.

## 33. M47 — pages at every base write; the pad named by the menu; OK opens the item's dialog (EXECUTED)

`K5II_M47_REPORT.md`, `p3ntax_m47.py`.  **The +0x7e reading of §31/§32 is withdrawn.**  The atlas names `0x104a8f0e`
*display_on_impl*: with +0x7e == 0 it enables the present planes, writes each plane's apply routine with the held state
+0x9c and sets +0x7e := 1; `0x104a8ff4` reverses it (+0x7e := 0); `0x104a92d0(srv, flag)` is a hold toggle (flag 1 =
apply(…, 0) while on; flag 0 = apply(…, 1) while held; +0x9c := flag).  The apply bit `0x40040028.31` is therefore written
at display-on only.  **A page is presented by task 2 writing the base registers** after each redraw — `0x400400c2 = 0x80`,
`0x400400c8 = base` and the layer-0 / block-B / OSD sets — alternating the live and standby pairs of §19 (walk `_m46l`:
plane A 0x1e1aa00 → 0x1dcfa00 → 0x1e1aa00 → 0x1dcfa00 at 42.89 / 46.11 / 49.43 / 52.40 M, one apply at 42.906 M).  The
M36 apply observer saw display-on only; a fixed-address read of plane A sees every second page — M46's "one key invisible,
two keys page 3" entire.  ~110 k instructions after each base write the server writes `0x4004003a/0x40040068/0x400400f8/
0x400500c4 = 0x1d1d` and `0x4004083a/0x400400a8/0x400408f8 = 0xe0e` (per-frame words, meaning UNKNOWN); whether `0x400400c2`
bit 7 is a per-plane "take the new base" request is INFERRED from the sequence.

**Observer (READ-ONLY host step):** a frame per write to `0x400400c8` — buffer PNG, display-on byte, the glyph rows blitted
into the compose buffer since the previous flip, the last pressed switch record, a late-write check on the previous buffer
(never tripped after power-on; frame 0 at 30.8 M precedes its copy).

**The menu, firmware-only, camera time:** MENU at 39 s → Rec Mode 1 with the cursor on the tab number.  Key 0x13 → tab 2,
and ten presses walk Rec 2, 3, 4, 5, Playback, Set-up 1, 2, 3, 4, Custom 1 (`_m47e`); key 0x14 → Custom 4, 3, 2, 1, Set-up 4
(`_m47a`): **fourteen pages in one ring** (page table in the report §3).  Key 0x12 from the tab → "File Format" highlighted,
again → "JPEG Recorded Pixels", 0x11 → back (`_m47d`); 0x11 twice from the tab → "JPEG Quality" (wrap from the bottom, the
greyed "Lens Correction" skipped, `_m47g`); OK on the tab row → nothing (`_m47f`).  **OK on an item** opens its selection
dialog in place (File Format: JPEG / RAW / RAW+; JPEG Quality: ★★★★ / ★★★ / ★★ / ★) with "MENU Cancel / OK OK" and the
shots counter; 0x12 in the dialog moves the selection and **the counter is recomputed (109 → 192 at ★★)**; OK confirms and
the page shows ★★ (the RAM settings object changed; offline).  MENU on a page → exit value 0, screen 0, and nothing follows
(no status-screen return without a session; a further MENU or pad key draws nothing; `_m47h`, `_m47f`).  The tabs are
separate manager mode objects (Rec 1 `0xc0459090` vt `0x1070aff8`, Rec 2 `0xc04591d0` vt `0x1070b5d8`, Rec 3 `0xc0459310`).

**Pad names corrected.**  M39 named the codes with the K-30 layout; the K-5 manual (operating manual, "Using the direct
keys") gives ▲ Drive Mode, ▼ Flash Mode, ◄ White Balance, ► Custom Image, which matches M39's own direct-key screens
(0x11 Drive, 0x12 Flash, 0x13 Custom Image, 0x14 WB) and the menu (0x13 next tab, 0x14 previous tab, 0x12 down the list,
0x11 up) and M14's isUp/isDown/isRight/isLeft order: **0x11 UP, 0x12 DOWN, 0x13 RIGHT, 0x14 LEFT** (GPIO 0x5a0 bits 4, 3, 2,
1; record byte 3 bits 0, 1, 2, 3).  M14's "LEFT=0x13 RIGHT=0x14" and M39's names were slips; the M39/M46 PNG file names keep
the old labels.

**Limitation (M48 #1):** keys scheduled while a page is being drawn are delivered together right after the present (the
idle fast-forward jumps to the next scripted key while tasks wait on device completions): `_m47c/f/h` show a 43.0 s key
50 k instructions after the 41.5 s present, and the frames' `mono_ms` is inflated by the same jumps.  Page content and key
order are unaffected.  Also: Set-up 3 shows "Auto Power Off 1min." despite `P3NTAX_AUTO_OFF_OFF` (the override acts at one
lookup site; the menu reads the setting elsewhere).  Tests R43a/b/c (94/94).

## 34. Retrospective pass after M47 — what the page-flip mechanism changes in M35–M46 (EXECUTED where stated)

1. **M46 timeline.** The frame written at 7.8 s (`m47_page_*_2`) is the **status screen** (P, MF, ISO, EV scale, JPEG 16M ★★★, [109]), not a
   blank; screen 0xab (37.8 s) coincides with the display server's display-off (`0x104a9180`, +0x7e := 0) 30 s later: **0xab is the LCD-off
   state**.  M34's 0x12 → 0x1b → 0xab and M39's "keys 0x00/0x01/0x05 wake the status screen" read correctly as guide → status → LCD off → wake.
2. **+0x7e / apply bit** (§33): display ON state / display-on + hold events; pages are base-register writes.  `p3ntax_m21` now calls
   `h.on_flip(t, base)` on every plane-A base write and `p3ntax_m35` records `flips` (+ `m36_flip{tag}_{n}_black.png`) beside the old
   `displayed` list, whose label is corrected.
3. **M38–M44.** The exit on the first switch report, the hand-back, the forwarded record and the session restart were all triggered by alarm 23
   expiring at once under the idle fast-forward (M45); M38's "the menu ignores the pad" was the same timeline.  The code paths stand; the
   reports carry correction notes.
4. **Auto power-off — an environment error, not a model error.** The first M47 walks (`_m47a..h`) were launched with the variables in one
   unquoted zsh string, so `P3NTAX_NO_UI_REQUEST`, `P3NTAX_CARD_DIR` and `P3NTAX_AUTO_OFF_OFF` never reached them: the host editor
   request fired at 32.2 M, the script card was mounted, alarm 22 was re-armed with 60 000 ms at every key and the power-off followed a
   minute after the last key (`_m47h`: clock 48.9 → 108.9 s).  Rerun with the literal environment (`_m47a2..h2`, `_m47z`) every frame is
   hash-identical, Set-up 3 reads "Auto Power Off Off", alarm 22 is never armed and nothing powers off in three idle minutes.  The M35
   override therefore works; the kernel-side fallback added in this pass (sta_alm(22) refused when the knob is set; host step "auto
   power-off alarm not armed") never triggers in a clean run and stays as a labelled safety net.  Alarm events now carry `rp`.  Lesson
   recorded in memory: write the variables literally and verify them through `host_steps` after every run.
5. **Key names.** One table, `p3ntax_m21.KEY_TABLE` (code → name, GPIO bit, record byte/bit) with `KEY_BITS` / `pressed_keys`, used by
   `p3ntax_m47` and the tests; the M14 menu documents carry the correction note (0x13 RIGHT, 0x14 LEFT).
6. **Not done here (M48 #1):** holding the idle fast-forward while a device transfer is armed or a task waits on a device flag — the root of the
   piled-up keys and inflated frame times during draws.

## 35. M48 — keys on the camera clock; the two-level settings store; sub-pages, toggles and editors (EXECUTED)

`K5II_M48_REPORT.md`, `p3ntax_m48.py`.  **Timing.** In clean runs the key records land on their scripted camera times (MENU 39 000 ms,
43 000, 44 500 after the anchor `now0` = 2 367 ms at 32 M); a page costs ~160 ms of instruction time; the new `Kernel.hold_time` guard
(no idle jump while a DMA / display-unit transfer is armed) never triggered (`time_holds` 0).  The M47 "piled-up keys" row is withdrawn
(contaminated runs; absolute `mono_ms` read as script time).  With no further key the clock runs to 221.5 s and alarm 23 closes the menu.
**Settings.** The confirming OK of the JPEG Quality dialog (record 53.16 M) → 53.20 M, task 2: `0x1048e52e` (set-by-id, beside the
getter `0x1048e632`; callers `0x102e6xxx` dialog classes, `0x104fbdae`) → `0x10488c32` writes `0xc0407e24` 0 → 1.  The settings object
`0xc0405fe0` has +0xc → a master block of 0x1994 bytes and +0x14 = its working copy; `0x1048d0d6(obj, …)` copies master → working copy
byte by byte (then `0x1048d0f2`), called by the input task's `0x105ebfcc` at power-on and at every key record — so `0xc0406464`
(working copy + 0x470) turns 0 → 1 only at the next record (55.33 M).  INFERRED: the master is the working copy (+0x14) of a second
object of the same class at `0xc04079a0` (`0xc0407e24 − 0x470 = 0xc04079b4`); that object is handed to the same byte writer by tasks 45
and 58; its own master and the persistence path are UNKNOWN; no card call and no write outside RAM within 2.3 M instructions of the
confirm (wide write-watch 0xc0400000..0xc0440000: 117 writes, in the 0xc0424000 / 0xc0413000 / 0xc0405000–7000 blocks only).  Each OK
that opens or confirms a value dialog costs the virtual card exactly two ready queries (slot +0x58) and no sector traffic — the
shots recount asking the card's state (INFERRED).  Cancel writes nothing.  Checkboxes write one byte at once: Expanded Area AF `0xc040647f` (RIGHT 0 → 1, OK 1 → 0), Electronic Level
`0xc04064a4` (OK 0 → 1).  The auto power-off override works by re-patching: the refresh copies the master's 0 over `0xc0406192` at every
key, the M35 hook writes 5 back at every getter call for id 0x196 → the menu shows "Off" and alarm 22 is never armed.
**Item kinds.** OK on AF Settings → sub-page (AUTO AF Point Setting [AUTO 11], Expanded Area AF ☐ with help text; hint "MENU ↩");
Button Customization → sub-page (RAW/Fx Button, AF Button, Preview Dial, Shutter Button Half Press) → AF Button → "Enable AF" page;
Date Adjustment → editor (Date Format mm/dd/yy 24h, Date, Time, Settings complete; MENU Cancel); World Time → page (Setting the Time,
Destination New York, Hometown New York) → Destination → city editor (world map, New York, DST ☐, MENU Cancel / OK OK) redrawn at
62.06 / 62.71 / 63.21 s for one key (blinking marker, INFERRED).  MENU climbs one level per press.  Tests R45a/b/c (98/98).

## 36. M49 — one RAM master, two working copies; the power-off sequence stops at semaphore 12; the 0x46 report (EXECUTED)

`K5II_M49_REPORT.md`, `p3ntax_m49.py`.  **Settings store.**  The two objects `0xc0405fe0` (A, refreshed by the input task at every
key record, M48) and `0xc04079a0` (B, the dialogs') share the class `0x1077a644` and the master pointer +0xc → **`0xc005a790`**
(0x1994 bytes in the statics; first word = the validity marker `0xa55a5aa5`, i.e. M28's markers are the head of the settings block;
each working copy at +0x14 starts with the same word).  A dialog's OK: `0x1048e52e(B, id, value)` (set-by-id; callers `0x104fbdbe`,
the `0x102e6xxx` dialog classes) → `0x10488c32(B + 0x14, id, value)` **and** `0x10488c32(0xc005a790, id, value)`.  Ids: **JPEG
Quality 0x50** (1 = ★★; master byte `0xc005ac00`), **Expanded Area AF 0x6b** (RIGHT → 1, OK → 0; `0xc005ac1b`); layout: ids < 0x100 at
+0x420 + id, ids ≥ 0x100 at +0x108 + (id − 0x100) (0x196 → +0x19e); the mapper `0x104884e4` carries a further multiply-indexed
range (constants 0x368, 0x1b8, 5, 0x12; UNKNOWN meaning).
**Power-off (observe only).**  Auto power-off enabled, JPEG Quality changed: alarm 22 (60 000 ms, re-armed at every key) fires at
55.87 / 55.95 / 57.14 M; at the third firing the display manager (task 58) blocks on **semaphore 12** (count 0; no `sig_sem(12)` in
any run of the project; no call site loads 12 as a constant — the id is an object field); the input task posts the controller's
transition request (object `0xc0458a80`, value 0, 57.19 M); the controller sets flag 91 bit 13 and flag 89 bit 3 and waits on flag 89
bits 0x10|0x40 (bit 0x10 was last set by the display manager at boot); after 390 kernel events the camera is idle to the budget
(clock to 295 s).  Nothing wrote the master, the card (counters unchanged) or a device in the watched statics (0xc0000000..0xc0100000,
55–80 M: 552 writes, 497 in the allocator region `0xc001e000`); the display stayed on.  The persistence of a setting is therefore
behind a power-off sequence the emulation does not complete — M50 #1 (the producer of semaphore 12).
**The 0x46 report and the dials.**  The record builder `0x104b7cee` (one build logged, 42.94 M): reads the 91-byte store block
`0xc0455108..0xc0455162` (payload bytes 0–2, 8–26), the ROM tables `0x1077bf18` / `0x1077c000` / `0x1077dc00`, the five pad pins
(`0x1067d1d0`), writes the 11 image bytes to `0xc0455060..` and the record at `0xc0454f85+`, and **zeroes the 91-byte block and a
22-byte block `0xc045508c..0xc04550a1`** (consumed per record).  A scripted report 0x46 (`P3NTAX_SUB46_SCRIPT`, posted at camera time;
the idle fast-forward now stops at a pending report too) shows record bytes 15–16 following the payload (all ones → 0x0f 0x01, all zero → 0 0; bytes 0–2 = 0xfe or single bytes 8–26 = 1 → unchanged, so the dial bytes are elsewhere in the 91 — UNKNOWN) and no effect on the menu (report at 43 s, RIGHT at 44.5 s → Rec Mode 2 at 46.24 M).  The menu closing at ~43.1 M in those runs was alarm 23 (three minutes) reached by the fast-forward after the key script's last entry (control `_m49c0` without a report closes identically) — a key script must outlast the window of interest.  Tests R46a/b (100/100).

## 37. M50 — semaphore 12 is the power manager's round trip to the sub-CPU (command 0x45); the menu's return and the power-off open (EXECUTED)

`K5II_M50_REPORT.md`, `p3ntax_m50.py`.  **The wait.**  After MENU closes the menu (and at the auto power-off alarm) the display manager
blocks on semaphore 12.  The caller chain (recorded by the kernel at the wait): exit path `0x102b1c96` → `0x1027b882` → `0x104f5d8e` →
power manager `0x105d16c0` → link command function `0x104929e8` → synchronous-request helper `0x101f39cc` → `twai_sem(12)`.  The
command on the wire is `45 00 00 …`; the completion `0x10492b4a` releases the request (`0x101f3a00` → `sig_sem`) only for a reply whose
code matches the ROM table `0x1077babc` = (0x45, 0x00) / (0x50, 0x01).  No interrupt helps: a sweep firing all 58 registered vectors
in both states left the semaphore at 0.  **The model.**  `P3NTAX_SUB_REPLY_MSGS="0x45>0x45:0"` (RECONSTRUCTED: the sub-CPU answers
command 0x45 by a 26-byte message 0x45) — the link task signals the semaphore at every round trip (c6: 35.58 / 47.52 / 58.83 M; the
first is the power-on LCD-off at 37.8 s, which had hung the same way unnoticed).  **Item 3 resolved:** MENU closes the menu → the
status screen returns (display on) → MENU reopens the Rec Mode menu → the three-minute timeout closes it → display off.  **Item 1
advanced:** in the power-off run the status screen after the timeout shows the changed setting (★★, 192 shots); alarm 22 → display off,
the controller's transition, the settings master's header words +0x54/+0x58/+0x5c written (62483 / 62476 / 0x4000 — a seal, INFERRED),
the virtual card's slot 0x28 called once with a buffer (`0x1055e1d4`; unimplemented, answered 0 — a write or flush, UNKNOWN), then
command 0x70 sent to the sub-CPU over and over (1 436 frames) while the controller drives GPIO port 0x5ae low bit by bit (162 writes via
the hal pin writers; the main CPU's power-hold lines, INFERRED) — the power-cut handshake, unanswered by the model (M51 #1); the
header words come from the settings module's own `0x104881e0` (← `0x1048d2fc`) and id 0x47 is cleared at the same moment.  The LCD
panel's bit-banged control line (port 0x3e3, `0x1040512c` ← display code `0x1020297a`) is the only other device touched; no storage
device.  **Item 2:** the 91-byte report 0x46 is unpacked through a field table into the block at `0xc0455108` (payload bytes 1–12 at
block offsets 1–12, 13 at 15, 14 at 21, 15 at 22, 16 at 24; multi-byte gaps); record byte 15 = clamp(payload byte 1, 0, 15), byte 16 =
a 0xff-test of a field outside bytes 0–2 / 8–26; the dial counts are still unlocated (M51 #2).  Tests R47a/b/c (103/103).  Lesson
recorded: the zsh `env $E` quoting error struck again (nine runs discarded); the runner now refuses such a launch.

## 38. M51 — the power-off runs to its end; the settings block is reset from ROM at every boot; the 0x46 decoder; the round trips (EXECUTED)

`K5II_M51_REPORT.md`, `p3ntax_m50.py` / `p3ntax_m49.py` / `p3ntax_hwmodels.py`.  **Power-off.**  After the controller's power-off transition
the firmware enters `0x1061cf3e`: send the power manager's command 0x70 (`0x105d1b20 → 0x10498af4`, reply class 4 = 48 bytes), `dly_tsk(8)`,
loop — endless by design, waiting for the sub-CPU to cut the main CPU's power (1 286–1 436 frames to the budget; reply payloads 1 / 0xff
change nothing); meanwhile GPIO 0x5ae is driven low bit by bit.  The virtual card's slot 0x28 call (`0x1055e1d4(card, 0, 1, buffer)`) is a
power-off notification with a 64-byte descriptor (`a0000000 8023e374 c0458a80 …`), not a write; the model answers 1 now.  The three words
written at +0x54/+0x58/+0x5c of the settings block are **not a seal**: the block's validity test (`0x104880c0`) is the marker pair at +0
and +0x1990, and the words are the card's statistics obtained from the media service (`0x1055e1a4`) — 62 483 / 62 476 free clusters of the
virtual card's 62 498 and the cluster size 16 384 (INFERRED from the numbers; sums and CRCs match nothing).  The backup object is
`0xc005a770` (a 0x20-byte header copied from ROM `0x100700a0` at every boot) + the block at +0x20.  **Nothing in the power-off writes a
storage device.**  **Power cycle.**  The block dumped from a power-off run (markers, ★★) restored before the boot task with the host
marker step off: at 0.8 M the boot task copies the ROM default block `0x10004000` over it (`0x104895bc`) and runs the per-id defaults
(`0x104886d0`); the flags +8/+0xc/+0x10 are 0xffffffff again at the classification → mode 0x3000a (Initial Setting).  The boot's only
validity test runs on the ROM image.  The condition of that reset (power-on cause 0x58? another signal?) is M52 #1; restoring 16 KB
clobbered live objects (boot FAULT).  **Round trips (item 3).**  The descriptor tables of the 52 link command functions are (command,
reply size class) pairs (`0x1077e90c`: 0x70 → 4, 0x71 → 0, 0x73 → 2, 0x74 → 3, …; the power manager's `0x1077babc`: 0x45 → 0, 0x50 → 1);
echoing the command byte in the 1-byte acknowledgement does **not** complete the 0x45 request — the message 0x45 does; with the message
rule no task waits on any semaphore at the end of a run (census of `_m50c6`, `_m50cp4`), without it only the display manager on 12.
**The 0x46 decoder (item 2).**  Builder first half `0x104b7cee..` reads the unpacked block (offsets 0–2, 8–39) and the pad pins; second
half `0x104b7f40..0x104b8300` writes record bytes 12–16 (pcs `0x104b7f6e`, `0x104b7fe2`, `0x104b8164`, `0x104b817c`, `0x104b8270`,
`0x104b8292`) from ROM tables `0x1077c068/70/88`, `0x1077bf58` and a three-record history at `0xc0454f88`, `+0x11`, `+0x22`; bytes 12–14
are 15 / 8 / 0 here, 15–16 follow the payload (M50); the dial counts are still unlocated (M52 #2).  Tests R48a/b (105/105).

## 39. M52 — the settings live in the firmware's flash settings sector; the power-off save and the emulated power cycle; the 0x46 field map; the sub-CPU image (EXECUTED / STATIC)

**Correction to §38.**  The "ROM default block `0x10004000`" copied over the RAM master at 0.8 M is the **settings sector** of the
NOR flash read back at every boot, not a default.  The settings-store class (vtable `0x1077a2e0`, 8-byte slots) has: +0x10 validity
(marker `0xa55a5aa5` at `0x10004000` and at +0x1990), +0x38 read-back (`0x104895bc`: `0x10004000 → 0xc005a790`), +0x30 factory
defaults (`0x104895a2`: `0x10008a80 → 0xc005a790`; byte-identical to `0x10004000` in the update image), +0x40/+0x48/+0x50 = RAM
address / flash address / size in halfwords (`0xcca`) — the triple the save routine uses.  The manager `0xc0405e60` (init
`0x1048b25e`, reached from the boot task through `0x10482800 → 0x104821f6 → 0x1048a862`) holds three such stores (+0x8: the master;
+0xc: `0x10002000 → 0xc006c774`, 0x90 bytes; +0x10: `0x10003000 → 0xc006e36c`, 0x7f4 bytes) and an item table (+0x14, 89 slots) of
72 further items whose flash copies live in a second region `0x10070000..0x10077c80` (+ two 64 KB items) with ROM defaults at
`0x10008000..`; **all 72 took the "invalid → default" branch** at boot because the update image carries `0xffffffff` there
(EXECUTED `_m52c`; the full table is in `K5II_M52_REPORT.md`).  The manager init ends by installing 0x34c bytes of **RAM-resident NOR
primitives** (`0x100f253c`: ROM `0x100f259c → 0xc0000750`): sector erase `0xc0000776`, halfword program `0xc0000794`, enable/disable
`0xc00008f8`/`0xc000094a` (command addresses `0x10000aaa`/`0x10000554`, DQ7/DQ5 data-poll `0x100f2676`).

**The save path (STATIC; EXECUTED at power-off, `_m52e2`).**  `0x1048b478` saves the master: `0x10482f5c(dev, 0x10004000,
0xc005a790, 0xcca)` = load the 8 KB block into the staging RAM `0xc003cf20` (`0x104831f6`), overwrite, commit (`0x10483240`: compare
`0x104832bc`, kernel lock, erase, program, under the write-protect helper `0x1048cbd6` on I/O port `0x3e3`).  `0x1048bd6e` /
`0x1048c82c` save all / one of the 72 items (`0x10483078` begin, `0x10483148` write-item, `0x104830a8` end).  The controller's
store-operations dispatcher `0x105ec486` (object +0x9c bit mask) selects factory reset (`0x1048b3e2`), re-read (`0x1048b3fe`),
init, save-items, save-master (`0x1048fb18 + 0x1048b478`), …; it is called from the controller transition `0x105e6226` and from the
power manager `0x105d1e96`.  In the M51 power-off scenario the controller task (59) ran the master save at 71.56 M and the two small
stores at 71.61 M: the erase's command bytes landed in the emulator's private ROM overlay (`+0xaaa = 00f0`, `+0x554 = 0055`, `+0x4000
= 0030` over the marker's upper half), the data-poll read `0x0030` back (DQ7 wrong, DQ5 set → failure, reset command), the program
step was skipped and the power-off continued to the command-0x70 loop as in M51.  Nothing is modelled as a successful flash write.

**The emulated power cycle (EXECUTED, `_m52g2`).**  M51's power-off master image placed in the ROM overlay at `0x10004000` before
the boot (host step; no host marker step): the boot's validity slot accepts it, the read-back copies it, the classification sees the
three flags set, mode `0x30001`, guide display "Program / Automatic Exposure" at 34 M, JPEG Quality byte +0x470 = 1 retained.

**The 0x46 report (EXECUTED, `_m52d/f/h`).**  Payload byte 0 must be 0 (0xff → the report is ignored beyond the 11-byte switch
image); bytes 17–24 are the eight non-switch fields: unpacked by the handler's field table into a sparse structure (`0xc0413b8e`
+0/+1/+2/+5/+13/+19/+26/+32; the same shape inside the builder's block at offsets 26/27/28/31/39/45/52/58) and republished as a
13-byte image (`0xc0424202`, `0xc04044d6`: payload 26–29 then 17–25); the builder copies the whole payload into its block
(`0x104b7ea6`) and reads offsets 0–2 and 8–39.  Single-field pulses with the Date editor open: `K5II_M52_REPORT.md` §3.

**The sub-CPU image (STATIC).**  The update file's last 256 KiB is mangled with the container's own offset-keyed XOR (IV at the
section's +0x3ff80); decoded it is a Cortex-M firmware ("KB536-CPU", FM3-class peripherals, SR/hall services, EEPROM parameters)
with a 16-byte CSIO frame engine on MFS channel 4 (`0x9e2`, callers `0xae2..0x1464`, immediates `0x41 0x4e 0x53 0x59 0x5b 0x70`).
Message contents (`0x45`, `0x50`, the `0x70` reply) remain UNKNOWN — the builders were not isolated in this pass.

## 40. M53 — the e-dial search (bounded negative), the FM3 image's dispatch tables, the settings items at power-off (EXECUTED / STATIC)

**Dials.**  The ROM key table `0x1077bf18` maps codes 0x2d–0x3f onto bit fields of record bytes 12–16 (0x32/0x33 and 0x34/0x35 =
the nibbles of bytes 13/14: the dial counters).  With the Rec menu open (the real rear e-dial switches tabs there), scripted 0x46
reports stepping byte 1, byte 2, their high nibbles and the fields 17–21 (`_m53k`, `_m53k2`, 36 reports) and the sub-CPU's other
messages 0x53/0x59/0x5b/0x4a–0x4d/0x4e (`_m53m`, 13 messages) produce **no tab change** and leave record bytes 12–14 at `0f 08 00`;
byte 15 = payload byte 1 >> 4 (M51's "clamp" corrected).  The five-slot loop of the builder's second half and `0x104b863e` are
the **pad** edge machinery (hal pin reads +0x8c..+0x9c, flags +0x22d/+0x232), not dials (corrects M52 §39's reading).  The dial
nibbles come through ROM tables indexed by block bytes the sweeps never varied (switch bytes 8–12 are the remaining candidates) or
from the other link partner — M54 #1.

**The FM3 image's protocol.**  Sender `0xae2(msg)`: outgoing table `0x14b94` ({byte, builder} × 7: 0x41 `0xc19`, 0x4e `0xc55`,
0x53 `0xd21`, 0x59 `0xd49`, 0x5b `0xf0b`, 0x06 `0xfdd`, 0x7d `0x1949`), frame buffer `0x1fffd1e4` (+0x10 receive), 16-byte CSIO
transfer `0x9e2`, byte-sum `0xbec`, then the received byte dispatched through the incoming table `0x14bd4` (23 commands: 0x01–0x05,
0x10, 0x1f, 0x60, 0x61, 0x73, 0x7d, 0x7f, 0x80, 0x87, 0x94, 0x95, 0x99, 0x9a, 0x9c, 0x06, 0x4e, 0x59, 0x5b).  The main CPU's power-on
frames (`04 00 01 04 15 0c 06 …`, `01 00 …`) are served; command 0x7d makes the image send message 0x7d and 0x73 echoes the frame
(both "reply class 2" in the main's descriptor table).  **Not served:** 0x70 (the power cut the main sends every 8 ms at power-off),
0x71, 0x74–0x7b, 0x7e, 0x45, 0x50, and no builder for the 91/77/166-byte reports exists → a second link partner.  Candidates: the
update file's second region `0xa00000..0xa80000` (header "OIOSMUO … PENTAX K-5II", FR code linked near `0x00080000`; no CPUCOM
strings, no length table) or the PCB atlas's MB95F.  UNKNOWN which; the contents of 0x45/0x50/0x58 and the 0x70 reply stay UNKNOWN.

**Settings items.**  At power-off the controller task calls the master save directly (`0x105eb830`: `0x1048fb18` then `0x1048b478`;
stack `0x105e609c ← 0x105e584c ← 0x105e510e`, the controller's transition for state codes 2/3/4) — the store-operations dispatcher
`0x105ec486` is not involved.  A write watch over all 72 item RAM blocks saw **zero writes** from 1 M to the end of a menu-change +
power-off run: the items are loaded once at boot and written only by service paths (`0x1048c82c`/`0x1048bd6e` from the dev menu and
the script executor) — adjustment / calibration / service data, not user settings (INFERRED from the evidence and the service tokens
`CPU_ADJ_DAT_WRITE`, `DSP_ADJ_DAT_WRITE`, `LENSROM_STORE`).  The user's settings are the master block plus the two small stores.

## 41. M54 — the second FR image; the e-dial bytes; the Set-up Reset (STATIC / EXECUTED)

**The second FR image.**  File `0xa00000..0xa80000` of the update container is a complete Fujitsu FR firmware linked at
`0x00080000..0x00100000` (12 322 indirect call targets; 2 824 land on prologues at that base), FR default vector base `0xffc00`
with the reset vector `0x8b55c` (all other boot vectors `0xc7cb8`; runtime tables at `0xef800` / `0xefc00`), RAM `0x00000000..
0x0003ffff` (stack `0x3fffc`, `.data` from `0xfcab4`, `.bss` from `0x3e000`), `main 0xc6afe` — a bare-metal super-loop (no `int #n`
at all, 135 interrupt-mask operations).  The protocol-looking immediates (0x45/0x46/0x4a/0x4d/0x50/0x58/0x5b/0x70) are dense in
`0x84000..0x90000`, but the clusters examined are GPIO/flag code (I/O-port descriptor table `0xec5f4`), and neither the message
length table nor CPUCOM strings exist in it.  It is most plausibly the updater's "CPU" component (`C:\KB536C.BIN`); whether it answers
0x70 / 0x45 / 0x50 is UNKNOWN until it is disassembled with the atlas method (M55).

**The e-dial bytes.**  The record builder's first loop (`0x104b7f16`, 11 iterations) compares the byte index with four key-table
entries — `0x1077c068` = code 0x2a (field 9, mask 0xff), `0x1077c070` = code 0x2b (field 10, mask 0xff), `0x1077c088` = code 0x2e
(byte 1 bits 5–7), `0x1077bf58` = code 0x08 (byte 1 bits 4–6) — and for those copies the raw byte and zeroes the edge images: the
**e-dial counters are switch-image bytes 9 and 10 (codes 0x2a / 0x2b)**, whole-byte counters, not buttons.  M51–M53's record-bytes-12–14
reading (codes 0x32–0x35) is withdrawn.  Posting 0x46 reports and 0x41 images with bytes 9/10 stepped while the Rec menu was open
(`_m54o`, `_m54o2`) produced no tab change and no record with those bytes changed, although the frames were delivered: in the model
the periodic edge-report image overtakes a scripted message before the input task runs (INFERRED) — the counter must be carried in
the key script's own image (M55 #1).  The M53 record dumps were capped at the first 60 builder entries (≈ 44 M); fixed to the last 300.

**The Set-up Reset.**  Set-up 3 (eight RIGHTs from Rec 1), row 5 → "Reset / Returns to default settings / Reset / Cancel / OK"; UP + OK.
The display-manager task (58) runs `0x1048965a`, which restores the changed values in the RAM master through the setter family
(`0x10488c74` / `0x10488c7e`: +0x466 ← 0, +0x469 ← 0, +0x45f ← 1) and the input task refreshes its working copy; the
store-operations dispatcher `0x105ec486`, the store slots and the save chain are not entered, no settings item and no ROM-space
address is written.  The mask bits of `0x105ec486` belong to the service paths (controller transition `0x105e6226`, power manager
`0x105d1e96`).  Nine RIGHTs reach Set-up 4 instead; its row 5 is **Format** ("All data will be deleted"), confirmed in `_m54n` on the
virtual card (private memory).

## 42. M55 — the e-dials drive the menu; the second FR image boots in the emulator; the service-script token (EXECUTED / STATIC)

**E-dials (EXECUTED, `_m55p3`).**  `P3NTAX_DIAL_SCRIPT` makes the sub-CPU model carry switch-image bytes 9/10 in every report from
a camera time on (the change counts as an edge; the idle fast-forward stops at each dial time).  The input task's record follows
(byte 9 = fe fd fc fd fe ff, byte 10 = fe fd fc ff, byte 9 = 01 02 ff) and **every counter change flips the menu**: Rec 1 → Custom 1 →
Set-up 1 → Playback → Rec 1 → Custom 1 → Set-up 1 (byte 9), Rec 5 → Rec 2 → Custom 2 → Custom 1 (byte 10), Rec 1 → Playback → Rec 1
(byte 9) — 13 dial-driven page flips, none key-driven.  M54's static identification (codes 0x2a / 0x2b) is confirmed; M53/M54's scripted
*messages* failed because the periodic image overtook them and (in `_m55p/p2`) because the overlay was not part of the edge
comparison and the fast-forward skipped the dial times.  The delta-to-page law is observed (byte-9 events advance one tab group per
event regardless of sign; byte-10 events move by pages) and not yet derived — M56 #1.

**The second FR image (EXECUTED smoke run, STATIC).**  Served at `0x80000..0x100000` in `fr_emu` (RAM as overlay, I/O reads 0), the
image runs from `0x8b55c`: clock setup (`0x510–0x516`, `0x320`), ports (`0x488–0x48a`, `0x40d`), then polls I/O `0x511`; with a
poll breaker (RECONSTRUCTED) it covers 84 code pages, programs the port block `0x400–0x4c0`, a UART-shaped block `0x70–0x7b` and
`0x1ac`, and parks on `0xf2` — 20 M instructions in 58 s.  The I/O map is FR60/MB91F46x-like.  The pointer table `0xec658` is a
25-entry event dispatcher indexed by a sub-code 2–26 (`0x8b7c0`), not a CPUCOM command table (an interim reading withdrawn).  No
CPUCOM evidence yet; the role stays UNKNOWN pending the atlas pass (M56).

**`[USR_DAT_CLEAR]` (EXECUTED, `_m55q`).**  The ModeSet file on the virtual card is listed and read (`script_reader 0x1060f75a` from
the service command's onOpen), but no store operation, slot, save or item write follows: the script engine's action waits for the
UI-task handshake the normal branch never provides (M19).  The store-operations mask stays static; the token is a persistence-writing
action (atlas risk tag) and is not forced from the host.

## 43. M56 — the dial law; the second FR image's peripherals; the reset token with the UI session; the switch-code sweeps; the footage card (EXECUTED / STATIC)

**Dial law (`_m56r1`, `_m56r2`).**  Switch-image byte 9 (code 0x2a) is the **tab-group dial**: each +1 step shows the first page of the
next group (Rec → Playback → Set-up → Custom → Rec), each −1 step the previous one (M55's "regardless of sign" reading is withdrawn: it
mixed both directions).  Byte 10 (code 0x2b) is the **page dial** over the 14-page ring; in our constant-interval runs the k-th
consecutive step moved k + 1 pages (+2, +3, +4, +5 and −2 … −7): an acceleration or a never-reset reference, UNKNOWN which.  The Date
editor's lines are not dial-driven (`_m56r3`); the status screen is re-presented after dial steps but shows no exposure values to shift
(no lens / AE path in the model, `_m56r4`).

**The second FR image (`r2_smoke3.py`).**  With the status registers `0x511`, `0xf2`, `0x62`, `0x76` read as ready the image reaches
its main loop, which waits on bit 7 of I/O `0x190` (a reload timer) — its time base.  The serial block `0x74–0x7b` is an **SPI master
to a local chip**: `0x8828c` configures it (0x83 / 0x43 / baud 9), `0x88304` moves one byte (write `0x78`, wait `0x76` bit 4, read
`0x78` → RAM `0x340ea`), and the callers (`0x87eb0`, `0x87ee4`, `0x88022`, `0x88068`) do two-byte register transactions under a select
line (`0x11`/`0x411` bits 2–3) with interrupts masked — not a 16-byte frame engine.  Two runtime vector tables hold 53 + 47 real
handlers (`0xef800`: vectors 252, 190–160, 140–129; `0xefc00`: 253–248, 225–221, 174, 158–105).  The I/O write census (ports
`0x0–0x1f`, `0x400–0x4d8`; clock `0x510–0x51a`; timers `0x190–0x198`, `0x1a8/0x1ac`; serial `0x60–0x66`, `0x74–0x7a`; `0xd0–0xd3`,
`0xf0–0xf6`, `0xf52–0xfd2`) is FR60-like.  The CPUCOM partner role remains UNKNOWN.

**`[USR_DAT_CLEAR]` with the host UI session (`_m56q2`).**  The legacy UI-session request creates the session (task 66) and the file is
read, but no store operation, slot, save, item write or ROM-space write follows: the ModeSet action dispatch needs the direct call of
the service command handler (M19's harness), not the UI session.  Prepared, not run.

**Switch-code sweeps (`_m56k1–k3`, clean card).**  **0x0a = the playback button** ("No image" on the empty card; confirmed by
elimination with the footage: 0x0b opens the Custom Image "Bright / Cancel Check OK" overlay, `_m56f3`); 0x16 and 0x19 cycle the
display and re-present the status screen; 0x1b–0x20 re-present the status screen; **0x22 turns the display off for good** (a
main-switch / power-class position, UNKNOWN which); 0x02–0x04, 0x08, 0x09, 0x0c–0x10, 0x15, 0x17, 0x18, 0x1a, 0x21, 0x23–0x2b draw
nothing in shooting mode.  `KEY_TABLE` now names 0x0a `PLAY` (record byte 2 bit 1).

**The footage card (`_m56f1`).**  The builder serves subdirectories (`DCIM/100_0220`, eight camera files, 151 MB, every FAT chain
verified).  At power-on the firmware reads the FATs, the root directory and the `DCIM` cluster only; the images are untouched until
playback.  With the playback key the firmware reads `100_0220` and the newest file (the AVI: header, a 378 KB block, the index
at the end) and then computes in task 20 (`0x10689bd8` / `0x105217e2`, 16-bit sample unpacking) for the rest of a 100 M budget without
drawing — a long software job, not a hardware wait; stills on cards whose newest file is a JPEG / PEF: `K5II_M56_REPORT.md` §5c–5d.

## 44. M57 — the hash unit behind the still-image stall; the playback screen; the page-dial law; the second FR image's vectors (EXECUTED / STATIC)

**The stall.**  In `_m56f4/f5` the playback task 50 had created a worker (task 68) that parked on kernel semaphore 53 inside the request
routine `0x10649268` (request object `0xc006d05c`, class `0x107bbe8c`): the routine pads a message (`0x10649532`: bytes, 0x80, zeros,
64-bit big-endian bit length), programs **unit 0x400c0000** (+0x18 block address, +0x1c block count, +0x22 bit 0; enable +0x04 := 0x4000
through `0x1051e374` case 9; start +0x02 bit 14) and waits for the semaphore the unit's handler chain releases (`0x1051f79c` → driver
`0x10520208`, code 0x80000009 → callback `0x106f1598`).  The M26 `DisplayUnitModel` armed this unit on an enable write with **bit 15**;
its bit is **14** (accessors `0x1068f0ae/be/d0/e2`), so the transfer never completed.  `p3ntax_hwmodels` now takes per-unit `DONE` bits and
an `ON_START` callback; `p3ntax_m57` (opt-in `P3NTAX_CARD_DMA`) sets them for this unit and records every write and a start snapshot.

**What the unit does.**  `_m57j2`: one start by task 68; the 64-byte block = the 20-byte zero-padded string "4547038" (the image's serial
field, file offset 4608 of the JPEG) + 0x80 at byte 20 + 0xa0 at byte 63; after the completion the firmware reads five result words
+0x28..+0x38.  **A hash engine — SHA-1 by the padding and the 160-bit digest (RECONSTRUCTED).**  Mode 2 answers the SHA-1 of the block
(`_law_sha1`, verified against hashlib).  Per image the firmware hashes four blocks: the serial field and the owner-name fields (13 bytes,
and a 14-byte variant twice).  Where the digests are compared is not located (backlog #2).

**The second stall.**  After the hash, task 50 posts to mailbox 16 and task 20 runs the image-unit driver `0x10520d10`: start **unit
0x40030400** (bit 14 via `0x1068fd88`) and poll `0x1068fdb8` until bits 15:14 == 11 **without yielding** — 139 M instructions in
`_m57j2`, the same job that filled M56's AVI runs.  Opt-in `P3NTAX_UNIT_POLL=1` answers the first poll after a start with bit 15 and
records the block's writes (bytes +0x0/+0x1/+0xe/+0x12, halfwords +0x400/+0x402/+0x404/+0x408/+0x40a).

**The playback screen (`_m57j3` JPEG card, `_m57p3` PEF card).**  PLAY / LEFT / RIGHT each draw the DCF playback page: "This image cannot be
displayed", the info bar `JPEG 1/ F ISO` or `RAW 1/ F ISO` (type parsed from the file), the pad icon.  45 image-unit starts; the JPEG card
streams the whole newest file in 2048-sector reads; the PEF card reads the PEF's head, a 1 808-sector block and the neighbours' heads.  The
picture needs the image unit's data model (backlog #1).

**The page dial.**  `_m57d3` (one click per 10 s) and `_m57d4` (bursts 0.5 s apart) give the same page sequence File Format → Cross
Processing → Movie → English → EV Steps (→ Cross Processing): step k for the k-th report — the counter's distance from its value at menu
open; no acceleration.  Reference refresh: UNKNOWN (backlog #3).

**The second FR image.**  14 real vectors at TBR `0xffc00` (reset `0x8b55c`; 17–19 external-interrupt groups `0x110/0x114/0x118`; 20 the
reload timers `0x4e/0x4a/0x48` of table `0xec5c8`; 38/45 serial channels 5–7 and 0–1; 41 channel-0 devices; 51/53/54 channels 7/0xb/0xc of
`0xebd28`; 56/57 empty; 58 unit 1 of `0xebe58`).  The 256-entry tables `0xef800/0xefc00` are phase handlers of a byte-exchange sequencer on
channel 0xb (`0xdfb6c`/`0xdfc4e`; unit base `0x100` from the channel table `0xebe00`; handshake port `0x4` bit 1).  With a tick on `0x190`
bit 7 and a poll breaker on `0x8e` bits 1/2 the main loop runs 36 iterations, 125 SPI transactions on `0x74`, four bytes on channel 0
(`6b d2 6b d2`), 216 transactions on unit `0x8c`, then `0x80520` enables interrupts and calls `0x801a6` → `0x80080`, inside the OIOSMUO
header that replaces the image's first bytes in the update file: the boundary.  Invalid first attempts `_m57j1/d1/d2` (UI-session request
left on) are recorded in the report.

## 45. M58 — the page dial's reference runs; the second FR image's byte-exchange sequencer (EXECUTED / STATIC)

Report `K5II_M58_REPORT.md`; tools `p3ntax_m58.py`; tests R55a/R55b (suite 127/127).  Item 3: four Rec-menu runs (`_m58d1..d4`) with
byte 10 stepped before the menu, across a close/reopen and after a reopen.  `_m58d1` counts the steps from the value held at menu
open (pre-menu 0xff→0, then +1, +2); the close/reopen runs show the first step after a reopen moving no page and the next steps counting
from it, and `_m58d4` walks D-Range Setting → Slideshow after its reopen.  The kernel trace of `_m58d2` shows why three runs are
confounded: with `P3NTAX_SUB_REPLY_MSGS` the queued 0x45 reply sits in the model's outbox and the edge-report code posts a changed
image only when the outbox is empty, so the dial change travelled with the next key record.  The reference law stays UNKNOWN; the
model fix is M59 #3.  Item 4 (STATIC): the channel-0xb engine of the second FR image is a negotiated-length full-duplex exchange
(`0xdfacc` length negotiation, `0xdfb6c` byte loop, `0xdd814` zero-fill to 13 data bytes) driven by two 256-entry handler tables indexed
by the command code sent (`0xef804`, 52 handlers: 0x02, 0x40–0x5e without 0x55, 0x72–0x79, 0x7d/0x7e, 0x82–0x87, 0x90–0x95, 0x9f)
and by the reply code received (`0xefc04`, 46 handlers incl. 0x01–0x06, 0x50, 0x70, 0xe0); the length table for codes 0xf0–0xff is
zero.  The TX set contains all 26 sub-CPU message codes of the main firmware's link and the data part is 13 bytes as in the main's
message chunk → INFERRED: the image implements the other end of the main CPU's message protocol; the chip is UNKNOWN (M59 #4).
Corrections: the M55/M56 trigger-file runs never read the file's sector 523 (the 555 read is cluster 3) — R52b corrected; M57's "phase"
tables are command/reply-code tables.  Item 5 was left out of M58.

## 46. M59 — the hash's purpose; the dial reruns with the edge-queue model (EXECUTED / STATIC / offline file check)

Report `K5II_M59_REPORT.md`; tools `p3ntax_m59.py`, `P3NTAX_EDGE_QUEUE`; tests R56a–c (suite 130/130).  The hash unit's digests are
SHA-1 digests verified against a table stored in each image: three records `[16-bit id][2 zero bytes][20-byte digest]` (ids 2, 1, 0, count
3) in every JPG/DNG/PEF of the footage card; id 0 = SHA-1 of the 20-byte serial field (the block M57 saw programmed), ids 1/2 = the two
owner fields.  The request is issued by the verification helper `0x1064673c` (hash into a pool buffer, byte compare `0x106ed846` against
the stored digest, match flag to item+8) under the per-item dispatcher `0x106465d0` / loop `0x1064657a` (type table `0x107bbb80`), not by
the FS read slot (M57 corrected).  `_m59h2`: four requests, digests equal to the file's, 80 compare reads in task 68.  Dial: with a
queued reply no longer blocking the edge report the four M58 scripts give the same pages — the M58 explanation is withdrawn, the law stays
UNKNOWN; the record watch of `_m59d5` was on the 0x46 block, not the switch image.

## 47. M60 — the image unit's job model; the digest match flag; the dial watch (EXECUTED / STATIC)

Report `K5II_M60_REPORT.md`; tools `p3ntax_m60.py` (`P3NTAX_IMG_UNIT`, `P3NTAX_IMG_F00`, `P3NTAX_IMG_402`, `P3NTAX_M60_DIAL`); tests
R57a–c (suite 133/133).  Image unit 0x40030000: four register groups (config bytes +0x0..+0x12; control +0x400..+0x480 with +0x402/+0x602 as
a second interrupt pair; words +0x4c0/+0x500/+0x700; job descriptor +0xf00..+0xf2c with start = +0xf20 bit 14, irq enable/status +0xff4/+0xff6
bits 12–15, group bit 9, handler `0x1051fe2e`).  A PLAY runs five jobs (descriptor: +0xf24 = 0x47, +0xf28 = ROM 0x10132450, address words 0),
each guarded by alarm 3 (1 000 ms) whose expiry is what woke task 20 in every earlier run (result 9 → `0x104cc696` → `0x104cbc80` accepts
only 0/1/2 → "This image cannot be displayed").  With the completion model the five jobs complete through vector 24, but the driver's bit-14
branch `0x1052055e` reports the constant 0x10 (event 0xe00004 → callback `0x104cb830` → obj+0x28), so the page is unchanged: the bit-14
interrupt is not the "picture ready" event; the unit's input path is UNKNOWN (M61 #1).  Digest match flag: result struct +8 (write
`0x10646654`), read as a gate by the owner-field handlers only.  Dial: the scripted byte-10 step reaches the republished image on time;
the MENU exchange's modelled 0x45 reply rewrites that image through `0x106858c4` whatever its payload — the close/reopen scripts cannot
test the reference; the clean-run law (distance from the value at menu open) stands.

## 48. M61 — the image unit's three interrupt pairs, the decode job and the 4:2:0 display frame; the verification fields; the receive-buffer correction

Report `K5II_M61_REPORT.md`; tools `p3ntax_m61.py` (`P3NTAX_M61_IMG`, `P3NTAX_IMG_CODE`, `P3NTAX_IMG_HDR_CLASS`, `P3NTAX_IMG_PIXELS`,
`P3NTAX_IMG_CHROMA`, `P3NTAX_M61_DIAL`), `P3NTAX_UNIT_DEBUG` / `P3NTAX_UNIT_COPY_MAX` in the unit and 2D models; tests R58a–c, R59a–d.
**Image unit (STATIC, confirmed by execution):** three interrupt pairs read by `0x1051fe2e` — A +0xff4/+0xff6 (bits 12–15, notification
0x80000021), B the halfword +0x402 (enable high byte / status low byte, mask 0xbd, 0x80000020; M60's "+0x602" was this register), C +0xe/+0xf
bytes (0x80000022).  The driver `0x10520542` maps them to events: C bit 3 = header (dimensions +0x7..+0xa, class +0x0 & 7 → table 0x107c2000),
B bit 7 + C bit 6/7 = done (tail event 0xe00003, code +0x10 & 0xf); A bit 14 is the stop/abort event M60 modelled (constant 0x10).  Three job
commands: `0x10520d10` mode 2 (header parse; the five PLAY jobs), `0x10521008`/`0x105219a2` mode 1 (decode: +0xf28 source, +0xf10/+0xf14/+0xf18
three plane addresses, +0xf24 sectors), `0x10520852` mode 0.  **Input path:** +0xf28 = source & 0x3ffffff0 = the stream's physical address
(0x10132450 = the card model's streaming destination 0xd0132450), +0xf24 = length in 512-byte sectors (0x47 preview, 0x10 thumbnail, 0x5e03
whole file — the footage JPEG's three streams; M60's "ROM blob" withdrawn).  **Consumer gates (EXECUTED, task-pc traces):** the playback
consumer `0x105b2c20` (task 50) accepts the header record when code < 1 (`cmp #1; addc`), and the decode validator `0x104cc644` (task 20)
accepts only format class 1 (4:2:2 geometry rules) or 2 (4:2:0) — M60's "0x104cbc80 accepts 0/1/2" was the class copy.  With code 0 and class 1
(`_m61i5/i6`) the firmware issued the **decode job** (request: source 0xd0132450, Y/Cb/Cr planes 0xce441020/0xce48c020/0xce49ec20 = the 4:2:0 layout
the consumer requests from `0x105ac26a`, 640×480, input class 1) and, after the modelled completion, its **2D engine cropped the planes into a 4:2:0 display frame**
(Y 640×424 from row 28 → 0x1013b120, Cb/Cr 320×212 from row 14 → 0x1017d520/0x1018de20; a second frame cleared to Y 4 / C 0x80): the unit's
output is 4:2:0 planar, the panel's 3:2 image area is 640×424.  **Verification (item 2):** `0x1064657a` fills out+0 = fileinfo (obj+0x124),
skips types 0x14–0x16, sets fileinfo+0x108/+0x10c = 2 (owner strings present) then 1 (digest verified; both owner fields of the footage verify);
their only readers are task 50's word copy into the playback-info object (+0x250/+0x254 via `0x105a8f90`).  **Item 3:** M60's "switch image"
blocks 0xc0424202/0xc04044d6 are the CPUCOM receive frame buffers (writer `0x1068589c`, serial ISR `0x106850ac`); the e-dial bytes travel record
0xc0454f88 → switch record 0xc0455000 (+4/+0x15/+0x26/+0x37) → controller +0xbc (0xc0458a80) → task 59's copy → `0x105e7536`; the pages of
`_m61d1..d3` repeat d3's law (first value after 0xff moves nothing, each later change one page); message 0x45 has no store index (table
0x1077bd52) and the reply goes to the requester's listener via `0x10492cc0` — payload semantics UNKNOWN.  Emulator note: the post-decode phase
runs ~10× slower (nested memory wrappers), `_m61i4` was stopped after 31 min without a summary.

## 49. M62 — the picture on the panel (transfer / resize unit 0x400f0000), the decoder's format bits, the verified-owner mark

Report `K5II_M62_REPORT.md`; tools `p3ntax_m62.py` (`P3NTAX_M62_MMIO`, `P3NTAX_M62_RESIZE`, `P3NTAX_PLAY_INFO_MODE` / `P3NTAX_PLAY_INFO_ID`),
`P3NTAX_M59_LITE / M60_LITE / M61_LITE` (observers off; the models unchanged), the 2D model now records the programming task; tests R60a–d.
**Item 1.** The group-interrupt dispatcher `0x1052010c` (vector 24) maps every unit (STATIC): bit 8 → 0x40128000, 9 → image unit
0x40030000, 10 → 0x40150000 (a second unit with the image unit's register layout — the JPEG **encoder**: `0x10521ece` programs quantisation
tables at +0x100.. scaled by the quality factor, `0x10522418`), 11 → 0x40020000, 12 → **0x400f0000**, 13 → 0x40090000 (icon codec), 14 →
0x400d0000, 15 → 0x40140000, 16 → 0x40050000, 17/18 → display blocks B/A, 19 → 0x40160000, 20 → 0x400b0000, 21 → 0x400c0000 (card), 22 →
0x400a0000, 23–25 → software handlers.  0x400f0000 / 0x40020000 are **transfer / resize units** (one accessor family, driver `0x105259ac`,
task 23, 0x70-byte descriptor): +0x02 op code (table `0x1078df90`; 0x410 planar sample copy/scale, 0 the OSD plane) | start bit 14, +0x30 / +0x40
source / destination plane (physical), **+0x18/+0x1a = destination size, +0x14/+0x16 = source:destination ratio in 8.8** (0x10e = 4928/4672,
0x11c = 640/576), +0x20/+0x22 pitches, +0x0a/+0x0c enable/status (EXECUTED: the 27 jobs of `_m62p4` after the decode, register snapshots at
every start).  **The chain (EXECUTED):** task 23 crops the decoded preview into the 640×424 frame (2D), the unit places it as 640×420 at row 6
of a 640×432 background frame (Y 4 / C 0x80, 2D fill by task 26), task 26 copies the frame to row 0 of the compose buffer (the bottom 48
rows stay black for the info bar) and the compose buffer into the standby image pair (640×720), task 2 flips (45 904 ms) — then the
**main image** is decoded 1:1 (4928×3264 planes, 16 MB + 2×4 MB) and reduced by the unit in **four passes** (→ 4672×3104 → 2400×1600 →
1248×832 → 640×420 into row 6 of a second background frame; chroma in step), composed and flipped (45 934 ms, apply held); the compose
buffer also goes to block B as 576×432 at (32, 24) (OSD 648×432, pitch 720) — a second output with a safe border (INFERRED: video out).
`p3ntax_m62`'s opt-in model (RECONSTRUCTED: crop source = destination × ratio, PIL BOX resize, one plane per job; the main image's
planes, skipped by the M61 pixel model, are decoded from the job's JPEG stream at 1/4 size and the intermediate planes kept as PIL
buffers) runs the whole chain in `_m62p7`: the flip at 45 933 ms carries the picture, and the composed panel (image layer under the OSD
with the firmware LUT's alpha) is `K5II_M62_playback_screen_640x480.png` (pixels RECONSTRUCTED; geometry, compose and OSD EXECUTED).
Model bug on the way (`_m62p5/p6`): the first version wrote chroma planes to destination address 0 — over the kernel's vector table
at 0xc000a0ec — and the next completion was injected with handler 0 (lost); the idle runner then burnt the budget 20 000 instructions
at a time ("idle fast-forward held" was not the cause).  **Item 2:** the decode command `0x10521008` has no scale: +0x20 = source
sampling class (1 = 4:2:2, 2 = 4:2:0), +0x18 = requested layout, (1,2) → `0x106900d8(0xc0)` = the 4:2:2→4:2:0 conversion bits 6–7 of
+0xf00, `0x1069004c` bits 8–9 via `0x107c1fe0` (class 1 → 0, 2 → 0x100, 0 → 0x200, 3 → 0x300), every other field 0 — a decode is always
1:1, the reduction is the resize unit's; output = 4:2:0 planar, pitch = width (the firmware's own 2D copies / unit jobs).  **Item 3:**
info-object words 66/67 (+0x250/+0x254) are read at exactly two ROM sites, `0x102df974/0x102df98c` in the builder `0x102df8b8` (getter
`0x105a9002`), turned into flag = (value == 2) = "present but NOT verified", and handed to the elements 0x03320012/0x03320013 (`0x104040a4`/
`0x104040d2`) — layout rows `0x107574c8/0x107574dc`: type-1 icons, resource **0x12a = the warning triangle** (M33 atlas), beside 0x12d
(photographer) / 0x12e (copyright holder) and the owner strings spread over one-character elements 0x03320014.. (`ui_set_text`).  The page
is display mode 2 of the playback screen (`0x102de198`: this+0x1ec), restored from **settings id 0x120** (`0x102e66fa..0x102e672e`; the 0x12a
of `0x102e67be` is a neighbouring id — `_m62p3` preset the wrong id), switched by `0x102de020` on key records with code 6.  Preset
`P3NTAX_PLAY_INFO_MODE=2` (`_m62p6/p8`): the screen opens in mode 2 and the unit's first job becomes a 192×124 thumbnail of the picture
(ratio 0x355/0x36b); mode 2 has two sub-pages (this+0x1f5: 0 = shooting information `0x102dea64`, else the copyright sub-page = the builder),
`P3NTAX_PLAY_INFO_SUBPAGE=1` presets the selector at `0x102de198` (`_m62p9`: the builder runs, fields 66/67 = 1/1, flags 0/0).

## 50. M63 — the playback information pages and the INFO key, the tampered owner field, the resize unit's zoom chain, block B = the TV encoder

Report `K5II_M63_REPORT.md`; `p3ntax_m62.py` gained probes (`mode_log` at the page dispatcher 0x102de198, `trans_log` at the mode transition
0x102de020, `vslot_log` at the owner-mark setters' virtual calls); tests R61a–c.  **Item 1.** Display modes (`P3NTAX_PLAY_INFO_MODE`):
0 standard (M62), 1 histogram, 2 detailed information (two sub-pages, M62), 3 no information — mode 3 presents the picture alone
(OSD fully transparent, `_m63m3`); mode 1 presents the picture with the info bar first and then task 50 computes the histogram **in
software**, per sample through the floating-point library (0x105b38e2..0x105b3a50 → 0x106ecb5e/0x106ecdd4/0x106ed004/0x106ed2a4; tens
of millions of instructions, `_m63m1` ran out of budget before the page).  The key: the playback family compares the key record's
word +8 only with 6 / 3 / 0 (51 / 1 / 8 sites — an event kind, not a switch code); the sweep `_m63k1` (switch codes 0x08, 0x09, 0x0c.. at
5 s intervals in playback) shows the mode go 0 → 1 at 55.4 s, 2.4 s after **switch code 0x09** (0x08 at 48 s changed nothing) — INFO =
0x09, confirmed by `_m63k2` (mode 3 preset: 0x09 at 48 s → mode 0 at 50 367 ms, 0x09 at 56 s → mode 1 at 58 367 ms; cycle standard →
histogram → detailed → none).  `_m63m1b` (140 M budget): the histogram loop passed 128 M instructions without drawing the page.  Tampered owner field (`_m63t1/t2`): a copy of the JPEG card with one
byte of the EXIF Artist tag (14 bytes at file offset 294, the 14-byte field the firmware hashes; Copyright = 15 bytes at 330) changed
→ the verifier leaves fileinfo+0x108 at 2 (`0x1064665e` not executed), the info object's word 66 = 2, the builder derives flag 1 for the
photographer icon and 0 for the copyright one — but the presented frames and the final OSD buffers are byte-identical to the verified
run's and the icon-codec job list is the same (132 jobs): the flag reaches the element 0x03320012 (`0x101fa158`: element+8 = flag,
dirty byte +9 via `0x101f8f70`) but with the sub-page preset at screen creation the page is not recomposed.  `_m63t3` vs `_m63c3`
(DOWN = 0x12 at 50 s → the copyright sub-page at 52 370 ms, UP = 0x11 back at 62 370 ms): the pad-driven page change rebuilds the page
and the tampered run's frame differs from the clean one's in exactly the icon cell (194, 131)–(238, 173), 1 368 more opaque OSD pixels —
the yellow warning triangle next to the photographer name (`K5II_M63_owner_warning_icon_tampered.png`).  **Item 2.** The op-code table
0x1078df90 (27 codes; op 0 → control 0 = the OSD-plane job, op 2 → 0x410 = the planar jobs, 1 → 0x200, 3..7 → 0x630/0x820/0xa30/0xc20/
0xe20, 8..22 → 0x1041..0x1067, 23..26 → 0x1273/0x1277/0x1274/0x1278); only ops 0 and 2 occur in playback.  The e-dials in playback
(`_m63z1`, dial script): byte 10 (rear dial) zooms — 2.4 s later the zoom view (picture full-frame, zoom gauge and magnifier in the
OSD), byte 9 (front dial) brings the navigation view (reduced picture with the green frame of the zoomed region, left/right arrows).
The zoom jobs are op 2 with the field **+0x2c = 4 / 2** (desc+0x54): a source offset inside the full-size planes, ratio 0x7b / 0x111,
"+0x18/+0x1a = 2048 × 3040" for luma but 5120 × 1520 for chroma, destination pitch 10 240 / 5 120, then the next job reads the result at a
different address with pitch 10 240 and 1:2 halvings follow — a second output mode of the unit whose geometry is UNKNOWN (the M62 model
renders those frames as noise; the OSD is right).  **Item 3.** Block B is the **TV encoder**: `0x1069d5f8(obj, standard)` programs
262 lines / 858 samples (NTSC) or 312 / 864 (PAL) and the standard bit of 0x40040b06 (`0x1069dc50`); the standard comes from the
settings bridge `0x10224620` (this+0xb7 = 0 / 1 → `0x104a94e2`, the driver's output set-up, six UI/driver callers); the firmware
renders the TV picture permanently (block B bases at every flip, compose buffer → 576 × 432 at (32, 24), OSD 648 × 432 at pitch 720).

## 51. M64 — the dial chain is a KeyEvent key id, the 0x45 reply is a bare event, the second FR image is KB536C (the sub-CPU)

Report `K5II_M64_REPORT.md`; test R62a; STATIC throughout.  **Item 7.** M61's "dial consumer" `0x105e7536` is `KeyEvent::is_key_level(event,
0x1e)` — the lever on switch-image byte 5 bit 2 — called by task 59's handler `0x105e6d94` and the controller's `0x105e562e`.  The
KeyEvent class (vtable 0x107810d4, ctor 0x104b71b2, four 17-byte images at +4/+0x15/+0x26/+0x37) answers level / pressed / older-image /
value queries through the key descriptor table 0x1077bf18 (ids < 0x2c: byte, mask; 0x10781084 for 0x2c–0x35): **the e-dials are keys 0x2a /
0x2b = bytes 9 / 10 with mask 0xff**, the value slot 0x104b7480 returns the signed byte; the input task registers listeners for 0x29, 0x2b,
0x2a, 0x11 … (0x104b752e → 0x101f3f7a).  The page-step arithmetic lives in the screen listeners that read the value (not derived; the
scripts only stepped by one) — M65 #1.  The 0x45 reply: the completion 0x10492b4a → 0x10492cc0 calls the requester's listener slot 7
(entry at req+0x34 + 32·idx, vtable+0x44); for the power manager (request = pm+8, 0x105d16c0, 1 000 ms wait) that is 0x105d1b84: pm+0x18 =
1, forward event 0xd0003 to the listener at pm+0x3c — the 26-byte payload is never read; neutral payload = anything (M50's rule exact).
**Item 8.** The updater's file map 0x104b6814: index 1 = KB536C.BIN → target base **0x80000** = the second FR image's link address (file
0xa00000, header "OIOSMUO", copyright string at +0x10); index 4 = KB536S.BIN → 0x540000, 0x40000 bytes = the XOR-coded FM3 image (M52);
index 2/5 = KB536B.BIN → 0xa80000 / 0xac0000 (the tail).  So the FR image is the "C" = CPU file (cf. the service engine's KB%03dCPU.BIN /
KB%03dDSP.BIN names): the **sub-CPU**, an FR-family MCU with 512 KB flash at 0x80000 (FR60-class map; INFERRED), the CPUCOM partner whose
RX table holds the main's commands and whose TX table holds the reports; the FM3 "S" is the SR controller.  Its 0x46/0x48 TX handler
0xdaf92 builds the 91-byte report in seven 13-byte chunks (sub-code 0x342d5 → table 0xf63a4): chunk 0 = payload 0 ← 0x34102 (the
acceptance byte), 1..11 ← 0x34108, 0x34109, 0x3410b, 0x3410c, 0x3410d, 0x3410e, 0x34111, 0x34118, **0x3411e (dial A = record byte 9)**,
**0x34144 (dial B = byte 10)**, 0x3414a, 12 ← 0; a status variant (0x342d9 ≠ 0) packs 0x3451c..0x3451e / 0x34129; chunks 1–5 are loop
copies of 0x3410c.. / 0x34118.. / 0x34140.. (the state block).  0x90522 reads 0x34144 as a bit field (bits 1–6 value, bits 0 / 7 flags);
0x9e6f2 clears 0x3411e as a halfword.  **Item 9** (service engine actions through the direct handler call): not re-attempted on the
range request; carried unchanged.

## 52. M65 — the dial law is arithmetic on the byte; the sub-CPU receives its switch image over serial channel 3; the resize unit's +0x2c/+0x2e are address nibbles (EXECUTED / STATIC / outside readings)

Report `K5II_M65_REPORT.md`; tests R63a–b.  **Item 1 (EXECUTED, `_m65d1/d2/d3`).** Scripted switch-image bytes in the Rec menu: byte 10
(rear e-dial, key 0x2b) moves the page index by the byte read as a **signed count** (+2 Rec 1 → Rec 3, +1 → Rec 4, +5 → Set-up 3; +3, +2;
+2, −2, −7 → Rec 3, Rec 1, Set-up 2), byte 9 (front e-dial, 0x2a) moves **one tab group per non-zero report in the sign's direction** (values 1, 3, 2 → Set-up → Custom →
Rec → Playback; 2, 1 → Playback → Set-up → Custom; 0xfe, 5 → Set-up → Playback → Set-up), 0 moves nothing.  M56's forward run (+2, +3, +4, +5 for values 1..5) and backward
run (−2 … −7 for 0xfe …) are the same law — the "acceleration" was the script's counts.  Flips 120–180 ms after the report; the KeyEvent
slot-6 readers (`0x105967d0/7fc`, `0x10596afa` for 0x2b; `0x10596780/7ac`, `0x10596ae4` for 0x2a, task 2, report + 2 371 ms) are the
status / information readers.  The M65-backlog "listeners" `0x102a8978..` call the system-parameter getter `0x104a5a76` (table 0x107805d4)
with parameter id 0x2b — withdrawn.  `_m65d3` (all KeyEvent slots probed): only slot 5 (`0x104b7452`, image +0x37 = changed bits, cur XOR prev) is asked for
0x2a/0x2b — task 48 `0x105ec09c`, task 2 `0x10596c5c`, at report + 2.37 s — so the menu's consumer (150 ms) reads the record without the KeyEvent slots; code not located (M66 #2).  **Item 2 (STATIC, KB536C).** The switch image is not sampled: `0x9f8d0(cmd, dst, n)` sends a
command byte on **serial channel 3 (I/O 0x80**: table 0xebe00 entry 3; data +4 via 0x853e6 / 0x853ec, status +2 via 0x85362) after a
handshake line on port 0x18 driven through the channel-2 (0x74) port expander (`0x88304`), and receives n bytes (`0x9fcf8`); the poll loop
`0x9e478` asks 0x33 → 0x34100 (16), 0x64 → 0x34119 (2), 0x39 → 0x34115 (4), **0x3a → 0x3411b (4; 0x3411e = dial A)**, 0x3b → 0x3411f (1);
`0x9e556` 0x31 → 0x34100 (8); `0x9f846` 0x32 → 0x34108 (8); bulk 0xff-exchanges (`0x9ef2a`) of 13 bytes → 0x34113 and **14 bytes →
0x34140 (0x34144 = dial B)**, 32 → 0x34100 (`0x9ed08/34/1e`), `0xa0e0a` two bytes → 0x34140/1 under a chip-select pattern.  Sub-CPU-side
readers: `0x92086` (0x3411e bits 4–5 ± by 0x34118 bits 4/5 → 0x346d5), `0x90522` (0x34144/5/6 as (b & 0x7e) >> 1, ×4 bit 0, sign bit 7);
`0x9e5fa` zeroes 0x34114..0x3411f / 0x34142 on link state ≠ 8 (not per report).  The status variant (0x342d9 ≠ 0) carries halfword 0x3451e
and 0x34129 at payload 3–5.  Physical switch → bit: UNKNOWN (the device behind channel 3; firmware not in the update file).  Open: image byte
12 (mode dial, id 0x2f) = chunk-0 payload 12 = constant 0.  **Item 3 (STATIC + EXECUTED + Nikon/K10D).** Nikon Hacker's
`FrResolutionConverter` maps 0x40020000/0x400f0000: +0x02 command (start 0x4000, op 0x410 = copy), +0x0c irq 0x8000 W1C, +0x10/+0x12
"scale factor 0/1", +0x14/+0x16 "scale factor 2/3" (0x100), +0x18/+0x1a dst w/h, +0x20/+0x22 src/dst pitch, **+0x2c/+0x2e = low 4 bits of the
src/dst address**, +0x30/+0x40 upper bits — our map agrees field by field; K-5 II accessors: +0x2c/+0x2e ← desc +0x54/+0x56 **mask 0xf**
(0x1069551e/0x1069553c), +0x18/+0x1a ← desc +0x30/+0x32 **mask 0x1fff**, +0x14/+0x16 ← +0x34/+0x36 (0xfff), **+0x10/+0x12 ← desc +0x2c/+0x2e
(0x1ff) = the initial phases** (0x5c for 424 → 420, 0x80/0x80 for 2:1, 0x8e/0x6e compose → block B).  `_m65z2` descriptors: OSD job dst
0xc1c4a1a4 → +0x56 = 4 (= its nibble), zoom +0x54 = 4 luma / 2 chroma (x offset 4 → 2) — M63's "expanded mode" withdrawn.  `0x1059d3ea` fills the playback VIEW REQUEST, not the transfer descriptor (`_m65z3`): r4 = request (+0x2c/+0x2e = output size 640 × 432
letterboxed / 640 × 480 zoom view, +0x30 orientation, +0x36 = zoom percent, also r5: 100 → 120 → 170 for the first two detents), +0x54 =
(A << 8) / B with B = 640 and A = S · 100 / percent (0x1480 / 0x1114 / 0xc0e; S = 13 120 units, meaning UNKNOWN); the transfer descriptors'
+0x54 = 4 / 2 come from another builder (not located) — M63's ratio/nibble conflict dissolved.  Zoom canvas: luma 10240 × 7680 at 0x10132450 (pitch 10240), chroma 5120 × 3840 at 0x14c32450; step 1
writes the 4928 × 3264 picture from (4, 11), ratios 0x7b/0x111 (4920 × 3242) as 10240 × 3040 at row 2320 (centred), then four 2:1 passes
(0x200, phase 0x80) to 640 × 480 / 320 × 240; step 2: 5120 × 3840 canvas, 5120 × 2160 at row 840, ratios 0xf6/0x181, three passes.  The
width register receives 2048 for the descriptor's 10240 (13-bit mask; M63's "2048 × 3040" explained) and the rows (3040 for 3242 source
rows while the width doubles) do not make a 3:2 picture: what the hardware draws is UNKNOWN; the M62 model's rendering of these jobs stays
wrong.  M62's main-image size corrected to 4928 × 3264 (plane stride 0xf57000).

## 53. M66 — the converter's complete field map, the menu's dial consumer, the device behind the sub-CPU's channel 3, the record's derived bytes (STATIC / EXECUTED)

Report `K5II_M66_REPORT.md`; tests R64a–b.  **Item 1 (STATIC).** The driver `0x105259ac` forwards all 0x70 descriptor bytes through 40
accessors: +0x0c/+0x10/+0x14/+0x18 → four source addresses +0x30..+0x3c, +0x1c..+0x28 → four destination addresses +0x40..+0x4c (& 0x3ffffff0),
+4/+6 → pitches +0x20/+0x24 (0x7ff0), +8/+0xa → +0x22/+0x26, +0x2c/+0x2e → phases +0x10/+0x12 (0x1ff), +0x30/+0x32 → size +0x18/+0x1a (0x1fff),
+0x34/+0x36 → ratios +0x14/+0x16 (0xfff), +0x38..+0x43 → channel fields of +0x04, +0x44..+0x50 → 32-bit parameter words (table 0x107c2640),
+0x54/+0x56 → +0x2c/+0x2e (0xf), +0x58..+0x60 → coefficient / window block +0x50.., +0x70, +0x74 (0x3f), +0x78, +0x62..+0x68 → four 3-bit fields
of +0x06, +0x6c → coefficient select.  The zoom descriptors carry nothing beyond sizes / ratios / phases / pitches / addresses / the nibble;
the Nikon model copies only, the K10D tree has objects + irq helpers (`rescon0/1_irq_post`) and no register driver → the hardware's
rendering of the 10240 × 3040 strip (+0x18 = 2048 after the mask) has **no offline oracle**.  **Item 2 (EXECUTED, `_m66c3`, read watch on the scripted byte values; c1/c2 saw nothing — script-time windows vs the 2 367 ms anchored kernel clock, and later
set-up stages replace mem.rd).** Bytes 10 = 0xf9 / 0x73, 9 = 0x8b / 0x75 → pages Rec 1 → Set-up 2 (−7) → Custom 1 (+115 ≡ +3) → Set-up 1 (group −1) → Custom 1 (+1):
the law with wrap.  Readers in order: +1 ms task 10 (serial RX frame `0xc042420c` → `0xc04242b6/b7`, `0xc0424482`); +2 ms task 48: message layer `0x1049461c`,
builder block `0xc045505a`, KeyEvent copy `0xc0454f92` (`0x104b74ee/f8`), controller handler `0x105e562e` on the record copy `0xc0455004` (+10 = `0xc045500e`;
`0x105e5a94`, lever test `0x105e7536`, slot 5 `0x104b7452`), the **per-state listener dispatch `0x105e5796..0x105e5804`** (objects from `0x105e4b84/0x105e4bb8(this+0xb8)`,
vtable slots +0x28 accepts / +0x30 handle), then **`0x102aeff8` entered with the record** = slot 13 of mode-class vtables `0x10719a10` / `0x1071a380` and slot 7 of
`0x10719d78` / `0x1071a6d8` (the M35 mode-class region): the menu's dial consumer, a 0x470-byte key-record handler (states 0/1/5/0x18/0x25 → this+0x380..,
then a virtual-call chain; the KeyEvent copy ctor `0x1059650e` inside); +6 ms task 58 resolves the next mode object (`0x102b2ddc`, table this+0xa0, 168 entries)
and the UI stack rebuilds; flip at +150 ms.  The arithmetic (index + signed byte mod 14; group by sign) is in `0x102aeff8`'s callees — not followed (M67 #1).
The task-2 readers of M65 are `0x1059670a(this, id)` (ids 0x2a–0x36, jump table `0x10794e04`): case 0x2a = sign(value) > 0 'forward', next case = value < 0 'backward'.  **Item 3 (STATIC).** The
KB536C command set on channel 3 (every call site of `0x9f8d0` / `0x9f974` / `0x9f87e` / `0xa0554`): 0x31 → 0x34100 (8), 0x32 → 0x34108 (8),
0x33 → 0x34100 (16), 0x38 → 0x34114 (1), 0x39 → 0x34115 (4), 0x3a → 0x3411b (4; byte 3 = dial A), 0x3b → 0x3411f (1), 0x60/0x61 → 0x3412c, 0x63
→ 0x34128 (capability byte: bit 8 gates the 0x38–0x3b class), 0x64 → 0x34119 (2), 0x65 → 0x34137 (4), 0x6a/0x6d (1), 0x70–0x73/0x78 (second
primitive `0xa0554`), 0x91/0x93 → 0x3413c (class 0x90–0x9b), 0xc5/0xc7 (command only, class 0xc0/0xc5–0xce), 0xef; bulk 0xff exchanges 13 →
0x34113, 14 → 0x34140 (byte 4 = dial B), 32 → 0x34100.  The FM3 image (update tail 0xa80000, decoded again: SP 0x200037b8 / reset 0x231)
compares none of these codes in any cluster (0x64 = 100 is a constant; the one `subs #0x31` lies in data), and its code references MFS
channel 4 only (0x40038408, the 16-byte CSIO frame of M52) → the FM3 does not serve channel 3 (bounded negative); the **MB95F698K** (F2MC-8FX
QFP, sensor side) is the inferred device — its firmware is not in the update file, so the switch map stays UNKNOWN with the chip named.
**Item 4 (STATIC + M51/M52).** Record `0xc0454f88` bytes 0–11 = payload 0–11; bytes 12–13 derived in the loop `0x104b7fb4..0x104b8044` from the
ROM descriptor table `0x1077c068` ((9, 0xff), (10, 0xff), (0, 0xff), (1, 0x1f), (1, 0xe0), …) and the record history (+0x228 / +0x232) —
constant 0x0f / 0x08 in every run; bytes 14–16 in the loop `0x104b8196..0x104b825c`: two state objects at record + 0x10c / + 0x144 answer
virtual queries 0 / 1 / 5 / 0x38 / 0x39, the answers go through the key entries of ids 0x31 / 0x32 / 0x33 (`0x104b7280`) with a changed flag
(XOR of the two objects); key table `0x10781084`: 0x2c–0x2e = byte 11 bits 0–2, **0x2f = byte 12 & 0xf**, 0x30 = 13, 0x31 = 14, **0x32 = byte 15
& 0xf**, 0x33–0x35 = byte 16 bits 0–2.  So image byte 12 is not payload 12 (M65's open point dissolved) and the 4-bit position counter of
payload byte 1 (sub-CPU 0x34108, byte 15 = clamp(payload 1, 0, 15) per M51) is **key id 0x32 — the mode dial**; M64's "0x2f = mode dial"
withdrawn (0x2f's nibble = 0x0f constant, meaning UNKNOWN).

## 54. M67 — the page arithmetic's callees, the zoom question closed as "no oracle", the report field table, the report objects behind the derived bytes (EXECUTED / STATIC)

Report `K5II_M67_REPORT.md`; tests R65a–b.  **Item 1 (EXECUTED call trace `_m67a/b/c` + STATIC).** +2 ms task 48: mode-class handler `0x102aeff8` → current page object's slot `0x10230028(page, record)`
queues a UI event (KeyEvent copy); the only task-48 dial-id queries are the auto-off reset (`0x105ec098` slot 5 → `0x105d19f4(1, 0x2b)`, 60 s).  +4 ms **task 2**:
UI stack → page handler `0x102079ca(page, sub-code, value)`: sub-code **0x2f = forward, 0x30 = backward (count = value, tail `0x10207c62` `mov r11,r7`), 0x2d =
group, 7/8 = one page** → **ring stepper `0x10230824(this, tab, dir, count; flags)`**: i = index of the tab id in the ring `0x1000ad2c` = [1 2 3 4 5 8 9 a b c e f 10 11]
(15-ring `0x1000ad80` with 0xd; movie rings `0x1000ad64`/`0x1000adbc`), step = count mod len (`div0u` + 32 `div1`), new = i ± step, wrap once (≥ len → −len; < 0 →
+len), return ring[new]; group branch = hand-written next/prev table (Rec → 8 / 0xe, 8 → 9 / 1, Set-up → 0xe (0xd) / 8, Custom → 1 / 9) → `0x10207e1a` → **DM slot 67
`0x102b1474(dm, tab id)`** (vtables 0x10719a10/0x1071a380 slot 67, 0x10719e40/0x1071a7a0 slot 5) → `0x102b2f12` post dm+0x3a8 + flag 0x800.  +6 ms task 58: DM loop
(`0x102afd5c`: `0x102b2f32/3a/24`) → `0x102b1c96(dm, tab id)` → chooser slot +0x180 → `0x102b2ddc`/`0x102b2e18` (tab id ↔ page object) → new page init → flip +150 ms.
Posted ids 0xa, 0xe, 0x9, 0xe (Set-up 2, Custom 1, Set-up 1, Custom 1) = the pages seen; Rec 1 −7 → −7+14 = 7 → 0xa, Set-up 2 +115 mod 14 = 3 → 0xe.  The
KeyEvent → UI-event conversion (sign → sub-code, magnitude → value) is INFERRED from the stepper's arguments.  The report-object arrays at record+0x10c/+0x144
were null in the runs.  **Item 2.** No offline step remains for the zoom job (descriptor fully mapped,
outside models 1:1 only, 13-bit width register): closed as "no oracle" with the three things that would settle it (a register-level
description of this converter generation, a camera observation of the zoom view, a sibling firmware's zoom descriptors).  **Item 3
(STATIC).** The main CPU reads the sub-CPU report through a **field table `0x1077c078`** (8 B per id: payload byte, mask, shift; ids 10 /
0x24 / 0x3d = 16-bit little-endian pairs via `0x10493990`) from the report class (vtable `0x1077d9ec`: slot 5 getter `0x10496462`, slot 7
boolean `0x104964ba`; 118 getter call sites): id 0 = byte 0, **1 = byte 1 bits 0–4 (5-bit position counter)**, 2–5 = byte 1 bits 5–7, 6/7 =
byte 2 nibbles, 8/9 = byte 3 nibbles (pad = low nibble), 0xa–0xe = byte 4, 0xf–0x17 = byte 5 bits, 0x18 = byte 6, 0x19–0x1d = byte 7 fields,
0x1e = byte 8, **0x1f/0x20 = byte 9 nibbles (dial A), 0x21/0x22/0x23 = byte 10 bits 0–3 / 4–5 / 6 (dial B)**, 0x24 = bytes 11–12 pair, 0x25–0x2c
= byte 13, 0x2d–0x33 = byte 14, 0x34–0x37 = bytes 15–18, 0x38–0x3c = byte 19, 0x3d = bytes 20–21, 0x3e–0x47 = raw bytes 0–7 again.  So the
dials are whole-byte keys to the KeyEvent path (key table) and nibble / bit fields to the field readers — the sub-CPU's own split
(`0x92086`, `0x90522`).  KB536C's state bytes 0x34100–0x3414f (`m67_subrefs.txt`): written only by the answers and the resets; its own
readers: 0x34102 (type, 24 sites), 0x34104–7 (sequencer), 0x34108 (dial-B sum, state machine), 0x34109 (`0x92096` → 0x346d5), 0x3410b–e
(ADC-like readers), 0x3410f (`0x9f866` |= 0x78 when 0x3412a == 8; `0x9e770` & 7), 0x34114 (18 bit tests: bit 2 bulk variant, bit 4 class
gate), 0x3411f (bit tests); 0x34119–0x3411d and 0x3411e (beyond `0x92086`) are relayed untouched.  **Item 4 (STATIC).** The two "state
objects" at record + 0x10c / + 0x144 are the **current and previous report objects**: the builder's loop `0x104b8196` queries fields 0, 1, 5,
0x38, 0x39 and writes record bytes 14 / 15 / 16 through key ids 0x31 / 0x32 / 0x33 (XOR of current and previous = changed flag) → **key 0x32
= byte 15 & 0xf = clamp(field 1) = the mode dial**.  M66's loop `0x104b7fb4` was mis-attributed: it merges five pending edge bytes
(this+0x228.., flags +0x22d..) into the records at +0x39 / +0x4a / +0x5b.  Byte 12's consumer `0x104b8488` compares its nibble (key 0x2f) with
0, 1, 2, 3, 9 (0x0f = none); its writer not isolated.  The builder's first part computes the KeyEvent's four images from the record
history (records at +0x28 / +0x39 / +0x4a / +0x5b of the input-task object, current offset at +0x214).

## 55. M68 — the UI facade's virtual key ids (the dial sign → id, magnitude → value), the report fields by consumer, record bytes 12–13, the dial fields' two readers, the histogram page (EXECUTED / STATIC)

Report `K5II_M68_REPORT.md`; tests R66a–c.  **Item 1 (STATIC + `_m68a`).** The UI input poller `0x10596f80` (task 2, +4 ms) scans **virtual key ids
0x2a..0x36** through the facade thunk table `0x10794da4` (+0x30 = `0x1059670a` active?, +0x38 = `0x105969ae` value, +0x40 = `0x1059650e` KeyEvent copy)
and appends {id, value} entries at this+0x448 (count +0x600).  Jump tables `0x10794e04` / `0x10794e38`: **0x2d / 0x2e = key 0x2a (front dial) value > 0 /
< 0, 0x2f / 0x30 = key 0x2b (rear dial) value > 0 / < 0, value = |slot-6 value| (negated when negative)**; 0x2a–0x2c / 0x32–0x36 = "key 0x24 / 0x2f / 0x30 …
changed" detectors with stores `0xc0006a1c..44`.  So the page handler's "sub-codes" 0x2f / 0x30 / 0x2d (M67) are these virtual ids — the last link of the
dial chain is read: switch byte (signed count) → KeyEvent key 0x2b → virtual id 0x2f/0x30 + |count| → page handler → ring stepper.  The 0x2f / 0x30
constants inside `0x1059650e`'s function are key ids (detectors 0x32 / 0x34), a numerical overlap.  EXECUTED: dispatcher entries from `rp 0x105970a6`
with 0x2a / 0x2b at every report; sub-CPU-encoded script bytes (0x06, 0x86, 0x20, 0x10) → Set-up 1 (+6), Custom 1 (−122 → −10 → +4), Rec 1, Playback —
the two's-complement law holds.  **Item 2 (STATIC).** Field consumers: the controller's two state decoders `0x105de4b0` / `0x105dff48` (nearly all
fields), ~30 UI-side wrappers `0x104f4b82..0x104fbf0e` (one field each; live report object via `this+0xc`/`0x10494632` or the mirroring setting via
`0x104fbdc2`), the builder's derived part `0x104b96ee` (0x19–0x1c, 0x22), the status formatter `0x1054c29c`/`0x1054e414` (0, 6, 8, 9, 0xa).  Named by
the key scripts: field 0 = button byte (bit 6 OK, 7 MENU), 6/7 = byte 2 (INFO bit 0, playback bit 1), **8 = pad nibble**, 0x12 = lever, **1 = mode-dial
position (5 bits)**; field 0x3d (bytes 20–21) formatted "-%03dm" (focus distance, INFERRED); fields 0x1f/0x20/0x23 read by `0x103591c6` as a 3-way state
(low nibble 3 / 5 / other) + flag.  No strings in the UI code.  **Item 3 (EXECUTED write watch + STATIC).** Byte 12 ← `0x104b8164`, byte 13 ←
`0x104b817c` (task 48), copies by `0x104b74fc`; byte 12 = `0x104b8488(this, record byte 4 & 0xf)` (payload byte 4 low nibble = sub-CPU 0x3410c bits 0–3,
key 0x19): compares 0/1/2/3/9 → enumeration, 0xf for the model's 0; byte 13 = `0x104b7b04(byte 12)` = table `0x107812d4`[byte12 − 5] ∈ {3, 5, 0xf, 4, 0x10,
0xff, 0xd, 9, 8} else 2 → 8.  **Item 4 (`_m68a`).** The field wrappers read the **0x46 report store** (copies at 0x8023d308..), the KeyEvent path the
switch record: field 0x21 (byte 10 bits 0–3) read by `0x104f7b24` (task 58, every page change) found 0 — the scripted bytes never reach the 0x46 store
in the model; which reading (nibbles / sign-magnitude / signed count) matches the real device stays UNKNOWN.  **Item 5 (`_m68h1`, 600 M).** Mode 1 at 45 883 ms, first frame 45 899 ms, then task 50 computes ~590 M instructions without the histogram page (READY at the end); hot
path `0x105b39ec` (two float conversions `0x105b38e2` → `0x106ecb5e` per sample) from the loop at `0x105b396a`; sample count not derived; the 1.6 G run `_m68h2` (1.64 G total, read after M69) gave the same picture: task 50 executed 1.58 G instructions, camera time 45.9 → 124.7 s, two frames, no histogram page;
the loop does not terminate on the model's full-size planes — on the camera its input must differ (reduced plane / hardware sample table / unknown unit): UNKNOWN.

## 56. M69 — the dial bytes in the 0x46 store, the remaining virtual key ids, payload byte 4 on both CPUs (EXECUTED / STATIC)

Report `K5II_M69_REPORT.md`; tests R67a–b.  **Item 1 (STATIC + `_m69a/b`) — CORRECTION of M67 §3.1 / M68 §2.** The UI wrappers' copy routine `0x10494632` takes **22 bytes** from the message store
(index word store+0x11c, slot +0x84): **message 0x42**; siblings `0x1049457a` 5 B (0x40, +0x10c/+0xa4), `0x104945d6` 11 B (**0x41 switch image**, +0x114/+0xd4),
`0x1049468e` 25 B (0x43, +0x124/+0x34), `0x10494746` 91 B (**0x46**, +0x134/+0x74); 0x46 has its own field table `0x1077c4a0` + getter `0x104968bc`.  So the field
table `0x1077c078` decodes **0x42**, the KeyEvent path 0x41: different messages.  EXECUTED: 0x46 posts (7) changed nothing for the readers; a scripted 0x42
(bytes 1 = 0x0a, 4 = 0x29, 9 = 0x35, 10 = 0x47, 19 = 3) was read verbatim (field 1 = 10, 0xa = 0x29, 0x21 = 7).  KB536C 0x42 TX handler `0xdab6a`: chunk 0 ←
`0x34500..05` (byte 0 = state code 0..0x11, setters `0xde27c..`), 6 ← `0x34a46`, 7 ← `0x34506`, 8 ← `0x34a12`, **9 ← `0x34507`, 10 ← `0x34508`** (written only by
the init `0xddf34/3c` → reserved zeros), 11–12 ← `0x340dc`; chunk 1 ← `0x3450b/c`, `0x34a40/43/4c`, `0x3450e/d`…; part 3 ← `0x34527/28`, `0x346c6`, `0x3450f..12`.
0x42 = the sub-CPU's status report.  **Item 2 (STATIC).** The UI event id space = physical key ids 0x00–0x29 (the poller
`0x10596f80` walks them from 0x29) + virtual ids 0x2a–0x36.  Detectors (`0x1059670a`, table `0x10794e04`): 0x2a = key 0x1a changed (byte 4 bits 4–5, store
`0xc0006a20`), 0x2b = key 0x1b (byte 4 bits 6–7, `0xc0006a24`), 0x2c = key 0x24 (byte 6 bits 0–1), 0x2d–0x30 = the dials (M68), 0x31 inactive, **0x32 = key 0x2f
(record byte 12 nibble)**, 0x33 = key 8 (byte 1 bits 4–6), **0x34 = key 0x30 (byte 13)**, 0x35 = key 0x32 (byte 15 nibble = the mode dial; gated by the sysparam
`0x104f78c6`, store `0xc0006a34`), 0x36 = key 0x33 (byte 16 bit 0) — the position switches as "moved" events.  Listeners (`ldi:8 #id,r12; cmp r12,r9`): 0x2d/0x2e/0x2f/0x30
→ 10 / 7 / 19 / 13 handlers (menu page handler, playback screens, editors, Live View); **0x32 → 38, 0x35 → 37** (nearly every screen; the menu page handler
requests mode 0x12 / 0xad); 0x2a, 0x2b, 0x33, 0x36 → 2 each; 0x31 → 1.  **Item 3 (STATIC + EXECUTED).** Sub-CPU: `0x3410c` (payload byte 4) − 1 indexes a
54-case table `0xf1b4c` at `0xd1ada` (8 × 16-byte parameter rows of `0xf3314` → `0x341b0`; a 66-case sibling `0xf3294` at `0xd1b74`), `0x91ed4` sums its bits 2–6 with
`0x3410d & 0x7f`, `0x34111 & 0x1f`, `0x34112 & 0x7f`, `(0x34109 & 0xf)·4 + 40` into `0x3f014` → a lens-side code (INFERRED).  Main CPU: key 0x19 (bits 0–3) →
byte 12 = `0x104b8488`: **0–3 → 4, 9 → 8, else itself** (the all-ones model payload gave 0xf), byte 13 = `0x104b7b04` table `0x107812d4`[b12 − 5] (0xf → 8; 4 → 2;
8 → 4; 5 → 3); keys 0x1a/0x1b (bits 4–5 / 6–7) → virtual 0x2a/0x2b.  Consumers of key 0x2f: the controller's mode handlers `0x105e6194` / `0x105e6226` (→
`0x105e5b92(1/2)` set-up chain) and `0x104ba83c`; key 0x30: `0x104b7616`; both → virtual 0x32 / 0x34 with 38 UI listeners.  EXECUTED (`_m69b`, switch-image byte 4): nibble 1 → bytes 12/13 = 4/2, 9 → 8/0xff, 5 → 5/0x10 (table targets resolved: 5→0x10, 6→0xf, 7→9, 8/9/0xd→0xff, 0xa→5, 0xb→0xd,
0xc→3, 0xe→4, 0xf→8, else 2); the class change makes the Rec menu leave to the shooting status bar (frames 55.9–65.6 s: RAW/RAW+, green dot, 'AF --', dial
symbol) and class 8 switches the display off at 68.7 s.  The 0x46 byte-4 sweep (`_m69a`) changed nothing (record byte 4 is 0x41's).
