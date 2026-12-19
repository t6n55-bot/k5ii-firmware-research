# K5II button → menu event path (M8 Phase B)

> **Correction (M47 pass, 2026-11-14):** the four-way key codes are **0x11 UP, 0x12 DOWN, 0x13 RIGHT, 0x14 LEFT** (the menu's tab stepping, the K-5 manual layout and the isUp/isDown/isRight/isLeft order agree, `K5II_M47_REPORT.md`); where this document says LEFT = 0x13 / RIGHT = 0x14 read the two swapped.

Goal: trace a physical button press to the firmware menu-state change. Below, the **downstream half**
(event → genuine state transition) is *executed and proven*; the **upstream half** (button → event
object → dispatch) is mapped as far as the image supports, with the exact missing link named.
2026-10-21.

## The chain

```
 Physical MENU / arrow button
        |   (owned by the SUB-CPU; see [[k5ii-two-processor-cpucom]])
        v
 Sub-CPU → CPUCOM serial → main FR CPU
        |   firmware sink: "SetCpuSwitchInformationData" (string @0x1077ded4)
        v
 [Input event dispatcher]   ← EXACT MISSING LINK (see below)
        |   constructs a C++ input-event object exposing isKey(code)
        v
 Menu task virtual-dispatch:  (*menu->vtable[0])(this, phase=2, event)
        |   vtable 0x1079fcf0 slot[0] = 0x1061152a
        v
 Handler 0x1061152a  → isDown(event)=keycode 0x12 → this+0x54 += 1  → redraw
```

## VERIFIED upstream (static) — the object model and activation are now fully mapped
- **Switch source**: `SetCpuSwitchInformationData` (`0x1077ded4`) — the main CPU ingests switch/button
  state delivered by the sub-CPU over CPUCOM. Consistent with the two-processor model: the sub-CPU
  owns the switch matrix.
- **Menu entry trigger**: the Development menu is opened by the command string `OPEN_DEBUG_MENU`
  (`0x1079f95c`), matched in the command/script dispatcher at `0x1060fe94` (compare via `0x106ee506`).
  (Fits the script-engine / SD-card debug channel — [[k5ii-sd-debug-channel]].)
- **Menu object model** (CONFIRMED by vtable dump + ctor disassembly):
  - the menu object is a **global at `0xc006c148`**; base class ctor `0x1060ca62`, derived ctor
    `0x10611458` (reached from open routine `0x10611510`); initial **selection=2** (`0x106114b8`).
  - **base menu vtable `0x1079efe0`** (slot0 default handler `0x106f0b20`); the derived menu overrides
    slot0 with our handler `0x1061152a` in **vtable `0x1079fcf0`**. **The vtable pointer lives at
    object+0x58**, so the engine dispatches a key event as `(*(obj+0x58))[slot0](obj, phase=2, event)`.
- **Activation path** (CONFIRMED): the open routine pushes the menu onto a global **active-UI-object
  stack `0xc00778cc`** (push helper `0x106f0b6a`) and registers it with the display framework
  (`0x10480a1e`); a UI-element registry lives at `0xc000942c`.

## VERIFIED downstream (EXECUTED — see [[K5II_menu_emulation_M8]])
- The menu object exposes its key handler as **vtable[0] = 0x1061152a**.
- The input event is a C++ object whose virtual **isKey(code)** reports which hardware key it carries;
  **keycodes UP=0x11, DOWN=0x12, LEFT=0x13, RIGHT=0x14**.
- Executed under emulation: handler `0x1061152a(this, 2, event)` with `event.isKey==DOWN` →
  `this+0x54` incremented by a firmware instruction at `0x106115a8`. Proven by
  `p3ntax_menu_runtime_tests.py` (13/13), including that the store PC is in ROM and that a
  "yes-to-all" leaf makes the firmware take the UP path (the firmware, not the stub, decides).

## REMAINING GAP — now two specific atoms (was: the whole upstream)
The architecture above is fully mapped and the downstream is executed. Two atomic PCs remain unpinned,
both inside the UI framework (which carries no identifying strings, so address-grep is weak):
1. **The live key-event pump PC** — the exact instruction that performs
   `(*(active_menu+0x58))[slot0](menu, 2, event)` each frame. The *mechanism* is confirmed (vtable at
   obj+0x58, slot0, phase=2, event arg) and the activation that makes a menu "active" is confirmed
   (`0xc00778cc` stack); only the pump's PC is not yet isolated. A ROM scan for the
   dispatch-via-obj+0x58 idiom returned 5 candidates (`0x104bca30`, `0x105d2712`, `0x1062bb9a`,
   `0x1063f3b6`, `0x1063f514`), all of which turned out to be incidental +0x58 field accesses, not the
   dispatch — so the pump is elsewhere (likely the event-task that reads the UI stack).
2. **The concrete `isKey` implementation** — the event class's method (event-vtable slot[3] for the
   primary query, slot[1] for auto-repeat) that compares its stored keycode to the argument. The event
   class carries no string tag and `cmp r5,*` is too common to grep; not yet isolated.

We bridged (1) by calling the handler directly with `phase=2`, and (2) by building a faithful event
object in emulated RAM and injecting only the leaf `isKey` primitive. This proves the downstream
behaviour; it does not yet drive the handler from a real switch automatically.

**Next concrete step** to close it: find the UI **event task** (reads the `0xc00778cc` active-UI stack,
delivers events) — trace from the switch sink `SetCpuSwitchInformationData` forward, or from the UI
registry `0xc000942c` — then read the concrete input-event vtable it constructs to get `isKey`.

## Confidence
HIGH: switch sink, entry trigger, object model (base/derived vtables, obj+0x58 dispatch), activation
(UI stack + registry), and the entire downstream (executed). OPEN: the live pump PC and the `isKey`
impl PC (the two named atoms).
