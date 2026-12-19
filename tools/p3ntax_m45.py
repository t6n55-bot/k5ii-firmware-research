"""p3ntax_m45.py — M45/M46 probes: the event that reaches the display manager's finished-check after a present, the mode object
behind the constant "finished" answer, the display server's byte +0x7e (M47 pass: the display ON state, not a flip latch; 0x104a92d0 is a hold toggle) and the camera-time key runs.
M45 (K5II_M45_REPORT.md, §31): the event is ALARM 23 (aid 0x17; 180 000 ms for a session-owned screen = the three-minute screen
timeout, 3 000 ms for the guide display, 30 000 ms after the blank); the kernel's idle fast-forward used to jump to it at once.
M46 (K5II_M46_REPORT.md, §32): with the camera clock (Kernel.mono; 'ms' key entries; P3NTAX_EDGE_REPORTS=1; parking since the last
block) the firmware's timeline is the camera's: guide 3 s, blank 7.8 s, status 37.8 s; MENU at 39 s opens the Rec Mode menu and
holds it; DOWN/DOWN/RIGHT/OK walk it IN PLACE on plane A (no apply) — read the plane buffer, not only the applies.
Hooks: 0x102b01a2 (event word, dm+0x3ac), 0x102b1e4c (mode object), 0x102b0568 (mode entry), 0x102b1f40 (presented), 0x104a92d0
(display on/hold bytes + writers of +0x7e/+0x9c); the sub-CPU model's key log is exported (m45.sub_key_log).
Run (firmware-only navigation): P3NTAX_EDGE_REPORTS=1 P3NTAX_CARD_DIR=virtual_card_clean P3NTAX_NO_UI_REQUEST=1 P3NTAX_AUTO_OFF_OFF=1 P3NTAX_PHASE_BUDGET=60000000 P3NTAX_KEY_SCRIPT="39000ms:0x07;39100ms:idle;40000ms:0x13;40100ms:idle;41000ms:0x13;41100ms:idle;42000ms:0x14;42100ms:idle;43000ms:0x06;43100ms:idle" P3NTAX_TAG=_m46l python3 p3ntax_m45.py"""
import os, json, collections
import p3ntax_m21 as R
import p3ntax_m44 as M44
from p3ntax_m26 import WATCH, CALLS, EXTRA, ACTIONS, LIMIT, COUNTS
from p3ntax_m28 import _safe

DM = 0xc04581d0
ST = {'ev': [], 'chk': [], 'entry': [], 'pres': []}


def setup_m45(ctx):
    M44.setup_m44(ctx)
    h, k = ctx['h'], ctx['k']
    t0 = int(os.environ.get('P3NTAX_M45_FROM', '45000000'), 0)
    def a_ev(cpu, h_, k_):
        if k_.t >= t0 and len(ST['ev']) < 400: ST['ev'].append((k_.t, k_.current.id if k_.current else None, cpu.r[4], _safe(h_, DM + 0x3ac), _safe(h_, DM + 0x9c)))
    ACTIONS[0x102b01a2] = a_ev
    def a_chk(cpu, h_, k_):
        if k_.t >= t0 and len(ST['chk']) < 40:
            obj = _safe(h_, DM + 0x9c) or 0
            ST['chk'].append((k_.t, k_.current.id if k_.current else None, obj, _safe(h_, obj), bytes((_safe(h_, obj + i, 1) or 0) for i in range(0x100)).hex() if obj else ''))
    ACTIONS[0x102b1e4c] = a_chk
    def a_entry(cpu, h_, k_):
        if k_.t >= t0 and len(ST['entry']) < 60: ST['entry'].append((k_.t, k_.current.id if k_.current else None, _safe(h_, cpu.r[14] - 32), _safe(h_, DM + 0x9c), cpu.rp))
    ACTIONS[0x102b0568] = a_entry
    def a_pres(cpu, h_, k_):
        if k_.t >= t0 and len(ST['pres']) < 60:
            obj = _safe(h_, DM + 0x9c) or 0
            ST['pres'].append((k_.t, k_.current.id if k_.current else None, obj, _safe(h_, obj), cpu.rp))
    ACTIONS[0x102b1f40] = a_pres
    ST.setdefault('applyC', []); ST.setdefault('w7e', []); ST.setdefault('srv', None)
    def a_applyC(cpu, h_, k_):                        # M46: the display server's apply method 0x104a92d0(server, flag): guard bytes +0x7e / +0x9c and the plane bytes +0x68..+0x6a
        srv = cpu.r[4]
        if len(ST['applyC']) < 300: ST['applyC'].append((k_.t, k_.current.id if k_.current else None, srv, cpu.r[5], _safe(h_, srv + 0x7e, 1), _safe(h_, srv + 0x9c, 1), _safe(h_, srv + 0x68, 1), _safe(h_, srv + 0x69, 1), _safe(h_, srv + 0x6a, 1), cpu.rp))
        if ST['srv'] is None:
            ST['srv'] = srv; owr = h_.cpu.mem.wr
            def wr7e(a, sz, v):
                if a in (srv + 0x7e, srv + 0x9c) and len(ST['w7e']) < 400:
                    kk = getattr(h_, '_kernel', None); ST['w7e'].append((kk.t if kk else -1, (kk.current.id if (kk and kk.current) else None), h_.cpu.pc, h_.cpu.rp, a - srv, v))
                return owr(a, sz, v)
            h_.cpu.mem.wr = wr7e
    ACTIONS[0x104a92d0] = a_applyC


