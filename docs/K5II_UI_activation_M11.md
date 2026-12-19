# K5II firmware UI activation, registration & dispatch (M11)

> **⚠️ Two wordings here are corrected by M12/M13 (the executed results stand):**
> - Phase D's **"cached-handler hypothesis REFUTED"** overstates it. Precisely: **no handler caching was
>   OBSERVED** in the executed constructor / `onOpen` paths. That argues against caching *there*; it does
>   **not** prove caching is absent in the (unexecuted) framework activation path. Treat "dispatch is
>   dynamic" as a leading hypothesis, not a proven fact.
> - `0xc00778cc` is called a **"callback queue"** below; **M13 corrected it to a GLOBAL OBJECT REGISTRY**
>   (push `0x106f0b6a` 471 callers; walker `0x106f0b2e` 0 callers). The construction "registration"
>   observed is self-registration onto that registry, not activation scheduling.
> - **Phase C "onOpen executes" (M14 audit):** the run ended at the 1M-instruction **limit** inside the
>   draw builder (`ui_activation_state.json: status "limit"`) — the settings/display-on steps executed, the
>   method did **not** complete (the draw path uses FR `bandl/bandh`, unimplemented in `fr_emu` until M14).
>   In M14 the framework invokes it and it runs to completion. The Phase F "no literal obj+0x58→slot0 site"
>   statement is also refuted by M14 (site `0x1060c342–0x1060c350`).

Letting the original firmware **construct and activate its own** Development-menu object in `fr_emu`, to
recover the runtime state M9.2/M9.3 need — without any RAM dump. Offline; ROM + private emulated RAM.
**VERIFIED = executed.** Reproduce: `p3ntax_ui_activation.py`, `p3ntax_ui_activation_tests.py` (12/12),
evidence `ui_activation_trace.txt` / `ui_activation_state.json`. 2026-10-21.

## Headline results
- **Phase B (🟢 minimum success):** the firmware's own constructor chain **executes and builds the menu
  object** — the firmware installs the vtable and initialises the fields; Python supplies only the
  memory + allocator.
- **Phase C (🟢 intermediate success):** the firmware's **activation method `onOpen` executes** —
  reads live settings into the object and drives display-on + draw.
- **Phase D (key finding):** M9.3's **cached-handler hypothesis is REFUTED by execution** — the handler
  `0x1061152A` is **never written to RAM** during construction or activation. Dispatch is **dynamic**,
  not cached.
- **Phase F/G (blocked, narrowed):** the dynamic event-dispatch call site is still not located, but is
  now tightly constrained (see below). Not faked.

## Phase A — activation call graph (VERIFIED by execution unless marked)
```
open routine 0x106114f8            (constructs + pushes a node; activation entry)
  └─VERIFIED─> derived ctor 0x10611458  (this=obj; alloc size 0x6c if obj==0)
       ├─VERIFIED─> base ctor 0x1060ca62 (r5=2,r6=8)
       │     ├─VERIFIED─> 0x10615b66 ─> push 0x106f0b6a (register framework singleton on queue 0xc00778cc)
       │     ├─VERIFIED─> 0x104a8b14 ─> push 0x106f0b6a (register framework singleton)
       │     │     └─VERIFIED─> 0x104afc9a (+ RTOS 0x101f4***, executed, no stubs)
       │     └─VERIFIED─> 0x1060c9ec
       ├─VERIFIED─> install derived vtable 0x1079FCF0 @ obj+0x58  (instr 0x10611488)
       └─VERIFIED─> obj+0x54 = 2 (selection), obj+0x4c=2, obj+0x50=8
  └─(onOpen 0x10611674 is vtable slot1; called by the framework — INFERRED as the activation method)
       ├─VERIFIED─> reads live settings via getters 0x10615fca/0x1061600c/…/0x1061616e into obj
       ├─VERIFIED─> display-on 0x1060c730 ─> 0x104a8f0e (stops at RTOS 0x101f551e w/o int-stub)
       └─VERIFIED─> draw builder 0x10611734 (glyph render)
```
Edge legend: VERIFIED = executed in `fr_emu`; INFERRED = indirect evidence; others UNKNOWN.

## Phase B — the firmware-built object (vs the M8 reconstruction)
The derived ctor runs in **1258 instructions, clean halt**, with only the allocator stubbed. The
**firmware** (not Python) installs the vtable and initialises the object:

