"""M26 — the controller's power-on completion: the storage power-state object (controller+0xa0), its worker task 8 and the
storage server task 5.  Runs as an experiment phase inside p3ntax_m21.run_m21 (after the firmware's own power-on screen).
Labels: everything the firmware executes is EXECUTED; host steps are recorded through ctx['host'] and labelled."""
import os, sys, json, collections, hashlib, pathlib
HERE = pathlib.Path(__file__).resolve().parent

CTRL = 0xc0458a80                       # controller `this` (M25: task 61 body 0x105e58d2, exinf-20)
STATE_VT = 0x1079ab2c                   # storage power-state object class (flag at +8 = 95; sub-object task 8 at +0x1c; listener i/f vt 0x1079ab5c)
WATCH = {0x105e7916: 'state_complete_0x70003 (sets flag 95 bit 0)', 0x105e7368: 'state_listener(id)', 0x1055e0f8: 'state_request -> task 8 flag',
         0x1055e684: 'task8: slot request(val)', 0x1055ecd4: 'task8: issue X->vt+0x80/+0x88 and wait slot flag', 0x1055ed50: 'task8: wait slot completion',
         0x1055ee3c: 'task8: wait reset completion (0x40)', 0x10590196: 'X->reset(slot)', 0x1059010e: 'X->mount(slot)', 0x10590152: 'X->unmount(slot)',
         0x1059171c: 'task5: command dispatch', 0x105e5f1c: 'controller: transition path', 0x105e4e0c: 'controller: transition dispatcher',
         0x101f41ce: 'controller: task go command', 0x1060c428: 'screen manager open', 0x105e5e48: 'controller: transition (alt)', 0x1055e35c: 'task8: notify',
         0x104a2292: 'sys-object delay (one-shot on unit)', 0x105e7ccc: 'controller: switch-info listener (copies 17-byte blocks)', 0x104b74ee: 'input: copy 4x17-byte images into the switch record', 0x10494632: 'store: fetch record (index)', 0x105eafac: 'controller: key 0x2d level test', 0x104a25b6: 'sys-object timer re-init', 0x1049fe72: 'device reset sequence', 0x105917f2: 'task5 cmd 1 handler'}


CALLS = []          # watch-point log (installed by setup_m26 before the boot; read by phase_m26)
WATCH.update({0x105e5bb2: 'controller: startup command', 0x105e81b4: 'controller: startup handshake classification', 0x105e8354: 'controller: startup condition',
              0x105e4f30: 'dispatcher: transition consumer', 0x105e5072: 'dispatcher: transition consumer (stop)', 0x101f4160: 'go command (clr 0x60, set 2)', 0x101f418c: 'go: wait ack',
              0x101f4e94: 'wai_flg AND wrapper', 0x1049f4a2: 'message registry lookup', 0x1049f05e: 'generic message handler', 0x10495462: 'InformationData dispatcher'})


MMIO_WRITES = []    # (t, task, pc, addr, size, value) for peripheral writes outside the modelled ranges (capped)
MMIO_READS = {}     # (task, addr) -> count for peripheral reads
IMAGE_WRITES = []   # M27: writes to the input record's switch-image bytes
INFO_WRITES = []    # writes to the controller's startup-info bytes (CTRL+0x38..0x3f): who fills the handshake information
EXTRA = {}          # M28: pc -> fn(cpu, h, k) returning the watch-point extra (registered by later milestones' probe modules)
ACTIONS = {}        # M28: pc -> fn(cpu, h, k) run at every hit (host steps such as a RECONSTRUCTED memory state), independent of the CALLS cap
LIMIT = {}          # M28: pc -> max number of CALLS entries for that pc (hot loops); COUNTS holds the hit counts
COUNTS = collections.Counter()


def _allow(pc):
    lim = LIMIT.get(pc)
    if lim is None: return True
    COUNTS[pc] += 1
    return COUNTS[pc] <= lim