def phase_m45(ctx, budget=20_000_000):
    res = M44.phase_m44(ctx, budget)
    m = {'label': 'M45: the event before the finished-check; the mode object'}
    try:
        m['events'] = [(t, task, hex(w), x3ac, hex(mode or 0)) for t, task, w, x3ac, mode in ST['ev']][:200]
        m['event_words'] = collections.Counter(hex(w) for t, task, w, x3ac, mode in ST['ev']).most_common(20)
        m['checks'] = [(t, task, hex(obj), hex(vt or 0), b[:128]) for t, task, obj, vt, b in ST['chk']]
        m['checks_full'] = [(t, hex(obj), b) for t, task, obj, vt, b in ST['chk']][:6]
        m['mode_entries'] = [(t, task, hex(new or 0), hex(cur or 0), hex(rp)) for t, task, new, cur, rp in ST['entry']]
        m['applyC'] = [(t, task, hex(srv), r5, b7e, b9c, b68, b69, b6a, hex(rp)) for t, task, srv, r5, b7e, b9c, b68, b69, b6a, rp in ST.get('applyC', [])][:120]
        m['srv_writes'] = [(t, task, hex(pc), hex(rp), hex(off), v) for t, task, pc, rp, off, v in ST.get('w7e', [])][:200]
        m['sub_key_log'] = list(getattr(ctx.get('sub'), 'key_log', []))[:100] if ctx.get('sub') is not None else None
        m['presented'] = [(t, task, hex(obj), hex(vt or 0), hex(rp)) for t, task, obj, vt, rp in ST['pres']]
    except Exception as e:
        m['report_error'] = repr(e)
    res['m45'] = m
    return res


def main():
    for kk, v in (('P3NTAX_SKIP_STEP2', '1'), ('P3NTAX_MARKERS', '1'), ('P3NTAX_DEVICE_GO', '1'), ('P3NTAX_NO_KEYS', '1'), ('P3NTAX_NO_SESSION', '1'), ('P3NTAX_NO_GO', '1'), ('P3NTAX_SWITCH_PERIOD_MS', '500'), ('P3NTAX_2D_MODEL', '1'), ('P3NTAX_UNIT_COPY', '1'), ('P3NTAX_RAM_ALIAS', '1'), ('P3NTAX_CARD_DIR', 'virtual_card_clean')):
        os.environ.setdefault(kk, v)
    tag = os.environ.get('P3NTAX_TAG', '_m45')
    budget = int(os.environ.get('P3NTAX_PHASE_BUDGET', '20000000'))
    s, k, h, lcd, rec = R.run_m21(tag=tag, experiment=(lambda ctx: phase_m45(ctx, budget=budget)), pre_hook=setup_m45)
    m = s.get('m26', {}).get('m45', {})
    print(json.dumps(R._hx(m), indent=1, default=str)[:40000])


if __name__ == '__main__': main()
