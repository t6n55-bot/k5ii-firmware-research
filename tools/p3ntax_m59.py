"""M59 item 2 — where the hash unit's result words go (observe-only, on top of p3ntax_m57 mode 2).

Facts (M57, STATIC): after `w_sem_acquire` the request routine 0x10649268 reads the five result words of unit 0x400c0000 into a
stack buffer (0x1051df20 -> 0x1068ed4a..0x1068ed72), asks 0x106494a8(obj) for the output length and copies that many bytes into
the caller's destination buffer (the routine's r7 argument, kept at frame -76; copy loop 0x1064942c..0x10649434), then returns 1.

This module records, per request: the entry registers (r4 object, r5, r6, r7 destination), the return addresses up the task's
stack at the entry of 0x106c0f3a / 0x106c1070 / 0x10649268, the output length, the bytes copied, and every later RAM read or
write of the destination range (t, task, pc) — the consumer of the digest.  Nothing is changed in the firmware's data.
"""
import os, json, collections
import p3ntax_m21 as R
import p3ntax_m57 as M57
from p3ntax_m26 import ACTIONS

REQ_ENTRY, REQ_LEN_RET, REQ_COPIED = 0x10649268, 0x10649426, 0x10649436
FS_A, FS_B = 0x106c0f3a, 0x106c1070
ST = {'reqs': [], 'chains': [], 'reads': [], 'writes': [], 'rd_counts': collections.Counter(), 'ranges': []}
CAP = 400


def _stack_rets(cpu, h, n=24):
    out = []
    sp = cpu.r[15]
    for i in range(n):
        try: w = h.rd(sp + 4 * i)
        except Exception: break
        if 0x10000000 <= w < 0x10a00000: out.append(hex(w))
    return out


def setup_m59(ctx):
    M57.setup_m57(ctx)
    h, k = ctx['h'], ctx['k']
    def tid(): return k.current.id if k.current else None
    def a_fs(cpu, h_, k_):
        if len(ST['chains']) < 64: ST['chains'].append({'t': k.t, 'task': tid(), 'fn': hex(cpu.pc), 'rp': hex(cpu.rp), 'r4': hex(cpu.r[4]), 'r5': hex(cpu.r[5]), 'r6': hex(cpu.r[6]), 'r7': hex(cpu.r[7]), 'stack_rets': _stack_rets(cpu, h_)})
    ACTIONS[FS_A] = a_fs; ACTIONS[FS_B] = a_fs
    def a_entry(cpu, h_, k_):
        rec = {'t': k.t, 'task': tid(), 'rp': hex(cpu.rp), 'obj': hex(cpu.r[4]), 'r5': hex(cpu.r[5]), 'r6': hex(cpu.r[6]), 'dest': hex(cpu.r[7]), 'stack_rets': _stack_rets(cpu, h_)}
        ST['reqs'].append(rec); ST['_cur'] = rec
    ACTIONS[REQ_ENTRY] = a_entry
    def a_len(cpu, h_, k_):
        cur = ST.get('_cur')
        if cur is not None: cur['out_len'] = cpu.r[4]
    ACTIONS[REQ_LEN_RET] = a_len
    def a_copied(cpu, h_, k_):
        cur = ST.get('_cur')
        if cur is None: return
        try:
            dest = h_.rd(cpu.r[14] - 76); n = cur.get('out_len') or 0
            if 0x80000000 <= dest < 0x90000000: dest = (dest & 0x7fffffff) | 0xc0000000      # the uncached RAM alias (M33) -> the overlay address
            cur['dest_at_copy'] = hex(dest); cur['digest'] = bytes(h_.cpu.mem.ov.get(dest + i, 0) for i in range(n)).hex()
            cur['t_copied'] = k.t
            if 0xc0000000 <= dest < 0xd0000000 and n: ST['ranges'].append((dest, dest + n, len(ST['reqs']) - 1))
        except Exception as e: cur['copy_error'] = repr(e)[:80]
        ST['_cur'] = None
    ACTIONS[REQ_COPIED] = a_copied
    mem = h.cpu.mem; orig_rd, orig_wr = mem.rd, mem.wr
    def in_range(a):
        for lo, hi, i in ST['ranges']:
            if lo <= a < hi: return i
        return None
    def rd(a, sz=4):
        if ST['ranges']:
            aa = a & 0x7fffffff | 0xc0000000 if 0x80000000 <= a < 0x90000000 else a
            i = in_range(aa)
            if i is not None:
                pc = h.cpu.pc; ST['rd_counts'][(hex(pc), tid())] += 1
                if len(ST['reads']) < CAP: ST['reads'].append((k.t, tid(), hex(pc), hex(aa), sz, i))
        return orig_rd(a, sz)
    def wr(a, sz, v):
        if ST['ranges']:
            aa = a & 0x7fffffff | 0xc0000000 if 0x80000000 <= a < 0x90000000 else a
            i = in_range(aa)
            if i is not None and h.cpu.pc not in (0x10649434,) and len(ST['writes']) < CAP: ST['writes'].append((k.t, tid(), hex(h.cpu.pc), hex(aa), sz, hex(v), i))
        return orig_wr(a, sz, v)
    if os.environ.get('P3NTAX_M59_DIALWATCH'):             # the input task's record block (M52: writer 0x104b7ea6 copies the payload to 0xc0455108 + index): when does byte 10 change?
        ST['dial_watch'] = []
        def wr2(a, sz, v):
            if a == 0xc0455108 + 10 and len(ST['dial_watch']) < 400:
                prev = h.cpu.mem.ov.get(a, None)
                if prev != (v & 0xff): ST['dial_watch'].append((k.t, k.mono, tid(), hex(h.cpu.pc), prev, v & 0xff))
            return wr(a, sz, v)
        mem.rd, mem.wr = rd, wr2
    elif not os.environ.get('P3NTAX_M59_LITE'): mem.rd, mem.wr = rd, wr      # M62: P3NTAX_M59_LITE skips the digest-range observers


