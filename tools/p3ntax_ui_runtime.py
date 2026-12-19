#!/usr/bin/env python3
"""p3ntax_ui_runtime.py — M15: reusable, firmware-driven UI runtime (built on p3ntax_menu_show.Harness).

Everything the UI does is done by ORIGINAL firmware code running in fr_emu: the screen manager builds the
session, SHOW (0x1060c212) opens a screen and calls its onOpen through the vtable, the dispatcher
(0x1060c332) calls the active screen's handler and performs onClose/onOpen when the handler returns a
different screen.  This module only:
  * allocates private RAM and the allocator / RTOS / display-notify boundaries documented in
    p3ntax_menu_show.py (BOUNDARIES below),
  * encodes button names into the firmware's own key-state record (table 0x1077bf18, read by the
    firmware's event methods 0x104b73f6 / 0x104b734a / 0x104b7480),
  * records what the firmware did (PCs, objects, writes) and verifies transitions from that record.

Nothing here writes the active-screen pointer, a vtable, a selection, or calls onOpen/onClose/handler
directly.  `verify_transition()` rejects any record that lacks the firmware's onClose/onOpen call sites,
has a non-ROM writer of session+0x50, or did not run to a clean halt.
"""
import json
import p3ntax_menu_show as M

ROM = range(0x10000000, 0x10b00000)
BOUNDARIES = {
    "allocator 0x101f55ae": "bump allocator (memory only)",
    "int #0x40": "RTOS syscalls return 0 (task/flag/semaphore create, display-on wait, exit query 0x101f4e82)",
    "display notify 0x104a9486": "returns 0: its boot-registered observer (*(state+4)) is NULL in private RAM",
    "key-state record": "0x48 bytes encoded with the firmware key table; this is the only input the host supplies",
    "NOT modelled": "settings service at obj+0x14 (OK key -> 0x10615fc0 calls through NULL), display surfaces "
                    "(display+0xc0/+0xc4 -> driver observer call @0 at 0x10621268), exit receiver session+0x3c "
                    "(registered by the command layer 0x105e3b6e; NULL here, so the close signal has no receiver)",
}
KEYS = {"UP": M.KEY_UP, "DOWN": M.KEY_DOWN, "LEFT": M.KEY_LEFT, "RIGHT": M.KEY_RIGHT, "OK": 6, "MENU": 7}
PAGE_NAMES = {0xc006c148: "DevMenu1", 0xc006c1b8: "page2", 0xc006c21c: "page3", 0xc006c280: "page4", 0xc006c2e4: "page5"}

# probe PCs inside the genuine dispatcher 0x1060c332 / SHOW 0x1060c212
P_HANDLER = M.HANDLER_SITE          # 0x1060c350 call:d @r12  (r8 = screen, r12 = handler)
P_HRET    = 0x1060c354              # first insn after the handler returns (r4 = returned screen)
P_ONCLOSE = M.DISP_ONCLOSE          # 0x1060c36c (r8 = closing screen, r12 = onClose)
P_ONOPEN  = M.DISP_ONOPEN           # 0x1060c388 (r8 = opening screen, r12 = onOpen)
P_ONOPEN_RET = 0x1060c38c           # after onOpen returns (r4 = its return value)
P_EXITSIG = (0x1060c3a0, 0x1060c3c6)  # calls to 0x101f37f4 (screen closed -> exit signal)


