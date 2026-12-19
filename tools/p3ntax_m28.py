"""M28 — "the normal UI" (items 1–2 of K5II_M28_RESEARCH_BACKLOG.md), on top of the M26/M27 standard pipeline.

Item 1: the three validity markers (settings object = controller+4; inline copy at +0x14, backing copy at *(+0xc); words
        +8/+0xc/+0x10 of each compared with 0xa55a5aa5 by 0x1048d51c/0x1048d530/0x1048d544) that gate the mode choice
        0x105eb54a -> mode code 0xb -> state 0x3000a.  P3NTAX_MARKERS=1 applies a RECONSTRUCTED host step: the markers are
        written as valid before the controller's startup command ("camera already set up").
Item 2: the dispatcher <-> display manager handshake: the display manager's event-0x2000 handler (0x102b0454) re-posts the
        event every 10 ticks while its display device (manager+0x350) reports "running" (+0x404 == 1), after asking it to
        stop once (0x105331fa: device flag +0x6b0 bit 1).  Watch points record the device state and its task's wait.
Everything is watch points + the optional memory state; no firmware logic is replaced."""
import os, json, collections, pathlib
import p3ntax_m21 as R
import p3ntax_m26 as M26
from p3ntax_m26 import CTRL, WATCH, CALLS, EXTRA, ACTIONS, LIMIT, COUNTS

MARK = 0xa55a5aa5
DEV_VT = 0x1078ea3c        # display device task class (probe: task 45, body 0x10533ee0, device object vt 0x1078e9e4)
DISPMGR_VTS = (0x1071a380, 0x10719a10)
DM = {0x102b0454: 'dispmgr: event 0x2000 handler', 0x102b0482: 'dispmgr: vt+0x1f8 result', 0x102b04d8: 'dispmgr: device running test (+0x404)',
      0x102b050e: 'dispmgr: re-post 0x2000 (device still running)', 0x102b054c: 'dispmgr: re-post 0x2000 (vt+0x1f8 == 0)',
      0x102b053e: 'dispmgr: 0x2000 handler exit (device stopped)', 0x102b0580: 'dispmgr: 0x2000 completed (clear + state update)'}
DEV = {0x105331fa: 'display device: stop request from the display manager (flag +0x6b0 bit 1, once)', 0x10533166: 'display device: idle notify (flag +0x6b8 bit 2 when +0x404 == 0)',
       0x10533ee0: 'display device: start (+0x404 := 0, wait +0x6b8 bit 2, +0x404 := 1)', 0x10533188: 'display device: 0x10533188', 0x105335d4: 'display device: handler 0x105335d4',
       0x105341dc: 'display device task: self-request (flag +0x6b0 bit 21)', 0x10534130: 'display device task: wait on flag +0x6b0'}
CT = {0x105e8c58: 'controller: result-0 handler (normal start)', 0x105e8bb4: 'controller: result-1 handler', 0x105e8b02: 'controller: result-2 handler (version display)',
      0x105e8616: 'controller: mode code -> transition record', 0x105eb54a: 'settings: validity-marker test (3 words vs 0xa55a5aa5)', 0x105eb58e: 'settings: mode-0xd test',
      0x105e8cce: 'controller: result-1 predicate', 0x1048d1bc: 'settings: marker +8 setter', 0x1048d1e4: 'settings: marker +0xc setter', 0x1048d20c: 'settings: marker +0x10 setter'}
STATE = {'markers': None, 'status_objs': set(), 'device_go': None}


def _safe(h, a, sz=4):
    try: return h.rd(a, sz)
    except Exception: return None


def _dm(cpu, h, k):
    this = cpu.r[8]; vt = _safe(h, this); dev = _safe(h, this + 0x350)
    d = {'this': this, 'vt': vt, 'fn_1f8': _safe(h, (vt or 0) + 0x1fc), 'screen_0x9c': _safe(h, this + 0x9c), 'x374': _safe(h, this + 0x374), 'dev': dev}
    if dev: d.update({'dev_vt': _safe(h, dev), 'dev_404': _safe(h, dev + 0x404, 1), 'dev_405': _safe(h, dev + 0x405, 1), 'dev_472': _safe(h, dev + 0x472, 1),
                      'dev_flag_6b0': _safe(h, dev + 0x6b0), 'dev_flag_6b8': _safe(h, dev + 0x6b8), 'dev_414': _safe(h, dev + 0x414), 'dev_418': _safe(h, dev + 0x418), 'dev_41c': _safe(h, dev + 0x41c)})
    return d


