#!/usr/bin/env python3
"""p3ntax_menu_show.py — M14: execute the ORIGINAL Pentax K-5 II menu SHOW lifecycle.

The firmware's screen framework (recovered statically in K5II_menu_show_M14.md) is a "screen session"
object driven by a task.  Its genuine show sequence is 0x1060c212(session, mode):

    screen = open_routine[mode]()            ; mode 3 -> 0x106114f8 (Development menu)
    session+0x50 = screen
    loop: next = screen->vtbl[slot1 onOpen](screen)     ; call site 0x1060c2c2, vtbl = *(screen+0x58)
          session+0x50 = next
          if next == screen: session+0xa9 = 1; break
          screen->vtbl[slot2 onClose](screen); screen = next; ...

and its genuine event dispatcher is 0x1060c332(session, phase, event):

    next = screen->vtbl[slot0 handler](screen, phase, event)   ; call site 0x1060c350
    (same next/onClose/onOpen switch loop)

This module lets the firmware run those functions in fr_emu.  Python supplies ONLY:
  * RAM (the emulator's private RAM; the real globals 0xc006bbfc / 0xc006c148 / ... are used as-is),
  * an allocator (0x101f55ae -> bump allocate; memory only),
  * an opt-in RTOS syscall model (`int #0x40` -> returns 0) for task/flag/semaphore creation and the
    display-on wait inside onOpen — a narrow, labelled boundary; NOT used to decide anything the
    framework decides,
  * a key-state record for the event stage, encoded exactly as the firmware's own key table
    (0x104b7280 / 0x1077bf18) defines it.
Python never installs a vtable, never writes session+0x50 / +0xa9, never chooses a handler, and never
calls onOpen or the handler directly: every such step is performed by firmware instructions and is
recorded with the executing PC in the trace.

Offline only.  No camera, no flashing, no modified firmware image.
"""
import json
import struct
import fr_emu
from fr_emu import u32, sx

# --- genuine firmware addresses (STATIC, from disassembly) -----------------------------------------
MGR            = 0xc006bbfc   # screen-manager global (table-A row 11), vtable 0x1079eeb0
MGR_OPEN       = 0x1060c428   # manager open routine (guard 0xc006bc04, ctor 0x1060c6b4, registry push)
MGR_CREATE     = 0x1060c45a   # manager vtable slot1: allocate+construct the session, open all screens
SESSION_CTOR   = 0x1060beac   # session ctor chain (-> 0x1060bf6a installs vtables)
SESSION_VT     = 0x1079ecb0   # session primary vtable (installed by firmware at session+0)
SESSION_INIT   = 0x1060c00e   # session vtable slot1: creates RTOS task/flag/semaphore
SHOW           = 0x1060c212   # the SHOW sequence (session, mode)
DISPATCH       = 0x1060c332   # the EVENT dispatcher (session, phase, event)
RUN_LOOP       = 0x1060c14a   # session task body: SHOW(mode=session+8) then wait-flag / DISPATCH loop
POST_EVENT     = 0x1060c06a   # session vtable slot5: copy key-state record into session+0x54, set flag 4
EVENT_CTOR     = 0x104b724c   # key-event object ctor (installs vtable 0x107810d4) — at session+0x54
EVENT_VT       = 0x107810d4
KEYTAB_LO      = 0x1077bf18   # 0x104b7280: keycode<0x2c -> KEYTAB_LO+8k  {byte index, bit mask}
KEYTAB_HI      = 0x10781084   #             keycode>=0x2c -> KEYTAB_HI+8(k-0x2c)
ONOPEN_SITE    = 0x1060c2c2   # call:d @r12 — first onOpen call in SHOW (delay slot: addn r9,r4)
ONOPEN_SITE2   = 0x1060c2fa   # onOpen of the NEXT screen after a switch
ONCLOSE_SITE   = 0x1060c2de
HANDLER_SITE   = 0x1060c350   # call:d @r12 — the slot0 handler call in DISPATCH
DISP_ONOPEN    = 0x1060c388
DISP_ONCLOSE   = 0x1060c36c
STORE_CUR_SHOW = 0x1060c2cc   # st r4,@(0x50,session)  (delay slot of beq:d) — firmware stores next screen
OPENED_FLAG_PC = 0x1060c304   # stb 1,@(0xa9,session)

DEV_OPEN       = 0x106114f8   # Development-menu open routine (mode 3)
DEV_OBJ        = 0xc006c148
DEV_VT         = 0x1079fcf0
DEV_ONOPEN     = 0x10611674
DEV_HANDLER    = 0x1061152a
DEV_SEL        = 0x54         # selection field (ctor inits 2)
SVC_OBJ        = 0xc006c090   # service-command object (mode 1)

