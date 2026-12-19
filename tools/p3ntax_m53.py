"""p3ntax_m53.py — M53: (1) the e-dial events (record bytes 11–16 / key codes 0x2c..0x3f), (2) the sub-CPU's message builders
(static, scratch), (3) the settings items' semantics: which of the 72 item RAM objects are written, by whom, and which store
operation the controller requests (the mask at 0x105ec486); who calls the master save 0x1048b478.  On top of p3ntax_m52 (observers only)."""
import os, json, collections
import p3ntax_m21 as R
import p3ntax_m52 as M52
from p3ntax_m28 import _safe

ST = {'itemwr': [], 'ops': [], 'savecalls': [], 'msg_posted': []}
# the 72 items' RAM objects (dst, size) — from the vtables reached in _m52c (K5II_M52_REPORT.md appendix); the three stores' RAM blocks are watched by m48/m49
ITEMS = [(0xc005a310, 0x20), (0xc005a2d0, 0x20), (0xc005a730, 0x20), (0xc004d1e0, 0x40), (0xc005a770, 0x20), (0xc004d280, 0x40), (0xc004d2c0, 0x40), (0xc005a2f0, 0x20), (0xc004d240, 0x40), (0xc004d180, 0x20), (0xc004d300, 0x180), (0xc004d220, 0x20)] + [(0xc005a330 + 0x20 * i, 0x20) for i in range(34)] + [(0xc004d1a0, 0x40), (0xc006da98, 0x880)] + [(0xc006eb60 + 0x20 * i, 0x20) for i in range(20)] + [(0xc0100000, 0x6000), (0xc0106000, 0x980), (0xc0106980, 0x40), (0xc00f0000, 0x10000), (0xc01669c0, 0x10000)]
SAVE_CALLERS = {0x1048b478: 'save-master', 0x1048fb18: 'pre-save-master', 0x1048b3e2: 'factory-reset', 0x1048b3fe: 're-read', 0x1048b8c4: 'store2-op', 0x1048b95a: 'store3-op', 0x1048b9f0: 'op-0x1048b9f0', 0x1048c810: 'op-0x1048c810', 0x1048c5ee: 'op-0x1048c5ee', 0x1048c746: 'op-0x1048c746', 0x10482f5c: 'write-block', 0x105d1e96: 'power-manager-op'}

def setup_m53(ctx):
    M52.setup_m52(ctx)
    h, k = ctx['h'], ctx['k']
    lo = min(a for a, n in ITEMS); hi = max(a + n for a, n in ITEMS)
    ranges = sorted(ITEMS)
    def which(a):
        for i, (b, n) in enumerate(ranges):
            if b <= a < b + n: return i
        return None
    owr = h.cpu.mem.wr
    def wr(a, sz, v):
        if lo <= a < hi and k.t > 1_000_000 and not M52.M50.M49.ST.get('host_writing') and len(ST['itemwr']) < 6000:
            i = which(a)
            if i is not None: ST['itemwr'].append((k.t, k.current.id if k.current else None, h.cpu.pc, a, sz, v, i))
        return owr(a, sz, v)
    h.cpu.mem.wr = wr
    def ops(cpu, h_, k_):                                      # the controller's store-operations dispatcher: object, mask
        if len(ST['ops']) < 60: ST['ops'].append((k_.t, k_.current.id if k_.current else None, cpu.rp, cpu.r[4], cpu.r[5]))
    M52.M50.M49.M48._chain(0x105ec486, ops)
    def sc(cpu, h_, k_):
        if len(ST['savecalls']) < 120:
            sp = cpu.r[15]; words = [_safe(h_, sp + 4 * i) or 0 for i in range(16)]
            ST['savecalls'].append((k_.t, k_.current.id if k_.current else None, SAVE_CALLERS.get(cpu.pc, hex(cpu.pc)), cpu.rp, cpu.r[4], cpu.r[5], cpu.r[6], cpu.r[7], [w for w in words if 0x10000000 <= w < 0x10800000][:6]))
    for pc in SAVE_CALLERS: M52.M50.M49.M48._chain(pc, sc)
    sm = os.environ.get('P3NTAX_SUB_MSG_SCRIPT')             # item 1: generic sub-CPU messages "Nms:cmd:b0,b1,...;..." (payload padded with 0 to the message length; RECONSTRUCTED)
    if sm:
        from p3ntax_hwmodels import SubCpuModel as _SC
        plan = []
        for part in sm.split(';'):
            t_, cmd_, by = part.split(':'); ms = int(t_.strip()[:-2], 0); cmd = int(cmd_, 0)
            data = [int(x, 0) & 0xff for x in by.split(',') if x.strip()]
            n = _SC.MSG_LEN.get(cmd, len(data)); data = (data + [0] * n)[:n]
            plan.append([ms, cmd, data, False])
        def hook(sub):
            orig = sub.periodic
            def periodic(kern):
                n0 = getattr(kern, 'now0', None)
                if n0 is not None:
                    for ent in plan:
                        if not ent[3] and kern.mono >= n0 + ent[0]:
                            ent[3] = True
                            try: sub.post(ent[1], ent[2]); ST['msg_posted'].append((kern.t, kern.mono, ent[0], ent[1]))
                            except Exception as e: ST['msg_posted'].append((kern.t, 'error', repr(e)[:80], ent[1]))
                return orig(kern)
            sub.periodic = periodic
        prev_pb = getattr(h, 'pre_boot', None)
        def pre_boot(hh, host):
            if prev_pb is not None: prev_pb(hh, host)
            if getattr(hh, 'sub', None) is not None: hook(hh.sub); host('scripted sub-CPU messages', 'RECONSTRUCTED (messages posted at camera time with the given payload bytes, zero-padded to the message length)', sm[:200])
            orig_lim = getattr(k, 'idle_limit', None)
            def idle_limit():
                n0 = getattr(k, 'now0', None); cands = []
                v = orig_lim() if orig_lim is not None else None
                if v is not None: cands.append(v)
                if n0 is not None: cands += [n0 + ent[0] for ent in plan if not ent[3] and n0 + ent[0] > k.mono]
                return min(cands) if cands else None
            k.idle_limit = idle_limit
        h.pre_boot = pre_boot

