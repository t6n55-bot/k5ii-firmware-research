"""p3ntax_m40.py — M40 items 1-4: the display manager's "exit on the first switch report" (it does not exist), the owner flag dm+0x78,
walking the menus, the consumer session's key path and own present (A0 0x1034b290), the media slots +0x30/+0x80.
Findings (K5II_M40_REPORT.md, investigation §26): a key-opened menu stays on plane A; the closing seen in M39 was the periodic
report model re-reporting a held key (press/press) — use P3NTAX_SWITCH_STOP_T (edge-triggered reports; GPIO key edges now also
produce one report); modes entered through a controller transition get dm+0x78 = 1 (set-mode path 0x102aa1ae / 0x102aa15e) and the
exit path stores the hand-back value 0x20000 at dm+0x90 right after the present; the session's worker (task 64) ignores the
four-way pad in its base state and handles MENU through 0x105ac15c -> 0x1059484e (message walk); start values 0x20000..0x20008
all give the playback-type session (0x20004/5: Slideshow settings); A0's handler 0x1034b290 never runs.
Instrumentation on top of p3ntax_m39.py (card) / p3ntax_m38.py (events).  Options: P3NTAX_T64_WINDOW=t1:t2 (pc histogram of task
P3NTAX_T64_TASK, default 64, inside the window).
Run: P3NTAX_SWITCH_STOP_T=45000000 P3NTAX_AUTO_OFF_OFF=1 P3NTAX_PHASE_BUDGET=26000000 P3NTAX_UI_REQUEST_VALUE=0x3001e P3NTAX_KEY_SCRIPT="50000000:0x07;51000000:idle;56000000:0x13;57000000:idle" P3NTAX_T64_WINDOW=55900000:56400000 P3NTAX_TAG=_m40l python3 p3ntax_m40.py"""
import os, json, collections
import p3ntax_m21 as R
import p3ntax_m39 as M39
from p3ntax_m26 import WATCH, CALLS, EXTRA, ACTIONS, LIMIT, COUNTS
from p3ntax_m28 import _safe

DM = 0xc04581d0
EXIT_PATH = 0x102b1572          # (dm, code): tests dm+0x75, the stored key levels +0x380..+0x382, then the getter; dm+0x90 != 0 -> flag 0x424 (exit)
GETTER = 0x102b1f84             # (dm, code): five predicates, then the mode object's slot +0x108 or the table 0x1071a864
AFTER_GETTER = 0x102b15bc       # r12 <- dm+0x90 follows
PREDS = {0x102b1fa2: '0x102b2eb0', 0x102b1fb0: '0x102b2ef6', 0x102b1fbe: '0x102b2ee8', 0x102b1fcc: '0x102b2eda', 0x102b1fda: '0x102b2ecc'}   # pc after each predicate call -> predicate
A0_PRESENT = 0x1034b92a         # consumer session A0: present path (apply call at 0x1034baa2 behind state bytes)
A0_APPLY_CALL = 0x1034baa2
ST = {'exit': [], 'getter': [], 'preds': [], 'a0': [], 'a0_apply': 0, 'a0fn': [], 'x90w': [], 'pchist': collections.Counter()}


def setup_m40(ctx):
    M39.setup_m39(ctx)
    h, k = ctx['h'], ctx['k']
    def a_exit(cpu, h_, k_):
        dm = cpu.r[4]
        if len(ST['exit']) < 400: ST['exit'].append({'t': k_.t, 'task': k_.current.id if k_.current else None, 'dm': dm, 'code': cpu.r[5], 'x75': _safe(h_, dm + 0x75, 1), 'levels': [_safe(h_, dm + 0x380 + i, 1) for i in range(9)], 'x90_before': _safe(h_, dm + 0x90), 'mode': _safe(h_, dm + 0x9c), 'x374': _safe(h_, dm + 0x374), 'x40c': _safe(h_, dm + 0x40c, 1), 'x416': _safe(h_, dm + 0x416, 1), 'x60': _safe(h_, dm + 0x60), 'mode_vt': _safe(h_, _safe(h_, dm + 0x9c) or 0), 'rp': cpu.rp})
    ACTIONS[EXIT_PATH] = a_exit
    def a_getter(cpu, h_, k_):
        if len(ST['getter']) < 400: ST['getter'].append({'t': k_.t, 'code': cpu.r[5], 'rp': cpu.rp})
    ACTIONS[GETTER] = a_getter
    for pc, name in PREDS.items():
        def a_pred(cpu, h_, k_, name=name):
            if len(ST['preds']) < 2000: ST['preds'].append((k_.t, name, cpu.r[4]))
        ACTIONS[pc] = a_pred
    def a_after(cpu, h_, k_):
        if ST['exit']: ST['exit'][-1]['x90_after'] = _safe(h_, cpu.r[8] + 0x90)
    ACTIONS[AFTER_GETTER] = a_after
    def a_a0(cpu, h_, k_):
        obj = cpu.r[4]
        if len(ST['a0']) < 200: ST['a0'].append({'t': k_.t, 'task': k_.current.id if k_.current else None, 'obj': obj, 'r5': cpu.r[5], 'rp': cpu.rp, 'bytes': [(_safe(h_, obj + i, 1) or 0) for i in range(0x80)]})
    ACTIONS[A0_PRESENT] = a_a0
    def a_a0apply(cpu, h_, k_): ST['a0_apply'] += 1
    ACTIONS[A0_APPLY_CALL] = a_a0apply
    def a_a0fn(cpu, h_, k_):                          # the A0 state handler 0x1034b290 (the atlas splits its tail into 0x1034b92a / 0x1034baf2)
        if len(ST['a0fn']) < 400: ST['a0fn'].append((k_.t, k_.current.id if k_.current else None, cpu.r[4], cpu.r[5], cpu.r[6], cpu.rp))
    ACTIONS[0x1034b290] = a_a0fn
    owr = h.cpu.mem.wr                                  # M40: who writes the manager's exit value dm+0x90 (and the exit flag word +0x424 is set through 0x101f4e18)
    def wr_watch(a, sz, v):
        if a in (DM + 0x90, DM + 0x78) and len(ST['x90w']) < 400:
            kk = getattr(h, '_kernel', None); ST['x90w'].append((kk.t if kk else -1, (kk.current.id if (kk and kk.current) else None), h.cpu.pc, h.cpu.rp, v, a - DM))
        return owr(a, sz, v)
    h.cpu.mem.wr = wr_watch
    if os.environ.get('P3NTAX_T64_WINDOW'):             # M40: pc histogram of task 64 (the consumer session's worker) inside an instruction-count window "t1:t2"
        t1, t2 = [int(x, 0) for x in os.environ['P3NTAX_T64_WINDOW'].split(':')]; tid = int(os.environ.get('P3NTAX_T64_TASK', '64'))
        cpu0 = h.cpu; orig_step = cpu0.step; hist = ST['pchist']
        def step_probe(delay=False):
            kk = k
            if kk.current is not None and kk.current.id == tid and t1 <= kk.t <= t2: hist[cpu0.pc] += 1
            return orig_step(delay)
        cpu0.step = step_probe


