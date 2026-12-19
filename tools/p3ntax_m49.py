"""p3ntax_m49.py — M49: the settings store's shape (set-by-id entry 0x1048e52e -> 0x10488c32; the second object 0xc04079a0 and its
master block), what the firmware does with a changed setting at power-off (observe only), and the inputs of the numeric editors /
the e-dials (record bytes 11..16 are derived from the sub-CPU's 91-byte report 0x46 by the input task's record builder 0x104b7cee).
On top of p3ntax_m48.  Knobs: P3NTAX_M49_BUILD="t0:t1" logs every byte the record builder reads and writes inside the window;
P3NTAX_SUB46_SCRIPT="Nms:i=v,i=v;..." posts a sub-CPU report 0x46 (91 bytes, all ones except the given indices) at camera time N
(RECONSTRUCTED host step: a dial/lever report)."""
import os, json, collections
import p3ntax_m21 as R
import p3ntax_m48 as M48
from p3ntax_m26 import WATCH, CALLS, EXTRA, ACTIONS, LIMIT, COUNTS
from p3ntax_m28 import _safe

OBJ_A = 0xc0405fe0; OBJ_B = 0xc04079a0; BLOCK = 0x1994
SET_BY_ID = 0x1048e52e; SETTER = 0x10488c32
BUILDER = (0x104b7cee, 0x104b7f40)
ST = {'set_by_id': [], 'setter': [], 'b_master_writes': [], 'build_rd': [], 'build_wr': [], 'sub46_posted': []}

def setup_m49(ctx):
    M48.setup_m48(ctx)
    h, k = ctx['h'], ctx['k']
    t_from = int(os.environ.get('P3NTAX_M48_FROM', '40000000'), 0)
    def a_sbi(cpu, h_, k_):
        if k_.t >= t_from and len(ST['set_by_id']) < 400: ST['set_by_id'].append((k_.t, k_.current.id if k_.current else None, cpu.r[4], cpu.r[5], cpu.r[6], cpu.r[7], cpu.rp))
    M48._chain(SET_BY_ID, a_sbi)
    def a_set(cpu, h_, k_):
        if k_.t >= t_from and len(ST['setter']) < 400: ST['setter'].append((k_.t, k_.current.id if k_.current else None, cpu.r[4], cpu.r[5], cpu.r[6], cpu.r[7], cpu.rp))
    M48._chain(SETTER, a_set)
    pcs = os.environ.get('P3NTAX_M49_BUILD_PCS'); BP = tuple(int(x, 0) for x in pcs.split(':')) if pcs else BUILDER
    bw = os.environ.get('P3NTAX_M49_BUILD'); BW = ([0, 0] if bw == 'post' else [int(x, 0) for x in bw.split(':')]) if bw else None     # 'post' = 600 k instructions from the first scripted 0x46 report
    ord_ = h.cpu.mem.rd; owr = h.cpu.mem.wr; master = {'b': None}; MASTER_FROM = int(os.environ.get('P3NTAX_M49_MASTER_FROM', '42000000'), 0)
    def rd(a, sz):
        v = ord_(a, sz)
        if BW is not None and BW[0] <= k.t <= BW[1] and BP[0] <= h.cpu.pc < BP[1] and len(ST['build_rd']) < 3000: ST['build_rd'].append((k.t, h.cpu.pc, a, sz, v))
        return v
    def wr(a, sz, v):
        if BW is not None and BW[0] <= k.t <= BW[1] and BP[0] <= h.cpu.pc < BP[1] and len(ST['build_wr']) < 3000: ST['build_wr'].append((k.t, h.cpu.pc, a, sz, _safe(h, a, sz), v))
        if k.t >= min(t_from, MASTER_FROM):
            if master['b'] is None and k.t >= MASTER_FROM:
                mb = _safe(h, OBJ_B + 0xc) or 0; master['b'] = mb if 0xc0000000 <= mb < 0xc4000000 else (0xc005a790 if MASTER_FROM < 42_000_000 else 0)
            mb = master['b']
            if a == 0xc005a7ec and k.t >= 60_000_000 and not ST.get('sealed_dump'):      # M51: the third header word of the seal — dump the 16 KB backup area at that instant
                try:
                    import pathlib; ST['sealed_dump'] = True
                    img = bytes((_safe(h, 0xc005a790 + i, 1) or 0) for i in range(0x1994)) if False else None
                    data = bytearray(bytes((_safe(h, 0xc005a770 + i, 1) or 0) for i in range(0x4000))); data[0x7c:0x80] = int(v).to_bytes(4, 'big')      # base = the backup object 0xc005a770 (the settings master 0xc005a790 is its +0x20)
                    (pathlib.Path(__file__).resolve().parent / 'm21_traces' / f"m51_sealed{os.environ.get('P3NTAX_TAG', '_m49')}.bin").write_bytes(bytes(data))
                except Exception as e: ST['sealed_dump'] = repr(e)[:80]
            if mb and mb <= a < mb + BLOCK and len(ST['b_master_writes']) < 8000 and not ST.get('host_writing'):
                old = _safe(h, a, sz)
                if old != v: ST['b_master_writes'].append((k.t, k.current.id if k.current else None, a, sz, old, v, h.cpu.pc, h.cpu.rp))
        return owr(a, sz, v)
    h.cpu.mem.rd = rd; h.cpu.mem.wr = wr
    ST['master_ref'] = master
    # a scripted sub-CPU report 0x46 at camera time (dials / levers live in record bytes 11..16, derived from this report)
    s46 = os.environ.get('P3NTAX_SUB46_SCRIPT')
    if s46:
        plan = []
        for part in s46.split(';'):
            t_, mods = part.split(':'); ms = int(t_.strip()[:-2], 0)
            data = [0xff] * 91
            for kv in mods.split(','):
                if '=' in kv: i, v = kv.split('='); data[int(i, 0)] = int(v, 0) & 0xff
            plan.append([ms, data, False])
        ST['sub46_plan'] = plan
        def hook_periodic(sub):
            orig = sub.periodic
            def periodic(kern):
                n0 = getattr(kern, 'now0', None)
                if n0 is not None:
                    for ent in plan:
                        if not ent[2] and kern.mono >= n0 + ent[0]:
                            ent[2] = True
                            try:
                                sub.post(0x46, ent[1]); ST['sub46_posted'].append((kern.t, kern.mono, ent[0]))
                                if BW is not None and BW == [0, 0]: BW[0] = kern.t; BW[1] = kern.t + 600_000
                            except Exception as e: ST['sub46_posted'].append((kern.t, 'error', repr(e)[:80]))
                return orig(kern)
            sub.periodic = periodic
        ST['hook46'] = hook_periodic
        prev_pb = getattr(h, 'pre_boot', None)
        def pre_boot(hh, host):
            if prev_pb is not None: prev_pb(hh, host)
            if getattr(hh, 'sub', None) is not None: hook_periodic(hh.sub); host('scripted sub-CPU report 0x46', 'RECONSTRUCTED (a 91-byte dial/lever report posted at camera time; contents all ones except the scripted bytes)', s46)
            orig_lim = getattr(k, 'idle_limit', None)                 # the idle fast-forward must not pass a pending 0x46 report either
            def idle_limit():
                n0 = getattr(k, 'now0', None); cands = []
                v = orig_lim() if orig_lim is not None else None
                if v is not None: cands.append(v)
                if n0 is not None: cands += [n0 + ent[0] for ent in plan if not ent[2] and n0 + ent[0] > k.mono]
                return min(cands) if cands else None
            k.idle_limit = idle_limit
        h.pre_boot = pre_boot

