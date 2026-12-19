# K5II — M28: the validity markers, mode `0x30001`, and the display-manager stop handshake

PENTAX K-5 II v1.04, main image sha256 `c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c`. Offline only.
Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. 2026-11-03. Items 1–2 of `K5II_M28_RESEARCH_BACKLOG.md`.
Investigation notes: `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §12–§14.

> **Correction (M29, 2026-11-10).** The stop handshake, the backup-memory writes and the command `0x02` exchange described
> here were steps of the firmware's **power-off sequence**, triggered by the pipeline's legacy host key injections (a DOWN key
> record and DOWN switch frames posted just before the M26 phase): a key event before the UI has started makes the controller
> request state 0.  The chain itself (device first-start wait, stop request, `0x01110002`, loop return) is real firmware
> code; its role is shutdown, not the shooting-mode start.  The `CPUCOM ERROR … Code:7` was a kernel-model artifact.
> See `K5II_M29_REPORT.md` and investigation §15.

## 1. Result in one paragraph

The three validity markers that gate mode `0x3000a` are the persistent settings object's **date/time set**, **language
set** and **home city set** flags (`0xa55a5aa5` words at `settings+0x1c/+0x20/+0x24`, settings = startup object → holder
`+4` → `+0x14`); mode `0x3000a` is the firmware's **initial-setup mode**, whose display-manager mapping opens the language
screen (0x6b), then home city (0x6a), then date/time (0x6c).  With the markers modelled as set (RECONSTRUCTED memory
state) the firmware's classification takes result 1 and chooses mode code 2 → state **`0x30001`**, the normal shooting
state (its screen is 0x12).  The dispatcher ↔ display manager handshake was stuck one level deeper than M27 saw: the
manager's `0x2000` handler keeps re-posting until its display device object reports stopped, but the device's task never
reached its event loop — it waits, once at first start, for bit 2 of its own flag (61), a bit that **no code in the ROM
sets by any literal pattern and that no run ever produced** (UNKNOWN producer, most likely a driver or hardware
completion).  With that one event modelled (RECONSTRUCTED) the whole chain runs on firmware code: device loop → stop
handled → `+0x404 := 0` → request `0x01110002` to the manager → exit path → the manager's loop function returns →
acknowledgement on flag 89 → the dispatcher continues.  The next boundary is a sub-CPU exchange: command `0x02` is now
sent with a 14-byte payload and the link model's 1-byte acknowledgement fails the firmware's frame check (console
`CPUCOM ERROR … Code:00000007, Cmd:02, Size:14`), so the shooting screen is not drawn yet.

## 2. What was established

| item | label | fact |
|---|---|---|
| markers' location | STATIC+EXECUTED | settings object `0xc0405fe0` (= `*(*(startup+4)+0x14)`), inline words `+0x1c/+0x20/+0x24`, backing copy `*(settings+0xc)` = `0xc005a790` words `+8/+0xc/+0x10`; getters `0x10488374/88/9c`, setters `0x10488132/4a/62` via wrappers `0x1048d1bc/1e4/20c` (store `0xa55a5aa5` for nonzero, `0xffffffff` otherwise). §11's "setters `0x104883b0..`" were getters of the following words — corrected |
| markers' meaning | STATIC | `+8` date/time set (menu `0x10601f34`, year base 2012 at `0x107789b4`; cleared by `0x105ebef2` on clock-invalid), `+0xc` language set, `+0x10` home city set (`0x102627ea`, `0x10230c10`; settings ids `0x1a6..0x1a8`) |
| mode `0x3000a` | STATIC | the initial-setup mode: display-manager mapping `0x102a9efc` → screens 0x6b / 0x6a / 0x6c by the first unset marker, else 0x12 |
| mode table | STATIC | mode code → state id (`0x1079ad50`): 1→`0x30000`, 2→`0x30001`, … 0xb→`0x3000a`, 0xd→`0x3000b`, 0xe→`0x3000d` (full table in §12) |
| markers set | EXECUTED | predicate `0x105e8cce` true → handler `0x105e8bb4` → `0x105eb484(holder)` nonzero → mode code 2 → first transition `[1, 0x30001]`; state `0x30001` → screen 0x12 |
| handshake chain | EXECUTED | `0x2000` handler `0x102b0454`: `vt+0x1f8` → 1; `dev+0x404 == 1` → stop request `0x105331fa` (flag 61 bit 0, `dev+0x405 := 1`) + re-post + `dly_tsk(10)`; `dev+0x404 == 0` → exit `0x102b053e`/`0x102b0580` → loop returns |
| the blocker | EXECUTED+STATIC | device task 45 (`0x10533ee0`): bring-up, wait flag 62 bit 1 (manager's start), init calls, wait flag 62 bit 2 (manager's confirm), then — because the constructor sets `dev+0x406 = 1` — wait **flag 61 bit 2** forever at `0x105340ca`; only the event loop `0x10534130` consumes the stop bit |
| bit-2 producer | UNKNOWN | every `set_flg` goes through `w_set_flg(obj, ptn)` (`0x101f4e18`, the only `k_set_flg` user); all 32 patterns set on `dev+0x6b0` in the device module (`0x10531000..0x1053f400`) and all 8 unshifted pattern-4 sites in the ROM target other bits or other flags; the request method `vt+0x3c` (`0x10532a6c`, ids `0x01110001..21`, table `0x1078ecec`) sets bits 9/10/18/25/26/27/29 …; no run (M21–M28, 24 traces) ever set it |
| with the event | EXECUTED | device loop entered; stop posted once; `0x10534358` (`+0x404 := 0`); request `0x01110002` → `0x102b0d80`; exit path; manager acks flag 89 (`set 0x10`) and waits bit 1; dispatcher 59 runs on (mailboxes 3 and 6) |
| new boundary | EXECUTED | `CPUCOM ERROR Out = Code:00000007, Cmd:02, Size:14 / In = Cmd:02, Size:1`, repeated; task 10 retries transition records; UI task 73 not created; frame still the M26 Development Menu |

## 3. Host steps and models that changed

`p3ntax_m28.py` (new; runs the M26 pipeline with extra watch points): `P3NTAX_MARKERS=1` writes the six marker words at
the controller's startup classification; `P3NTAX_DEVICE_GO=1` sets flag 61 bit 2 once at the device task's wait; both are
labelled host steps in the summary.  `p3ntax_m26.py` gained the `EXTRA` / `ACTIONS` / `LIMIT` hooks (per-pc extras,
per-pc host actions independent of the watch cap, per-pc caps) and the `P3NTAX_SKIP_STEP2` guard; the M28 phase dumps its
raw watch data (`m21_traces/m28_raw<tag>.json`) before building the report so a reporting bug cannot lose a run.

## 4. What this does not prove

The markers' values on a real, set-up camera are a hypothesis (STATIC reading of their writers); the device's first-start
event is modelled, not found — its real producer (driver completion, panel ready, VSYNC …) is UNKNOWN, and `dev+0x406`
could also be cleared by a path not seen.  "The dispatcher continues" is EXECUTED; "the shooting screen appears" is not:
the mode's sub-CPU exchange (command `0x02`, 14-byte payload) fails against the link model.

## 5. Tests and files

`p3ntax_rtos_tests.py` **53/53** (R21–R23 added: markers → state `0x30001`; the handshake on firmware code with the one
modelled event; manager/dispatcher state afterwards — keyed on `m21_summary_m28g.json`, skipped when absent);
`p3ntax_atlas_tests.py` **91/91** (unchanged).  Runs: `_m28p` probe (watch points only),
`_m28m` markers (668 s), `_m28g` markers + device event (470 s).  Code: `p3ntax_m28.py`, `p3ntax_m26.py` (hooks),
tests.  Reports: this file, `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §12–§14, `K5II_M29_RESEARCH_BACKLOG.md`,
roadmap; memory notes updated.
