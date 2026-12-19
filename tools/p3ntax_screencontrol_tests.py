#!/usr/bin/env python3
"""Tests for M12 — the firmware's activation entry executes; the deferred-activation blocker is explicit.

Each test is labelled DYNAMIC (firmware executed), STATIC (disassembly), or BLOCKED.
Run:  python3 p3ntax_screencontrol_tests.py
"""
import sys, subprocess
import p3ntax_screencontrol as S

PASS = FAIL = 0
def check(name, cond, extra=""):
    global PASS, FAIL
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}{('  — ' + extra) if extra else ''}")
    PASS += bool(cond); FAIL += (not cond)
    return cond

print("M12 — ScreenControl / activation-entry verification:\n")

r = S.execute_open_routine()

# DYNAMIC: the real activation entry executes and the firmware installs the vtable
check("1. [DYNAMIC] open routine 0x106114f8 executes cleanly", r["status"] == "halt",
      f"{r['insns']} insns")
check("2. [DYNAMIC] firmware installed the derived vtable at obj+0x58 during the open routine",
      r["vtable_installed"] == S.MENU_VTABLE)

# DYNAMIC: active-screen / deferred registration observed
check("3. [DYNAMIC] menu is pushed onto the callback queue 0xc00778cc", r["pushed_node"],
      f"queue top=0x{r['queue_top']:08x}")
check("3b. [DYNAMIC] the node links to the construction-pushed singleton 0xc00055ac",
      r["node_next"] == 0xc00055ac, f"next=0x{r['node_next']:08x}")

# the open routine does NOT call onOpen directly (activation is deferred) — corrects M11's wording
check("4. [DYNAMIC] the open routine does NOT invoke onOpen directly (activation is deferred)",
      not r["onopen_called"])

# handler not cached during the open routine (consistent with M11, scoped correctly)
check("5. [DYNAMIC] handler 0x1061152a not cached during the open routine", not r["handler_cached"])

# BLOCKED: the deferred node's callback fields are boot-initialised (the earliest missing link)
check("6. [BLOCKED] deferred node 0xc0006ebc callback fields are unset (boot-initialised)",
      r["node_obj"] == 0 and r["node_fn"] == 0,
      "node+4/+8 = 0 -> onOpen caller = queue drain node+8(node+4,2), blocked on boot static-init")

# regression
r1 = subprocess.run([sys.executable, "p3ntax_ui_activation_tests.py"], capture_output=True, text=True)
check("7. M11 activation suite still passes", "ALL PASS" in r1.stdout,
      r1.stdout.strip().splitlines()[-1] if r1.stdout.strip() else "no output")
r2 = subprocess.run([sys.executable, "fr_emu_tests.py"], capture_output=True, text=True)
check("7b. FR emulator regression still passes", "ALL PASS" in r2.stdout,
      r2.stdout.strip().splitlines()[-1] if r2.stdout.strip() else "no output")

print(f"\nRESULT: {PASS} passed, {FAIL} failed  —  {'ALL PASS' if FAIL == 0 else 'FAILURES'}")
sys.exit(1 if FAIL else 0)
