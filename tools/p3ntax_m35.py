#!/usr/bin/env python3
"""p3ntax_m35.py — M35 item 1 on top of the M33 pipeline: the UI-session request as a host step.  In the initial-setup branch the UI
task 66 called the controller's information listener (0x105e5504, interface +4 slot 0x1c) with a class-0x40000 value, which the mapper
0x105e83a2 turns into the type-3 transition [3, 0x50000] (the UI session: tasks 62..73, screen manager, menu).  Nothing makes that
call in the normal branch (M34).  Here the host makes it once, at a kernel boundary at t >= P3NTAX_UI_REQUEST_T (default 32 200 000,
after screen 0x1b), with r4 = the controller (M26 CTRL), r5 = the information id P3NTAX_UI_REQUEST_ID (default 0x50000: the listener 0x105e5504 dispatches 0x50000 to 0x105e66fa), r6 = the value P3NTAX_UI_REQUEST_VALUE (default 0x40000, the class the mapper 0x105e83a2 turns into [3, 0x50000]) — a RECONSTRUCTED host
step; everything after it is firmware.  Then an optional scripted key (P3NTAX_KEY_SCRIPT) for menu navigation.
Run:  P3NTAX_RAM_ALIAS=1 P3NTAX_KEY_SCRIPT="34000000:0x12;34600000:idle" P3NTAX_TAG=_m35a python3 p3ntax_m35.py"""
import os, pathlib, json, collections, pathlib
import p3ntax_m21 as R
import p3ntax_m26 as M26
import p3ntax_m33 as M33
from p3ntax_m26 import WATCH, CALLS, EXTRA, ACTIONS, LIMIT, COUNTS, CTRL
from p3ntax_m28 import _safe

STATE = {'request': None}
LISTENER = 0x105e5504


