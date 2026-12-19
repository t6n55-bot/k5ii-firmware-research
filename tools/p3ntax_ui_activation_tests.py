#!/usr/bin/env python3
"""Tests for M11 — the firmware constructs/activates its own UI object (Phase I).

Each test asserts GENUINE firmware behaviour (firmware installs the vtable, firmware writes fields),
with negative controls that distinguish firmware behaviour from emulator assumptions.

Run:  python3 p3ntax_ui_activation_tests.py
"""
import sys, subprocess
import fr_emu
import p3ntax_ui_activation as A

PASS = FAIL = 0
def check(name, cond, extra=""):
    global PASS, FAIL
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}{('  — ' + extra) if extra else ''}")
    PASS += bool(cond); FAIL += (not cond)
    return cond

print("M11 — firmware UI activation verification:\n")

# 1. derived constructor runs and the FIRMWARE installs the derived vtable at obj+0x58
cpu, status, writes, calls = A.run_ctor()
vt = cpu.mem.rd(A.CTX + 0x58, 4)
# prove the vtable write came from a firmware instruction (st at 0x10611488), not Python
vt_writes = [(pc, val) for pc, a, sz, val in writes if a == A.CTX + 0x58]
check("1. derived ctor halts cleanly", status == "halt", f"{cpu.icount} insns")
check("2. FIRMWARE installed the derived vtable 0x1079fcf0 at obj+0x58",
      vt == A.MENU_VTABLE and any(val == A.MENU_VTABLE for _, val in vt_writes))
check("2b. the vtable store was executed by firmware instr 0x10611488",
      any(pc == 0x10611488 for pc, _ in vt_writes), f"writers={[hex(p) for p,_ in vt_writes]}")

# 3. firmware initialised selection and the base-ctor args
check("3. firmware set selection (obj+0x54) = 2", cpu.mem.rd(A.CTX + 0x54, 4) == 2)
check("3b. firmware set base-ctor args obj+0x4c=2, obj+0x50=8",
      cpu.mem.rd(A.CTX + 0x4c, 4) == 2 and cpu.mem.rd(A.CTX + 0x50, 4) == 8)

# 4. NEGATIVE CONTROL — the BASE ctor alone installs the BASE vtable (so the derived vtable is the
#    derived ctor's doing, not a constant we pre-wrote)
cpu_b = A.new_cpu()
heap = [A.HEAP]
cpu_b.stubs = {A.ALLOC: (lambda c: (heap.__setitem__(0, heap[0] + 0x400) or heap[0] - 0x400))}
cpu_b.r[4] = A.CTX; cpu_b.r[5] = 2; cpu_b.r[6] = 8
cpu_b.run(A.BASE_CTOR, max_insns=200000)
check("4. negative control: base ctor alone installs the BASE vtable 0x1079efe0",
      cpu_b.mem.rd(A.CTX + 0x58, 4) == A.BASE_VTABLE,
      f"got 0x{cpu_b.mem.rd(A.CTX + 0x58, 4):08x}")

# 5. activation (onOpen) executes genuine firmware
cpu2, _, _, _ = A.run_ctor()
st, w2, calls2 = A.run_onopen(cpu2)
check("5. onOpen executes firmware (reads settings, display-on, draw)", cpu2.icount > 2000,
      f"status={st}")
# onOpen reads live settings via the real getters 0x10615fca..0x1061616e
getters = {0x10615fca, 0x1061600c, 0x1061604e, 0x10616090, 0x106160d2, 0x1061616e}
called = {t for _, t in calls2}
check("5b. onOpen calls the real setting-getters into the object", bool(getters & called),
      f"{len(getters & called)}/6 getters called")

# 6. CACHED-HANDLER HYPOTHESIS (M9.3 Hyp.A) — REFUTED: firmware never writes the handler fnptr to RAM
cached_ctor = A.handler_cached(writes)
cached_open = A.handler_cached(w2)
check("6. cached-handler hypothesis REFUTED: handler 0x1061152a never cached to RAM",
      not cached_ctor and not cached_open,
      f"ctor={cached_ctor} onOpen={cached_open}")

# 7. construction performs OBSERVABLE registration (pushes onto the callback queue 0x106f0b6a)
pushes = [pc for pc, t in calls if t == 0x106f0b6a]
check("7. construction performs observable registration (callback-queue pushes)",
      len(pushes) >= 1, f"{len(pushes)} pushes at {[hex(p) for p in pushes]}")

# 8. regression: M8 menu-runtime + FR emulator suites still pass
r1 = subprocess.run([sys.executable, "p3ntax_menu_runtime_tests.py"], capture_output=True, text=True)
check("8. M8 menu-runtime suite still passes", "ALL PASS" in r1.stdout,
      r1.stdout.strip().splitlines()[-1] if r1.stdout.strip() else "no output")
r2 = subprocess.run([sys.executable, "fr_emu_tests.py"], capture_output=True, text=True)
check("8b. FR emulator regression still passes", "ALL PASS" in r2.stdout,
      r2.stdout.strip().splitlines()[-1] if r2.stdout.strip() else "no output")

print(f"\nRESULT: {PASS} passed, {FAIL} failed  —  {'ALL PASS' if FAIL == 0 else 'FAILURES'}")
sys.exit(1 if FAIL else 0)
