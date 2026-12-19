#!/usr/bin/env python3
"""p3ntax_m33.py — M33 items 1-2 on top of the M32 pipeline: the icon pixels.  The unit 0x40090000 model now decodes (p3ntax_icon_codec
stage 2); this module watches the UI framework's blits into the compose buffer (0x1020190a, 0x10202a30, 0x101fd1fa), the widget drawer
(0x101fbdf6) and icon_get_bitmap (0x1040512c, with its return value) to see where the icon pixels come from, and samples memory at
the pointers they carry.  Run:  P3NTAX_2D_MODEL=1 P3NTAX_UNIT_COPY=1 P3NTAX_TAG=_m33b python3 p3ntax_m33.py"""
import os, json, collections, pathlib
import p3ntax_m21 as R
import p3ntax_m26 as M26
import p3ntax_m32 as M32
from p3ntax_m26 import WATCH, CALLS, EXTRA, ACTIONS, LIMIT, COUNTS
from p3ntax_m28 import _safe
from p3ntax_m29 import _stack_rets

BLIT = {0x1020190a: 'UI: blit A into the compose buffer (43 968 px)', 0x10202a30: 'UI: blit B into the compose buffer (304 128 px)', 0x101fd1fa: 'UI: blit C (112 px)',
        0x101fbdf6: 'UI: widget drawer (M9.1)', 0x1040512c: 'graphics: icon_get_bitmap (id = r5)', 0x104054d2: 'graphics: descriptor loader (id = r5)',
        0x10201810: 'UI: caller of blit A', 0x1020297a: 'UI: caller of blit B', 0x102012f2: 'UI: caller of caller of blit A',
        0x105e5504: 'controller interface +4 slot 0x1c (UI element callback -> command mapper)', 0x105e83a2: 'controller: command -> transition record mapper (cmd = r6)',
        0x105e57be: 'key handler: element B accept (vt+0x28; elem=r9)', 0x105e57d6: 'key handler: element B push (vt+0x34)', 0x105e57ec: 'key handler: element A accept (vt+0x28; elem=r11)', 0x105e5804: 'key handler: element A push (vt+0x34)',
        0x105e57a6: 'key handler: element B getter (index=r5)', 0x105e5796: 'key handler: element A getter (index=r5)'}
STATE = {'ret_watch': {}}


def _ptrs(cpu, h):
    d = {}
    for i in range(4, 12):
        v = cpu.r[i]
        if 0xc0000000 <= v < 0xc2000000 or 0x10000000 <= v < 0x10ac0000:
            d[f'r{i}'] = {'ptr': hex(v), 'bytes': bytes(_safe(h, v + j, 1) or 0 for j in range(16)).hex()}
    return d


def _blit(cpu, h, k):
    d = {'task': k.current.id if k.current else None, 'regs': [hex(cpu.r[i]) for i in range(4, 12)], 'rets': _stack_rets(cpu, h, 8), 'mem': _ptrs(cpu, h)}
    if cpu.pc in (0x105e5796, 0x105e57a6):                     # M34: the UI-stack state when a key record is dispatched (stack object = r4)
        st = cpu.r[4]; d['b_index'] = _safe(h, cpu.r[14] - 56); d['a_index'] = cpu.r[9]
        d['slots_A'] = [(hex(p_ or 0), hex(_safe(h, p_ + 0x14) or 0) if p_ else None) for p_ in (_safe(h, st + 0x30 + 4 * i) for i in range(4))]
        d['slots_B'] = [(hex(p_ or 0), hex(_safe(h, p_ + 0x14) or 0) if p_ else None) for p_ in (_safe(h, st + 0x7c + 4 * i) for i in range(5))]
    if cpu.pc in (0x1040512c, 0x104054d2):
        rp = cpu.rp; STATE['ret_watch'][rp] = (cpu.pc, cpu.r[5], k.t)
        WATCH[rp] = f'return of {hex(cpu.pc)}'; EXTRA[rp] = _ret; LIMIT[rp] = 80
    return d


def _ret(cpu, h, k):
    src = STATE['ret_watch'].get(cpu.pc)
    return {'task': k.current.id if k.current else None, 'ret_from': hex(src[0]) if src else None, 'arg_r5': src[1] if src else None, 'r4': hex(cpu.r[4]),
            'r4_bytes': bytes(_safe(h, cpu.r[4] + j, 1) or 0 for j in range(16)).hex() if 0xc0000000 <= cpu.r[4] < 0xc2000000 else None,
            'r4_words': [hex(_safe(h, cpu.r[4] + 4 * j) or 0) for j in range(6)] if 0xc0000000 <= cpu.r[4] < 0xc2000000 else None}


def setup_m33(ctx):
    M32.setup_m32(ctx)
    for pc, what in BLIT.items():
        WATCH[pc] = what; EXTRA[pc] = _blit; LIMIT[pc] = 60


def phase_m33(ctx, budget=30_000_000):
    res = M32.phase_m32(ctx, budget)
    m = {'label': 'M33: where the icon pixels come from'}
    try:
        tag = os.environ.get('P3NTAX_TAG', '_m33')
        calls = [c for c in CALLS if c['pc'] in BLIT or c['pc'] in STATE['ret_watch']]
        (pathlib.Path('m21_traces') / f"m33_raw{tag}.json").write_text(json.dumps(calls, default=str))
        m['counts'] = {hex(pc): COUNTS.get(pc, 0) for pc in BLIT}
        m['icon_lookups'] = [c for c in calls if c['pc'] in STATE['ret_watch']][:40]
        m['icon_calls'] = [(c['t'], c['task'], hex(c['pc']), c['r5']) for c in calls if c['pc'] in (0x1040512c, 0x104054d2)][:40]
        m['blits'] = [c for c in calls if c['pc'] in (0x1020190a, 0x10202a30, 0x101fd1fa)][:40]
        imgd = ctx.get('img'); u = next((x for x in imgd.units if x.base == 0x40090000), None) if imgd is not None else None
        m['unit_decodes'] = [{k_: v for k_, v in c.items() if k_ not in ('lens', 'codes')} for c in (u.copies if u is not None else [])][:40]
    except Exception as e:
        m['report_error'] = repr(e)
    res['m33'] = m
    return res


def main():
    for kk, v in (('P3NTAX_SKIP_STEP2', '1'), ('P3NTAX_MARKERS', '1'), ('P3NTAX_DEVICE_GO', '1'), ('P3NTAX_NO_KEYS', '1'), ('P3NTAX_NO_SESSION', '1'), ('P3NTAX_NO_GO', '1'), ('P3NTAX_SWITCH_PERIOD_MS', '500'), ('P3NTAX_2D_MODEL', '1'), ('P3NTAX_UNIT_COPY', '1')):
        os.environ.setdefault(kk, v)
    tag = os.environ.get('P3NTAX_TAG', '_m33')
    s, k, h, lcd, rec = R.run_m21(tag=tag, experiment=phase_m33, pre_hook=setup_m33)
    m = s.get('m26', {}).get('m33', {})
    print(json.dumps(R._hx({kk: v for kk, v in m.items()}), indent=1, default=str)[:20000])


if __name__ == '__main__': main()
