#!/usr/bin/env python3
"""p3ntax_menu_transition_tests.py — M15: firmware-driven page transitions through p3ntax_ui_runtime.

Positive tests use ONE shared runtime (every step is original firmware; PCs are asserted to be ROM).
Negative controls: idle/non-boundary presses must not switch pages; tampered transition records (onClose
or onOpen missing, host-written active pointer, non-halt status) must be REJECTED by verify_transition;
a mis-encoded key record must not act; an OK press that runs into the unmodelled settings service must
not be reported as success.
"""
import sys
import p3ntax_menu_show as M
import p3ntax_ui_runtime as R

ROM = R.ROM
results = []
def check(name, cond, detail=""):
    results.append((name, bool(cond)))
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))

DEV, P2, P5 = 0xc006c148, 0xc006c1b8, 0xc006c2e4
rt = R.UIRuntime()

print("== 1-2 session + initial screen ==")
a = rt.init_session()
check("1 session initializes (firmware builds it; vtable writer is ROM)",
      a["status"] == "halt" and a["session_vtable"] == M.SESSION_VT and all(pc in ROM for pc in a["session_vt_writer_pc"]))
s = rt.open()
check("2 initial screen opens: SHOW halts, onOpen called at 0x1060c2c2, DevMenu1 active, sel 2",
      s["status"] == "halt" and s["onopen_calls"] and s["onopen_calls"][0]["caller_pc"] == 0x1060c2c2
      and rt.active_screen == DEV and rt.selection == 2, f"{s['insns']} insns")

print("== page ring (executed state) ==")
ring = [DEV]
while True:
    n = rt.h.rd(ring[-1] + 0xc)
    if n == DEV or n == 0 or n in ring: break
    ring.append(n)
check("ring via +0xc (next) visits 5 pages and returns to DevMenu1",
      ring == [DEV, P2, 0xc006c21c, 0xc006c280, P5] and rt.h.rd(P5 + 0xc) == DEV)
check("ring via +8 (prev) is the reverse order", [rt.h.rd(o + 8) for o in ring] == [P5, DEV, P2, 0xc006c21c, 0xc006c280])

print("== 3-4 selection ==")
e = rt.press("DOWN")
check("3 DOWN moves selection 2->3 (firmware store 0x106115a8, dispatcher call 0x1060c350)",
      e["status"] == "halt" and rt.selection == 3 and e["handler"]["pc"] == 0x1060c350
      and any(pc == 0x106115a8 and off == 0x54 for pc, off, v in e["writes_to_src"]))
e = rt.press("UP")
check("4 UP moves selection 3->2 (firmware store 0x1061157a)", rt.selection == 2 and any(pc == 0x1061157a and off == 0x54 for pc, off, v in e["writes_to_src"]))
e = rt.press("DOWN"); e = rt.press("DOWN")
check("N2 DOWN away from the boundary does not switch pages", rt.active_screen == DEV and rt.selection == 4 and e["onClose"] == [] and e["onOpen"] == [] and not rt.verify_transition(e)[0])

print("== 11 / N1 idle ==")
e = rt.idle()
check("11 firmware handles an idle event (handler called, real isKey executed, nothing changes)",
      e["status"] == "halt" and e["handler"]["pc"] == 0x1060c350 and 0x104b73f6 in e["iskey_calls"] and rt.selection == 4)
check("N1 idle event does not change the active screen", e["src"] == e["dst"] == DEV and e["onClose"] == [] and e["onOpen"] == [])

print("== key semantics (firmware event methods) ==")
rec = M.make_key_record(rt.h, []); idx, mask = M.key_bits(M.KEY_DOWN, rt.h.cpu.mem.rom); rt.h.wr(rec + 0x15 + idx, 1, mask)
e = rt._dispatch(rec, "edge-only DOWN")
check("edge-only record (pressed bit, level untouched) fires once", rt.selection == 5)
rt.press("DOWN"); rt.press("DOWN")
check("two consecutive presses fire twice (no intervening release needed)", rt.selection == 7)
rt.press("UP"); rt.press("UP"); rt.press("UP")                      # back to 4, counter restarted by presses
sel0 = rt.selection
for _ in range(4): rt.hold("DOWN")
held4 = rt.selection
rt.hold("DOWN"); rt.hold("DOWN")
check("held key (level only): no repeat for 4 dispatches after a press, then auto-repeat fires (counter obj+0x40 reaches 5)",
      held4 == sel0 and rt.selection == sel0 + 1, f"sel {sel0} -> {held4} -> {rt.selection}")

print("== 5-9 forward transition ==")
while rt.selection < 8: rt.press("DOWN")
w0 = len(rt.h.writes)
fwd = rt.press("DOWN")
ok, why = rt.verify_transition(fwd, expect_src=DEV, expect_dst=P2)
check("5 forward page transition completes (verified end to end)", ok, "; ".join(why))
check("7 destination onOpen executed by framework at 0x1060c388 and returned",
      fwd["onOpen"] == [{"pc": 0x1060c388, "object": P2, "fn": 0x10611e2c}] and fwd["onOpen_return"] == [P2])
