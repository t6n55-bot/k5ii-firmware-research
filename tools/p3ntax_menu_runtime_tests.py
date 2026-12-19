#!/usr/bin/env python3
"""Tests for M8 — proof that ORIGINAL firmware instructions perform the menu state transition.

A passing test must demonstrate firmware behaviour, not merely that the harness returned an expected
value.  So several tests assert *which instruction* wrote the selection field (it must be a firmware
address in ROM, never a stub), and that the injected leaf primitive cannot touch the selection.

Run:  python3 p3ntax_menu_runtime_tests.py
"""
import sys, subprocess
import fr_emu
import p3ntax_menu_runtime as M

PASS = FAIL = 0
def check(name, cond, extra=""):
    global PASS, FAIL
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}{('  — ' + extra) if extra else ''}")
    PASS += bool(cond); FAIL += (not cond)
    return cond


def press_traced(keycode, selection):
    """Like MenuRuntime.press but also records the PC that writes the selection field."""
    cpu = fr_emu.load(); cpu.r[15] = M.STACK
    cpu.mem.wr(M.CTX + M.SEL_OFF, 4, selection)
    cpu.mem.wr(M.CTX + M.FLAG_OFF, 1, 0)
    cpu.mem.wr(M.CTX + 0x58, 4, M.MENU_VTABLE)
    cpu.mem.wr(M.EVENT, 4, M.EVVT)
    cpu.mem.wr(M.EVVT + 0x20, 2, 0); cpu.mem.wr(M.EVVT + 0x24, 4, M.FN_PRESSED)
    cpu.mem.wr(M.EVVT + 0x10, 2, 0); cpu.mem.wr(M.EVVT + 0x14, 4, M.FN_REPEAT)
    cpu.stubs = {M.FN_PRESSED: (lambda c: 1 if c.r[5] == keycode else 0), M.FN_REPEAT: 0}
    cpu.r[4] = M.CTX; cpu.r[5] = M.PHASE_KEY; cpu.r[6] = M.EVENT
    sel_writer = {"pc": None}
    all_writes = {}
    orig = cpu.mem.wr
    def wr(a, sz, val):
        if a == M.CTX + M.SEL_OFF:
            sel_writer["pc"] = cpu.pc
        if 0xc0000000 <= a < 0xd0000000:
            all_writes[a] = val
        return orig(a, sz, val)
    cpu.mem.wr = wr
    st = cpu.run(M.EVENT_HANDLER, max_insns=50000, breakpoints={M.REDRAW_CALL})
    return {"after": cpu.mem.rd(M.CTX + M.SEL_OFF, 4), "status": st, "insns": cpu.icount,
            "sel_writer_pc": sel_writer["pc"], "writes": all_writes, "stub_hits": list(cpu.stub_hits)}

ROM_LO, ROM_HI = 0x10000000, 0x10800000
rt = M.MenuRuntime()

print("M8 — genuine firmware menu handler verification:\n")

# 1. handler identity: the function we execute is the Development-Menu vtable slot[0]
slot0 = fr_emu.load().mem.rd(M.MENU_VTABLE + 0x0c, 4)
check("1. handler is Development-Menu vtable[0] (0x1079fcf0+0x0c -> 0x1061152a)",
      slot0 == M.EVENT_HANDLER, f"slot0=0x{slot0:08x}")

# 2. original firmware instructions actually execute
r = press_traced(M.KEY_DOWN, 4)
check("2. firmware instructions executed for the DOWN event", r["insns"] > 40, f"{r['insns']} insns")

# 3. the selection field changed, and a FIRMWARE instruction (in ROM) wrote it — not a stub
check("3. DOWN moved selection 4 -> 5", r["after"] == 5, f"after={r['after']}")
check("3b. the selection store was executed by a firmware instruction in ROM",
      r["sel_writer_pc"] is not None and ROM_LO <= r["sel_writer_pc"] < ROM_HI,
      f"written by 0x{(r['sel_writer_pc'] or 0):08x}")
check("3c. the store site is the handler's own increment path (0x106115a8)",
      r["sel_writer_pc"] == 0x106115a8)

# 4. repeated DOWN is consistent (each press advances by one until the ceiling)
seq = [4]
for _ in range(6):
    seq.append(rt.press(M.KEY_DOWN, seq[-1])["after"])
check("4. repeated DOWN steps 4->5->6->7->8 then holds at 8",
      seq == [4, 5, 6, 7, 8, 8, 8], str(seq))

