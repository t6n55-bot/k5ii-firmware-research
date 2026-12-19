#!/usr/bin/env python3
"""p3ntax_m31.py — M31 items 1-2 (K5II_M31_RESEARCH_BACKLOG.md) on top of the M30 pipeline (no host UI step): (1) the display
manager's event-0x8000 re-post loop (0x102b041c in handler 0x102afd5c: set_flg(+0x424, 0x8000) + dly_tsk(10) while a stage
condition holds — stage word +0x388, setting +0x374, byte +0x79, current screen +0x9c, byte +0x416, device +0x350); (2) screen
0x12's draw path — a per-pc instruction histogram of the display manager task after its go, LCD plane writes, display units.
Observation only.  Run:  P3NTAX_TAG=_m31a python3 p3ntax_m31.py   (M30 pipeline defaults)"""
import os, json, collections, pathlib, bisect
import p3ntax_m21 as R
import p3ntax_m26 as M26
import p3ntax_m30 as M30
from p3ntax_m26 import WATCH, CALLS, EXTRA, ACTIONS, LIMIT, COUNTS
from p3ntax_m28 import _safe
from p3ntax_m29 import _stack_rets

DM = {0x102afd5c: 'dispmgr handler 0x102afd5c entry (events: see r5)', 0x102b041c: 'dispmgr re-post 0x8000 (+ dly_tsk 10)', 0x102b0366: 'dispmgr re-post reason A (+0x388 < 2, setting +0x374 == 1)',
      0x102b038c: 'dispmgr re-post reason B (+0x388 < 3, byte +0x79)', 0x102b0408: 'dispmgr -> device 0x10533296(dev, 1, 0)', 0x102b1204: 'dispmgr request 0x01120053 handler',
      0x102b0d80: 'dispmgr request 0x01110002 handler', 0x102a9efc: 'dispmgr state->screen mapping', 0x102b1c96: 'dispmgr screen factory (id=r5)', 0x102b01d0: 'dispmgr pending open executed',
      0x102b1e3a: 'dispmgr screen open (id=r5)', 0x102acd6a: 'dispmgr stage +0x388 := 0 (site A, fn 0x102acbe4)', 0x102ad95c: 'dispmgr stage := 0 (site B, fn 0x102ad8ea, after request 0x01110003)',
      0x105e662c: 'controller: push switch image to the display manager (vt+0x28 accept, vt+0x34 = 0x102aeff8)', 0x102aeff8: 'dispmgr tick listener (vt 0x10719d78 slot 0x1c): +0x388 += 1 (sat. 100); arg obj r5', 0x102af188: 'dispmgr stage := 0 (site C, fn 0x102aeff8)', 0x102b27fe: 'dispmgr stage := 0 (site D, fn 0x102b264c)', 0x102b1206: 'dispmgr stage := 0 (request 0x01120053 alt branch)'}
KEY = {0x105e562e: 'controller key handler entry (ctrl=r4, record=r5)', 0x105e7536: 'controller: switch-0x1e predicate entry (state=r4, record=r5)', 0x105e7564: 'controller: switch-0x1e predicate -> key-level vcall (target r12, obj r4, id r5)',
       0x105e7568: 'controller: switch-0x1e predicate: key-level result (r4)', 0x105e56c4: 'controller key handler: UI-stack-empty test result (r4; 0 = proceed)', 0x105e5740: 'controller key handler: decision (r11 = switch 0x1e active, r9 = record type)',
       0x105e8354: 'controller: startup condition entry (switch 0x1e at startup)', 0x105e5a22: 'controller: lock-test 0x105e5a22 entry'}
DEV2 = {0x10532a6c: 'display device request method (dev=r4, id=r5)', 0x105d1a3c: 'auto power-off timer: expired? (T=r4: +0x14 timeout ms, +0x18 expired flag)', 0x105d19f4: 'auto power-off timer: (re)start (T=r4)',
        0x105ebc16: 'controller: power-off predicate entry (status=r4, record=r5)'}
STATE = {'cnt': collections.Counter(), 'go_t': None, 'dm_tid': None}


def _dev2(cpu, h, k):
    d = {'task': k.current.id if k.current else None, 'r4': cpu.r[4], 'r5': cpu.r[5], 'r6': cpu.r[6], 'rets': _stack_rets(cpu, h, 8)}
    if cpu.pc in (0x105d1a3c, 0x105d19f4): d['T'] = {'x14': _safe(h, cpu.r[4] + 0x14), 'b18': _safe(h, cpu.r[4] + 0x18, 1), 'x1c': _safe(h, cpu.r[4] + 0x1c), 'xc': _safe(h, cpu.r[4] + 0xc)}
    if cpu.pc == 0x10532a6c: d['dev_404'] = _safe(h, cpu.r[4] + 0x404, 1); d['dev_flag6b0'] = _safe(h, cpu.r[4] + 0x6b0)
    return d



