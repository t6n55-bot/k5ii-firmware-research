"""M57 — the card transfer unit 0x400c0000 (the still-image playback stall), observe-first.

Facts from execution (`_m56f4`, `_m56f5`, re-read in M57): after the playback button the firmware's playback task 50 creates a
worker task (68) that runs the file-system read path (fs_read 0x106c1070 -> the request object 0xc006d05c, class 0x107bbe8c,
built by 0x10649236/0x106495b8 with its own semaphore at +8 and mutex at +0x10); the request routine 0x10649268 packs a
descriptor (0x10649532 / 0x106494b6: a 64-bit little-endian value = argument * 8, SDHC/SDSC packing selected by the flag
byte +0xac), hands it to the hardware unit 0x400c0000 through the register library 0x1051ddb0 (setters 0x1068eb66..
0x1068eda4: control +0x02 bit 14 = start, bit 7 / bit 0 modes; +0x10/+0x12/+0x14/+0x18/+0x1c (20-bit)/+0x20/+0x22; five
words +0x3c..+0x4c when the descriptor's byte 1 is set), enables the unit's interrupt (0x1051e374 case 9 -> 0x1068f0ae:
+0x04 := 0x4000) and waits on the semaphore (w_sem_acquire 0x101f56a0, rp 0x106493f0).  The unit's handler 0x1051f79c
(group bit 21 of I/O 0x580, shared vector 24) matches status +0x06 & enable +0x04 in 0xc000 and notifies the driver
0x10520208 with code 0x80000009; the driver calls the request's callback (0x106f1598), which releases the semaphore.
The M26 display-unit model knew the unit only as "arm on an enable write with bit 15" — so the transfer never completed,
and every still parked at the same point (task 68 on semaphore 53, task 50 on flag 71 bit 9, the display manager behind it).

This module (opt-in, P3NTAX_CARD_DMA):
  1 = the unit completes like the other display-class units (start bit +0x02/0x4000, done/enable bit 0x4000, the firmware's
      ISR/driver/callback chain does the rest) with the destination buffer UNTOUCHED — observe where the firmware goes;
  2 = as 1, plus the data model: the sectors named by the programmed registers are copied from the virtual card into RAM
      (law recorded in CARD_DMA_LAW below once decoded from the mode-1 capture; RECONSTRUCTED).
Always: every register write to the unit and a snapshot of its registers / descriptor memory at each start are recorded.
"""
import os, json, collections
import p3ntax_m21 as R
import p3ntax_m53 as M53
import p3ntax_hwmodels as HW
import p3ntax_m39 as M39

UNIT = 0x400c0000
REQ_OBJ = 0xc006d05c          # the file-read request singleton (0x10649236); +8 semaphore id, +0x10 mutex, +0xa8 command buffer, +0xac/+0xad flags
ST = {'writes': [], 'reads': collections.Counter(), 'starts': [], 'fills': [], 'mode': None, 'hits': 0}
CAP_WRITES = 800

def _snapshot(h, orig_rd):
    rd = orig_rd
    regs = {}
    for off in (0x00, 0x02, 0x04, 0x06, 0x10, 0x12, 0x20, 0x22, 0x24): regs[hex(off)] = hex(rd(UNIT + off, 2))
    for off in (0x14, 0x18, 0x1c, 0x28, 0x2c, 0x30, 0x34, 0x38, 0x3c, 0x40, 0x44, 0x48, 0x4c): regs[hex(off)] = hex(rd(UNIT + off, 4))
    ov = h.cpu.mem.ov
    def ram(a, n): return bytes(ov.get(a + i, 0) for i in range(n)).hex()
    ptr = rd(UNIT + 0x1c, 4) & 0xfffff
    snap = {'regs': regs, 'ptr20': hex(ptr), 'ram_at_ptr20': ram(0xc0000000 + ptr, 96)}
    try:
        cmdbuf = h.rd(REQ_OBJ + 0xa8); snap['req_cmdbuf'] = hex(cmdbuf); snap['req_flags'] = ram(REQ_OBJ + 0xac, 2)
        if 0xc0000000 <= cmdbuf < 0xd0000000: snap['cmdbuf_bytes'] = ram(cmdbuf, 96)
        snap['req_words'] = [hex(h.rd(REQ_OBJ + 4 * i)) for i in range(0, 12)]
    except Exception as e: snap['req_error'] = repr(e)[:80]
    return snap