def setup_m26(ctx):
    k, h = ctx['k'], ctx['h']; cpu = h.cpu; ostep = cpu.step
    orig_wr = h.cpu.mem.wr; orig_rd = h.cpu.mem.rd
    def is_mmio(a): return (0x40000000 <= a < 0x50000000) or (0x50000000 <= a < 0x6a000000) or (0x6b000000 <= a < 0x80000000) or a < 0x1000   # peripheral windows; 0x6a.. is kernel RAM
    percap = {}
    def wr(a, sz, v):
        if is_mmio(a):
            tid = k.current.id if k.current else None; n = percap.get(tid, 0)
            if n < 3000: percap[tid] = n + 1; MMIO_WRITES.append((k.t, tid, cpu.pc, a, sz, v))
        elif CTRL + 0x38 <= a < CTRL + 0x40 and len(INFO_WRITES) < 200: INFO_WRITES.append((k.t, k.current.id if k.current else None, cpu.pc, a - CTRL, sz, v))
        elif (0xc0454f88 <= a < 0xc0454f99 + 0x40 or 0xc04550a4 <= a < 0xc0455104) and len(IMAGE_WRITES) < 6000: IMAGE_WRITES.append((k.t, k.current.id if k.current else None, cpu.pc, a, sz, v))   # M27: input obj 0xc0454f60: image +0x28, 91-byte record +0x144   # M27: switch-image bytes of the input record (input obj 0xc0455be0 + 0x10c + 4) and of the delivered record 0xc0455000
        return orig_wr(a, sz, v)
    def rd(a, sz):
        if is_mmio(a):
            key = (k.current.id if k.current else None, a)
            if key in MMIO_READS or sum(1 for kk in MMIO_READS if kk[0] == key[0]) < 400: MMIO_READS[key] = MMIO_READS.get(key, 0) + 1
        return orig_rd(a, sz)
    h.cpu.mem.wr = wr; h.cpu.mem.rd = rd
    def step(delay=False):
        pc = cpu.pc
        act = ACTIONS.get(pc)
        if act is not None: act(cpu, h, k)
        if pc in WATCH and len(CALLS) < 6000 and _allow(pc):
            r5 = cpu.r[5]; extra = None
            if pc == 0x1059171c: extra = {'cmd': h.rd(r5 + 4), 'msg': r5}
            elif pc in (0x104a2292, 0x104a25b6): extra = {'unit_base': h.rd(h.rd(cpu.r[4] + 0x134) + 0xc)}
            elif pc == 0x105e81b4: extra = {'info_bytes': [h.rd(cpu.r[6] + i, 1) for i in range(0x58)]}
            elif pc == 0x105e7ccc: extra = {'src_bytes': [h.rd(r5 + i, 1) for i in range(0x48)]}
            elif pc == 0x105eafac: extra = {'info4': [h.rd(cpu.r[4] + 4 + i, 1) for i in range(17)]}
            elif pc == 0x105e5bb2: extra = {'ctrl_0x38': [h.rd(cpu.r[4] + 0x38 + i, 1) for i in range(8)]}
            elif pc in (0x105e5e48, 0x105e5f1c, 0x105e4f30, 0x105e5072):
                extra = {'record': [h.rd(r5 + i) for i in range(0, 0x30, 4)]}
                if pc in EXTRA: extra.update(EXTRA[pc](cpu, h, k) or {})      # M30: later modules may add return addresses etc.
            elif pc == 0x10494632: extra = {'store': cpu.r[4], 'index': r5, 'dst': cpu.r[6]}
            elif pc == 0x104b74ee: extra = {'dst': cpu.r[4], 'srcs': [cpu.r[5], cpu.r[6], cpu.r[7], h.rd(cpu.r[15])], 'src_bytes': [[h.rd(p_ + i, 1) for i in range(17)] for p_ in (cpu.r[5], cpu.r[6], cpu.r[7])], 'rec144': [h.rd(0xc0454f60 + 0x144 + i, 1) for i in range(0x60)]}
            elif pc in EXTRA: extra = EXTRA[pc](cpu, h, k)
            CALLS.append({'t': k.t, 'task': k.current.id if k.current else None, 'pc': pc, 'what': WATCH[pc], 'r4': cpu.r[4], 'r5': r5, 'r6': cpu.r[6], 'extra': extra})
        return ostep(delay)
    cpu.step = step


