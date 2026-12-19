# K5II object registry — correcting the deferred-activation model (M13)

> **M14 audit note:** the registry correction below is VERIFIED (471 / 0, incl. word and fall-through
> checks). One detail in "Where activation actually is" is **wrong**: `0x10611122` lies in the
> **service-command EXECUTOR `0x10610068`** (one caller, the service task loop), and `0x106163a2/0x106163f4/
> 0x106161e6/0x10614224/0x1060ce62` are **sibling command branches**, not steps of a show sequence. The
> genuine show sequence is **`0x1060c212`** (screen session) — executed in M14 (`K5II_menu_show_M14.md`).

M13 set out to recover the boot-time init of the "deferred-activation node" `0xc0006ebc` so the
firmware's own activation could fire (the M12 blocker). **Investigation shows that blocker does not
exist — it rests on a misinterpretation.** Offline; read-only. Reproduce: `p3ntax_registry_probe.py`.
2026-10-21.

## The correction (VERIFIED)
`0xc00778cc` is a **global object registry**, not a deferred-callback / active-screen / activation queue:
- the push helper **`0x106f0b6a`** (`*(0xc00778cc)` intrusive-list push) has **471 callers** across the
  firmware, pushing **diverse static objects** (`0xc0004594`, `0xc00045a8`, … — the same singletons the
  boot pointer-init table at `0x1000ac14` sets up);
- the walker **`0x106f0b2e`** (the routine that reads `node+4`/`node+8` and calls `node+8(node+4,2)`)
  has **ZERO callers** — it is never invoked in the normal firmware (dead / debug-only enumerator).

So every framework object links itself onto `0xc00778cc` via its `+0` field (bookkeeping — "I exist").
The Development-menu open routine's push of `0xc0006ebc` simply **registers the menu object** on that
list; `node+4/+8` legitimately stay `0` (the registry uses only `+0=next`).

## Consequences for the earlier milestones
- **M9.3 / M12 "deferred-callback queue":** the interpretation of `0xc00778cc` as the dispatch/activation
  path is **WRONG**. It is a registry; the walker that "dispatches" is never called.
- **M12 "deferred node needs boot static-init":** **there is nothing to recover** — the node carries no
  activation callback. `0xc0006ebc` is not covered by any bulk `.data` copy (it is in low `.bss`/data,
  zero-initialised), and no ROM reference sets `+4/+8`, precisely because those fields are not used for
  activation.
- The genuine M11/M12 results stand: the firmware **constructs** the menu object (installs the vtable at
  obj+0x58, sets selection=2) and the open routine **creates + registers** it. Those are real.

## Where activation actually is (refocused)
The open routine `0x106114F8` **creates + registers** the menu and **returns it**; it does **not**
activate. Activation (invoking `onOpen` = slot1 `0x10611674`, making the menu the event target) is the job
of the **caller** — the menu-engine *show* sequence. The open routine is referenced from **7 sites**
(`0x1060c290/4e6/4f2/508/528/5c2` in the base menu engine, and `0x10611122` in the Dev-menu show
function at ~`0x106110xx`, which calls it between other setup calls `0x106163a2`, `0x106163f4`,
`0x106161e6`, then `0x10614224`, `0x1060ce62`). So the activation + the dynamic vtable dispatch live in
the **menu-engine show/update path**, reachable by **static RE** — **not** gated on boot static-init.

This is a *better* position than M12: the false boot-init blocker is removed, and the remaining work is a
tractable static trace of the menu-engine show sequence for the `onOpen` virtual call and the event
target it installs.

## Status
- **M13 goal (recover node boot-init): N/A** — the node has no activation callback; the premise was a
  misinterpretation (now corrected, with reproducible evidence).
- **Net gain:** removed a wrong blocker; corrected the registry model; refocused the activation search
  onto the menu-engine show sequence (`0x1060c***` / `0x10611***`), a static-RE target.

## Deliverables
`p3ntax_registry_probe.py` (471 vs 0 evidence), this doc. Roadmap corrected.

## Boundary
Offline analysis only. No camera writes, no modified firmware.