def phase_m40(ctx, budget=20_000_000):
    res = M39.phase_m39(ctx, budget)
    m = {'label': 'M40: manager exit on the first switch report / session present'}
    try:
        m['exit_calls'] = [{k: (hex(v) if isinstance(v, int) and k in ('dm', 'mode', 'x374', 'x90_before', 'x90_after', 'rp') else v) for k, v in e.items()} for e in ST['exit']][:60]
        m['getter_calls'] = [(g['t'], hex(g['code']), hex(g['rp'])) for g in ST['getter']][:60]
        m['preds'] = [(t, n, hex(v)) for t, n, v in ST['preds']][:200]
        m['a0_present_calls'] = [{'t': a['t'], 'task': a['task'], 'obj': hex(a['obj']), 'r5': hex(a['r5']), 'rp': hex(a['rp']), 'bytes': bytes(a['bytes']).hex()} for a in ST['a0']][:40]
        m['a0_apply_calls'] = ST['a0_apply']
        if ST['pchist']:
            import sqlite3, bisect, pathlib
            con = sqlite3.connect(str(pathlib.Path(__file__).resolve().parent / 'p3ntax_atlas.sqlite')); starts = sorted(a for (a,) in con.execute('SELECT addr FROM functions'))
            fnof = lambda a: starts[bisect.bisect_right(starts, a) - 1]
            byfn = collections.Counter()
            for pc, n in ST['pchist'].items(): byfn[fnof(pc)] += n
            m['t64_window_insns'] = sum(ST['pchist'].values()); m['t64_window_fns'] = [(hex(f), n) for f, n in byfn.most_common(80)]
            m['t64_window_pcs_first'] = [hex(pc) for pc in sorted(ST['pchist'])[:5]]
        m['x90_writes'] = [(t, task, hex(pc), hex(rp), hex(v), hex(off)) for t, task, pc, rp, v, off in ST['x90w']][:80]
        m['a0_handler_calls'] = [(t, task, hex(r4), hex(r5), hex(r6), hex(rp)) for t, task, r4, r5, r6, rp in ST['a0fn']][:60]
    except Exception as e:
        m['report_error'] = repr(e)
    res['m40'] = m
    return res


def main():
    for kk, v in (('P3NTAX_SKIP_STEP2', '1'), ('P3NTAX_MARKERS', '1'), ('P3NTAX_DEVICE_GO', '1'), ('P3NTAX_NO_KEYS', '1'), ('P3NTAX_NO_SESSION', '1'), ('P3NTAX_NO_GO', '1'), ('P3NTAX_SWITCH_PERIOD_MS', '500'), ('P3NTAX_2D_MODEL', '1'), ('P3NTAX_UNIT_COPY', '1'), ('P3NTAX_RAM_ALIAS', '1'), ('P3NTAX_CARD_DIR', 'virtual_card_clean')):
        os.environ.setdefault(kk, v)
    tag = os.environ.get('P3NTAX_TAG', '_m40')
    budget = int(os.environ.get('P3NTAX_PHASE_BUDGET', '20000000'))
    s, k, h, lcd, rec = R.run_m21(tag=tag, experiment=(lambda ctx: phase_m40(ctx, budget=budget)), pre_hook=setup_m40)
    m = s.get('m26', {}).get('m40', {})
    print(json.dumps(R._hx(m), indent=1, default=str)[:40000])


if __name__ == '__main__': main()