def phase_m26(ctx, budget=30_000_000):
    k, h, rec, host, say, drive = ctx['k'], ctx['h'], ctx['rec'], ctx['host'], ctx['say'], ctx['drive']
    stask, sess, lcd, OUT, tag = ctx['stask'], ctx['sess'], ctx['lcd'], ctx['OUT'], ctx['tag']
    cpu = h.cpu; calls = CALLS; ostep = cpu.step
    by_body = {getattr(t, 'body', None): t for t in k.tasks.values()}
    t8 = by_body.get(0x1055e1d8); t61 = by_body.get(0x105e58d2)
    t5 = next((t for t in k.tasks.values() if getattr(t, 'obj_vtable', None) == 0x1079471c or (t.exinf and h.rd(t.exinf + 0x10) == 0x1079483c)), None)
    st = h.rd(CTRL + 0xa0); ok_state = h.rd(st) == STATE_VT
    res = {'label': 'EXECUTED firmware under the M25 models; host steps listed in host_steps', 'state_obj': st, 'state_obj_class_ok': ok_state,
           'task8': t8.id if t8 else None, 'task5': t5.id if t5 else None, 'controller': t61.id if t61 else None}
    def snap(name):
        d = {'t': k.t, 'controller': (t61.state, t61.wait) if t61 else None, 'task8': (t8.state, t8.wait, t8.insns) if t8 else None, 'task5': (t5.state, t5.wait, t5.insns) if t5 else None,
             'flag95': dict(k.flags.get(95) or {}), 'flag19': dict(k.flags.get(19) or {}), 'flag18': dict(k.flags.get(18) or {}),
             'state_word_0x28': h.rd(st + 0x28) if ok_state else None, 'session': (stask.state, stask.wait) if stask else None,
             'go_path_by': [tid for tid, p in rec.per_task.items() if 0x101f41ce in p], 'dispatcher_by': [tid for tid, p in rec.per_task.items() if 0x105e4e0c in p],
             'transition_path_by': [tid for tid, p in rec.per_task.items() if 0x105e5f1c in p]}
        res[name] = d; say(f"m26 {name}:", {kk: v for kk, v in d.items() if kk not in ('flag19', 'flag18')}); return d
    snap('before')
    if ok_state:
        subo = h.rd(st + 0x1c); tgt = h.rd(subo + 0x28); slot = h.rd(tgt + 0x1c)
        X = h.rd(0xc005e58c + 4); deleg = h.rd(X + 8)
        res['objects'] = {'sub_task_obj': subo, 'sub_task_id': h.rd(subo + 4), 'request_flag': h.rd(subo + 0x20), 'target': tgt, 'slot': slot, 'slot_flag': h.rd(slot + 8) if slot else None,
                          'slot_words': [h.rd(slot + i) for i in range(0, 0x30, 4)] if slot else None, 'X': X, 'X_vt': h.rd(X), 'X_delegate': deleg, 'X_delegate_vt': h.rd(deleg) if deleg else None,
                          'delegate_reset_fn': h.rd(h.rd(deleg) + 0x9c) if deleg else None, 'delegate_mount_fn': h.rd(h.rd(deleg) + 0x84) if deleg else None}
        say("m26 objects:", {kk: (hex(v) if isinstance(v, int) else v) for kk, v in res['objects'].items()})
    # ---- step 1: the storage server task (generic queue worker 0x101f523e polling its mailbox with TMO_POL) was parked as a
    # poller during activation; resume it so the firmware can process task 8's request (host step: RECONSTRUCTED scheduling only)
    if t5 is not None and t5.state == 'SUSPENDED':
        k.resume_task(t5.id, origin='host: storage server task resumed for M26 (it polls its mailbox with TMO_POL; parked as a poller during activation)')
        host('resume storage server task', 'RECONSTRUCTED (scheduling only)', f'task {t5.id} (queue worker 0x101f523e, class vtable 0x1079471c/0x1079483c) resumed; it had been parked as a poller')
    n0 = len(k.trace); s0 = len(k.sync_log); log = []
    def done(kern):
        return bool(t61 and t61.state == 'WAITING' and (t61.wait or {}).get('fid') != 95 and t61.wait.get('kind') != 'twai_sem') and k.t - t_start > 2_000_000
    t_start = k.t; r = drive(lambda kern: False, budget, log)
    res['run1'] = {'result': r, 'dma_completions': len(log)}
    snap('after_resume')
    mbx = [x for x in k.trace[n0:] if x['ev'] == 'snd_mbx']
    res['mailbox_sends'] = collections.Counter((x.get('task'), x['bid']) for x in mbx).most_common(12)
    res['task5_cmds'] = collections.Counter(c['extra']['cmd'] for c in calls if c['pc'] == 0x1059171c and c['extra']).most_common(20)
    res['calls'] = calls[:1200]; res['n_calls'] = len(calls)
    res['wakes_task8'] = [(w['producer'].get('kind'), w['producer'].get('task'), hex(w['producer'].get('pc') or 0)) for w in k.sync_log[s0:] if w['ev'] == 'wake' and t8 and w['tid'] == t8.id][:10]
    res['wakes_controller'] = [(w['producer'].get('kind'), w['producer'].get('task'), hex(w['producer'].get('pc') or 0)) for w in k.sync_log[s0:] if w['ev'] == 'wake' and t61 and w['tid'] == t61.id][:10]
    res['blocks_task5'] = [(x['wait'].get('kind'), x['wait'].get('fid', x['wait'].get('bid'))) for x in k.sync_log[s0:] if x['ev'] == 'block' and t5 and x['tid'] == t5.id][:10]
    res['go_signals'] = [(x.get('task'), x.get('fid')) for x in k.trace[n0:] if x['ev'] == 'set_flg' and x.get('ptn') == 2 and x.get('task') is not None][:40]
    # ---- step 2 (item 3): the switch image through the REAL receive path — a sub-CPU message cmd 0x41 (11 bytes, registry ->
    # InformationData store index 18 = id 0xa0015), announced by the ACK-line attention, fetched by task 9's poll, reassembled by
    # 0x106698b0, dispatched by 0x1049f4a2 -> generic handler 0x1049f05e -> store 0x104950e2/0x10495462 -> listener -> input task
    sub = ctx.get('sub'); by_body = {getattr(t, 'body', None): t for t in k.tasks.values()}; itask = by_body.get(0x104b7c8c)
    res['step2'] = {'label': 'RECONSTRUCTED sub-CPU message (cmd 0x41) through the EXECUTED firmware receive path'}
    if sub is not None and itask is not None and not os.environ.get('P3NTAX_SKIP_STEP2'):   # M28 probes skip the key events (time)
        def post_image(image, label):
            n0 = len(k.trace); s0 = len(k.sync_log); c0 = len(calls); sel0 = h.rd(h.rd(sess + 0x50) + 0x54) if sess and h.rd(sess + 0x50) else None
            sub.post(0x41, image); host('sub-CPU message 0x41 ' + label, 'RECONSTRUCTED (the message bytes; the sub-CPU model delivers them as poll replies)', f'{len(image)} bytes: {[hex(b) for b in image]}')
            dl = []; r_ = drive(lambda kern: False, 6_000_000, dl)
            return {'label': label, 'run': r_, 'delivered': sub.delivered[-2:], 'generic_handler_calls': [c for c in calls[c0:] if c['pc'] in (0x1049f4a2, 0x1049f05e, 0x10495462)][:6],
                    'input_task_woken': any(w['ev'] == 'wake' and w['tid'] == itask.id for w in k.sync_log[s0:]), 'input_task_state': itask.state, 'input_task_wait': itask.wait,
                    'session_woken': any(w['ev'] == 'wake' and w['tid'] == stask.id for w in k.sync_log[s0:]) if stask else None,
                    'selection_before': sel0, 'selection_after': h.rd(h.rd(sess + 0x50) + 0x54) if sess and h.rd(sess + 0x50) else None,
                    'console_delta': ctx['uart'].console()[-400:] if ctx.get('uart') else None, 'dma_completions': len(dl)}
        WATCH.update({0x1049f4a2: 'message registry lookup', 0x1049f05e: 'generic message handler', 0x10495462: 'InformationData dispatcher'})
        idle = [0xff] * 11; down = list(idle); down[3] &= ~0x02
        res['step2']['events'] = [post_image(idle, 'idle (all switches open)'), post_image(down, 'DOWN pressed (byte 3 bit 1 cleared)'), post_image(idle, 'DOWN released')]
        res['step2']['subcpu'] = sub.summary()
    # task contexts of the tasks the controller's transition is waiting on (saved PCs of blocked tasks) and the flag-1 object
    res['task_pcs'] = {t.id: {'state': t.state, 'wait': t.wait, 'pc': (t.ctx or {}).get('pc'), 'body': getattr(t, 'body', None)} for t in k.tasks.values() if t.id in (58, 59, 61, 2, 45, 8, 5, 48, 66) and hasattr(t, 'ctx')}
    res['flag_creators'] = {x['fid']: (x.get('task'), x.get('pc')) for x in k.trace if x['ev'] == 'cre_flg' and x.get('fid') in (1, 89, 96, 95, 19, 18)}
    regs = ctx['summary'].get('irq_registrations') or []
    res['irq_isrs'] = {}
    for rg in regs:
        try:
            obj = rg.get('handler_obj'); vt = h.rd(obj) if obj else 0
            res['irq_isrs'][rg.get('vector')] = {'obj': obj, 'vt': vt, 'slot1': h.rd(vt + 0x14) if 0x10000000 <= vt < 0x10b00000 else None, 'slot2': h.rd(vt + 0x1c) if 0x10000000 <= vt < 0x10b00000 else None}
        except Exception as e: res['irq_isrs'][rg.get('vector')] = str(e)
    # M27: the input object's five GPIO switch pins (image bytes 11..16 of the 17-byte switch image; keys 0x2c..0x35, active-low)
    inp_obj = next((a for a in range(0xc0400000, 0xc0480000, 4) if h.rd(a) == 0x1078121c), None)
    res['input_pins'] = {'input_obj': inp_obj}
    if inp_obj:
        for off in (0x80, 0x84, 0x88, 0x8c, 0x90, 0x94, 0x98, 0x9c):
            po = h.rd(inp_obj + off); res['input_pins'][hex(off)] = {'pin_obj': po, 'words': [h.rd(po + i) for i in range(0, 0x20, 4)] if po else None}
    res['startup_info_writes'] = [(t, tid, hex(pc), hex(off), sz, hex(v)) for (t, tid, pc, off, sz, v) in INFO_WRITES]
    res['image_writes'] = [(t, tid, hex(pc), hex(a), sz, hex(v)) for (t, tid, pc, a, sz, v) in IMAGE_WRITES]
    by_t = {}
    for (_, tt, pc, a, sz, v) in MMIO_WRITES:
        if tt is not None and len(by_t.setdefault(tt, [])) < 60: by_t[tt].append((hex(pc), hex(a), sz, hex(v)))
    res['mmio_writes_by_task'] = by_t
    res['mmio_reads_task15'] = sorted(((hex(a), n) for (tt, a), n in MMIO_READS.items() if tt == 15), key=lambda x: -x[1])[:30]
    res['console_tail'] = ctx['uart'].console()[-3000:] if ctx.get('uart') else None
    res['hw_models'] = ctx['summary'].get('reset_hw') or None
    res['task5_blocks'] = res['blocks_task5']
    if sess:
        base = h.rd(sess + 0xac) or 0xc0b1c800
        if base in lcd.planes:
            info, px = lcd.capture(base, 'm26'); res['frame'] = {'sha256': info['sha256'], 'nonzero': info['nonzero'], 'writes': info['firmware_writes']}
            ref = HERE / 'lcd_poweron_version.raw'
            res['frame']['same_as_poweron'] = ref.exists() and hashlib.sha256(ref.read_bytes()).hexdigest() == info['sha256']
            lcd.write_raw(px, OUT / f'm26_frame{tag}.raw'); lcd.write_indexmap_png(px, OUT / f'm26_frame{tag}.png')
    cpu.step = ostep
    return res


def main():
    import p3ntax_m21 as R
    import os; tag = os.environ.get('P3NTAX_TAG', '_m26')
    s, k, h, lcd, rec = R.run_m21(tag=tag, experiment=phase_m26, pre_hook=setup_m26)
    m = s.get('m26', {})
    print(json.dumps(R._hx({kk: v for kk, v in m.items() if kk not in ('calls', 'console_tail')}), indent=1, default=str)[:12000])
    print("CALLS:"); [print(' ', c['t'], c['task'], hex(c['pc']), c['what'], hex(c['r4']), hex(c['r5']), hex(c['r6']), c['extra']) for c in CALLS[:400]]
    print("CONSOLE TAIL:", repr(m.get('console_tail', '')[-1500:]))


if __name__ == '__main__': main()
