"""M60 items 1-3 (observe-only, on top of p3ntax_m59 / p3ntax_m57 mode 2):
  1. the image unit 0x40030000: the last-written value of every register of the block at each start (a write to +0x400 with bit 14),
     the RAM behind any register that holds a RAM pointer, and the registers read after each start;
  2. the digest match flags: the items handed to the per-item verifier 0x106465d0 (type, stored digest, flag byte +8) and every later
     read of the flag bytes (t, task, pc);
  3. the dial: a change-watch on the input task's report block 0xc0455108 (M52) and the two republished images 0xc0424202 /
     0xc04044d6, with camera time (P3NTAX_M60_DIAL=1).
Nothing is changed in the firmware's data; every record carries the executing task and pc.
"""
import os, json, collections
import p3ntax_m21 as R
import p3ntax_m59 as M59
import p3ntax_hwmodels as HW
from p3ntax_m26 import ACTIONS

IMG_BASE, IMG_END, IMG_CTRL = 0x40030000, 0x40032000, 0x40030400   # +0x1100 block included (the driver 0x10520d10 writes it via 0x1068ff78)
VERIFY_ITEM = 0x106465d0
DIAL_BLOCKS = ((0xc0455108, 96), (0xc0424202, 16), (0xc04044d6, 16))
ST = {'img_last': {}, 'img_starts': [], 'img_reads_after': collections.Counter(), 'img_writes': [], 'items': [], 'flag_reads': [], 'flag_writes': [], 'dial': [], 'f00_done_reads': 0, 'img_job_started': 0}
CAP = 600


def _alias(a):
    return (a & 0x7fffffff) | 0xc0000000 if 0x80000000 <= a < 0x90000000 else a