class UIRuntime:
    def __init__(self, mode=M.MODE_DEV, prepare=None):
        self.mode = mode
        self.prepare = prepare     # optional hook(h): e.g. p3ntax_lcd brings the display up before the session
        self.reset()

    # ----- lifecycle --------------------------------------------------------------------------------
    def reset(self):
        """Fresh private RAM; the firmware rebuilds everything on open()."""
        self.h = M.Harness()
        self.sess = None
        self.trace = []            # list of event dicts (firmware PCs)
        self.opened = False
        if self.prepare: self.prepare(self.h)

    def init_session(self):
        """Firmware (manager slot1 0x1060c45a) allocates/constructs the screen session + all screens."""
        r = M.stage_create_session(self.h)
        self.sess = r["session"]
        self.trace.append({"event": "create_session", **r})
        return r

    def open(self):
        """Firmware SHOW 0x1060c212(session, mode): opens the screen and calls its onOpen via vtable."""
        if self.sess is None:
            self.init_session()
        r = M.stage_show(self.h, self.sess, self.mode)
        self.opened = r["status"] == "halt" and r["opened_flag"] == 1
        self.trace.append({"event": "show", **r})
        return r

    # ----- state ----------------------------------------------------------------------------------------
    @property
    def active_screen(self): return self.h.rd(self.sess + 0x50) if self.sess else None
    @property
    def selection(self):
        s = self.active_screen
        return self.h.rd(s + 0x54) if s else None
    def page_name(self, obj=None):
        obj = self.active_screen if obj is None else obj
        return PAGE_NAMES.get(obj, hex(obj) if obj else "none")
    def screen_fields(self, obj):
        h = self.h
        return {"obj": obj, "prev(+8)": h.rd(obj + 8), "next(+0xc)": h.rd(obj + 0xc), "min(+0x4c)": h.rd(obj + 0x4c),
                "max(+0x50)": h.rd(obj + 0x50), "sel(+0x54)": h.rd(obj + 0x54), "vtable": h.rd(obj + 0x58)}
    def state(self):
        return {"session": self.sess, "active_screen": self.active_screen, "page": self.page_name(),
                "selection": self.selection, "opened_flag": self.h.rd(self.sess + 0xa9, 1) if self.sess else None,
                "dev_guard_0xc006c1b4": self.h.rd(0xc006c1b4)}

    # ----- input ------------------------------------------------------------------------------------------
    def _record(self, keycodes, held=()):
        rec = M.make_key_record(self.h, keycodes)
        rom = self.h.cpu.mem.rom
        for k in held:                       # level only (key down), no pressed edge -> firmware auto-repeat path
            idx, mask = M.key_bits(k, rom)
            self.h.wr(rec + 4 + idx, 1, self.h.rd(rec + 4 + idx, 1) & ~mask & 0xff)
        return rec

    def _dispatch(self, rec, label, phase=2, max_insns=6_000_000):
        h, sess = self.h, self.sess
        st_post, n_post, _ = h.call(M.POST_EVENT, r4=sess, r5=rec)      # firmware copies the record into its event object
        before = self.state(); src = self.active_screen
        h.snaps.clear(); w0 = len(h.writes); n0 = len(h.calls)
        probes = {P_HANDLER: "handler", P_HRET: "handler_ret", P_ONCLOSE: "onClose", P_ONOPEN: "onOpen",
                  P_ONOPEN_RET: "onOpen_ret", P_EXITSIG[0]: "exit_signal", P_EXITSIG[1]: "exit_signal"}
        status, n, ret = h.call(M.DISPATCH, r4=sess, r5=phase, r6=sess + 0x54, probes=probes, max_insns=max_insns)
        ev = {"event": label, "phase": phase, "status": status, "insns": n, "dispatch_return": ret,
              "post_status": st_post, "before": before, "src": src, "handler": None, "handler_return": None,
              "onClose": [], "onOpen": [], "onOpen_return": [], "exit_signal": [],
              "active_writers": [pc for pc, a, s, v in h.writes[w0:] if a == sess + 0x50],
              "writes_to_src": [(pc, a - src, v) for pc, a, s, v in h.writes[w0:] if src and src <= a < src + 0x6c],
              "iskey_calls": [t for pc, t in h.calls[n0:] if 0x104b734a <= t <= 0x104b7480]}
        for pc, tag, regs, rp in h.snaps:
            if tag == "handler": ev["handler"] = {"pc": pc, "object": regs[8], "fn": regs[12], "event": regs[6]}
            elif tag == "handler_ret": ev["handler_return"] = regs[4]
            elif tag == "onClose": ev["onClose"].append({"pc": pc, "object": regs[8], "fn": regs[12]})
            elif tag == "onOpen": ev["onOpen"].append({"pc": pc, "object": regs[8], "fn": regs[12]})
            elif tag == "onOpen_ret": ev["onOpen_return"].append(regs[4])
            elif tag == "exit_signal": ev["exit_signal"].append(pc)
        ev["after"] = self.state(); ev["dst"] = self.active_screen
        self.trace.append(ev)
        return ev

    def press(self, *names):
        """One key-state record with the named keys pressed (edge + level), dispatched by firmware."""
        return self._dispatch(self._record([KEYS[n] for n in names]), "press " + "+".join(names))
    def hold(self, name):
        """Level-only record (key down, no new edge): exercises the firmware's auto-repeat path."""
        return self._dispatch(self._record([], held=[KEYS[name]]), "hold " + name)
    def idle(self):
        return self._dispatch(self._record([]), "idle")
    def phase1(self):
        """The session task's exit-request path: DISPATCH(session, phase=1, 0)."""
        return self._dispatch(self._record([]), "phase1", phase=1)
    def advance(self, n_idle=1):
        return [self.idle() for _ in range(n_idle)]

    # ----- verification -----------------------------------------------------------------------------------
    @staticmethod
    def verify_transition(ev, expect_src=None, expect_dst=None):
        """True only if the FIRMWARE completed a screen switch: clean halt, handler returned a different
        screen, onClose(src) at 0x1060c36c, onOpen(dst) at 0x1060c388 which returned, and session+0x50
        written only by ROM code and equal to the handler's return."""
        why = []
        if ev["status"] != "halt": why.append(f"status {ev['status']}")
        if not ev["handler"] or ev["handler"]["pc"] != P_HANDLER: why.append("handler not called by dispatcher")
        hr = ev["handler_return"]
        if hr is None or hr == ev["src"] or hr == 0: why.append("handler did not return another screen")
        if not any(c["pc"] == P_ONCLOSE and c["object"] == ev["src"] for c in ev["onClose"]): why.append("onClose(src) not executed by framework")
        if not any(o["pc"] == P_ONOPEN and o["object"] == hr for o in ev["onOpen"]): why.append("onOpen(dst) not executed by framework")
        if not ev["onOpen_return"]: why.append("dst onOpen did not return")
        if not ev["active_writers"] or any(pc not in ROM for pc in ev["active_writers"]): why.append("active-screen pointer not written by ROM code")
        if ev["dst"] != hr: why.append("active screen != handler return")
        if expect_src is not None and ev["src"] != expect_src: why.append("unexpected src")
        if expect_dst is not None and ev["dst"] != expect_dst: why.append("unexpected dst")
        return (not why), why

    # ----- evidence -----------------------------------------------------------------------------------------
    def dump(self, trace_path, state_path, extra=None):
        def j(o):
            if isinstance(o, dict): return {str(k): j(v) for k, v in o.items()}
            if isinstance(o, (list, tuple)): return [j(x) for x in o]
            if isinstance(o, bool): return o
            if isinstance(o, int): return hex(o)
            return o
        json.dump({"boundaries": BOUNDARIES, "trace": j(self.trace), **(j(extra) if extra else {})}, open(state_path, "w"), indent=1)
        lines = ["=== M15 firmware-driven UI runtime trace (all PCs are firmware) ===", ""]
        for ev in self.trace:
            if ev["event"] in ("create_session", "show"):
                lines.append(f"[{ev['event']}] " + ", ".join(f"{k}={M.fmt(v)}" for k, v in ev.items() if k != "event"))
            else:
                b, a = ev["before"], ev["after"]
                l = (f"[{ev['event']}] {ev['status']} insns={ev['insns']} {b['page']}/sel{b['selection']} -> {a['page']}/sel{a['selection']}"
                     f" handler={M.fmt(ev['handler'])} ret={M.fmt(ev['handler_return'])}")
                if ev["onClose"]: l += f" onClose={M.fmt(ev['onClose'])}"
                if ev["onOpen"]: l += f" onOpen={M.fmt(ev['onOpen'])} onOpen_ret={M.fmt(ev['onOpen_return'])}"
                if ev["exit_signal"]: l += f" exit_signal@{M.fmt(ev['exit_signal'])}"
                l += f" +0x50 writers={M.fmt(ev['active_writers'])}"
                lines.append(l)
        open(trace_path, "w").write("\n".join(lines) + "\n")
        return lines