def phase_m59(ctx, budget=20_000_000):
    res = M57.phase_m57(ctx, budget)
    m = {'label': 'M59 item 2: the hash result words — destination buffer and its readers (observe-only)'}
    try:
        m['reqs'] = ST['reqs'][:64]; m['n_reqs'] = len(ST['reqs']); m['chains'] = ST['chains'][:32]
        m['reads'] = ST['reads']; m['n_reads'] = len(ST['reads']); m['rd_by_pc_task'] = [(pc, t, n) for (pc, t), n in ST['rd_counts'].most_common(40)]
        m['writes'] = ST['writes'][:200]; m['n_writes'] = len(ST['writes'])
        if 'dial_watch' in ST: m['dial_watch'] = ST['dial_watch']
    except Exception as e: m['report_error'] = repr(e)
    res['m59'] = m
    return res


def main():
    for kk, v in (('P3NTAX_SKIP_STEP2', '1'), ('P3NTAX_MARKERS', '1'), ('P3NTAX_DEVICE_GO', '1'), ('P3NTAX_NO_KEYS', '1'), ('P3NTAX_NO_SESSION', '1'), ('P3NTAX_NO_GO', '1'), ('P3NTAX_SWITCH_PERIOD_MS', '500'), ('P3NTAX_2D_MODEL', '1'), ('P3NTAX_UNIT_COPY', '1'), ('P3NTAX_RAM_ALIAS', '1'), ('P3NTAX_BLIT_CAP', '20000'), ('P3NTAX_CARD_DIR', '../../test_footage_jpg'), ('P3NTAX_CARD_DMA', '2'), ('P3NTAX_UNIT_POLL', '1')):
        os.environ.setdefault(kk, v)
    tag = os.environ.get('P3NTAX_TAG', '_m59')
    budget = int(os.environ.get('P3NTAX_PHASE_BUDGET', '20000000'))
    s, k, h, lcd, rec = R.run_m21(tag=tag, experiment=(lambda ctx: phase_m59(ctx, budget=budget)), pre_hook=setup_m59)
    m = s.get('m26', {}).get('m59', {})
    print(json.dumps(m, indent=1, default=str)[:40000])


if __name__ == '__main__': main()
