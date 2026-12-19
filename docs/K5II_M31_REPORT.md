# K5II — M31: the display manager's settle loop, switch-image pushes, and the one-minute auto power-off

PENTAX K-5 II v1.04, main image sha256 `c551371f44c89adc88efcffe245d34c2586c9dda6ab70ba7193018ac2c66899c`. Offline only.
Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. 2026-11-10. Items 1–2 of `K5II_M31_RESEARCH_BACKLOG.md`.
Investigation notes: `K5II_CONTROLLER_COMPLETION_INVESTIGATION.md` §17.

## 1. Result in one paragraph

The loop that ended M30 is the display manager's *settle* step: after a screen change it re-posts its event bit 15 every
10 ticks until it has received **two switch-image pushes** from the controller.  Those pushes are key records: the
dispatcher pushes one per transition, the controller's key handler one per sub-CPU switch report.  The idle pipeline
never produces a switch report, so the manager waited for ever.  The first attempt to feed one (after the M26 phase)
ran into the camera's **one-minute auto power-off**: alarm 22 (60 000 ms, menu setting id 0x196) had expired on the
idle virtual clock, and a key record after that makes the key handler request state 0 — which is also what M29 had seen
after its injected keys and misread as a "key before UI start" rule.  With two switch images delivered inside the minute,
the records are pushed to the manager, the stage word counts 0 → 1 → 2, the loop ends after 21 re-posts (not 56 000) and
the auto power-off timer is restarted by each record, as in the camera.  Screens 0x12, 0x1b and 0xab are created, yet no
LCD plane is written: the manager idles after the settle, the display device is asked for little and starts no transfer.
The draw trigger is the new boundary.

## 2. What was established

| item | label | fact |
|---|---|---|
| settle loop | EXECUTED+STATIC | handler `0x102afd5c`, event bit 15 of flag 91 (`+0x424`); re-post at `0x102b041c` (+ `dly_tsk(10)`) while `+0x388` < 2 and status bit 0x13 (`0x104f46c6(+0x374)`) set; 56 588 iterations in `_m31a` |
| stage word `+0x388` | EXECUTED+STATIC | incremented (sat. 100) by `0x102aeff8` = manager vt `0x10719a10` slot 0x34 ("receive switch image"); callers: dispatcher type-1 step (`0x105e6178` → `0x105e662c`, once per transition, t 29 102 060) and the key handler (`0x105e562e`, push site `0x105e5808`) |
| stage reset | EXECUTED+STATIC | request `0x01120053` → `0x102b1204`: `+0x388 := 0`, post bit 15; posted by screen class `0x107161b4` slot `0xb4` when screen 0x1b opened (t 31 386 683) — correction to M30: not a state store (`0x01120054` is) |
| screen sequence | EXECUTED | 0x12 at 29 323 437 (state `0x30001`); alarm 23 3 000 ms → 0x1b at 31 386 683; 30 000 ms → 0xab at 38.56 M; 15 000 ms → 0xab at 40.18 M (ids INFERRED: guide/status display, LCD power-save) |
| key handler | STATIC+EXECUTED `_m31d` | `0x105e5ee8` (UI stack empty and `ctrl+0x128` == 2) → `0x105e7536` switch 0x1e (table `0x1077bf18`: byte 5 mask 0x04; level `0x104b734a` active-low; read released) → `0x105e89dc` (mode change) → `0x105ebc16` (no key of `0x1079b280/0x1079b2d8`, no active element → auto-off timer expired?) → `0x105e5f1c` = record `[1, 0]` (power off); otherwise push to UI elements (`vt+0x28`, `vt+0x34`) and restart the timer |
| auto power-off | EXECUTED+STATIC | timer T = `status+0x34`: `+0x14` timeout from setting id 0x196 (table `0x1079b3cc`: 1/3/5/10/30 min or off), `+0xc` alarm, `+0x18` expired flag; started by `0x105e594c` → `0x105d19f4` after the transition = **alarm 22, 60 000 ms, t 29 140 199**; fired at 41 040 228 on the idle clock; a later key record → power off (`_m31c/_m31d`, t 81.49 M); M29 §15 reinterpreted |
| item 1 resolved | EXECUTED `_m31f` | switch images at re-posts 10 and 20 (t 36 193 802, 36 664 690): key handler normal branch, alarm 22 restarted (36 239 113, 36 671 634), pushes by task 48, stage 0 → 1 → 2, loop ends after 21 re-posts (40 `dly_tsk` blocks vs 56 606), manager waits on flag 91 (2.6 M insns vs 46.7 M); 257 s |
| item 2 boundary | EXECUTED | no plane write; manager histogram after the go = kernel wrappers; display units unchanged since boot; device task 45: four requests (flag 61 bit 22), sub-CPU traffic after its go, no transfer |
| device requests (`_m31g`) | EXECUTED | manager → device: `0x01110006` ×3 (via its request handler) and `0x01110008` (after the screen-0x12 mapping); device → itself: `0x01110008` ×5; timer fields read 60 000 / alarm 22 / not expired at both key records, restarted each time |

## 3. Host steps and models that changed

`p3ntax_m21.py`: the sub-CPU model is reachable from early instrumentation (`h.sub`).  `p3ntax_m31.py` (new): watch
points with register snapshots on the settle loop, the stage word and its writers, the manager's screen path, the key
handler's decision points, the device request method and the auto power-off timer; a per-instruction histogram of the
display manager task after its go; experiments `P3NTAX_SWITCH_IMAGES=n` (post n switch images after the M26 phase),
`P3NTAX_EARLY_IMAGES=n` (post one at the 10th, 20th, … re-post of the settle loop) and `P3NTAX_SWITCH_IMAGE` (bytes).
The switch-image bytes (all open) are RECONSTRUCTED; everything from the sub-CPU receive onward is firmware.  The
standard run is unchanged.

## 4. What this does not prove

The real sub-CPU reports its switch image on its own schedule (periodic or on change) — UNKNOWN; the experiment posts
two reports at chosen moments.  The screen ids' meanings are inferred from their timing.  The alarm-22 callback that sets
the timer's expired flag was not located statically (the expiry is observed through the predicate's result).  Screen
drawing has not been observed: the trigger after the settle is unknown.

## 5. Tests and files

`p3ntax_rtos_tests.py` **60/60** (R26a: the settle loop ends after two switch-image pushes; R26b: a switch image after the
auto power-off alarm requests power-off through the timer predicate, switch 0x1e reads released), `p3ntax_atlas_tests.py`
91/91.  Runs: `_m31a/_m31b` (observation), `_m31c/_m31d` (image after the alarm), `_m31e` (image too late), `_m31f`
(images inside the minute), `_m31g` (device requests and timer fields).  Next: `K5II_M32_RESEARCH_BACKLOG.md`.
