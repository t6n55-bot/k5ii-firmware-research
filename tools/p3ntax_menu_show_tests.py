#!/usr/bin/env python3
"""p3ntax_menu_show_tests.py — M14 tests: the ORIGINAL menu show lifecycle + event dispatch in fr_emu.

Every positive assertion checks that a FIRMWARE instruction (PC inside ROM 0x10000000..) performed the
step — never Python.  Negative controls show the framework decides (wrong mode -> no onOpen; a
mis-encoded key record -> firmware sees no key; no RTOS model -> execution stops at the first syscall).
"""
import sys
import fr_emu
import p3ntax_menu_show as M

ROM = range(0x10000000, 0x10b00000)
results = []


def check(name, cond, detail=""):
    results.append((name, bool(cond)))
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))


def in_rom(pcs): return len(pcs) > 0 and all(pc in ROM for pc in pcs)


print("== M14 menu show lifecycle (one shared genuine run) ==")
h, out = M.full_run()
A, B = out["A_create_session"], out["B_show"]
C, D, E, F, G = (out[k] for k in ("C_event_idle", "D_event_down", "E_event_down_again", "F_event_up", "G_event_right"))
sess = A["session"]

# --- A: the firmware builds the session -------------------------------------------------------------
check("A1 firmware allocates+constructs the screen session (MGR slot1 0x1060c45a halts)",
      A["status"] == "halt" and sess == M.HEAP, f"session=0x{sess:x}, {A['insns']} insns")
check("A2 session vtable 0x1079ecb0 written by a FIRMWARE instruction",
      A["session_vtable"] == M.SESSION_VT and in_rom(A["session_vt_writer_pc"]),
      f"writer {[hex(p) for p in A['session_vt_writer_pc']]}")
check("A3 key-event object constructed by firmware at session+0x54 (vtable 0x107810d4)",
      A["event_vtable_at_sess54"] == M.EVENT_VT and in_rom(A["event_vt_writer_pc"]),
      f"writer {[hex(p) for p in A['event_vt_writer_pc']]}")
check("A4 firmware opens the Development menu (open routine called from the session factory)",
      A["dev_vtable"] == M.DEV_VT and A["dev_selection"] == 2 and in_rom(A["dev_open_called_from"]),
      f"from {[hex(p) for p in A['dev_open_called_from']]}")
check("A5 firmware links the service pages into a ring (+8 next / +0xc prev)",
      A["ring_next_of_dev"] in ROM.__class__(0xc0000000, 0xc1000000) and A["ring_prev_of_dev"] in range(0xc0000000, 0xc1000000),
      f"next=0x{A['ring_next_of_dev']:x} prev=0x{A['ring_prev_of_dev']:x}")

# --- B: the genuine SHOW sequence ----------------------------------------------------------------------
check("B1 SHOW 0x1060c212(session, mode=3) runs to completion", B["status"] == "halt", f"{B['insns']} insns")
check("B2 SHOW's mode switch calls the Dev-menu open routine (0x1060c296)", B["open_routine_called"] == [0x1060c296])
oc = B["onopen_calls"]
check("B3 onOpen invoked BY THE FRAMEWORK at 0x1060c2c2 through *(obj+0x58) slot1",
      len(oc) == 1 and oc[0]["caller_pc"] == M.ONOPEN_SITE and oc[0]["object"] == M.DEV_OBJ
      and oc[0]["vtable"] == M.DEV_VT and oc[0]["fnptr_addr"] == M.DEV_VT + 0x14 and oc[0]["fn"] == M.DEV_ONOPEN
      and oc[0]["adjustor"] == 0, M.fmt(oc))
oe = B["onopen_entries"]
check("B4 onOpen 0x10611674 entered with this=0xc006c148 and return address 0x1060c2c6",
      len(oe) == 1 and oe[0]["this"] == M.DEV_OBJ and oe[0]["return_addr"] == 0x1060c2c6)
check("B5 firmware stores the active screen (session+0x50 = 0xc006c148) — writers are ROM PCs only",
      B["current_screen"] == M.DEV_OBJ and in_rom(B["current_screen_writers"]) and 0x1060c2cc in B["current_screen_writers"],
      f"writers {[hex(p) for p in B['current_screen_writers']]}")
check("B6 firmware sets the 'screen opened' flag (session+0xa9=1 at 0x1060c304)",
      B["opened_flag"] == 1 and in_rom(B["opened_flag_writers"]) and 0x1060c304 in B["opened_flag_writers"])
check("B7 no onClose during a self-returning onOpen (no screen switch)", B["onclose_calls"] == [])
check("B8 handler 0x1061152a NEVER written to RAM during the whole show (not cached)", B["handler_cached"] == [])

# --- C..G: the genuine EVENT dispatcher ------------------------------------------------------------------
def disp_ok(S, obj=M.DEV_OBJ, fn=M.DEV_HANDLER, vt=M.DEV_VT):
    hc = S["handler_calls"]
    return (S["status"] == "halt" and len(hc) == 1 and hc[0]["caller_pc"] == M.HANDLER_SITE
            and hc[0]["object"] == obj and hc[0]["vtable"] == vt and hc[0]["fn"] == fn
            and hc[0]["phase"] == 2 and hc[0]["event"] == sess + 0x54)