check("8 source onClose executed by framework at 0x1060c36c", fwd["onClose"] == [{"pc": 0x1060c36c, "object": DEV, "fn": 0x106116ac}])
check("9 active-screen pointer changed through firmware (writer 0x1060c35a only)", fwd["active_writers"] and set(fwd["active_writers"]) == {0x1060c35a} and rt.active_screen == P2)
check("destination selection set by the firmware (page2+0x54 = min, writer 0x10611668)",
      rt.selection == 2 and [pc for pc, a_, s_, v in rt.h.writes[w0:] if a_ == P2 + 0x54] == [0x10611668])
check("handler return value consumed: handler returned page2 at 0x1060c354", fwd["handler_return"] == P2 and fwd["handler"]["object"] == DEV)

print("== 6, 10 reverse transition ==")
rev = rt.press("UP")
ok, why = rt.verify_transition(rev, expect_src=P2, expect_dst=DEV)
check("6 reverse page transition completes (page2 top -> DevMenu1)", ok, "; ".join(why))
check("   page2 handler 0x10611cee called, onClose 0x10611e5e, onOpen 0x10611674",
      rev["handler"]["fn"] == 0x10611cee and rev["onClose"][0]["fn"] == 0x10611e5e and rev["onOpen"][0]["fn"] == 0x10611674)
e = rt.idle()
check("10 returning to the original page works (selection = max 8 set by firmware; its handler receives the next event)",
      rt.active_screen == DEV and rt.selection == 8 and e["handler"]["object"] == DEV)

print("== multi-page: UP wrap from the top of DevMenu1 reaches page5 ==")
while rt.selection > 2: rt.press("UP")
wrap = rt.press("UP")
check("UP at the top of DevMenu1 switches to page5 (ring prev), selection = its max", rt.verify_transition(wrap, DEV, P5)[0] and rt.selection == 8)
back = rt.press("DOWN")
check("DOWN at the bottom of page5 returns to DevMenu1 (ring next)", rt.verify_transition(back, P5, DEV)[0] and rt.selection == 2)

print("== 12 MENU / close / reopen ==")
rt.press("DOWN"); sel_before = rt.selection
cl = rt.press("MENU")
check("12a MENU: handler returns NULL; framework runs onClose(DevMenu1) at 0x1060c36c",
      cl["status"] == "halt" and cl["handler_return"] == 0 and cl["onClose"] == [{"pc": 0x1060c36c, "object": DEV, "fn": 0x106116ac}])
check("12b active-screen pointer cleared by firmware (0x1060c35a), exit signal 0x101f37f4 issued at 0x1060c3a0",
      rt.active_screen == 0 and cl["active_writers"] == [0x1060c35a] and 0x1060c3a0 in cl["exit_signal"])
e = rt.idle()
check("12c after close, events reach no handler (session+0x50 == 0)", e["handler"] is None and rt.active_screen == 0)
ro = rt.open()
check("12d reopen via SHOW: onOpen called again at 0x1060c2c2, DevMenu1 active, selection preserved",
      ro["status"] == "halt" and ro["onopen_calls"][0]["caller_pc"] == 0x1060c2c2 and rt.active_screen == DEV and rt.selection == sel_before)
e = rt.press("DOWN")
check("12e navigation works after reopen", rt.selection == sel_before + 1 and e["handler"]["pc"] == 0x1060c350)

print("== negative controls on the verifier (tampered copies of the genuine forward record) ==")
import copy
t = copy.deepcopy(fwd); t["onClose"] = []
check("N3 transition fails verification if onClose is bypassed", not rt.verify_transition(t)[0])
t = copy.deepcopy(fwd); t["onOpen"] = []; t["onOpen_return"] = []
check("N4 transition fails verification if destination onOpen is bypassed", not rt.verify_transition(t)[0])
t = copy.deepcopy(fwd); t["active_writers"] = [0xdeadbeef]
check("N5 transition fails verification if the active-screen pointer is written outside ROM", not rt.verify_transition(t)[0])
t = copy.deepcopy(fwd); t["status"] = "limit"
check("N6a a record with instruction-budget exhaustion is not a completed transition", not rt.verify_transition(t)[0])
okp = rt.press("OK")
check("N6b OK press: firmware calls through the unmodelled settings service (obj+0x14 NULL) -> run-away; reported as non-halt, never as success",
      okp["status"] != "halt" and not rt.verify_transition(okp)[0], f"status={okp['status']}")
rt2 = R.UIRuntime(); rt2.open()
rec = 0xc0500000
for i in range(0x48): rt2.h.wr(rec + i, 1, 0)
rt2.h.wr(rec + 0x15 + idx, 1, 0x02 << 24 & 0xff)   # mask in the wrong byte (the M14 bug) -> no bit set
e = rt2._dispatch(rec, "mis-encoded DOWN")
check("N7 mis-encoded key record does not act as DOWN (firmware decodes the record; selection unchanged)", e["status"] == "halt" and rt2.selection == 2)
check("X no handler/onOpen/onClose/isKey stub: only allocator + display-notify stubbed", set(rt.h.cpu.stubs) == {M.ALLOC, M.DISPLAY_NOTIFY})
check("X all active-screen writes in the whole run are ROM PCs",
      all(pc in ROM for pc, a_, s_, v in rt.h.writes if a_ == rt.sess + 0x50))

npass = sum(1 for _, ok in results if ok); nfail = len(results) - npass
print(f"\nRESULT: {npass} passed, {nfail} failed  —  {'ALL PASS' if nfail == 0 else 'FAILURES'}")
sys.exit(1 if nfail else 0)
