#!/usr/bin/env python3
"""p3ntax_m30.py — M30 items 1-3 (K5II_M30_RESEARCH_BACKLOG.md) on top of the M28/M29 pipeline: the firmware's own UI start.
Item 1: who creates the controller's UI stack in the normal branch (startup result 1).  STATIC (this module's header notes):
        0x105e5bb2 (startup command) -> 0x105e81b4 classification -> jump table 0x1079aacc[result]: results 0/2/3 call
        0x105e46fa (start all stack elements now), result 1 only sets the controller byte +0x30 (0x105e6d88) — a deferral.
        The elements are created lazily by their getters 0x105e4b84 (group A, slots +0x30.., factory 0x105e3ad2: element 0 =
        0x10348e90, 1 = 0x105cd480, 2 = 0x1060c428 screen manager) and 0x105e4bb8 (group B, slots +0x7c.., factory 0x105e3ba0).
        Watch points below record every creation/getter call with the caller chain (return addresses on the stack).
Item 2: mode delivery to the late display manager — the controller's listener notify 0x1061cfb4 (registry ctrl+0xa4), the
        display manager's request method 0x102af916 (vt+0x3c) and its state->screen mapping 0x102a9efc.
Item 3: P3NTAX_NO_SESSION=1 (p3ntax_m21: no host screen-manager/session steps) and P3NTAX_NO_GO=1 (no host go signals).
Everything is observation; host steps are those of p3ntax_m28 (P3NTAX_MARKERS, P3NTAX_DEVICE_GO).  Runs:
  P3NTAX_SKIP_STEP2=1 P3NTAX_MARKERS=1 P3NTAX_DEVICE_GO=1 P3NTAX_NO_KEYS=1 P3NTAX_NO_SESSION=1 P3NTAX_TAG=_m30a python3 p3ntax_m30.py
"""
import os, json, collections, pathlib
import p3ntax_m21 as R
import p3ntax_m26 as M26
import p3ntax_m28 as M28
import p3ntax_m29 as M29
from p3ntax_m26 import WATCH, CALLS, EXTRA, ACTIONS, LIMIT, COUNTS
from p3ntax_m28 import _safe
from p3ntax_m29 import _stack_rets

STACK = {0x105e3ad2: 'UI stack: group-A element factory (stack=r4, i=r5, start=r6)', 0x105e3ba0: 'UI stack: group-B element factory (stack=r4, i=r5)',
         0x105e4b84: 'UI stack: group-A getter (creates the element if its slot is empty)', 0x105e4bb8: 'UI stack: group-B getter (creates if empty)',
         0x105e46fa: 'UI stack: start all (startup results 0/2/3)', 0x105e4804: 'UI stack: broadcast vt+0x18(arg=r5) to all elements',
         0x105e6d88: 'controller: deferred-UI-start byte +0x30 := r5', 0x105e6798: 'controller: consume deferred-UI-start byte (else state method 0x105e7736)',
         0x105e5dd2: 'controller: after-startup element-1 call (record type != 1)', 0x105e5f1c: 'controller: transition re-post / UI element 1 (0x102b1a1c)',
         0x105e1076: 'controller: command dispatcher (index byte at r6+0x859)', 0x105e5bb2: 'controller: startup command', 0x105e5934: 'controller task: startup call site'}
DISP = {0x1061cfb4: 'controller listener notify (registry=r4, state=r5)', 0x102af916: 'dispmgr request method vt+0x3c (this=r4, id=r5)', 0x102b1a1c: 'dispmgr element method 0x102b1a1c',
        0x102b144c: 'dispmgr element method 0x102b144c (elem=r4, arg=r5)', 0x101f41ce: 'controller go command (task obj=r4, r5)', 0x105e4ed0: 'controller go path',
        0x102b1204: 'dispmgr request 0x01120053 handler: state (r9) -> +0x3bc, flag +0x424 bit 17', 0x1025dace: 'screen class 0x10712cac slot 0xb4 (posts 0x01120053)', 0x1027778a: 'screen class 0x107161b4 slot 0xb4 (posts 0x01120053)'}


def _x(cpu, h, k):
    d = {'task': k.current.id if k.current else None, 'r4': cpu.r[4], 'r5': cpu.r[5], 'r6': cpu.r[6], 'rets': _stack_rets(cpu, h, 20)}
    if cpu.pc == 0x105e1076:
        d['index'] = _safe(h, cpu.r[6] + 0x859, 1); d['r6_words'] = [_safe(h, cpu.r[6] + 4 * i) for i in range(8)]; d['r5_words'] = [_safe(h, cpu.r[5] + 4 * i) for i in range(8)] if 0xc0000000 <= cpu.r[5] < 0xc1000000 else None
    if cpu.pc in (0x105e4b84, 0x105e4bb8):
        base = 0x30 if cpu.pc == 0x105e4b84 else 0x7c; d['slot_before'] = _safe(h, cpu.r[4] + base + 4 * (cpu.r[5] & 7))
    if cpu.pc == 0x105e6d88: d['byte_before'] = _safe(h, cpu.r[4] + 0x30, 1)
    if cpu.pc == 0x105e6798: d['byte'] = _safe(h, cpu.r[4] + 0x30, 1)
    if cpu.pc == 0x102b1204: d['this'] = cpu.r[8]; d['state'] = cpu.r[9]; d['state_before'] = _safe(h, cpu.r[8] + 0x3bc); d['dm_state_8'] = _safe(h, cpu.r[8] + 8)
    if cpu.pc == 0x101f41ce: d['task_obj_words'] = [_safe(h, cpu.r[4] - 8 + 4 * i) for i in range(6)]
    return d