def _key(cpu, h, k):
    d = {'task': k.current.id if k.current else None, 'r4': cpu.r[4], 'r5': cpu.r[5], 'r6': cpu.r[6], 'r9': cpu.r[9], 'r11': cpu.r[11], 'r12': cpu.r[12], 'rets': _stack_rets(cpu, h, 10)}
    rec = cpu.r[5] if cpu.pc in (0x105e562e, 0x105e7536) else None
    if rec and 0x80000000 <= rec < 0xc1000000:
        d['rec_words'] = [_safe(h, rec + 4 * i) for i in range(3)]; d['rec_bytes'] = [_safe(h, rec + 8 + i, 1) for i in range(0x44)]
        vt = _safe(h, rec + 4); d['rec_obj_vt'] = vt
        if vt and 0x10000000 <= vt < 0x10b00000: d['rec_slot14'] = _safe(h, vt + 0x14); d['rec_adj10'] = _safe(h, vt + 0x10, 2)
    return d



def _dm(cpu, h, k):
    this = cpu.r[8] if 0xc0000000 <= cpu.r[8] < 0xc1000000 else _safe(h, 0xc04581d0) and 0xc04581d0
    d = {'task': k.current.id if k.current else None, 'r4': cpu.r[4], 'r5': cpu.r[5], 'r6': cpu.r[6], 'r9': cpu.r[9], 'rets': _stack_rets(cpu, h, 10)}
    dm = 0xc04581d0
    d.update({'x388': _safe(h, dm + 0x388), 'x374_obj': _safe(h, dm + 0x374), 'b79': _safe(h, dm + 0x79, 1), 'x9c': _safe(h, dm + 0x9c), 'b416': _safe(h, dm + 0x416, 1), 'b414': _safe(h, dm + 0x414, 1), 'b415': _safe(h, dm + 0x415, 1),
              'x3bc': _safe(h, dm + 0x3bc), 'x8': _safe(h, dm + 8), 'x3ac': _safe(h, dm + 0x3ac), 'flag91': dict(k.flags.get(91) or {}) if hasattr(k, 'flags') else None})
    dev = _safe(h, dm + 0x350)
    if dev: d['dev'] = {'404': _safe(h, dev + 0x404, 1), '405': _safe(h, dev + 0x405, 1), '406': _safe(h, dev + 0x406, 1), '414': _safe(h, dev + 0x414), '418': _safe(h, dev + 0x418), '41c': _safe(h, dev + 0x41c), 'f6b0': _safe(h, dev + 0x6b0), 'f6b8': _safe(h, dev + 0x6b8)}
    if cpu.pc == 0x102aeff8:
        d['this_sub'] = cpu.r[4]; d['arg_words'] = [_safe(h, cpu.r[5] + 4 * i) for i in range(8)] if 0xc0000000 <= cpu.r[5] < 0xc1000000 else None; d['rets'] = _stack_rets(cpu, h, 24)
    scr = d['x9c']
    if scr and 0xc0000000 <= scr < 0xc1000000: d['screen'] = {'vt': _safe(h, scr), 'w4': _safe(h, scr + 4), 'id_guess': _safe(h, scr + 0x18)}
    return d


def register():
    M30.register()
    for pc, what in DM.items():
        WATCH[pc] = what; EXTRA[pc] = _dm; LIMIT[pc] = 60
    for pc, what in KEY.items():
        WATCH[pc] = what; EXTRA[pc] = _key; LIMIT[pc] = 40
    for pc, what in DEV2.items():
        WATCH[pc] = what; EXTRA[pc] = _dev2; LIMIT[pc] = 60
    LIMIT[0x102b041c] = 30; LIMIT[0x102b0366] = 30; LIMIT[0x102b038c] = 30


def _early_images(cpu, h, k):
    """P3NTAX_EARLY_IMAGES=n: at the 10th, 20th, ... re-post of the display manager's settle loop post one sub-CPU switch image
    (RECONSTRUCTED bytes: all switches open) — before the auto power-off minute of the idle virtual clock passes"""
    n = int(os.environ.get('P3NTAX_EARLY_IMAGES') or 0); sub = STATE.get('sub') or getattr(h, 'sub', None)
    if not n or sub is None or STATE.get('early_posted', 0) >= n: return
    c = COUNTS.get(0x102b041c, 0)
    if c >= 10 * (STATE.get('early_posted', 0) + 1):
        image = [int(x, 16) & 0xff for x in os.environ['P3NTAX_SWITCH_IMAGE'].split(',')] if os.environ.get('P3NTAX_SWITCH_IMAGE') else [0xff] * 11
        sub.post(0x41, list(image)); STATE['early_posted'] = STATE.get('early_posted', 0) + 1
        STATE.setdefault('early_log', []).append({'t': k.t, 'repost_count': c, 'x388': _safe(h, 0xc04581d0 + 0x388), 'image': [hex(b) for b in image]})
        if STATE.get('host'): STATE['host'](f"sub-CPU switch image 0x41 (early #{STATE['early_posted']})", 'RECONSTRUCTED (message bytes: all switches open; posted during the display manager settle loop, before the auto power-off alarm)', f'at re-post {c}, t {k.t}')


