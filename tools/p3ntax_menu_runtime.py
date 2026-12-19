#!/usr/bin/env python3
"""p3ntax_menu_runtime.py — execute the ORIGINAL Pentax K-5 II menu handler (M8).

This does NOT simulate menu logic in Python.  It reconstructs the minimum runtime state the firmware
needs (a menu object + an input event object in emulated RAM) and then executes the camera's own
Fujitsu FR instructions to perform the menu-state transition.  The new selection is computed by
original firmware code, not by us.

=== What was reverse-engineered (see K5II_menu_subsystem_map.md / K5II_button_event_path.md) ===

Development-Menu object  (vtable @ 0x1079fcf0, next to the "Development Menu" label strings):
    slot[0] @+0x0c  0x1061152a  event/update handler  <-- WE EXECUTE THIS
    slot[1] @+0x14  0x10611674  onOpen  (reads live DEBUG MODE/CARDDOOR/... settings into ctx)
    slot[2] @+0x1c  0x106116ac  onClose
    slot[3] @+0x24  0x106114c2  dtor

Menu object fields (offsets into the object `this`):
    +0x54  selection index   (int; the field the handler increments/decrements)
    +0x58  vtable pointer    (set by the dtor path)
    +0x5e..+0x62,+0x68  per-item toggle state (DEBUG MODE <EN/DIS>, etc.)
    +0x3c,+0x40  per-direction auto-repeat counters (written by the matchers)
    +0x64  "consumed/closing" flag (handler early-outs if non-zero)

Event handler 0x1061152a(this=r4, phase=r5, event=r6):
    phase r5==2 is the key-event phase.  It asks the menu-engine matchers whether the event is UP/DOWN
    and, if so, moves `this+0x54` within genuine firmware bounds, then redraws:
        0x1060c824  isUp(event)    queries event.isKey(0x11)      -> if sel>2: sel -= 1
        0x1060c888  isDown(event)  queries event.isKey(0x12)      -> if sel<8: sel += 1
        0x1060c8ec  isRight(event) queries event.isKey(0x14)      (value change)
        0x1060c950  isLeft(event)  queries event.isKey(0x13)      (value change)
        0x10611734  (re)draw builder  <-- we BREAKPOINT here; the selection store already happened

Key codes (passed as r5 to event.isKey): UP=0x11  DOWN=0x12  LEFT=0x13  RIGHT=0x14.

=== The ONLY injected behaviour (documented stub) ===

The input event is a C++ object whose virtual `isKey(code)` reads a hardware-delivered keycode.  That
single leaf primitive is the hardware boundary, so we inject it:
    event.isKeyPressed(code) -> 1 iff code == the keycode this event carries, else 0
    event.isKeyRepeat(code)  -> 0  (no auto-repeat in a single synthetic press)
Everything else — the UP/DOWN/LEFT/RIGHT matcher logic, the bounds test, the increment, the store —
executes as original firmware instructions.  The stub does NOT compute the new selection.

Offline only: ROM image + private emulated RAM.  No camera writes.
"""
import fr_emu

# ---- firmware addresses (K-5 II v1.04, runtime = fileoffset + 0x10000000) ----
MENU_VTABLE   = 0x1079fcf0
EVENT_HANDLER = 0x1061152a      # vtable slot[0]: the key-event handler we execute
REDRAW_CALL   = 0x106115ea      # call to the draw builder; selection store is already done here
IS_UP         = 0x1060c824
IS_DOWN       = 0x1060c888
IS_RIGHT      = 0x1060c8ec
IS_LEFT       = 0x1060c950
DRAW_BUILDER  = 0x10611734

SEL_OFF   = 0x54                # selection index field
FLAG_OFF  = 0x64                # consumed/closing flag (0 = handle the event)
REP_OFF_A = 0x3c               # auto-repeat counters the matchers reset
REP_OFF_B = 0x40

KEY_UP, KEY_DOWN, KEY_LEFT, KEY_RIGHT = 0x11, 0x12, 0x13, 0x14
PHASE_KEY = 2                   # r5 phase value for the key-event path

# ---- emulated RAM layout (private; nothing here is the camera's real RAM) ----
CTX   = 0xc0100000             # the menu object `this`
STACK = 0xc0020000
EVENT = 0xc0200000             # the input event object
EVVT  = 0xc0210000             # the event object's vtable
# synthetic leaf-primitive addresses (represent event.isKey*, the hardware boundary)
FN_PRESSED = 0xee000020        # reached via vtable+0x20 (primary "pressed?" query)
FN_REPEAT  = 0xee000010        # reached via vtable+0x10 (secondary "repeat?" query)


