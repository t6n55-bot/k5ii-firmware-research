# K5II ScreenControl, active-screen selection & event dispatch (M12)

> **⚠️ SUPERSEDED in part by M13.** This doc frames `0xc00778cc` as a **deferred-callback queue**, names
> the **"onOpen caller = queue walker `0x106f0b2e`"**, and reports a **"deferred node `0xc0006ebc`
> boot-init" blocker**. **M13 refuted that model:** `0xc00778cc` is a **GLOBAL OBJECT REGISTRY** (push
> `0x106f0b6a` 471 callers; walker `0x106f0b2e` **0** callers — never invoked), so the menu-open push just
> **registers** the object, `node+4/+8=0` is correct, and there is **no deferred-activation callback and no
> boot-init to recover**. The real activation is the **menu-engine show sequence** (a static-RE target).
> **What STANDS:** the open routine `0x106114f8` executes and registers the menu (DYNAMIC); and the
> **this = obj BASE** correction (the subobject hypothesis is refuted).


Investigating how the firmware activates a screen and routes events to it, by executing the genuine
activation entry. Offline; ROM + private emulated RAM. Reproduce: `p3ntax_screencontrol.py`,
`p3ntax_screencontrol_tests.py` (9/9), evidence `screencontrol_trace.txt` / `screencontrol_state.json`.
2026-10-21. Evidence labels: **DYNAMIC** (firmware executed), **STATIC** (disassembly), **RECONSTRUCTED**,
**HYPOTHESIS**, **BLOCKED**.

## Headline
- **🟢 Minimum success:** the function that invokes the Development-menu `onOpen` is identified with
  instruction-level evidence — it is the **deferred-callback queue walker `0x106f0b2e`**, reached from
  the open routine, calling `node+8(node+4, phase=2)`.
- **🟢 Intermediate (partial):** the **real activation entry (open routine `0x106114F8`) executes** — the
  firmware installs the vtable and **registers the menu on the callback queue `0xc00778cc`** (the
  active-screen-ish storage). DYNAMIC-VERIFIED.
- **Full dispatch — BLOCKED** at a precise, earliest missing link (below).
- **Two important corrections** (object `this` model; cached-handler scope).

## Phase B/C — the activation entry and what happens to the object pointer (DYNAMIC)
Executing the open routine `0x106114F8` (1278 insns, clean halt):
```
0x106114f8  if *(0xc006c1b4)!=0: return          ; "already open" guard
0x10611506  *(0xc006c1b4) = 1
0x1061150a  r4 = 0xc006c148 ; call 0x10611458     ; CONSTRUCT the menu (firmware installs vtable @+0x58)
0x10611512  r4 = 0xc0006ebc ; call 0x106f0b6a     ; PUSH node 0xc0006ebc onto the queue 0xc00778cc
0x10611522  return r4 = 0xc006c148
```
So the object pointer is **not** stored in an active-screen global and `onOpen` is **not** called
directly. Instead the open routine **pushes a deferred-activation node** `0xc0006ebc` onto the
callback queue (DYNAMIC-VERIFIED: queue top becomes `0xc0006ebc`, linked to the construction-pushed
framework singleton `0xc00055ac`). Activation is therefore **deferred**: later the queue walker runs it.

## The onOpen caller (STATIC + DYNAMIC) — minimum success
`onOpen` = vtable slot1 (`0x1079FCF0+0x14 = 0x10611674`). The walker **`0x106f0b2e`** pops each queue
node and calls `(*(node+8))(node+4, r5=2)` (indirect call at `0x106f0b54`). So the firmware function
that would invoke the menu's `onOpen` is the **queue walker `0x106f0b2e`**, via the node's stored
callback `node+8` on object `node+4`. This is the activation-dispatch mechanism, with instruction-level
evidence.

## BLOCKER (earliest missing link) — the deferred node is boot-initialised
The node `0xc0006ebc` has **`+4(object)=0` and `+8(callback)=0`** after construction + push
(DYNAMIC-VERIFIED). The node is referenced **only** at the open-routine push (`0x10611514`) — it is
**never constructed by address-literal code** — so its callback fields are set by **boot-time static
initialisation** (a bulk ROM→RAM `.data` copy). Draining the queue therefore calls `@0` and runs away.
**Consequence:** the deferred activation (which would invoke `onOpen`, register the active screen, and
possibly cache/resolve the handler) **cannot be executed without modelling boot static-init** — the
earliest missing dependency for the full activation lifecycle.