check("C1 idle event: dispatcher 0x1060c332 calls the Dev handler via *(obj+0x58) slot0 at 0x1060c350", disp_ok(C))
check("C2 idle event: all four firmware matchers (isUp/isDown/isRight/isLeft) executed the REAL isKey",
      {0x1060c83c, 0x1060c8a0, 0x1060c904, 0x1060c968} <= set(C["iskey_calls"]))
check("C3 idle event: no selection change, no screen switch (negative control)",
      C["selection_after"] == 2 and C["selection_writers"] == [] and C["screen_switch"] == [] and C["current_screen"] == M.DEV_OBJ)
check("D1 DOWN: firmware isDown fires on the firmware-built event object; selection 2->3 stored at 0x106115a8",
      disp_ok(D) and D["selection_before"] == 2 and D["selection_after"] == 3 and D["selection_writers"] == [0x106115a8])
check("E1 DOWN again: 3->4 (same firmware store)", disp_ok(E) and E["selection_after"] == 4 and E["selection_writers"] == [0x106115a8])
check("F1 UP: 4->3 stored at 0x1061157a", disp_ok(F) and F["selection_after"] == 3 and F["selection_writers"] == [0x1061157a])
check("G1 RIGHT: isRight fires (0x1060c904), selection untouched, screen unchanged",
      disp_ok(G) and 0x1060c904 in G["iskey_calls"] and G["selection_after"] == 3 and G["screen_switch"] == [])
check("X1 no isKey / handler / onOpen stub exists: only allocator + display-notify are stubbed",
      set(h.cpu.stubs) == {M.ALLOC, M.DISPLAY_NOTIFY})
check("X2 the dispatcher's return value and screen pointer were never written by Python",
      all(pc in ROM for pc, a, s, v in h.writes if a in (sess + 0x50, sess + 0xa9, M.DEV_OBJ + 0x58, M.DEV_OBJ + 0x54)))

# --- negative controls ----------------------------------------------------------------------------------
print("== negative controls ==")
h2 = M.Harness(); a2 = M.stage_create_session(h2); b2 = M.stage_show(h2, a2["session"], mode=0xff)
check("N1 unknown mode 0xff: firmware sets session+0x50=0, calls NO onOpen, no opened flag",
      b2["status"] == "halt" and b2["current_screen"] == 0 and b2["onopen_calls"] == [] and b2["opened_flag"] == 0)

h3 = M.Harness(); a3 = M.stage_create_session(h3); s3 = a3["session"]; M.stage_show(h3, s3, M.MODE_DEV)
rec = 0xc0500000
for i in range(0x48): h3.wr(rec + i, 1, 0)              # mis-encoded record: zeroes + wrong mask byte
idx, mask = M.key_bits(M.KEY_DOWN, h3.cpu.mem.rom)
h3.wr(rec + 0x15 + idx, 1, 0)                            # 'pressed' bit absent
h3.call(M.POST_EVENT, r4=s3, r5=rec)
sel0 = h3.rd(M.DEV_OBJ + 0x54)
st, n, _ = h3.call(M.DISPATCH, r4=s3, r5=2, r6=s3 + 0x54)
check("N2 mis-encoded key record: firmware's isDown does NOT fire (selection unchanged)",
      st == "halt" and h3.rd(M.DEV_OBJ + 0x54) == sel0)

h4 = M.Harness(rtos_model=False); a4 = M.stage_create_session(h4)
check("N3 without the RTOS syscall model execution STOPS at the first int #0x40 (boundary is explicit)",
      a4["status"] == "stop" and len(h4.cpu.int_hits) == 0)

# --- ISA gap closed in fr_emu (bandl/bandh on a memory byte) ----------------------------------------------
cpu = fr_emu.load(); code, data = 0xc0600000, 0xc0600100
cpu.mem.wr(code, 2, 0x8070); cpu.mem.wr(code + 2, 2, 0x81e1); cpu.mem.wr(code + 4, 2, 0x9720)   # bandl #7,@r0; bandh #0xe,@r1; ret
cpu.mem.wr(data, 1, 0xff); cpu.mem.wr(data + 1, 1, 0xff); cpu.r[0] = data; cpu.r[1] = data + 1; cpu.r[15] = M.STACK
st = cpu.run(code, max_insns=10)
check("I1 fr_emu bandl #7,@r0 -> 0xf7 and bandh #0xe,@r1 -> 0xef (ISA gap hit in the draw builder)",
      st == "halt" and cpu.mem.rd(data, 1) == 0xf7 and cpu.mem.rd(data + 1, 1) == 0xef)

npass = sum(1 for _, ok in results if ok); nfail = len(results) - npass
print(f"\nRESULT: {npass} passed, {nfail} failed  —  {'ALL PASS' if nfail == 0 else 'FAILURES'}")
sys.exit(1 if nfail else 0)