ALLOC          = 0x101f55ae
DISPLAY_NOTIFY = 0x104a9486   # SHOW's first pre-call: display lock + state-change notify.  It calls an
                              # observer registered at BOOT (*(state+4)); here that slot is NULL and the
                              # firmware would `call @0` (0x10621268).  Stubbed -> 0 (its return value is
                              # not consumed by SHOW).  The ONLY display-layer boundary; everything else
                              # in the lifecycle (surfaces, draw, glyph render) executes genuinely.
STACK          = 0xc0020000
HEAP           = 0xc0400000
KEY_UP, KEY_DOWN, KEY_LEFT, KEY_RIGHT = 0x11, 0x12, 0x13, 0x14
MODE_DEV       = 3


# --- emulator plumbing ------------------------------------------------------------------------------
class Harness:
    """One CPU with a call log, RAM-write log and PC-triggered register snapshots."""
    def __init__(self, rtos_model=True):
        self.cpu = fr_emu.load(); self.cpu.r[15] = STACK
        self.heap = [HEAP]
        self.cpu.stubs = {ALLOC: self._alloc, DISPLAY_NOTIFY: 0}
        if rtos_model:
            self.cpu.stub_int = 0            # OPT-IN: int #0x40 returns 0 (RTOS success); labelled
        self.calls, self.writes, self.snaps = [], [], []
        self.probe_pcs = {}
        orig = self.cpu.step; cpu = self.cpu
        def step(delay=False):
            p = cpu.pc
            if p in self.probe_pcs:
                self.snaps.append((p, self.probe_pcs[p], [cpu.r[i] for i in range(16)], cpu.rp))
            w = (cpu.mem._rb(p) << 8) | cpu.mem._rb(p + 1)
            if not delay:
                if (w & 0xfff0) in (0x9f10, 0x9710) and (w & 0x10):
                    self.calls.append((p, cpu.r[w & 0xf]))
                elif (w >> 12) == 0xd:
                    self.calls.append((p, u32(p + 2 + 2 * sx(w & 0x7ff, 11))))
            return orig(delay)
        cpu.step = step
        ow = cpu.mem.wr
        def wr(a, sz, val):
            if 0xc0000000 <= a < 0xd0000000:
                self.writes.append((cpu.pc, a, sz, val))
            return ow(a, sz, val)
        cpu.mem.wr = wr

    def _alloc(self, c):
        n = (c.r[4] + 0xf) & ~0xf
        p = self.heap[0]; self.heap[0] += max(n, 0x10)
        return p

    def rd(self, a, sz=4): return self.cpu.mem.rd(a, sz)
    def wr(self, a, sz, v): return self.cpu.mem.wr(a, sz, v)

    def call(self, entry, r4=0, r5=0, r6=0, r7=0, max_insns=6_000_000, probes=()):
        self.probe_pcs = dict(probes)
        c = self.cpu
        c.r[4], c.r[5], c.r[6], c.r[7] = u32(r4), u32(r5), u32(r6), u32(r7)
        c.r[15] = STACK
        c.icount = 0                      # fr_emu's limit is cumulative on icount; count per call
        status = c.run(entry, max_insns=max_insns)
        return status, c.icount, c.r[4]

    def writes_to(self, addr, sz=None):
        return [(pc, a, s, v) for pc, a, s, v in self.writes if a == addr and (sz is None or s == sz)]

    def called(self, target):
        return [pc for pc, t in self.calls if t == target]


def key_bits(keycode, rom):
    """Genuine firmware key table (0x104b7280): keycode -> (byte index, mask byte).
    Entry = {u32 index, u32 mask}; the event methods read the mask with `ldub @(4,entry)`, i.e. the
    TOP byte of the big-endian word, so the usable mask is mask>>24."""
    base = KEYTAB_LO + 8 * keycode if keycode < 0x2c else KEYTAB_HI + 8 * (keycode - 0x2c)
    o = base - 0x10000000
    idx, mask = struct.unpack('>II', rom[o:o + 8])
    return idx, (mask >> 24) & 0xff


