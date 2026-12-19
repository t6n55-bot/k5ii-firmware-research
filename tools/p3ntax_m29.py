#!/usr/bin/env python3
"""p3ntax_m29.py — M29 items 1 and 3 on top of the M28 pipeline: (1) the sub-CPU exchange that fails after the display
handshake (command 0x02, 14-byte payload, error code 7 = reply byte-sum mismatch) — capture every exchange's message
(command, size, payload, the sender's return addresses), the receive buffer at the checker and the model's reply; (3) the UI
start in mode 0x30001 — the go command, task creations after the handshake, the display manager's pending-open execution and
screen factory.  Everything here is observation (watch points); the host steps stay those of p3ntax_m28 (P3NTAX_MARKERS,
P3NTAX_DEVICE_GO) plus the optional reply hook P3NTAX_REPLY02 (see _reply02).  Run (markers + device event):
  P3NTAX_SKIP_STEP2=1 P3NTAX_MARKERS=1 P3NTAX_DEVICE_GO=1 P3NTAX_TAG=_m29 python3 p3ntax_m29.py
"""
import os, json, collections, pathlib
import p3ntax_m21 as R
import p3ntax_m26 as M26
import p3ntax_m28 as M28
from p3ntax_m26 import WATCH, CALLS, EXTRA, ACTIONS, LIMIT, COUNTS
from p3ntax_m28 import _safe

X = {0x10490778: 'CPUCOM exchange entry (hal=r4, out msg=r5, in msg=r6)', 0x104911d8: 'CPUCOM reply checker entry (rx buffer this+0x60)',
     0x104911c0: 'CPUCOM error code 7 (byte-sum mismatch)', 0x104911ac: 'CPUCOM error code 6 (no completion in 50 ms)', 0x104911b6: 'CPUCOM error code 5 (unit error bit)',
     0x10491cd4: 'CPUCOM message pump: one exchange + error report'}
LOOP = {0x105e5f1c: 'transition record re-post (task 10 loop)', 0x105e5e48: 'transition request', 0x105e4f30: 'transition consumer', 0x105e5072: 'transition step'}
SND = {0x1049f762: 'CPUCOM message: command setter (obj=r4, cmd=r5) — the sender of command 0x02', 0x10483240: 'backup-memory write routine (compare with 0xc003cf20, RAM-resident flash routines, kernel lock/unlock)'}
UI = {0x101f41ce: 'go command (M26)', 0x102b01d0: 'dispmgr: pending screen open executed', 0x102b1c96: 'dispmgr screen factory (id = r5)',
      0x102b0d80: 'dispmgr request 0x01110002 handler', 0x102a9efc: 'dispmgr state->screen mapping (state = r5)'}
STATE = {'reply02': None}


def _stack_rets(cpu, h, n=24):
    """return addresses found on the stack (ROM range), plus RP — the sender's call chain"""
    out = [cpu.rp]; sp = cpu.r[15]
    for i in range(n):
        w = _safe(h, sp + 4 * i)
        if w is not None and 0x10000000 <= w < 0x10ac0000 and (w & 1) == 0: out.append(w)
    return out


def _msg(h, m):
    if not m or not (0xc0000000 <= m < 0xc1000000): return None
    size = _safe(h, m + 8); ptr = _safe(h, m + 4)
    data = [_safe(h, ptr + i, 1) for i in range(min(size or 0, 24))] if ptr and (0xc0000000 <= ptr < 0xc1000000 or 0x80000000 <= ptr < 0x81000000) and size is not None and 0 <= size < 256 else None
    return {'obj': m, 'cmd': _safe(h, m, 1), 'ptr': ptr, 'size': size, 'x10': _safe(h, m + 0x10), 'x14': _safe(h, m + 0x14), 'data': data}


def _x_entry(cpu, h, k):
    hal = cpu.r[4]
    return {'task': k.current.id if k.current else None, 'hal': hal, 'class': _safe(h, hal + 0x90), 'out': _msg(h, cpu.r[5]), 'in': _msg(h, cpu.r[6]), 'rets': _stack_rets(cpu, h)}


