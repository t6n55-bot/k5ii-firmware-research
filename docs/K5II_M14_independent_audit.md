# K5II M14 — independent audit of M13 (and of what M9.3/M11/M12 left standing)

Model transition: this audit was done from scratch against the ROM (`k5ii.rom`, K-5 II fw 1.04) with the
existing tools (`dis.py`, `xref.py`, `fr_emu.py`), before any M14 extension. Offline; read-only on the
firmware image. 2026-10-21. Labels: **VERIFIED-STATIC** (re-derived from the bytes), **VERIFIED-DYNAMIC**
(executed in `fr_emu`), **CORRECTED**, **UNKNOWN**.

## 1. M13's four claims

| M13 claim | audit result |
|---|---|
| push `0x106f0b6a` has **471** callers | **VERIFIED-STATIC.** 471 `ldi:32 #0x106f0b6a,r12` sites, every one followed by `call @r12` (`0x971c`/`0x9f1c`). *Tooling note:* my first pass encoded `call @reg` as `0x9700\|reg` (that is `jmp`) and found 0 — corrected to `0x9710`/`0x9f10`. |
| walker `0x106f0b2e` has **0** callers | **VERIFIED-STATIC, strengthened.** 0 `ldi:32` refs, 0 relative `call`/`bra` targets, 0 word (data) references anywhere in the image, and no fall-through: the preceding function ends in `ret`. It is unreachable except through a pointer never materialised. |
| `0xc00778cc` is a registry, not a queue | **VERIFIED-STATIC.** Exactly 2 references: the push (writes `node+0 = old head; head = node`) and the dead walker. The push uses `+0` only. |
| open routine `0x106114f8` registers but does not activate | **VERIFIED-DYNAMIC (M12 run re-checked + M14).** It constructs `0xc006c148` and pushes `0xc0006ebc`; `onOpen` is never called inside it. |

**List semantics (refined):** the pushed "node" `0xc0006ebc` is **not a free-standing node** — it is the
`+0x18` field of a 20-byte RAM record `0xc0006ea4` that is **row 21 of a 34-row ROM table at
`0x1000d388`** (`{rec, 0, 0, obj, dtor}`): row 20 `{0xc0006e90, 0xc006c090, 0x1060f464}` (service-command
object), row 21 `{0xc0006ea4, 0xc006c148, 0x106114c2}` (Development menu), row 22 `{0xc0006eb8, 0xc006c1b8,
0x10611c86}`, row 23 `{0xc0006ecc, 0xc006c21c, 0x10612258}`. Every sibling open routine pushes its own
`rec+0x18` (checked: `0x10611cce` pushes `0xc0006ed0 = row22 rec + 0x18`; `0x1060f4d8` pushes
`0xc0006ea8 = row20 rec + 0x18`). So the registry links *static per-object records*, consistent with M13.
**UNKNOWN:** the semantics of the 20-byte records and who reads table `0x1000d388` (no `ldi:32` of the base).

## 2. Corrections to earlier milestones found by the audit

1. **M13 located the "show sequence" in the wrong function (CORRECTED).** M13 said `0x10611122` sits in a
   "Dev-menu show function at `~0x106110xx`" that calls the open routine "between other setup calls
   `0x106163a2/0x106163f4/0x106161e6`, then `0x10614224/0x1060ce62`". The function containing
   `0x10611122` is **`0x10610068`, the service-command executor** (one caller: the service object's task
   loop `0x1060f704`); its body is a chain of `if (req[k]) { action; jmp common_tail }` branches, and the
   addresses M13 listed are **sibling command branches**, not steps of one sequence. `0x1061111a..0x1061112e`
   is the `OPEN_DEBUG_MENU` branch (`req[0x23]`, set by the text cascade at `0x1061005a`). The genuine show
   sequence is elsewhere: **`0x1060c212`** in the screen-session class (M14 doc). M13's *conclusion*
   ("activation is a static-RE target, not boot-init-gated") still holds; its *pointer* was wrong.
2. **M11 "Phase C: onOpen executes" was a partial execution (CORRECTED).** `ui_activation_state.json`
   records `status: "limit"` (1M instructions) for `onOpen`; it entered the draw builder but never
   returned — and could not have: the draw path uses the FR `bandl/bandh` bit-field memory instructions,
   which `fr_emu` did not implement (it stops with `UNSUPPORTED 0x8070`). M14 added them; `onOpen` now runs
   to completion (2.28M instructions) **under the framework**. M11's Phase B/D results are unaffected.
3. **M9.3 "no literal obj+0x58→slot0 dispatch site exists" is REFUTED (CORRECTED).** It exists:
   `0x1060c342: ldi:8 #0x58,r13 ; ld @(r13,r8),r12 ; ldi:8 #4,r13 ; addn #8,r12 ; lduh @r12,r4 ;
   ld @(r13,r12),r12 ; extsh r4 ; call:d @r12 ; addn r8,r4` — the six M9.3 scans were too strict about
   instruction order (the `ldi #4,r13` is scheduled before the `addn #8`). The handler-caching hypothesis
   is therefore not needed to explain anything; M14 also confirms dynamically that the handler is never
   written to RAM (B8).
4. **`0x1042bed2` (listed as a reference to `0xc006c090`) is code**, a coincidental byte match — not a
   table. **CORRECTED** in my own M14 notes before use.

## 3. What the audit confirms as the starting state for M14
- Object model (vtable at obj+0x58, `this` = object base, slot k fn at `vt+0xC+8k` with a 16-bit adjustor at
  `vt+0x8+8k`): **VERIFIED-STATIC** — the Dev-menu vtable `0x1079fcf0` has adjustor 0 in slots 0–3, so the
  framework passes the base pointer (consistent with M12's correction).
- The service-command object `0xc006c090` carries **three** vtables (`0x1079f630 @+0x58`, `0x1079f668 @+0x6c`,
  `0x1079f680 @+0x70`, adjustors −0x5c/−0x70) — multiple-inheritance interfaces; the menu objects carry one.
- The Development-menu open routine is referenced from the base engine at `0x1060c290/4e6/4f2/508/528/5c2`
  (the screen-session factory and show sequence — see the M14 doc) and from the executor at `0x10611122`.

## 4. Audit verdict
M13's correction of M9.3/M12 is **sound**; the registry model stands. Two of M13's supporting details and
one M11 wording were wrong and are corrected above; M9.3's "no dispatch site" result was a scan artefact.
None of the corrections required or produced fabricated runtime state.
