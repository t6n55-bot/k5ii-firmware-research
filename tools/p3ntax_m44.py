"""p3ntax_m44.py — M44 items 1-2: the consumer session's state after its own MENU request and its handling of the manager's
hand-back — an ordered trace of the functions one task enters inside an instruction window (P3NTAX_FN_TRACE=t1:t2,
P3NTAX_FN_TRACE_TASK=64; summary key m44.fn_trace), on top of p3ntax_m43.py.
Findings (K5II_M44_REPORT.md, investigation §30): on the hand-back the session's worker RESTARTS (A0 initialiser 0x10348952 ->
loop 0x10348974 -> base screen 0x10348b62 -> playback controller 0x1050054e -> card scan -> "No image"); the MENU path is
0x10348cb0 (dispatch to the screen object A0+0x64) -> 0x10348e90 -> 0x103488ce -> exit_signal(dm, 0x30012) -> controller; on the
manager's side, after the apply, the presented step 0x102b1f40 and the mode entry 0x102b0568 are followed by the finished-check
0x102b1e4c, whose two questions to the current mode object (slots +0xb0 / +0xe8 -> 0x1022ffd6 / 0x1021c102) are answered by
constant 1 -> exit path -> hand-back.  M43's "state decisions" were pool/string helpers (0x1059e238 = *(rec)-15, 0x106ee528 =
strlen).  Owner-flag modes: 0x30012..0x3001c (table 0x1071a934..); 0x30011 -> screens 1/4/6 without the flag.
Runs: P3NTAX_FN_TRACE=53800000:54350000 P3NTAX_FN_TRACE_TASK=64 ... P3NTAX_TAG=_m44a (hand-back); 50040000:50120000 _m44b (MENU);
53372000:53383000 P3NTAX_FN_TRACE_TASK=58 _m44e (manager before the exit); all with P3NTAX_SWITCH_STOP_T=45000000
P3NTAX_AUTO_OFF_OFF=1 P3NTAX_UI_REQUEST_VALUE=0x3001e P3NTAX_KEY_SCRIPT="50000000:0x07;50050000:idle" python3 p3ntax_m44.py"""
import os, json, collections, sqlite3, bisect, pathlib
import p3ntax_m21 as R
import p3ntax_m43 as M43
from p3ntax_m26 import WATCH, CALLS, EXTRA, ACTIONS, LIMIT, COUNTS
from p3ntax_m28 import _safe

ST = {'trace': []}


def setup_m44(ctx):
    M43.setup_m43(ctx)
    h, k = ctx['h'], ctx['k']
    if os.environ.get('P3NTAX_FN_TRACE'):
        t1, t2 = [int(x, 0) for x in os.environ['P3NTAX_FN_TRACE'].split(':')]; tid = int(os.environ.get('P3NTAX_FN_TRACE_TASK', '64'))
        con = sqlite3.connect(str(pathlib.Path(__file__).resolve().parent / 'p3ntax_atlas.sqlite')); starts = set(a for (a,) in con.execute('SELECT addr FROM functions'))
        cpu0 = h.cpu; orig_step = cpu0.step; tr = ST['trace']; last = [None]
        def step_probe(delay=False):
            c = k.current
            if c is not None and c.id == tid and t1 <= k.t <= t2:
                pc = cpu0.pc
                if pc in starts and pc != last[0] and len(tr) < 3000:
                    tr.append((k.t, pc, cpu0.r[4], cpu0.r[5], cpu0.r[6], cpu0.rp)); last[0] = pc
            return orig_step(delay)
        cpu0.step = step_probe


def phase_m44(ctx, budget=20_000_000):
    res = M43.phase_m43(ctx, budget)
    m = {'label': 'M44: ordered function trace of the session worker'}
    try:
        tr = ST['trace']; m['fn_trace_total'] = len(tr)
        m['fn_trace'] = [(t, hex(pc), hex(r4), hex(r5), hex(r6), hex(rp)) for t, pc, r4, r5, r6, rp in tr][:1500]
        m['fn_trace_counts'] = collections.Counter(hex(pc) for t, pc, r4, r5, r6, rp in tr).most_common(50)
    except Exception as e:
        m['report_error'] = repr(e)
    res['m44'] = m
    return res


def main():
    for kk, v in (('P3NTAX_SKIP_STEP2', '1'), ('P3NTAX_MARKERS', '1'), ('P3NTAX_DEVICE_GO', '1'), ('P3NTAX_NO_KEYS', '1'), ('P3NTAX_NO_SESSION', '1'), ('P3NTAX_NO_GO', '1'), ('P3NTAX_SWITCH_PERIOD_MS', '500'), ('P3NTAX_2D_MODEL', '1'), ('P3NTAX_UNIT_COPY', '1'), ('P3NTAX_RAM_ALIAS', '1'), ('P3NTAX_CARD_DIR', 'virtual_card_clean')):
        os.environ.setdefault(kk, v)
    tag = os.environ.get('P3NTAX_TAG', '_m44')
    budget = int(os.environ.get('P3NTAX_PHASE_BUDGET', '20000000'))
    s, k, h, lcd, rec = R.run_m21(tag=tag, experiment=(lambda ctx: phase_m44(ctx, budget=budget)), pre_hook=setup_m44)
    m = s.get('m26', {}).get('m44', {})
    print(json.dumps(R._hx(m), indent=1, default=str)[:40000])


if __name__ == '__main__': main()
