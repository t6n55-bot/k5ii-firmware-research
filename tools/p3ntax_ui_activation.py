#!/usr/bin/env python3
"""p3ntax_ui_activation.py — M11: execute the ORIGINAL firmware UI activation sequence.

Lets the Pentax firmware construct and activate its own Development-menu object (ctor chain, then
onOpen), so we observe registration/dispatch from genuine firmware instructions — no RAM dump, no
Python-fabricated object. Offline; ROM + private emulated RAM.

Boundary (M11 strict rules): Python allocates RAM and models a few justified services; Python does NOT
install the vtable, choose the handler, or fabricate registration — the firmware does that.
"""
import fr_emu

DERIVED_CTOR = 0x10611458
BASE_CTOR    = 0x1060ca62
ONOPEN       = 0x10611674
HANDLER      = 0x1061152a
MENU_VTABLE  = 0x1079fcf0
BASE_VTABLE  = 0x1079efe0
ALLOC        = 0x101f55ae

CTX   = 0xc0100000      # the menu object `this` (we supply the allocation, as the real open routine does)
STACK = 0xc0020000
HEAP  = 0xc0400000      # bump heap for any firmware alloc


def new_cpu():
    cpu = fr_emu.load()
    cpu.r[15] = STACK
    return cpu


def instrument(cpu, obj_lo, obj_hi, trace_calls, writes, call_log):
    """Hook step() to log firmware calls, and wrap mem.wr to record RAM writes."""
    from fr_subset import decode
    orig_step = cpu.step
    def step(delay=False):
        p = cpu.pc
        w = (cpu.mem._rb(p) << 8) | cpu.mem._rb(p + 1)
        # record an about-to-execute indirect/relative call target
        if trace_calls and not delay:
            tgt = None
            if (w & 0xfff0) in (0x9f10, 0x9710) and (w & 0x10):      # call @ri
                tgt = cpu.r[w & 0xf]
            elif (w >> 12) == 0xd:                                   # call rel
                from fr_emu import u32, sx
                tgt = u32(p + 2 + 2 * sx(w & 0x7ff, 11))
            if tgt is not None:
                call_log.append((p, tgt))
        return orig_step(delay)
    cpu.step = step

    orig_wr = cpu.mem.wr
    def wr(a, sz, val):
        if 0xc0000000 <= a < 0xd0000000:
            writes.append((cpu.pc, a, sz, val))
        return orig_wr(a, sz, val)
    cpu.mem.wr = wr


def run_ctor(max_insns=200000, stub_int=False):
    """Phase B: execute the derived constructor chain on a supplied (zeroed) object region."""
    cpu = new_cpu()
    heap = [HEAP]
    def alloc(c):                      # RTOS allocator: bump-allocate (justified: supplies memory only)
        p = heap[0]; heap[0] += 0x400; return p
    cpu.stubs = {ALLOC: alloc}
    if stub_int:
        cpu.stub_int = 1
    cpu.r[4] = CTX                      # supply the object (as the real open routine passes 0xc006c148)
    writes, call_log = [], []
    instrument(cpu, CTX, CTX + 0x6c, True, writes, call_log)
    status = cpu.run(DERIVED_CTOR, max_insns=max_insns)
    return cpu, status, writes, call_log


def dump_object(cpu, base=CTX, size=0x70):
    return {f"+0x{off:02x}": cpu.mem.rd(base + off, 4) for off in range(0, size, 4)}


def run_onopen(cpu, stub_int=True, max_insns=1_000_000):
    """Phase C: execute the activation method onOpen (0x10611674) on the firmware-built object.
    Returns (status, writes, call_log). Watches for the handler being cached to RAM."""
    heap = [HEAP + 0x40000]
    base_stubs = dict(cpu.stubs)
    base_stubs[ALLOC] = (lambda c: (heap.__setitem__(0, heap[0] + 0x400) or heap[0] - 0x400))
    cpu.stubs = base_stubs
    if stub_int:
        cpu.stub_int = 1
    writes, call_log = [], []
    instrument(cpu, CTX, CTX + 0x6c, True, writes, call_log)
    cpu.r[4] = CTX
    status = cpu.run(ONOPEN, max_insns=max_insns)
    return status, writes, call_log


def handler_cached(writes):
    """True iff the firmware wrote the handler fnptr (0x1061152a) anywhere in RAM (the M9.3 hypothesis)."""
    return [(hex(pc), hex(a)) for pc, a, sz, val in writes if val == HANDLER]


if __name__ == "__main__":
    cpu, status, writes, calls = run_ctor()
    print(f"=== Phase B: executed derived ctor 0x{DERIVED_CTOR:08x} ===")
    print(f"status={status}  instructions={cpu.icount}  pc=0x{cpu.pc:08x}")
    print(f"\nfirmware calls made during construction ({len(calls)}):")
    seen = []
    for pc, tgt in calls:
        if tgt not in [t for _, t in seen]:
            seen.append((pc, tgt))
    for pc, tgt in seen[:30]:
        print(f"   @0x{pc:08x} -> 0x{tgt:08x}")
    vt58 = cpu.mem.rd(CTX + 0x58, 4)
    print(f"\n*(obj+0x58) [vtable] = 0x{vt58:08x}  "
          f"({'DERIVED menu vtable' if vt58 == MENU_VTABLE else 'base' if vt58 == BASE_VTABLE else '?'})")
    print(f"*(obj+0x54) [selection] = {cpu.mem.rd(CTX + 0x54, 4)}")
    print(f"return r4 = 0x{cpu.r[4]:08x}")
    print(f"\nobject writes to CTX region: "
          f"{sorted(set(hex(a - CTX) for _, a, _, _ in writes if CTX <= a < CTX + 0x80))}")