def _dev(cpu, h, k):
    dev = cpu.r[4] if cpu.pc != 0x10534130 else cpu.r[9]
    return {'dev': dev, 'dev_404': _safe(h, dev + 0x404, 1), 'dev_405': _safe(h, dev + 0x405, 1), 'flag_6b0': _safe(h, dev + 0x6b0), 'flag_6b8': _safe(h, dev + 0x6b8), 'x414': _safe(h, dev + 0x414), 'x418': _safe(h, dev + 0x418), 'x41c': _safe(h, dev + 0x41c)}


def _status(cpu, h, k):
    """r4 = holder (startup object +4); the settings object is *(holder+0x14) — 0x105eb54a passes it to the getters from a delay slot."""
    hold = cpu.r[4]; s = _safe(h, hold + 0x14); b = _safe(h, s + 0xc) if s else None; STATE['status_objs'].add(s)
    return {'holder': hold, 'settings': s, 'vt': _safe(h, s) if s else None, 'backing': b, 'inline': [_safe(h, s + 0x14 + i) for i in range(0, 0x28, 4)] if s else None,
            'backing_words': [_safe(h, b + i) for i in range(0, 0x28, 4)] if b and 0xc0000000 <= b < 0xc1000000 else None}


def _info(cpu, h, k):
    info = cpu.r[6]
    return {'info': info, 'cause_0x4c': _safe(h, info + 0x4c), 'x50': _safe(h, info + 0x50), 'image': [_safe(h, info + 4 + i, 1) for i in range(17)]}


def _set_markers(cpu, h, k):
    """RECONSTRUCTED host step (P3NTAX_MARKERS=1): at the controller's startup classification (0x105e81b4; r4 = startup object,
    +4 -> holder, holder+0x14 -> settings object) write the three validity markers of the settings object — inline copy
    +0x1c/+0x20/+0x24 (= +0x14 struct, words +8/+0xc/+0x10) and backing copy *(settings+0xc)+8/+0xc/+0x10."""
    if STATE['markers'] is not None: return
    so = cpu.r[4]; hold = _safe(h, so + 4); s = _safe(h, hold + 0x14) if hold else None; b = _safe(h, s + 0xc) if s else None
    ram = lambda a: a is not None and 0xc0000000 <= a < 0xc1000000
    rec = {'t': k.t, 'task': k.current.id if k.current else None, 'startup_obj': so, 'holder': hold, 'settings': s, 'backing': b,
           'inline_before': [_safe(h, s + 0x1c + 4 * i) for i in range(3)] if ram(s) else None, 'backing_before': [_safe(h, b + 8 + 4 * i) for i in range(3)] if ram(b) else None, 'applied': False}
    if ram(s):
        for i in range(3): h.wr(s + 0x1c + 4 * i, 4, MARK)
        rec['applied'] = True
    if ram(b):
        for i in range(3): h.wr(b + 8 + 4 * i, 4, MARK)
    STATE['markers'] = rec


GO = {0x102b0d80: 'dispmgr request 0x01110002 handler (device stopped)', 0x10534358: 'device: +0x404 := 0 after the stop (loop end)',
      0x10534130: 'device event loop wait', 0x102b1e3a: 'dispmgr screen open (id = r5)', 0x102a9efc: 'dispmgr state->screen mapping (state = r5)',
      0x102b053e: 'dispmgr 0x2000 exit path', 0x102b0580: 'dispmgr 0x2000 exit (loop returns)'}


def _go_extra(cpu, h, k):
    return {'r4': cpu.r[4], 'r5': cpu.r[5], 'r6': cpu.r[6], 'dev_404': _safe(h, 0xc04522a0 + 0x404, 1), 'dev_405': _safe(h, 0xc04522a0 + 0x405, 1)}


def _device_go(cpu, h, k):
    """RECONSTRUCTED host step (P3NTAX_DEVICE_GO=1): at the display device task's first-start wait (0x105340ca, r4 = flag object
    +0x6b0, pattern 4) set that bit once.  No producer of the bit exists in the ROM by any literal pattern (M28 scans) and none
    appeared in any run: the event is modelled as a hardware/driver completion of unknown origin."""
    if STATE.get('device_go') is not None: return
    fid = _safe(h, cpu.r[4]) & 0xffff
    k.host_set_flg(fid, 0x4, origin='display device first-start event (RECONSTRUCTED: producer unknown, M28)')
    STATE['device_go'] = {'t': k.t, 'task': k.current.id if k.current else None, 'fid': fid, 'flag_obj': cpu.r[4], 'ptn': 4}