def make_key_record(h, keycodes, where=0xc0500000, pressed=True):
    """A 0x48-byte key-state record in the layout POST_EVENT copies (+4,+0x15,+0x26,+0x37: 4x17 bytes).
    Encoded with the firmware's own table (0x104b7280).  Semantics read off the event methods:
      slot1 0x104b734a: bit keys test (ev[4+idx] ^ 0xff) & mask -> +4 is a LEVEL array, bit SET = key up;
                        keys with mask 0xff (0x2a/0x2b, the e-dials) return ev[4+idx] as a signed DELTA.
      slot3 0x104b73f6 tests ev[0x15+idx] & mask                -> +0x15 is the PRESSED-edge array.
    So idle = level bytes of bit keys 0xff, dial-delta bytes 0, other arrays 0;
    a press clears the key's bit in +4 and sets it in +0x15."""
    rom = h.cpu.mem.rom
    level_bytes = {key_bits(k, rom)[0] for k in range(0x36) if key_bits(k, rom)[1] != 0xff}
    for i in range(0x48): h.wr(where + i, 1, 0)
    for idx in level_bytes: h.wr(where + 4 + idx, 1, 0xff)
    for k in keycodes:
        idx, mask = key_bits(k, rom)
        if pressed:
            h.wr(where + 0x15 + idx, 1, h.rd(where + 0x15 + idx, 1) | mask)
            h.wr(where + 4 + idx, 1, h.rd(where + 4 + idx, 1) & ~mask & 0xff)
    return where


# --- stages -----------------------------------------------------------------------------------------
def stage_create_session(h):
    """Firmware allocates+constructs the screen session and opens every screen (MGR slot1)."""
    status, n, ret = h.call(MGR_CREATE, r4=MGR, probes=())
    sess = h.rd(MGR + 4)
    return {
        "status": status, "insns": n, "return": ret, "session": sess,
        "session_vtable": h.rd(sess) if sess else None,
        "session_vt_writer_pc": [pc for pc, a, s, v in h.writes if a == sess and v == SESSION_VT][:1] if sess else [],
        "display_handle": h.rd(sess + 0x9c) if sess else None,
        "event_vtable_at_sess54": h.rd(sess + 0x54) if sess else None,
        "event_vt_writer_pc": [pc for pc, a, s, v in h.writes if sess and a == sess + 0x54 and v == EVENT_VT][:1],
        "dev_open_called_from": h.called(DEV_OPEN),
        "dev_vtable": h.rd(DEV_OBJ + 0x58),
        "dev_selection": h.rd(DEV_OBJ + DEV_SEL),
        "ring_next_of_dev": h.rd(DEV_OBJ + 8), "ring_prev_of_dev": h.rd(DEV_OBJ + 0xc),
        "rtos_syscalls": len(h.cpu.int_hits),
    }


def stage_show(h, sess, mode=MODE_DEV):
    """Execute the genuine SHOW sequence 0x1060c212(session, mode)."""
    n0 = len(h.calls); w0 = len(h.writes); h.snaps.clear()
    probes = {ONOPEN_SITE: "onOpen-call", ONOPEN_SITE2: "onOpen-call-2", ONCLOSE_SITE: "onClose-call",
              DEV_ONOPEN: "onOpen-entry", STORE_CUR_SHOW: "store-cur", OPENED_FLAG_PC: "opened-flag"}
    status, n, ret = h.call(SHOW, r4=sess, r5=mode, probes=probes)
    onopen_calls = []
    for pc, tag, regs, rp in h.snaps:
        if tag in ("onOpen-call", "onOpen-call-2"):
            obj = regs[9]; vt = h.rd(obj + 0x58) if obj else 0
            onopen_calls.append({"caller_pc": pc, "object": obj, "vtable": vt, "slot": 1,
                                 "fnptr_addr": vt + 0x14 if vt else 0, "fn": regs[12],
                                 "adjustor": h.rd(vt + 0x10, 2) if vt else None})
    entries = [{"pc": pc, "this": regs[4], "return_addr": rp} for pc, tag, regs, rp in h.snaps if tag == "onOpen-entry"]
    return {
        "status": status, "insns": n, "mode": mode,
        "open_routine_called": [pc for pc, t in h.calls[n0:] if t == DEV_OPEN],
        "onopen_calls": onopen_calls, "onopen_entries": entries,
        "onclose_calls": [pc for pc, tag, _, _ in h.snaps if tag == "onClose-call"],
        "current_screen": h.rd(sess + 0x50),
        "current_screen_writers": [pc for pc, a, s, v in h.writes[w0:] if a == sess + 0x50],
        "opened_flag": h.rd(sess + 0xa9, 1),
        "opened_flag_writers": [pc for pc, a, s, v in h.writes[w0:] if a == sess + 0xa9],
        "handler_cached": [(pc, a) for pc, a, s, v in h.writes[w0:] if v == DEV_HANDLER],
        "rtos_syscalls_in_show": len(h.cpu.int_hits),
    }


