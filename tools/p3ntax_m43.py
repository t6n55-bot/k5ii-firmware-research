"""p3ntax_m43.py — M43 items 1-2: the record the transition consumer forwards to the display manager, and the session worker's
handling of the hand-back.
Findings (K5II_M43_REPORT.md, investigation §29): task 59 builds fresh key records from the input module's current switch state
(0x104b71b2 at 0x105e61ee / 0x105e66aa, filled by 0x105e5ade, pushed at 0x105e66ca, released by 0x104b724c) while consuming any
transition; the content is irrelevant — a press released before the consumer runs still ends in a hand-back: an owner-flagged
mode is handed back on the first switch record after its present.  dm+0x75 is the manager's own latch (consumer := 1, mode entry
:= 0 at 0x102b05a0, exit path := 1 at 0x102b15ca), not a session hook.  On the hand-back the session worker rebuilds its base
screen (412 k instructions, 0x106ed860/0x106ed846 fills) after three state decisions (0x105a0b3a: *(0x1059e3f4(..)+8) == 6;
0x105a9bf8: 3 <= 0x106ee528(..) <= 8; 0x105ac26a: 0x1059e238(item) == 1).
Instrumentation on top of p3ntax_m42.py: hooks on 0x104b71b2 / 0x104b724c, a write-watch on dm+0x75, state probes at
0x105a0c3e / 0x105a9c34 / 0x105ac28c (summary key m43).
Run: P3NTAX_SWITCH_STOP_T=45000000 P3NTAX_AUTO_OFF_OFF=1 P3NTAX_PHASE_BUDGET=24000000 P3NTAX_UI_REQUEST_VALUE=0x3001e P3NTAX_KEY_SCRIPT="50000000:0x07;50050000:idle" P3NTAX_TAG=_m43e python3 p3ntax_m43.py"""
import os, json, collections
import p3ntax_m21 as R
import p3ntax_m42 as M42
from p3ntax_m26 import WATCH, CALLS, EXTRA, ACTIONS, LIMIT, COUNTS
from p3ntax_m28 import _safe

ST = {'mk': [], 'rel': [], 'w75': [], 'st': []}


def setup_m43(ctx):
    M42.setup_m42(ctx)
    h, k = ctx['h'], ctx['k']
    def a_mk(cpu, h_, k_):
        if k_.t >= 40_000_000 and len(ST['mk']) < 200: ST['mk'].append((k_.t, k_.current.id if k_.current else None, cpu.r[4], cpu.r[5], cpu.r[6], cpu.rp))
    ACTIONS[0x104b71b2] = a_mk
    def a_rel(cpu, h_, k_):
        if k_.t >= 40_000_000 and len(ST['rel']) < 200: ST['rel'].append((k_.t, k_.current.id if k_.current else None, cpu.r[4], [_safe(h_, cpu.r[4] + 4 + i, 1) for i in range(4)], cpu.rp))
    ACTIONS[0x104b724c] = a_rel
    DM = 0xc04581d0; owr = h.cpu.mem.wr                 # M43: who writes the manager's key-gate byte dm+0x75 (the exit path skips the hand-back when it is set)
    def wr75(a, sz, v):
        if a == DM + 0x75 and len(ST['w75']) < 300:
            kk = getattr(h, '_kernel', None); ST['w75'].append((kk.t if kk else -1, (kk.current.id if (kk and kk.current) else None), h.cpu.pc, h.cpu.rp, v))
        return owr(a, sz, v)
    h.cpu.mem.wr = wr75
    def a_state1(cpu, h_, k_):                        # session hand-back handler 0x105a0b3a: state word (r12 = *(obj+8)) compared with 6 at 0x105a0c3e
        if k_.t >= 40_000_000 and len(ST['st']) < 300: ST['st'].append((k_.t, k_.current.id if k_.current else None, 'A:x8==6?', cpu.r[4], cpu.r[12]))
    ACTIONS[0x105a0c3e] = a_state1
    def a_state2(cpu, h_, k_):                        # 0x105a9bf8: the value of 0x106ee528(...) compared with 8 and 3
        if k_.t >= 40_000_000 and len(ST['st']) < 300: ST['st'].append((k_.t, k_.current.id if k_.current else None, 'B:val', cpu.r[4], cpu.r[9]))
    ACTIONS[0x105a9c34] = a_state2
    def a_state3(cpu, h_, k_):                        # 0x105ac26a: result of 0x1059e238 compared with 1
        if k_.t >= 40_000_000 and len(ST['st']) < 300: ST['st'].append((k_.t, k_.current.id if k_.current else None, 'C:r12==1?', cpu.r[12], cpu.r[10]))
    ACTIONS[0x105ac28c] = a_state3


def phase_m43(ctx, budget=20_000_000):
    res = M42.phase_m42(ctx, budget)
    m = {'label': 'M43: the forwarded record and the hand-back handling'}
    try:
        m['record_make'] = [(t, task, hex(r4), hex(r5), hex(r6), hex(rp)) for t, task, r4, r5, r6, rp in ST['mk']][:60]
        m['x75_writes'] = [(t, task, hex(pc), hex(rp), v) for t, task, pc, rp, v in ST['w75']][:100]
        m['session_state_checks'] = [(t, task, what, hex(a), hex(b)) for t, task, what, a, b in ST['st']][:120]
        m['record_release'] = [(t, task, hex(r4), img, hex(rp)) for t, task, r4, img, rp in ST['rel']][:60]
    except Exception as e:
        m['report_error'] = repr(e)
    res['m43'] = m
    return res


def main():
    for kk, v in (('P3NTAX_SKIP_STEP2', '1'), ('P3NTAX_MARKERS', '1'), ('P3NTAX_DEVICE_GO', '1'), ('P3NTAX_NO_KEYS', '1'), ('P3NTAX_NO_SESSION', '1'), ('P3NTAX_NO_GO', '1'), ('P3NTAX_SWITCH_PERIOD_MS', '500'), ('P3NTAX_2D_MODEL', '1'), ('P3NTAX_UNIT_COPY', '1'), ('P3NTAX_RAM_ALIAS', '1'), ('P3NTAX_CARD_DIR', 'virtual_card_clean')):
        os.environ.setdefault(kk, v)
    tag = os.environ.get('P3NTAX_TAG', '_m43')
    budget = int(os.environ.get('P3NTAX_PHASE_BUDGET', '20000000'))
    s, k, h, lcd, rec = R.run_m21(tag=tag, experiment=(lambda ctx: phase_m43(ctx, budget=budget)), pre_hook=setup_m43)
    m = s.get('m26', {}).get('m43', {})
    print(json.dumps(R._hx(m), indent=1, default=str)[:40000])


if __name__ == '__main__': main()