def setup_m35(ctx):
    M33.setup_m33(ctx)
    for pc, what in ((0x1060c212, 'screen session SHOW (M8)'), (0x1060c332, 'screen session DISPATCH (M8)'), (0x1060c45a, 'screen manager: create session'), (0x1060c14a, 'session task body')):
        WATCH[pc] = what; LIMIT[pc] = 40
    h, k = ctx['h'], ctx['k']; t_req = int(os.environ.get('P3NTAX_UI_REQUEST_T', '32200000')); rid = int(os.environ.get('P3NTAX_UI_REQUEST_ID', '0x50000'), 0); rval = int(os.environ.get('P3NTAX_UI_REQUEST_VALUE', '0x40000'), 0)
    def action(k_, h_):
        n0 = len(k_.trace); st, insns, r4 = h_.call(LISTENER, r4=CTRL, r5=rid, r6=rval)
        STATE['request'] = {'t': k_.t, 'id': hex(rid), 'value': hex(rval), 'ctrl': hex(CTRL), 'status': st, 'insns': insns, 'r4': hex(r4), 'kernel_events': [{kk: v for kk, v in x.items() if kk in ('ev', 'bid', 'fid', 'ptn', 'tid', 'sid')} for x in k_.trace[n0:n0 + 12]]}
        ctx['say']('m35: UI-session request issued', STATE['request'])
    h.boundary_actions = (getattr(h, 'boundary_actions', None) or []) + [{'label': 'UI-session request', 'pred': (lambda kern: kern.t >= t_req), 'action': action, 'done': False}]
    if os.environ.get('P3NTAX_NO_UI_REQUEST'): h.boundary_actions = []
    STATE['displayed'] = []                                   # M36 (corrected M47): apply-bit writes = display-on / hold events, NOT page flips; see 'flips'
    def on_apply(t, v, base_a, base_y):
        rec = {'t': t, 'apply': hex(v), 'planeA_base': hex(base_a), 'layer0_Y': hex(base_y)}
        if v & 0x80000000 and h.lcd is not None and base_a:
            va = base_a + 0xc0000000
            if va not in h.lcd.planes: h.lcd.add_plane(va, name=f'plane A base {va:#x} (apply)', pitch=640, height=480) if 'name' in h.lcd.add_plane.__code__.co_varnames else h.lcd.add_plane(va)
            px = h.lcd.plane_bytes(va); import collections as _c
            rec['hist'] = _c.Counter(px).most_common(5); n = len(STATE['displayed']); tag = os.environ.get('P3NTAX_TAG', '_m35')
            try:
                h.lcd.write_indexmap_png(px, (pathlib.Path(__file__).resolve().parent / 'm21_traces') / f'm36_display{tag}_{n}.png', width=640, height=480)
                h.lcd.write_colour_png(px, (pathlib.Path(__file__).resolve().parent / 'm21_traces') / f'm36_display{tag}_{n}_black.png', over_black=True, width=640, height=480); rec['png'] = f'm36_display{tag}_{n}.png'
            except Exception as e: rec['png_error'] = repr(e)[:100]
        STATE['displayed'].append(rec)
    h.on_apply = on_apply
    STATE['flips'] = []                                       # M47: the frames actually presented = plane A base writes (page flips); 'displayed' above = display-on/hold events only
    def on_flip(t, base):
        rec = {'t': t, 'planeA_base': hex(base)}
        if h.lcd is not None and base and t >= 30_000_000 and len(STATE['flips']) < 400:
            va = base + 0xc0000000
            if va not in h.lcd.planes: h.lcd.add_plane(va, pitch=640, height=480, name=f'plane A base {va:#x} (flip)') if 'name' in h.lcd.add_plane.__code__.co_varnames else h.lcd.add_plane(va)
            px = h.lcd.plane_bytes(va); import collections as _c
            rec['hist'] = _c.Counter(px).most_common(5); n = len(STATE['flips']); tag = os.environ.get('P3NTAX_TAG', '_m35')
            try: h.lcd.write_colour_png(px, (pathlib.Path(__file__).resolve().parent / 'm21_traces') / f'm36_flip{tag}_{n}_black.png', over_black=True, width=640, height=480); rec['png'] = f'm36_flip{tag}_{n}_black.png'
            except Exception as e: rec['png_error'] = repr(e)[:100]
            STATE['flips'].append(rec)
    h.on_flip = on_flip
    if os.environ.get('P3NTAX_AUTO_OFF_OFF'):                    # RECONSTRUCTED memory state: menu setting id 0x196 (Auto Power Off) = off (table 0x1079b3cc index >= 5 -> 0 ms)
        def auto_off(cpu, h_, k_):
            if cpu.r[5] == 0x196:
                a = cpu.r[4] + 0x14 + 0x108 + 0x96; was = _safe(h_, a, 1); h_.wr(a, 1, 5)      # 0x1048e632: ids >= 0x100 -> 0x104884e4(obj+0x14, id-0x100) -> byte at (obj+0x14)+0x108+index
                if not STATE.get('auto_off'): STATE['auto_off'] = {'t': k_.t, 'addr': hex(a), 'was': was}; ctx['say']('m35: auto power-off set to off', STATE['auto_off'])
        ACTIONS[0x1048e632] = auto_off


