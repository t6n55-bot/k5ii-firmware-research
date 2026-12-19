# K5II — the ORIGINAL menu SHOW lifecycle, executed (M14)

> **Correction (M47 pass, 2026-11-14):** the four-way key codes are **0x11 UP, 0x12 DOWN, 0x13 RIGHT, 0x14 LEFT** (the menu's tab stepping, the K-5 manual layout and the isUp/isDown/isRight/isLeft order agree, `K5II_M47_REPORT.md`); where this document says LEFT = 0x13 / RIGHT = 0x14 read the two swapped.

Goal: let the firmware's own framework open the Development menu, invoke its `onOpen`, make it the event
target, and dispatch key events to its handler — with Python supplying memory and narrow, labelled runtime
boundaries only. Offline: ROM + private emulated RAM; no camera, no flashing, no modified image.
Reproduce: `interfaces-branch/tools/p3ntax_menu_show.py` (run) and `p3ntax_menu_show_tests.py` (**26/26**);
evidence `menu_show_trace.txt`, `menu_show_state.json`. 2026-10-21.
Labels: **EXECUTED** (observed in `fr_emu`, PC recorded), **STATIC** (disassembly), **RECONSTRUCTED**
(runtime state supplied by the harness), **INFERRED**, **UNKNOWN**.

## Headline
- **Ultimate tier reached.** The firmware's screen framework was executed end to end: it **built its screen
  session**, **opened the Development menu**, **called `onOpen` `0x10611674` through the vtable at
  `0x1060c2c2`**, **stored the menu as the active screen**, and then its **event dispatcher `0x1060c332`
  called the handler `0x1061152a` at `0x1060c350`** with a **firmware-constructed key-event object**, whose
  **genuine `isKey` methods** turned a DOWN press into selection 2→3 (store at `0x106115a8`). M8's injected
  `isKey` leaf is retired.
- **Dispatch model: layered + dynamic.** Generic session loop → per-event virtual call on the current screen
  (`*(screen+0x58)` slot0) → **the handler's return value is the next screen** → the session performs
  `onClose`/`onOpen` on a switch. The handler pointer is **never cached** (checked across the whole show).

## The architecture (STATIC, then EXECUTED)
```
screen manager 0xc006bbfc (vtable 0x1079eeb0; table-A row 11; open routine 0x1060c428)
  slot1 0x1060c45a  "create session": alloc 0xb4 → ctor 0x1060beac/0x1060bf6a
                     ├ installs vtables: 0x1079ecb0 @+0 and 7 interface vtables (+4,+0x18 thread,+0x2c,+0x30 post-event,+0x34,+0x38,+0x48)
                     ├ RTOS base 0x101f367c; event-flag @+0xa0; semaphore @+0x44
                     ├ KEY-EVENT OBJECT ctor 0x104b724c @ session+0x54 (vtable 0x107810d4)
                     ├ session+0x9c = display handle (0x104a8b14 → 0xc005ca18)
                     ├ slot1 0x1060c00e: task @+0x1c (0x101f57e8), flag (0x101f4dde), sem (0x101f4b40)
                     └ opens every service screen (0x1060f4d8, 0x10613476, 0x1060d3e2, 0x1060cc0e, 0x1061400e,
                       0x1060d1b4, 0x106114f8 Dev, 0x10611cbc, 0x1061228e, 0x106128f2, 0x10612d66)
                       and links the Dev-menu pages into a ring (+0xc NEXT = DOWN past the bottom, +8 PREV = UP past the top — M15 correction; M14 had these swapped)
  session task body 0x1060c14a (vtable slot12):
      SHOW(this, mode=*(this+8))
      loop: wait event-flag +0xa0 (0x101f4e50, timeout *0x106f1438)
            bit0 → DISPATCH(this, phase=1, 0); exit (0x1060c320 clears +0xa9/+0xac/+0xb0)
            bit2 → +0xa9=0; DISPATCH(this, phase=2, event=this+0x54); if ≠0: +0xa9=1
  SHOW 0x1060c212(session, mode):            ← the genuine show sequence
      display prep 0x104a9486 / surfaces 0x104ac14e,0x104ac144 → +0xb0,+0xac / 0x1060c3d2
      switch(mode): 0→0x1060d1b4() 1→0x1060f4d8() 2→0x10614224() 3→0x106114f8()   → session+0x50
      loop: next = screen->vt[slot1 onOpen](screen)       @0x1060c2c2   (vt=*(screen+0x58), adj=0)
            session+0x50 = next                           @0x1060c2cc
            if next == screen: session+0xa9 = 1 @0x1060c304; break
            screen->vt[slot2 onClose](screen) @0x1060c2de; screen = next; next = screen->onOpen() @0x1060c2fa
  DISPATCH 0x1060c332(session, phase, event): ← the genuine event dispatcher
      next = screen->vt[slot0 handler](screen, phase, event)   @0x1060c350
      session+0x50 = next; same switch loop (onClose @0x1060c36c, onOpen @0x1060c388)
      if session+0x50 == 0: 0x101f37f4(session, 0)  (screen closed → signal)
  POST_EVENT 0x1060c06a(session, keyrec): copies 4×17 key-state bytes into the event object (+4,+0x15,+0x26,+0x37), sets flag bit2
```

## What was EXECUTED (all PCs are firmware; nothing below was written by Python)
| step | evidence |
|---|---|
| session allocated + constructed by firmware | vtable `0x1079ecb0` stored by `0x1060bee2`; event vtable `0x107810d4` stored by `0x104b71dc`; 5 792 insns, halt |
| Dev menu opened by firmware from the session factory | `0x106114f8` called from `0x1060c4ec/4f8/50e/52e/5c8`; vtable `0x1079fcf0`, selection 2; ring next `0xc006c2e4`, prev `0xc006c1b8` |
| **SHOW mode 3** | open routine called at `0x1060c296`; **onOpen invoked at `0x1060c2c2`**: object `0xc006c148`, vtable `0x1079fcf0`, slot1 fnptr `@0x1079fd04 = 0x10611674`, adjustor 0; entered with `this=0xc006c148`, return address `0x1060c2c6`; `onOpen` returned `this`; firmware wrote `session+0x50` (`0x1060c29c`, `0x1060c2cc`) and `session+0xa9=1` (`0x1060c304`); 2 276 979 insns, halt; no `onClose`; handler never cached |
| **idle event** (negative control) | handler called at `0x1060c350` (`this=0xc006c148, phase=2, event=session+0x54`); matchers isUp/isDown/isRight/isLeft + OK/MENU/e-dial queries all ran the **real** event methods; nothing changed, no switch |
| **DOWN** | `isDown` (`0x1060c888` → event slot3 `0x104b73f6`) fired; **selection 2→3 stored at `0x106115a8`**; redraw ran; no switch |
| DOWN, UP | 3→4 (`0x106115a8`), 4→3 (`0x1061157a`) |
| RIGHT | `isRight` fired; handler adjusted the selected item via `0x10611ba6(this, sel, 0)`; selection unchanged |

## Boundaries (RECONSTRUCTED / modelled — explicit and narrow)
| boundary | model | why it is not a decision |
|---|---|---|
| allocator `0x101f55ae` | bump allocator | supplies memory only |
| `int #0x40` RTOS syscalls | return 0 (opt-in `stub_int`) | task/flag/semaphore creation and the display-on wait; the framework's branching never depends on the value in the executed paths (N3 shows execution simply stops without it) |
| `0x104a9486` display lock + notify | return 0 | it dereferences an **observer registered at boot** (`*(state+4)`, NULL here → the firmware would `call @0` at `0x10621268`); its return value is not consumed by SHOW. Every other display step — surface descriptors, draw builder, glyph renderer — ran genuinely |
| key-state record | 0x48 bytes written by the harness | **encoded with the firmware's own key table** (`0x104b7280` → `0x1077bf18`): `{byte index, mask}`, mask read as the top byte; `+4` = level array (bit set = key up; bytes 9/10 = e-dial deltas), `+0x15` = pressed-edge array. A mis-encoded record is rejected by the firmware (N2) |
Python never installs a vtable, never writes `session+0x50/+0xa9`, never selects a handler, and never
calls `onOpen` or the handler directly (tests X1/X2).

## Event target (Part 7) — EXECUTED
The event target is **`session+0x50`** (the current screen) inside the **screen session object** (0xb4
bytes, allocated by the manager's slot1 and stored at **`MGR+4 = 0xc006bc00`** by `0x1060c48a`). Key
events reach it through the session's **post-event interface** (`+0x30`, vtable `0x1079ee00` slot2 →
`0x1060c06a`, adjustor −0x30), which fills the event object at `+0x54` and raises flag bit2; the task body
then dispatches with `event = session+0x54`. **UNKNOWN:** the producer that calls the `+0x30` interface
(the input task) — not traced; it is not needed for the dispatch itself.

## Dispatch model (Part 8) — decided by execution
- **Dynamic:** the handler is resolved from `*(screen+0x58)` at **every** dispatch (`0x1060c342–0x1060c350`);
  the fnptr `0x1061152a` is never written to RAM (B8). M9.3's cached-handler hypothesis is **closed**.
- **Layered:** a generic session loop (`0x1060c14a`) owns the current screen and performs the
  `onClose`/`onOpen` switch when a handler returns a different object; handlers return `this` (stay),
  another screen (switch — e.g. page wrap via the ring `+8/+0xc`, or the service object returning the child
  it opened at `+0xac`), or `0` (close → `0x101f37f4`).
- **Service-command path (STATIC):** `OPEN_DEBUG_MENU` → cascade `0x1060f9aa` sets `req[0x23]` → the
  service screen's `onOpen 0x1060f56e` raises the task flag → task `0x1060f704` → executor `0x10610068`
  opens the Dev menu and stores it at `ctx+0xac`; on the next event the service handler `0x1060f50a` returns
  `*(ctx+0xac)` → the session switches to the Dev menu. Mode 3 of SHOW reaches the same screen directly, which
  is what was executed here.

## Success tiers
| tier | status |
|---|---|
| minimum — validate M13 + recover the complete show function | ✅ (`K5II_M14_independent_audit.md`; function = `0x1060c212`, plus the executor `0x10610068` that M13 had pointed at) |
| intermediate — genuine pointer propagation/storage executed | ✅ (`session+0x50` by `0x1060c29c/0x1060c2cc`) |
| full — framework-driven invocation of `0x10611674` | ✅ (`0x1060c2c2`) |
| stretch — event-target storage | ✅ (`session+0x50`; session at `0xc006bc00`) |
| ultimate — firmware dispatch into `0x1061152a` | ✅ (`0x1060c350`, genuine event object + `isKey`) |

## Regression
FR core 24/24 (after adding `bandl/bandh/borl/borh/beorl/beorh/btstl/btsth`), M8 14/14, M11 12/12, M12 9/9,
M14 26/26.

## Still UNKNOWN / not done
- The input-task producer of key records; the consumer photographic menu (separate subsystem, M9.x) is
  untouched by this milestone; the display observer registered at boot (`*(state+4)`) is not modelled.