def setup_m60(ctx):
    M59.setup_m59(ctx)
    h, k = ctx['h'], ctx['k']
    def tid(): return k.current.id if k.current else None
    mem = h.cpu.mem; orig_rd, orig_wr = mem.rd, mem.wr
    ov = mem.ov
    def ram(a, n): return bytes(ov.get(_alias(a) + i, 0) for i in range(n)).hex()
    flag_ranges = []
    dial_on = bool(os.environ.get('P3NTAX_M60_DIAL'))
    def wr(a, sz, v):
        if IMG_BASE <= a < IMG_END:
            ST['img_last'][a - IMG_BASE] = (v, sz)
            if len(ST['img_writes']) < 6000: ST['img_writes'].append((k.t, tid(), hex(h.cpu.pc), hex(a - IMG_BASE), sz, hex(v)))
            if a == IMG_CTRL and sz == 2 and (v & 0x4000) and len(ST['img_starts']) < 120:
                regs = {hex(off): hex(val) for off, (val, s) in sorted(ST['img_last'].items())}
                ptrs = {hex(off): ram(val, 48) for off, (val, s) in sorted(ST['img_last'].items()) if s == 4 and (0xc0000000 <= val < 0xd0000000 or 0x80000000 <= val < 0x90000000)}
                ST['img_starts'].append({'n': len(ST['img_starts']), 't': k.t, 'mono': k.mono, 'task': tid(), 'pc': hex(h.cpu.pc), 'regs': regs, 'ram_behind_pointers': ptrs})
                ST['_cur_start'] = len(ST['img_starts']) - 1
        if flag_ranges:
            aa = _alias(a)
            for lo, hi, i in flag_ranges:
                if lo <= aa < hi and len(ST['flag_writes']) < CAP: ST['flag_writes'].append((k.t, tid(), hex(h.cpu.pc), hex(aa), sz, hex(v), i))
        if dial_on:
            aa = _alias(a)
            for base, n in DIAL_BLOCKS:
                if base <= aa < base + n:
                    old = bytes(ov.get(aa + i, 0) for i in range(sz)); new = (v & ((1 << (8 * sz)) - 1)).to_bytes(sz, 'big')
                    if old != new and len(ST['dial']) < 1200: ST['dial'].append((k.t, k.mono, tid(), hex(h.cpu.pc), hex(aa), old.hex(), new.hex()))
        return orig_wr(a, sz, v)
    def rd(a, sz=4):
        if IMG_BASE <= a < IMG_END and '_cur_start' in ST and a != IMG_CTRL:
            ST['img_reads_after'][(ST['_cur_start'], a - IMG_BASE)] += 1
        if flag_ranges:
            aa = _alias(a)
            for lo, hi, i in flag_ranges:
                if lo <= aa < hi and len(ST['flag_reads']) < CAP: ST['flag_reads'].append((k.t, tid(), hex(h.cpu.pc), hex(aa), sz, i))
        return orig_rd(a, sz)
    img_model = bool(os.environ.get('P3NTAX_IMG_UNIT'))
    if img_model:          # the job's completion through the firmware's own interrupt chain: group bit 9 -> vector 24 -> handler 0x1051fe2e (status +0xff6 & enable +0xff4, bits 12-15) -> driver notify 0x80000021 -> flag 32 (task 20)
        HW.DisplayUnitModel.UNITS[IMG_BASE] = (0xff4, 0xff6, 9, 0x1051fe2e)
        HW.DisplayUnitModel.START[IMG_BASE] = (0xf20, 0x4000)       # the driver's last write before waiting: +0xf20 |= 0x4000 (0x10690318 family)
        HW.DisplayUnitModel.DONE[IMG_BASE] = 0x4000                   # the enable the driver writes to +0xff4 (0x1068f9b8)
    V402 = int(os.environ.get('P3NTAX_IMG_402', '0'), 0) if os.environ.get('P3NTAX_IMG_402', '0') != 'w1c' else 0
    def rd2(a, sz=4):
        if img_model and os.environ.get('P3NTAX_IMG_402') == 'w1c' and a == IMG_BASE + 0x402 and sz == 2: return 0           # variant: +0x402 is a write-1-to-clear status halfword — the firmware's own 0x8100 write clears it, so it reads back 0 (no pending flags)
        if img_model and V402 and a == IMG_BASE + 0x402 and sz == 2 and ST['img_job_started'] and not ST.get('r402_cleared'):
            return (orig_rd(a, sz) | V402) & 0xffff                                   # variant: completion flags in the second status halfword +0x402 (handler 0x1051fe2e's second pair, mask 0xbd00)
        if img_model and a == IMG_BASE + 0xf00 and sz == 2 and ST['img_job_started'] and not ST.get('f00_cleared'):
            ST['f00_done_reads'] += 1; return (orig_rd(a, sz) | int(os.environ.get('P3NTAX_IMG_F00', '0x8000'), 0)) & 0xffff      # P3NTAX_IMG_F00=0xc000: bits 15+14 (the firmware's done test 0x1068ffa8 wants both)      # HYPOTHESIS: the job-done bit 15 of +0xf00 is set once a started job completes (the firmware's 0x1068ffa8 tests +0xf00 & 0xc000 == 0xc000)
        return rd(a, sz)
    def wr2(a, sz, v):
        if img_model and a == IMG_BASE + 0xf20 and sz == 2 and (v & 0x4000): ST['img_job_started'] += 1; ST['f00_cleared'] = False
        if img_model and a == IMG_BASE + 0xf00 and sz == 2: ST['f00_cleared'] = True
        if img_model and a == IMG_BASE + 0x402 and sz == 2: ST['r402_cleared'] = bool(ST.get('img_job_started')) and (v & 0x8000) != 0 and ST.get('r402_seen', False); ST['r402_seen'] = True
        if img_model and a == IMG_BASE + 0xf20 and sz == 2 and (v & 0x4000): ST['r402_cleared'] = False; ST['r402_seen'] = False
        return wr(a, sz, v)
    lite = bool(os.environ.get('P3NTAX_M60_LITE'))        # M62: skip the per-access observers (the img model lives in p3ntax_m61; ~10x faster post-decode)
    if not lite: mem.rd, mem.wr = rd2, wr2
    def a_item(cpu, h_, k_):
        item = cpu.r[5]
        if not item or len(ST['items']) >= 64: return
        out = _alias(cpu.r[4])
        rec = {'t': k.t, 'task': tid(), 'out': hex(out), 'item': hex(item), 'type': hex(orig_rd(item, 2)), 'w2': hex(orig_rd(item + 2, 2)), 'stored_digest': ram(item + 4, 20), 'out_flag_before': ov.get(out + 8), 'byte_0x18': ov.get(_alias(item) + 0x18)}
        ST['items'].append(rec)
        if not any(lo == out + 8 for lo, hi, i in flag_ranges): flag_ranges.append((out + 8, out + 9, len(ST['items']) - 1))     # the verifier stores its match flag at out+8 (0x10646654: stb r4,@(8,r8))
    ACTIONS[VERIFY_ITEM] = a_item
    ST['result_codes'] = []
    def a_result(cpu, h_, k_):
        if len(ST['result_codes']) < 64: ST['result_codes'].append((k.t, tid(), cpu.r[5]))
    ACTIONS[0x104cc696] = a_result        # the decode result code (r5) the caller maps after the completion wait (9 = watchdog timeout in the unmodelled runs)
    ST['drv_obj'] = None; ST['res_writes'] = []; ST['reg_reads_after'] = []
    def a_drvcall(cpu, h_, k_):                      # 0x104cbc16: call driver(r4 = *(obj+0x30), r5 = obj+4) -> the result field is obj+0x28
        ST['drv_obj'] = _alias(cpu.r[5] - 4)
    ACTIONS[0x104cbc16] = a_drvcall
    _wr_prev = mem.wr
    def wr3(a, sz, v):
        o = ST.get('drv_obj')
        if o and o + 0x28 <= _alias(a) < o + 0x30 and len(ST['res_writes']) < 200: ST['res_writes'].append((k.t, tid(), hex(h.cpu.pc), hex(_alias(a) - o), sz, hex(v)))
        return _wr_prev(a, sz, v)
    _rd_prev = mem.rd
    def rd3(a, sz=4):
        v = _rd_prev(a, sz)
        if IMG_BASE <= a < IMG_END and ST.get('img_job_started') and a != IMG_CTRL and len(ST['reg_reads_after']) < 400: ST['reg_reads_after'].append((k.t, tid(), hex(h.cpu.pc), hex(a - IMG_BASE), sz, hex(v)))
        return v
    if not lite: mem.rd, mem.wr = rd3, wr3
    if img_model and callable(ctx.get('host')): ctx['host']('image unit 0x40030000 job completion', 'RECONSTRUCTED device model (opt-in P3NTAX_IMG_UNIT=1): start = +0xf20 bit 14, enable/done bit 14 at +0xff4/+0xff6, group bit 9, handler 0x1051fe2e; +0xf00 reads bit 15 after a start; no pixels are produced', '')
    if callable(ctx.get('host')): ctx['host']('M60 observers', 'observe-only (register last-value map of the image unit, read/write watch on the digest match flags, change-watch on the switch-image blocks)', '')


