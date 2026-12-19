# K5II — M29: the failing sub-CPU exchange, and what the normal branch does by itself

PENTAX K-5 II v1.04, main image sha256 `c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c`. Offline only.
Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. 2026-11-10. Items 1 and 3 of `K5II_M29_RESEARCH_BACKLOG.md`.
Investigation notes: `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §15.

## 1. Result in one paragraph

The `CPUCOM ERROR … Code:00000007, Cmd:02` that ended M28 was not firmware behaviour: the M21 kernel model had named two
tiny kernel services after the alarm codes in the service table (`stp_alm`/`ref_alm`), and its `ref_alm` emulation wrote
eight zero bytes through a register that happened to hold `0x84` — the serial unit's data register — so the next command
frame carried a stray leading byte, the link model answered it as a poll, and the firmware's byte-sum check failed.  The
two services clear and set bit 4 of the kernel's context state word and take no arguments; they bracket the firmware's
backup-memory flash write.  Modelled as a no-op lock pair, the exchanges pass (226 exchanges, 0 errors, empty console).
With that fixed, a second finding followed: the shutdown-like loop after the display handshake — command `0x70` every
500 ms — *is* the firmware's power-off sequence, and it was triggered by the pipeline's legacy host steps (a DOWN key
record and DOWN switch frames from M21/M23): a key event before the UI has started makes the controller request state 0.
So M28's stop handshake, backup writes and command `0x02` were steps of a host-provoked shutdown.  With the injections
removed, the normal branch (markers set) does this on its own: table download and state notifications to the sub-CPU,
immediate transition to state `0x30001`, its completion, two more sub-CPU commands, a 60-second alarm — and then it
waits for commands.  The UI stack that the result-0 branch creates at classification is not created here, and the
command that would create it has not been found (UNKNOWN; M30 #1).

## 2. What was established

| item | label | fact |
|---|---|---|
| error code 7 | EXECUTED | checker `0x104911d8` (byte-sum of n−1 received bytes vs the last) after the completion wait `0x1049117e` (codes 6 timeout / 5 unit error); failing exchanges had a 17-byte frame starting with `0x00` in the link model and a receive buffer `[0xee, 0…]` |
| the stray byte | EXECUTED | written at pc `0x104832ae` = `int #0x40` with kernel entry `0x100fc4f0` inside the backup-write routine `0x10483240` (mirror `0xc003cf20`, RAM-resident flash routines); the model's `ref_alm` emulation stored 8 zero bytes at r5 = `0x84` |
| the two services | STATIC | `0x100fd6c8` → `0x100f95b2` clears, `0x100fc4f0` → `0x100f95cc` sets bit 4 (PS.I) of `*(0x6a0142e8)+76`; no arguments; table codes −0x59/−0x5a (the standard stp_alm/ref_alm codes) — a lock/unlock pair (INFERRED name `dis_int_v`/`ena_int_v`) |
| model fix | — | no-op pair with trace events; a full lock model (no preemption / no host interrupt injection while locked) starved the activation phase and was dropped; kernel unit tests 24/24 |
| command `0x02` | STATIC+EXECUTED | controller client `0x104b8ec4` kind 7 → `0x1049dd28`: cmd `0x1077ee40` = 0x02, size 3, id `0x01070001`, payload `[00 20 00]` (pump pads to the 14-byte frame payload); the sender waits on its flag `+0x28` for the reply notifier `+0x14` |
| command `0x70` | STATIC+EXECUTED | power manager `0x105d1b20` → `0x10498af4`: cmd `0x1077e90c` = 0x70, size 4, id `0x01040001`; sent from `0x1061cf3e`: `for(;;){ 0x105d1b20(pm); dly_tsk(500); }` reached from `transition_consumer_stop` `0x105e5072` — the power-off sequence |
| the trigger | EXECUTED | transition `[1, 0]` requested by the input task 48 via `0x105e5f1c` right after the legacy host DOWN key record / DOWN switch frames (M21/M23 steps) — a key event before UI start → state 0 → shutdown; `P3NTAX_NO_KEYS=1` skips the injections |
| normal branch alone | EXECUTED | classification result 1 → self command (mbx 39), sub-CPU table download (cmd `0x05` × 6, id `0x010a0001`), state notifications (cmd `0x01`, id `0x01090001`), input task released, `[1, 0x30001]` requested at once, completed by the dispatcher (flag 96), then cmd `0x73` (id `0x01040007`), cmd `0x1e` (id `0x010a0001`), alarm 22 = 60 000 ms, wait on mailbox 39; the display manager comes up later (t ≈ 69.6 M), maps state 0 and opens its splash screens 0x1a/0xab; at the 60-s alarm its handler creates six dormant tasks |
| result-0 contrast | EXECUTED (`_m28p`) | the controller creates and starts tasks 62..73 (incl. UI task 73) at classification and requests the mode ~26 M instructions later, after the display manager is up |
| mode → display manager | STATIC | request method `vt+0x3c`: state → `dispmgr+0x3bc`, event bit 17 → `+8` → mapping `vt+0x1a0` → screen open; never invoked in `_m29g` (the transition completed before the manager was a listener) |