# RECONSTRUCTED data law, read from the mode-1 capture (`_m57j2`): the "card transfer" is a HASH job.  The request routine pads the
# message itself (0x10649532: message bytes, 0x80, zeros, 64-bit big-endian bit length at the block's end — the SHA-1/MD5 padding;
# flag +0xac selects the 64-byte block), programs +0x18 = block address, +0x1c = block count, +0x22 bit 0, starts (+0x02 bit 14) and,
# after the completion, reads FIVE result words +0x28..+0x38 (0x1051df20 -> 0x1068ed4a..0x1068ed72).  Five 32-bit words = a 160-bit digest:
# HYPOTHESIS = SHA-1 (standard IV, big-endian words).  The message seen was the 20-byte zero-padded field "4547038" copied from the JPEG's
# MakerNote (file offset 4608).  Mode 2 writes the SHA-1 of the programmed blocks into the result registers before the completion fires.
def _sha1_blocks(data):
    import struct
    def rol(x, n): return ((x << n) | (x >> (32 - n))) & 0xffffffff
    h = [0x67452301, 0xEFCDAB89, 0x98BADCFE, 0x10325476, 0xC3D2E1F0]
    for off in range(0, len(data) - len(data) % 64, 64):
        w = list(struct.unpack('>16I', data[off:off + 64]))
        for i in range(16, 80): w.append(rol(w[i-3] ^ w[i-8] ^ w[i-14] ^ w[i-16], 1))
        a, b, c, d, e = h
        for i in range(80):
            if i < 20: f, kk = (b & c) | (~b & d), 0x5A827999
            elif i < 40: f, kk = b ^ c ^ d, 0x6ED9EBA1
            elif i < 60: f, kk = (b & c) | (b & d) | (c & d), 0x8F1BBCDC
            else: f, kk = b ^ c ^ d, 0xCA62C1D6
            a, b, c, d, e = (rol(a, 5) + (f & 0xffffffff) + e + kk + w[i]) & 0xffffffff, a, rol(b, 30), c, d
        h = [(x + y) & 0xffffffff for x, y in zip(h, (a, b, c, d, e))]
    return h

def _law_sha1(h, k, unit, urd, snap):
    src = urd(UNIT + 0x18, 4); n = urd(UNIT + 0x1c, 4) & 0xfffff
    if not (0xc0000000 <= src < 0xd0000000) or not (1 <= n <= 64): return {'note': 'unexpected src/count, no fill', 'src': hex(src), 'n': n}
    ov = h.cpu.mem.ov; data = bytes(ov.get(src + i, 0) for i in range(64 * n))
    words = _sha1_blocks(data)
    for i, wv in enumerate(words): h.cpu.mem.wr(UNIT + 0x28 + 4 * i, 4, wv)
    return {'law': 'SHA-1 (hypothesis: 5 result words, 0x80/zeros/BE bit-length padding by the firmware)', 'src': hex(src), 'blocks': n, 'digest': ''.join(f'{wv:08x}' for wv in words), 'block0': data[:64].hex()}
CARD_DMA_LAW = _law_sha1

# M57 second completion: unit 0x40030400 (control/status halfword: bit 14 = start by 0x1068fd88, bit 15 = done; the driver 0x10520d10
# starts it and POLLS 0x1068fdb8 until bits 15:14 == 11 without yielding — task 20 spun 139 M instructions in `_m57j2`).  Opt-in
# P3NTAX_UNIT_POLL=1: a halfword read of +0x400 after a write with bit 14 set returns the written value with bit 15 set (RECONSTRUCTED:
# the unit completes before the first poll).  Every write to 0x40030000..0x40030800 is recorded.
POLL_UNIT = 0x40030400

def setup_m57(ctx):
    M53.setup_m53(ctx)
    h, k = ctx['h'], ctx['k']
    mode = os.environ.get('P3NTAX_CARD_DMA'); ST['mode'] = mode
    orig_wr = h.cpu.mem.wr; orig_rd = h.cpu.mem.rd
    def wr(a, sz, v):
        if UNIT <= a < UNIT + 0x80:
            ST['hits'] += 1
            if len(ST['writes']) < CAP_WRITES: ST['writes'].append((k.t, k.current.id if k.current else None, h.cpu.pc, a - UNIT, sz, v))
        return orig_wr(a, sz, v)
    def rd(a, sz):
        if UNIT <= a < UNIT + 0x80: ST['reads'][(a - UNIT, sz)] += 1
        return orig_rd(a, sz)
    h.cpu.mem.wr = wr; h.cpu.mem.rd = rd
    if os.environ.get('P3NTAX_UNIT_POLL'):
        ST['poll_mode'] = True; ST['poll_writes'] = []; ST['poll_done'] = 0; ST['poll_reads'] = collections.Counter(); ST['poll_last'] = {}
        prev_wr = h.cpu.mem.wr; prev_rd = h.cpu.mem.rd
        def wr2(a, sz, v):
            if 0x40030000 <= a < 0x40030800:
                if len(ST['poll_writes']) < 600: ST['poll_writes'].append((k.t, k.current.id if k.current else None, h.cpu.pc, a - 0x40030000, sz, v))
                if a == POLL_UNIT and sz == 2: ST['poll_last']['ctrl'] = v & 0xffff
            return prev_wr(a, sz, v)
        def rd2(a, sz):
            if 0x40030000 <= a < 0x40030800:
                ST['poll_reads'][(a - 0x40030000, k.current.id if k.current else None)] += 1
                if a == POLL_UNIT and sz == 2:
                    v = ST['poll_last'].get('ctrl')
                    if v is not None and (v & 0x4000):
                        ST['poll_done'] += 1; ST['poll_last']['ctrl'] = v & ~0x4000; return (v | 0x8000) & 0xffff
            return prev_rd(a, sz)
        h.cpu.mem.wr = wr2; h.cpu.mem.rd = rd2
    if mode:
        HW.DisplayUnitModel.START[UNIT] = (0x02, 0x4000)
        HW.DisplayUnitModel.DONE[UNIT] = 0x4000
        def on_start(unit, urd):
            snap = _snapshot(h, urd); snap['t'] = k.t; snap['task'] = k.current.id if k.current else None; snap['pc'] = hex(h.cpu.pc); snap['n'] = unit.started
            if mode == '2' and CARD_DMA_LAW is not None:
                try: snap['fill'] = CARD_DMA_LAW(h, k, unit, urd, snap)
                except Exception as e: snap['fill'] = {'error': repr(e)[:160]}
            elif mode == '2': snap['fill'] = {'note': 'no data law recorded yet: completion only (buffer untouched)'}
            if len(ST['starts']) < 200: ST['starts'].append(snap)
        HW.DisplayUnitModel.ON_START[UNIT] = on_start

