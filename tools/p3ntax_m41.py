"""p3ntax_m41.py — M41 items 1-2: the consumer session's key/message path and the posters of mailboxes 40/41.
Findings (K5II_M41_REPORT.md, investigation §27): every key record goes input task 48 -> key handler -> mailbox 1 -> display server
(task 2), which runs the UI-stack key logic (0x1059650e / 0x10596d9c / 0x10597108 / 0x10598426 with the listener iteration
0x10594bc6/0x10594bd6) and sets flag 109 bit 0 for the session's worker task 64 for EVERY key; only MENU leaves a command in the
UI stack's queue (list 0xc005e65c, walk 0x1059484e), so task 64 runs its chain (0x105ac15c -> walk -> 0x10597942 -> 0x1059e23e ->
0x102d20f4 over six controllers 0xc0012d94.. -> transition 0x30012) for MENU and 251 idle instructions for DOWN.  No key table: the
mapping is the session's per-state listener objects.  Tasks 66/67 (pri 20/21, created by task 64 at 45.9 M) wait on mailboxes
40/41 that nothing posts (INFERRED: playback workers) — M35's screen-session task is a different object.
Instrumentation on top of p3ntax_m40.py.  Options: P3NTAX_PC_WINDOW=t1:t2 and P3NTAX_PC_WINDOW_TASKS=48,2,64 (per-task function
histograms inside the window; summary key m41.window).
Run: P3NTAX_PC_WINDOW=50000000:50100000 P3NTAX_PC_WINDOW_TASKS=48,2,64,61,59 P3NTAX_SWITCH_STOP_T=45000000 P3NTAX_AUTO_OFF_OFF=1 P3NTAX_PHASE_BUDGET=20000000 P3NTAX_UI_REQUEST_VALUE=0x3001e P3NTAX_KEY_SCRIPT="50000000:0x07;51000000:idle" P3NTAX_TAG=_m41a python3 p3ntax_m41.py"""
import os, json, collections, sqlite3, bisect, pathlib
import p3ntax_m21 as R
import p3ntax_m40 as M40
from p3ntax_m26 import WATCH, CALLS, EXTRA, ACTIONS, LIMIT, COUNTS
from p3ntax_m28 import _safe

TASK_RUN = 0x101f3802           # Task::run (slot 8 of every task object): r4 = the task object; body = vtable slot 12
ST = {'hist': collections.defaultdict(collections.Counter), 'taskobjs': [], 'walk': [], 'menu': [], 'tramp': []}


def setup_m41(ctx):
    M40.setup_m40(ctx)
    h, k = ctx['h'], ctx['k']
    if os.environ.get('P3NTAX_PC_WINDOW'):
        t1, t2 = [int(x, 0) for x in os.environ['P3NTAX_PC_WINDOW'].split(':')]; tids = {int(x) for x in os.environ.get('P3NTAX_PC_WINDOW_TASKS', '48,2,64').split(',')}
        cpu0 = h.cpu; orig_step = cpu0.step; hist = ST['hist']
        def step_probe(delay=False):
            c = k.current
            if c is not None and c.id in tids and t1 <= k.t <= t2: hist[c.id][cpu0.pc] += 1
            return orig_step(delay)
        cpu0.step = step_probe
    def a_run(cpu, h_, k_):
        if k_.t < 36_000_000 or len(ST['taskobjs']) > 60: return
        obj = cpu.r[4]; vt = _safe(h_, obj)
        ST['taskobjs'].append({'t': k_.t, 'task': k_.current.id if k_.current else None, 'obj': obj, 'vt': vt, 'body': _safe(h_, (vt or 0) + 12 * 4 + 4) if vt else None, 'slots': [_safe(h_, (vt or 0) + 4 + 8 * i) for i in range(16)] if vt else None})
    ACTIONS[TASK_RUN] = a_run
    def a_tramp(cpu, h_, k_):                        # the task trampoline 0x101f5944 (every firmware task starts here; r4 = the task object)
        c = k_.current
        if c is not None and c.id >= 62 and len(ST['tramp']) < 40:
            obj = cpu.r[4]; vt = _safe(h_, obj)
            ST['tramp'].append({'t': k_.t, 'task': c.id, 'obj': obj, 'vt': vt, 'slots': [_safe(h_, (vt or 0) + 4 + 8 * i) for i in range(16)] if vt else None, 'r5': cpu.r[5]})
    ACTIONS[0x101f5944] = a_tramp
    def a_walk(cpu, h_, k_):
        if len(ST['walk']) < 400: ST['walk'].append((k_.t, k_.current.id if k_.current else None, cpu.r[4], cpu.r[5], cpu.r[6], cpu.rp))
    ACTIONS[0x1059484e] = a_walk
    def a_menu(cpu, h_, k_):
        if len(ST['menu']) < 400: ST['menu'].append((k_.t, k_.current.id if k_.current else None, cpu.r[4], cpu.r[5], cpu.r[6], cpu.r[7], cpu.rp))
    ACTIONS[0x105ac15c] = a_menu