def stage_event(h, sess, keycodes, phase=2, max_insns=6_000_000):
    """POST_EVENT (firmware copies the key record into the session's event object), then the genuine
    DISPATCH 0x1060c332(session, phase, &event).  Returns what the firmware did."""
    rec = make_key_record(h, keycodes)
    st_post, n_post, _ = h.call(POST_EVENT, r4=sess, r5=rec)
    sel_before = h.rd(DEV_OBJ + DEV_SEL)
    n0 = len(h.calls); w0 = len(h.writes); h.snaps.clear()
    probes = {HANDLER_SITE: "handler-call", DEV_HANDLER: "handler-entry", DISP_ONOPEN: "disp-onOpen",
              DISP_ONCLOSE: "disp-onClose"}
    status, n, ret = h.call(DISPATCH, r4=sess, r5=phase, r6=sess + 0x54, probes=probes, max_insns=max_insns)
    hc = [{"caller_pc": pc, "object": regs[8], "vtable": h.rd(regs[8] + 0x58), "fn": regs[12],
           "phase": regs[5], "event": regs[6]} for pc, tag, regs, rp in h.snaps if tag == "handler-call"]
    he = [{"pc": pc, "this": regs[4], "phase": regs[5], "event": regs[6], "return_addr": rp}
          for pc, tag, regs, rp in h.snaps if tag == "handler-entry"]
    return {
        "post_status": st_post, "post_insns": n_post, "keycodes": keycodes, "phase": phase,
        "status": status, "insns": n, "dispatch_return": ret,
        "handler_calls": hc, "handler_entries": he,
        "event_vtable": h.rd(sess + 0x54),
        "iskey_calls": [pc for pc, t in h.calls[n0:] if 0x104b734a <= t <= 0x104b7480],
        "selection_before": sel_before, "selection_after": h.rd(DEV_OBJ + DEV_SEL),
        "selection_writers": [pc for pc, a, s, v in h.writes[w0:] if a == DEV_OBJ + DEV_SEL],
        "current_screen": h.rd(sess + 0x50),
        "screen_switch": [pc for pc, tag, _, _ in h.snaps if tag in ("disp-onOpen", "disp-onClose")],
    }


def full_run(rtos_model=True):
    h = Harness(rtos_model=rtos_model)
    out = {"boundary": {
        "allocator_stub": hex(ALLOC), "display_notify_stub": hex(DISPLAY_NOTIFY),
        "rtos_syscall_model": "int #0x40 -> 0 (opt-in)" if rtos_model else "none",
        "python_wrote": "key-state record only (encoded by firmware table 0x1077bf18)"}}
    out["A_create_session"] = stage_create_session(h)
    sess = out["A_create_session"]["session"]
    out["B_show"] = stage_show(h, sess, MODE_DEV)
    out["C_event_idle"] = stage_event(h, sess, [])          # negative control: nothing pressed
    out["D_event_down"] = stage_event(h, sess, [KEY_DOWN])
    out["E_event_down_again"] = stage_event(h, sess, [KEY_DOWN])
    out["F_event_up"] = stage_event(h, sess, [KEY_UP])
    out["G_event_right"] = stage_event(h, sess, [KEY_RIGHT])  # page switch: handler returns a sibling screen
    out["H_event_idle_after_switch"] = stage_event(h, sess, [])
    return h, out


def fmt(v):
    if isinstance(v, bool): return str(v)
    if isinstance(v, int): return f"0x{v:x}" if v > 9 else str(v)
    if isinstance(v, list): return "[" + ", ".join(fmt(x) for x in v) + "]"
    if isinstance(v, tuple): return "(" + ", ".join(fmt(x) for x in v) + ")"
    if isinstance(v, dict): return "{" + ", ".join(f"{k}: {fmt(x)}" for k, x in v.items()) + "}"
    return str(v)


if __name__ == "__main__":
    h, out = full_run()
    lines = ["=== M14: ORIGINAL menu SHOW lifecycle executed in fr_emu (ROM + private RAM) ===", ""]
    for stage, r in out.items():
        lines.append(f"[{stage}]")
        for k, v in r.items():
            lines.append(f"  {k}: {fmt(v)}")
        lines.append("")
    lines.append("call log (stage order, firmware PCs -> targets), last 60:")
    for pc, t in h.calls[-60:]:
        lines.append(f"  0x{pc:08x} -> 0x{t:08x}")
    txt = "\n".join(lines)
    print(txt)
    open("menu_show_trace.txt", "w").write(txt + "\n")
    def jsonable(o):
        if isinstance(o, dict): return {str(k): jsonable(v) for k, v in o.items()}
        if isinstance(o, (list, tuple)): return [jsonable(x) for x in o]
        if isinstance(o, int) and not isinstance(o, bool): return hex(o)
        return o
    json.dump(jsonable(out), open("menu_show_state.json", "w"), indent=1)
