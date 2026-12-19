# K5II — M30: the firmware's own UI start — a deferred task stack, the mode as the go value, no host UI step

PENTAX K-5 II v1.04, main image sha256 `c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c`. Offline only.
Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. 2026-11-10. Items 1–3 of `K5II_M30_RESEARCH_BACKLOG.md`.
Investigation notes: `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §16.

## 1. Result in one paragraph

The "UI stack" whose creation M29 could not find in the normal branch is not part of the normal shooting start at all.
The startup command indexes a four-entry table with the classification result: results 0, 2 and 3 (initial setup, the
version display, the service branch) start the controller's UI task stack synchronously (`0x105e46fa`), while result 1
(camera set up, shooting mode) only sets a deferral byte that the dispatcher clears again at the `0x30001` step.  The
stack is created on demand later — by the key handler, by one more listener interface, and by the UI elements calling
back — all STATIC.  The shooting screen itself belongs to the display manager, and the mode reaches it in a way none of
the previous runs could show: the transition consumer gives a task that has not yet been started its **go command with
the state as the value**.  The pipeline's own host go signals had always pre-empted that, so M28/M29 saw a display
manager that "learned nothing".  With every host UI step removed (no session, no key, no go), the firmware gave the
display manager its go with `0x30001`, the manager gave the display device its go, mapped `0x30001` to **screen 0x12**
and created it — then screen 0x1b and 0xab — but no LCD plane was written: the manager ended in a re-post loop
(event bit 15 every delay tick) gated by a display-device condition.  That loop is the new boundary.

## 2. What was established

| item | label | fact |
|---|---|---|
| startup result table | STATIC | `0x105e5bb2` → `0x105e81b4` → `0x1079aacc[result]`: 0 → `0x105e5c34`, 1 → `0x105e5c06`, 2 → `0x105e5c16`, 3 → `0x105e5c62`; 0/2/3 call start-all `0x105e46fa`; 1 sets `ctrl+0x30` := 1 (`0x105e6d88`) |
| UI stack | STATIC | `ctrl+0xb8`; getters `0x105e4b84` (group A, 4 slots, factory `0x105e3ad2`: 0 ← `0x10348e90`, 1 ← `0x105cd480` display-manager proxy singleton, 2 ← `0x1060c428` screen manager) and `0x105e4bb8` (group B, 5 slots, factory `0x105e3ba0`, table `0x1079a664`); the getters create on first use |
| result-0 start | EXECUTED `_m30b` | start-all at classification: A0, A2, A3 + B0 at once, B1..B4 ~20 M instructions later; tasks 62..73 created by the controller task; the mode `[1, 0x3000a]` requested only after start-all returns (t 70.8 M); in `_m28p` the UI task 66 called the controller's interface `+4` (`0x105e5504` → `0x105e5f1c`) → `[3, 0x50000]` |
| result-1 deferral | EXECUTED `_m30a/c/d` | byte `+0x30` := 1 at classification; consumed by the dispatcher's type-1 step (`0x105e6798`, interface `+0xc` slot 0x14 = `0x105e5822`): cleared, state method `0x105e7736` skipped; no start-all, no factory-A call, no task created; only group-B element 3 created unstarted |
| on-demand creation | STATIC | key handler interface `+8` slot 0x1c `0x105e562e` (getters at `0x105e574a/5784/5796/57a6`); interface `+0x10` slot 0x1c `0x105e5858` (kind byte `+0x859` → `0x105e68e4` → `0x105e6c3a` → `0x105e5f1c`); interface `+4` slot 0x1c `0x105e5504` |
| controller "commands" | STATIC+EXECUTED | the handlers are vtable slots of the controller's listener interfaces (`ctrl+4/+8/+0xc/+0x10/+0x24`); the command dispatcher `0x105e1076` (table `0x1079a328`) never ran in any run — M29's "command on mailbox 39" reading was wrong |
| mode → display manager | EXECUTED `_m30c/d` | `0x105e4f30` → `0x105e4ea0/0x105e4eb8` → `0x105e4ed0`: if `0x101f41a8(elem+8)` == 0 then `0x101f41ce(elem+8, state)` — go with the state as value (`0x101f4160` stores it, sets bit 1); t 28 938 120: task 59 → display manager, value `0x30001`; manager → device go at 29 140 421; mapping `0x102a9efc(0x30001)` → screen factory id **0x12** at 29 323 437 |
| why unseen before | EXECUTED | the host go signal (M21 step) had set bit 1 first → `0x101f41a8` non-zero → the firmware's go-with-state skipped; the manager then mapped state 0 (M28/M29) |
| second delivery path | STATIC+EXECUTED | request `0x01120053` → handler `0x102b1204` (state → `+0x3bc`, flag `+0x424` bit 17), posted by screen classes' slot `0xb4` (`0x1025dace` vt `0x10712cac`, `0x1027778a` vt `0x107161b4`); in `_m30d` posted with state 0 during the pending open of screen 0x1b |
| §15 correction | STATIC | `ctrl+0xa4`/`0x1061cfb4` is not a listener registry: it stores a byte at `+4` and calls the power-manager helper `0x105d1a4e(*(+8))` |
| no host UI step | EXECUTED `_m30d` | host steps left: kernel/device models, boot task start, device-init poller parked, markers (memory state), device first-start event; firmware go chain 59 → 58 → 45; screens 0x12, 0x1b, 0xab created; **no LCD plane written**; display manager loop: 56 588 × `set_flg(91, 0x8000)` + `dly_tsk` at `0x102b041c` (handler `0x102afd5c`, condition `0x10533296(dev)` / `dev+0x416`); console `ID = 4653133, Value = 0` |

## 3. Host steps and models that changed

`p3ntax_m21.py`: `P3NTAX_NO_SESSION=1` (no screen-manager open / create session / session mode / session task start /
session go) and `P3NTAX_NO_GO=1` (no host go signals; the step is recorded as "EXECUTED only" with the tasks still
waiting).  `p3ntax_m26.py`: later modules may add extras (return addresses) to the four transition watch points.
`p3ntax_m30.py` (new): watch points with caller chains on the UI stack factories/getters/start-all/broadcast, the
deferral byte, the controller command dispatcher, the go command and go path, the display manager's state request
handler and the two screen classes that post it; captures every LCD plane the firmware wrote; `main()` sets the M30
pipeline defaults (markers + device event as the only UI-related host steps).  The standard run is unchanged.

## 4. What this does not prove

Screen 0x12 is created, not drawn: no plane write happened, and the display manager's re-post loop is read from the
trace, not yet understood (which device condition, whether a model is missing — the display device's first-start event
is still a RECONSTRUCTED host step).  The on-demand UI-stack creation paths are STATIC (no key was injected).  The screen
ids 0x1a/0x1b/0xab are not named.  The console line's id is not decoded.  The purpose of the deferral byte beyond
skipping `0x105e7736` once is INFERRED.

## 5. Tests and files

`p3ntax_rtos_tests.py` **58/58** (R25a: in the M30 pipeline the firmware's dispatcher gives the display manager its go
with `0x30001`, the manager gives the device its go and maps `0x30001` to screen 0x12; R25b: result 1 sets and consumes
the deferral byte, no start-all, no task after classification; R25c: result 0 starts the stack synchronously — A0/A2/A3
and tasks 62..73 by the controller task), `p3ntax_atlas_tests.py` 91/91.  Runs: `_m30a` (result 1, no session),
`_m30b` (result 0, no session), `_m30c` (result 1, no session, no go), `_m30d` (M30 pipeline, frame capture).  Raw
dumps `m21_traces/m30_raw_m30*.json`; summaries `m21_traces/m21_summary_m30*.json`.  Next: `K5II_M31_RESEARCH_BACKLOG.md`.

> **M31 correction (2026-11-10):** request `0x01120053` is not a state store — its handler (`0x102b1204`) resets the display manager's
> stage word `+0x388` to 0 and posts event bit 15 (the settle loop); the state store with bit 17 is the neighbouring case (`0x01120054`).
> The settle loop waits for two switch-image pushes from the controller's key handler, and the power-off after a key record in the
> idle pipeline is the camera's one-minute auto power-off (alarm 22). See `K5II_M31_REPORT.md`.