def phase_m35(ctx, budget=30_000_000):
    res = M33.phase_m33(ctx, budget)
    k, h, lcd = ctx['k'], ctx['h'], ctx.get('lcd')
    m = {'label': 'M35 item 1: the UI-session request as a host step', 'request': STATE['request']}
    try:
        if STATE.get('auto_off'): ctx['host']('auto power-off setting = off', 'RECONSTRUCTED memory state (menu setting id 0x196 written as 5 at the byte the getter 0x1048e632 reads)', json.dumps(STATE['auto_off']))
        if STATE['request']: ctx['host']('UI-session request to the controller', 'RECONSTRUCTED host step (the call UI task 66 makes in the initial-setup branch; the caller in shooting mode is unknown)', json.dumps({kk: v for kk, v in STATE['request'].items() if kk != 'kernel_events'}))
        t_req = (STATE['request'] or {}).get('t', 0)
        tr = k.trace
        m['tasks_created_after'] = [(x['t'], x['tid'], x['pri']) for x in tr if x['ev'] == 'create_task' and x['t'] >= t_req][:20]
        m['transitions_after'] = [(c['t'], c['task'], hex(c['pc']), [hex(x) for x in ((c['extra'] or {}).get('record') or [])[:2]]) for c in CALLS if c['pc'] in (0x105e5e48, 0x105e4f30, 0x105e5072) and c['t'] >= t_req][:20]
        m['factory_after'] = [(c['t'], c['task'], hex(c['pc']), c['r5'], c['r6']) for c in CALLS if c['pc'] in (0x105e3ad2, 0x105e3ba0, 0x105e46fa) and c['t'] >= t_req][:20]
        m['go_after'] = [(c['t'], c['task'], hex(c['pc']), hex(c['r4']), hex(c['r5'])) for c in CALLS if c['pc'] in (0x101f41ce,) and c['t'] >= t_req][:20]
        m['screens_after'] = [(c['t'], c['task'], hex(c['pc']), hex(c['r5'])) for c in CALLS if c['pc'] in (0x102a9efc, 0x102b1c96, 0x102b01d0, 0x1060c428, 0x1060c212, 0x1060c332) and c['t'] >= t_req][:40]
        m['mailbox_after'] = collections.Counter((x.get('task'), x['bid']) for x in tr if x['ev'] == 'snd_mbx' and x['t'] >= t_req).most_common(16)
        m['task_states'] = {t.id: (t.state, t.insns, getattr(t, 'body', None) and hex(t.body)) for t in k.tasks.values() if t.id >= 62 or t.id in (58, 61, 59, 48)}
        if lcd is not None:
            frames = {}
            for base, p in list(lcd.planes.items()):
                px = lcd.plane_bytes(base); nz = sum(1 for b in px if b)
                if nz == 0 or p.get('writes', 0) == 0 and base not in (0xc1e1aa00, 0xc1dcfa00): continue     # M35: block A is filled by the 2D engine only (the status screen)
                hist = collections.Counter(px).most_common(5); tag = os.environ.get('P3NTAX_TAG', '_m35')
                lcd.write_indexmap_png(px, ctx['OUT'] / f'm35_frame{tag}_{base:x}.png', width=p['pitch'], height=p['height'])
                try: lcd.write_colour_png(px, ctx['OUT'] / f'm35_frame{tag}_{base:x}_black.png', over_black=True, width=p['pitch'], height=p['height'])
                except Exception: pass
                frames[hex(base)] = {'name': p.get('name'), 'writes': p.get('writes'), 'hist': hist, 'writer_pcs': [hex(pc) for pc, _ in (p.get('pcs') or collections.Counter()).most_common(5)]}
            m['frames'] = frames
        log = getattr(h, 'lcd_ctrl_log', []) or []
        m['lcd_ctrl_after'] = [(t, tid, hex(a), sz, hex(v), hex(pc)) for t, tid, a, sz, v, pc in log if t >= 30_000_000][:300]; m['lcd_ctrl_total'] = len(log); m['lcd_ctrl_last_t'] = log[-1][0] if log else None   # M36: display-controller writes with time (from 30.7 M on)
        m['displayed'] = STATE.get('displayed', [])[:40]
        m['flips'] = STATE.get('flips', [])[:400]; m['flips_n'] = len(STATE.get('flips', []))
        m['console_tail'] = ctx['uart'].console()[-600:] if ctx.get('uart') else None
    except Exception as e:
        m['report_error'] = repr(e)
    res['m35'] = m
    return res


def main():
    for kk, v in (('P3NTAX_SKIP_STEP2', '1'), ('P3NTAX_MARKERS', '1'), ('P3NTAX_DEVICE_GO', '1'), ('P3NTAX_NO_KEYS', '1'), ('P3NTAX_NO_SESSION', '1'), ('P3NTAX_NO_GO', '1'), ('P3NTAX_SWITCH_PERIOD_MS', '500'), ('P3NTAX_2D_MODEL', '1'), ('P3NTAX_UNIT_COPY', '1'), ('P3NTAX_RAM_ALIAS', '1')):
        os.environ.setdefault(kk, v)
    tag = os.environ.get('P3NTAX_TAG', '_m35')
    budget = int(os.environ.get('P3NTAX_PHASE_BUDGET', '30000000'))     # M35: instructions for the experiment phase after the activation/session runs
    s, k, h, lcd, rec = R.run_m21(tag=tag, experiment=(lambda ctx: phase_m35(ctx, budget=budget)), pre_hook=setup_m35)
    m = s.get('m26', {}).get('m35', {})
    print(json.dumps(R._hx({kk: v for kk, v in m.items() if kk not in ('console_tail',)}), indent=1, default=str)[:20000])


if __name__ == '__main__': main()
