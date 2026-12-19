#!/usr/bin/env python3
"""p3ntax_screencontrol.py — M12: execute the ORIGINAL firmware activation entry.

Executes the Development-menu OPEN ROUTINE 0x106114f8 (the real activation entry), which constructs the
menu object with firmware and registers it for deferred activation. Observes the active-screen / deferred
queue mechanism. Offline; ROM + private emulated RAM.

What is DYNAMIC-VERIFIED here: the open routine runs, the firmware installs the vtable, and the menu is
pushed onto the callback queue 0xc00778cc. What is BLOCKED: draining that queue to reach onOpen — the
deferred node 0xc0006ebc's callback fields (+4 object, +8 fn) are boot-initialised (see the doc).
"""
import fr_emu
from fr_emu import u32, sx

OPEN_ROUTINE = 0x106114f8
DERIVED_CTOR = 0x10611458
ONOPEN       = 0x10611674
HANDLER      = 0x1061152a
MENU_VTABLE  = 0x1079fcf0
MENU_OBJ     = 0xc006c148      # the real Development-menu global
NODE         = 0xc0006ebc      # the deferred-activation node the open routine pushes
QUEUE        = 0xc00778cc      # deferred-callback queue (M9.3)
ALLOC        = 0x101f55ae
STACK        = 0xc0020000
HEAP         = 0xc0400000


def run(entry, cpu=None, max_insns=500000, stub_int=False):
    if cpu is None:
        cpu = fr_emu.load(); cpu.r[15] = STACK
    heap = [HEAP]
    cpu.stubs = {ALLOC: (lambda c: (heap.__setitem__(0, heap[0] + 0x400) or heap[0] - 0x400))}
    if stub_int:
        cpu.stub_int = 1
    writes, calls = [], []
    orig = cpu.step
    def step(delay=False):
        p = cpu.pc; w = (cpu.mem._rb(p) << 8) | cpu.mem._rb(p + 1)
        if not delay:
            if (w & 0xfff0) in (0x9f10, 0x9710) and (w & 0x10):
                calls.append((p, cpu.r[w & 0xf]))
            elif (w >> 12) == 0xd:
                calls.append((p, u32(p + 2 + 2 * sx(w & 0x7ff, 11))))
        return orig(delay)
    cpu.step = step
    ow = cpu.mem.wr
    def wr(a, sz, val):
        if 0xc0000000 <= a < 0xd0000000:
            writes.append((cpu.pc, a, sz, val))
        return ow(a, sz, val)
    cpu.mem.wr = wr
    status = cpu.run(entry, max_insns=max_insns)
    return cpu, status, writes, calls


def execute_open_routine():
    cpu, status, writes, calls = run(OPEN_ROUTINE)
    return {
        "status": status, "insns": cpu.icount,
        "vtable_installed": cpu.mem.rd(MENU_OBJ + 0x58, 4),
        "queue_top": cpu.mem.rd(QUEUE, 4),
        "node_next": cpu.mem.rd(NODE, 4),
        "node_obj": cpu.mem.rd(NODE + 4, 4),
        "node_fn": cpu.mem.rd(NODE + 8, 4),
        "onopen_called": [pc for pc, t in calls if t == ONOPEN],
        "handler_cached": [(pc, a) for pc, a, sz, val in writes if val == HANDLER],
        "pushed_node": cpu.mem.rd(QUEUE, 4) == NODE,
    }


if __name__ == "__main__":
    r = execute_open_routine()
    print("=== M12: executed the Development-menu OPEN ROUTINE 0x106114f8 (activation entry) ===")
    print(f"status={r['status']}  instructions={r['insns']}")
    print(f"firmware installed vtable *(0xc006c148+0x58) = 0x{r['vtable_installed']:08x} "
          f"({'derived menu vtable' if r['vtable_installed'] == MENU_VTABLE else '?'})")
    print(f"menu pushed onto callback queue 0xc00778cc: {r['pushed_node']} (top = 0x{r['queue_top']:08x})")
    print(f"deferred node 0xc0006ebc: +0(next)=0x{r['node_next']:08x}  "
          f"+4(obj)=0x{r['node_obj']:08x}  +8(fn)=0x{r['node_fn']:08x}")
    print(f"onOpen 0x10611674 called during open: {'YES' if r['onopen_called'] else 'NO (deferred)'}")
    print(f"handler 0x1061152a cached during open: {'YES' if r['handler_cached'] else 'NO'}")
    print("\nBLOCKER: node+4/+8 are 0 — boot-initialised; draining the queue cannot reach onOpen without")
    print("modelling boot static-init. The onOpen caller is the queue drain 0x106f0b2e -> node+8(node+4,2).")
