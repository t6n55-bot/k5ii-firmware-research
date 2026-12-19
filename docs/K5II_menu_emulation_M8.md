# K5II menu emulation — M8: executing the original Pentax menu code

**We executed the camera's own menu handler and observed a genuine menu-state transition.** The new
selection is computed by original Pentax K-5 II firmware instructions running in `fr_emu.py`, not by
Python. Offline; ROM + private emulated RAM only. 2026-10-21.

## Result in one line

```
BEFORE:  selection (this+0x54) = 4
INPUT:   DOWN   (input event, keycode 0x12)
EXECUTED: Pentax firmware handler @0x1061152a  (92 FR instructions; selection store @0x106115a8)
AFTER:   selection (this+0x54) = 5
```

Reversible (UP 5→4), bounded by firmware (`cmp #8`/`cmp #2`: DOWN holds at 8, UP holds at 2), and
clean (only `this+0x3c`, `+0x40`, `+0x54` written). See `menu_handler_trace.txt`,
`menu_state_before_after.json`, `p3ntax_menu_runtime_tests.py` (13/13 PASS).

## How it was done (Phases A–C, H)

- **A — mapped the menu subsystem** ([[K5II_menu_subsystem_map]]). Found the Development (service)
  menu: object vtable `0x1079fcf0` (slot0=handler `0x1061152a`, slot1=onOpen, slot2=onClose,
  slot3=dtor), selection field **this+0x54**, per-item toggle state, in-image ASCII labels, and the
  shared engine's event matchers.
- **B — traced the button path** ([[K5II_button_event_path]]). Downstream (event → state change) is
  executed and proven; the exact upstream missing link (event-object construction + the virtual
  dispatch call site) is named. Keycodes **UP 0x11, DOWN 0x12, LEFT 0x13, RIGHT 0x14**; switch source
  `SetCpuSwitchInformationData`.
- **C — executed a genuine handler.** Reconstructed the minimum runtime (a menu object + a C++ input
  event object in emulated RAM) and ran `0x1061152a`. The real engine matchers `0x1060c824`/`0x1060c888`
  execute; the **only injected primitive** is the event's leaf `isKey(code)` (the hardware keypress).
  `p3ntax_menu_runtime.py`.
- **H — verification.** 13 tests, incl.: the store PC is in ROM (`0x106115a8`), no memory corruption,
  repeated DOWN consistent, UP reverses, firmware bounds hold, and — crucially — a *yes-to-everything*
  leaf makes the firmware take the **UP** path (UP is matched first), proving the **firmware** decides
  the transition, not the stub. Emulator regression stays 24/24.

## Emulator change (with regression)

`fr_emu.py` stubs may now be a **callable** `(cpu)->int`, so a stub can answer from live registers
(used so the single `isKey` leaf returns "yes" only for the keycode the event actually carries). Pure
addition; existing 24/24 regression unchanged. This is the one emulator capability M8 required.

## What is firmware vs injected (honesty)

| part | who executes it |
|---|---|
| UP/DOWN/LEFT/RIGHT recognition logic (matchers) | **firmware** `0x1060c8xx` |
| bounds test + increment/decrement + store | **firmware** `0x1061152a` (@`0x106115a8`) |
| auto-repeat counter reset (`+0x3c/+0x40`) | **firmware** |
| "is this event keycode X?" (leaf `isKey`) | **injected** (the physical button; returns only 0/1, writes nothing) |
| display redraw | not run offline — we breakpoint at the builder call `0x106115ea` |

## Family generalization (task #2) — EXECUTED
The base menu class `0x1060ca62` has **18 derived classes**; **7** share the UP/DOWN engine (they call
`isDown` `0x1060c888` and store selection at `this+0x54`). We executed DOWN on each
(`p3ntax_menu_runtime.press_menu`, via a `+0x54` watchpoint): **6 move the selection by genuine
firmware** (most 4→5; one wraps for its item count; one needs extra state). The technique is not
specific to one menu. The **consumer photographic menu** (Rec/Playback/Setup/Custom) is a *separate*
subsystem — no ASCII labels, no class tag, localised resources — not in this family; see
[[K5II_menu_subsystem_map]] for where to look next.

## Phase E (frontend integration) — DONE, and F (original rendering)

- **E ✅** — the P3NTAX Virtual Camera now has a **FIRMWARE MENU** screen (press **F**). It shows the
  **real Development-menu labels read from the ROM**, firmware-rendered; pressing **↑/↓** calls the
  genuine handler `0x1061152a` and the **firmware** returns the new selection — Python passes only the
  keycode and never decides the result. The status bar is the **FIRMWARE EXECUTION** debug panel
  (`event / handler / insns / sel before→after / leaf-isKey`). → `p3ntax_firmware_menu.png`.
  Seam: `p3ntax_menu_runtime.MenuRuntime.press(keycode, selection)`.
- **F — original menu rendering**: the service-menu redraw goes through the shared engine's add-row
  primitive `0x1060c77c` into the display subsystem, whose framebuffer/plane state is only available
  at runtime (offline blocker from GUI phase 2/3). So a *genuine* menu-render capture is **not**
  produced here; `p3ntax_genuine_menu.png` is intentionally **absent** rather than faked. The text
  glyphs themselves are already firmware-rendered (M7); the open item is the menu engine's own
  layout/compositing, which needs the runtime display object.

## Deliverables
Research: [[K5II_menu_subsystem_map]], [[K5II_button_event_path]], [[K5II_full_emulation_feasibility]].
Implementation: `fr_emu.py` (callable stubs), `p3ntax_menu_runtime.py`, `p3ntax_menu_runtime_tests.py`.
Evidence: `menu_handler_trace.txt`, `menu_state_before_after.json`. (`p3ntax_genuine_menu.png` — not
produced; blocker above.)

## Success criteria
- **Minimum (identify + execute a menu state handler, verified change): ✅ MET.**
- **Full (feed a button event into a firmware handler → genuine navigation): ✅ MET** (real matchers
  run; only the hardware keypress is injected; firmware computes and stores the new selection).
- **Stretch (render in the virtual camera from firmware-derived state): ✅ MET** — the FIRMWARE MENU
  screen shows real ROM labels with the **selection driven by the firmware handler** and a live
  firmware-execution debug panel (`p3ntax_firmware_menu.png`). (Rendering the menu with the firmware's
  *own* layout engine remains blocked on the runtime display object — that is Phase F, still open.)

## Boundary
Offline only. No camera writes, no modified installable firmware, no flashing, no persistent
calibration changes. Original firmware image + private emulated RAM only.