def register():
    WATCH.update(DM); WATCH.update(DEV); WATCH.update(CT); WATCH.update(GO)
    for pc in GO:
        EXTRA[pc] = _go_extra; LIMIT[pc] = 60
    if os.environ.get('P3NTAX_DEVICE_GO'): ACTIONS[0x105340ca] = _device_go
    for pc in DM: EXTRA[pc] = _dm if pc != 0x102b0482 else (lambda cpu, h, k: {'vt_1f8_result': cpu.r[4]})
    for pc in DEV: EXTRA[pc] = _dev
    EXTRA[0x105eb54a] = _status; EXTRA[0x105eb58e] = _status
    for pc in (0x105e8c58, 0x105e8bb4, 0x105e8b02): EXTRA[pc] = _info
    EXTRA[0x105e8616] = lambda cpu, h, k: {'record': cpu.r[5], 'mode_code': cpu.r[6]}
    for pc in (0x1048d1bc, 0x1048d1e4, 0x1048d20c): EXTRA[pc] = lambda cpu, h, k: {'status': cpu.r[4], 'value': cpu.r[5]}
    for pc in list(DM) + list(DEV): LIMIT[pc] = 40
    WATCH.update({0x10532cdc: 'display device: 0x10532cdc (flag +0x6b0 bit 2?)', 0x10532cf4: 'display device: 0x10532cf4'}); LIMIT[0x10532cdc] = LIMIT[0x10532cf4] = 20
    if os.environ.get('P3NTAX_MARKERS'): ACTIONS[0x105e81b4] = _set_markers


def setup_m28(ctx):
    register(); M26.setup_m26(ctx)


def _task_of(k, h, vt):
    for t in k.tasks.values():
        ex = getattr(t, 'exinf', None)
        if getattr(t, 'obj_vtable', None) == vt: return t
        if ex and (_safe(h, ex) == vt or _safe(h, ex + 0x10) == vt): return t
    return None


