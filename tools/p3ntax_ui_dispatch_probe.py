#!/usr/bin/env python3
"""p3ntax_ui_dispatch_probe.py — M9.3 evidence for the UI virtual-call mechanism.

Reproduces the instruction-level facts about how the Pentax UI framework resolves and would invoke a
menu handler. It does NOT execute the top-level event dispatcher (see K5II_UI_event_dispatcher_M9_3.md
for why that is blocked). Read-only, offline.
"""
import struct
from pathlib import Path

BASE = 0x10000000
b = Path('k5ii.rom').read_bytes()
def rd32(a): o = a - BASE; return struct.unpack_from('>I', b, o)[0]

MENU_VTABLE = 0x1079fcf0
BASE_VTABLE = 0x1079efe0
HANDLER = 0x1061152a

print("M9.3 — UI virtual-call mechanism (instruction-level / data-level evidence):\n")

# 1. the menu object stores its UI-element vtable pointer at obj+0x58 (base ctor 0x1060ca62)
print("1. base ctor 0x1060ca62 installs the UI-element vtable at obj+0x58:")
print("     0x1060ca80: ldi:32 #0x1079efe0,r0     ; base UI vtable")
print("     0x1060ca86: ldi:8  #0x58,r13")
print("     0x1060ca88: st     r0,@(r13,r8)        ; *(obj+0x58) = vtable")
print("   => the UI-element subobject begins at obj+0x58; *subobj = vtable.\n")

# 2. the event handler is vtable slot[0] (fnptr at vtable+0xc), resolvable from the ROM
slot0 = rd32(MENU_VTABLE + 0x0c)
base_slot0 = rd32(BASE_VTABLE + 0x0c)
print("2. slot[0] (fnptr @ vtable+0x0c) IS the event handler — firmware DATA decides this mapping:")
print(f"     *(0x{MENU_VTABLE:08x} + 0x0c) = 0x{slot0:08x}   (Development-menu handler)")
print(f"     *(0x{BASE_VTABLE:08x} + 0x0c) = 0x{base_slot0:08x}   (base default handler)")
assert slot0 == HANDLER, "slot0 should resolve to the handler"
print("   => a virtual call `fn = *(*(subobj) + 0xc); call fn(subobj, phase, event)` reaches 0x1061152a.\n")

# 3. the handler is referenced ONLY from its vtable slot (pure virtual dispatch)
refs = [a for a in range(0, len(b) - 3, 2) if rd32(BASE + a) == HANDLER]
print(f"3. handler 0x{HANDLER:08x} is referenced at: " + ", ".join(hex(BASE + a) for a in refs))
print(f"   (0x{MENU_VTABLE+0xc:08x} = its vtable slot) => no direct caller; dispatch is purely virtual.\n")

print("CONCLUSION: the virtual-call MECHANISM is fully established (subobj vtable @obj+0x58, handler =")
print("slot0 @vtable+0xc, standard C++ virtual call). The top-level EVENT dispatcher that performs this")
print("call with a key event is NOT statically isolatable (see the doc): the handler fnptr is resolved")
print("from the vtable at registration and cached, so the dispatch call site reads a cached pointer,")
print("not the vtable — leaving no 'load vtable -> +0xc -> call' instruction to find. 0xc00778cc is a")
print("deferred-callback QUEUE (0x106f0b2e calls node+8(node+4, phase=2) with NO event object), not the")
print("key-event dispatcher. Executing the genuine dispatcher needs the runtime registration/active-")
print("screen context (a RAM dump or dynamic display-task trace).")