def _x_check(cpu, h, k):
    hal = cpu.r[4]; cls = _safe(h, hal + 0x90); n = _safe(h, 0x1077b674 + cls, 1) if cls is not None and 0 <= cls < 8 else None
    rx = [_safe(h, hal + 0x60 + i, 1) for i in range(min(n or 16, 48))]
    return {'task': k.current.id if k.current else None, 'class': cls, 'n': n, 'rx': rx, 'sum15': (sum(rx[:-1]) & 0xff) if rx else None}


def _x_err(cpu, h, k):
    hal = cpu.r[4]
    return {'task': k.current.id if k.current else None, 'class': _safe(h, hal + 0x90), 'stage': _safe(h, hal + 0x20), 'rx': [_safe(h, hal + 0x60 + i, 1) for i in range(16)]}


def _pump(cpu, h, k):
    return {'task': k.current.id if k.current else None, 'out': _msg(h, cpu.r[5]), 'rets': _stack_rets(cpu, h, 16)}


def _loop(cpu, h, k):
    rec = cpu.r[5] if cpu.r[5] and 0xc0000000 <= cpu.r[5] < 0xc1000000 else None
    return {'task': k.current.id if k.current else None, 'r4': cpu.r[4], 'r5': cpu.r[5], 'r6': cpu.r[6], 'record': [_safe(h, rec + 4 * i) for i in range(12)] if rec else None, 'rets': _stack_rets(cpu, h, 16)}


def _ui(cpu, h, k):
    return {'task': k.current.id if k.current else None, 'r4': cpu.r[4], 'r5': cpu.r[5], 'r6': cpu.r[6], 'rets': _stack_rets(cpu, h, 12)}


def register():
    M28.register()
    WATCH.update(X); WATCH.update(UI)
    EXTRA[0x10490778] = _x_entry; EXTRA[0x104911d8] = _x_check; EXTRA[0x10491cd4] = _pump
    for pc in (0x104911c0, 0x104911ac, 0x104911b6): EXTRA[pc] = _x_err
    for pc in UI: EXTRA[pc] = _ui
    WATCH.update(SND); EXTRA[0x1049f762] = _ui; EXTRA[0x10483240] = _ui; LIMIT[0x1049f762] = 300; LIMIT[0x10483240] = 40
    for pc in LOOP: WATCH[pc] = LOOP[pc]; EXTRA[pc] = _loop; LIMIT[pc] = 60
    for pc in X: LIMIT[pc] = 400
    for pc in UI: LIMIT[pc] = 80


def setup_m29(ctx):
    register(); M26.setup_m26(ctx)


def _install_reply02(sub):
    """experiment hook (RECONSTRUCTED): the reply to command 0x02 — payload bytes from P3NTAX_REPLY02, e.g. "0" or "0,1"; the
    model is created after the pre-hook, so this is installed at the start of the experiment phase"""
    if sub is None or not os.environ.get('P3NTAX_REPLY02') or STATE.get('reply02_installed'): return
    payload = [int(x, 0) & 0xff for x in os.environ['P3NTAX_REPLY02'].split(',') if x.strip()]
    orig = sub.reply_frame
    def reply_frame(frame):
        if frame and frame[0] == 0x02:
            n = sub.in_size() or len(frame); STATE['reply02'] = STATE.get('reply02') or []
            r = sub.make_frame(0x02, payload, n); STATE['reply02'].append((list(frame), r)); return r
        return orig(frame)
    sub.reply_frame = reply_frame; STATE['reply02_installed'] = True


