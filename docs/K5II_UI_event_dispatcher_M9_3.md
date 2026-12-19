# K5II UI event-dispatcher reconstruction (M9.3)

> **⚠️ SUPERSEDED in part (see M11/M12/M13).** Two conclusions below did not hold up:
> 1. The **"cached-handler" conclusion is downgraded to an unconfirmed HYPOTHESIS.** M11 executed the
>    constructor, `onOpen`, and the open routine and found **no handler-pointer write** in those paths —
>    i.e. caching was *not observed* there (and not proven absent elsewhere). It is **not** established
>    that the handler is "resolved at registration and cached."
> 2. **`0xC00778CC` is a GLOBAL OBJECT REGISTRY, not a deferred-callback queue** (M13: push `0x106f0b6a`
>    has 471 callers, the walker `0x106f0b2e` has 0). The "active-screen" / dispatch framing of it is wrong.
>
> What STANDS: the virtual-call mechanism (vtable @obj+0x58, handler = slot0 @vtable+0xc), and that no
> literal obj+0x58→slot0 dispatch site exists statically. The real dispatcher lives in the menu-engine
> show/activation path (M13), a static-RE target — not a cached pointer resolved at registration.

Goal: make the firmware's own dispatcher invoke a menu handler (so firmware, not Python, selects the
handler). Working backward from the known handler `0x1061152A`. Offline; read-only. **Verified vs
hypothesis labelled.** Reproduce: `interfaces-branch/tools/p3ntax_ui_dispatch_probe.py`. 2026-10-21.

## Verdict
**Minimum — PARTIAL.** The **virtual-call mechanism is fully established with instruction-level
evidence.** The **top-level event dispatcher function is NOT statically isolatable**, for a specific,
evidenced reason (below). **Full / Phase D — blocked** on the runtime registration/active-screen
context; characterised, not faked.

## VERIFIED — the virtual-call mechanism (Phase A/B)
- **UI-element subobject & vtable location.** The base UI ctor `0x1060ca62` installs the base vtable at
  **obj+0x58** (`0x1060ca80: ldi #0x1079efe0,r0 ; ldi #0x58,r13 ; st r0,@(r13,r8)`); a derived menu ctor
  overrides it with `0x1079FCF0`. So the "UI-element" subobject begins at **obj+0x58**, and
  `*(obj+0x58)` is its vtable. The handler's `this` is this subobject (selection at `this+0x54`).
- **Handler = slot[0] (fnptr @ vtable+0x0c).** `*(0x1079FCF0+0x0c) = 0x1061152A` (the Development-menu
  handler); `*(0x1079EFE0+0x0c) = 0x106F0B20` (the base default handler, filling 1341 vtable slots).
  Firmware **data** encodes the slot→handler mapping.
- **Purely virtual dispatch.** `0x1061152A` is referenced **only** from `0x1079FCFC` (its vtable slot) —
  **no direct caller**. Invocation is `fn = *(*(subobj) + 0xc); call fn(subobj, phase, event)`, a
  standard C++ virtual call; `phase ∈ {0,1,2}` (2 = key event), `event` = the input-event object.
- **Call idiom.** Virtual calls use the MI adjustor idiom `lduh @(vtbl+adj); extsh; ld @(vtbl+fn),r12;
  call @r12` (`...97a4 00cc...`), confirmed in the service key-matchers (M8) and widget thunks
  `0x1048b562`/`0x1048b41a` (which call slots +0x28/+0x38).

## NOT isolatable — the event-dispatcher function (evidence for why)
Six independent searches for the instruction that calls the menu handler's slot[0] returned **nothing**:
1. `ld @(0x58,obj) ; ld @(0xc,vtbl) ; call` — **0** sites.
2. `...97a4 00cc call` with an obj+0x58 load in-function — **0**.
3. standard `ld @r4,vtbl ; ld @(0xc,vtbl) ; jmp/call` thunk — **0**.
4. slot0 MI call via `addn #8,vtbl` (adjustor@+8) — **0**.
5. small dispatch thunks — **3**, but all call **widget** slots (+0x28/+0x38) with resource IDs, not
   the event slot[0].
6. handler refs — **only** its vtable slot.

**Conclusion (supported):** the handler fnptr is **resolved from the vtable once at registration and
cached**; the dispatch call site then reads a **cached function pointer**, so there is no
"load-vtable → +0xc → call" instruction to find. This is the firmware's "decision" moment — the
vtable→callback resolution at registration — and it is not statically pinned.

## Related firmware dispatch loop (instruction-level) — but NOT the key path
`0xC00778CC` (the "active UI stack") is a **deferred-callback queue**: `0x106f0b2e` walks it, pops each
node, and calls `(*(node+8))(node+4, r5=2)` — a genuine firmware dispatch loop (`0x106f0b54: call @r6`).
But it passes **no event object** (only `phase=2`), so it dispatches deferred UI *operations*, **not**
key events. The key-event dispatcher (which must pass the `event`) is a different, unlocated path —
consistent with routing through the display/ScreenControl framework to the runtime active screen.

## Precise missing dependency (what unblocks Phase D)
Executing the genuine dispatcher needs the **runtime registration/active-screen context**, specifically:
1. the **registration** instruction that resolves slot[0] from the subobject's vtable and caches it
   (the firmware's handler-selection moment), and
2. the **active-screen pointer / event-task** that later calls the cached handler with a key event.
Both are runtime values set during activation and routed through the display framework. A **RAM dump
with the menu open**, or a **dynamic trace of the display/input task**, captures the cached handler
pointer and the dispatch call site — after which the dispatcher can be executed in `fr_emu` reaching
`0x1061152A` through genuine firmware control flow. (Reconstructing the dispatch in Python would mean
Python deciding the handler — forbidden — so it is not done.)

## Architecture reassessment (Phase H)
- **A (selective handler execution)** — current; works (M8), host picks the handler.
- **B (firmware-controlled UI runtime)** — the goal. Blocked on the two runtime unknowns above. The
  smallest missing components are: the **registration→cached-handler** step and the **event-task
  dispatch** call — both obtainable from one RAM dump, not from static analysis.
- **C (full boot)** — not required for B; still gated on external boot ROM + RTOS + MMIO (unchanged).

## Status vs M9.3 goals
- **Minimum (dispatcher + virtual-call mechanism): PARTIAL** — mechanism fully evidenced; dispatcher
  function characterised as cached-pointer/runtime-routed, not isolatable statically.
- **Full (execute the dispatcher): NOT met** — blocked on the runtime context; not faked.
- Deliverables produced: this doc, `p3ntax_ui_dispatch_probe.py` (reproducible mechanism evidence).
  The runtime module / dispatch trace / state JSON are gated on the dispatcher and are **not**
  fabricated. The genuine executed-handler result remains M8 (`0x1061152A`, directly invoked).

## Boundary
Offline only; ROM + private emulated RAM. No camera writes, no modified firmware.