def phase_m57(ctx, budget=20_000_000):
    mode = ST['mode']
    if ST.get('poll_mode') and callable(ctx.get('host')): ctx['host']('image unit 0x40030400 poll completion', 'RECONSTRUCTED device model (M57: the driver 0x10520d10 starts the unit with bit 14 and polls bits 15:14 without yielding; the model answers the first poll after a start with bit 15 set; no data is produced)', 'P3NTAX_UNIT_POLL=1')
    if mode and callable(ctx.get('host')): ctx['host']('card transfer unit 0x400c0000 model', 'RECONSTRUCTED device model (M57: start = control +0x02 bit 14, done = status bit 14 matched with enable +0x04 bit 14, group bit 21, vector 24; the firmware handler 0x1051f79c -> driver 0x10520208 -> request callback -> semaphore)', f'mode {mode}: ' + ('completion with the destination buffer untouched' if mode != '2' else 'completion + sector copy from the virtual card by the recorded law'))
    res = M53.phase_m53(ctx, budget)
    m = {'label': 'M57: card transfer unit 0x400c0000', 'mode': ST['mode'], 'write_hits': ST['hits']}
    try:
        m['writes'] = [(t, task, hex(pc), hex(off), sz, hex(v)) for t, task, pc, off, sz, v in ST['writes']]
        m['writes_by_off'] = {hex(off): n for (off, n) in collections.Counter(x[3] for x in ST['writes']).most_common()}
        m['reads_by_off'] = {f'{hex(off)}/{sz}': n for (off, sz), n in ST['reads'].most_common(40)}
        m['starts'] = ST['starts']; m['n_starts'] = len(ST['starts'])
        if ST.get('poll_mode'):
            m['poll_unit'] = {'done': ST['poll_done'], 'writes': [(t, task, hex(pc), hex(off), sz, hex(v)) for t, task, pc, off, sz, v in ST['poll_writes'][:300]], 'writes_n': len(ST['poll_writes']), 'reads': {f'{hex(off)}/t{task}': n for (off, task), n in ST['poll_reads'].most_common(30)}}
    except Exception as e: m['report_error'] = repr(e)
    res['m57'] = m
    return res

def main():
    for kk, v in (('P3NTAX_SKIP_STEP2', '1'), ('P3NTAX_MARKERS', '1'), ('P3NTAX_DEVICE_GO', '1'), ('P3NTAX_NO_KEYS', '1'), ('P3NTAX_NO_SESSION', '1'), ('P3NTAX_NO_GO', '1'), ('P3NTAX_SWITCH_PERIOD_MS', '500'), ('P3NTAX_2D_MODEL', '1'), ('P3NTAX_UNIT_COPY', '1'), ('P3NTAX_RAM_ALIAS', '1'), ('P3NTAX_BLIT_CAP', '20000'), ('P3NTAX_CARD_DIR', 'virtual_card_clean')):
        os.environ.setdefault(kk, v)
    tag = os.environ.get('P3NTAX_TAG', '_m57')
    budget = int(os.environ.get('P3NTAX_PHASE_BUDGET', '20000000'))
    s, k, h, lcd, rec = R.run_m21(tag=tag, experiment=(lambda ctx: phase_m57(ctx, budget=budget)), pre_hook=setup_m57)
    m = s.get('m26', {}).get('m57', {})
    print(json.dumps({kk: v for kk, v in m.items() if kk not in ('writes',)}, indent=1, default=str)[:30000])

if __name__ == '__main__': main()