## 3. Host steps and models that changed

`p3ntax_rtos.py`: service names `dis_int_v`/`ena_int_v` for `0x100fd6c8`/`0x100fc4f0`, modelled as no-ops (the only
behavioural change: no memory write).  `p3ntax_hwmodels.SubCpuModel`: the first-byte writer of each frame is recorded
(`first_tx`, in `xlog`).  `p3ntax_m21.py`: `P3NTAX_NO_KEYS=1` skips the legacy DOWN key record and the DOWN switch frames
(the standard run keeps them: R12/R13/R19 depend on that path).  `p3ntax_m29.py` (new): observation module on top of
M28 — exchange entry/checker/error watch points with message payloads and sender call stacks, the transition loop, the
UI watch points (go command, pending screen open, screen factory), an optional `P3NTAX_REPLY02` reply hook (unused).

## 4. What this does not prove

The pair's real name is inferred from its bodies (the service table carries the alarm codes).  "Power-off sequence" is
read from the code path (`transition_consumer_stop` → power manager loop) and from the fact that a host key event
triggered it; the sub-CPU's expected answer to command `0x70` is not known.  The normal branch's UI start was not
observed: the result-1 branch idles waiting for a command whose source is unknown; the legacy host *session* steps of
the M21 UI phase were still active in run `_m29g` (they did not create the firmware's UI stack either).

## 5. Tests and files

`p3ntax_rtos_tests.py` **55/55** (R24a/R24b added: in the key-free run the firmware's own startup completes the `0x30001`
transition with no CPUCOM error and an empty console, and the kernel model no longer has the alarm names for the lock
pair), `p3ntax_atlas_tests.py` 91/91.  Runs: `_m29`, `_m29b` (diagnosis), `_m29e` (fix: 0 errors), `_m29f` (loop
callers), `_m29g` (no key injections).  Reports: this file, investigation §15, `K5II_M30_RESEARCH_BACKLOG.md`, roadmap;
memory notes updated; a correction note added to `K5II_M28_REPORT.md`.

> **M30 correction (2026-11-10):** the normal branch does not defer the UI stack to a mailbox command — the controller's handlers are
> the vtable slots of its listener interfaces, and the task stack is simply not part of the shooting start; the mode reaches the
> display manager as the value of the go command, which the pipeline's host go signal had pre-empted. `ctrl+0xa4`/`0x1061cfb4` is
> not a listener registry (power-manager helper). See `K5II_M30_REPORT.md`.

> **M31 correction (2026-11-10):** the state-0 request after the legacy key injections was the camera's **auto power-off**: alarm 22
> (60 000 ms, menu setting id 0x196, default 1 min) had expired on the idle virtual clock before the injected key record arrived, and the
> key handler's timer predicate (`0x105ebc16` → `0x105d1a3c`) then requests state 0. A key record inside the minute is pushed to the
> display manager instead. See `K5II_M31_REPORT.md`.