# 5. UP reverses the transition
check("5. UP moves 5 -> 4 (reverses DOWN)", rt.press(M.KEY_UP, 5)["after"] == 4)

# 6. genuine firmware bounds (NOT coded by us): DOWN ceiling 8, UP floor 2
check("6. DOWN at ceiling 8 stays 8", rt.press(M.KEY_DOWN, 8)["after"] == 8)
check("6b. UP at floor 2 stays 2", rt.press(M.KEY_UP, 2)["after"] == 2)

# 7. no unexpected memory corruption — only the auto-repeat counters and the selection field change
r = press_traced(M.KEY_DOWN, 4)
touched = {a - M.CTX for a in r["writes"] if M.CTX <= a < M.CTX + 0x100}
allowed = {M.REP_OFF_A, M.REP_OFF_B, M.SEL_OFF, M.FLAG_OFF, 0x58}  # setup fields + firmware writes
check("7. only expected ctx fields written (no stray corruption)",
      touched <= allowed, f"offsets={sorted(hex(x) for x in touched)}")

# 8. the injected stub cannot fabricate the result: leaf returns are only 0/1 and never write memory.
#    Prove it by forcing the leaf to ALWAYS say "yes": the handler must then treat it as UP (first
#    matcher), i.e. the selection moves DOWN-ward only when the event genuinely matches DOWN.
cpu = fr_emu.load(); cpu.r[15] = M.STACK
cpu.mem.wr(M.CTX + M.SEL_OFF, 4, 4); cpu.mem.wr(M.CTX + M.FLAG_OFF, 1, 0)
cpu.mem.wr(M.EVENT, 4, M.EVVT)
cpu.mem.wr(M.EVVT + 0x20, 2, 0); cpu.mem.wr(M.EVVT + 0x24, 4, M.FN_PRESSED)
cpu.mem.wr(M.EVVT + 0x10, 2, 0); cpu.mem.wr(M.EVVT + 0x14, 4, M.FN_REPEAT)
cpu.stubs = {M.FN_PRESSED: 1, M.FN_REPEAT: 1}          # leaf says "yes" to EVERY key
cpu.r[4] = M.CTX; cpu.r[5] = M.PHASE_KEY; cpu.r[6] = M.EVENT
cpu.run(M.EVENT_HANDLER, max_insns=50000, breakpoints={M.REDRAW_CALL})
always_yes = cpu.mem.rd(M.CTX + M.SEL_OFF, 4)
# UP is checked first; "yes to everything" => UP path taken => 4 -> 3 (decrement), proving the
# matcher ORDER and arithmetic are firmware-decided, not dictated by the stub value.
check("8. a 'yes-to-all' leaf makes firmware take the UP path (4 -> 3), proving firmware decides",
      always_yes == 3, f"after={always_yes}")

# 9. LEFT/RIGHT are recognised by distinct firmware matchers (keycodes 0x13/0x14) and do NOT move
#    the selection index (they are value-change events)
left = rt.press(M.KEY_LEFT, 4)["after"]; right = rt.press(M.KEY_RIGHT, 4)["after"]
check("9. LEFT/RIGHT leave the selection index unchanged (value-change keys)",
      left == 4 and right == 4, f"left->{left} right->{right}")

# 9d. generalization: the shared nav engine drives OTHER menu classes, not just the Development menu.
#     Execute each family handler's DOWN via a selection watchpoint; most share 4->5 (a couple have
#     different item counts / wrap, which is itself firmware-decided).
results = {h: M.press_menu(h, M.KEY_DOWN, 4)[0] for h in M.NAV_MENU_HANDLERS}
moved = sum(1 for v in results.values() if v != 4)
check("9d. the shared nav engine executes DOWN across multiple genuine menu classes",
      moved >= 5 and results[0x106122c0] == 5 and results[0x1061152a] == 5,
      f"{moved}/{len(results)} menu classes moved selection; e.g. 0x106122c0 -> {results[0x106122c0]}")

# 10. emulator regression suite still passes
res = subprocess.run([sys.executable, "fr_emu_tests.py"], capture_output=True, text=True)
check("10. emulator regression suite passes (24/24)", "ALL PASS" in res.stdout,
      res.stdout.strip().splitlines()[-1] if res.stdout.strip() else "no output")

print(f"\nRESULT: {PASS} passed, {FAIL} failed  —  {'ALL PASS' if FAIL == 0 else 'FAILURES'}")
sys.exit(1 if FAIL else 0)