| field | value | by whom (instr) | M8 did |
|---|---|---|---|
| **obj+0x58** (vtable) | `0x1079FCF0` | **firmware** `0x1060ca88` (base) → `0x10611488` (derived override) | guessed |
| **obj+0x54** (selection) | `2` | firmware `0x106114b8` | set manually |
| obj+0x4c / obj+0x50 | `2` / `8` | firmware (base-ctor args) | not set |
| obj+0x04 | `0xc005ca18` | firmware (base-ctor sub-init) | not set |
| obj+0x3c / obj+0x40 | `4` / `4` | firmware | set to 0 |
**Negative control (test 4):** running the **base ctor alone** installs the **base** vtable
`0x1079EFE0` — proving the derived vtable is the derived ctor's doing, not a constant we pre-wrote.

## Phase D — cached-handler hypothesis: REFUTED (the important result)
M9.3 hypothesised the firmware resolves `*(0x1079FCF0+0xc)=0x1061152A` at registration and caches the
pointer. **Execution refutes it:** across the full construction **and** the full `onOpen` (settings +
display-on + draw), the value `0x1061152A` is **never written to RAM** (tests 6; `ui_activation_state.json`).
So, of the M9.3 hypotheses:
- **A (cached handler): REFUTED** — no handler pointer is ever stored.
- **B (dynamic per-event vtable dispatch): SUPPORTED** — the handler can only be reached by resolving
  it from `*(obj+0x58)` at dispatch time.
- **C (layered: generic callback → vtable dispatch): still possible** — a generic callback could do the
  per-event vtable resolve.

## Registration actually observed
Construction performs **observable registration**: two `0x106f0b6a` pushes (at `0x10615b8c`,
`0x104a8b40`) onto the callback queue `0xc00778cc`. But these register **framework singletons**
(deferred inits), **not** the menu's handler — and `onOpen` performs **no** menu push. So the menu's
*event* registration is **not** in construction or `onOpen`; it is elsewhere (the framework's
active-screen selection, invoked when the screen is shown).

## Phase F — the dynamic dispatcher: narrowed, not located
Given Phase D (dynamic, not cached), the dispatcher must `fn = *(*(obj+0x58)+0xc); call fn(obj,phase,
event)`. A fresh scan for that exact shape still returns **0 sites** — consistent only with the
dispatcher passing the object **as its UI-subobject pointer** (so `*subobj` *is* the vtable and the
`+0x58` never appears as a literal). The handler is referenced **only** from its vtable slot, so there
is no static call to anchor. `0xc00778cc` is confirmed (M9.3) a **deferred-callback queue**
(`0x106f0b2e` calls `node+8(node+4, 2)` with **no** event) — not the key path. **Precise blocker:** the
active-screen selection + the per-event vtable-resolve call live in the display/ScreenControl event
task, reachable only with the live screen context (the event-task frame), which construction+activation
alone don't exercise. This is a *narrower* blocker than M9.3's — we now know the handler is **dynamic**.

## Phase E — runtime dependencies modelled (evidence-based)
| service | entry | model | justification |
|---|---|---|---|
| allocator | `0x101f55ae` | bump-allocate a buffer | supplies **memory only**; never touched in the real path (obj is supplied, as the open routine does) |
| RTOS syscalls | `int #0x40` | opt-in `stub_int` (default **off**) | only to see past the display-on wait in `onOpen`; **off** for all Phase B/D results, which therefore use **no** RTOS stub |
| `nop` (`0x9fa0`) | — | execute as no-op | genuine ISA gap (added M9.1) |
Per the M11 strict rule: the Phase B construction and the Phase D refutation use **only** the allocator
(memory) — no behaviour-bypassing stub predetermines the vtable install, the field init, or the
cached-handler result.

## Phase J — architecture reassessment
- **A (selective handler execution):** done (M8) and reinforced — we now build the object with firmware.
- **B (firmware-controlled UI runtime):** **partially demonstrated** — firmware now **constructs** and
  **activates** the object and performs **framework registration**, all genuine. **Remaining for B:** the
  event-task dispatch (active-screen selection + per-event vtable resolve), which needs the live
  event-task context — the one piece construction/activation don't provide.
- **C (full boot):** unchanged (external boot ROM + RTOS + MMIO).

## Deliverables
`p3ntax_ui_activation.py` (harness), `p3ntax_ui_activation_tests.py` (12/12 + negative controls),
`ui_activation_trace.txt`, `ui_activation_state.json`, this doc. (The object-layout / registration /
runtime-dependency content requested as separate files is folded into the tables above.)

## Boundary
Offline only; ROM + private emulated RAM. No camera writes, no modified firmware. Reconstructed runtime
state (the supplied object region) is kept distinct from observed firmware behaviour throughout.