class MenuRuntime:
    """Reconstructs the firmware menu runtime state and executes the genuine handler."""

    def __init__(self):
        self.last = {}

    def press(self, keycode, selection, flag=0):
        """Execute the firmware event handler for a single key press.

        keycode   : the hardware keycode the input event carries (KEY_UP/KEY_DOWN/...).
        selection : the menu's current selection index (written to ctx+0x54 beforehand).
        Returns a dict with before/after selection, status, instruction count, stub hits, and the
        set of memory addresses the firmware wrote (for the no-corruption check).
        """
        cpu = fr_emu.load()
        cpu.r[15] = STACK

        # --- menu object (this) ---
        cpu.mem.wr(CTX + SEL_OFF, 4, selection)
        cpu.mem.wr(CTX + FLAG_OFF, 1, flag)
        cpu.mem.wr(CTX + 0x58, 4, MENU_VTABLE)

        # --- input event object: event+0 = vtable; MI vtable entries are [adj:2][pad:2][fn:4] ---
        cpu.mem.wr(EVENT, 4, EVVT)
        cpu.mem.wr(EVVT + 0x20, 2, 0); cpu.mem.wr(EVVT + 0x24, 4, FN_PRESSED)
        cpu.mem.wr(EVVT + 0x10, 2, 0); cpu.mem.wr(EVVT + 0x14, 4, FN_REPEAT)

        # --- the ONLY injected behaviour: the event's leaf isKey primitive (hardware boundary) ---
        cpu.stubs = {
            FN_PRESSED: (lambda c: 1 if c.r[5] == keycode else 0),   # this event IS `keycode`
            FN_REPEAT:  0,                                           # single press, no auto-repeat
        }

        # --- call the genuine handler: handler(this=CTX, phase=KEY, event=EVENT) ---
        cpu.r[4] = CTX; cpu.r[5] = PHASE_KEY; cpu.r[6] = EVENT

        # trace memory writes so we can prove only the expected fields change
        writes = {}
        orig_wr = cpu.mem.wr
        def traced_wr(a, sz, val):
            if 0xc0000000 <= a < 0xd0000000:
                writes[a] = (sz, val)
            return orig_wr(a, sz, val)
        cpu.mem.wr = traced_wr

        status = cpu.run(EVENT_HANDLER, max_insns=50000, breakpoints={REDRAW_CALL})
        after = cpu.mem.rd(CTX + SEL_OFF, 4)
        self.last = {
            "keycode": keycode, "before": selection, "after": after, "status": status,
            "insns": cpu.icount, "leaf_calls": len(cpu.stub_hits),
            "ctx_writes": {hex(a): v for a, v in writes.items() if CTX <= a < CTX + 0x100},
        }
        return self.last


def key_name(code):
    return {KEY_UP: "UP", KEY_DOWN: "DOWN", KEY_LEFT: "LEFT", KEY_RIGHT: "RIGHT"}.get(code, hex(code))


# --- the service-menu family shares ONE navigation engine ------------------------------------------
# All 18 classes derive from the base menu ctor 0x1060ca62; these 7 slot-0 handlers use the shared
# UP/DOWN engine (they all call the isDown matcher 0x1060c888 and store selection at this+0x54).
# So the Phase-C technique is not specific to one menu — it drives the whole family.
NAV_MENU_HANDLERS = {
    0x1061152a: "Development menu (vtable 0x1079fcf0)",
    0x106122c0: "service menu (vtable 0x107a000c)",
    0x10611cee: "service menu (vtable 0x1079fedc)",
    0x10612924: "service menu (vtable 0x107a0178)",
    0x10612d98: "service menu (vtable 0x107a0298)",
    0x106136ee: "service menu (vtable 0x107a057c)",
    0x1060e24a: "service menu (vtable 0x1079f404)",
}


def press_menu(handler, keycode, selection, flag=0):
    """Execute ANY service-menu nav handler. Uses a watchpoint on the selection field so it works
    without knowing each menu's redraw address: we stop the instant the firmware writes this+0x54."""
    cpu = fr_emu.load(); cpu.r[15] = STACK
    cpu.mem.wr(CTX + SEL_OFF, 4, selection)
    cpu.mem.wr(CTX + FLAG_OFF, 1, flag)
    cpu.mem.wr(CTX + 0x58, 4, MENU_VTABLE)
    cpu.mem.wr(EVENT, 4, EVVT)
    cpu.mem.wr(EVVT + 0x20, 2, 0); cpu.mem.wr(EVVT + 0x24, 4, FN_PRESSED)
    cpu.mem.wr(EVVT + 0x10, 2, 0); cpu.mem.wr(EVVT + 0x14, 4, FN_REPEAT)
    cpu.stubs = {FN_PRESSED: (lambda c: 1 if c.r[5] == keycode else 0), FN_REPEAT: 0}
    cpu.r[4] = CTX; cpu.r[5] = PHASE_KEY; cpu.r[6] = EVENT
    cpu.watchpoints = {CTX + SEL_OFF}
    status = cpu.run(handler, max_insns=50000)
    return cpu.mem.rd(CTX + SEL_OFF, 4), status


if __name__ == "__main__":
    rt = MenuRuntime()
    print("Executing the original Pentax Development-Menu handler 0x1061152a under emulation.\n")
    print("  DOWN presses (event keycode 0x12):")
    for sel in (3, 4, 5, 6, 7, 8):
        r = rt.press(KEY_DOWN, sel)
        print(f"    sel {sel} --DOWN--> {r['after']}   ({r['insns']} firmware insns, "
              f"{r['leaf_calls']} leaf isKey calls, {r['status']})")
    print("\n  UP presses (event keycode 0x11):")
    for sel in (2, 3, 4, 8):
        r = rt.press(KEY_UP, sel)
        print(f"    sel {sel} --UP----> {r['after']}   ({r['insns']} firmware insns, {r['status']})")
    print("\n  The new selection is produced by original firmware instructions; only the event's")
    print("  isKey primitive (the hardware keypress) is injected.")
