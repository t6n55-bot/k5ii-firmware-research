# K5II — M20 atlas audit and corrections (M21)

Audit of the M20 static atlas (`p3ntax_atlas.sqlite`) against the seven concerns of the M21 brief (§12). Each row gives the
original conclusion, the new conclusion, the evidence, the affected tools/reports and the regression impact. Nothing was
changed to improve statistics; every correction lowers a number or tightens a label.

| # | concern | original (M20) | finding | correction | affected | regression |
|---|---|---|---|---|---|---|
| A | 153 CONFIRMED functions never observed executing | class CONFIRMED = executed in a trace **or** curated name (any evidence) | 111 of the 153 carried a curated **STATIC** name, 1 INFERRED, 1 RECONSTRUCTED (the host allocator stub `0x101f55ae`); 41 carried curated EXECUTED evidence from earlier milestones' harnesses (atoi, Digital-Filter LUT, icon loader …) that the atlas traces do not cover | CONFIRMED now requires execution in an atlas trace or curated **EXECUTED** evidence; STATIC/INFERRED/RECONSTRUCTED names keep the name but the class is PROBABLE. Result: 3 695 CONFIRMED (was 3 807), 41 of them curated-EXECUTED-only (listed by `confirmed_not_executed`) | `build_p3ntax_atlas.py`, new builder check "CONFIRMED functions are executed or curated EXECUTED" | atlas tests 81/81 |
| B | 2 883 functions with extent ≤ 2 bytes | not analysed | 2 708 begin with `ret` (0x9720): single-instruction return stubs, 2 479 of them referenced from vtable slots (empty virtual methods — the generic Task vtable `0x106f0e44` alone has 14 such slots); 54 begin with `st rp,@-r15` and 36 with `jmp @r12` — these were **cut short by a following accepted entry** (135 in total have `walk_end > end`) and are suspect | counts recorded as `tiny_functions_le2` / `tiny_ret_stubs`; the 135 cut stubs stay CANDIDATE and are flagged by `overlap`; not promoted | stats, this report | none |
| C | 670 632 "indirect-call records", 623 183 "resolved statically", 33 623 direct calls | rows were counted, not instruction sites | **Duplicate rows**: a walk that overruns into the next function re-emitted that function's call sites under the first function's name. The export now emits only sites inside a function's cut extent. Unique call sites: **176 934** (9 647 direct, 759 tail jumps, 166 527 indirect; 140 198 resolved statically from `ldi:32 #fn,r12 ; call @r12`, 7 895 resolved dynamically, 25 238 unresolved; 25 368 indexed function-pointer loads kept with their displacement) | export filter `pc < end` for edges, data references, string references, I/O references; new builder check "call-edge rows are unique per site" (test G7); `data_references` 175 990 (was 810 834) | M20 report figures superseded (banner added) | tests pass |
| D | class vs evidence strength | — | after A: CANDIDATE/STATIC 18 414, PROBABLE/STATIC 18 455 (+1 INFERRED), CONFIRMED/EXECUTED 3 671, CONFIRMED with a curated STATIC role 23 (executed in a trace, role established statically — legitimate) | vocabulary kept; `confidence` of CANDIDATE stays LOW (test N11) | — | — |
| E | inferred targets presented as observed | `indirect-ldi32` resolution scanned back to the last `ldi:32` into the register without noticing intermediate writes | **263 sites** resolved statically to a target that contradicted the executed target | register-write invalidation in the walker (`writes_reg`); after the fix **0** contradictions (test G7) | `p3ntax_atlas_static.py` | — |
| F | truncated function boundaries | — | the `ldi:32 #label ; jmp @r` long-branch idiom had been fixed in M20; remaining truncation risk = the 135 tiny stubs of (B) and 10 461 `overlap` walks whose extent is cut at the next accepted entry (302 of them executed). 492 of 127 234 executed PCs (0.4 %) fall outside every accepted function (missed functions) | recorded; not changed (a cut extent never removes code from the inventory, it only shortens a size estimate) | — | — |
| G | speculative targets | — | unresolved indirect sites keep `to_fn = NULL` (test N5); `indirect-indexed` sites carry the r13 displacement only | unchanged | — | — |

## Other corrections surfaced by the M21 kernel work

| original | new | evidence |
|---|---|---|
| M20: `0x104f786e` has 140 static callers | 91 distinct callers (de-duplicated) | `callers 0x104f786e` |
| M20: wrappers `0x101f5510/0x101f5524` map to kernel codes −0x87/−0x83 "ref_mtx" by the standard µITRON table | they are **lock(id, tmout=−1) / unlock(id)** of a mutex (1 179 paired calls in the UI path, display lock `display+0x268`); the standard codes −0x87/−0x83 do not apply to this kernel's mutex extension | UI syscall probe; kernel model `tloc_mtx/unl_mtx` |
| M20: task object vtable at +0 | the task object stores the kernel task id at +0 and its vtable at **+0x10**; the trampoline `0x101f5944` calls slot 1 of that vtable (`Task::run 0x101f3802`) | trampoline disassembly; M21 run |
| M20: "the boot task creates and starts tasks" | the boot task only **creates** them (60 `acre_tsk`, no `sta_tsk` before the hardware poll); activation is a controller command path (`0x105e4ed0 → 0x101f41ce(task,1)`: set bit 1 of the task's private flag, wait for bit 2) | kernel traces; disassembly |
| M20 kernel-entry names −0xab/−0xac unknown | `0x100fb138(id, time>0)` / `0x100fbee0(id)` = alarm start/stop (INFERRED from the wrappers `0x101f4b78/0x101f4b9c`) | disassembly |
| M20: `.data` tail unrestored in M17–M19 | confirmed again by the executed crt0 under the kernel (byte-identical) | M21 run phase 1 |

## Reproducibility

Rebuild: `python3 build_p3ntax_atlas.py` (2.5 min) → 26/26 consistency checks; `python3 p3ntax_atlas_tests.py` → 81/81.
