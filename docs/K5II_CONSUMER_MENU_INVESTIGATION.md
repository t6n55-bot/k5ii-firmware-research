# K5II — Consumer-menu controller investigation (M21)

Goal: identify the controller of the consumer camera menus (Rec/Play/Setup/Custom) from the boot-created object graph,
by evidence stronger than "references display resources". Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED /
UNKNOWN**. Result: **not identified**; the search space is now bounded and executable.

## 1. Static search (atlas)

* Functions that call the key-event methods (`0x104b73f6 isKeyPressed`, `0x104b734a`, `0x104b7480`) directly: only six —
  `0x104ba83c`, `0x10596b72`, `0x10596c4a`, `0x105e6194`, `0x105e6226`, `0x105eafac` — all in the controller/command layer
  (`0x105e…` transition engine, `0x10596…` module) and none a vtable slot-0 handler. The Development-menu family reads
  keys through the matcher helpers (`ev_isDown 0x1060c888` etc., seven handlers). Consumer screens therefore read keys
  through **virtual calls** that static resolution cannot follow (46 106 indexed sites are unresolved by design).
* Candidate classes from M9.2 remain candidates: `0x10203bdc` (animation state machine), `0x10271d42` (resource-driven
  singleton widget controller), `0x1053bac2` (capture control). None executed in M21.

## 2. Runtime evidence available now (EXECUTED)

* The boot task registers 220 services and 227 objects, and the 60 tasks include the UI controller task (priority 6,
  task 44 — it is the task that *would* open the screen manager: in the M21 run the host called the screen manager, the
  firmware's caller of `0x1060c428` is in that controller's command path) and the input task (`0x104b7c8c`).
* The session task, started under the kernel, opened the **service** screen family (SHOW mode from `session+8`). Consumer
  screens are opened by the same session framework when the mode word selects them (`K5II_UI_ARCHITECTURE.md` §1 — mode
  0 root, 1 service command, 2 `0xc006c4ec` (stops on a NULL service), 3 Development menu); which mode and which open
  routine produce the consumer menu is **UNKNOWN** — the open-routine table of the session framework is the place to
  look (`SHOW 0x1060c212`: `open_routine[mode]`).

## 3. Why no controller is claimed

The brief requires evidence from registered objects, vtables, task references, event handlers, resource lookups, display
calls **and runtime execution**. M21 produced the runtime infrastructure (tasks running, key records deliverable) but
the display chain blocks before any screen can render, and no consumer screen was entered. Claiming a controller from
the static candidates would be inference presented as identification.

## 4. Next step (backlog M22 #5)

With the kernel runner: post a key record while intercepting every indexed virtual call whose target is one of the
key-event methods; the `this` objects of those calls, resolved through the registry and the vtable table, name the
consumer screen classes without a RAM dump. Prerequisite: the display chain (M22 #1), because the consumer screens'
onOpen draws before they accept keys.