def phase_m60(ctx, budget=20_000_000):
    res = M59.phase_m59(ctx, budget)
    m = {'label': 'M60: image-unit snapshots; digest match-flag readers; switch-image change watch'}
    try:
        m['img_starts'] = ST['img_starts']; m['img_n_starts'] = len(ST['img_starts'])
        m['img_writes'] = ST['img_writes']; m['img_writes_n'] = len(ST['img_writes']); m['img_last'] = {hex(off): (hex(v), sz) for off, (v, sz) in sorted(ST['img_last'].items())}
        m['img_reads_after'] = [(n, hex(off), c) for (n, off), c in sorted(ST['img_reads_after'].items())][:400]
        m['items'] = ST['items']; m['flag_reads'] = ST['flag_reads']; m['flag_writes'] = ST['flag_writes']
        m['flag_readers'] = [(pc, t, n) for (pc, t), n in collections.Counter((x[2], x[1]) for x in ST['flag_reads']).most_common(30)]
        m['dial'] = ST['dial']; m['dial_n'] = len(ST['dial'])
        m['res_writes'] = ST.get('res_writes', []); m['reg_reads_after'] = ST.get('reg_reads_after', []); m['result_codes'] = ST.get('result_codes', []); m['img_model'] = bool(os.environ.get('P3NTAX_IMG_UNIT')); m['img_job_started'] = ST['img_job_started']; m['f00_done_reads'] = ST['f00_done_reads']
    except Exception as e: m['report_error'] = repr(e)
    res['m60'] = m
    return res


def main():
    for kk, v in (('P3NTAX_SKIP_STEP2', '1'), ('P3NTAX_MARKERS', '1'), ('P3NTAX_DEVICE_GO', '1'), ('P3NTAX_NO_KEYS', '1'), ('P3NTAX_NO_SESSION', '1'), ('P3NTAX_NO_GO', '1'), ('P3NTAX_SWITCH_PERIOD_MS', '500'), ('P3NTAX_2D_MODEL', '1'), ('P3NTAX_UNIT_COPY', '1'), ('P3NTAX_RAM_ALIAS', '1'), ('P3NTAX_BLIT_CAP', '20000'), ('P3NTAX_CARD_DIR', '../../test_footage_jpg'), ('P3NTAX_CARD_DMA', '2'), ('P3NTAX_UNIT_POLL', '1')):
        os.environ.setdefault(kk, v)
    tag = os.environ.get('P3NTAX_TAG', '_m60')
    budget = int(os.environ.get('P3NTAX_PHASE_BUDGET', '20000000'))
    s, k, h, lcd, rec = R.run_m21(tag=tag, experiment=(lambda ctx: phase_m60(ctx, budget=budget)), pre_hook=setup_m60)
    m = s.get('m26', {}).get('m60', {})
    print(json.dumps({kk: v for kk, v in m.items() if kk not in ('img_starts', 'dial', 'flag_reads', 'img_writes')}, indent=1, default=str)[:20000])


if __name__ == '__main__': main()