def full_ring_demo(rt):
    """ULTIMATE-tier evidence run: open, walk DOWN through every page of the ring back to DevMenu1,
    walk UP back through it, change selections, close with MENU, reopen.  Returns a summary."""
    summary = {"transitions": [], "pages_visited": []}
    rt.open(); summary["pages_visited"].append(rt.page_name())
    start = rt.active_screen
    # forward: DOWN to the bottom of each page, then one more DOWN crosses to the next page
    for _ in range(6):
        while rt.selection < rt.h.rd(rt.active_screen + 0x50): rt.press("DOWN")
        ev = rt.press("DOWN"); ok, why = rt.verify_transition(ev)
        summary["transitions"].append({"dir": "DOWN", "src": ev["src"], "dst": ev["dst"], "verified": ok, "why": why, "insns": ev["insns"]})
        summary["pages_visited"].append(rt.page_name())
        if rt.active_screen == start: break
    # reverse: one UP from the top of DevMenu1 wraps to page5, then UP through the ring back to DevMenu1
    for _ in range(6):
        while rt.selection > rt.h.rd(rt.active_screen + 0x4c): rt.press("UP")
        ev = rt.press("UP"); ok, why = rt.verify_transition(ev)
        summary["transitions"].append({"dir": "UP", "src": ev["src"], "dst": ev["dst"], "verified": ok, "why": why, "insns": ev["insns"]})
        summary["pages_visited"].append(rt.page_name())
        if rt.active_screen == start: break
    rt.press("DOWN"); rt.press("DOWN")            # change selection on the returned page
    summary["selection_before_close"] = rt.selection
    ev = rt.press("MENU"); summary["close"] = {"handler_return": ev["handler_return"], "onClose": ev["onClose"],
                                             "active_after": ev["dst"], "exit_signal": ev["exit_signal"]}
    r = rt.open(); summary["reopen"] = {"status": r["status"], "onopen_calls": r["onopen_calls"], "active": rt.active_screen,
                                         "selection": rt.selection}
    summary["final_state"] = rt.state()
    return summary


if __name__ == "__main__":
    import sys
    rt = UIRuntime()
    if "--ring" in sys.argv:
        s = full_ring_demo(rt)
        rt.dump("menu_transition_trace.txt", "menu_transition_state.json", extra={"ring_demo": s})
        print(json.dumps({k: (v if k != "transitions" else [{**t, "src": hex(t["src"]), "dst": hex(t["dst"])} for t in v])
                          for k, v in s.items() if k in ("transitions", "pages_visited", "selection_before_close")}, indent=1))
        print("close:", M.fmt(s["close"]), "\nreopen:", M.fmt(s["reopen"]), "\nfinal:", s["final_state"])
    else:
        rt.open(); print("opened:", rt.state())
        for _ in range(7): rt.press("DOWN")                       # 2..8, then the boundary press switches page
        fwd = rt.trace[-1]; print("forward:", rt.verify_transition(fwd), rt.state())
        rev = rt.press("UP"); print("reverse:", rt.verify_transition(rev), rt.state())   # page2 opens at its top item
        rt.press("MENU"); print("after MENU:", rt.state())
        rt.open(); print("reopened:", rt.state())
        print("\n".join(rt.dump("menu_transition_trace.txt", "menu_transition_state.json")[-6:]))