def phase_m53(ctx, budget=20_000_000):
    res = M52.phase_m52(ctx, budget)
    m = {'label': 'M53: item writes, store operations, save callers'}
    try:
        iw = ST['itemwr']; m['itemwr_n'] = len(iw)
        m['itemwr_by_item'] = {i: n for i, n in collections.Counter(x[6] for x in iw).most_common(80)}
        m['itemwr_by_pc'] = {hex(pc): n for pc, n in collections.Counter(x[2] for x in iw).most_common(30)}
        m['itemwr_first'] = [(t, task, hex(pc), hex(a), sz, v, i) for t, task, pc, a, sz, v, i in iw[:200]]
        m['itemwr_late'] = [(t, task, hex(pc), hex(a), sz, v, i) for t, task, pc, a, sz, v, i in iw if t > 40_000_000][:300]
        m['msg_posted'] = ST['msg_posted']
        m['ops'] = [(t, task, hex(rp), hex(obj), hex(mask)) for t, task, rp, obj, mask in ST['ops']]
        m['savecalls'] = [(t, task, kind, hex(rp), hex(r4), hex(r5), hex(r6), hex(r7), [hex(w) for w in words]) for t, task, kind, rp, r4, r5, r6, r7, words in ST['savecalls']]
    except Exception as e:
        m['report_error'] = repr(e)
    res['m53'] = m
    return res

def main():
    for kk, v in (('P3NTAX_SKIP_STEP2', '1'), ('P3NTAX_MARKERS', '1'), ('P3NTAX_DEVICE_GO', '1'), ('P3NTAX_NO_KEYS', '1'), ('P3NTAX_NO_SESSION', '1'), ('P3NTAX_NO_GO', '1'), ('P3NTAX_SWITCH_PERIOD_MS', '500'), ('P3NTAX_2D_MODEL', '1'), ('P3NTAX_UNIT_COPY', '1'), ('P3NTAX_RAM_ALIAS', '1'), ('P3NTAX_BLIT_CAP', '20000'), ('P3NTAX_CARD_DIR', 'virtual_card_clean')):
        os.environ.setdefault(kk, v)
    tag = os.environ.get('P3NTAX_TAG', '_m53')
    budget = int(os.environ.get('P3NTAX_PHASE_BUDGET', '20000000'))
    s, k, h, lcd, rec = R.run_m21(tag=tag, experiment=(lambda ctx: phase_m53(ctx, budget=budget)), pre_hook=setup_m53)
    m = s.get('m26', {}).get('m53', {})
    print(json.dumps({kk: v for kk, v in m.items() if kk not in ('itemwr_first', 'itemwr_late')}, indent=1, default=str)[:20000])

if __name__ == '__main__': main()