def phase_m29(ctx, budget=30_000_000):
    k, h, say, sub = ctx['k'], ctx['h'], ctx['say'], ctx.get('sub')
    _install_reply02(sub)
    res = M28.phase_m28(ctx, budget)
    m = {'label': 'M29 items 1 and 3: observation of the failing exchange and of the UI start'}
    try:
        raw = pathlib.Path('m21_traces') / f"m29_raw{os.environ.get('P3NTAX_TAG', '_m29')}.json"
        raw.write_text(json.dumps({'calls': [c for c in CALLS if c['pc'] in X or c['pc'] in UI], 'xlog': getattr(sub, 'xlog', None), 'frames': getattr(sub, 'frames', None)[-60:] if sub is not None else None}, default=str))
        m['raw_dump'] = str(raw)
        xs = [c for c in CALLS if c['pc'] == 0x10490778]
        m['exchanges_n'] = len(xs)
        m['exchanges_cmd_hist'] = collections.Counter(((c['extra'] or {}).get('out') or {}).get('cmd') for c in xs).most_common()
        m['cmd02'] = [c for c in xs if ((c['extra'] or {}).get('out') or {}).get('cmd') == 2][:12]
        m['checker'] = [c for c in CALLS if c['pc'] == 0x104911d8][-12:]
        m['errors'] = [c for c in CALLS if c['pc'] in (0x104911c0, 0x104911ac, 0x104911b6)][:12]
        m['errors_n'] = {hex(pc): COUNTS.get(pc, 0) for pc in (0x104911c0, 0x104911ac, 0x104911b6)}
        m['pump_cmd02'] = [c for c in CALLS if c['pc'] == 0x10491cd4 and ((c['extra'] or {}).get('out') or {}).get('cmd') == 2][:6]
        m['ui_points'] = {'counts': {hex(pc): COUNTS.get(pc, 0) for pc in UI}, 'calls': [c for c in CALLS if c['pc'] in UI][:40]}
        m['model_xlog_cmd02'] = [x for x in (getattr(sub, 'xlog', None) or []) if x[1] and x[1][0] == '0x2'][:12]
        m['reply02'] = STATE.get('reply02')
        m['senders_cmd02'] = [c for c in CALLS if c['pc'] == 0x1049f762 and (c['extra'] or {}).get('r5') == 2][:10]
        m['senders_cmd70'] = [c for c in CALLS if c['pc'] == 0x1049f762 and (c['extra'] or {}).get('r5') == 0x70][:8]
        m['cmd70'] = [c for c in CALLS if c['pc'] == 0x10490778 and ((c['extra'] or {}).get('out') or {}).get('cmd') == 0x70][:6]
        m['loop'] = {'counts': {hex(pc): COUNTS.get(pc, 0) for pc in LOOP}, 'calls': [c for c in CALLS if c['pc'] in LOOP][:40]}
        m['sender_cmd_hist'] = collections.Counter((c['extra'] or {}).get('r5') for c in CALLS if c['pc'] == 0x1049f762).most_common(12)
        m['backup_write'] = [c for c in CALLS if c['pc'] == 0x10483240][:10]
        m['tasks_created_after_handshake'] = [{kk: x.get(kk) for kk in ('t', 'tid', 'entry', 'pri', 'origin')} for x in k.trace if x.get('ev') == 'create_task' and x.get('t', 0) > ((res.get('m28') or {}).get('device_go') or {}).get('t', 0)][:20]
        m['console_tail'] = ctx['uart'].console()[-800:] if ctx.get('uart') else None
        say('m29: exchanges', m['exchanges_n'], 'cmd hist', m['exchanges_cmd_hist'], 'errors', m['errors_n'])
        say('m29: cmd02', [(c['t'], c['task'], (c['extra'] or {}).get('out')) for c in m['cmd02'][:3]])
        say('m29: ui points', m['ui_points']['counts'])
    except Exception as e:
        import traceback; m['report_error'] = traceback.format_exc(); say('m29 REPORT ERROR:', repr(e))
    res['m29'] = m
    return res


def main():
    tag = os.environ.get('P3NTAX_TAG', '_m29')
    return R.run_m21(tag=tag, experiment=phase_m29, pre_hook=setup_m29)


if __name__ == '__main__':
    main()