## Correction 1 — the handler/onOpen `this` is the COMPLETE object, not the obj+0x58 subobject
The M12 brief hypothesised dispatch via a subobject pointer `subobj = obj+0x58`, giving `this = obj+0x58`.
**Execution refutes this for this object:** the object is **0x6c bytes**; the ctor sets selection at
**obj+0x54**; `onOpen` writes settings to **obj+0x5e..+0x68**; the handler reads **this+0x54**. If
`this = obj+0x58`, those fields would be at obj+0xac / obj+0xb6 — **out of bounds**. For the fields the
ctor initialises to be the fields the handler/`onOpen` use, **`this` must be the complete object (obj
base)**, with the vtable pointer stored at the unusual offset **obj+0x58** (a single vptr not at
offset 0). So the dispatch is `vtbl = *(obj+0x58); fn = *(vtbl+slot); call fn(obj, …)` — and a fresh
scan for exactly this still finds **0 sites**. (HYPOTHESIS for why: the resolved handler/vtable is
cached into a registration record during the *deferred activation* we cannot yet execute — see below.)

## Correction 2 — cached-handler hypothesis: correctly scoped (not globally refuted)
M11 said "refuted"; that was too broad. Precisely:
- **NOT cached** during the constructor, `onOpen`, or the open routine (DYNAMIC-VERIFIED — `0x1061152a`
  never written to RAM across all three).
- **UNTESTED** during the *deferred framework activation* (the node callback) and during *event
  registration* — both **BLOCKED** on the node's boot-init. So caching remains possible there.
Open hypotheses (per the brief): (A) cache at screen activation, (B) dynamic per-event vtable dispatch,
(C) generic callback → virtual dispatch, (D) other. M12 narrows it: whichever it is, it happens **after**
the deferred node fires, which we cannot reach yet.

## Phase D/E — ScreenControl & event object (STATIC)
`0x104a8c44` (the ScreenControl method logging `"(ScreenControl)"`) is an **init/constructor** (loads
many object fields `+0x4..+0x88`, calls fixed sub-inits) — **not** the event dispatcher. The display
completion events `0x80000026/27/28` are display-present signals (power-off analysis), **not** key
events. The input-event object + `isKey` (keycodes UP 0x11/DOWN 0x12/LEFT 0x13/RIGHT 0x14 *as seen by
the menu*) were **not** located — the event factory is downstream of the switch sink
`SetCpuSwitchInformationData` and not reachable without the input-task context. (Stretch — execute the
real `isKey` — remains BLOCKED; M8's leaf injection stands.)

## Phase J — tests (9/9)
`p3ntax_screencontrol_tests.py`: open routine executes (DYNAMIC); firmware installs the vtable (DYNAMIC);
menu pushed onto the queue (DYNAMIC); node links to `0xc00055ac`; onOpen not called directly (deferred);
handler not cached in the open path; **node callback fields unset = boot-init blocker** (BLOCKED,
explicit); M11 (12/12) + FR (24/24) regression intact.

## Phase K — roadmap corrections (applied)
- **M9.3:** cached-handler was **not proven** by the absence of a static site — reworded to "not cached
  in the executed paths; later caching untested".
- **M10:** no confirmed arbitrary-RAM-to-SD export; `FILEOUT`/`$`-script is **refuted**, not a solution.
- **M11:** "cached-handler refuted" → **scoped** to ctor/onOpen; the menu is **not** "fully framework-
  activated" — M11 executed the activation *method* directly, not the framework-driven lifecycle (whose
  caller, the deferred node, is boot-init-blocked here).

## Architecture status (B)
Construct ✅, open/register (push to queue) ✅ — genuine firmware. **Deferred activation + event
dispatch BLOCKED** on boot static-init of the deferred node. Earliest missing link = the node's
`+4/+8` init. This is a sharper blocker than M11's: the whole activation-lifecycle hinges on one
boot-initialised record.

## Deliverables
`p3ntax_screencontrol.py`, `p3ntax_screencontrol_tests.py` (9/9), `screencontrol_trace.txt`,
`screencontrol_state.json`, this doc. (Active-screen model, virtual-dispatch and event-object content
folded into the sections above.)

## Boundary
Offline only; ROM + private emulated RAM. No camera writes, no modified firmware. Host-supplied runtime
state (object region, allocator) kept distinct from observed firmware behaviour.