def phase_m49(ctx, budget=20_000_000):
    res = M48.phase_m48(ctx, budget)
    h = ctx['h']; m = {'label': 'M49: settings store shape and persistence; builder map; sub-CPU 0x46 script'}
    try:
        m['set_by_id'] = [(t, task, hex(r4), hex(r5), hex(r6), hex(r7), hex(rp)) for t, task, r4, r5, r6, r7, rp in ST['set_by_id']]
        m['setter'] = [(t, task, hex(r4), hex(r5), hex(r6), hex(r7), hex(rp)) for t, task, r4, r5, r6, r7, rp in ST['setter']]
        m['obj_a_header'] = [hex(_safe(h, OBJ_A + 4 * i) or 0) for i in range(6)]; m['obj_b_header'] = [hex(_safe(h, OBJ_B + 4 * i) or 0) for i in range(6)]
        m['b_master'] = hex(ST['master_ref']['b'] or 0); m['b_master_writes'] = [(t, task, hex(a), sz, old, v, hex(pc), hex(rp)) for t, task, a, sz, old, v, pc, rp in ST['b_master_writes']]
        m['build_rd'] = [(t, hex(pc), hex(a), sz, v) for t, pc, a, sz, v in ST['build_rd']][:3000]; m['build_wr'] = [(t, hex(pc), hex(a), sz, old, v) for t, pc, a, sz, old, v in ST['build_wr']][:3000]
        m['sub46_posted'] = ST['sub46_posted']
        import pathlib
        code = bytes((_safe(h, 0x109d5c00 + i, 1) or 0) for i in range(0x800)); (pathlib.Path(__file__).resolve().parent / 'm21_traces' / f"m51_ramcode{os.environ.get('P3NTAX_TAG', '_m49')}.bin").write_bytes(code); m['ramcode_nonzero'] = sum(1 for b in code if b)
    except Exception as e:
        m['report_error'] = repr(e)
    res['m49'] = m
    return res

def main():
    for kk, v in (('P3NTAX_SKIP_STEP2', '1'), ('P3NTAX_MARKERS', '1'), ('P3NTAX_DEVICE_GO', '1'), ('P3NTAX_NO_KEYS', '1'), ('P3NTAX_NO_SESSION', '1'), ('P3NTAX_NO_GO', '1'), ('P3NTAX_SWITCH_PERIOD_MS', '500'), ('P3NTAX_2D_MODEL', '1'), ('P3NTAX_UNIT_COPY', '1'), ('P3NTAX_RAM_ALIAS', '1'), ('P3NTAX_BLIT_CAP', '20000'), ('P3NTAX_CARD_DIR', 'virtual_card_clean')):
        os.environ.setdefault(kk, v)
    tag = os.environ.get('P3NTAX_TAG', '_m49')
    budget = int(os.environ.get('P3NTAX_PHASE_BUDGET', '20000000'))
    s, k, h, lcd, rec = R.run_m21(tag=tag, experiment=(lambda ctx: phase_m49(ctx, budget=budget)), pre_hook=setup_m49)
    m = s.get('m26', {}).get('m49', {})
    print(json.dumps(R._hx({kk: v for kk, v in m.items() if kk not in ('build_rd', 'build_wr')}), indent=1, default=str)[:30000])

if __name__ == '__main__': main()