def register():
    M29.register()
    for pc, what in list(STACK.items()) + list(DISP.items()):
        WATCH[pc] = what; EXTRA[pc] = _x; LIMIT[pc] = 200
    LIMIT[0x105e4b84] = 400; LIMIT[0x105e4bb8] = 400


def setup_m30(ctx):
    register(); M26.setup_m26(ctx)


def phase_m30(ctx, budget=30_000_000):
    k, h, say = ctx['k'], ctx['h'], ctx['say']
    res = M29.phase_m29(ctx, budget)
    m = {'label': 'M30 items 1-3: the UI stack creation path, mode delivery to the display manager, pipeline without host UI steps',
         'env': {kk: os.environ.get(kk) for kk in ('P3NTAX_MARKERS', 'P3NTAX_DEVICE_GO', 'P3NTAX_NO_KEYS', 'P3NTAX_NO_SESSION', 'P3NTAX_NO_GO', 'P3NTAX_SKIP_STEP2')}}
    try:
        tag = os.environ.get('P3NTAX_TAG', '_m30')
        raw = pathlib.Path('m21_traces') / f"m30_raw{tag}.json"
        sel = [c for c in CALLS if c['pc'] in STACK or c['pc'] in DISP]
        raw.write_text(json.dumps(sel, default=str)); m['raw_dump'] = str(raw)
        m['counts'] = {hex(pc): COUNTS.get(pc, 0) for pc in list(STACK) + list(DISP)}
        m['factory_calls'] = [c for c in sel if c['pc'] in (0x105e3ad2, 0x105e3ba0)][:40]
        m['getter_calls_creating'] = [c for c in sel if c['pc'] in (0x105e4b84, 0x105e4bb8) and (c['extra'] or {}).get('slot_before') == 0][:40]
        m['getter_callers_hist'] = collections.Counter((hex(c['pc']), hex(((c['extra'] or {}).get('rets') or [0])[0])) for c in sel if c['pc'] in (0x105e4b84, 0x105e4bb8)).most_common(30)
        m['deferred_flag'] = [c for c in sel if c['pc'] in (0x105e6d88, 0x105e6798)][:40]
        m['dispatcher'] = [c for c in sel if c['pc'] == 0x105e1076][:60]
        m['dispatcher_index_hist'] = collections.Counter((c['extra'] or {}).get('index') for c in sel if c['pc'] == 0x105e1076).most_common()
        m['start_all'] = [c for c in sel if c['pc'] in (0x105e46fa, 0x105e4804)][:20]
        m['listener_notify'] = [c for c in sel if c['pc'] == 0x1061cfb4][:40]
        m['dispmgr_request'] = [c for c in sel if c['pc'] in (0x102af916, 0x102b1a1c, 0x102b144c)][:40]
        m['go_commands'] = [c for c in sel if c['pc'] in (0x101f41ce, 0x105e4ed0)][:40]
        cls = next((c['t'] for c in CALLS if c['pc'] == 0x105e81b4), None); m['classification_t'] = cls
        m['tasks_created_after_classification'] = [x for x in k.trace if x['ev'] == 'create_task' and cls is not None and x['t'] >= cls][:40]
        m['transitions'] = [c for c in CALLS if c['pc'] in (0x105e5e48, 0x105e4f30, 0x105e5072, 0x105e5f1c)][:40]
        m['host_steps'] = [s['step'] for s in ctx['summary']['host_steps']]
        m['dispmgr_state_requests'] = [c for c in sel if c['pc'] in (0x102b1204, 0x1025dace, 0x1027778a)][:40]
        lcd = ctx.get('lcd'); OUT = ctx['OUT']; frames = {}
        if lcd is not None:                       # item 3: with no host session the standard pipeline captures no frame; capture every plane the firmware wrote
            for base, p in list(lcd.planes.items()):
                if p.get('writes'):
                    info, px = lcd.capture(base, f'm30{tag}')
                    lcd.write_raw(px, OUT / f'm30_frame{tag}_{base:x}.raw'); lcd.write_indexmap_png(px, OUT / f'm30_frame{tag}_{base:x}.png')
                    frames[hex(base)] = {'sha256': info['sha256'], 'nonzero': info['nonzero'], 'writes': info['firmware_writes'], 'writer_pcs': (info.get('writer_pcs') or [])[:10]}
        m['frames'] = frames
        m['go_wakes'] = [(w['t'], w['tid'], w['producer']) for w in k.sync_log if w['ev'] == 'wake' and (w.get('was') or {}).get('ptn') == 2 and w['tid'] in (45, 58)][:8]
        m['console_tail'] = ctx['uart'].console()[-2000:] if ctx.get('uart') else None
    except Exception as e:
        m['report_error'] = repr(e)
    res['m30'] = m
    return res


def main():
    # the M30 pipeline: no host key, session or go step; the camera-already-set-up memory state and the device event remain host steps
    for kk, v in (('P3NTAX_SKIP_STEP2', '1'), ('P3NTAX_MARKERS', '1'), ('P3NTAX_DEVICE_GO', '1'), ('P3NTAX_NO_KEYS', '1'), ('P3NTAX_NO_SESSION', '1'), ('P3NTAX_NO_GO', '1')):
        os.environ.setdefault(kk, v)
    tag = os.environ.get('P3NTAX_TAG', '_m30')
    s, k, h, lcd, rec = R.run_m21(tag=tag, experiment=phase_m30, pre_hook=setup_m30)
    m = s.get('m26', {}).get('m30', {})
    print(json.dumps(R._hx({kk: v for kk, v in m.items() if kk not in ('console_tail',)}), indent=1, default=str)[:30000])
    print("CONSOLE TAIL:", repr(m.get('console_tail', '')[-1500:]))


if __name__ == '__main__': main()
