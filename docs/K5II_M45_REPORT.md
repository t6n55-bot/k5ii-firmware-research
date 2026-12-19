# K5II — M45: the hand-back is a three-minute screen timeout that the emulated clock skips

PENTAX K-5 II v1.04, main image sha256 `c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c`. Offline only.
Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. 2026-11-14. Items 1–2 of `K5II_M45_RESEARCH_BACKLOG.md`.
Investigation notes: `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §31.  Tool: `interfaces-branch/tools/p3ntax_m45.py` (hooks on the
manager's event handler, its "presented" and mode-entry steps and the finished-check; on top of `p3ntax_m44.py`).

## 1. Result in one paragraph

> **Correction (M47 pass, 2026-11-14; `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §33–§34):** the display server's byte +0x7e is the display ON state (`0x104a8f0e` display_on_impl / `0x104a8ff4` display off; `0x104a92d0` is a hold toggle), not a flip-pending latch or apply guard; the alarm-23 finding stands.

**Item 1.**  The event that reaches the finished-check is an **alarm expiry**.  Right after presenting a session-owned screen
the display manager starts **alarm 23 with 180 000 ms** (`sta_alm` aid 0x17, almtim 0x2bf20, by task 58 at 53.3797 M and
again at 53.3809 M); when it expires, its handler (`0x101f4bbc`) sets the manager's flag 91 bit 0, the event word 0x1 reaches
the handler branch at `0x102b01b6` (dm+0x3ac == 0) and the finished-check runs.  In the camera that is the **three-minute
screen timeout** — the menu stays until a key or three minutes.  In the emulation it expired **2 500 instructions after the
present**, because the kernel's idle fast-forward (`_advance_time`: when every task is blocked, jump the virtual clock to the
earliest deadline) ran straight to the alarm's deadline, there being no other deadline and no concept of "a key arrives in
600 ms".  Every hand-back seen since M38 — the editor's (M38), the playback menu's (M40–M44) — is this timeout skipped by the
model, not a firmware rule.  Two repairs were tried: bounding the fast-forward by the next instruction-timed key changes the
session's state at the key (its own timers, which the fast-forward used to run through, no longer fire first: the MENU press
then produced a manager signal 0x2001c instead of the session's 0x30012), and a key script in virtual milliseconds
(`P3NTAX_KEY_SCRIPT="3000ms:0x07;…"`, anchored at the 32 M-instruction power-on point) delivered released-only records
because the firmware moves the kernel's time base when it sets its clock from the RTC (the virtual time at the end of the
run is *earlier* than at the anchor).  Both are left in the runner as opt-in, documented as not yet trustworthy; the
instruction-timed script keeps its old behaviour.  **Item 2.**  The mode object of the playback menu is `0xc0459910`, class
vtable **`0x1070c70c`** (read at the "presented" step and at the finished-check; the `0x1070b30c` of M44 was a stale read), one
of eight mode classes built by the screen factory `0x102a5e70` (constructors `0x102046ac` … `0x1021c1a4`, the last chosen after
a compare with 0x18); its +0xb0 and +0xe8 methods are the constant-1 `0x1022ffd6` / `0x1021c102`, so for this class
"finished" simply means "the timeout fired".  Tests R41a/R41b; suite 88/88.

## 2. What was established

| item | label | fact |
|---|---|---|
| the alarm | EXECUTED (`_m44e` kernel trace) | after the apply (53.3645 M) the manager (task 58) runs `sta_alm(aid 0x17, 180 000 ms)` at 53 379 745 and 53 380 906 (`0x101f4b8e`), sets flag 62 bit 2 for the display device task 45; the kernel's `_advance_time` then jumps the virtual clock to the earliest deadline (`time` events at 53 382 170 / 53 382 280), the alarm fires (`0x101f4bbc`, 32 instructions) and sets flag 91 bit 0 (53 382 280); the manager wakes, event word 0x1, finished-check, exit path at 53 382 312 |
| event words | EXECUTED (`_m45a`) | the handler branch at `0x102b01a2` sees 0xa000 ×2, 0x108, 0x1, 0x80, 0x2000 in the window; the finished-check follows the 0x1 |
| the mode object | EXECUTED (`_m45a`) | dm+0x9c = `0xc0459910`, first word `0x1070c70c` at the presented step (53 380 906, rp `0x102b0188`) and at the check (53 382 312); mode-entry step `0x102b0568` at 53 380 906 / 53 382 312 / 53 390 635 |
| the classes | STATIC | screen factory `0x102a5e70` constructs the mode object by screen id: ctor sites `0x102a6042` (`0x1070aff8`), `0x102a6068` (`0x1070b5d8`), `0x102a6090` (`0x1070b9cc`), `0x102a6176` (`0x1070c70c`, after `cmp #0x18`), `0x102a6294` (`0x1070bec4`), `0x102a62c4` (`0x1070c0cc`), `0x102a62f4` (`0x1070c2e4`), `0x102a6326` (`0x1070c4ec`); slot +0xb0 = `0x1022ffd6` (ret 1) in all eight, slot +0xe8 = `0x1021c102` (ret 1) in `0x1070c70c` |
| the clock | EXECUTED | the kernel's `now` is 0x90 at 2.8 M instructions and 0x56679ceb at 29.3 M (the firmware sets its clock from the RTC: `time_base` moves); the end of `_m45c` reads `now` = 1 449 812 469, earlier than at 32 M — millisecond-anchored keys cannot rely on a fixed origin yet |
| bounded fast-forward | EXECUTED (`_m45b`) | with the idle jump bounded by the next instruction-timed key: at the MENU record the manager signals `0x2001c` (not the session's `0x30012`); the session had not reached the state it had in the unbounded runs; the GPIO edges at 56 M were not reported |
| ms keys | EXECUTED (`_m45c`) | `3000ms:0x07 … 6050ms:idle`: five reports at 38.45–38.83 M, all released; the edge logic ran (idle jumps "to the next scripted key in camera time") but the pressed images were not due under the moving time base |

## 3. What this means

The display manager behaves like the camera: session-owned screens live three minutes or until a key.  What differed was
the emulated clock: with nothing runnable, the kernel jumps to the next alarm, and a three-minute hold becomes two thousand
instructions.  Walking a menu therefore needs a timeline model in which scripted keys and firmware alarms share one clock
without disturbing the firmware's own RTC handling — the instruction-timed script must map to camera time (one tick per
20 000 instructions) *and* the fast-forward must stop at the next key, while the session's own timers still run in the
meantime.  `K5II_M46_RESEARCH_BACKLOG.md` item 1.

## 4. Runs

`_m45a` (event words, mode object), `_m45b` (bounded fast-forward, instruction keys), `_m45c` (millisecond keys);
5–6 min each.  Runner/kernel changes: `Kernel.idle_limit` (opt-in clamp of the idle jump, used only by 'ms' keys),
`P3NTAX_KEY_SCRIPT` 'ms' entries (`P3NTAX_MS_ANCHOR_T`, default 32 M); the standard regression after the changes: 1197 s, exit 0, 0 tracebacks, 60 tasks / 220 services; RTOS suite 88/88, emulator 34/34, atlas 91/91.