def phase_m28(ctx, budget=30_000_000):
    k, h, host, say = ctx['k'], ctx['h'], ctx['host'], ctx['say']
    res = M26.phase_m26(ctx, budget)
    m = {'label': 'M28 items 1-2: EXECUTED watch points; the markers host step only with P3NTAX_MARKERS=1'}
    # raw dump first, so a reporting bug can never lose a 20-minute run again
    raw = pathlib.Path('m21_traces') / f"m28_raw{os.environ.get('P3NTAX_TAG', '_m28')}.json"
    try:
        raw.parent.mkdir(exist_ok=True)
        raw.write_text(json.dumps({'markers': STATE['markers'], 'calls': CALLS[:6000], 'counts': {hex(a): n for a, n in COUNTS.items()},
                                   'set_flg_61_62': [{kk: x.get(kk) for kk in ('t', 'task', 'pc', 'fid', 'ptn', 'now')} for x in k.trace if x.get('ev') == 'set_flg' and x.get('fid') in (61, 62)][:400]}, default=str))
        m['raw_dump'] = str(raw)
    except Exception as e:
        m['raw_dump_error'] = repr(e)
    try:
        if STATE['markers'] is not None:
            host('validity markers set', 'RECONSTRUCTED (memory state: camera already set up)',
                 f"settings object {STATE['markers']['settings']:#x} (startup object+4 -> holder+0x14): inline words +0x1c/+0x20/+0x24 and backing copy {STATE['markers']['backing']:#x}+8/+0xc/+0x10 := 0xa55a5aa5 at the controller's startup command; before: {STATE['markers']['inline_before']}")
        m['markers'] = STATE['markers']
        if STATE.get('device_go') is not None:
            host('display device first-start event', 'RECONSTRUCTED (producer unknown)',
                 f"flag {STATE['device_go']['fid']} bit 2 set by the host at the device task's wait 0x105340ca (flag object {STATE['device_go']['flag_obj']:#x}); no ROM site sets it")
        m['device_go'] = STATE.get('device_go')
        m['go_points'] = {'counts': {hex(pc): COUNTS.get(pc, 0) for pc in GO}, 'first': [c for c in CALLS if c['pc'] in GO][:40]}
        m['tasks_now'] = {t.id: (t.state, t.wait, t.insns) for t in k.tasks.values() if t.id in (45, 58, 59, 60, 61, 62, 66, 73)}
        m['marker_tests'] = [c for c in CALLS if c['pc'] in (0x105eb54a, 0x105eb58e)][:12]
        m['marker_setters'] = [c for c in CALLS if c['pc'] in (0x1048d1bc, 0x1048d1e4, 0x1048d20c)][:20]
        m['device_misc'] = [c for c in CALLS if c['pc'] in (0x10532cdc, 0x10532cf4)][:10]
        m['results'] = [c for c in CALLS if c['pc'] in (0x105e8c58, 0x105e8bb4, 0x105e8b02, 0x105e8cce)][:12]
        m['mode_codes'] = [c for c in CALLS if c['pc'] == 0x105e8616][:12]
        m['transitions'] = [c for c in CALLS if c['pc'] in (0x105e5e48, 0x105e5f1c, 0x105e4f30, 0x105e5072)][:24]
        m['dispmgr'] = {'counts': {hex(pc): COUNTS.get(pc, 0) for pc in DM}, 'first': [c for c in CALLS if c['pc'] in DM][:16]}
        m['device'] = {'counts': {hex(pc): COUNTS.get(pc, 0) for pc in DEV}, 'first': [c for c in CALLS if c['pc'] in DEV][:24]}
        dt = _task_of(k, h, DEV_VT); m['device_task'] = {'id': dt.id, 'pri': dt.pri, 'state': dt.state, 'wait': dt.wait, 'insns': dt.insns, 'pc': (dt.ctx or {}).get('pc')} if dt else None
        dm = next((c['extra'] for c in CALLS if c['pc'] == 0x102b0454 and c['extra']), None)
        if dm and dm.get('dev'):
            dev = dm['dev']; f0, f8 = _safe(h, dev + 0x6b0), _safe(h, dev + 0x6b8)
            m['device_now'] = {'dev': dev, 'x404': _safe(h, dev + 0x404, 1), 'x405': _safe(h, dev + 0x405, 1), 'x414': _safe(h, dev + 0x414), 'x418': _safe(h, dev + 0x418), 'x41c': _safe(h, dev + 0x41c),
                               'flag_6b0': (f0, dict(k.flags.get(f0) or {})), 'flag_6b8': (f8, dict(k.flags.get(f8) or {})),
                               'waiters_6b0': [(t.id, t.wait) for t in k.tasks.values() if t.state == 'WAITING' and (t.wait or {}).get('fid') == f0],
                               'waiters_6b8': [(t.id, t.wait) for t in k.tasks.values() if t.state == 'WAITING' and (t.wait or {}).get('fid') == f8]}
        m['set_flg_61_62'] = [{kk: x.get(kk) for kk in ('t', 'task', 'pc', 'fid', 'ptn', 'now')} for x in k.trace if x.get('ev') == 'set_flg' and x.get('fid') in (61, 62)][:40]
        m['set_flg_61_62_n'] = sum(1 for x in k.trace if x.get('ev') == 'set_flg' and x.get('fid') in (61, 62))
        t73 = k.tasks.get(73); m['ui_task_73'] = {'state': t73.state, 'wait': t73.wait, 'insns': t73.insns} if t73 else None
        m['go_to_73'] = [(x.get('task'), x.get('fid')) for x in k.trace if x['ev'] == 'set_flg' and x.get('ptn') == 2 and x.get('fid') == 123][:5]
        m['tasks_waiting_flags'] = collections.Counter((t.wait or {}).get('fid') for t in k.tasks.values() if t.state == 'WAITING' and (t.wait or {}).get('kind') == 'twai_flg').most_common(40)
        m['console_tail'] = ctx['uart'].console()[-1500:] if ctx.get('uart') else None
        say('m28:', {kk: v for kk, v in m.items() if kk in ('markers', 'device_task', 'device_now', 'ui_task_73', 'go_to_73')})
        say('m28 mode codes:', [(c['t'], c['task'], c['extra']) for c in m['mode_codes']])
        say('m28 dispmgr counts:', m['dispmgr']['counts'], 'device counts:', m['device']['counts'])
    except Exception as e:
        import traceback; m['report_error'] = traceback.format_exc()
        say('m28 REPORT ERROR:', repr(e))
    res['m28'] = m
    return res


def main():
    tag = os.environ.get('P3NTAX_TAG', '_m28')
    return R.run_m21(tag=tag, experiment=phase_m28, pre_hook=setup_m28)


if __name__ == '__main__':
    main()