def setup_m31(ctx):
    register(); M26.setup_m26(ctx)
    ACTIONS[0x102b041c] = _early_images
    k, h = ctx['k'], ctx['h']; cpu = h.cpu; ostep = cpu.step; cnt = STATE['cnt']
    def step(delay):                                  # item 2: instruction histogram of the display manager task (id 58) after its go
        t = k.current
        if t is not None and t.id == 58 and STATE['go_t'] is not None: cnt[cpu.pc] += 1
        return ostep(delay)
    cpu.step = step
    def go_seen(cpu_, h_, k_):
        if STATE['go_t'] is None and cpu_.r[4] == 0xc04581d8: STATE['go_t'] = k_.t
    ACTIONS[0x101f41ce] = go_seen


def _fn_hist(cnt, top=40):
    import sqlite3
    con = sqlite3.connect(str(pathlib.Path(__file__).resolve().parent / 'p3ntax_atlas.sqlite'))
    starts = sorted(a for (a,) in con.execute("SELECT addr FROM functions"))
    by = collections.Counter()
    for pc, n in cnt.items():
        i = bisect.bisect_right(starts, pc) - 1; by[starts[i] if i >= 0 else pc] += n
    return [(hex(f), n) for f, n in by.most_common(top)]


def phase_m31(ctx, budget=30_000_000):
    k, h, say = ctx['k'], ctx['h'], ctx['say']
    STATE['sub'] = ctx.get('sub'); STATE['host'] = ctx['host']
    res = M30.phase_m30(ctx, budget)
    m = {'label': 'M31 items 1-2: the display manager re-post loop and the screen draw path (observation)', 'early_images': STATE.get('early_log')}
    sub, drive, host, lcd = ctx.get('sub'), ctx['drive'], ctx['host'], ctx.get('lcd')
    dm = 0xc04581d0
    if sub is not None and os.environ.get('P3NTAX_SWITCH_IMAGES'):      # item 1 experiment: periodic switch images from the sub-CPU (RECONSTRUCTED message bytes, EXECUTED receive path)
        m['switch_images'] = []
        n_img = int(os.environ.get('P3NTAX_SWITCH_IMAGES'))
        image = [int(x, 16) & 0xff for x in os.environ['P3NTAX_SWITCH_IMAGE'].split(',')] if os.environ.get('P3NTAX_SWITCH_IMAGE') else [0xff] * 11
        m['switch_image_bytes'] = [hex(b) for b in image]
        for i in range(n_img):
            before = {'t': k.t, 'x388': _safe(h, dm + 0x388), 'repost': COUNTS.get(0x102b041c, 0), 'push': COUNTS.get(0x105e662c, 0), 'tick': COUNTS.get(0x102aeff8, 0), 'planes': {hex(b): p.get('writes') for b, p in lcd.planes.items()} if lcd else None}
            sub.post(0x41, list(image))
            host(f'sub-CPU switch image 0x41 #{i + 1}', 'RECONSTRUCTED (message bytes; the sub-CPU model delivers it as a poll reply; everything after the receive is firmware)', f'image {[hex(b) for b in image]}')
            dl = []; r_ = drive(lambda kern: False, 4_000_000, dl)
            after = {'t': k.t, 'x388': _safe(h, dm + 0x388), 'repost': COUNTS.get(0x102b041c, 0), 'push': COUNTS.get(0x105e662c, 0), 'tick': COUNTS.get(0x102aeff8, 0), 'planes': {hex(b): p.get('writes') for b, p in lcd.planes.items()} if lcd else None, 'run': r_, 'dma': len(dl)}
            m['switch_images'].append({'before': before, 'after': after})
        # extra settle time
        dl = []; r_ = drive(lambda kern: False, 8_000_000, dl)
        m['switch_images_settle'] = {'t': k.t, 'x388': _safe(h, dm + 0x388), 'repost': COUNTS.get(0x102b041c, 0), 'planes': {hex(b): p.get('writes') for b, p in lcd.planes.items()} if lcd else None, 'run': r_, 'dma': len(dl)}
        if lcd is not None:
            for base, p in list(lcd.planes.items()):
                if p.get('writes'):
                    info, px = lcd.capture(base, 'm31'); tag_ = os.environ.get('P3NTAX_TAG', '_m31')
                    lcd.write_raw(px, ctx['OUT'] / f'm31_frame{tag_}_{base:x}.raw'); lcd.write_indexmap_png(px, ctx['OUT'] / f'm31_frame{tag_}_{base:x}.png')
                    m.setdefault('frames', {})[hex(base)] = {'sha256': info['sha256'], 'nonzero': info['nonzero'], 'writes': info['firmware_writes'], 'writer_pcs': [hex(x) for x in (info.get('writer_pcs') or [])[:12]]}
    try:
        tag = os.environ.get('P3NTAX_TAG', '_m31'); sel = [c for c in CALLS if c['pc'] in DM or c['pc'] in KEY or c['pc'] in DEV2]
        (pathlib.Path('m21_traces') / f"m31_raw{tag}.json").write_text(json.dumps({'calls': sel, 'pc_hist': {hex(p): n for p, n in STATE['cnt'].most_common(4000)}}, default=str))
        m['counts'] = {hex(pc): COUNTS.get(pc, 0) for pc in DM}
        m['handler_entries'] = [c for c in sel if c['pc'] == 0x102afd5c][:30]
        m['repost'] = [c for c in sel if c['pc'] == 0x102b041c][:30]
        m['repost_reasons'] = {hex(pc): [c for c in sel if c['pc'] == pc][:6] for pc in (0x102b0366, 0x102b038c)}
        m['device_calls'] = [c for c in sel if c['pc'] == 0x102b0408][:10]
        m['ticks'] = [c for c in sel if c['pc'] == 0x102aeff8][:30]
        m['pushes'] = [c for c in sel if c['pc'] == 0x105e662c][:30]
        m['key_path'] = [c for c in CALLS if c['pc'] in KEY][:60]
        m['device_requests'] = [c for c in CALLS if c['pc'] == 0x10532a6c][:60]
        m['auto_off'] = [c for c in CALLS if c['pc'] in (0x105d1a3c, 0x105d19f4, 0x105ebc16)][:40]
        m['requests'] = [c for c in sel if c['pc'] in (0x102b1204, 0x102b0d80)][:20]
        m['screens'] = [c for c in sel if c['pc'] in (0x102a9efc, 0x102b1c96, 0x102b01d0, 0x102b1e3a)][:40]
        m['go_t'] = STATE['go_t']; m['dm_insns_after_go'] = sum(STATE['cnt'].values())
        m['dm_fn_hist'] = _fn_hist(STATE['cnt'])
        m['dm_pc_top'] = [(hex(p), n) for p, n in STATE['cnt'].most_common(30)]
        imgd = ctx.get('img'); m['display_units'] = imgd.summary() if imgd is not None else None
        lcd = ctx.get('lcd'); m['planes'] = {hex(b): {'writes': p.get('writes'), 'pcs': len(p.get('pcs') or {})} for b, p in lcd.planes.items()} if lcd is not None else None
        tr = k.trace
        m['dm_blocks'] = collections.Counter((x['wait'].get('kind'), x['wait'].get('fid', x['wait'].get('dlytim'))) for x in k.sync_log if x['ev'] == 'block' and x['tid'] == 58).most_common(8)
        m['dm_flag91_sets'] = collections.Counter(x.get('ptn') for x in tr if x['ev'] == 'set_flg' and x.get('fid') == 91).most_common(12)
        m['dm_flag91_setters'] = collections.Counter((x.get('task'), x.get('ptn')) for x in tr if x['ev'] == 'set_flg' and x.get('fid') == 91 and x.get('task') != 58).most_common(12)
    except Exception as e:
        m['report_error'] = repr(e)
    res['m31'] = m
    return res


def main():
    for kk, v in (('P3NTAX_SKIP_STEP2', '1'), ('P3NTAX_MARKERS', '1'), ('P3NTAX_DEVICE_GO', '1'), ('P3NTAX_NO_KEYS', '1'), ('P3NTAX_NO_SESSION', '1'), ('P3NTAX_NO_GO', '1')):
        os.environ.setdefault(kk, v)
    tag = os.environ.get('P3NTAX_TAG', '_m31')
    s, k, h, lcd, rec = R.run_m21(tag=tag, experiment=phase_m31, pre_hook=setup_m31)
    m = s.get('m26', {}).get('m31', {})
    print(json.dumps(R._hx({kk: v for kk, v in m.items() if kk not in ('handler_entries',)}), indent=1, default=str)[:30000])


if __name__ == '__main__': main()
