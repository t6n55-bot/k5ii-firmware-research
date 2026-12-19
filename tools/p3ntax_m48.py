"""p3ntax_m48.py — M48: (1) camera time during draws (kernel hold while a transfer is armed; the key records vs the script),
(2) the settings store behind a dialog's OK (write-watch on the settings object, the id getter/setter calls),
(3) more item kinds (sub-pages, toggles, editors; MENU inside a dialog).  On top of p3ntax_m47 (page-flip frames).
Settings object (M28/M35): ids >= 0x100 live at (obj + 0x14) + 0x108 + (id - 0x100), obj = 0xc0405fe0 (the auto power-off byte
0xc0406192 = id 0x196).  Getter 0x1048e632(obj, id); neighbours 0x1048e686 / 0x1048e6a6 are the setter candidates (STATIC).
Run: P3NTAX_EDGE_REPORTS=1 P3NTAX_CARD_DIR=virtual_card_clean P3NTAX_NO_UI_REQUEST=1 P3NTAX_AUTO_OFF_OFF=1 P3NTAX_PHASE_BUDGET=80000000
P3NTAX_KEY_SCRIPT="39000ms:0x07;39100ms:idle;43000ms:0x11;..." P3NTAX_TAG=_m48s python3 p3ntax_m48.py"""
import os, json, collections
import p3ntax_m21 as R
import p3ntax_m47 as M47
from p3ntax_m26 import WATCH, CALLS, EXTRA, ACTIONS, LIMIT, COUNTS
from p3ntax_m28 import _safe

SETTINGS = 0xc0405fe0; SPAN = 0x800
GETTER = 0x1048e632; SETTERS = (0x1048e686, 0x1048e6a6)
ST = {'writes': [], 'gets': [], 'sets': [], 'get_ids': collections.Counter()}

def _chain(pc, fn):
    prev = ACTIONS.get(pc)
    def both(cpu, h_, k_):
        if prev is not None: prev(cpu, h_, k_)
        fn(cpu, h_, k_)
    ACTIONS[pc] = both

def setup_m48(ctx):
    M47.setup_m47(ctx)
    h, k = ctx['h'], ctx['k']
    t_from = int(os.environ.get('P3NTAX_M48_FROM', '40000000'), 0)
    owr = h.cpu.mem.wr
    wide = os.environ.get('P3NTAX_M48_WIDE')                   # 'lo:hi:t0:t1' — a wide RAM write-watch inside one time window (the master settings store hunt)
    W = [int(x, 0) for x in wide.split(':')] if wide else None; ST['wide'] = []
    def wr(a, sz, v):
        if W is not None and W[0] <= a < W[1] and W[2] <= k.t <= W[3] and len(ST['wide']) < int(os.environ.get('P3NTAX_M48_WIDE_CAP', '4000')):
            old = _safe(h, a, sz)
            if old != v: ST['wide'].append((k.t, k.current.id if k.current else None, a, sz, old, v, h.cpu.pc, h.cpu.rp))
        if SETTINGS <= a < SETTINGS + SPAN and k.t >= t_from and len(ST['writes']) < 600:
            old = _safe(h, a, sz)
            if old != v: ST['writes'].append((k.t, k.current.id if k.current else None, a, sz, old, v, h.cpu.pc, h.cpu.rp))
        return owr(a, sz, v)
    h.cpu.mem.wr = wr
    def a_get(cpu, h_, k_):
        if k_.t >= t_from:
            ST['get_ids'][cpu.r[5]] += 1
            if len(ST['gets']) < 400: ST['gets'].append((k_.t, k_.current.id if k_.current else None, cpu.r[4], cpu.r[5], cpu.rp))
    _chain(GETTER, a_get)
    def a_copy(cpu, h_, k_):
        if k_.t >= t_from and len(ST.setdefault('copies', [])) < 400: ST['copies'].append((k_.t, k_.current.id if k_.current else None, cpu.r[4], cpu.r[5], cpu.r[6], cpu.r[7], cpu.rp))
    _chain(0x1048d0d6, a_copy)
    for pc in SETTERS:
        def a_set(cpu, h_, k_, pc=pc):
            if k_.t >= t_from and len(ST['sets']) < 400: ST['sets'].append((k_.t, k_.current.id if k_.current else None, pc, cpu.r[4], cpu.r[5], cpu.r[6], cpu.rp))
        _chain(pc, a_set)

def phase_m48(ctx, budget=20_000_000):
    if callable(ctx.get('host')): ctx['host']('settings-store write-watch', 'host READ-ONLY observer on the settings object 0xc0405fe0..+0x800 and the id getter/setter entry points (no firmware state changed)')
    res = M47.phase_m47(ctx, budget)
    m = {'label': 'M48: settings store behind the dialogs; getter ids; key timing'}
    try:
        m['writes'] = [(t, task, hex(a), sz, old, v, hex(pc), hex(rp)) for t, task, a, sz, old, v, pc, rp in ST['writes']]
        m['wide'] = [(t, task, hex(a), sz, old, v, hex(pc), hex(rp)) for t, task, a, sz, old, v, pc, rp in ST.get('wide', [])]; m['wide_n'] = len(ST.get('wide', []))
        m['copies'] = [(t, task, hex(r4), hex(r5), hex(r6), hex(r7), hex(rp)) for t, task, r4, r5, r6, r7, rp in ST.get('copies', [])][:60]
        m['sets'] = [(t, task, hex(pc), hex(r4), r5, r6, hex(rp)) for t, task, pc, r4, r5, r6, rp in ST['sets']]
        m['gets_n'] = len(ST['gets']); m['get_ids'] = [(hex(i), n) for i, n in ST['get_ids'].most_common(40)]
        m['gets'] = [(t, task, hex(obj), hex(i), hex(rp)) for t, task, obj, i, rp in ST['gets']][:400]
        k = ctx['k']; m['time_holds'] = getattr(k, 'time_holds', 0)
        m['time_events'] = [(x['t'], x.get('mono'), (x.get('note') or '')[:28]) for x in k.trace if x['ev'] == 'time' and x['t'] >= 39_000_000][:200]
        m['now0'] = getattr(k, 'now0', None)
    except Exception as e:
        m['report_error'] = repr(e)
    res['m48'] = m
    return res

def main():
    for kk, v in (('P3NTAX_SKIP_STEP2', '1'), ('P3NTAX_MARKERS', '1'), ('P3NTAX_DEVICE_GO', '1'), ('P3NTAX_NO_KEYS', '1'), ('P3NTAX_NO_SESSION', '1'), ('P3NTAX_NO_GO', '1'), ('P3NTAX_SWITCH_PERIOD_MS', '500'), ('P3NTAX_2D_MODEL', '1'), ('P3NTAX_UNIT_COPY', '1'), ('P3NTAX_RAM_ALIAS', '1'), ('P3NTAX_BLIT_CAP', '20000'), ('P3NTAX_CARD_DIR', 'virtual_card_clean')):
        os.environ.setdefault(kk, v)
    tag = os.environ.get('P3NTAX_TAG', '_m48')
    budget = int(os.environ.get('P3NTAX_PHASE_BUDGET', '20000000'))
    s, k, h, lcd, rec = R.run_m21(tag=tag, experiment=(lambda ctx: phase_m48(ctx, budget=budget)), pre_hook=setup_m48)
    m = s.get('m26', {}).get('m48', {})
    print(json.dumps(R._hx({kk: v for kk, v in m.items() if kk not in ('gets', 'time_events')}), indent=1, default=str)[:40000])

if __name__ == '__main__': main()