def phase_m41(ctx, budget=20_000_000):
    res = M40.phase_m40(ctx, budget)
    m = {'label': 'M41: the consumer session key/message path; tasks 66/67'}
    try:
        con = sqlite3.connect(str(pathlib.Path(__file__).resolve().parent / 'p3ntax_atlas.sqlite')); starts = sorted(a for (a,) in con.execute('SELECT addr FROM functions'))
        fnof = lambda a: starts[bisect.bisect_right(starts, a) - 1]
        out = {}
        for tid, hist in ST['hist'].items():
            byfn = collections.Counter()
            for pc, n in hist.items(): byfn[fnof(pc)] += n
            out[str(tid)] = {'insns': sum(hist.values()), 'fns': [(hex(f), n) for f, n in byfn.most_common(60)]}
        m['window'] = out
        m['taskobjs'] = [{k2: (hex(v) if isinstance(v, int) and k2 in ('obj', 'vt', 'body') else ([hex(x or 0) for x in v] if isinstance(v, list) else v)) for k2, v in d.items()} for d in ST['taskobjs']]
        m['tramp'] = [{k2: (hex(v) if isinstance(v, int) and k2 in ('obj', 'vt', 'r5') else ([hex(x or 0) for x in v] if isinstance(v, list) else v)) for k2, v in d.items()} for d in ST['tramp']]
        m['walk_calls'] = [(t, task, hex(r4), hex(r5), hex(r6), hex(rp)) for t, task, r4, r5, r6, rp in ST['walk']][:80]
        m['menu_calls'] = [(t, task, hex(r4), hex(r5), hex(r6), hex(r7), hex(rp)) for t, task, r4, r5, r6, r7, rp in ST['menu']][:80]
    except Exception as e:
        m['report_error'] = repr(e)
    res['m41'] = m
    return res


def main():
    for kk, v in (('P3NTAX_SKIP_STEP2', '1'), ('P3NTAX_MARKERS', '1'), ('P3NTAX_DEVICE_GO', '1'), ('P3NTAX_NO_KEYS', '1'), ('P3NTAX_NO_SESSION', '1'), ('P3NTAX_NO_GO', '1'), ('P3NTAX_SWITCH_PERIOD_MS', '500'), ('P3NTAX_2D_MODEL', '1'), ('P3NTAX_UNIT_COPY', '1'), ('P3NTAX_RAM_ALIAS', '1'), ('P3NTAX_CARD_DIR', 'virtual_card_clean')):
        os.environ.setdefault(kk, v)
    tag = os.environ.get('P3NTAX_TAG', '_m41')
    budget = int(os.environ.get('P3NTAX_PHASE_BUDGET', '20000000'))
    s, k, h, lcd, rec = R.run_m21(tag=tag, experiment=(lambda ctx: phase_m41(ctx, budget=budget)), pre_hook=setup_m41)
    m = s.get('m26', {}).get('m41', {})
    print(json.dumps(R._hx(m), indent=1, default=str)[:40000])


if __name__ == '__main__': main()
