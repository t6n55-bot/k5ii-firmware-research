# K5II — User-interface architecture (M20 consolidation of M8–M19)

Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. Database: `subsystem ui`, `class DevMenu1`,
`class ScreenSession`, `vtable 0x1079fcf0`, findings UI-001..003; traces `ui_devmenu`, `script_path`.

## 1. The screen framework (EXECUTED, M14/M15)

```
screen manager 0xc006bbfc (vt 0x1079eeb0)
  └─ slot1 0x1060c45a: allocates the ScreenSession (0xb4 bytes, vt 0x1079ecb0), opens every service screen,
     links the Development-menu pages into a ring (+0xc next, +8 prev)
ScreenSession
  +0x08 mode   +0x50 active screen   +0x54 KeyEvent (vt 0x107810d4)   +0x9c display   +0xa0 event flag
  +0xa9 opened flag   +0xac draw-surface base   +0x3c exit receiver (registered by the command layer 0x105e3b6e)
  slot1 0x1060c00e: creates the session task / flag / semaphore (task body 0x1060c14a)
  slot5 0x1060c06a: copies a 0x48-byte key record into +0x54 and sets flag bit 4
SHOW 0x1060c212(session, mode):      screen = open_routine[mode](); loop { next = screen->vt[slot1 onOpen](screen) @0x1060c2c2;
                                      session+0x50 = next (0x1060c2cc); if next == screen: +0xa9 = 1; else onClose/onOpen switch }
DISPATCH 0x1060c332(session, phase, event): next = screen->vt[slot0 handler](screen, phase, event) @0x1060c350;
                                      same switch loop (onClose @0x1060c36c, onOpen @0x1060c388, pointer @0x1060c35a)
task body 0x1060c14a:                 SHOW(mode = session+8) then wait flag +0xa0: bit0 -> phase 1 (exit request), bit2 -> phase 2 (key event)
```
Open routines by mode (EXECUTED): 0 → idle root screen `0xc006bcf0` (`0x1060d1b4`, draws nothing); 1 → service-command
screen `0xc006c090` (`0x1060f4d8`, needs a script); 2 → `0xc006c4ec` (`0x10614224`; onOpen `0x1061427c` stops on a NULL
service `0x1049de88` — U-03-adjacent); 3 → Development menu `0xc006c148` (`0x106114f8`).

## 2. UI elements (object model)

Every screen derives from `UiElementBase` (ctor `0x1060ca62`, **vtable pointer at +0x58**, `this` = object base; base
vtable `0x1079efe0`, default handler `0x106f0b20`). Slots: 0 handler(this, phase, event) → next screen; 1 onOpen; 2 onClose;
3 dtor. The M9.3 "subobject" framing was refuted by execution (M12): fields +0x54 (selection) and +0x5e.. are addressed from
the base. Eighteen service-menu classes share the base; seven share the UP/DOWN navigation engine (`ev_isDown 0x1060c888`
family, selection at +0x54).

## 3. Development menu (EXECUTED, M8–M15)

`DevMenu1 0xc006c148` (vt `0x1079fcf0`, 0x6c bytes): handler `0x1061152a`, onOpen `0x10611674` (reads live settings
through getters `0x10615fca..`, display on `0x1060c730`, draw builder `0x10611734` → `0x1060c77c` rows), onClose `0x106116ac`.
Ring: `0xc006c148 → c1b8 → c21c → c280 → c2e4 → c148`, handlers `0x10611cee / 0x106122c0 / 0x10612924 / 0x10612d98`;
items 2..8/2..6/2..6/2..5/2..8. Key semantics (firmware event methods `0x104b73f6/0x104b734a/0x104b7480`, table
`0x1077bf18`): edge bit alone fires; hold auto-repeats after counter +0x40 reaches 5 then every second dispatch; MENU (7)
closes (handler → 0, exit signal `0x101f37f4`). OK → settings service `*(obj+0x14)` is NULL in emulation (not modelled).

## 4. Service-command screen (EXECUTED, M19)

`0xc006c090` (vt `0x1079f630`): onOpen `0x1060f56e` → script reader `0x1060f75a`; task body `0x1060f704` → executor
`0x10610068`; handler `0x1060f50a` returns the child screen at +0xac when +0x7c is set. See `K5II_STORAGE_AND_SCRIPT.md`.

## 5. Relationship to the consumer camera UI (STATIC/INFERRED)

The Development-menu family and the consumer screens share the **same framework base** (`0x106f0b20` appears in the
consumer view vtables `0x1079a5c4..0x1079be80`) and the same renderer path, but the consumer menus are
**resource-driven**: no ASCII labels in the image, localised font-rendered strings from an external/compressed message
resource (M9.1), icons from the descriptor table `0x10100008`. Controller candidates remain unconfirmed
(`0x10203bdc` animation state machine, `0x10271d42` resource-driven singleton widget controller, `0x1053bac2` capture
control). Recording/playback/setup/custom-settings screen entry points: UNKNOWN (U-03). What M20 adds: the boot trace
registers every static object and 220 services — the consumer screen controllers, if static, are among the 227 registry
objects / 60 tasks and can be searched by class (vtable slot0 that reads key events) without a RAM dump.

## 6. Input side

Consumer: the session task receives key records through `0x1060c06a`; producer task (the input/switch task fed by the
sub-CPU's InformationData, dispatcher `0x10495462`) not executed (U-12).

## 7. Boundaries

Allocator `0x101f55ae`; `int #0x40` model; key records encoded by the host with the firmware's own table; display task
acknowledgements (RTOS-006); scheduler absent (U-02).
